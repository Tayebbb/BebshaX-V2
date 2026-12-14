"""AI-13 acceptance: the read-only MCP server lists only read tools (the core three plus the AX-AI-03/05
extensions, tested in test_mcp_extended.py), answers the owner over
streamable HTTP and stdio-style tokens, and treats another Workspace's Run as not found (EV-07)."""
from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone

import httpx
import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from psycopg_pool import AsyncConnectionPool

from bebshax.data.models import Run
from bebshax.data.models.briefs import Brief, Citation
from bebshax.data.models.sources import SourceChunk
from bebshax.data.repository import WorkspaceRepository
from bebshax.domain.sources.search import PostgresEvidenceSearch
from bebshax.jobs import JobQueue, apply_migrations
from bebshax.jobs.handlers import default_handlers
from bebshax.jobs.worker import JobWorker
from bebshax.mcp.server import TOOL_NAMES, Backend, build_server, http_asgi
from bebshax.tools.fakes import FakeTools
from sqlalchemy import select

from test_demo_workspace_and_access import _make_token, _test_app
from test_evidence_search import _auth, _ingest, _start_run, _upload
from test_run_lifecycle import _study
from test_run_persistence import _claim

FACETS = {"age_min": 22, "age_max": 45}


def _text(result) -> str:
    return " ".join(getattr(c, "text", "") for c in result.content)


def _data(result) -> dict:
    if result.structured_content is not None:
        return result.structured_content.get("result", result.structured_content)
    return json.loads(_text(result))


def test_mcp_server_is_read_only_and_workspace_scoped(baseline_sessions, disposable_database, monkeypatch):
    monkeypatch.setenv("SOURCE_INGESTION_ENABLED", "true")
    apply_migrations(disposable_database)

    async def exercise():
        async with baseline_sessions() as sessions, AsyncConnectionPool(disposable_database) as pool:
            queue = JobQueue(pool)
            app = _test_app(sessions)
            app.state.queue = queue
            worker = JobWorker(
                queue, handlers=default_handlers(session_factory=sessions, queue=queue), kinds=("source.ingest",),
            )
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test", headers=_auth("mcp-owner"),
            ) as client:
                workspace = (await client.get("/v1/me")).json()["workspaces"][0]["id"]
                study = await _study(client, workspace)
                await _upload(client, study, "lunch.txt", "Office workers in Dhaka pay about 150 taka for lunch.")
                await _ingest(sessions, queue, worker, 1)
                run_id = await _start_run(client, study)
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test", headers=_auth("mcp-stranger"),
            ) as stranger:
                assert (await stranger.get("/v1/me")).status_code == 200  # a real user with their own workspace

            async with sessions.begin() as session:
                repo = WorkspaceRepository(session, workspace)
                run = await repo.get(Run, id=run_id)
                chunk_id = await session.scalar(select(SourceChunk.id).where(SourceChunk.workspace_id == workspace))
                claim = await _claim(repo, run_id, "The survey states lunch costs about 150 taka.")
                await repo.add(Citation, run_id=run_id, claim_id=claim["id"], target_kind="CHUNK",
                               target_id=chunk_id, char_start=0, char_end=20)
                await repo.add(Brief, run_id=run_id, study_id=run["study_id"], sections={"EVIDENCE": [claim["id"]]},
                               validation_plan=[], claim_counts={"SUPPORTED": 1}, disclaimer="Simulation",
                               attribution="CC BY 4.0", published_at=datetime(2026, 12, 14, tzinfo=timezone.utc))

            tools = FakeTools(data=None).registry()
            tools.impls["search_evidence"] = PostgresEvidenceSearch(sessions)
            backend = Backend(sessions=sessions, verifier=app.state.token_verifier, tools=tools)
            server = build_server(backend)
            http = http_asgi(server, ["mcp"])

            def connect(token: str | None):
                headers = {"Authorization": f"Bearer {token}"} if token else {}
                client = httpx2.AsyncClient(transport=httpx2.ASGITransport(app=http), base_url="http://mcp",
                                            headers=headers)
                return Client(streamable_http_client("http://mcp/mcp", http_client=client))

            owner = _make_token(sub="mcp-owner", email="mcp-owner@example.com")
            stranger_token = _make_token(sub="mcp-stranger", email="mcp-stranger@example.com")
            async with http.router.lifespan_context(http):
                async with connect(owner) as mcp:
                    listed = (await mcp.list_tools()).tools
                    assert sorted(t.name for t in listed) == sorted(TOOL_NAMES)
                    assert all(t.annotations and t.annotations.read_only_hint for t in listed)

                    hits = _data(await mcp.call_tool("search_evidence", {"run_id": run_id, "query": "lunch taka"}))
                    assert hits["hits"] and hits["hits"][0]["chunk_id"] == chunk_id

                    brief = _data(await mcp.call_tool("get_brief", {"run_id": run_id}))
                    assert brief["run_id"] == run_id
                    assert brief["claims"][0]["citations"][0]["target_id"] == chunk_id
                    assert brief["disclaimer"] == "Simulation"

                    panel = _data(await mcp.call_tool("select_personas", {"run_id": run_id, "facets": FACETS}))
                    assert panel["status"] == "SELECTED"

                    bad = await mcp.call_tool("search_evidence", {"run_id": run_id, "query": "x", "k": 999})
                    assert bad.is_error

                async with connect(stranger_token) as mcp:  # EV-07: another workspace's run does not exist
                    for name, args in (("search_evidence", {"query": "lunch"}), ("get_brief", {}),
                                       ("select_personas", {"facets": FACETS})):
                        result = await mcp.call_tool(name, {"run_id": run_id, **args})
                        assert result.is_error and "Not found." in _text(result), name

                async with connect(owner) as mcp:
                    missing = await mcp.call_tool("get_brief", {"run_id": "run_doesnotexist"})
                    assert missing.is_error and "Not found." in _text(missing)

                async with connect(None) as mcp:  # no credential: no data
                    result = await mcp.call_tool("get_brief", {"run_id": run_id})
                    assert result.is_error and "bearer token" in _text(result)

            # stdio-style: the token comes from the process environment, the checks are the same
            async with Client(build_server(Backend(sessions=sessions, verifier=app.state.token_verifier,
                                                   tools=tools, stdio_token=stranger_token))) as mcp:
                result = await mcp.call_tool("get_brief", {"run_id": run_id})
                assert result.is_error and "Not found." in _text(result)
            async with Client(build_server(Backend(sessions=sessions, verifier=app.state.token_verifier,
                                                   tools=tools, stdio_token=owner))) as mcp:
                assert _data(await mcp.call_tool("get_brief", {"run_id": run_id}))["run_id"] == run_id

    asyncio.run(exercise())

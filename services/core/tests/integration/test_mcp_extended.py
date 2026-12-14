"""AX-AI-03/05 acceptance: the MCP server's Genome, analytics and claim-support tools on real services.

Postgres holds the workspace, study, runs, a published Brief with one shown and one withheld claim; Neo4j
holds the run's Customer Genome projection; a Delta lakehouse holds two pinned snapshots. Records come from
real FAKE workflow runs (the same harness the lakehouse and graph tests use), re-keyed to the Postgres ids.
An MCP client discovers and calls every tool over streamable HTTP; a stranger gets "Not found." everywhere;
switched-off or failing graph/lakehouse services answer "unavailable" while the core tools keep working.
"""
from __future__ import annotations

import asyncio
import importlib.util
import os
from datetime import datetime, timezone
from pathlib import Path

import httpx
import httpx2
import pytest
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from psycopg_pool import AsyncConnectionPool
from sqlalchemy import select, update

from bebshax.data.models import Run
from bebshax.data.models.briefs import Brief, Citation, Claim
from bebshax.data.models.sources import SourceChunk
from bebshax.data.repository import WorkspaceRepository
from bebshax.jobs import JobQueue, apply_migrations
from bebshax.jobs.handlers import default_handlers
from bebshax.jobs.worker import JobWorker
from bebshax.lakehouse.store import Lakehouse
from bebshax.mcp.server import TOOL_NAMES, Backend, build_server, http_asgi
from bebshax.tools.fakes import FakeTools

from test_demo_workspace_and_access import _make_token, _test_app
from test_evidence_search import _auth, _ingest, _start_run, _upload
from test_mcp_server import _data, _text
from test_run_lifecycle import _study
from test_run_persistence import _claim

pytestmark = pytest.mark.skipif(not os.environ.get("NEO4J_URI"), reason="NEO4J_URI is not set")

AGENTS = Path(__file__).resolve().parents[1] / "unit" / "agents"
EXTENDED = ("get_genome_neighbors", "get_segment_hypotheses", "get_research_snapshot", "compare_studies")
CHUNK_TEXT = "Office workers in Dhaka pay about 150 taka for lunch."


def _finished_run(run_id: str, seed: int, workspace: str, study: str) -> dict:
    """A real FAKE workflow run with the real ML-04 stats tools (agents harness loaded by path, as in
    test_graph_neo4j), as the canonical record keyed to the given Postgres ids."""
    spec = importlib.util.spec_from_file_location("mcpx_agents_harness", AGENTS / "conftest.py")
    h_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(h_mod)
    from bebshax.ml.tools import PanelStatsTools
    h = h_mod.Harness(run_id=run_id)
    fake_registry = h.tools.registry

    def registry():
        reg = fake_registry()
        reg.impls.update(PanelStatsTools(h.store).impls())
        return reg
    h.tools.registry = registry
    h.runner = h.new_runner()
    assert asyncio.run(h.runner.start(h_mod.initial(seed=seed))).status == "AWAITING_APPROVAL"
    assert asyncio.run(h.runner.approve()).status == "PUBLISHED"
    s = h.store
    return {"workspace_id": workspace, "study_id": study, "run_id": run_id, "mode": "FAKE", "degraded": False,
            "seed": seed, "persona_pack": "bn_in_proxy@fake", "events": s.events[run_id],
            "responses": asyncio.run(s.responses(run_id)), "stats": asyncio.run(s.stats(run_id)),
            "claims": asyncio.run(s.claims(run_id)), "verdicts": [], "accounting": {"calls": 0},
            "finished_at": "2026-12-14T00:00:00+00:00"}


class BrokenGraph:   # a graph whose server has gone away
    database = "neo4j"

    def neighbors(self, *args, **kwargs):
        raise OSError("connection refused")

    @property
    def driver(self):
        raise OSError("connection refused")


class BrokenLakehouse(Lakehouse):   # storage that cannot be read
    def table(self, table, version=None):
        raise OSError("bucket unreachable")


async def _postgres_fixture(sessions, queue, app, worker):
    """Owner workspace with a study, two runs, an ingested chunk, and a published Brief for the first run."""
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test",
                                 headers=_auth("mcpx-owner")) as client:
        workspace = (await client.get("/v1/me")).json()["workspaces"][0]["id"]
        study_path = await _study(client, workspace)
        await _upload(client, study_path, "lunch.txt", CHUNK_TEXT)
        await _ingest(sessions, queue, worker, 1)
        run1 = await _start_run(client, study_path)
        async with sessions.begin() as session:   # one active run per workspace: finish the first
            await session.execute(update(Run).where(Run.id == run1).values(
                status="PUBLISHED", terminal_at=datetime(2026, 12, 14, tzinfo=timezone.utc)))
        run2 = await _start_run(client, study_path)
    study = study_path.rsplit("/", 1)[-1]
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test",
                                 headers=_auth("mcpx-stranger")) as stranger:
        assert (await stranger.get("/v1/me")).status_code == 200
    async with sessions.begin() as session:
        repo = WorkspaceRepository(session, workspace)
        chunk_id, source_id = (await session.execute(select(SourceChunk.id, SourceChunk.source_id).where(
            SourceChunk.workspace_id == workspace))).one()
        shown = await _claim(repo, run1, "The survey states lunch costs about 150 taka.")
        withheld = await repo.add(Claim, run_id=run1, type="EVIDENCE", section="EVIDENCE", hypothesis_id="h1",
                                  text="Everyone in Dhaka orders lunch online.", support="UNSUPPORTED",
                                  node="evidence_analyst")
        for claim in (shown, withheld):
            await repo.add(Citation, run_id=run1, claim_id=claim["id"], target_kind="CHUNK", target_id=chunk_id,
                           char_start=0, char_end=20)
        await repo.add(Brief, run_id=run1, study_id=study, sections={"EVIDENCE": [shown["id"]]},
                       validation_plan=[], claim_counts={"EVIDENCE": 1}, withheld_claims_count=1,
                       disclaimer="Simulation", attribution="CC BY 4.0",
                       published_at=datetime(2026, 12, 14, tzinfo=timezone.utc))
    return {"workspace": workspace, "study": study, "run1": run1, "run2": run2, "chunk_id": chunk_id, "source_id": source_id,
            "shown": shown["id"], "withheld": withheld["id"]}


def _project(ids: dict, graph, lakehouse) -> dict:
    rec1 = _finished_run(ids["run1"], 1, ids["workspace"], ids["study"])
    rec2 = _finished_run(ids["run2"], 2, ids["workspace"], ids["study"])
    lakehouse.project_run(rec1)
    lakehouse.project_run(rec2)
    graph.ensure_schema()
    graph.project_sources(ids["workspace"], [{"source_id": ids["source_id"], "title": "lunch.txt",
                                               "chunks": [{"chunk_id": ids["chunk_id"]}]}])
    graph.project_run({**rec1, "status": "PUBLISHED",
                       "scenarios": [{"id": "scn_A", "label": "Subscription"}, {"id": "scn_B", "label": "Per order"}],
                       "hypotheses": [{"id": "h1", "text": "Office workers would pay for a lunch subscription."}]})
    return rec1


async def _owner_checks(mcp, ids: dict, rec1: dict) -> None:
    listed = (await mcp.list_tools()).tools
    assert sorted(t.name for t in listed) == sorted(TOOL_NAMES) and set(EXTENDED) <= set(TOOL_NAMES)
    assert "check_claim_support" in TOOL_NAMES
    assert all(t.annotations and t.annotations.read_only_hint and not t.annotations.destructive_hint for t in listed)

    near = _data(await mcp.call_tool("get_genome_neighbors", {"run_id": ids["run1"]}))
    labels = {(n["label"], n["id"]) for n in near["nodes"]}
    published = {c["id"] for c in rec1["claims"] if c["support"] in ("SUPPORTED", "PARTIAL")}
    assert ("Study", ids["study"]) in labels and {i for lb, i in labels if lb == "Claim"} == published
    wide = _data(await mcp.call_tool("get_genome_neighbors", {"run_id": ids["run1"], "hops": 2, "limit": 30}))
    assert 0 < len(wide["nodes"]) <= 30
    chunk = _data(await mcp.call_tool("get_genome_neighbors", {"run_id": ids["run1"], "start_label": "Chunk",
                                                                "start_id": ids["chunk_id"]}))
    assert {"label": "Source", "id": ids["source_id"], "via": ["BELONGS_TO"]} in chunk["nodes"]
    too_far = await mcp.call_tool("get_genome_neighbors", {"run_id": ids["run1"], "hops": 3})
    assert too_far.is_error   # typed limits: no unbounded traversal
    bad_label = await mcp.call_tool("get_genome_neighbors", {"run_id": ids["run1"], "start_label": "Run) DETACH"})
    assert bad_label.is_error

    seg = _data(await mcp.call_tool("get_segment_hypotheses", {"run_id": ids["run1"]}))
    personas = {r["persona_id"] for r in rec1["responses"]}
    assert seg["projected"] and seg["segment"]["persona_count"] == len(personas) and seg["segment"]["synthetic"]
    assert seg["hypotheses"] == [{"id": "h1", "text": "Office workers would pay for a lunch subscription.",
                                  "status": "UNVALIDATED"}]
    unprojected = _data(await mcp.call_tool("get_segment_hypotheses", {"run_id": ids["run2"]}))
    assert unprojected == {"run_id": ids["run2"], "projected": False, "segment": None, "hypotheses": []}

    snap = _data(await mcp.call_tool("get_research_snapshot", {"run_id": ids["run1"]}))
    assert snap["run_id"] == ids["run1"] and snap["study_id"] == ids["study"] and snap["summary"]["seed"] == 1
    assert snap["stats_total"] == len(rec1["stats"]) and snap["synthetic"] is True
    small = _data(await mcp.call_tool("get_research_snapshot", {"run_id": ids["run1"], "max_stats": 1}))
    assert len(small["stats"]) == 1 and small["truncated"] is (len(rec1["stats"]) > 1)

    cmp = _data(await mcp.call_tool("compare_studies", {"study_id": ids["study"], "left_run_id": ids["run1"],
                                                         "right_run_id": ids["run2"]}))
    assert cmp["study_id"] == ids["study"] and (cmp["left_seed"], cmp["right_seed"]) == (1, 2)
    assert cmp["stats"] and {h["run_id"] for h in cmp["history"]} == {ids["run1"], ids["run2"]}

    check = _data(await mcp.call_tool("check_claim_support", {"run_id": ids["run1"], "claim_id": ids["shown"]}))
    assert check["type"] == "EVIDENCE" and check["support"] == "SUPPORTED" and check["evidence_backed"]
    [cite] = check["citations"]
    assert cite["resolved"] and cite["span"]["text"] == CHUNK_TEXT[:20] and cite["source_id"] == ids["source_id"]


async def _not_found_checks(mcp, ids: dict, *, stranger: bool) -> None:
    calls = [("get_genome_neighbors", {"run_id": ids["run1"]}),
             ("get_segment_hypotheses", {"run_id": ids["run1"]}),
             ("get_research_snapshot", {"run_id": ids["run1"]}),
             ("compare_studies", {"study_id": ids["study"], "left_run_id": ids["run1"], "right_run_id": ids["run2"]}),
             ("check_claim_support", {"run_id": ids["run1"], "claim_id": ids["shown"]})]
    if not stranger:   # the owner: missing ids, a withheld claim, a claim asked of the wrong run
        calls = [("get_research_snapshot", {"run_id": "run_doesnotexist"}),
                 ("compare_studies", {"study_id": ids["study"], "left_run_id": ids["run1"],
                                      "right_run_id": "run_doesnotexist"}),
                 ("check_claim_support", {"run_id": ids["run1"], "claim_id": ids["withheld"]}),
                 ("check_claim_support", {"run_id": ids["run2"], "claim_id": ids["shown"]}),
                 ("check_claim_support", {"run_id": ids["run1"], "claim_id": "clm_doesnotexist"})]
    for name, args in calls:
        result = await mcp.call_tool(name, args)
        assert result.is_error and "Not found." in _text(result), (name, args)
        assert ids["withheld"] not in _text(result) and "Everyone in Dhaka" not in _text(result)


def test_mcp_genome_analytics_and_claim_support_tools(baseline_sessions, disposable_database, monkeypatch,
                                                      tmp_path):
    from bebshax.graph.store import GraphStore
    monkeypatch.setenv("SOURCE_INGESTION_ENABLED", "true")
    apply_migrations(disposable_database)
    graph, lakehouse = GraphStore.from_env(), Lakehouse(str(tmp_path / "lake"))

    async def exercise(ids_box):
        async with baseline_sessions() as sessions, AsyncConnectionPool(disposable_database) as pool:
            queue = JobQueue(pool)
            app = _test_app(sessions)
            app.state.queue = queue
            worker = JobWorker(queue, handlers=default_handlers(session_factory=sessions, queue=queue),
                               kinds=("source.ingest",))
            ids = await _postgres_fixture(sessions, queue, app, worker)
            ids_box.append(ids)
            rec1 = await asyncio.to_thread(_project, ids, graph, lakehouse)

            tools = FakeTools(data=None).registry()
            verifier = app.state.token_verifier
            http = http_asgi(build_server(Backend(sessions=sessions, verifier=verifier, tools=tools,
                                                  graph=graph, lakehouse=lakehouse)), ["mcp"])

            def connect(token: str):
                client = httpx2.AsyncClient(transport=httpx2.ASGITransport(app=http), base_url="http://mcp",
                                            headers={"Authorization": f"Bearer {token}"})
                return Client(streamable_http_client("http://mcp/mcp", http_client=client))

            owner = _make_token(sub="mcpx-owner", email="mcpx-owner@example.com")
            stranger = _make_token(sub="mcpx-stranger", email="mcpx-stranger@example.com")
            async with http.router.lifespan_context(http):
                async with connect(owner) as mcp:
                    await _owner_checks(mcp, ids, rec1)
                    await _not_found_checks(mcp, ids, stranger=False)
                async with connect(stranger) as mcp:   # EV-07: another workspace's ids do not exist
                    await _not_found_checks(mcp, ids, stranger=True)

            async def stdio(**services):
                return Client(build_server(Backend(sessions=sessions, verifier=verifier, tools=tools,
                                                   stdio_token=owner, **services)))

            for services, phrase in (({}, "is not configured"),
                                     ({"graph": BrokenGraph(), "lakehouse": BrokenLakehouse(str(tmp_path))},
                                      "unavailable right now")):
                async with await stdio(**services) as mcp:
                    for name in EXTENDED:
                        args = ({"study_id": ids["study"], "left_run_id": ids["run1"], "right_run_id": ids["run2"]}
                                if name == "compare_studies" else {"run_id": ids["run1"]})
                        result = await mcp.call_tool(name, args)
                        assert result.is_error and "unavailable" in _text(result) and phrase in _text(result), name
                        assert "refused" not in _text(result) and "bucket" not in _text(result)
                    assert _data(await mcp.call_tool("get_brief", {"run_id": ids["run1"]}))["run_id"] == ids["run1"]
                    check = _data(await mcp.call_tool("check_claim_support",
                                                      {"run_id": ids["run1"], "claim_id": ids["shown"]}))
                    assert check["claim_id"] == ids["shown"]

    box: list[dict] = []
    try:
        asyncio.run(exercise(box))
    finally:
        if box:
            graph._run("MATCH (n {workspace_id: $ws}) DETACH DELETE n", ws=box[0]["workspace"])
        graph.close()

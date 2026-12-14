"""AX-BE-03 / AX-AI-02 on real Postgres + Neo4j: graph traversal supplies eligible chunks that full-text search
alone does not find, the Evidence Analyst receives them with their provenance, and the graph can neither leak
another workspace's chunks nor turn synthetic responses into evidence. Neo4j down → baseline search.
Needs DATABASE_URL and NEO4J_URI.
"""
from __future__ import annotations

import asyncio
import os
import sys
import uuid
from pathlib import Path

import httpx
import pytest
from langgraph.checkpoint.memory import InMemorySaver
from psycopg_pool import AsyncConnectionPool
from sqlalchemy import select

from bebshax.agents.fake_llm import FakeLLM
from bebshax.agents.ports import FakePublishGate, MemoryStore
from bebshax.agents.runner import ResearchRunner
from bebshax.agents.runtime import Deps
from bebshax.data.models import SourceChunk
from bebshax.domain.sources.search import PostgresEvidenceSearch, graph_assisted
from bebshax.jobs import JobQueue, JobWorker, apply_migrations, default_handlers
from bebshax.llm import Budget, Mode, RunContext
from bebshax.tools.fakes import FakeTools
from bebshax.tools.registry import Scope

pytestmark = pytest.mark.skipif(not os.environ.get("NEO4J_URI"), reason="NEO4J_URI is not set")
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_evidence_analyst_postgres import STUDY, _gateway, _test_app  # noqa: E402
from test_evidence_search import _auth, _ingest, _start_run, _upload  # noqa: E402
from test_run_lifecycle import _study  # noqa: E402

PRICE = ("Office workers in Dhaka report a usual lunch price of about 150 taka per meal. " * 40).strip()
HYGIENE = ("Hygiene of the kitchen was the most cited reason customers stopped ordering tiffin. " * 40).strip()
HOLIDAY = ("Many subscribers pause their tiffin plan during Eid holidays and village visits. " * 40).strip()


def test_graph_supplies_eligible_chunks_to_the_evidence_analyst(baseline_sessions, disposable_database, monkeypatch):
    from bebshax.graph.store import GraphStore
    monkeypatch.setenv("SOURCE_INGESTION_ENABLED", "true")
    apply_migrations(disposable_database)
    graph = GraphStore.from_env()
    graph.ensure_schema()

    async def exercise():
        async with baseline_sessions() as sessions, AsyncConnectionPool(disposable_database) as pool:
            queue = JobQueue(pool)
            app = _test_app(sessions)
            app.state.queue = queue
            worker = JobWorker(queue, handlers=default_handlers(session_factory=sessions, queue=queue),
                               kinds=("source.ingest",))
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test",
                                         headers=_auth(f"rag-{uuid.uuid4().hex[:6]}")) as client:
                ws = (await client.get("/v1/me")).json()["workspaces"][0]["id"]
                study = await _study(client, ws)
                survey = await _upload(client, study, "survey.txt", PRICE + "\n\n" + HYGIENE)
                notes = await _upload(client, study, "notes.txt", HOLIDAY)
                await _ingest(sessions, queue, worker, 2)
                run_id = await _start_run(client, study)
            async with sessions() as session:
                rows = (await session.execute(select(SourceChunk.id, SourceChunk.source_id, SourceChunk.text))).all()
            chunks = {r.id: (r.source_id, r.text) for r in rows if r.source_id in (survey, notes)}
            price = next(c for c, (s, t) in chunks.items() if "150 taka" in t)
            hygiene = next(c for c, (s, t) in chunks.items() if "Hygiene" in t)
            holiday = next(c for c, (s, t) in chunks.items() if "Eid" in t)

            graph.project_sources(ws, [{"source_id": s, "chunks": [{"chunk_id": c} for c, (src, _) in chunks.items() if src == s]}
                                       for s in (survey, notes)])
            prior = {"workspace_id": ws, "study_id": "std_prior", "run_id": f"run_P{uuid.uuid4().hex[:6]}", "mode": "FAKE",
                     "status": "PUBLISHED", "responses": [{"persona_id": "per_1", "scenario_id": "scn_A", "variant": "BASE",
                                                           "valid": True, "answers": []}],
                     "claims": [{"id": "clm_E1", "type": "EVIDENCE", "support": "SUPPORTED",
                                 "citations": [{"target_kind": "CHUNK", "target_id": price},
                                               {"target_kind": "CHUNK", "target_id": holiday}]},
                                {"id": "clm_S1", "type": "SYNTHETIC", "support": "SUPPORTED",
                                 "citations": [{"target_kind": "RESPONSE", "target_id": "per_1:scn_A:BASE"}]}]}
            graph.project_run(prior)
            other = f"ws_{uuid.uuid4().hex[:8]}"   # a foreign workspace whose graph links the same chunk id elsewhere
            graph.project_sources(other, [{"source_id": "src_ALIEN", "chunks": [{"chunk_id": price}, {"chunk_id": "chk_ALIEN"}]}])

            scope = Scope(workspace_id=ws, run_id=run_id)
            baseline = await PostgresEvidenceSearch(sessions)({"query": "lunch price Dhaka", "k": 8}, scope)
            assert {h["chunk_id"] for h in baseline["hits"]} == {price}            # search alone finds one chunk

            search = graph_assisted(PostgresEvidenceSearch(sessions), graph)
            out = await search({"query": "lunch price Dhaka", "k": 8}, scope)
            by = {h["chunk_id"]: h for h in out["hits"]}
            assert out["retrieval"]["graph"] == "USED"
            assert {hygiene, holiday} <= set(by) and "chk_ALIEN" not in by          # eligible graph chunks only
            assert by[holiday]["via"] == ["SUPPORTED_BY", "SUPPORTED_BY"] and by[hygiene]["via"] == ["BELONGS_TO", "BELONGS_TO"]
            assert by[hygiene]["text"] == chunks[hygiene][1]                         # text from Postgres
            assert all(not h["chunk_id"].startswith(("run_", "per_")) for h in out["hits"])

            store = MemoryStore()
            store.register_run(run_id, "FAKE")
            registry = FakeTools(store).registry()
            registry.impls["search_evidence"] = search
            llm = FakeLLM(search_script=[{"action": "SEARCH", "queries": ["lunch price Dhaka"], "reason": "Price."},
                                         {"action": "FINISH", "queries": [], "reason": "Enough."}])
            ctx = RunContext(run_id=run_id, mode=Mode.FAKE, budget=Budget(max_calls=400, max_tokens=10**8))
            deps = Deps(run_id=run_id, workspace_id=ws, gateway=_gateway(llm), llm_ctx=ctx, tools=registry,
                        store=store, data=store, gate=FakePublishGate())
            runner = ResearchRunner(deps, InMemorySaver())
            await runner.start({"mode": "FAKE", "seed": 7, "lang": "en", "persona_pack": "bn_in_proxy", "study": STUDY})
            await runner.approve()
            steps = {k: v["update"] for (rid, k), v in store._steps.items() if rid == run_id}
            refs = [c for k, v in steps.items() if k.startswith("evidence:0:search") for c in v["chunks"].values()]
            methods = {c["chunk_id"]: c.get("method") for c in refs}
            assert methods.get(hygiene) == "GRAPH" and methods.get(holiday) == "GRAPH"   # provenance stored
            assert all("text" not in c for c in refs)

            down = graph_assisted(PostgresEvidenceSearch(sessions), _DeadGraph())
            fallback = await down({"query": "lunch price Dhaka", "k": 8}, scope)
            assert fallback["retrieval"]["graph"] == "UNAVAILABLE" and {h["chunk_id"] for h in fallback["hits"]} == {price}
            graph._run("MATCH (n) WHERE n.workspace_id IN [$a, $b] DETACH DELETE n", a=ws, b=other)

    try:
        asyncio.run(exercise())
    finally:
        graph.close()


class _DeadGraph:
    def _run(self, *a, **k):
        raise ConnectionError("neo4j unavailable")

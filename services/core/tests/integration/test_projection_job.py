"""AX-INF-02 projection job on real Postgres + Neo4j + local Delta: a published Run in Postgres reaches the
graph and the lakehouse through the outbox; re-enqueueing is a no-op; newer versions make older rows STALE;
failures retry then stop with a code; a switched-off store keeps its rows PENDING; unpublished runs are refused."""
from __future__ import annotations

import asyncio
import contextlib
import os

import httpx
import pytest
from psycopg_pool import AsyncConnectionPool
from sqlalchemy import select, update

from bebshax.data.models import (Citation, Claim, PanelMember, PanelResponse, PanelStat, ProjectionOutbox, Run,
                                 Scenario, SourceChunk)
from bebshax.domain.projection import drain, enqueue_projection
from bebshax.jobs import JobQueue, JobWorker, apply_migrations, default_handlers
from test_demo_workspace_and_access import _test_app
from test_evidence_search import _auth, _ingest, _start_run, _upload
from test_run_lifecycle import _study

pytestmark = pytest.mark.skipif(not os.environ.get("NEO4J_URI"), reason="NEO4J_URI is not set")
DOC = "Office workers report a usual lunch price in Dhaka of about 150 taka per meal."


class Broken:
    def project_run(self, *a, **k):
        raise ConnectionError("store down")


async def _published_run(sessions, pool, owner):
    queue = JobQueue(pool)
    app = _test_app(sessions)
    app.state.queue = queue
    worker = JobWorker(queue, handlers=default_handlers(session_factory=sessions, queue=queue), kinds=("source.ingest",))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test",
                                 headers=_auth(owner)) as client:
        ws = (await client.get("/v1/me")).json()["workspaces"][0]["id"]
        study = await _study(client, ws)
        source = await _upload(client, study, "lunch.txt", DOC)
        await _ingest(sessions, queue, worker, 1)
        run_id = await _start_run(client, study)
    async with sessions.begin() as s:
        run = await s.scalar(select(Run).where(Run.id == run_id))
        scn = await s.scalar(select(Scenario.id).where(Scenario.study_id == run.study_id).limit(1))
        chunk = await s.scalar(select(SourceChunk.id).where(SourceChunk.source_id == source))
        base = {"workspace_id": ws, "run_id": run_id}
        s.add(PanelMember(**base, persona_id="per_1", pack_id=run.pack_id, rank=1, score=1.0, card={}, selection_meta={}))
        await s.flush()
        resp = PanelResponse(**base, study_id=run.study_id, persona_id="per_1", scenario_id=scn, variant="BASE",
                             answers=[{"question_id": "q1", "likert": 4}], valid=True)
        s.add_all([resp, PanelStat(**base, id="st_q1S0B", study_id=run.study_id, question_id="q1", scenario_id=scn,
                                   variant="BASE", kind="CI", n=1, value={"mean": 4.0, "lo": 4.0, "hi": 4.0, "level": 0.95}),
                   Claim(**base, id="clm_E1", type="EVIDENCE", section="EVIDENCE", text="Lunch costs about 150 taka.",
                         support="SUPPORTED", node="critic"),
                   Claim(**base, id="clm_S1", type="SYNTHETIC", section="PANEL", text="Panel liked plan A a lot.",
                         support="SUPPORTED", node="critic")])
        await s.flush()
        s.add_all([Citation(**base, claim_id="clm_E1", target_kind="CHUNK", target_id=chunk, char_start=0, char_end=10),
                   Citation(**base, claim_id="clm_S1", target_kind="RESPONSE", target_id=resp.id)])
        await s.execute(update(Run).where(Run.id == run_id).values(status="PUBLISHED"))
    return ws, run_id, chunk, scn


def test_outbox_drives_graph_and_lakehouse(baseline_sessions, disposable_database, tmp_path, monkeypatch):
    monkeypatch.setenv("SOURCE_INGESTION_ENABLED", "true")
    from bebshax.graph.store import GraphStore
    from bebshax.lakehouse.reads import snapshot
    from bebshax.lakehouse.store import Lakehouse

    apply_migrations(disposable_database)
    graph = GraphStore.from_env()
    graph.ensure_schema()
    lake = Lakehouse(str(tmp_path / "lake"))

    async def states(sessions, run_id):
        async with sessions() as s:
            rows = (await s.scalars(select(ProjectionOutbox).where(ProjectionOutbox.run_id == run_id)
                                    .order_by(ProjectionOutbox.target, ProjectionOutbox.source_version))).all()
            return [(r.target, r.source_version, r.state, r.attempts, r.error_code) for r in rows]

    async def exercise():
        async with baseline_sessions() as sessions, AsyncConnectionPool(disposable_database) as pool:
            ws, run_id, chunk, scn = await _published_run(sessions, pool, "proj-owner")
            for _ in range(2):                                  # same version twice → one row per target
                async with sessions.begin() as s:
                    await enqueue_projection(s, ws, run_id, 1)
            assert len(await states(sessions, run_id)) == 2

            # graph switched off: lakehouse projects, graph rows wait
            assert (await drain(sessions, lakehouse=lake))["DONE"] == 1
            assert [st[2] for st in await states(sessions, run_id)] == ["PENDING", "DONE"]
            snap = snapshot(lake, ws, run_id)
            assert snap["stats"][0]["stat_id"] == "st_q1S0B" and snap["synthetic"] is True

            # graph down: retried, then stopped with a code after the cap; the run itself is untouched
            for _ in range(2):
                await drain(sessions, graph=Broken(), max_attempts=2)
            assert (await states(sessions, run_id))[0][2:] == ("ERROR", 2, "GRAPH_FAILED")
            async with sessions() as s:
                assert await s.scalar(select(Run.status).where(Run.id == run_id)) == "PUBLISHED"

            # a newer version: older pending row goes STALE, newest projects into the real graph
            async with sessions.begin() as s:
                await enqueue_projection(s, ws, run_id, 2)
                await enqueue_projection(s, ws, run_id, 3)
            out = await drain(sessions, graph=graph, lakehouse=lake)
            assert out["STALE"] == 2 and out["DONE"] == 2
            supported = graph.edges_of(ws, "SUPPORTED_BY")
            assert ("clm_E1", chunk) in supported                          # evidence → its chunk
            assert all(a != "clm_S1" for a, _ in supported)                # synthetic claims never become evidence
            assert ("clm_S1", f"{run_id}:per_1:{scn}:BASE") in graph.edges_of(ws, "DERIVED_FROM")

            # an unpublished run is refused, not projected
            async with sessions.begin() as s:
                await s.execute(update(Run).where(Run.id == run_id).values(status="CANCELLED"))
                await enqueue_projection(s, ws, run_id, 4)
            assert (await drain(sessions, graph=graph, lakehouse=lake))["ERROR"] == 2
            assert {st[4] for st in await states(sessions, run_id) if st[1] == 4} == {"NOT_PUBLISHED"}
            assert await drain(sessions) == {"DONE": 0, "ERROR": 0, "STALE": 0, "RETRY": 0}   # nothing enabled
            graph._run("MATCH (n {workspace_id: $ws}) DETACH DELETE n", ws=ws)

    try:
        asyncio.run(exercise())
    finally:
        with contextlib.suppress(Exception):
            graph.close()


def test_projection_job_kind_drains_through_the_real_queue(baseline_sessions, disposable_database, tmp_path,
                                                           monkeypatch):
    from bebshax.domain.projection import PROJECTION_JOB_KIND
    from bebshax.lakehouse.reads import snapshot
    from bebshax.lakehouse.store import Lakehouse

    monkeypatch.setenv("SOURCE_INGESTION_ENABLED", "true")
    monkeypatch.setenv("BEBSHAX_LAKEHOUSE_ROOT", str(tmp_path / "lake"))
    apply_migrations(disposable_database)

    async def exercise():
        async with baseline_sessions() as sessions, AsyncConnectionPool(disposable_database) as pool:
            ws, run_id, _, _ = await _published_run(sessions, pool, "proj-job-owner")
            async with sessions.begin() as s:
                await enqueue_projection(s, ws, run_id, 1)
            queue = JobQueue(pool)
            await queue.enqueue(PROJECTION_JOB_KIND, {"limit": 10})
            worker = JobWorker(queue, handlers=default_handlers(session_factory=sessions, queue=queue),
                               kinds=(PROJECTION_JOB_KIND,))
            assert await worker.run_once()
            async with sessions() as s:
                done = (await s.scalars(select(ProjectionOutbox.state).where(ProjectionOutbox.run_id == run_id))).all()
            assert sorted(done) == ["DONE", "DONE"]
            assert snapshot(Lakehouse(str(tmp_path / "lake")), ws, run_id)["run_id"] == run_id
            from bebshax.graph.store import GraphStore
            g = GraphStore.from_env()
            try:
                assert g.count(ws, "Run") == 1
                g._run("MATCH (n {workspace_id: $ws}) DETACH DELETE n", ws=ws)
            finally:
                g.close()

    asyncio.run(exercise())

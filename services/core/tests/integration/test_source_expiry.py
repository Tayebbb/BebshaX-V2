"""Verify Source expiry through the worker, evidence tool, and persistence interfaces."""

import asyncio
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from psycopg_pool import AsyncConnectionPool
from sqlalchemy import func, select, update

from bebshax.data.models import (
    Brief, Citation, Claim, PersonaPack, Run, Source, SourceChunk, SourceIngestionRequest, SourceStagedUpload,
)
from bebshax.data.models.runs import ACTIVE_STATES
from bebshax.data.repository import WorkspaceRepository
from bebshax.domain.sources.dispatch import SOURCE_INGEST_JOB_KIND
from bebshax.domain.sources.expiry import expire_sources
from bebshax.domain.sources.search import PostgresEvidenceSearch
from bebshax.jobs import JobQueue, apply_migrations
from bebshax.jobs.handlers import default_handlers
from bebshax.jobs.worker import JobWorker
from bebshax.obs.health import create_app
from bebshax.tools.fakes import FakeTools
from bebshax.tools.registry import Scope

from test_demo_workspace_and_access import _test_app
from test_evidence_search import _auth, _ingest, _start_run, _upload
from test_run_lifecycle import _study
from test_run_persistence import _claim, _study as _persisted_study, _workspace
from test_source_ingestion_recovery import accepted_source


def test_worker_expires_sources_pinned_to_an_active_run(
    baseline_sessions, disposable_database, monkeypatch,
):
    monkeypatch.setenv("SOURCE_INGESTION_ENABLED", "true")
    monkeypatch.delenv("BEBSHAX_DISABLE_WORKER", raising=False)
    apply_migrations(disposable_database)

    async def exercise():
        async with baseline_sessions() as sessions, AsyncConnectionPool(disposable_database) as pool:
            queue = JobQueue(pool)
            api = _test_app(sessions)
            api.state.queue = queue
            worker = JobWorker(
                queue, handlers=default_handlers(session_factory=sessions, queue=queue), kinds=("source.ingest",),
            )
            registry = FakeTools(data=None).registry()
            registry.impls["search_evidence"] = PostgresEvidenceSearch(sessions)

            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=api), base_url="http://test", headers=_auth("source-owner"),
            ) as client:
                workspace = (await client.get("/v1/me")).json()["workspaces"][0]["id"]
                study = await _study(client, workspace)
                ready = await _upload(client, study, "old.txt", "picnic evidence")
                fresh = await _upload(client, study, "fresh.txt", "picnic receipts")
                failed = await _upload(client, study, "failed.txt", "")
                await _ingest(sessions, queue, worker, 3)
                pending = await _upload(client, study, "pending.txt", "unprocessed evidence")
                run = await _start_run(client, study)

                async def search():
                    result = await registry.call(
                        "search_evidence", {"query": "picnic"}, Scope(workspace, run), node="evidence_analyst",
                    )
                    return {hit["source_id"] for hit in result["hits"]}

                before = (await client.get(study + "/sources")).json()["items"]
                assert {item["id"]: item["status"] for item in before} == {
                    ready: "READY", fresh: "READY", failed: "FAILED", pending: "PENDING",
                }
                assert await search() == {ready, fresh}
                async with sessions.begin() as session:
                    await session.execute(
                        update(Source).where(Source.id.in_([ready, failed, pending])).values(
                            created_at=func.now() - func.make_interval(0, 0, 0, 30),
                        )
                    )
                assert await search() == {fresh}

                production = create_app()
                async with production.router.lifespan_context(production):
                    async with asyncio.timeout(3):
                        # The API exposes the sweep outcome through polling.
                        while (await client.get(study + "/sources")).json()["items"] != [  # noqa: ASYNC110
                            item for item in before if item["id"] == fresh
                        ]:
                            await asyncio.sleep(0.02)

                assert await search() == {fresh}
                async with sessions() as session:
                    persisted = await WorkspaceRepository(session, workspace).get(Run, id=run)
                    assert persisted["status"] in ACTIVE_STATES
                    assert set(persisted["study_snapshot"]["ready_source_ids"]) == {ready, fresh}

    asyncio.run(exercise())


def test_source_retention_boundary_preserves_published_citation_metadata(baseline_sessions):
    async def exercise():
        async with baseline_sessions() as sessions:
            async with sessions.begin() as session:
                workspace = await _workspace(session, "Source retention")
                repo = WorkspaceRepository(session, workspace)
                study, _, snapshot = await _persisted_study(repo, "Published Study")
                pack = await session.scalar(select(PersonaPack.id).where(PersonaPack.slug == "usa"))
                sources = {
                    status: (await repo.add(Source, study_id=study, kind="FILE", title=status, status=status))["id"]
                    for status in ("PENDING", "READY", "FAILED")
                }
                source = sources["READY"]
                pending = sources["PENDING"]
                chunk = await repo.add(
                    SourceChunk, source_id=source, ordinal=0, text="Market evidence", char_start=0, char_end=15,
                )
                await repo.add(SourceStagedUpload, source_id=pending, content_type="text/plain", content=b"Staged")
                for source_id in sources.values():
                    await repo.add(
                        SourceIngestionRequest, source_id=source_id, idempotency_key=f"source-ingest:{source_id}",
                    )
                snapshot["ready_source_ids"] = [source]
                attached_at = datetime(2025, 1, 1, tzinfo=timezone.utc)
                await session.execute(
                    update(Source).where(Source.id.in_(sources.values())).values(created_at=attached_at)
                )
                run = await repo.add(
                    Run, study_id=study, study_snapshot=snapshot, pack_id=pack, mode="FAKE",
                    status="PUBLISHED", seed=42, budget={}, usage={}, terminal_at=attached_at,
                )
                claim = await _claim(repo, run["id"], "Original published wording")
                citation = await repo.add(
                    Citation, run_id=run["id"], claim_id=claim["id"], target_kind="CHUNK",
                    target_id=chunk["id"], char_start=0, char_end=6,
                )
                brief = await repo.add(
                    Brief, run_id=run["id"], study_id=study, sections={"EVIDENCE": [claim["id"]]},
                    validation_plan=[], claim_counts={"SUPPORTED": 1}, disclaimer="Simulation",
                    attribution="CC BY 4.0", published_at=attached_at,
                )

            deadline = datetime(2025, 1, 31, tzinfo=timezone.utc)
            async with sessions.begin() as session:
                assert await expire_sources(session, now=deadline - timedelta(microseconds=1)) == 0
            async with sessions.begin() as session:
                assert await expire_sources(session, now=deadline) == 3
            async with sessions.begin() as session:
                assert await expire_sources(session, now=deadline) == 0
                repo = WorkspaceRepository(session, workspace)
                assert await repo.list(Source, study_id=study) == []
                assert await repo.list(SourceStagedUpload) == []
                assert await repo.list(SourceIngestionRequest) == []
                assert await repo.get(Run, id=run["id"]) == run
                assert await repo.get(Brief, id=brief["id"]) == brief
                assert await repo.get(Claim, id=claim["id"]) == claim
                assert await repo.get(Citation, id=citation["id"]) == citation
                assert await repo.get(SourceChunk, id=citation["target_id"]) is None

    asyncio.run(exercise())


@pytest.mark.parametrize("expire_first", [True, False])
def test_source_expiry_and_in_flight_ingestion_leave_no_evidence(
    baseline_sessions, disposable_database, monkeypatch, expire_first,
):
    monkeypatch.setenv("SOURCE_INGESTION_ENABLED", "true")
    apply_migrations(disposable_database)

    async def exercise():
        async with (
            baseline_sessions() as sessions,
            accepted_source(sessions, disposable_database) as (client, queue, sources_url, source_id),
        ):
            handlers = default_handlers(session_factory=sessions, queue=queue)
            worker = JobWorker(queue, handlers, kinds=(SOURCE_INGEST_JOB_KIND,))
            before_commit = asyncio.Event()
            resume = asyncio.Event()
            fence_lease = queue.fence_lease

            async def pause_before_commit(session, job_id, attempt):
                before_commit.set()
                await resume.wait()
                return await fence_lease(session, job_id, attempt)

            monkeypatch.setattr(queue, "fence_lease", pause_before_commit)
            workspace = (await client.get("/v1/me")).json()["workspaces"][0]["id"]
            async with sessions() as session:
                accepted = await WorkspaceRepository(session, workspace).get(Source, id=source_id)
            deadline = accepted["created_at"] + timedelta(days=30)

            async with asyncio.timeout(5), asyncio.TaskGroup() as tasks:
                in_flight = tasks.create_task(worker.run_once())
                await before_commit.wait()
                if expire_first:
                    async with sessions.begin() as session:
                        assert await expire_sources(session, now=deadline) == 1
                resume.set()
                assert await in_flight

            job = await queue.get_by_idempotency_key(f"source-ingest:{source_id}")
            assert job.status == "succeeded"
            if not expire_first:
                source, = (await client.get(sources_url)).json()["items"]
                assert source["status"] == "READY"
                async with sessions.begin() as session:
                    repo = WorkspaceRepository(session, workspace)
                    assert await repo.list(SourceChunk, source_id=source_id)
                    assert await expire_sources(session, now=deadline) == 1
            assert (await client.get(sources_url)).json()["items"] == []
            async with sessions.begin() as session:
                repo = WorkspaceRepository(session, workspace)
                for model in (SourceChunk, SourceStagedUpload, SourceIngestionRequest):
                    assert await repo.list(model, source_id=source_id) == []
                assert await expire_sources(session, now=deadline) == 0

    asyncio.run(exercise())

"""Verify persisted evidence retrieval through the Evidence Analyst tool registry."""
from __future__ import annotations

import asyncio

import httpx
import pytest
from psycopg_pool import AsyncConnectionPool
from sqlalchemy import func, select, update

from bebshax.data.models import Run, Source
from bebshax.domain.sources.dispatch import reconcile_pending_source_dispatches
from bebshax.domain.sources.search import PostgresEvidenceSearch
from bebshax.jobs import JobQueue, apply_migrations
from bebshax.jobs.handlers import default_handlers
from bebshax.jobs.worker import JobWorker
from bebshax.tools.fakes import FakeTools
from bebshax.tools.registry import Scope

from test_demo_workspace_and_access import _make_token, _test_app
from test_run_lifecycle import _mutate, _study


def _auth(user):
    return {"Authorization": "Bearer " + _make_token(sub=user, email=f"{user}@example.com")}


async def _upload(client, study, title, document):
    result = await client.post(f"{study}/sources", files={"file": (title, document.encode(), "text/plain")})
    assert result.status_code == 202, result.text
    return result.json()["id"]


async def _ingest(sessions, queue, worker, count):
    async with sessions.begin() as session:
        assert await reconcile_pending_source_dispatches(session, queue) == count
    for _ in range(count):
        assert await worker.run_once()


async def _start_run(client, study):
    result = await _mutate(client, f"{study}/runs", {"mode": "FAKE", "seed": 42})
    assert result.status_code == 202, result.text
    return result.json()["id"]


@pytest.mark.parametrize(("query", "can_search"), [("PICNIC", True), ("PICNIC\x00", False), ("PICNIC\ud800", False)])
def test_evidence_analyst_searches_ingested_source(
    baseline_sessions, disposable_database, monkeypatch, query, can_search,
):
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
                transport=httpx.ASGITransport(app=app), base_url="http://test", headers=_auth("evidence-owner"),
            ) as client:
                workspace = (await client.get("/v1/me")).json()["workspaces"][0]["id"]
                study = await _study(client, workspace)
                document = "আগের অংশ 😀\n\n" + "ক" * 4000 + "\n\nবাংলা picnic prices"
                source = await _upload(client, study, "evidence.txt", document)
                await _ingest(sessions, queue, worker, 1)

                run = await _start_run(client, study)
                registry = FakeTools(data=None).registry()
                registry.impls["search_evidence"] = PostgresEvidenceSearch(sessions)
                result = await registry.call(
                    "search_evidence", {"query": query, "k": 1}, Scope(workspace, run), node="evidence_analyst",
                )
                if not can_search:
                    assert result == {"hits": []}
                    return
                hit, = result["hits"]
                assert hit["source_id"] == source
                assert hit["text"] == "\n\nবাংলা picnic prices"
                assert (hit["char_start"], hit["char_end"]) == (4012, 4033)
                assert hit["score"] > 0

    asyncio.run(exercise())


def test_search_limits_hits_to_current_pinned_sources(baseline_sessions, disposable_database, monkeypatch):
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
            registry = FakeTools(data=None).registry()
            registry.impls["search_evidence"] = PostgresEvidenceSearch(sessions)

            async def search(workspace, run, **args):
                return (await registry.call(
                    "search_evidence", {"query": "picnic", **args}, Scope(workspace, run), node="evidence_analyst",
                ))["hits"]

            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test", headers=_auth("evidence-owner"),
            ) as client:
                workspace = (await client.get("/v1/me")).json()["workspaces"][0]["id"]
                study = await _study(client, workspace)
                other_study = await _study(client, workspace)
                eligible = [
                    await _upload(client, study, "a.txt", "picnic expenses"),
                    await _upload(client, study, "b.txt", "picnic receipts"),
                ]
                expired = await _upload(client, study, "expired.txt", "picnic picnic picnic expired")
                deleted = await _upload(client, study, "deleted.txt", "picnic picnic picnic deleted")
                same_workspace = await _upload(client, other_study, "other-study.txt", "picnic picnic picnic other")
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app), base_url="http://test", headers=_auth("other-owner"),
                ) as other:
                    foreign_workspace = (await other.get("/v1/me")).json()["workspaces"][0]["id"]
                    foreign_study = await _study(other, foreign_workspace)
                    foreign_source = await _upload(other, foreign_study, "foreign.txt", "picnic picnic picnic foreign")
                await _ingest(sessions, queue, worker, 6)

                pending = await _upload(client, study, "pending.txt", "picnic picnic picnic pending")
                run = await _start_run(client, study)
                later = await _upload(client, study, "later.txt", "picnic picnic picnic later")
                await _ingest(sessions, queue, worker, 2)
                current_run = await client.get(f"/v1/runs/{run}")
                cancelled = await _mutate(client, f"/v1/runs/{run}:cancel", etag=current_run.headers["ETag"])
                assert cancelled.status_code == 202, cancelled.text
                assert (await client.delete(f"/v1/sources/{deleted}")).status_code == 204

                async with sessions.begin() as session:
                    await session.execute(update(Source).where(Source.id == expired).values(
                        created_at=func.now() - func.make_interval(0, 0, 0, 30),
                    ))

                hits = await search(workspace, run)
                assert {hit["source_id"] for hit in hits} == set(eligible)
                assert await search(workspace, run, k=1) == hits[:1]
                assert [hit["chunk_id"] for hit in hits] == sorted(
                    (hit["chunk_id"] for hit in hits), reverse=True,
                )
                assert await search(foreign_workspace, run) == []
                assert await search(workspace, run, source_ids=[pending, later, deleted, expired]) == []
                assert await search(workspace, run, source_ids=[]) == []
                assert await search(workspace, run, k=1, source_ids=[hits[-1]["source_id"], foreign_source]) == hits[-1:]

                async with sessions.begin() as session:
                    snapshot = (await session.execute(select(Run.study_snapshot).where(Run.id == run))).scalar_one()
                    assert set(snapshot["ready_source_ids"]) == {*eligible, expired, deleted}
                    snapshot["ready_source_ids"] += [same_workspace, foreign_source]
                    await session.execute(update(Run).where(Run.id == run).values(study_snapshot=snapshot))
                assert await search(workspace, run) == hits

                async with sessions.begin() as session:
                    await session.execute(update(Source).where(Source.id == hits[0]["source_id"]).values(status="FAILED"))
                assert await search(workspace, run, k=1) == hits[1:]

                for pins in ([], None):
                    if pins is None:
                        snapshot.pop("ready_source_ids")
                    else:
                        snapshot["ready_source_ids"] = pins
                    async with sessions.begin() as session:
                        await session.execute(update(Run).where(Run.id == run).values(study_snapshot=snapshot))
                    assert await search(workspace, run) == []

    asyncio.run(exercise())

"""Exercise interrupted Source ingestion through the authenticated API and Postgres worker."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

import httpx
import psycopg
import pytest
from psycopg_pool import AsyncConnectionPool

from bebshax.domain.sources.dispatch import SOURCE_INGEST_JOB_KIND, reconcile_pending_source_dispatches
from bebshax.jobs import JobQueue, apply_migrations
from bebshax.jobs.handlers import default_handlers
from bebshax.jobs.worker import JobWorker
from bebshax.obs.health import create_app

from test_demo_workspace_and_access import _make_token, _test_app
from test_run_lifecycle import _study


@asynccontextmanager
async def accepted_source(sessions, dsn):
    app = _test_app(sessions)
    auth = {"Authorization": "Bearer " + _make_token(sub="source-owner", email="source@example.com")}
    async with (
        AsyncConnectionPool(dsn) as pool,
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test", headers=auth) as client,
    ):
        workspace = (await client.get("/v1/me")).json()["workspaces"][0]["id"]
        study = await _study(client, workspace)
        sources_url = study + "/sources"
        accepted = await client.post(sources_url, files={"file": ("notes.txt", "Durable evidence", "text/plain")})
        assert accepted.status_code == 202, accepted.text
        source_id = accepted.json()["id"]
        queue = JobQueue(pool)
        async with sessions.begin() as session:
            assert await reconcile_pending_source_dispatches(session, queue) == 1
        yield client, queue, sources_url, source_id


def test_worker_restart_recovers_a_crash_on_the_final_ingestion_attempt(
    baseline_sessions, disposable_database, monkeypatch,
):
    monkeypatch.setenv("SOURCE_INGESTION_ENABLED", "true")
    monkeypatch.delenv("BEBSHAX_DISABLE_WORKER", raising=False)
    apply_migrations(disposable_database)

    async def exercise():
        async with (
            baseline_sessions() as sessions,
            accepted_source(sessions, disposable_database) as (client, queue, sources_url, source_id),
        ):
            while True:
                job = await queue.claim(kinds=(SOURCE_INGEST_JOB_KIND,))
                assert job is not None
                requeued, failed = await queue.recover_stale_jobs(stale_after_s=0, base_backoff_s=0)
                if job.attempts == job.max_attempts:
                    assert (requeued, failed) == (0, 1)
                    break
                assert (requeued, failed) == (1, 0)
            assert (await queue.get(job.id)).status == "failed"
            assert (await client.get(sources_url)).json()["items"][0]["status"] == "PENDING"

            # A new production worker must reconcile the terminal job even though no handler ran.
            app = create_app()
            async with app.router.lifespan_context(app):
                async with asyncio.timeout(3):
                    while True:
                        source, = (await client.get(sources_url)).json()["items"]
                        if source["status"] == "FAILED":
                            break
                        await asyncio.sleep(0.02)
            assert source["id"] == source_id
            assert source["error_message"] == "Source ingestion could not be completed."
            with psycopg.connect(disposable_database) as conn:
                assert conn.execute("SELECT count(*) FROM source_chunk").fetchone() == (0,)
                assert conn.execute("SELECT count(*) FROM source_staged_upload").fetchone() == (0,)

    asyncio.run(exercise())


def test_temporary_write_failure_keeps_upload_available_for_retry(
    baseline_sessions, disposable_database, monkeypatch,
):
    monkeypatch.setenv("SOURCE_INGESTION_ENABLED", "true")
    apply_migrations(disposable_database)

    async def exercise():
        async with (
            baseline_sessions() as sessions,
            accepted_source(sessions, disposable_database) as (client, queue, sources_url, source_id),
        ):
            handlers = default_handlers(session_factory=sessions, queue=queue)
            worker = JobWorker(queue, handlers, kinds=(SOURCE_INGEST_JOB_KIND,), base_backoff_s=0)
            with psycopg.connect(disposable_database) as conn:
                conn.execute("""
                    CREATE FUNCTION fail_chunk_write() RETURNS trigger LANGUAGE plpgsql AS $$
                    BEGIN
                        RAISE EXCEPTION 'temporary write failure' USING ERRCODE = '40001';
                    END $$;
                    CREATE TRIGGER fail_chunk_write AFTER INSERT ON source_chunk
                    FOR EACH ROW EXECUTE FUNCTION fail_chunk_write();
                """)
            assert await worker.run_once()
            job = await queue.get_by_idempotency_key(f"source-ingest:{source_id}")
            assert (job.status, job.attempts) == ("queued", 1)
            assert (await client.get(sources_url)).json()["items"][0]["status"] == "PENDING"
            with psycopg.connect(disposable_database) as conn:
                assert conn.execute("SELECT content FROM source_staged_upload").fetchone() == (b"Durable evidence",)
                assert conn.execute("SELECT count(*) FROM source_chunk").fetchone() == (0,)
                conn.execute("DROP TRIGGER fail_chunk_write ON source_chunk")

            assert await worker.run_once()
            assert await worker.run_once() is False
            job = await queue.get(job.id)
            assert (job.status, job.attempts) == ("succeeded", 2)
            source, = (await client.get(sources_url)).json()["items"]
            assert (source["status"], source["error_message"]) == ("READY", None)
            with psycopg.connect(disposable_database) as conn:
                assert conn.execute("SELECT count(*) FROM source_staged_upload").fetchone() == (0,)
                assert conn.execute("SELECT text FROM source_chunk").fetchall() == [("Durable evidence",)]

    asyncio.run(exercise())


@pytest.mark.parametrize("interruption", ["delete_before_commit", "delete_after_commit", "lease_recovery"])
def test_interrupted_worker_respects_source_and_lease_at_commit(
    baseline_sessions, disposable_database, monkeypatch, interruption,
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

            async def pause_first_attempt(session, job_id, attempt):
                if attempt == 1:
                    before_commit.set()
                    await resume.wait()
                return await fence_lease(session, job_id, attempt)

            monkeypatch.setattr(queue, "fence_lease", pause_first_attempt)
            async with asyncio.timeout(5), asyncio.TaskGroup() as tasks:
                in_flight = tasks.create_task(worker.run_once())
                await before_commit.wait()
                if interruption == "delete_before_commit":
                    assert (await client.delete(f"/v1/sources/{source_id}")).status_code == 204
                elif interruption == "lease_recovery":
                    assert await queue.recover_stale_jobs(stale_after_s=0, base_backoff_s=0) == (1, 0)
                resume.set()
                assert await in_flight

            job = await queue.get_by_idempotency_key(f"source-ingest:{source_id}")
            if interruption == "lease_recovery":
                assert job.status == "queued"
                assert (await client.get(sources_url)).json()["items"][0]["status"] == "PENDING"
                assert await worker.run_once()
                assert (await client.get(sources_url)).json()["items"][0]["status"] == "READY"
                expected_chunks = [("Durable evidence",)]
            else:
                assert job.status == "succeeded"
                if interruption == "delete_after_commit":
                    assert (await client.get(sources_url)).json()["items"][0]["status"] == "READY"
                    assert (await client.delete(f"/v1/sources/{source_id}")).status_code == 204
                assert (await client.get(sources_url)).json()["items"] == []
                expected_chunks = []

            with psycopg.connect(disposable_database) as conn:
                assert conn.execute("SELECT text FROM source_chunk").fetchall() == expected_chunks
                assert conn.execute("SELECT count(*) FROM source_staged_upload").fetchone() == (0,)

    asyncio.run(exercise())

"""Postgres integration tests for the INF-05 job queue, worker, and FastAPI lifespan.

Requires a dedicated test Postgres database via DATABASE_URL (whose database name
ends with `_test`, as configured by `make test-integration`). Refuses to run
destructive TRUNCATE/rollback operations against non-test databases unless
`BEBSHAX_ALLOW_DESTRUCTIVE_TESTS=1` is explicitly set.
"""

from __future__ import annotations

import asyncio
import os
import time
import uuid
from contextlib import asynccontextmanager
from typing import AsyncIterator

import psycopg
from psycopg.conninfo import conninfo_to_dict
import pytest
from fastapi.testclient import TestClient
from psycopg_pool import AsyncConnectionPool

from bebshax.jobs import (
    DEFAULT_JOB_KIND,
    CancelCheck,
    Job,
    JobCancelledError,
    JobQueue,
    JobWorker,
    apply_migrations,
    default_handlers,
    rollback_migrations,
)
from bebshax.obs.health import create_app

DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
ALLOWED_CLAIM_LABELS = {"EVIDENCE", "SYNTHETIC", "ASSUMPTION", "REPLAY"}


def _is_safe_test_db(dsn: str) -> bool:
    if os.environ.get("BEBSHAX_ALLOW_DESTRUCTIVE_TESTS", "").strip() == "1":
        return True
    try:
        dbname = str(conninfo_to_dict(dsn).get("dbname") or "")
    except Exception:
        return False
    return dbname.endswith("_test")


pytestmark = [
    pytest.mark.skipif(
        not DATABASE_URL,
        reason="DATABASE_URL is not set; run against isolated Compose test DB (make test-integration)",
    ),
    pytest.mark.skipif(
        bool(DATABASE_URL) and not _is_safe_test_db(DATABASE_URL),
        reason="Refusing destructive integration tests on non-*_test database; use `make test-integration` or set BEBSHAX_ALLOW_DESTRUCTIVE_TESTS=1",
    ),
]


@asynccontextmanager
async def _clean_queue() -> AsyncIterator[JobQueue]:
    apply_migrations(DATABASE_URL)
    with psycopg.connect(DATABASE_URL, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute("TRUNCATE TABLE jobs")

    pool = AsyncConnectionPool(conninfo=DATABASE_URL, min_size=2, max_size=8, open=False)
    await pool.open(wait=True)
    try:
        yield JobQueue(pool)
    finally:
        await pool.close()


def test_enqueue_claim_succeed_with_research_runner():
    async def _run() -> None:
        async with _clean_queue() as queue:
            job = await queue.enqueue(
                DEFAULT_JOB_KIND,
                {"lang": "en", "seed": 42, "study": {"title": "INF-05 queue test"}},
            )
            assert job.status == "queued"
            assert job.attempts == 0
            assert job.max_attempts == 3

            worker = JobWorker(queue=queue, handlers=default_handlers())
            processed = await worker.run_once()
            assert processed is True

            stored = await queue.get(job.id)
            assert stored is not None
            assert stored.status == "succeeded"
            assert stored.attempts == 1
            assert stored.locked_at is None
            assert stored.last_error is None
            assert stored.result is not None
            assert stored.result["mode"] == "FAKE"
            assert stored.result["status"] == "PUBLISHED"
            assert len(stored.result["claims"]) > 0
            for claim in stored.result["claims"]:
                assert claim["type"] in ALLOWED_CLAIM_LABELS

    asyncio.run(_run())


def test_failure_retries_with_backoff_then_marks_failed():
    async def _run() -> None:
        async with _clean_queue() as queue:
            attempts_seen: list[int] = []

            async def always_fail(job: Job) -> dict:
                attempts_seen.append(job.attempts)
                raise RuntimeError(f"boom on attempt {job.attempts}")

            job = await queue.enqueue("test.flaky", {"x": 1}, max_attempts=3)
            worker = JobWorker(
                queue=queue,
                handlers={"test.flaky": always_fail},
                base_backoff_s=5.0,
                max_backoff_s=60.0,
            )

            # Attempt 1 -> fails and requeues with backoff in the future
            assert await worker.run_once() is True
            after_1 = await queue.get(job.id)
            assert after_1 is not None
            assert after_1.status == "queued"
            assert after_1.attempts == 1
            assert after_1.locked_at is None
            assert after_1.last_error is not None and "boom on attempt 1" in after_1.last_error
            assert after_1.run_after > after_1.updated_at

            # Cannot be claimed immediately while in backoff window
            assert await queue.claim() is None

            # Fast-forward run_after to simulate backoff expiring -> Attempt 2
            async with queue._pool.connection() as conn:
                async with conn.cursor() as cur:
                    await cur.execute(
                        "UPDATE jobs SET run_after = NOW() - INTERVAL '1 second' WHERE id = %s",
                        (job.id,),
                    )
                await conn.commit()

            assert await worker.run_once() is True
            after_2 = await queue.get(job.id)
            assert after_2 is not None
            assert after_2.status == "queued"
            assert after_2.attempts == 2
            assert after_2.last_error is not None and "boom on attempt 2" in after_2.last_error

            # Fast-forward run_after -> Attempt 3 (final) -> terminal failed
            async with queue._pool.connection() as conn:
                async with conn.cursor() as cur:
                    await cur.execute(
                        "UPDATE jobs SET run_after = NOW() - INTERVAL '1 second' WHERE id = %s",
                        (job.id,),
                    )
                await conn.commit()

            assert await worker.run_once() is True
            after_3 = await queue.get(job.id)
            assert after_3 is not None
            assert after_3.status == "failed"
            assert after_3.attempts == 3
            assert after_3.locked_at is None
            assert after_3.last_error is not None and "boom on attempt 3" in after_3.last_error
            assert attempts_seen == [1, 2, 3]

            # No longer claimable
            assert await queue.claim() is None

    asyncio.run(_run())


def test_two_workers_never_claim_the_same_job():
    async def _run() -> None:
        async with _clean_queue() as queue:
            # Part 1: Direct concurrent claim race on a single job
            single = await queue.enqueue("test.race", {"n": 0})
            r1, r2 = await asyncio.gather(queue.claim(), queue.claim())
            claimed = [r for r in (r1, r2) if r is not None]
            assert len(claimed) == 1
            assert claimed[0].id == single.id
            await queue.complete(single.id, {"ok": True})

            # Part 2: Four concurrent workers draining 12 jobs — zero duplicate executions
            total_jobs = 12
            enqueued_ids: set[uuid.UUID] = set()
            for i in range(total_jobs):
                j = await queue.enqueue("test.concurrent", {"idx": i})
                enqueued_ids.add(j.id)

            executed: list[uuid.UUID] = []

            async def slow_handler(job: Job) -> dict:
                await asyncio.sleep(0.05)
                executed.append(job.id)
                return {"idx": job.payload["idx"]}

            workers = [
                JobWorker(queue=queue, handlers={"test.concurrent": slow_handler}, poll_interval_s=0.02)
                for _ in range(4)
            ]

            async def drain(w: JobWorker) -> None:
                while await w.run_once():
                    pass

            await asyncio.gather(*(drain(w) for w in workers))

            assert len(executed) == total_jobs
            assert set(executed) == enqueued_ids

            for jid in enqueued_ids:
                row = await queue.get(jid)
                assert row is not None
                assert row.status == "succeeded"
                assert row.attempts == 1

    asyncio.run(_run())


def test_recover_stale_running_jobs():
    async def _run() -> None:
        async with _clean_queue() as queue:
            retryable = await queue.enqueue("test.stale", {"case": "retry"}, max_attempts=3)
            exhausted = await queue.enqueue("test.stale", {"case": "exhaust"}, max_attempts=1)

            c1 = await queue.claim()
            c2 = await queue.claim()
            assert c1 is not None and c2 is not None
            assert {c1.id, c2.id} == {retryable.id, exhausted.id}

            # Backdate locked_at to simulate crashed worker
            async with queue._pool.connection() as conn:
                async with conn.cursor() as cur:
                    await cur.execute(
                        "UPDATE jobs SET locked_at = NOW() - INTERVAL '10 minutes' WHERE id IN (%s, %s)",
                        (retryable.id, exhausted.id),
                    )
                await conn.commit()

            requeued, failed = await queue.recover_stale_jobs(stale_after_s=60.0, base_backoff_s=1.0)
            assert (requeued, failed) == (1, 1)

            r_row = await queue.get(retryable.id)
            e_row = await queue.get(exhausted.id)
            assert r_row is not None and r_row.status == "queued" and r_row.locked_at is None
            assert r_row.last_error is not None and "stale" in r_row.last_error.lower()
            assert e_row is not None and e_row.status == "failed" and e_row.locked_at is None

            # Reclaim retryable on attempt 2; expired attempt 1 must be fenced out
            async with queue._pool.connection() as conn:
                async with conn.cursor() as cur:
                    await cur.execute(
                        "UPDATE jobs SET run_after = NOW() - INTERVAL '1 second' WHERE id = %s",
                        (retryable.id,),
                    )
                await conn.commit()

            reclaimed = await queue.claim()
            assert reclaimed is not None and reclaimed.id == retryable.id and reclaimed.attempts == 2
            assert await queue.refresh_lock(retryable.id, attempt=1) is False
            assert await queue.complete(retryable.id, {"stale": True}, attempt=1) is False
            assert await queue.fail(retryable.id, "stale fail", attempt=1) is None
            assert await queue.complete(retryable.id, {"fresh": True}, attempt=2) is True
            final_row = await queue.get(retryable.id)
            assert final_row is not None and final_row.status == "succeeded" and final_row.result == {"fresh": True}

    asyncio.run(_run())


def test_app_lifespan_auto_migrates_starts_worker_and_processes_job(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", DATABASE_URL)
    monkeypatch.setenv("BEBSHAX_MODE", "FAKE")
    monkeypatch.delenv("BEBSHAX_DISABLE_WORKER", raising=False)

    # Start from a clean unmigrated DB (rolling back twice verifies idempotent rollback on unmigrated DB)
    rollback_migrations(DATABASE_URL)
    rollback_migrations(DATABASE_URL)
    raw_app = create_app()
    client_no_lifespan = TestClient(raw_app)
    r_before = client_no_lifespan.get("/readyz")
    assert r_before.status_code == 503
    assert r_before.json()["checks"]["migrations"]["ok"] is False

    # Entering TestClient context runs lifespan: auto-migrates + starts in-process worker
    with TestClient(create_app()) as client:
        h = client.get("/healthz")
        assert h.status_code == 200
        assert h.json()["worker"] == "running"

        r = client.get("/readyz")
        assert r.status_code == 200
        body = r.json()
        assert body["status"] == "ready"
        assert body["checks"]["database"]["ok"] is True
        assert body["checks"]["migrations"]["ok"] is True

        # Insert a job directly into Postgres and wait for the background worker to complete it
        job_id = uuid.uuid4()
        with psycopg.connect(DATABASE_URL, autocommit=True) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO jobs (id, kind, payload, status, max_attempts)
                    VALUES (%s, %s, %s::jsonb, 'queued', 3)
                    """,
                    (job_id, DEFAULT_JOB_KIND, '{"lang": "en", "seed": 42}'),
                )

        deadline = time.monotonic() + 30.0
        status = "queued"
        result = None
        while time.monotonic() < deadline:
            with psycopg.connect(DATABASE_URL) as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT status, result FROM jobs WHERE id = %s", (job_id,))
                    row = cur.fetchone()
            if row and row[0] in ("succeeded", "failed"):
                status, result = row[0], row[1]
                break
            time.sleep(0.25)

        assert status == "succeeded"
        assert result is not None
        assert result["status"] == "PUBLISHED"
        assert result["mode"] == "FAKE"


def test_enqueue_idempotency_key_and_run_id():
    async def _run() -> None:
        async with _clean_queue() as queue:
            first = await queue.enqueue(
                DEFAULT_JOB_KIND,
                {"lang": "en", "seed": 1},
                idempotency_key="req-study-001",
                run_id="run_abc123",
            )
            second = await queue.enqueue(
                DEFAULT_JOB_KIND,
                {"lang": "bn", "seed": 99},
                idempotency_key="req-study-001",
                run_id="run_different",
            )
            assert second.id == first.id
            assert second.idempotency_key == "req-study-001"
            assert second.run_id == "run_abc123"
            assert second.payload == {"lang": "en", "seed": 1}

            # Nullable idempotency_key allows multiple distinct jobs without keys
            a = await queue.enqueue(DEFAULT_JOB_KIND, {"n": 1}, run_id="run_no_key_1")
            b = await queue.enqueue(DEFAULT_JOB_KIND, {"n": 2}, run_id="run_no_key_2")
            assert a.id != b.id
            assert a.idempotency_key is None and b.idempotency_key is None
            assert a.run_id == "run_no_key_1" and b.run_id == "run_no_key_2"

    asyncio.run(_run())


def test_cancel_queued_and_running_jobs():
    async def _run() -> None:
        async with _clean_queue() as queue:
            # 1. Queued job -> cancelled immediately and skipped by claim()
            queued = await queue.enqueue("test.cancel", {"step": 0})
            cancelled = await queue.cancel(queued.id)
            assert cancelled is not None
            assert cancelled.status == "cancelled"
            assert cancelled.cancel_requested is True
            assert await queue.claim() is None

            # 2. Running job -> cancel flag checked between steps -> cancelled cleanly
            running = await queue.enqueue("test.multistep", {"step": 0})
            step1_started = asyncio.Event()
            proceed_to_check = asyncio.Event()
            steps_executed: list[str] = []

            async def multistep_handler(job: Job, is_cancelled: CancelCheck) -> dict:
                steps_executed.append("step1")
                step1_started.set()
                await proceed_to_check.wait()
                if await is_cancelled():
                    raise JobCancelledError("cancelled between step1 and step2")
                steps_executed.append("step2")
                return {"done": True}

            worker = JobWorker(queue=queue, handlers={"test.multistep": multistep_handler})
            worker_task = asyncio.create_task(worker.run_once())

            await asyncio.wait_for(step1_started.wait(), timeout=5.0)
            flagged = await queue.cancel(running.id)
            assert flagged is not None
            assert flagged.status == "running"
            assert flagged.cancel_requested is True

            proceed_to_check.set()
            assert await asyncio.wait_for(worker_task, timeout=5.0) is True

            final = await queue.get(running.id)
            assert final is not None
            assert final.status == "cancelled"
            assert final.cancel_requested is True
            assert final.locked_at is None
            assert steps_executed == ["step1"]

            # 3. Late cancel right before complete() cannot be overwritten by succeeded
            racing = await queue.enqueue("test.race_cancel", {"step": 0})
            claimed = await queue.claim()
            assert claimed is not None and claimed.id == racing.id
            await queue.cancel(racing.id)
            assert await queue.complete(racing.id, {"ok": True}, attempt=claimed.attempts) is False
            still_running = await queue.get(racing.id)
            assert still_running is not None and still_running.status == "running"
            assert await queue.mark_cancelled(racing.id, attempt=claimed.attempts) is True
            cancelled_row = await queue.get(racing.id)
            assert cancelled_row is not None and cancelled_row.status == "cancelled"

            # 4. Cancelled running job on its final attempt whose lock expires recovers as cancelled, not failed
            stale_cancelled = await queue.enqueue("test.stale_cancel", {"step": 0}, max_attempts=1)
            claimed_stale = await queue.claim()
            assert claimed_stale is not None and claimed_stale.id == stale_cancelled.id
            await queue.cancel(stale_cancelled.id)
            async with queue._pool.connection() as conn:
                async with conn.cursor() as cur:
                    await cur.execute(
                        "UPDATE jobs SET locked_at = NOW() - INTERVAL '5 minutes' WHERE id = %s",
                        (stale_cancelled.id,),
                    )
                await conn.commit()
            requeued, failed = await queue.recover_stale_jobs(stale_after_s=60.0)
            assert (requeued, failed) == (0, 0)
            recovered = await queue.get(stale_cancelled.id)
            assert recovered is not None
            assert recovered.status == "cancelled"
            assert recovered.locked_at is None

    asyncio.run(_run())


def test_healthz_returns_503_when_in_process_worker_stops(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", DATABASE_URL)
    monkeypatch.setenv("BEBSHAX_MODE", "FAKE")
    monkeypatch.delenv("BEBSHAX_DISABLE_WORKER", raising=False)

    app = create_app()
    with TestClient(app) as client:
        assert client.get("/healthz").status_code == 200
        # Simulate unexpected worker task stop
        assert app.state.worker is not None
        assert app.state.worker._task is not None
        app.state.worker._task.cancel()
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline and app.state.worker.is_running:
            time.sleep(0.05)

        resp = client.get("/healthz")
        assert resp.status_code == 503
        assert resp.json()["status"] == "unhealthy"
        assert resp.json()["worker"] in {"stopped", "crashed"}

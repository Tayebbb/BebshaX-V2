"""Postgres job queue using SELECT ... FOR UPDATE SKIP LOCKED (INF-05)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool

DEFAULT_MAX_ATTEMPTS = 3
DEFAULT_BASE_BACKOFF_S = 2.0
DEFAULT_MAX_BACKOFF_S = 60.0
DEFAULT_STALE_AFTER_S = 60.0


def compute_backoff_s(
    attempt: int,
    *,
    base_backoff_s: float = DEFAULT_BASE_BACKOFF_S,
    max_backoff_s: float = DEFAULT_MAX_BACKOFF_S,
) -> float:
    """Exponential backoff in seconds for 1-based attempt number."""
    if attempt < 1:
        return 0.0
    return float(min(max_backoff_s, base_backoff_s * (2 ** (attempt - 1))))


@dataclass(frozen=True)
class Job:
    id: uuid.UUID
    kind: str
    payload: dict[str, Any]
    status: str
    attempts: int
    max_attempts: int
    last_error: str | None
    result: dict[str, Any] | None
    run_after: datetime
    created_at: datetime
    updated_at: datetime
    locked_at: datetime | None
    idempotency_key: str | None = None
    run_id: str | None = None
    cancel_requested: bool = False

    @classmethod
    def from_row(cls, row: dict[str, Any]) -> Job:
        job_id = row["id"]
        if not isinstance(job_id, uuid.UUID):
            job_id = uuid.UUID(str(job_id))
        return cls(
            id=job_id,
            kind=row["kind"],
            payload=dict(row["payload"] or {}),
            status=row["status"],
            attempts=int(row["attempts"]),
            max_attempts=int(row["max_attempts"]),
            last_error=row["last_error"],
            result=dict(row["result"]) if row["result"] is not None else None,
            run_after=row["run_after"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            locked_at=row["locked_at"],
            idempotency_key=row.get("idempotency_key"),
            run_id=row.get("run_id"),
            cancel_requested=bool(row.get("cancel_requested", False)),
        )


def _format_error(err: BaseException | str) -> str:
    if isinstance(err, BaseException):
        return f"{type(err).__name__}: {err}"[:1000]
    return str(err)[:1000]


class JobQueue:
    """Async Postgres job queue over `psycopg_pool.AsyncConnectionPool`."""

    def __init__(self, pool: AsyncConnectionPool) -> None:
        self._pool = pool

    async def enqueue(
        self,
        kind: str,
        payload: dict[str, Any] | None = None,
        *,
        max_attempts: int = DEFAULT_MAX_ATTEMPTS,
        run_after: datetime | None = None,
        idempotency_key: str | None = None,
        run_id: str | None = None,
    ) -> Job:
        if max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        if idempotency_key is not None and not idempotency_key.strip():
            raise ValueError("idempotency_key must be non-empty when provided")
        job_id = uuid.uuid4()
        scheduled = run_after or datetime.now(timezone.utc)

        async with self._pool.connection() as conn:
            async with conn.cursor(row_factory=dict_row) as cur:
                if idempotency_key is not None:
                    await cur.execute(
                        """
                        INSERT INTO jobs (
                            id, kind, payload, status, attempts, max_attempts,
                            run_after, idempotency_key, run_id
                        )
                        VALUES (%s, %s, %s, 'queued', 0, %s, %s, %s, %s)
                        ON CONFLICT (idempotency_key) WHERE idempotency_key IS NOT NULL
                        DO NOTHING
                        RETURNING *
                        """,
                        (
                            job_id,
                            kind,
                            Jsonb(payload or {}),
                            max_attempts,
                            scheduled,
                            idempotency_key,
                            run_id,
                        ),
                    )
                    row = await cur.fetchone()
                    if row is None:
                        await cur.execute(
                            "SELECT * FROM jobs WHERE idempotency_key = %s",
                            (idempotency_key,),
                        )
                        row = await cur.fetchone()
                else:
                    await cur.execute(
                        """
                        INSERT INTO jobs (
                            id, kind, payload, status, attempts, max_attempts,
                            run_after, run_id
                        )
                        VALUES (%s, %s, %s, 'queued', 0, %s, %s, %s)
                        RETURNING *
                        """,
                        (job_id, kind, Jsonb(payload or {}), max_attempts, scheduled, run_id),
                    )
                    row = await cur.fetchone()
            await conn.commit()
        assert row is not None
        return Job.from_row(row)

    async def get(self, job_id: uuid.UUID | str) -> Job | None:
        uid = job_id if isinstance(job_id, uuid.UUID) else uuid.UUID(str(job_id))
        async with self._pool.connection() as conn:
            async with conn.cursor(row_factory=dict_row) as cur:
                await cur.execute("SELECT * FROM jobs WHERE id = %s", (uid,))
                row = await cur.fetchone()
        return Job.from_row(row) if row else None

    async def claim(self, *, kinds: tuple[str, ...] | None = None) -> Job | None:
        """Atomically claim the next due queued job using `FOR UPDATE SKIP LOCKED`."""
        async with self._pool.connection() as conn:
            async with conn.cursor(row_factory=dict_row) as cur:
                if kinds:
                    await cur.execute(
                        """
                        WITH next_job AS (
                            SELECT id
                            FROM jobs
                            WHERE status = 'queued'
                              AND run_after <= NOW()
                              AND kind = ANY(%s)
                            ORDER BY run_after ASC, created_at ASC
                            FOR UPDATE SKIP LOCKED
                            LIMIT 1
                        )
                        UPDATE jobs j
                        SET status = 'running',
                            attempts = j.attempts + 1,
                            locked_at = NOW(),
                            updated_at = NOW()
                        FROM next_job
                        WHERE j.id = next_job.id
                        RETURNING j.*
                        """,
                        (list(kinds),),
                    )
                else:
                    await cur.execute(
                        """
                        WITH next_job AS (
                            SELECT id
                            FROM jobs
                            WHERE status = 'queued'
                              AND run_after <= NOW()
                            ORDER BY run_after ASC, created_at ASC
                            FOR UPDATE SKIP LOCKED
                            LIMIT 1
                        )
                        UPDATE jobs j
                        SET status = 'running',
                            attempts = j.attempts + 1,
                            locked_at = NOW(),
                            updated_at = NOW()
                        FROM next_job
                        WHERE j.id = next_job.id
                        RETURNING j.*
                        """
                    )
                row = await cur.fetchone()
            await conn.commit()
        return Job.from_row(row) if row else None

    async def fence_lease(self, session: Any, job_id: uuid.UUID, attempt: int) -> bool:
        """Hold the queue row against stale recovery until the application write commits."""
        from sqlalchemy import text

        result = await session.execute(
            text("""
            UPDATE jobs SET locked_at = clock_timestamp()
            WHERE id = :job_id AND status = 'running' AND attempts = :attempt
            RETURNING id
        """),
            {"job_id": job_id, "attempt": attempt},
        )
        return result.scalar_one_or_none() is not None

    async def refresh_lock(self, job_id: uuid.UUID, *, attempt: int | None = None) -> bool:
        """Refresh `locked_at` on a running job so it is not reclaimed as stale."""
        async with self._pool.connection() as conn:
            async with conn.cursor() as cur:
                if attempt is not None:
                    await cur.execute(
                        """
                        UPDATE jobs
                        SET locked_at = NOW(),
                            updated_at = NOW()
                        WHERE id = %s AND status = 'running' AND attempts = %s
                        """,
                        (job_id, attempt),
                    )
                else:
                    await cur.execute(
                        """
                        UPDATE jobs
                        SET locked_at = NOW(),
                            updated_at = NOW()
                        WHERE id = %s AND status = 'running'
                        """,
                        (job_id,),
                    )
                updated = cur.rowcount == 1
            await conn.commit()
        return updated

    async def complete(
        self,
        job_id: uuid.UUID,
        result: dict[str, Any] | None = None,
        *,
        attempt: int | None = None,
    ) -> bool:
        """Mark a running job as succeeded and store its JSON result."""
        encoded = Jsonb(result) if result is not None else None
        async with self._pool.connection() as conn:
            async with conn.cursor() as cur:
                if attempt is not None:
                    await cur.execute(
                        """
                        UPDATE jobs
                        SET status = 'succeeded',
                            result = %s,
                            last_error = NULL,
                            locked_at = NULL,
                            updated_at = NOW()
                        WHERE id = %s AND status = 'running' AND attempts = %s
                          AND cancel_requested = FALSE
                        """,
                        (encoded, job_id, attempt),
                    )
                else:
                    await cur.execute(
                        """
                        UPDATE jobs
                        SET status = 'succeeded',
                            result = %s,
                            last_error = NULL,
                            locked_at = NULL,
                            updated_at = NOW()
                        WHERE id = %s AND status = 'running'
                          AND cancel_requested = FALSE
                        """,
                        (encoded, job_id),
                    )
                updated = cur.rowcount == 1
            await conn.commit()
        return updated

    async def fail(
        self,
        job_id: uuid.UUID,
        error: BaseException | str,
        *,
        attempt: int | None = None,
        retryable: bool = True,
        base_backoff_s: float = DEFAULT_BASE_BACKOFF_S,
        max_backoff_s: float = DEFAULT_MAX_BACKOFF_S,
    ) -> str | None:
        """Record a failure: requeue with exponential backoff or mark terminal `failed`."""
        err_text = _format_error(error)
        async with self._pool.connection() as conn:
            async with conn.cursor(row_factory=dict_row) as cur:
                if attempt is not None:
                    await cur.execute(
                        """
                        SELECT attempts, max_attempts
                        FROM jobs
                        WHERE id = %s AND status = 'running' AND attempts = %s
                        FOR UPDATE
                        """,
                        (job_id, attempt),
                    )
                else:
                    await cur.execute(
                        """
                        SELECT attempts, max_attempts
                        FROM jobs
                        WHERE id = %s AND status = 'running'
                        FOR UPDATE
                        """,
                        (job_id,),
                    )
                row = await cur.fetchone()
                if row is None:
                    await conn.commit()
                    return None

                attempts = int(row["attempts"])
                max_attempts = int(row["max_attempts"])

                if retryable and attempts < max_attempts:
                    delay_s = compute_backoff_s(
                        attempts,
                        base_backoff_s=base_backoff_s,
                        max_backoff_s=max_backoff_s,
                    )
                    next_run = datetime.now(timezone.utc) + timedelta(seconds=delay_s)
                    await cur.execute(
                        """
                        UPDATE jobs
                        SET status = 'queued',
                            run_after = %s,
                            last_error = %s,
                            locked_at = NULL,
                            updated_at = NOW()
                        WHERE id = %s
                        """,
                        (next_run, err_text, job_id),
                    )
                    new_status = "queued"
                else:
                    await cur.execute(
                        """
                        UPDATE jobs
                        SET status = 'failed',
                            last_error = %s,
                            locked_at = NULL,
                            updated_at = NOW()
                        WHERE id = %s
                        """,
                        (err_text, job_id),
                    )
                    new_status = "failed"
            await conn.commit()
        return new_status

    async def cancel_in_transaction(self, session: Any, job_id: uuid.UUID) -> str | None:
        """Cancel a Run phase atomically with the application's locked Run."""
        from sqlalchemy import text

        result = await session.execute(
            text("""
            UPDATE jobs
            SET status = CASE WHEN status = 'queued' THEN 'cancelled' ELSE status END,
                cancel_requested = TRUE,
                locked_at = CASE WHEN status = 'queued' THEN NULL ELSE locked_at END,
                updated_at = clock_timestamp()
            WHERE id = :job_id AND status IN ('queued', 'running')
            RETURNING status
        """),
            {"job_id": job_id},
        )
        return result.scalar_one_or_none()

    async def cancel(self, job_id: uuid.UUID | str) -> Job | None:
        """Cancel a queued job immediately, or flag a running job for cooperative cancellation."""
        uid = job_id if isinstance(job_id, uuid.UUID) else uuid.UUID(str(job_id))
        async with self._pool.connection() as conn:
            async with conn.cursor(row_factory=dict_row) as cur:
                await cur.execute("SELECT * FROM jobs WHERE id = %s FOR UPDATE", (uid,))
                row = await cur.fetchone()
                if row is None:
                    await conn.commit()
                    return None
                status = row["status"]
                if status == "queued":
                    await cur.execute(
                        """
                        UPDATE jobs
                        SET status = 'cancelled',
                            cancel_requested = TRUE,
                            locked_at = NULL,
                            updated_at = NOW()
                        WHERE id = %s
                        RETURNING *
                        """,
                        (uid,),
                    )
                    row = await cur.fetchone()
                elif status == "running":
                    await cur.execute(
                        """
                        UPDATE jobs
                        SET cancel_requested = TRUE,
                            updated_at = NOW()
                        WHERE id = %s
                        RETURNING *
                        """,
                        (uid,),
                    )
                    row = await cur.fetchone()
            await conn.commit()
        assert row is not None
        return Job.from_row(row)

    async def is_cancel_requested(self, job_id: uuid.UUID | str) -> bool:
        """Return True if cancellation has been requested (or already completed) for `job_id`."""
        uid = job_id if isinstance(job_id, uuid.UUID) else uuid.UUID(str(job_id))
        async with self._pool.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    "SELECT cancel_requested OR status = 'cancelled' FROM jobs WHERE id = %s",
                    (uid,),
                )
                row = await cur.fetchone()
        return bool(row and row[0])

    async def mark_cancelled(
        self,
        job_id: uuid.UUID,
        *,
        attempt: int | None = None,
    ) -> bool:
        """Transition a running job to terminal `cancelled`, fenced by attempt when provided."""
        async with self._pool.connection() as conn:
            async with conn.cursor() as cur:
                if attempt is not None:
                    await cur.execute(
                        """
                        UPDATE jobs
                        SET status = 'cancelled',
                            cancel_requested = TRUE,
                            locked_at = NULL,
                            updated_at = NOW()
                        WHERE id = %s AND status = 'running' AND attempts = %s
                        """,
                        (job_id, attempt),
                    )
                else:
                    await cur.execute(
                        """
                        UPDATE jobs
                        SET status = 'cancelled',
                            cancel_requested = TRUE,
                            locked_at = NULL,
                            updated_at = NOW()
                        WHERE id = %s AND status = 'running'
                        """,
                        (job_id,),
                    )
                updated = cur.rowcount == 1
            await conn.commit()
        return updated

    async def recover_stale_jobs(
        self,
        *,
        stale_after_s: float = DEFAULT_STALE_AFTER_S,
        base_backoff_s: float = DEFAULT_BASE_BACKOFF_S,
        max_backoff_s: float = DEFAULT_MAX_BACKOFF_S,
    ) -> tuple[int, int]:
        """Reclaim running jobs whose `locked_at` is older than `stale_after_s`.

        Returns `(requeued_count, failed_count)`.
        """
        requeued = 0
        failed = 0
        async with self._pool.connection() as conn:
            async with conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    """
                    SELECT id, attempts, max_attempts, cancel_requested
                    FROM jobs
                    WHERE status = 'running'
                      AND locked_at IS NOT NULL
                      AND locked_at <= NOW() - (%s * INTERVAL '1 second')
                    FOR UPDATE SKIP LOCKED
                    """,
                    (float(stale_after_s),),
                )
                stale = await cur.fetchall()
                now = datetime.now(timezone.utc)
                for row in stale:
                    if row["cancel_requested"]:
                        await cur.execute(
                            """
                            UPDATE jobs
                            SET status = 'cancelled',
                                locked_at = NULL,
                                updated_at = NOW()
                            WHERE id = %s
                            """,
                            (row["id"],),
                        )
                        continue
                    attempts = int(row["attempts"])
                    max_attempts = int(row["max_attempts"])
                    err_text = f"StaleLockRecovered: running job exceeded {stale_after_s:.0f}s lock timeout"
                    if attempts < max_attempts:
                        delay_s = compute_backoff_s(
                            attempts,
                            base_backoff_s=base_backoff_s,
                            max_backoff_s=max_backoff_s,
                        )
                        next_run = now + timedelta(seconds=delay_s)
                        await cur.execute(
                            """
                            UPDATE jobs
                            SET status = 'queued',
                                run_after = %s,
                                last_error = %s,
                                locked_at = NULL,
                                updated_at = NOW()
                            WHERE id = %s
                            """,
                            (next_run, err_text, row["id"]),
                        )
                        requeued += 1
                    else:
                        await cur.execute(
                            """
                            UPDATE jobs
                            SET status = 'failed',
                                last_error = %s,
                                locked_at = NULL,
                                updated_at = NOW()
                            WHERE id = %s
                            """,
                            (err_text, row["id"]),
                        )
                        failed += 1
            await conn.commit()
        return requeued, failed

    async def get_by_idempotency_key(self, key: str) -> Job | None:
        """Find a job that committed before its application dispatch was recorded."""
        async with self._pool.connection() as conn:
            async with conn.cursor(row_factory=dict_row) as cur:
                await cur.execute("SELECT * FROM jobs WHERE idempotency_key = %s", (key,))
                row = await cur.fetchone()
        return Job.from_row(row) if row else None

    async def get_latest_jobs_for_runs(self, run_ids: list[str]) -> dict[str, Job]:
        """Return the most recently created job per `run_id`."""
        if not run_ids:
            return {}
        async with self._pool.connection() as conn:
            async with conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    """
                    SELECT DISTINCT ON (run_id) jobs.*
                    FROM jobs
                    WHERE run_id = ANY(%s) AND kind IN ('run.plan', 'run.execute', 'run.replay')
                    ORDER BY run_id, created_at DESC, id DESC
                    """,
                    (run_ids,),
                )
                rows = await cur.fetchall()
        return {str(row["run_id"]): Job.from_row(row) for row in rows if row.get("run_id")}

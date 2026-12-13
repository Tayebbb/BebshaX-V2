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
DEFAULT_STALE_AFTER_S = 120.0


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
    ) -> Job:
        if max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        job_id = uuid.uuid4()
        scheduled = run_after or datetime.now(timezone.utc)

        async with self._pool.connection() as conn:
            async with conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    """
                    INSERT INTO jobs (id, kind, payload, status, attempts, max_attempts, run_after)
                    VALUES (%s, %s, %s, 'queued', 0, %s, %s)
                    RETURNING *
                    """,
                    (job_id, kind, Jsonb(payload or {}), max_attempts, scheduled),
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
                    SELECT id, attempts, max_attempts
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

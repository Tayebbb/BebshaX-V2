"""Application-side Run dispatch outbox bridging API transactions to INF-05 JobQueue."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import insert, update
from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.data.models.runs import RunDispatch

PLAN_JOB_KIND = "run.plan"
EXECUTE_JOB_KIND = "run.execute"


def dispatch_key(job_kind: str, run_id: str, phase_key: str) -> str:
    """Stable INF-05 idempotency key per Run phase."""
    return f"{job_kind}:{run_id}:{phase_key}"


async def create_dispatch(
    session: AsyncSession,
    *,
    workspace_id: str,
    run_id: str,
    phase: str,
    job_kind: str,
    payload: dict[str, Any],
    phase_key: str = "1",
) -> dict[str, Any]:
    """Insert a pending `run_dispatch` outbox row in the caller's transaction."""
    key = dispatch_key(job_kind, run_id, phase_key)
    stmt = (
        insert(RunDispatch)
        .values(
            workspace_id=workspace_id,
            run_id=run_id,
            phase=phase,
            job_kind=job_kind,
            idempotency_key=key,
            payload=payload,
        )
        .returning(RunDispatch.__table__)
    )
    res = await session.execute(stmt)
    return dict(res.mappings().one())


async def ensure_dispatched(
    session: AsyncSession,
    queue: Any,
    dispatch_row: dict[str, Any],
) -> UUID | None:
    """Enqueue the pending dispatch row onto INF-05 `JobQueue` and record `dispatched_at`."""
    if queue is None:
        return None
    job = await queue.enqueue(
        dispatch_row["job_kind"],
        dispatch_row["payload"],
        idempotency_key=dispatch_row["idempotency_key"],
        run_id=dispatch_row["run_id"],
    )
    now = datetime.now(timezone.utc)
    stmt = (
        update(RunDispatch)
        .where(RunDispatch.id == dispatch_row["id"])
        .values(job_id=job.id, dispatched_at=now)
        .returning(RunDispatch.job_id)
    )
    await session.execute(stmt)
    if not session.in_transaction():
        await session.commit()
    return job.id

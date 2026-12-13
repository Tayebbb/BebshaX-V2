"""Application-side Run dispatch outbox bridging API transactions to INF-05 JobQueue."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.data.models.runs import Run, RunDispatch
from bebshax.domain.runs.events import TERMINAL_STATES

PLAN_JOB_KIND = "run.plan"
EXECUTE_JOB_KIND = "run.execute"
REPLAY_JOB_KIND = "run.replay"

_PHASE_ELIGIBLE_STATUSES: dict[str, frozenset[str]] = {
    "plan": frozenset({"PLANNING"}),
    "execute": frozenset({"QUEUED", "RUNNING", "VERIFYING"}),
    "replay": frozenset({"QUEUED", "RUNNING"}),
}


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


def _is_dispatch_eligible(run_row: dict[str, Any] | None, phase: str) -> bool:
    if run_row is None:
        return False
    status = str(run_row["status"])
    if status in TERMINAL_STATES or bool(run_row.get("cancel_requested")):
        return False
    allowed = _PHASE_ELIGIBLE_STATUSES.get(phase)
    return True if allowed is None else status in allowed


async def reconcile_pending_dispatches(
    session: AsyncSession,
    queue: Any,
    *,
    limit: int = 100,
) -> int:
    """Recover pending `run_dispatch` outbox rows using stable INF-05 idempotency keys.

    Rechecks that the scoped Run still exists and its phase remains eligible before
    enqueueing. Ineligible or orphaned rows are marked resolved without enqueueing.
    Returns the number of eligible dispatches reconciled onto the queue.
    """
    if queue is None:
        return 0

    pending_stmt = (
        select(RunDispatch.__table__)
        .where(RunDispatch.dispatched_at.is_(None))
        .order_by(RunDispatch.created_at.asc())
        .limit(limit)
    )
    pending_rows = [dict(r) for r in (await session.execute(pending_stmt)).mappings().all()]
    dispatched_count = 0

    for row in pending_rows:
        run_stmt = select(
            Run.id,
            Run.workspace_id,
            Run.status,
            Run.cancel_requested,
        ).where(
            Run.workspace_id == row["workspace_id"],
            Run.id == row["run_id"],
        )
        run_row = (await session.execute(run_stmt)).mappings().one_or_none()
        if not _is_dispatch_eligible(dict(run_row) if run_row is not None else None, str(row["phase"])):
            await session.execute(
                update(RunDispatch)
                .where(RunDispatch.id == row["id"])
                .values(dispatched_at=datetime.now(timezone.utc))
            )
            if not session.in_transaction():
                await session.commit()
            continue

        await ensure_dispatched(session, queue, row)
        dispatched_count += 1

    return dispatched_count

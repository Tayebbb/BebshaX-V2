"""30-day Run recording expiry with active Replay protection."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.data.models.runs import ACTIVE_STATES, Run, RunEvent
from bebshax.domain.runs.events import TERMINAL_STATES

RECORDING_RETENTION = timedelta(days=30)


async def expire_run_recordings(
    session: AsyncSession,
    *,
    now: datetime | None = None,
    limit: int = 100,
) -> int:
    """Expire terminal Run recordings older than 30 days as a unit.

    Preserves the Run row, study_snapshot, plan, usage, and event_seq while
    deleting all RunEvent rows and stamping `recording_expired_at`.
    Skips any source Run that has an active REPLAY Run referencing it.
    """
    current_time = now or datetime.now(timezone.utc)
    cutoff = current_time - RECORDING_RETENTION

    candidates_stmt = (
        select(Run.workspace_id, Run.id)
        .where(
            Run.status.in_(TERMINAL_STATES),
            Run.terminal_at.is_not(None),
            Run.terminal_at <= cutoff,
            Run.recording_expired_at.is_(None),
        )
        .order_by(Run.terminal_at.asc(), Run.id.asc())
        .limit(limit)
    )
    candidates = (await session.execute(candidates_stmt)).mappings().all()
    if not candidates:
        return 0

    expired_count = 0
    for candidate in candidates:
        ws_id = str(candidate["workspace_id"])
        run_id = str(candidate["id"])

        lock_stmt = (
            select(Run.__table__)
            .where(Run.workspace_id == ws_id, Run.id == run_id)
            .with_for_update(skip_locked=True)
        )
        row = (await session.execute(lock_stmt)).mappings().one_or_none()
        if row is None:
            continue
        if str(row["status"]) not in TERMINAL_STATES:
            continue
        terminal_at = row.get("terminal_at")
        if terminal_at is None or terminal_at > cutoff:
            continue
        if row.get("recording_expired_at") is not None:
            continue

        active_replay_stmt = (
            select(Run.id)
            .where(
                Run.workspace_id == ws_id,
                Run.replayed_from_run_id == run_id,
                Run.mode == "REPLAY",
                Run.status.in_(ACTIVE_STATES),
            )
            .limit(1)
        )
        if (await session.execute(active_replay_stmt)).scalar_one_or_none() is not None:
            continue

        await session.execute(
            delete(RunEvent).where(RunEvent.workspace_id == ws_id, RunEvent.run_id == run_id)
        )
        await session.execute(
            update(Run)
            .where(Run.workspace_id == ws_id, Run.id == run_id)
            .values(recording_expired_at=current_time)
        )
        expired_count += 1

    return expired_count

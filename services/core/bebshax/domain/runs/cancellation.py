"""Scoped Run cancellation and its terminal events."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Awaitable, Callable

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.data.models.runs import Run
from bebshax.domain.runs.events import TERMINAL_STATES, append_run_event
from bebshax.domain.runs.store import LeaseLostError


async def cancel_run_record(
    session: AsyncSession,
    *,
    workspace_id: str,
    run_id: str,
    mode: str,
    prev_status: str,
    terminal_at_is_none: bool,
    returning: bool = False,
) -> dict[str, Any] | None:
    """Mark a Run CANCELLED, append C-02 terminal events, and optionally return the updated Run row."""
    cancel_values: dict[str, Any] = {
        "status": "CANCELLED",
        "cancel_requested": True,
        "version": Run.version + 1,
    }
    if terminal_at_is_none:
        cancel_values["terminal_at"] = datetime.now(timezone.utc)
    upd_stmt = (
        update(Run)
        .where(Run.workspace_id == workspace_id, Run.id == run_id)
        .values(**cancel_values)
    )
    updated_run: dict[str, Any] | None = None
    if returning:
        res = await session.execute(upd_stmt.returning(Run.__table__))
        updated_run = dict(res.mappings().one())
    else:
        await session.execute(upd_stmt)
    await append_run_event(
        session,
        workspace_id=workspace_id,
        run_id=run_id,
        mode=mode,
        type_="run.status_changed",
        node=None,
        payload={"from": prev_status, "to": "CANCELLED"},
        dedupe_key=f"status:{prev_status}->CANCELLED",
    )
    await append_run_event(
        session,
        workspace_id=workspace_id,
        run_id=run_id,
        mode=mode,
        type_="run.cancelled",
        node=None,
        payload={"status": "CANCELLED"},
        dedupe_key="run.terminal",
    )
    if updated_run is not None:
        updated_run["event_seq"] = int(updated_run.get("event_seq") or 0) + 2
    return updated_run


async def cancel_run_in_worker(
    session: AsyncSession,
    *,
    workspace_id: str,
    run_id: str,
    lease_check: Callable[[], Awaitable[bool]] | None = None,
) -> str:
    """Transition an active Run to CANCELLED under row lock when worker observes cancellation."""
    async with session.begin():
        lock_stmt = (
            select(Run.__table__)
            .where(Run.workspace_id == workspace_id, Run.id == run_id)
            .with_for_update()
        )
        locked_row = (await session.execute(lock_stmt)).mappings().one_or_none()
        if locked_row is None:
            return "NOT_FOUND"
        prev_status = str(locked_row["status"])
        if prev_status in TERMINAL_STATES:
            return prev_status

        if lease_check is not None and not await lease_check():
            raise LeaseLostError(f"Worker lost lease for run {run_id}")

        await cancel_run_record(
            session,
            workspace_id=workspace_id,
            run_id=run_id,
            mode=locked_row["mode"],
            prev_status=prev_status,
            terminal_at_is_none=locked_row.get("terminal_at") is None,
        )
    return "CANCELLED"

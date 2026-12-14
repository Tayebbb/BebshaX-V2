"""Domain reconciliation for exhausted or cancelled Run jobs."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.data.models.runs import Run
from bebshax.domain.runs.dispatch import phase_matches
from bebshax.domain.runs.events import TERMINAL_STATES, append_run_event
from bebshax.domain.runs.cancellation import cancel_run_record


def _sanitize_failure_message(last_error: str | None) -> str:
    msg = (last_error or "").strip()
    if not msg:
        return "Background job exhausted all attempts"
    return msg[:240]


async def reconcile_terminal_job(
    session: AsyncSession,
    *,
    run_id: str,
    job_status: str,
    last_error: str | None = None,
    workspace_id: str,
    job_kind: str | None = None,
) -> str:
    """Transition an active Run to a durable terminal outcome for a failed/cancelled job.

    Releases the Workspace active slot, appends C-02 final events with gapless seq,
    and ignores deleted or already-terminal Runs.
    """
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
    if job_kind is not None and not phase_matches(job_kind, str(locked_row["mode"]), prev_status):
        return prev_status

    ws_id = str(locked_row["workspace_id"])
    mode = str(locked_row["mode"])

    if job_status == "cancelled" or bool(locked_row.get("cancel_requested")):
        await cancel_run_record(
            session,
            workspace_id=ws_id,
            run_id=run_id,
            mode=mode,
            prev_status=prev_status,
            terminal_at_is_none=locked_row.get("terminal_at") is None,
        )
        return "CANCELLED"

    if job_status == "failed":
        failure = {"code": "INTERNAL", "message": _sanitize_failure_message(last_error)}
        fail_values: dict[str, Any] = {
            "status": "FAILED_INTERNAL",
            "failure": failure,
            "version": Run.version + 1,
        }
        if locked_row.get("terminal_at") is None:
            fail_values["terminal_at"] = datetime.now(timezone.utc)
        await session.execute(
            update(Run)
            .where(Run.workspace_id == ws_id, Run.id == run_id)
            .values(**fail_values)
        )
        await append_run_event(
            session,
            workspace_id=ws_id,
            run_id=run_id,
            mode=mode,
            type_="run.status_changed",
            node=None,
            payload={"from": prev_status, "to": "FAILED_INTERNAL"},
            dedupe_key=f"status:{prev_status}->FAILED_INTERNAL",
        )
        await append_run_event(
            session,
            workspace_id=ws_id,
            run_id=run_id,
            mode=mode,
            type_="run.failed",
            node=None,
            payload={"status": "FAILED_INTERNAL", "failure": failure},
            dedupe_key="run.terminal",
        )
        return "FAILED_INTERNAL"

    return prev_status

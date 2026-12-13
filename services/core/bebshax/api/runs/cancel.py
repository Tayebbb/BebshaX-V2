"""Transactional Run cancellation service."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.api.db import transaction
from bebshax.api.errors import ApiError
from bebshax.api.studies.service import format_etag
from bebshax.api.workspaces import WorkspaceAccess
from bebshax.data.models.runs import Run, RunDispatch, RunEvent
from bebshax.domain.runs.events import append_run_event
from bebshax.domain.runs.idempotency import (
    IdempotencyConflictError,
    canonical_request_hash,
    lookup_idempotency,
    store_idempotency,
)
from bebshax.domain.runs.snapshots import compute_node_states
from bebshax.domain.runs.store import TERMINAL_STATES

from .schemas import RunOut
from .service import to_run_out

_CANCEL_RUN_OP = "POST /v1/runs/{id}:cancel"


async def _latest_dispatch(
    session: AsyncSession,
    *,
    workspace_id: str,
    run_id: str,
) -> dict[str, Any] | None:
    stmt = (
        select(RunDispatch.__table__)
        .where(RunDispatch.workspace_id == workspace_id, RunDispatch.run_id == run_id)
        .order_by(RunDispatch.created_at.desc())
        .limit(1)
    )
    row = (await session.execute(stmt)).mappings().one_or_none()
    return dict(row) if row is not None else None


async def _cancel_queue_job(
    session: AsyncSession,
    *,
    queue: Any,
    dispatch_row: dict[str, Any] | None,
) -> bool:
    """Cancel any pending/running queue job and return True if the job is actively leased."""
    if dispatch_row is None:
        return False
    job_id = dispatch_row.get("job_id")
    if job_id is not None and queue is not None:
        cancelled_job = await queue.cancel(job_id)
        if cancelled_job is not None and getattr(cancelled_job, "status", None) == "running":
            return True
    if dispatch_row.get("dispatched_at") is None:
        await session.execute(
            update(RunDispatch)
            .where(RunDispatch.id == dispatch_row["id"])
            .values(dispatched_at=datetime.now(timezone.utc))
        )
    return False


async def cancel_run(
    session: AsyncSession,
    access: WorkspaceAccess,
    run_id: str,
    *,
    idempotency_key: UUID,
    expected_version: int,
    queue: Any = None,
) -> tuple[RunOut, str]:
    """Cancel an active Run directly when paused/unstarted, or request cooperative stop."""
    repo = access.repository(session)
    req_hash = canonical_request_hash(
        _CANCEL_RUN_OP,
        run_id,
        {},
        if_match=expected_version,
    )

    async with transaction(session):
        try:
            hit = await lookup_idempotency(
                session,
                workspace_id=access.workspace_id,
                key=idempotency_key,
                operation=_CANCEL_RUN_OP,
                target_id=run_id,
                request_hash=req_hash,
            )
        except IdempotencyConflictError as exc:
            raise ApiError(
                409,
                "INVALID_STATE",
                str(exc),
                details=[{"field": "header.idempotency-key", "issue": "key_reused", "message": str(exc)}],
            ) from exc

        if hit is not None:
            return RunOut(**hit.body), hit.etag or format_etag(hit.body["version"])

        run_row = await repo.get(Run, id=run_id, for_update=True)
        if run_row is None:
            raise ApiError(404, "NOT_FOUND", "Resource not found.")

        if int(run_row["version"]) != expected_version:
            raise ApiError(
                409,
                "VERSION_CONFLICT",
                f"Run version {expected_version} does not match current version {run_row['version']}.",
            )

        if run_row["mode"] == "REPLAY":
            raise ApiError(409, "INVALID_STATE", "Replay Runs are read-only and cannot be cancelled.")

        prev_status = str(run_row["status"])
        if prev_status in TERMINAL_STATES:
            raise ApiError(
                409,
                "INVALID_STATE",
                f"Run cannot be cancelled from terminal status {prev_status}.",
            )

        dispatch_row = await _latest_dispatch(session, workspace_id=access.workspace_id, run_id=run_id)
        is_leased_job = await _cancel_queue_job(session, queue=queue, dispatch_row=dispatch_row)

        if prev_status == "AWAITING_APPROVAL":
            direct_cancel = True
        elif prev_status in ("PLANNING", "QUEUED"):
            direct_cancel = not is_leased_job
        else:
            direct_cancel = False

        update_values: dict[str, Any] = {
            "cancel_requested": True,
            "version": Run.version + 1,
        }
        if direct_cancel:
            update_values["status"] = "CANCELLED"
            if run_row.get("terminal_at") is None:
                update_values["terminal_at"] = datetime.now(timezone.utc)

        upd_stmt = (
            update(Run)
            .where(Run.workspace_id == access.workspace_id, Run.id == run_id)
            .values(**update_values)
            .returning(Run.__table__)
        )
        updated_run = dict((await session.execute(upd_stmt)).mappings().one())

        if direct_cancel:
            await append_run_event(
                session,
                workspace_id=access.workspace_id,
                run_id=run_id,
                mode=updated_run["mode"],
                type_="run.status_changed",
                node=None,
                payload={"from": prev_status, "to": "CANCELLED"},
                dedupe_key=f"status:{prev_status}->CANCELLED",
            )
            await append_run_event(
                session,
                workspace_id=access.workspace_id,
                run_id=run_id,
                mode=updated_run["mode"],
                type_="run.cancelled",
                node=None,
                payload={"status": "CANCELLED"},
                dedupe_key="run.terminal",
            )
            updated_run["event_seq"] = int(updated_run["event_seq"]) + 2

        ev_stmt = (
            select(RunEvent.node, RunEvent.type)
            .where(RunEvent.workspace_id == access.workspace_id, RunEvent.run_id == run_id)
            .order_by(RunEvent.seq.asc())
        )
        events = [dict(row) for row in (await session.execute(ev_stmt)).mappings().all()]
        node_states = compute_node_states(events)
        run_out = to_run_out(updated_run, node_states=node_states)
        etag = format_etag(run_out.version)

        await store_idempotency(
            session,
            workspace_id=access.workspace_id,
            key=idempotency_key,
            study_id=updated_run["study_id"],
            operation=_CANCEL_RUN_OP,
            request_hash=req_hash,
            response_status=202,
            response_body=run_out.model_dump(mode="json"),
            response_etag=etag,
        )

    return run_out, etag

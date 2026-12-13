"""Transactional Run cancellation service."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.data.database import transaction
from bebshax.errors import ApiError
from bebshax.domain.versions import format_etag
from bebshax.data.repository import WorkspaceRepository
from bebshax.data.models.runs import Run, RunDispatch
from bebshax.domain.runs.idempotency import canonical_request_hash, store_idempotency
from bebshax.domain.runs.cancellation import cancel_run_record
from bebshax.domain.runs.events import TERMINAL_STATES

from .helpers import fetch_run_node_states, lookup_run_idempotency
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
    if job_id is None and queue is not None and dispatch_row.get("idempotency_key"):
        job = await queue.get_by_idempotency_key(dispatch_row["idempotency_key"])
        job_id = job.id if job is not None else None
    if job_id is not None and queue is not None:
        cancel_in_transaction = getattr(queue, "cancel_in_transaction", None)
        if cancel_in_transaction is not None:
            status = await cancel_in_transaction(session, job_id)
        else:
            status = getattr(await queue.cancel(job_id), "status", None)
        if status == "running":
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
    workspace_id: str,
    run_id: str,
    *,
    idempotency_key: UUID,
    expected_version: int,
    queue: Any = None,
) -> tuple[RunOut, str]:
    """Cancel an active Run directly when paused/unstarted, or request cooperative stop."""
    repo = WorkspaceRepository(session, workspace_id)
    req_hash = canonical_request_hash(
        _CANCEL_RUN_OP,
        run_id,
        {},
        if_match=expected_version,
    )

    async with transaction(session):
        hit = await lookup_run_idempotency(
            session,
            workspace_id=workspace_id,
            key=idempotency_key,
            operation=_CANCEL_RUN_OP,
            target_id=run_id,
            request_hash=req_hash,
        )

        if hit is not None:
            return RunOut(**hit.body), hit.etag or format_etag(hit.body["version"])

        run_row = await repo.get(Run, id=run_id, for_update=True)
        if run_row is None:
            raise ApiError(404, "NOT_FOUND", "Resource not found.")

        if run_row["mode"] == "REPLAY":
            raise ApiError(409, "INVALID_STATE", "Replay Runs are read-only and cannot be cancelled.")

        prev_status = str(run_row["status"])
        if prev_status in TERMINAL_STATES:
            raise ApiError(
                409,
                "INVALID_STATE",
                f"Run cannot be cancelled from terminal status {prev_status}.",
            )

        if int(run_row["version"]) != expected_version:
            raise ApiError(
                409,
                "VERSION_CONFLICT",
                f"Run version {expected_version} does not match current version {run_row['version']}.",
            )

        dispatch_row = await _latest_dispatch(session, workspace_id=workspace_id, run_id=run_id)
        is_leased_job = await _cancel_queue_job(session, queue=queue, dispatch_row=dispatch_row)

        if prev_status == "AWAITING_APPROVAL":
            direct_cancel = True
        elif prev_status in ("PLANNING", "QUEUED"):
            direct_cancel = not is_leased_job
        else:
            direct_cancel = False

        if direct_cancel:
            updated_run = await cancel_run_record(
                session,
                workspace_id=workspace_id,
                run_id=run_id,
                mode=run_row["mode"],
                prev_status=prev_status,
                terminal_at_is_none=run_row.get("terminal_at") is None,
                returning=True,
            )
            assert updated_run is not None
        else:
            upd_stmt = (
                update(Run)
                .where(Run.workspace_id == workspace_id, Run.id == run_id)
                .values(cancel_requested=True, version=Run.version + 1)
                .returning(Run.__table__)
            )
            updated_run = dict((await session.execute(upd_stmt)).mappings().one())

        node_states = await fetch_run_node_states(
            session,
            workspace_id=workspace_id,
            run_id=run_id,
        )
        run_out = to_run_out(updated_run, node_states=node_states)
        etag = format_etag(run_out.version)

        await store_idempotency(
            session,
            workspace_id=workspace_id,
            key=idempotency_key,
            study_id=updated_run["study_id"],
            operation=_CANCEL_RUN_OP,
            request_hash=req_hash,
            response_status=202,
            response_body=run_out.model_dump(mode="json"),
            response_etag=etag,
        )

    return run_out, etag

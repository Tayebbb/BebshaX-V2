"""Transactional Run plan approval and resume dispatch service."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.api.db import transaction
from bebshax.api.errors import ApiError
from bebshax.api.studies.service import format_etag
from bebshax.api.validation import validation_error
from bebshax.api.workspaces import WorkspaceAccess
from bebshax.data.models.runs import Run, RunEvent
from bebshax.domain.runs.dispatch import EXECUTE_JOB_KIND, create_dispatch, ensure_dispatched
from bebshax.domain.runs.events import append_run_event
from bebshax.domain.runs.idempotency import (
    IdempotencyConflictError,
    canonical_request_hash,
    lookup_idempotency,
    store_idempotency,
)
from bebshax.domain.runs.plan_validation import estimate_plan, plans_equal, validate_research_plan
from bebshax.domain.runs.snapshots import compute_node_states

from .schemas import RunApproveRequest, RunOut
from .service import to_run_out

_APPROVE_RUN_OP = "POST /v1/runs/{id}:approve"


async def approve_run(
    session: AsyncSession,
    access: WorkspaceAccess,
    run_id: str,
    *,
    idempotency_key: UUID,
    expected_version: int,
    payload: RunApproveRequest,
    queue: Any = None,
) -> tuple[RunOut, str]:
    """Validate and approve/edit a ResearchPlan, transition to QUEUED, and dispatch execute."""
    repo = access.repository(session)
    req_hash = canonical_request_hash(
        _APPROVE_RUN_OP,
        run_id,
        payload.model_dump(mode="json"),
        if_match=expected_version,
    )
    dispatch_row: dict[str, Any] | None = None

    async with transaction(session):
        try:
            hit = await lookup_idempotency(
                session,
                workspace_id=access.workspace_id,
                key=idempotency_key,
                operation=_APPROVE_RUN_OP,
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
            raise ApiError(409, "INVALID_STATE", "Replay Runs are read-only and cannot be approved.")

        if run_row["status"] != "AWAITING_APPROVAL":
            raise ApiError(
                409,
                "INVALID_STATE",
                f"Run cannot be approved from status {run_row['status']}.",
            )

        current_plan_version = int(run_row["plan_version"])
        if payload.plan_version != current_plan_version:
            raise ApiError(
                409,
                "VERSION_CONFLICT",
                f"Submitted plan_version {payload.plan_version} does not match current plan_version {current_plan_version}.",
            )

        plan_errs = validate_research_plan(payload.plan)
        if plan_errs:
            raise validation_error("plan", "invalid_plan", plan_errs[0])

        is_edited = not plans_equal(payload.plan, run_row.get("plan"))
        new_plan_version = current_plan_version + 1 if is_edited else current_plan_version
        n_scenarios = len(run_row["study_snapshot"].get("scenarios") or [])
        approved_plan = {
            **payload.plan,
            "estimate": estimate_plan(payload.plan, n_scenarios),
        }

        upd_stmt = (
            update(Run)
            .where(Run.workspace_id == access.workspace_id, Run.id == run_id)
            .values(
                status="QUEUED",
                plan=approved_plan,
                plan_version=new_plan_version,
                version=Run.version + 1,
            )
            .returning(Run.__table__)
        )
        updated_run = dict((await session.execute(upd_stmt)).mappings().one())

        await append_run_event(
            session,
            workspace_id=access.workspace_id,
            run_id=run_id,
            mode=updated_run["mode"],
            type_="run.status_changed",
            node=None,
            payload={"from": "AWAITING_APPROVAL", "to": "QUEUED"},
            dedupe_key="status:AWAITING_APPROVAL->QUEUED",
        )
        updated_run["event_seq"] = int(updated_run["event_seq"]) + 1

        dispatch_row = await create_dispatch(
            session,
            workspace_id=access.workspace_id,
            run_id=run_id,
            phase="execute",
            job_kind=EXECUTE_JOB_KIND,
            phase_key=f"v{updated_run['version']}",
            payload={
                "run_id": run_id,
                "workspace_id": access.workspace_id,
                "mode": updated_run["mode"],
                "plan_version": new_plan_version,
                "plan_edited": is_edited,
            },
        )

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
            operation=_APPROVE_RUN_OP,
            request_hash=req_hash,
            response_status=202,
            response_body=run_out.model_dump(mode="json"),
            response_etag=etag,
        )

    if dispatch_row is not None and queue is not None:
        try:
            await ensure_dispatched(session, queue, dispatch_row)
        except Exception:
            pass

    return run_out, etag

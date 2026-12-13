"""Transactional Run creation, listing, and snapshot services."""
from __future__ import annotations

import secrets
from typing import Any
from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.api.db import transaction
from bebshax.api.errors import ApiError
from bebshax.api.pagination import encode_cursor
from bebshax.api.studies.mutations import lock_study_for_update
from bebshax.api.studies.service import format_etag
from bebshax.api.validation import validation_error
from bebshax.api.workspaces import WorkspaceAccess
from bebshax.data.models.runs import ACTIVE_STATES, Run, RunEvent
from bebshax.data.models.sources import Source
from bebshax.data.models.studies import Scenario
from bebshax.domain import policy
from bebshax.domain.runs.dispatch import PLAN_JOB_KIND, create_dispatch, ensure_dispatched
from bebshax.domain.runs.idempotency import (
    IdempotencyConflictError,
    canonical_request_hash,
    lookup_idempotency,
    store_idempotency,
)
from bebshax.domain.runs.persona_packs import is_mode_available, resolve_persona_pack
from bebshax.domain.runs.quota import UserRunRateLimitExceeded, enforce_user_run_quota
from bebshax.domain.runs.snapshots import (
    build_study_snapshot,
    compute_node_states,
    default_node_states,
    default_usage,
    resolve_budget,
)

from .schemas import RunBudget, RunCreate, RunFailure, RunOut, RunSummaryOut, RunSummaryPageOut, RunUsage

_CREATE_RUN_OP = "POST /v1/studies/{id}/runs"


def parse_idempotency_key(header_value: str | None) -> UUID:
    """Parse required UUID Idempotency-Key header."""
    if header_value is None or not header_value.strip():
        raise validation_error("header.idempotency-key", "missing", "Idempotency-Key header is required.")
    try:
        return UUID(header_value.strip())
    except ValueError as exc:
        raise validation_error(
            "header.idempotency-key",
            "invalid_uuid",
            "Idempotency-Key must be a valid UUID.",
        ) from exc


def to_run_summary(row: dict[str, Any]) -> RunSummaryOut:
    failure_raw = row.get("failure")
    return RunSummaryOut(
        id=row["id"],
        study_id=row["study_id"],
        workspace_id=row["workspace_id"],
        mode=row["mode"],
        status=row["status"],
        seed=int(row["seed"]),
        plan_version=int(row["plan_version"]),
        usage=RunUsage(**row["usage"]),
        degraded=bool(row["degraded"]),
        failure=RunFailure(**failure_raw) if failure_raw is not None else None,
        cancel_requested=bool(row["cancel_requested"]),
        replayed_from_run_id=row.get("replayed_from_run_id"),
        last_seq=int(row["event_seq"]),
        version=int(row["version"]),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def to_run_out(row: dict[str, Any], *, node_states: dict[str, str]) -> RunOut:
    summary = to_run_summary(row)
    return RunOut(
        **summary.model_dump(),
        plan=row.get("plan"),
        budget=RunBudget(**row["budget"]),
        node_states=node_states,
    )


async def create_run(
    session: AsyncSession,
    access: WorkspaceAccess,
    study_id: str,
    *,
    idempotency_key: UUID,
    payload: RunCreate,
    queue: Any = None,
) -> tuple[RunOut, str]:
    """Create a Run in PLANNING, store idempotency & outbox, and dispatch to JobQueue."""
    repo = access.repository(session)
    req_hash = canonical_request_hash(_CREATE_RUN_OP, study_id, payload.model_dump(mode="json"))
    dispatch_row: dict[str, Any] | None = None

    async with transaction(session):
        try:
            hit = await lookup_idempotency(
                session,
                workspace_id=access.workspace_id,
                key=idempotency_key,
                operation=_CREATE_RUN_OP,
                target_id=study_id,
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

        study_row = await lock_study_for_update(repo, study_id)

        active_stmt = select(Run.id).where(
            Run.workspace_id == access.workspace_id,
            Run.status.in_(ACTIVE_STATES),
        )
        if (await session.execute(active_stmt)).scalar_one_or_none() is not None:
            raise ApiError(409, "ACTIVE_RUN_EXISTS", "Another Run is already active in this Workspace.")

        if not is_mode_available(payload.mode):
            raise ApiError(503, "UNAVAILABLE", f"Execution mode {payload.mode} is currently unavailable.")

        pack = await resolve_persona_pack(session, slug=study_row["persona_pack"], mode=payload.mode)
        if pack is None:
            raise ApiError(
                503,
                "UNAVAILABLE",
                f"Persona pack {study_row['persona_pack']} is unavailable for mode {payload.mode}.",
            )

        scenario_rows = await repo.list(Scenario, study_id=study_id)
        sc = policy.screen(*policy.study_texts({**study_row, "scenarios": scenario_rows}))
        if sc.hard:
            raise ApiError(422, "POLICY_REFUSED", policy.refusal_for_hard(sc))

        if access.user_id is not None:
            try:
                await enforce_user_run_quota(session, user_id=access.user_id)
            except UserRunRateLimitExceeded as exc:
                raise ApiError(
                    429, "RATE_LIMITED", str(exc),
                    retry_after_s=exc.retry_after_s, headers={"Retry-After": str(exc.retry_after_s)},
                ) from exc

        ready_stmt = select(Source.id).where(
            Source.workspace_id == access.workspace_id,
            Source.study_id == study_id,
            Source.status == "READY",
        )
        ready_source_ids = [row["id"] for row in (await session.execute(ready_stmt)).mappings().all()]

        snapshot = build_study_snapshot(
            study_row,
            scenario_rows,
            ready_source_ids,
            pack_id=pack["id"],
            pack_slug=pack["slug"],
            pack_version=int(pack["version"]),
        )
        budget = resolve_budget(payload.budget.model_dump(exclude_none=True) if payload.budget else None)
        usage = default_usage()
        seed = payload.seed if payload.seed is not None else secrets.randbelow(2**31 - 1) + 1

        try:
            run_row = await repo.add(
                Run,
                study_id=study_id,
                pack_id=pack["id"],
                study_snapshot=snapshot,
                mode=payload.mode,
                status="PLANNING",
                seed=seed,
                plan=None,
                plan_version=0,
                budget=budget,
                usage=usage,
                degraded=False,
                failure=None,
                cancel_requested=False,
                replayed_from_run_id=None,
                version=1,
                event_seq=0,
            )
        except IntegrityError as exc:
            if "uq_run_workspace_active" in str(exc):
                raise ApiError(409, "ACTIVE_RUN_EXISTS", "Another Run is already active in this Workspace.") from exc
            raise

        dispatch_row = await create_dispatch(
            session,
            workspace_id=access.workspace_id,
            run_id=run_row["id"],
            phase="plan",
            job_kind=PLAN_JOB_KIND,
            payload={
                "run_id": run_row["id"],
                "workspace_id": access.workspace_id,
                "mode": payload.mode,
            },
        )
        run_out = to_run_out(run_row, node_states=default_node_states())
        etag = format_etag(run_out.version)
        await store_idempotency(
            session,
            workspace_id=access.workspace_id,
            key=idempotency_key,
            study_id=study_id,
            operation=_CREATE_RUN_OP,
            request_hash=req_hash,
            response_status=202,
            response_body=run_out.model_dump(mode="json"),
            response_etag=etag,
        )

    if dispatch_row is not None and queue is not None:
        try:
            await ensure_dispatched(session, queue, dispatch_row)
        except Exception:
            # Outbox row remains pending (`dispatched_at IS NULL`) for background recovery.
            pass

    return run_out, etag


async def list_study_runs(
    session: AsyncSession,
    access: WorkspaceAccess,
    study_id: str,
    *,
    limit: int,
    cursor: tuple[Any, str] | None,
) -> RunSummaryPageOut:
    """Return newest-first cursor-paginated Run summaries for a Study."""
    stmt = select(Run.__table__).where(
        Run.workspace_id == access.workspace_id,
        Run.study_id == study_id,
    )
    if cursor is not None:
        cursor_ts, cursor_id = cursor
        stmt = stmt.where(
            or_(
                Run.created_at < cursor_ts,
                and_(Run.created_at == cursor_ts, Run.id < cursor_id),
            )
        )
    stmt = stmt.order_by(Run.created_at.desc(), Run.id.desc()).limit(limit + 1)
    rows = [dict(row) for row in (await session.execute(stmt)).mappings().all()]
    has_more = len(rows) > limit
    page_rows = rows[:limit]
    next_cursor = (
        encode_cursor(
            collection="runs",
            scope_id=study_id,
            created_at=page_rows[-1]["created_at"],
            item_id=page_rows[-1]["id"],
        )
        if has_more and page_rows
        else None
    )
    return RunSummaryPageOut(
        items=[to_run_summary(row) for row in page_rows],
        next_cursor=next_cursor,
    )


async def get_run(
    session: AsyncSession,
    access: WorkspaceAccess,
    run_id: str,
) -> tuple[RunOut, str]:
    """Return the current Run snapshot and its ETag."""
    repo = access.repository(session)
    run_row = await repo.get(Run, id=run_id)
    if run_row is None:
        raise ApiError(404, "NOT_FOUND", "Resource not found.")

    ev_stmt = (
        select(RunEvent.node, RunEvent.type)
        .where(RunEvent.workspace_id == access.workspace_id, RunEvent.run_id == run_id)
        .order_by(RunEvent.seq.asc())
    )
    events = [dict(row) for row in (await session.execute(ev_stmt)).mappings().all()]
    node_states = compute_node_states(events)
    run_out = to_run_out(run_row, node_states=node_states)
    return run_out, format_etag(run_out.version)

"""Transactional Run creation, listing, and snapshot services."""
from __future__ import annotations

import secrets
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.data.database import transaction
from bebshax.errors import ApiError
from bebshax.domain.study_lock import lock_study_for_update
from bebshax.domain.versions import format_etag
from bebshax.data.repository import WorkspaceRepository
from bebshax.data.models.runs import ACTIVE_STATES, Run
from bebshax.data.models.sources import Source
from bebshax.data.models.studies import Scenario
from bebshax.domain import policy
from bebshax.domain.runs.dispatch import PLAN_JOB_KIND, create_dispatch, dispatch_after_acceptance
from bebshax.domain.runs.events import append_run_event
from bebshax.domain.runs.idempotency import canonical_request_hash, store_idempotency
from bebshax.domain.runs.persona_packs import is_mode_available, resolve_persona_pack
from bebshax.domain.runs.quota import UserRunRateLimitExceeded, enforce_user_run_quota, record_run_admission
from bebshax.domain.runs.snapshots import (
    build_study_snapshot,
    default_node_states,
    default_usage,
    resolve_budget,
)

from .helpers import lookup_run_idempotency
from .schemas import RunBudget, RunCreate, RunFailure, RunOut, RunSummaryOut, RunUsage

_CREATE_RUN_OP = "POST /v1/studies/{id}/runs"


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
    workspace_id: str,
    study_id: str,
    *,
    user_id: str | None,
    idempotency_key: UUID,
    payload: RunCreate,
    queue: Any = None,
) -> tuple[RunOut, str]:
    """Create a Run in PLANNING, store idempotency & outbox, and dispatch to JobQueue."""
    repo = WorkspaceRepository(session, workspace_id)
    req_hash = canonical_request_hash(_CREATE_RUN_OP, study_id, payload.model_dump(mode="json"))
    dispatch_row: dict[str, Any] | None = None

    async with transaction(session):
        hit = await lookup_run_idempotency(
            session,
            workspace_id=workspace_id,
            key=idempotency_key,
            operation=_CREATE_RUN_OP,
            target_id=study_id,
            request_hash=req_hash,
        )

        if hit is not None:
            return RunOut(**hit.body), hit.etag or format_etag(hit.body["version"])

        study_row = await lock_study_for_update(repo, study_id)

        active_stmt = select(Run.id).where(
            Run.workspace_id == workspace_id,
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

        if user_id is not None:
            try:
                await enforce_user_run_quota(session, user_id=user_id)
            except UserRunRateLimitExceeded as exc:
                raise ApiError(
                    429, "RATE_LIMITED", str(exc),
                    retry_after_s=exc.retry_after_s, headers={"Retry-After": str(exc.retry_after_s)},
                ) from exc

        ready_stmt = select(Source.id).where(
            Source.workspace_id == workspace_id,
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

        if user_id is not None:
            await record_run_admission(
                session, user_id=user_id, run_id=run_row["id"], created_at=run_row["created_at"],
            )
        await append_run_event(
            session, workspace_id=workspace_id, run_id=run_row["id"], mode=payload.mode,
            type_="run.status_changed", node=None, payload={"from": None, "to": "PLANNING"},
            dedupe_key="status:None->PLANNING",
        )
        run_row["event_seq"] = 1

        dispatch_row = await create_dispatch(
            session,
            workspace_id=workspace_id,
            run_id=run_row["id"],
            phase="plan",
            job_kind=PLAN_JOB_KIND,
            payload={
                "run_id": run_row["id"],
                "workspace_id": workspace_id,
                "mode": payload.mode,
            },
        )
        run_out = to_run_out(run_row, node_states=default_node_states())
        etag = format_etag(run_out.version)
        await store_idempotency(
            session,
            workspace_id=workspace_id,
            key=idempotency_key,
            study_id=study_id,
            operation=_CREATE_RUN_OP,
            request_hash=req_hash,
            response_status=202,
            response_body=run_out.model_dump(mode="json"),
            response_etag=etag,
        )

    await dispatch_after_acceptance(session, queue, dispatch_row)

    return run_out, etag

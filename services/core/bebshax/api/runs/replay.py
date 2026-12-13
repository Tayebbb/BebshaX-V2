"""Transactional Run Replay creation service."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.api.db import transaction
from bebshax.api.errors import ApiError
from bebshax.api.studies.service import format_etag
from bebshax.api.workspaces import WorkspaceAccess
from bebshax.data.models.runs import ACTIVE_STATES, Run, RunEvent
from bebshax.demo.replay import ReplayError, validate_replay_source
from bebshax.domain.runs.dispatch import REPLAY_JOB_KIND, create_dispatch, ensure_dispatched
from bebshax.domain.runs.events import TERMINAL_STATES, serialize_run_event
from bebshax.domain.runs.idempotency import (
    IdempotencyConflictError,
    canonical_request_hash,
    lookup_idempotency,
    store_idempotency,
)
from bebshax.domain.runs.snapshots import default_node_states, default_usage

from .schemas import RunOut
from .service import to_run_out

_REPLAY_RUN_OP = "POST /v1/runs/{id}:replay"


async def replay_run(
    session: AsyncSession,
    access: WorkspaceAccess,
    source_run_id: str,
    *,
    idempotency_key: UUID,
    queue: Any = None,
) -> tuple[RunOut, str]:
    """Create a queued REPLAY Run from a complete terminal recording."""
    repo = access.repository(session)
    req_hash = canonical_request_hash(_REPLAY_RUN_OP, source_run_id, {})
    dispatch_row: dict[str, Any] | None = None

    async with transaction(session):
        try:
            hit = await lookup_idempotency(
                session,
                workspace_id=access.workspace_id,
                key=idempotency_key,
                operation=_REPLAY_RUN_OP,
                target_id=source_run_id,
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

        source_row = await repo.get(Run, id=source_run_id, for_update=True)
        if source_row is None:
            raise ApiError(404, "NOT_FOUND", "Resource not found.")

        if str(source_row["mode"]) == "REPLAY":
            raise ApiError(
                409,
                "INVALID_STATE",
                "Cannot create a Replay from another Replay Run.",
            )

        source_status = str(source_row["status"])
        if source_status in ACTIVE_STATES or source_status not in TERMINAL_STATES:
            raise ApiError(
                409,
                "INVALID_STATE",
                f"Source Run in status {source_status} cannot be replayed.",
            )

        if source_row.get("recording_expired_at") is not None:
            raise ApiError(
                409,
                "INVALID_STATE",
                "Source Run recording has expired.",
            )

        if int(source_row["event_seq"]) == 0:
            raise ApiError(
                409,
                "INVALID_STATE",
                "Source Run has no recorded events to replay.",
            )

        ev_stmt = (
            select(
                RunEvent.run_id,
                RunEvent.seq,
                RunEvent.schema_version,
                RunEvent.ts,
                RunEvent.mode,
                RunEvent.type,
                RunEvent.node,
                RunEvent.payload,
            )
            .where(
                RunEvent.workspace_id == access.workspace_id,
                RunEvent.run_id == source_run_id,
            )
            .order_by(RunEvent.seq.asc())
        )
        raw_events = [dict(row) for row in (await session.execute(ev_stmt)).mappings().all()]
        serialized_events = [serialize_run_event(row) for row in raw_events]
        if len(serialized_events) != int(source_row["event_seq"]):
            raise ApiError(
                409,
                "INVALID_STATE",
                "Source Run recording is incomplete.",
            )
        try:
            validate_replay_source(serialized_events)
        except ReplayError as exc:
            raise ApiError(409, "INVALID_STATE", str(exc)) from exc

        active_stmt = select(Run.id).where(
            Run.workspace_id == access.workspace_id,
            Run.status.in_(ACTIVE_STATES),
        )
        if (await session.execute(active_stmt)).scalar_one_or_none() is not None:
            raise ApiError(409, "ACTIVE_RUN_EXISTS", "Another Run is already active in this Workspace.")

        try:
            replay_row = await repo.add(
                Run,
                study_id=source_row["study_id"],
                pack_id=source_row["pack_id"],
                study_snapshot=source_row["study_snapshot"],
                mode="REPLAY",
                status="QUEUED",
                seed=int(source_row["seed"]),
                plan=source_row.get("plan"),
                plan_version=int(source_row.get("plan_version", 0)),
                budget=source_row["budget"],
                usage=default_usage(),
                degraded=bool(source_row.get("degraded", False)),
                failure=None,
                cancel_requested=False,
                replayed_from_run_id=source_run_id,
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
            run_id=replay_row["id"],
            phase="replay",
            job_kind=REPLAY_JOB_KIND,
            payload={
                "run_id": replay_row["id"],
                "workspace_id": access.workspace_id,
                "source_run_id": source_run_id,
            },
        )
        run_out = to_run_out(replay_row, node_states=default_node_states())
        etag = format_etag(run_out.version)
        await store_idempotency(
            session,
            workspace_id=access.workspace_id,
            key=idempotency_key,
            study_id=source_row["study_id"],
            operation=_REPLAY_RUN_OP,
            request_hash=req_hash,
            response_status=201,
            response_body=run_out.model_dump(mode="json"),
            response_etag=etag,
        )

    if dispatch_row is not None and queue is not None:
        try:
            await ensure_dispatched(session, queue, dispatch_row)
        except Exception:
            pass

    return run_out, etag

"""Shared API helpers for Run idempotency lookup and node-state hydration."""
from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.api.errors import ApiError
from bebshax.data.models.runs import RunEvent
from bebshax.domain.runs.idempotency import (
    IdempotencyConflictError,
    IdempotencyHit,
    lookup_idempotency,
)
from bebshax.domain.runs.snapshots import compute_node_states


async def lookup_run_idempotency(
    session: AsyncSession,
    *,
    workspace_id: str,
    key: UUID,
    operation: str,
    target_id: str,
    request_hash: str,
) -> IdempotencyHit | None:
    """Look up an idempotency key and translate key-reuse conflicts into ApiError(409)."""
    try:
        return await lookup_idempotency(
            session,
            workspace_id=workspace_id,
            key=key,
            operation=operation,
            target_id=target_id,
            request_hash=request_hash,
        )
    except IdempotencyConflictError as exc:
        raise ApiError(
            409,
            "INVALID_STATE",
            str(exc),
            details=[{"field": "header.idempotency-key", "issue": "key_reused", "message": str(exc)}],
        ) from exc


async def fetch_run_node_states(
    session: AsyncSession,
    *,
    workspace_id: str,
    run_id: str,
) -> dict[str, str]:
    """Fetch ordered Run events and compute the per-node status map."""
    ev_stmt = (
        select(RunEvent.node, RunEvent.type)
        .where(RunEvent.workspace_id == workspace_id, RunEvent.run_id == run_id)
        .order_by(RunEvent.seq.asc())
    )
    events = [dict(row) for row in (await session.execute(ev_stmt)).mappings().all()]
    return compute_node_states(events)

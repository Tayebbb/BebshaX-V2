"""24-hour API idempotency lookup, conflict detection, and persistence."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import json
from typing import Any
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.data.models.runs import ApiIdempotency

IDEMPOTENCY_TTL = timedelta(hours=24)


class IdempotencyConflictError(Exception):
    """Raised when an Idempotency-Key is reused with different operation, target, or inputs."""


@dataclass(frozen=True)
class IdempotencyHit:
    status: int
    body: dict[str, Any]
    etag: str | None


def canonical_request_hash(
    operation: str,
    target_id: str,
    payload: dict[str, Any],
    *,
    if_match: int | None = None,
) -> str:
    """Compute a deterministic SHA-256 fingerprint for an idempotent API operation."""
    canonical = json.dumps(
        {
            "operation": operation,
            "target_id": target_id,
            "if_match": if_match,
            "payload": payload,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _is_postgresql_session(session: AsyncSession) -> bool:
    bind = getattr(session, "bind", None)
    if bind is None:
        get_bind = getattr(session, "get_bind", None)
        if callable(get_bind):
            try:
                bind = get_bind()
            except Exception:
                bind = None
    dialect = getattr(bind, "dialect", None)
    return getattr(dialect, "name", None) == "postgresql"


async def lookup_idempotency(
    session: AsyncSession,
    *,
    workspace_id: str,
    key: UUID,
    operation: str,
    target_id: str,
    request_hash: str,
    now: datetime | None = None,
) -> IdempotencyHit | None:
    """Return a stored response if an unexpired matching key exists, or raise on conflict."""
    current = now or datetime.now(timezone.utc)
    if _is_postgresql_session(session):
        await session.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:lock_key, 0))"),
            {"lock_key": f"idempotency:{workspace_id}:{key}"},
        )
    stmt = select(ApiIdempotency.__table__).where(
        ApiIdempotency.workspace_id == workspace_id,
        ApiIdempotency.key == key,
    )
    res = await session.execute(stmt)
    row = res.mappings().one_or_none()
    if row is None:
        return None
    expires_at = row["expires_at"]
    if expires_at <= current:
        return None
    if (
        row["endpoint"] != operation
        or row["request_hash"] != request_hash
    ):
        raise IdempotencyConflictError(
            "Idempotency-Key was already used for a different operation, target, or request payload."
        )
    return IdempotencyHit(
        status=int(row["response_status"]),
        body=dict(row["response_body"]),
        etag=row.get("response_etag"),
    )


async def store_idempotency(
    session: AsyncSession,
    *,
    workspace_id: str,
    key: UUID,
    study_id: str,
    operation: str,
    request_hash: str,
    response_status: int,
    response_body: dict[str, Any],
    response_etag: str | None,
    now: datetime | None = None,
) -> None:
    """Persist an accepted idempotent response for 24 hours (replacing expired entries)."""
    current = now or datetime.now(timezone.utc)
    expires_at = current + IDEMPOTENCY_TTL
    table = ApiIdempotency.__table__
    stmt = pg_insert(table).values(
        workspace_id=workspace_id,
        key=key,
        study_id=study_id,
        endpoint=operation,
        request_hash=request_hash,
        response_status=response_status,
        response_body=response_body,
        response_etag=response_etag,
        expires_at=expires_at,
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=[table.c.workspace_id, table.c.key],
        set_={
            "study_id": study_id,
            "endpoint": operation,
            "request_hash": request_hash,
            "response_status": response_status,
            "response_body": response_body,
            "response_etag": response_etag,
            "expires_at": expires_at,
        },
    )
    await session.execute(stmt)

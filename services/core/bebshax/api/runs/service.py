"""HTTP adapters for Run queries and idempotency headers."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.api.pagination import encode_cursor
from bebshax.api.workspaces import WorkspaceAccess
from bebshax.data.models.runs import Run
from bebshax.domain.runs.helpers import fetch_run_node_states
from bebshax.domain.runs.schemas import RunOut, RunSummaryPageOut
from bebshax.domain.runs.service import to_run_out, to_run_summary
from bebshax.domain.versions import format_etag
from bebshax.errors import ApiError, validation_error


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

    node_states = await fetch_run_node_states(
        session,
        workspace_id=access.workspace_id,
        run_id=run_id,
    )
    run_out = to_run_out(run_row, node_states=node_states)
    return run_out, format_etag(run_out.version)

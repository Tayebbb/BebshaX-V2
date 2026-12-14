"""HTTP routes for Runs."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.api.db import get_db_session
from bebshax.api.pagination import decode_cursor, parse_limit
from bebshax.api.studies.mutations import parse_if_match
from bebshax.api.validation import parse_json_model, strip_html_and_trim
from bebshax.api.workspaces import WorkspaceAccess, require_resource_access
from bebshax.data.models.runs import Run
from bebshax.data.models.studies import Study
from bebshax.demo.replay_service import replay_run
from bebshax.domain.runs.approve import approve_run
from bebshax.domain.runs.cancel import cancel_run
from bebshax.domain.runs.schemas import RunApproveRequest, RunCreate, RunOut, RunSummaryPageOut
from bebshax.domain.runs.service import create_run

from .events import open_run_event_stream
from .service import get_run, list_study_runs, parse_idempotency_key

router = APIRouter(tags=["Runs"])
_require_study_read = require_resource_access(Study, writable=False)
_require_study_write = require_resource_access(Study, writable=True)
_require_run_read = require_resource_access(Run, writable=False)
_require_run_write = require_resource_access(Run, writable=True)


_PLAN_TEXT_FIELDS = frozenset({
    "text", "paraphrase", "options", "region", "occupation_keywords", "query_text", "evidence_queries",
})


def _sanitize_plan(value, *, text_field: bool = False):
    """Clean editable Research Plan text while leaving identifiers and enum values intact."""
    if isinstance(value, str) and text_field:
        return strip_html_and_trim(value)
    if isinstance(value, list):
        return [_sanitize_plan(item, text_field=text_field) for item in value]
    if isinstance(value, dict):
        return {key: _sanitize_plan(item, text_field=key in _PLAN_TEXT_FIELDS) for key, item in value.items()}
    return value


@router.post("/studies/{id}/runs", response_model=RunOut, status_code=202)
async def create_run_route(
    id: str,
    request: Request,
    response: Response,
    access: Annotated[WorkspaceAccess, Depends(_require_study_write)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> RunOut:
    """Start a new Run for a Study."""
    parsed_key = parse_idempotency_key(idempotency_key)
    payload = await parse_json_model(request, RunCreate, max_bytes=16_384, allow_empty=True)
    queue = getattr(request.app.state, "queue", None)
    run_out, etag = await create_run(
        session,
        access.workspace_id,
        id,
        user_id=access.user_id,
        idempotency_key=parsed_key,
        payload=payload,
        queue=queue,
    )
    response.headers["ETag"] = etag
    return run_out


@router.get("/studies/{id}/runs", response_model=RunSummaryPageOut, status_code=200)
async def list_study_runs_route(
    id: str,
    access: Annotated[WorkspaceAccess, Depends(_require_study_read)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    limit: str | None = Query(default=None),
    cursor: str | None = Query(default=None),
) -> RunSummaryPageOut:
    """List Runs for a Study using newest-first cursor pagination."""
    parsed_limit = parse_limit(limit)
    parsed_cursor = (
        decode_cursor(cursor, collection="runs", scope_id=id)
        if cursor is not None
        else None
    )
    return await list_study_runs(
        session,
        access,
        id,
        limit=parsed_limit,
        cursor=parsed_cursor,
    )


@router.get("/runs/{id}", response_model=RunOut, status_code=200)
async def get_run_route(
    id: str,
    response: Response,
    access: Annotated[WorkspaceAccess, Depends(_require_run_read)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> RunOut:
    """Return the current Run snapshot."""
    run_out, etag = await get_run(session, access, id)
    response.headers["ETag"] = etag
    return run_out


@router.post("/runs/{id}:approve", response_model=RunOut, status_code=202)
async def approve_run_route(
    id: str,
    request: Request,
    response: Response,
    access: Annotated[WorkspaceAccess, Depends(_require_run_write)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> RunOut:
    """Approve or edit a ResearchPlan and queue the Run for execution."""
    parsed_key = parse_idempotency_key(idempotency_key)
    expected_version = parse_if_match(if_match)
    payload = await parse_json_model(request, RunApproveRequest, max_bytes=262_144)
    payload.plan = _sanitize_plan(payload.plan)
    queue = getattr(request.app.state, "queue", None)
    run_out, etag = await approve_run(
        session,
        access.workspace_id,
        id,
        idempotency_key=parsed_key,
        expected_version=expected_version,
        payload=payload,
        queue=queue,
    )
    response.headers["ETag"] = etag
    return run_out


@router.post("/runs/{id}:cancel", response_model=RunOut, status_code=202)
async def cancel_run_route(
    id: str,
    request: Request,
    response: Response,
    access: Annotated[WorkspaceAccess, Depends(_require_run_write)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> RunOut:
    """Cancel an active Run or request cooperative cancellation."""
    parsed_key = parse_idempotency_key(idempotency_key)
    expected_version = parse_if_match(if_match)
    queue = getattr(request.app.state, "queue", None)
    run_out, etag = await cancel_run(
        session,
        access.workspace_id,
        id,
        idempotency_key=parsed_key,
        expected_version=expected_version,
        queue=queue,
    )
    response.headers["ETag"] = etag
    return run_out


@router.post("/runs/{id}:replay", response_model=RunOut, status_code=201)
async def replay_run_route(
    id: str,
    request: Request,
    response: Response,
    access: Annotated[WorkspaceAccess, Depends(_require_run_write)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> RunOut:
    """Create a queued REPLAY Run from a complete terminal recording."""
    parsed_key = parse_idempotency_key(idempotency_key)
    queue = getattr(request.app.state, "queue", None)
    run_out, etag = await replay_run(
        session,
        access.workspace_id,
        id,
        idempotency_key=parsed_key,
        queue=queue,
    )
    response.headers["ETag"] = etag
    return run_out


@router.get("/runs/{id}/events", status_code=200)
async def stream_run_events_route(
    id: str,
    request: Request,
    access: Annotated[WorkspaceAccess, Depends(_require_run_read)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    last_event_id: Annotated[str | None, Header(alias="Last-Event-ID")] = None,
    after_seq: str | None = Query(default=None),
    speed: str | None = Query(default=None),
) -> StreamingResponse:
    """Stream C-02 RunEvents over resumable Server-Sent Events (SSE)."""
    return await open_run_event_stream(
        request,
        session,
        workspace_id=access.workspace_id,
        run_id=id,
        last_event_id=last_event_id,
        after_seq=after_seq,
        speed=speed,
    )

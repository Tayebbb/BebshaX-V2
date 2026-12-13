"""HTTP routes for Studies and Scenarios."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.api.db import get_db_session
from bebshax.api.pagination import decode_cursor, parse_limit
from bebshax.api.validation import parse_json_model
from bebshax.api.workspaces import (
    WorkspaceAccess,
    require_resource_access,
    require_workspace_read,
    require_workspace_write,
)
from bebshax.data.models.studies import Study

from .mutations import delete_study, parse_if_match, patch_study
from .schemas import StudyCreate, StudyOut, StudyPatch, StudySummaryPageOut
from .service import create_study, format_etag, get_study, list_studies

router = APIRouter(tags=["Studies"])
_require_study_read = require_resource_access(Study, writable=False)
_require_study_write = require_resource_access(Study, writable=True)


@router.get("/workspaces/{ws}/studies", response_model=StudySummaryPageOut, status_code=200)
async def list_studies_route(
    access: Annotated[WorkspaceAccess, Depends(require_workspace_read)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    limit: str | None = Query(default=None),
    cursor: str | None = Query(default=None),
) -> StudySummaryPageOut:
    """List Study summaries in a Workspace using keyset pagination."""
    parsed_limit = parse_limit(limit)
    parsed_cursor = (
        decode_cursor(cursor, collection="studies", scope_id=access.workspace_id)
        if cursor is not None
        else None
    )
    return await list_studies(
        session,
        access,
        limit=parsed_limit,
        cursor=parsed_cursor,
    )


@router.post("/workspaces/{ws}/studies", response_model=StudyOut, status_code=201)
async def create_study_route(
    request: Request,
    response: Response,
    access: Annotated[WorkspaceAccess, Depends(require_workspace_write)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> StudyOut:
    """Create a new Study and its initial 1 to 3 Scenarios."""
    payload = await parse_json_model(request, StudyCreate)

    study = await create_study(session, access, payload)
    response.headers["ETag"] = format_etag(study.version)
    return study


@router.get("/studies/{id}", response_model=StudyOut, status_code=200)
async def get_study_route(
    id: str,
    response: Response,
    access: Annotated[WorkspaceAccess, Depends(_require_study_read)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> StudyOut:
    """Return full Study detail with ordered Scenarios, Run state, and ETag."""
    study = await get_study(session, access, id)
    response.headers["ETag"] = format_etag(study.version)
    return study


@router.patch("/studies/{id}", response_model=StudyOut, status_code=200)
async def patch_study_route(
    id: str,
    request: Request,
    response: Response,
    access: Annotated[WorkspaceAccess, Depends(_require_study_write)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> StudyOut:
    """Partially update Study fields or replace Scenarios with optimistic concurrency."""
    expected_version = parse_if_match(request.headers.get("If-Match"))
    payload = await parse_json_model(request, StudyPatch)

    study = await patch_study(
        session,
        access,
        id,
        expected_version=expected_version,
        payload=payload,
    )
    response.headers["ETag"] = format_etag(study.version)
    return study


@router.delete("/studies/{id}", status_code=204)
async def delete_study_route(
    id: str,
    request: Request,
    access: Annotated[WorkspaceAccess, Depends(_require_study_write)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> Response:
    """Cascade-delete a Study after access, If-Match version, and Run-state checks."""
    expected_version = parse_if_match(request.headers.get("If-Match"))
    await delete_study(
        session,
        access,
        id,
        expected_version=expected_version,
    )
    return Response(status_code=204)

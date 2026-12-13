"""HTTP routes for Sources and Source Chunks."""
from __future__ import annotations

import json
import os

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.api.db import get_db_session
from bebshax.api.errors import ApiError
from bebshax.api.pagination import decode_cursor, parse_limit
from bebshax.api.validation import pydantic_validation_error, validation_error
from bebshax.api.workspaces import WorkspaceAccess, require_resource_access
from bebshax.data.models.sources import Source, SourceChunk
from bebshax.data.models.studies import Study

from .schemas import SourceChunkOut, SourceOut, SourcePageOut, SourceUrlCreate
from .service import (
    create_file_source,
    create_url_source,
    delete_source,
    get_source_chunk,
    list_study_sources,
)
from .upload import parse_multipart_source_upload

router = APIRouter(tags=["Sources"])
_require_study_read = require_resource_access(Study, writable=False)
_require_study_write = require_resource_access(Study, writable=True)
_require_source_write = require_resource_access(Source, writable=True)


def _is_source_ingestion_enabled() -> bool:
    return os.environ.get("SOURCE_INGESTION_ENABLED", "").strip().lower() in {"1", "true", "yes"}
_require_chunk_read = require_resource_access(
    SourceChunk,
    writable=False,
    id_param="chunk_id",
    parent_param="id",
    parent_column=SourceChunk.source_id,
)


@router.post("/studies/{id}/sources", response_model=SourceOut, status_code=202)
async def create_study_source_route(
    id: str,
    request: Request,
    access: WorkspaceAccess = Depends(_require_study_write),
    session: AsyncSession = Depends(get_db_session),
) -> SourceOut:
    """Attach a URL or multipart file Source to a Study with durable BE-06 handoff."""
    content_type = (request.headers.get("content-type") or "").split(";", 1)[0].strip().lower()
    if content_type == "multipart/form-data":
        upload = await parse_multipart_source_upload(request)
        if not _is_source_ingestion_enabled():
            raise ApiError(503, "UNAVAILABLE", "Source ingestion is currently disabled.")
        return await create_file_source(
            session,
            access,
            id,
            filename=upload.filename,
            media_type=upload.media_type,
            content=upload.content,
            title=upload.title,
        )

    try:
        raw_body = await request.json()
    except (json.JSONDecodeError, ValueError) as exc:
        raise validation_error("body", "json_invalid", "Malformed JSON request body.") from exc

    if not isinstance(raw_body, dict):
        raise validation_error("body", "dict_type", "Request body must be a JSON object.")

    try:
        payload = SourceUrlCreate.model_validate(raw_body)
    except ValidationError as exc:
        raise pydantic_validation_error(exc) from exc

    if not _is_source_ingestion_enabled():
        raise ApiError(503, "UNAVAILABLE", "Source ingestion is currently disabled.")

    return await create_url_source(session, access, id, payload)


@router.get("/studies/{id}/sources", response_model=SourcePageOut, status_code=200)
async def list_study_sources_route(
    id: str,
    limit: str | None = Query(default=None),
    cursor: str | None = Query(default=None),
    access: WorkspaceAccess = Depends(_require_study_read),
    session: AsyncSession = Depends(get_db_session),
) -> SourcePageOut:
    """List Sources attached to a Study using keyset pagination."""
    parsed_limit = parse_limit(limit)
    parsed_cursor = (
        decode_cursor(cursor, collection="sources", scope_id=id)
        if cursor is not None
        else None
    )
    return await list_study_sources(
        session,
        access,
        id,
        limit=parsed_limit,
        cursor=parsed_cursor,
    )


@router.get("/sources/{id}/chunks/{chunk_id}", response_model=SourceChunkOut, status_code=200)
async def get_source_chunk_route(
    id: str,
    chunk_id: str,
    access: WorkspaceAccess = Depends(_require_chunk_read),
    session: AsyncSession = Depends(get_db_session),
) -> SourceChunkOut:
    """Return text and character offsets for a Source Chunk belonging to the Source."""
    return await get_source_chunk(session, access, id, chunk_id)


@router.delete("/sources/{id}", status_code=204)
async def delete_source_route(
    id: str,
    access: WorkspaceAccess = Depends(_require_source_write),
    session: AsyncSession = Depends(get_db_session),
) -> Response:
    """Delete a Source and its Chunks unless its parent Study has an active Run."""
    await delete_source(session, access, id)
    return Response(status_code=204)

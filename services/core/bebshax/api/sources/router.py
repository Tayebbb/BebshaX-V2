"""HTTP routes for Sources and Source Chunks."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.api.db import get_db_session
from bebshax.api.pagination import decode_cursor, parse_limit
from bebshax.api.workspaces import WorkspaceAccess, require_resource_access
from bebshax.data.models.sources import Source, SourceChunk
from bebshax.data.models.studies import Study

from .schemas import SourceChunkOut, SourcePageOut
from .service import delete_source, get_source_chunk, list_study_sources

router = APIRouter(tags=["Sources"])
_require_study_read = require_resource_access(Study, writable=False)
_require_source_write = require_resource_access(Source, writable=True)
_require_chunk_read = require_resource_access(
    SourceChunk,
    writable=False,
    id_param="chunk_id",
    parent_param="id",
    parent_column=SourceChunk.source_id,
)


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

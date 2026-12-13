"""Persistence services for Sources and Source Chunks."""
from __future__ import annotations

from datetime import datetime
import hashlib
from urllib.parse import urlsplit

from sqlalchemy import and_, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.api.errors import ApiError
from bebshax.api.pagination import encode_cursor
from bebshax.api.validation import strip_html_and_trim, validation_error
from bebshax.api.workspaces import WorkspaceAccess
from bebshax.data.models.sources import (
    Source,
    SourceChunk,
    SourceIngestionRequest,
    SourceStagedUpload,
)
from bebshax.data.models.studies import Study

from .schemas import SourceChunkOut, SourceOut, SourcePageOut, SourceUrlCreate
from .upload import derive_file_title

SOURCE_INGEST_JOB_KIND = "source.ingest"


def derive_url_title(uri: str) -> str:
    """Derive a safe plain-text fallback title (1..300 chars) from a validated HTTP(S) URL."""
    parsed = urlsplit(uri)
    path = parsed.path.rstrip("/")
    raw = f"{parsed.netloc}{path}" if path else parsed.netloc
    cleaned = strip_html_and_trim(raw)[:300].strip()
    return cleaned or "Untitled URL Source"


def _is_duplicate_study_content_hash_error(exc: IntegrityError) -> bool:
    orig = getattr(exc, "orig", None)
    diag = getattr(orig, "diag", None)
    if getattr(diag, "constraint_name", None) == "uq_source_study_id_content_hash":
        return True
    detail = f"{orig or exc}".lower()
    return "uq_source_study_id_content_hash" in detail or (
        "study_id" in detail and "content_hash" in detail
    )


def _source_out(row: dict) -> SourceOut:
    return SourceOut(
        id=row["id"],
        study_id=row["study_id"],
        workspace_id=row["workspace_id"],
        kind=row["kind"],
        uri=row["uri"],
        title=row["title"],
        content_hash=row["content_hash"],
        status=row["status"],
        bytes=row["bytes"],
        error_message=row["error_message"],
        fetched_at=row["fetched_at"],
        created_at=row["created_at"],
    )


async def create_file_source(
    session: AsyncSession,
    access: WorkspaceAccess,
    study_id: str,
    *,
    filename: str,
    media_type: str,
    content: bytes,
    title: str | None,
) -> SourceOut:
    """Persist a PENDING file Source, staged bytes, and BE-06 ingestion request in one transaction."""
    repo = access.repository(session)
    resolved_title = title if title is not None else derive_file_title(filename)
    content_hash = f"sha256:{hashlib.sha256(content).hexdigest()}"
    tx = session.begin_nested() if session.in_transaction() else session.begin()
    try:
        async with tx:
            study_row = await repo.get(Study, id=study_id)
            if study_row is None:
                raise ApiError(404, "NOT_FOUND", "Resource not found.")

            source_row = await repo.add(
                Source,
                study_id=study_id,
                kind="FILE",
                uri=None,
                title=resolved_title,
                content_hash=content_hash,
                status="PENDING",
                bytes=len(content),
            )
            source_id = source_row["id"]
            await repo.add(
                SourceStagedUpload,
                source_id=source_id,
                content_type=media_type,
                content=content,
            )
            await repo.add(
                SourceIngestionRequest,
                source_id=source_id,
                job_kind=SOURCE_INGEST_JOB_KIND,
                idempotency_key=f"source-ingest:{source_id}",
                status="PENDING",
                payload={
                    "source_id": source_id,
                    "study_id": study_id,
                    "workspace_id": access.workspace_id,
                    "kind": "FILE",
                    "content_hash": content_hash,
                    "bytes": len(content),
                    "content_type": media_type,
                    "filename": filename,
                },
            )
    except IntegrityError as exc:
        if _is_duplicate_study_content_hash_error(exc):
            if session.in_transaction():
                await session.rollback()
            raise validation_error(
                "file",
                "duplicate_source",
                "A Source with identical content already exists in this Study.",
            ) from exc
        raise

    if session.in_transaction():
        await session.commit()

    return _source_out(source_row)


async def create_url_source(
    session: AsyncSession,
    access: WorkspaceAccess,
    study_id: str,
    payload: SourceUrlCreate,
) -> SourceOut:
    """Persist a PENDING URL Source and its durable BE-06 ingestion request in one transaction."""
    repo = access.repository(session)
    resolved_title = payload.title if payload.title is not None else derive_url_title(payload.uri)
    tx = session.begin_nested() if session.in_transaction() else session.begin()
    async with tx:
        study_row = await repo.get(Study, id=study_id)
        if study_row is None:
            raise ApiError(404, "NOT_FOUND", "Resource not found.")

        source_row = await repo.add(
            Source,
            study_id=study_id,
            kind="URL",
            uri=payload.uri,
            title=resolved_title,
            status="PENDING",
        )
        source_id = source_row["id"]
        await repo.add(
            SourceIngestionRequest,
            source_id=source_id,
            job_kind=SOURCE_INGEST_JOB_KIND,
            idempotency_key=f"source-ingest:{source_id}",
            status="PENDING",
            payload={
                "source_id": source_id,
                "study_id": study_id,
                "workspace_id": access.workspace_id,
                "kind": "URL",
                "uri": payload.uri,
            },
        )

    if session.in_transaction():
        await session.commit()

    return _source_out(source_row)


async def list_study_sources(
    session: AsyncSession,
    access: WorkspaceAccess,
    study_id: str,
    *,
    limit: int,
    cursor: tuple[datetime, str] | None,
) -> SourcePageOut:
    """List Sources attached to a Study ordered by (created_at DESC, id DESC)."""
    conditions = [
        Source.workspace_id == access.workspace_id,
        Source.study_id == study_id,
    ]
    if cursor is not None:
        cursor_ts, cursor_id = cursor
        conditions.append(
            or_(
                Source.created_at < cursor_ts,
                and_(Source.created_at == cursor_ts, Source.id < cursor_id),
            )
        )

    stmt = (
        select(
            Source.id,
            Source.study_id,
            Source.workspace_id,
            Source.kind,
            Source.uri,
            Source.title,
            Source.content_hash,
            Source.status,
            Source.bytes,
            Source.error_message,
            Source.fetched_at,
            Source.created_at,
        )
        .where(*conditions)
        .order_by(Source.created_at.desc(), Source.id.desc())
        .limit(limit + 1)
    )
    rows = (await session.execute(stmt)).mappings().all()
    has_more = len(rows) > limit
    page_rows = rows[:limit]

    items = [_source_out(row) for row in page_rows]
    next_cursor = (
        encode_cursor(
            collection="sources",
            scope_id=study_id,
            created_at=page_rows[-1]["created_at"],
            item_id=page_rows[-1]["id"],
        )
        if has_more and page_rows
        else None
    )
    return SourcePageOut(items=items, next_cursor=next_cursor)


async def get_source_chunk(
    session: AsyncSession,
    access: WorkspaceAccess,
    source_id: str,
    chunk_id: str,
) -> SourceChunkOut:
    """Return a single SourceChunk when it belongs to the named Source in the Workspace."""
    repo = access.repository(session)
    row = await repo.get(SourceChunk, id=chunk_id)
    if row is None or row["source_id"] != source_id:
        raise ApiError(404, "NOT_FOUND", "Resource not found.")
    return SourceChunkOut(
        id=row["id"],
        source_id=row["source_id"],
        workspace_id=row["workspace_id"],
        ordinal=row["ordinal"],
        text=row["text"],
        char_start=row["char_start"],
        char_end=row["char_end"],
        created_at=row["created_at"],
    )


async def delete_source(
    session: AsyncSession,
    access: WorkspaceAccess,
    source_id: str,
) -> None:
    """Delete a Source and its Chunks after locking the parent Study and checking active Runs."""
    repo = access.repository(session)
    tx = session.begin_nested() if session.in_transaction() else session.begin()
    async with tx:
        source_row = await repo.get(Source, id=source_id)
        if source_row is None:
            raise ApiError(404, "NOT_FOUND", "Resource not found.")

        study_id = source_row["study_id"]
        study_row = await repo.get(Study, id=study_id, for_update=True)
        if study_row is None:
            raise ApiError(404, "NOT_FOUND", "Resource not found.")

        run_state = await repo.study_run_state(study_id)
        if run_state is not None and run_state["active_run_id"] is not None:
            raise ApiError(
                409,
                "INVALID_STATE",
                "Cannot delete a Source while its Study has an active Run.",
            )

        deleted = await repo.delete(Source, id=source_id)
        if not deleted:
            raise ApiError(404, "NOT_FOUND", "Resource not found.")

    if session.in_transaction():
        await session.commit()

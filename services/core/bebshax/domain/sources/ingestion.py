"""Process a scoped Source and publish its chunks atomically."""
from __future__ import annotations

import asyncio
import hashlib
import logging
from collections.abc import Awaitable, Callable, Mapping
from datetime import UTC, datetime
from pathlib import PurePosixPath

from sqlalchemy import delete, func, insert, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bebshax.data.models.sources import Source, SourceChunk, SourceStagedUpload

from .extraction import PDF_MEDIA_TYPE, ExtractionError, TextChunk, chunk_text, extract_text
from .fetch import FetchBlocked, FetchError, FetchedSource, fetch_source
from .policy import SOURCE_RETENTION

_URL_MEDIA_TYPES = frozenset({"text/html", "text/plain", "text/markdown", PDF_MEDIA_TYPE})
_DUPLICATE_CONTENT = "A Source with identical content already exists in this Study."
logger = logging.getLogger(__name__)


async def ingest_source(
    payload: Mapping[str, str],
    *,
    session_factory: async_sessionmaker[AsyncSession],
    fence: Callable[[AsyncSession], Awaitable[None]],
) -> dict[str, str]:
    """Ingest a Source with the trusted scope supplied by the application outbox."""
    scope = (
        Source.id == payload["source_id"],
        Source.workspace_id == payload["workspace_id"],
        Source.study_id == payload["study_id"],
        Source.status == "PENDING",
        Source.created_at > func.clock_timestamp() - SOURCE_RETENTION,
    )
    target = select(Source).where(*scope)
    staged = (
        SourceStagedUpload.source_id == payload["source_id"],
        SourceStagedUpload.workspace_id == payload["workspace_id"],
    )
    try:
        async with session_factory() as session:
            source = await session.scalar(target)
            if source is None:
                return {"status": "SKIPPED"}
            kind, uri = source.kind, source.uri
            content = (
                await session.scalar(select(SourceStagedUpload.content).where(*staged))
                if kind == "FILE" else None
            )

        chunks: list[TextChunk] = []
        error_message = None
        fetched: FetchedSource | None = None
        try:
            if kind == "URL" and uri:
                fetched = await fetch_source(uri, media_types=_URL_MEDIA_TYPES)
                chunks = await asyncio.to_thread(
                    lambda: list(chunk_text(extract_text(
                        fetched.content, media_type=fetched.media_type, charset=fetched.charset,
                    ))),
                )
            else:
                extension = PurePosixPath(payload.get("filename") or "").suffix.lower()
                if kind != "FILE" or extension not in {".txt", ".md", ".pdf"}:
                    raise ExtractionError("Source type is unsupported.")
                if content is None:
                    raise ExtractionError("Source upload is unavailable.")
                media_type = PDF_MEDIA_TYPE if extension == ".pdf" else "text/plain"
                chunks = await asyncio.to_thread(
                    lambda: list(chunk_text(extract_text(content, media_type=media_type))),
                )
        except (ExtractionError, FetchError) as exc:
            error_message = str(exc)
            if isinstance(exc, FetchBlocked):
                logger.warning("SOURCE_FETCH_BLOCKED source_id=%s reason=%s", payload["source_id"], exc.reason)

        async with session_factory.begin() as session:
            await fence(session)
            source = await session.scalar(target.with_for_update())
            if source is None:
                return {"status": "SKIPPED"}
            if fetched is not None and not error_message:
                try:
                    async with session.begin_nested():
                        source.content_hash = f"sha256:{hashlib.sha256(fetched.content).hexdigest()}"
                        source.bytes = len(fetched.content)
                        source.fetched_at = datetime.now(UTC)
                        await session.flush()
                except IntegrityError as exc:
                    if getattr(getattr(exc.orig, "diag", None), "constraint_name", None) != (
                        "uq_source_study_id_content_hash"
                    ):
                        raise
                    await session.refresh(source)
                    error_message = _DUPLICATE_CONTENT
                    chunks = []
            if chunks:
                await session.execute(
                    insert(SourceChunk),
                    [
                        {
                            "workspace_id": source.workspace_id,
                            "source_id": source.id,
                            "ordinal": ordinal,
                            "text": chunk.text,
                            "char_start": chunk.char_start,
                            "char_end": chunk.char_end,
                        }
                        for ordinal, chunk in enumerate(chunks)
                    ],
                )
            source.status = "FAILED" if error_message else "READY"
            source.error_message = error_message
            await session.execute(delete(SourceStagedUpload).where(*staged))
            status = source.status
    except SQLAlchemyError:
        # Driver exceptions can include raw upload or chunk data in their parameters.
        raise RuntimeError("Could not persist Source ingestion.") from None
    return {"status": status}

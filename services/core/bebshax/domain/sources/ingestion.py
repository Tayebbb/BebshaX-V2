"""Process a scoped Source and publish its chunks atomically."""
from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from pathlib import PurePosixPath

from sqlalchemy import delete, func, insert, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bebshax.data.models.sources import Source, SourceChunk, SourceStagedUpload

from .extraction import ExtractionError, TextChunk, chunk_text, extract_text
from .policy import SOURCE_RETENTION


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
            kind = await session.scalar(select(Source.kind).where(*scope))
            if kind is None:
                return {"status": "SKIPPED"}
            content = await session.scalar(select(SourceStagedUpload.content).where(*staged))

        chunks: list[TextChunk] = []
        error_message = None
        try:
            extension = PurePosixPath(payload.get("filename") or "").suffix.lower()
            if kind != "FILE" or extension not in {".txt", ".md"}:
                raise ExtractionError("Source type is unsupported.")
            if content is None:
                raise ExtractionError("Source upload is unavailable.")
            chunks = await asyncio.to_thread(lambda: list(chunk_text(extract_text(content))))
        except ExtractionError as exc:
            error_message = str(exc)

        async with session_factory.begin() as session:
            await fence(session)
            source = await session.scalar(target.with_for_update())
            if source is None:
                return {"status": "SKIPPED"}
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

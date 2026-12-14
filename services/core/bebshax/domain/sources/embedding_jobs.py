"""Background backfill from searchable Source Chunks."""
from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from datetime import timedelta

from sqlalchemy import bindparam, func, literal, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bebshax.data.models import Source, SourceChunk

from .embedding import EMBEDDING_BATCH_SIZE, EMBEDDING_SPACE, EvidenceEmbeddings, missing_embedding
from .policy import SOURCE_RETENTION
from .scope import source_job_scope

SOURCE_EMBED_JOB_KIND = "source.embed"

_EMBEDDING_RETRY_COOLDOWN = timedelta(hours=1)


async def reconcile_source_embeddings(
    sessions: async_sessionmaker[AsyncSession], *, enabled: bool,
) -> int:
    if not enabled:
        return 0

    from bebshax.jobs.scheduling import retryable_job_key, schedule_retryable_jobs

    key = literal(f"source-embed:{EMBEDDING_SPACE}:") + Source.id
    chunks_missing_embedding = select(SourceChunk.id).where(
        SourceChunk.workspace_id == Source.workspace_id,
        SourceChunk.source_id == Source.id,
        missing_embedding(),
    ).exists()
    candidates = (
        select(key, func.jsonb_build_object(
            "source_id", Source.id, "workspace_id", Source.workspace_id, "study_id", Source.study_id,
        ))
        .where(
            Source.status == "READY",
            Source.created_at > func.statement_timestamp() - SOURCE_RETENTION,
            chunks_missing_embedding,
            retryable_job_key(key, cooldown=_EMBEDDING_RETRY_COOLDOWN),
        )
        .order_by(Source.created_at, Source.id)
        .limit(100)
    )
    async with sessions.begin() as session:
        return await schedule_retryable_jobs(
            session, SOURCE_EMBED_JOB_KIND, candidates, cooldown=_EMBEDDING_RETRY_COOLDOWN,
        )


async def embed_source_job(
    payload: Mapping[str, str],
    *,
    session_factory: async_sessionmaker[AsyncSession],
    fence: Callable[[AsyncSession], Awaitable[None]],
    embeddings: EvidenceEmbeddings | None,
) -> dict[str, str]:
    if embeddings is None:
        return {"status": "SKIPPED"}

    scope = (
        *source_job_scope(payload),
        Source.status == "READY",
        Source.created_at > func.statement_timestamp() - SOURCE_RETENTION,
    )
    target = select(Source.id).where(*scope)
    chunks = (
        select(SourceChunk.id, SourceChunk.text)
        .join(Source, (Source.workspace_id == SourceChunk.workspace_id) & (Source.id == SourceChunk.source_id))
        .where(*scope, missing_embedding())
        .order_by(SourceChunk.ordinal)
        .limit(EMBEDDING_BATCH_SIZE)
    )
    table = SourceChunk.__table__
    persist = (
        update(table)
        .where(table.c.id == bindparam("chunk_id"), table.c.source_id == payload["source_id"],
               table.c.workspace_id == payload["workspace_id"], missing_embedding())
        .values(embedding=bindparam("vector"), embedding_space=EMBEDDING_SPACE)
    )

    try:
        while True:
            async with session_factory() as session:
                batch = (await session.execute(chunks)).all()
            if not batch:
                return {"status": "COMPLETE"}
            vectors = await embeddings.index([row.text for row in batch])
            async with session_factory.begin() as session:
                await fence(session)
                if await session.scalar(target.with_for_update()) is None:
                    return {"status": "SKIPPED"}
                await session.execute(persist, [
                    {"chunk_id": row.id, "vector": vector} for row, vector in zip(batch, vectors, strict=True)
                ])
    except SQLAlchemyError:
        raise RuntimeError("Could not persist Source embeddings.") from None

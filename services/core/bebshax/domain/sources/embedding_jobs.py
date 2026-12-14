"""Background backfill from searchable Source Chunks."""
from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import bindparam, func, select, text, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bebshax.data.models import Source, SourceChunk
if TYPE_CHECKING:
    from bebshax.jobs.queue import Job, JobQueue

from .embedding import EMBEDDING_BATCH_SIZE, EMBEDDING_SPACE, EvidenceEmbeddings, missing_embedding
from .policy import SOURCE_RETENTION

SOURCE_EMBED_JOB_KIND = "source.embed"

# A stable queue key makes concurrent sweeps idempotent. Exhausted jobs and jobs
# with later incompatible vectors can be scheduled again after a cooldown.
_schedule = text("""
    WITH selected AS (
        SELECT s.id, s.workspace_id, s.study_id,
               'source-embed:' || :space || ':' || s.id AS job_key
        FROM source s
        LEFT JOIN jobs j ON j.idempotency_key = 'source-embed:' || :space || ':' || s.id
        WHERE s.status = 'READY' AND s.created_at > statement_timestamp() - :retention
          AND (j.id IS NULL OR (j.status IN ('failed', 'succeeded')
               AND j.updated_at < statement_timestamp() - interval '1 hour'))
          AND EXISTS (
              SELECT 1 FROM source_chunk c
              WHERE c.workspace_id = s.workspace_id AND c.source_id = s.id
                AND (c.embedding IS NULL OR c.embedding_space IS DISTINCT FROM :space)
          )
        ORDER BY s.created_at, s.id
        LIMIT 100
    )
    INSERT INTO jobs (id, kind, idempotency_key, payload)
    SELECT gen_random_uuid(), :kind, job_key,
           jsonb_build_object('source_id', id, 'workspace_id', workspace_id, 'study_id', study_id)
    FROM selected
    ON CONFLICT (idempotency_key) WHERE idempotency_key IS NOT NULL DO UPDATE
       SET status = 'queued', attempts = 0, run_after = now(), updated_at = now(),
           locked_at = NULL, last_error = NULL, result = NULL, cancel_requested = false
     WHERE jobs.kind = excluded.kind AND jobs.status IN ('failed', 'succeeded')
       AND jobs.updated_at < statement_timestamp() - interval '1 hour'
    RETURNING id
""")


async def reconcile_source_embeddings(
    sessions: async_sessionmaker[AsyncSession], *, enabled: bool,
) -> int:
    if not enabled:
        return 0
    async with sessions.begin() as session:
        result = await session.execute(_schedule, {
            "space": EMBEDDING_SPACE, "retention": SOURCE_RETENTION, "kind": SOURCE_EMBED_JOB_KIND,
        })
        return len(result.all())


async def embed_source_job(
    job: Job, *, session_factory: async_sessionmaker[AsyncSession], queue: JobQueue,
    embeddings: EvidenceEmbeddings | None,
) -> dict[str, str]:
    from bebshax.jobs.worker import LeaseLostError

    if embeddings is None:
        return {"status": "SKIPPED"}

    scope = (
        Source.id == job.payload["source_id"],
        Source.workspace_id == job.payload["workspace_id"],
        Source.study_id == job.payload["study_id"],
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
        .where(table.c.id == bindparam("chunk_id"), table.c.source_id == job.payload["source_id"],
               table.c.workspace_id == job.payload["workspace_id"], missing_embedding())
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
                if not await queue.fence_lease(session, job.id, job.attempts):
                    raise LeaseLostError("Source embedding lease lost")
                if await session.scalar(target.with_for_update()) is None:
                    return {"status": "SKIPPED"}
                await session.execute(persist, [
                    {"chunk_id": row.id, "vector": vector} for row, vector in zip(batch, vectors, strict=True)
                ])
    except SQLAlchemyError:
        raise RuntimeError("Could not persist Source embeddings.") from None

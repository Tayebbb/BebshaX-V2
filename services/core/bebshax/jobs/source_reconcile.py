"""Publish a durable failure for exhausted Source ingestion jobs."""

from sqlalchemy import String, and_, column, delete, func, select, table
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.data.models.sources import Source, SourceChunk, SourceIngestionRequest, SourceStagedUpload
from bebshax.domain.sources.dispatch import SOURCE_INGEST_JOB_KIND
from bebshax.domain.sources.policy import SOURCE_RETENTION

_jobs = table(
    "jobs",
    column("idempotency_key", String),
    column("kind", String),
    column("status", String),
    column("payload", JSONB),
)


async def reconcile_failed_source_jobs(
    session: AsyncSession,
    *,
    idempotency_key: str | None = None,
    limit: int = 100,
) -> int:
    """Fail pending Sources with a scoped, terminal queue job, including lost final leases."""
    request = SourceIngestionRequest
    stmt = (
        select(Source)
        .join(request, and_(request.source_id == Source.id, request.workspace_id == Source.workspace_id))
        .join(_jobs, _jobs.c.idempotency_key == request.idempotency_key)
        .where(
            request.job_kind == SOURCE_INGEST_JOB_KIND,
            _jobs.c.kind == SOURCE_INGEST_JOB_KIND,
            _jobs.c.status == "failed",
            _jobs.c.payload["source_id"].astext == Source.id,
            _jobs.c.payload["workspace_id"].astext == Source.workspace_id,
            _jobs.c.payload["study_id"].astext == Source.study_id,
            Source.status == "PENDING",
            Source.created_at > func.clock_timestamp() - SOURCE_RETENTION,
        )
        .order_by(request.created_at, request.id)
        .limit(limit)
        .with_for_update(of=Source, skip_locked=True)
    )
    if idempotency_key is not None:
        stmt = stmt.where(request.idempotency_key == idempotency_key)

    sources = (await session.scalars(stmt)).all()
    for source in sources:
        await session.execute(delete(SourceChunk).where(
            SourceChunk.workspace_id == source.workspace_id, SourceChunk.source_id == source.id,
        ))
        await session.execute(delete(SourceStagedUpload).where(
            SourceStagedUpload.workspace_id == source.workspace_id, SourceStagedUpload.source_id == source.id,
        ))
        source.status = "FAILED"
        source.error_message = "Source ingestion could not be completed."
    return len(sources)

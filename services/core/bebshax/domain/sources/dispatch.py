"""Send durable Source ingestion requests to the worker queue."""
from __future__ import annotations

import os
from typing import TYPE_CHECKING

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.data.models.sources import Source, SourceIngestionRequest

from .policy import SOURCE_RETENTION

if TYPE_CHECKING:
    from bebshax.jobs.queue import JobQueue

SOURCE_INGEST_JOB_KIND = "source.ingest"


def source_ingestion_enabled() -> bool:
    return os.environ.get("SOURCE_INGESTION_ENABLED", "").strip().lower() in {"1", "true", "yes"}


async def reconcile_pending_source_dispatches(
    session: AsyncSession,
    queue: JobQueue,
    *,
    limit: int = 100,
) -> int:
    """Enqueue pending Sources under the caller's transaction and persist the dispatch marker."""
    if not source_ingestion_enabled():
        return 0

    request = SourceIngestionRequest
    stmt = (
        select(request, Source.study_id)
        .join(Source, (Source.workspace_id == request.workspace_id) & (Source.id == request.source_id))
        .where(
            request.status == "PENDING",
            request.job_kind == SOURCE_INGEST_JOB_KIND,
            Source.status == "PENDING",
            Source.created_at > func.clock_timestamp() - SOURCE_RETENTION,
        )
        .order_by(request.created_at, request.id)
        .limit(limit)
        .with_for_update(of=Source, skip_locked=True)
    )
    rows = (await session.execute(stmt)).all()
    for handoff, study_id in rows:
        payload = {
            **handoff.payload,
            "source_id": handoff.source_id,
            "study_id": study_id,
            "workspace_id": handoff.workspace_id,
        }
        await queue.enqueue(SOURCE_INGEST_JOB_KIND, payload, idempotency_key=handoff.idempotency_key)
        handoff.status = "DISPATCHED"

    return len(rows)

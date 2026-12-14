"""Remove Sources at the end of the evidence retention window."""

from datetime import datetime

from sqlalchemy import Interval, delete, func, literal, select
from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.data.models.sources import Source

from .policy import SOURCE_RETENTION


async def expire_sources(
    session: AsyncSession,
    *,
    now: datetime | None = None,
    limit: int = 100,
) -> int:
    """Purge a batch of expired Sources and their dependent evidence."""
    cutoff = (
        now - SOURCE_RETENTION
        if now is not None
        else func.statement_timestamp() - literal(SOURCE_RETENTION, type_=Interval())
    )
    expired = (
        select(Source.id)
        .where(Source.created_at <= cutoff)
        .order_by(Source.created_at, Source.id)
        .limit(limit)
        .with_for_update(skip_locked=True)
    )
    # Foreign-key cascades remove chunks, staged uploads, and ingestion requests.
    # Snapshot pins and Citation targets are independent of the Source rows.
    purged = await session.scalars(delete(Source).where(Source.id.in_(expired)).returning(Source.id))
    return len(purged.all())

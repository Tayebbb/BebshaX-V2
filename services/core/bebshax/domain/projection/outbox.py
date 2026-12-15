"""Write projection requests in the same transaction as the canonical change, so none is ever lost."""
from __future__ import annotations

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.data.models import ProjectionOutbox

TARGETS = ("GRAPH", "LAKEHOUSE")


async def enqueue_projection(session: AsyncSession, workspace_id: str, run_id: str, source_version: int) -> None:
    """One PENDING row per target; re-enqueueing the same version is a no-op."""
    rows = [{"workspace_id": workspace_id, "run_id": run_id, "target": t, "source_version": source_version}
            for t in TARGETS]
    await session.execute(insert(ProjectionOutbox).values(rows).on_conflict_do_nothing(
        constraint="uq_projection_outbox_version"))

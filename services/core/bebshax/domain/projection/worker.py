"""Drain the projection outbox: copy each pending published Run into the graph and the lakehouse.

Rules (10 §5): projections never change the Run; a failure is retried with a cap and then left as ERROR with a
code; a newer version of the same Run makes older rows STALE; a target that is switched off keeps its rows
PENDING so they catch up once it is enabled. Rows are claimed with SKIP LOCKED, so several workers can drain
at once without doing the same row twice. The stores' writes are idempotent (MERGE), so a retry after a crash
is safe.
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bebshax.data.models import ProjectionOutbox

from .record import load_run_record

PROJECTION_JOB_KIND = "projection.drain"
MAX_ATTEMPTS = 5
log = logging.getLogger("bebshax.projection")


def _project(target: str, rec: dict, graph, lakehouse) -> None:
    if target == "GRAPH":
        if rec["sources"]:
            graph.project_sources(rec["workspace_id"], rec["sources"])
        graph.project_run(rec, rec["version"])
    else:
        lakehouse.project_run(rec)


async def drain(sessions: async_sessionmaker[AsyncSession], *, graph=None, lakehouse=None, limit: int = 20,
                max_attempts: int = MAX_ATTEMPTS) -> dict:
    """Process up to `limit` pending rows. Returns counts by outcome."""
    enabled = [t for t, store in (("GRAPH", graph), ("LAKEHOUSE", lakehouse)) if store is not None]
    counts = {"DONE": 0, "ERROR": 0, "STALE": 0, "RETRY": 0}
    if not enabled:
        return counts
    async with sessions.begin() as session:
        rows = (await session.scalars(
            select(ProjectionOutbox).where(ProjectionOutbox.state == "PENDING", ProjectionOutbox.target.in_(enabled))
            .order_by(ProjectionOutbox.created_at, ProjectionOutbox.id).limit(limit)
            .with_for_update(skip_locked=True))).all()
        for row in rows:
            newest = await session.scalar(select(func.max(ProjectionOutbox.source_version)).where(
                ProjectionOutbox.workspace_id == row.workspace_id, ProjectionOutbox.run_id == row.run_id,
                ProjectionOutbox.target == row.target))
            if newest > row.source_version:
                _finish(row, "STALE")
                counts["STALE"] += 1
                continue
            rec = await load_run_record(session, row.workspace_id, row.run_id)
            if rec is None or rec["status"] != "PUBLISHED":
                _finish(row, "ERROR", "NOT_PUBLISHED")
                counts["ERROR"] += 1
                continue
            try:
                _project(row.target, rec, graph, lakehouse)
            except Exception as e:  # store down, schema refusal…: never fails the Run
                row.attempts += 1
                row.last_error = f"{type(e).__name__}: {str(e)[:300]}"
                if row.attempts >= max_attempts:
                    _finish(row, "ERROR", f"{row.target}_FAILED")
                    counts["ERROR"] += 1
                else:
                    counts["RETRY"] += 1
                log.warning("projection %s of %s failed (attempt %s): %s", row.target, row.run_id, row.attempts,
                    row.last_error)
                continue
            _finish(row, "DONE")
            counts["DONE"] += 1
    return counts


def _finish(row: ProjectionOutbox, state: str, code: str | None = None) -> None:
    row.state, row.error_code = state, code
    row.processed_at = datetime.now(UTC)


async def run_projection_job(job, *, session_factory: async_sessionmaker[AsyncSession]) -> dict:
    """Job handler: drain pending projections with the stores the deployment has switched on."""
    from .stores import graph_from_env, lakehouse_from_env
    graph, lakehouse = graph_from_env(), lakehouse_from_env()
    try:
        return await drain(session_factory, graph=graph, lakehouse=lakehouse,
                           limit=int((job.payload or {}).get("limit", 20)))
    finally:
        if graph is not None:
            graph.close()

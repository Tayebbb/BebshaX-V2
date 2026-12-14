"""Job-layer reconciler bridging INF-05 JobQueue state with Run outbox & recovery."""

from __future__ import annotations

from typing import Any, Awaitable, Callable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bebshax.data.models.runs import ACTIVE_STATES, Run
from bebshax.domain.runs.dispatch import reconcile_pending_dispatches
from bebshax.domain.runs.events import TERMINAL_STATES
from bebshax.domain.runs.expiry import expire_run_recordings
from bebshax.domain.runs.reconcile import reconcile_terminal_job
from bebshax.domain.sources.dispatch import SOURCE_INGEST_JOB_KIND
from bebshax.domain.sources.ingestion_reconcile import reconcile_failed_source_jobs
from bebshax.jobs.queue import Job, JobQueue


async def reconcile_runs(
    session_factory: async_sessionmaker[AsyncSession],
    queue: JobQueue,
    *,
    limit: int = 100,
) -> dict[str, int]:
    """Sweep pending dispatches and reconcile active Runs whose latest job is terminal."""
    dispatched = 0
    reconciled = 0
    expired = 0

    async with session_factory() as session:
        async with session.begin():
            dispatched = await reconcile_pending_dispatches(session, queue, limit=limit)
            expired = await expire_run_recordings(session, limit=limit)

        active_stmt = select(Run.id, Run.workspace_id, Run.status).where(Run.status.in_(ACTIVE_STATES))
        async with session.begin():
            active_runs = [dict(r) for r in (await session.execute(active_stmt)).mappings().all()]
        if active_runs:
            latest_jobs = await queue.get_latest_jobs_for_runs([str(r["id"]) for r in active_runs])
            for run_row in active_runs:
                run_id = str(run_row["id"])
                job = latest_jobs.get(run_id)
                if job is None or job.status not in ("failed", "cancelled"):
                    continue
                if job.payload.get("workspace_id") != run_row["workspace_id"]:
                    continue
                async with session.begin():
                    outcome = await reconcile_terminal_job(
                        session,
                        workspace_id=str(run_row["workspace_id"]),
                        run_id=run_id,
                        job_status=job.status,
                        job_kind=job.kind,
                        last_error=job.last_error,
                    )
                    if outcome in TERMINAL_STATES:
                        reconciled += 1

    return {"dispatched": dispatched, "reconciled": reconciled, "expired": expired}


def make_on_job_terminal(
    session_factory: async_sessionmaker[AsyncSession],
) -> Callable[[Job, str, str | None], Awaitable[Any]]:
    """Build a callback for JobWorker to reconcile Runs and Sources after terminal jobs."""

    async def _on_job_terminal(job: Job, job_status: str, last_error: str | None) -> None:
        if job.kind == SOURCE_INGEST_JOB_KIND:
            if job_status == "failed" and job.idempotency_key is not None:
                async with session_factory.begin() as session:
                    await reconcile_failed_source_jobs(session, idempotency_key=job.idempotency_key)
            return

        workspace_id = job.payload.get("workspace_id")
        if not job.run_id or not isinstance(workspace_id, str):
            return
        async with session_factory() as session:
            async with session.begin():
                await reconcile_terminal_job(
                    session,
                    run_id=job.run_id,
                    workspace_id=workspace_id,
                    job_kind=job.kind,
                    job_status=job_status,
                    last_error=last_error,
                )

    return _on_job_terminal

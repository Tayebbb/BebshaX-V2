"""Worker handler for materializing a REPLAY Run from a recorded RunEvent stream."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Awaitable, Callable

from sqlalchemy import insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bebshax.data.models.runs import Run, RunEvent
from bebshax.demo.replay import build_replay
from bebshax.domain.runs.events import serialize_run_event
from bebshax.domain.runs.store import LeaseLostError
from bebshax.jobs.queue import Job

LeaseCheck = Callable[[], Awaitable[bool]]
CancelCheck = Callable[[], Awaitable[bool]]


def _parse_iso_ts(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


async def run_replay_job(
    job: Job,
    is_cancelled: CancelCheck | None = None,
    *,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
    queue: Any = None,
    lease_check: LeaseCheck | None = None,
) -> dict[str, Any]:
    """Copy a terminal Run's recorded events into a REPLAY Run without model calls."""
    from bebshax.jobs.worker import JobCancelledError

    if session_factory is None:
        raise RuntimeError("session_factory is required for run.replay jobs")

    payload = job.payload or {}
    run_id = str(job.run_id or payload["run_id"])
    workspace_id = str(payload["workspace_id"])

    if is_cancelled is not None and await is_cancelled():
        raise JobCancelledError(f"Job {job.id} cancelled")

    effective_lease_check = lease_check
    if effective_lease_check is None and queue is not None:
        async def _queue_lease_check() -> bool:
            return bool(await queue.refresh_lock(job.id, attempt=job.attempts))
        effective_lease_check = _queue_lease_check

    async with session_factory() as session:
        async with session.begin():
            locked_stmt = (
                select(Run.__table__)
                .where(Run.workspace_id == workspace_id, Run.id == run_id)
                .with_for_update()
            )
            replay_row = (await session.execute(locked_stmt)).mappings().one_or_none()
            if replay_row is None:
                return {"run_id": run_id, "status": "NOT_FOUND"}
            replay_run = dict(replay_row)
            if replay_run["mode"] != "REPLAY" or replay_run["status"] not in ("QUEUED", "RUNNING"):
                return {"run_id": run_id, "status": replay_run["status"]}

            source_run_id = str(replay_run.get("replayed_from_run_id") or payload.get("source_run_id") or "")
            source_stmt = select(Run.__table__).where(
                Run.workspace_id == workspace_id,
                Run.id == source_run_id,
            )
            source_row = (await session.execute(source_stmt)).mappings().one_or_none()
            if source_row is None:
                raise RuntimeError(f"Source Run {source_run_id} not found for Replay {run_id}")
            source_run = dict(source_row)

            ev_stmt = (
                select(
                    RunEvent.run_id,
                    RunEvent.seq,
                    RunEvent.schema_version,
                    RunEvent.ts,
                    RunEvent.mode,
                    RunEvent.type,
                    RunEvent.node,
                    RunEvent.payload,
                )
                .where(
                    RunEvent.workspace_id == workspace_id,
                    RunEvent.run_id == source_run_id,
                )
                .order_by(RunEvent.seq.asc())
            )
            raw_events = [dict(r) for r in (await session.execute(ev_stmt)).mappings().all()]
            serialized_events = [serialize_run_event(r) for r in raw_events]
            rep = build_replay(serialized_events, run_id)

            if effective_lease_check is not None and not await effective_lease_check():
                raise LeaseLostError(f"Worker lost lease before committing Replay {run_id}")

            event_rows = [
                {
                    "workspace_id": workspace_id,
                    "run_id": run_id,
                    "seq": int(ev["seq"]),
                    "schema_version": int(ev.get("schema_version", 1)),
                    "ts": _parse_iso_ts(ev["ts"]),
                    "mode": "REPLAY",
                    "type": ev["type"],
                    "node": ev.get("node"),
                    "payload": ev["payload"],
                }
                for ev in rep.events
            ]
            if event_rows:
                await session.execute(insert(RunEvent).values(event_rows))

            target_status = str(source_run["status"])
            target_failure = source_run.get("failure")
            target_degraded = bool(source_run.get("degraded")) or rep.badge.degraded
            replay_values: dict[str, Any] = {
                "status": target_status,
                "failure": target_failure,
                "degraded": target_degraded,
                "event_seq": len(rep.events),
                "version": Run.version + 1,
            }
            if replay_run.get("terminal_at") is None:
                replay_values["terminal_at"] = datetime.now(timezone.utc)
            await session.execute(
                update(Run)
                .where(Run.workspace_id == workspace_id, Run.id == run_id)
                .values(**replay_values)
            )

    return {
        "run_id": run_id,
        "status": target_status,
        "events_copied": len(rep.events),
    }

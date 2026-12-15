"""Shared C-02 RunEvent writer and serializer for API and worker transitions."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.data.models.runs import ACTIVE_STATES, RUN_STATES, Run, RunEvent

TERMINAL_STATES = frozenset(RUN_STATES.split()) - frozenset(ACTIVE_STATES)


async def fetch_run_stream_state(
    session: AsyncSession,
    *,
    workspace_id: str,
    run_id: str,
) -> dict[str, Any] | None:
    """Fetch the current Run status, mode, committed event_seq, and expiry timestamp."""
    stmt = select(Run.id, Run.status, Run.mode, Run.event_seq, Run.recording_expired_at).where(
        Run.workspace_id == workspace_id,
        Run.id == run_id,
    )
    res = await session.execute(stmt)
    row = res.mappings().one_or_none()
    return dict(row) if row is not None else None


async def fetch_run_events_after(
    session: AsyncSession,
    *,
    workspace_id: str,
    run_id: str,
    after_seq: int,
    limit: int = 200,
) -> list[dict[str, Any]]:
    """Fetch committed C-02 RunEvents strictly after `after_seq` in seq order."""
    stmt = (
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
            RunEvent.run_id == run_id,
            RunEvent.seq > after_seq,
        )
        .order_by(RunEvent.seq.asc())
        .limit(limit)
    )
    res = await session.execute(stmt)
    return [serialize_run_event(dict(row)) for row in res.mappings().all()]


def serialize_run_event(row: dict[str, Any]) -> dict[str, Any]:
    """Serialize a `run_event` row into a C-02 RunEvent envelope."""
    ts = row["ts"]
    if isinstance(ts, datetime):
        ts_str = ts.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    else:
        ts_str = str(ts)
    run_id = row["run_id"]
    seq = int(row["seq"])
    return {
        "schema_version": int(row.get("schema_version", 1)),
        "id": f"{run_id}:{seq}",
        "run_id": run_id,
        "seq": seq,
        "ts": ts_str,
        "mode": row["mode"],
        "type": row["type"],
        "node": row.get("node"),
        "payload": dict(row["payload"]),
    }


async def append_run_event(
    session: AsyncSession,
    *,
    workspace_id: str,
    run_id: str,
    mode: str,
    type_: str,
    node: str | None,
    payload: dict[str, Any],
    dedupe_key: str | None = None,
) -> dict[str, Any] | None:
    """Append a C-02 event in the caller's transaction, allocating gapless seq.

    When `dedupe_key` is provided and already persisted for `run_id`, returns `None`
    without advancing `run.event_seq`.
    """
    if dedupe_key is not None:
        existing_stmt = select(RunEvent.seq).where(
            RunEvent.workspace_id == workspace_id,
            RunEvent.run_id == run_id,
            RunEvent.dedupe_key == dedupe_key,
        )
        existing = await session.execute(existing_stmt)
        if existing.scalar_one_or_none() is not None:
            return None

    seq_stmt = (
        update(Run)
        .where(Run.workspace_id == workspace_id, Run.id == run_id)
        .values(event_seq=Run.event_seq + 1)
        .returning(Run.event_seq)
    )
    seq_res = await session.execute(seq_stmt)
    seq_row = seq_res.mappings().one_or_none()
    if seq_row is None:
        raise LookupError(f"Run {run_id} not found in workspace {workspace_id}")
    seq = int(seq_row["event_seq"])

    insert_stmt = (
        insert(RunEvent)
        .values(
            workspace_id=workspace_id,
            run_id=run_id,
            seq=seq,
            schema_version=1,
            mode=mode,
            type=type_,
            node=node,
            payload=payload,
            dedupe_key=dedupe_key,
        )
        .returning(RunEvent.__table__)
    )
    res = await session.execute(insert_stmt)
    row = dict(res.mappings().one())
    return serialize_run_event(row)

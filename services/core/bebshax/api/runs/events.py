"""SSE streaming and cursor validation for GET /v1/runs/{id}/events."""
from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from datetime import datetime
import json
import math
from typing import Any

from fastapi import Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bebshax.api.errors import ApiError
from bebshax.domain.runs.events import (
    TERMINAL_STATES,
    fetch_run_events_after,
    fetch_run_stream_state,
)

DEFAULT_HEARTBEAT_INTERVAL_S = 15.0
DEFAULT_POLL_INTERVAL_S = 0.2
_BATCH_SIZE = 200
SSE_HEARTBEAT = ": hb\n\n"


def format_sse_event(event: dict[str, Any]) -> str:
    """Format a serialized C-02 RunEvent dict as an SSE frame."""
    payload = json.dumps(event, separators=(",", ":"))
    return f"id: {event['id']}\nevent: {event['type']}\ndata: {payload}\n\n"


def _cursor_error(field: str, issue: str, message: str) -> ApiError:
    return ApiError(
        400,
        "VALIDATION_FAILED",
        message,
        details=[{"field": field, "issue": issue, "message": message}],
    )


def parse_replay_speed(speed: str | None) -> float:
    """Parse and validate optional positive finite SSE replay speed multiplier."""
    if speed is None:
        return 1.0
    try:
        value = float(speed)
    except ValueError as exc:
        raise _cursor_error(
            "query.speed",
            "speed_invalid",
            "speed must be a positive finite number.",
        ) from exc
    if not math.isfinite(value) or value <= 0:
        raise _cursor_error(
            "query.speed",
            "speed_invalid",
            "speed must be a positive finite number.",
        )
    return value


def _parse_sequence(digits: str, committed_tail: int) -> int:
    digits = digits.lstrip("0") or "0"
    # A longer decimal cannot belong to the committed log. Avoid converting arbitrary-size input.
    return committed_tail + 1 if len(digits) > len(str(committed_tail)) else int(digits)


def resolve_stream_cursor(
    run_id: str,
    *,
    event_seq: int,
    last_event_id: str | None,
    after_seq: str | None,
) -> int:
    """Resolve and validate the SSE resume cursor before opening the stream."""
    if last_event_id is not None:
        parts = last_event_id.split(":")
        if len(parts) != 2 or not parts[0] or not (parts[1].isascii() and parts[1].isdigit()):
            raise _cursor_error(
                "header.Last-Event-ID",
                "cursor_invalid",
                "Malformed Last-Event-ID cursor.",
            )
        cursor_run_id, seq_str = parts
        cursor = _parse_sequence(seq_str, event_seq)
        if cursor < 1:
            raise _cursor_error(
                "header.Last-Event-ID",
                "cursor_invalid",
                "Malformed Last-Event-ID cursor.",
            )
        if cursor_run_id != run_id:
            raise _cursor_error(
                "header.Last-Event-ID",
                "cursor_mismatch",
                "Last-Event-ID does not belong to this Run.",
            )
    elif after_seq is not None:
        if not (after_seq.isascii() and after_seq.isdigit()):
            raise _cursor_error(
                "query.after_seq",
                "cursor_invalid",
                "after_seq must be a non-negative integer.",
            )
        cursor = _parse_sequence(after_seq, event_seq)
    else:
        cursor = 0

    if cursor > event_seq:
        raise _cursor_error(
            "cursor",
            "cursor_ahead_of_tail",
            f"Cursor {cursor} exceeds committed event_seq {event_seq}.",
        )
    return cursor


async def _fetch_poll_batch(
    poll_session: AsyncSession,
    *,
    workspace_id: str,
    run_id: str,
    after_seq: int,
) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    run_state = await fetch_run_stream_state(
        poll_session, workspace_id=workspace_id, run_id=run_id
    )
    events = await fetch_run_events_after(
        poll_session,
        workspace_id=workspace_id,
        run_id=run_id,
        after_seq=after_seq,
        limit=_BATCH_SIZE,
    )
    return run_state, events


async def _poll_once(
    *,
    session: AsyncSession,
    session_factory: async_sessionmaker[AsyncSession] | None,
    workspace_id: str,
    run_id: str,
    after_seq: int,
) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    if session_factory is not None:
        async with session_factory() as poll_session:
            return await _fetch_poll_batch(
                poll_session, workspace_id=workspace_id, run_id=run_id, after_seq=after_seq
            )

    return await _fetch_poll_batch(
        session, workspace_id=workspace_id, run_id=run_id, after_seq=after_seq
    )


async def open_run_event_stream(
    request: Request,
    session: AsyncSession,
    *,
    workspace_id: str,
    run_id: str,
    last_event_id: str | None,
    after_seq: str | None,
    speed: str | None = None,
) -> StreamingResponse:
    """Validate cursor and return a resumable SSE StreamingResponse."""
    run_state = await fetch_run_stream_state(
        session, workspace_id=workspace_id, run_id=run_id
    )
    if run_state is None:
        raise ApiError(404, "NOT_FOUND", "Resource was not found.")

    is_replay = str(run_state["mode"]) == "REPLAY"
    replay_speed = parse_replay_speed(speed) if is_replay else 1.0

    cursor = resolve_stream_cursor(
        run_id,
        event_seq=int(run_state["event_seq"]),
        last_event_id=last_event_id,
        after_seq=after_seq,
    )

    if run_state.get("recording_expired_at") is not None and cursor < int(run_state["event_seq"]):
        raise ApiError(
            410,
            "RECORDING_EXPIRED",
            "Run recording has expired and is no longer available.",
        )

    session_factory = getattr(request.app.state, "session_factory", None)
    if (
        session_factory is not None
        and callable(getattr(session, "in_transaction", None))
        and session.in_transaction()
    ):
        await session.rollback()

    heartbeat_s = float(
        getattr(request.app.state, "sse_heartbeat_interval_s", DEFAULT_HEARTBEAT_INTERVAL_S)
    )
    poll_s = float(
        getattr(request.app.state, "sse_poll_interval_s", DEFAULT_POLL_INTERVAL_S)
    )

    async def _generate() -> AsyncIterator[str]:
        last_sent_seq = cursor
        loop = asyncio.get_running_loop()
        last_emit_at = loop.time()
        prev_event_ts: datetime | None = None

        try:
            while True:
                if await request.is_disconnected():
                    break

                state, events = await _poll_once(
                    session=session,
                    session_factory=session_factory,
                    workspace_id=workspace_id,
                    run_id=run_id,
                    after_seq=last_sent_seq,
                )

                for event in events:
                    if is_replay:
                        event_ts = datetime.fromisoformat(str(event["ts"]).replace("Z", "+00:00"))
                        if prev_event_ts is not None:
                            gap_s = max(0.0, (event_ts - prev_event_ts).total_seconds()) / replay_speed
                            if gap_s > 0:
                                deadline = loop.time() + gap_s
                                while True:
                                    if await request.is_disconnected():
                                        return
                                    now = loop.time()
                                    remaining = deadline - now
                                    if remaining <= 0:
                                        break
                                    elapsed = now - last_emit_at
                                    if elapsed >= heartbeat_s:
                                        last_emit_at = now
                                        yield SSE_HEARTBEAT
                                        continue
                                    await asyncio.sleep(min(remaining, max(0.0, heartbeat_s - elapsed)))
                        prev_event_ts = event_ts

                    last_sent_seq = int(event["seq"])
                    last_emit_at = loop.time()
                    yield format_sse_event(event)

                if len(events) >= _BATCH_SIZE:
                    continue

                if state is None or state.get("recording_expired_at") is not None:
                    break
                if state["status"] in TERMINAL_STATES and last_sent_seq >= int(state["event_seq"]):
                    break

                now = loop.time()
                elapsed = now - last_emit_at
                if elapsed >= heartbeat_s:
                    last_emit_at = now
                    yield SSE_HEARTBEAT
                    continue

                sleep_for = min(poll_s, max(0.0, heartbeat_s - elapsed))
                await asyncio.sleep(sleep_for)
        finally:
            cleanup_hook = getattr(request.app.state, "on_sse_stream_closed", None)
            if callable(cleanup_hook):
                cleanup_hook(run_id)

    return StreamingResponse(
        _generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )

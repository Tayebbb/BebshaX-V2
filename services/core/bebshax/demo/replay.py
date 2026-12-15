"""REPLAY engine (INF-09, 06 §5-§7, BR-12).

A replay is a new run that re-emits the recorded event stream of a finished run. Every event keeps
its `seq`, `type`, `node` and `payload` exactly; only the envelope changes:

    mode    -> "REPLAY"                 (always; this is what the UI badge reads)
    run_id  -> the new run's id
    id      -> "<new run_id>:<seq>"
    ts      -> new start time + the event's original offset from the first event

The replay never calls a model and never re-runs the graph, so it cannot drift from the recording.
`ReplayBadge` carries what the UI needs to say "REPLAY — recorded run from <timestamp>" on every
screen (08 §7 fallback ladder step 4). The source run's own mode (LIVE/LOCAL/FAKE) and its
`degraded` flag are kept in the badge so a replayed FAKE or degraded run is never shown as a clean
LIVE result.

Where the events come from and go to is a port: `JsonlEventSource`/`ListEventSink` here, the
run_event repository (Pantha, BE-05) behind `POST /v1/runs/{id}:replay` (BE-04) later.
"""

from __future__ import annotations

import argparse
import asyncio
import copy
import json
import sys
from collections.abc import AsyncIterator, Awaitable, Callable, Iterable, Sequence
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol

REPLAY_MODE = "REPLAY"
RECORDABLE_MODES = frozenset({"LIVE", "LOCAL", "FAKE"})
TERMINAL_EVENT_TYPES = frozenset({"run.completed", "run.failed", "run.cancelled"})
ENVELOPE_CHANGED = ("mode", "run_id", "id", "ts")


class ReplayError(ValueError):
    """The source stream cannot be replayed (not finished, broken, or already a replay)."""


@dataclass(frozen=True)
class ReplayBadge:
    """Data for the persistent REPLAY badge (BR-12, FR-13). Rendered by the UI on every screen."""

    replayed_from_run_id: str
    source_mode: str
    recorded_at: str
    recorded_status: str
    degraded: bool
    mode: str = REPLAY_MODE

    @property
    def label(self) -> str:
        extra = []
        if self.source_mode != "LIVE":
            extra.append(f"{self.source_mode} run")
        if self.degraded:
            extra.append("degraded")
        suffix = f" ({', '.join(extra)})" if extra else ""
        return f"REPLAY — recorded run from {self.recorded_at}{suffix}"

    def as_dict(self) -> dict[str, Any]:
        return {**asdict(self), "label": self.label}


@dataclass(frozen=True)
class Replay:
    run_id: str
    badge: ReplayBadge
    events: list[dict[str, Any]] = field(repr=False)


def _parse_ts(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def _format_ts(t: datetime) -> str:
    return t.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _check_source(events: Sequence[dict[str, Any]]) -> None:
    if not events:
        raise ReplayError("source run has no events")
    run_ids = {e.get("run_id") for e in events}
    if len(run_ids) != 1:
        raise ReplayError(f"source stream mixes runs: {sorted(map(str, run_ids))}")
    modes = {e.get("mode") for e in events}
    if REPLAY_MODE in modes:
        raise ReplayError("source is already a REPLAY; replay the original recording instead")
    if len(modes) != 1 or not modes <= RECORDABLE_MODES:
        raise ReplayError(f"source stream has invalid or mixed modes: {sorted(map(str, modes))}")
    seqs = [e.get("seq") for e in events]
    if seqs != list(range(1, len(events) + 1)):
        raise ReplayError("source stream seq is not gapless from 1 (incomplete recording?)")
    if events[-1].get("type") not in TERMINAL_EVENT_TYPES:
        raise ReplayError("source run has not finished (last event is not run.completed/failed/cancelled)")


def _final_status(events: Sequence[dict[str, Any]]) -> str:
    for e in reversed(events):
        if e.get("type") == "run.status_changed":
            return str(e["payload"]["to"])
    last = events[-1]
    return str(last.get("payload", {}).get("status", "UNKNOWN"))


def validate_replay_source(source_events: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Sort and validate that `source_events` is a complete, non-REPLAY recording."""
    events = sorted(source_events, key=lambda e: e.get("seq", 0))
    _check_source(events)
    return events


def build_replay(
    source_events: Sequence[dict[str, Any]],
    new_run_id: str,
    *,
    started_at: datetime | None = None,
) -> Replay:
    """Clone a finished run's events as a new REPLAY run. Pure; touches no store."""
    if not new_run_id.startswith("run_"):
        raise ReplayError("new_run_id must be a run id (run_…)")
    events = validate_replay_source(source_events)
    source_run_id = str(events[0]["run_id"])
    if new_run_id == source_run_id:
        raise ReplayError("a replay needs its own run id")
    t0 = _parse_ts(events[0]["ts"])
    start = started_at or datetime.now(timezone.utc)
    out: list[dict[str, Any]] = []
    for e in events:
        clone = copy.deepcopy(e)
        clone["mode"] = REPLAY_MODE
        clone["run_id"] = new_run_id
        clone["id"] = f"{new_run_id}:{e['seq']}"
        clone["ts"] = _format_ts(start + (_parse_ts(e["ts"]) - t0))
        out.append(clone)
    badge = ReplayBadge(
        replayed_from_run_id=source_run_id,
        source_mode=str(events[0]["mode"]),
        recorded_at=str(events[0]["ts"]),
        recorded_status=_final_status(events),
        degraded=any(e.get("type") == "model.degraded" for e in events),
    )
    return Replay(run_id=new_run_id, badge=badge, events=out)


def diff_except_mode(source: Sequence[dict[str, Any]], replay: Sequence[dict[str, Any]]) -> list[str]:
    """INF-09 acceptance check: the replay is event-identical to the source except the envelope
    fields a new run must change (mode, run_id, id, ts), and relative timing is preserved."""
    problems: list[str] = []
    if len(source) != len(replay):
        return [f"event count differs: source {len(source)} vs replay {len(replay)}"]
    if source:
        s0, r0 = _parse_ts(source[0]["ts"]), _parse_ts(replay[0]["ts"])
    for s, r in zip(source, replay, strict=True):
        where = f"seq {s.get('seq')}"
        if r.get("mode") != REPLAY_MODE:
            problems.append(f"{where}: mode is {r.get('mode')!r}, not REPLAY")
        for k in set(s) | set(r):
            if k in ENVELOPE_CHANGED:
                continue
            if s.get(k) != r.get(k):
                problems.append(f"{where}: field {k!r} differs")
        if r.get("id") != f"{r.get('run_id')}:{r.get('seq')}":
            problems.append(f"{where}: id does not match run_id:seq")
        if (_parse_ts(s["ts"]) - s0) != (_parse_ts(r["ts"]) - r0):
            problems.append(f"{where}: relative timing changed")
    return problems


async def pace(
    events: Iterable[dict[str, Any]],
    *,
    speed: float = 1.0,
    max_gap_s: float | None = None,
    sleep: Callable[[float], Awaitable[Any]] = asyncio.sleep,
) -> AsyncIterator[dict[str, Any]]:
    """Yield events at their original relative timing (06 §7), `speed` times faster.
    `max_gap_s` caps a single wait so a long recorded pause does not stall a live demo."""
    if speed <= 0:
        raise ValueError("speed must be > 0")
    prev: datetime | None = None
    for e in events:
        t = _parse_ts(e["ts"])
        if prev is not None:
            gap = max((t - prev).total_seconds(), 0.0) / speed
            if max_gap_s is not None:
                gap = min(gap, max_gap_s)
            if gap > 0:
                await sleep(gap)
        prev = t
        yield e


class EventSource(Protocol):
    async def events(self, run_id: str) -> list[dict[str, Any]]: ...


class EventSink(Protocol):
    async def append(self, event: dict[str, Any]) -> None: ...


@dataclass
class JsonlEventSource:
    """Reads one recorded run from a .jsonl file (one RunEvent per line)."""

    path: Path

    async def events(self, run_id: str | None = None) -> list[dict[str, Any]]:
        rows = [json.loads(line) for line in self.path.read_text("utf-8").splitlines() if line.strip()]
        if run_id is not None:
            rows = [r for r in rows if r.get("run_id") == run_id]
        return rows


@dataclass
class ListEventSink:
    events: list[dict[str, Any]] = field(default_factory=list)

    async def append(self, event: dict[str, Any]) -> None:
        self.events.append(event)


@dataclass
class ReplayService:
    """Clone a finished run as a REPLAY run and write its events to the sink, optionally paced."""

    source: EventSource
    sink: EventSink
    sleep: Callable[[float], Awaitable[Any]] = asyncio.sleep

    async def replay(
        self,
        source_run_id: str,
        new_run_id: str,
        *,
        speed: float | None = None,
        max_gap_s: float | None = None,
        started_at: datetime | None = None,
    ) -> Replay:
        rep = build_replay(await self.source.events(source_run_id), new_run_id, started_at=started_at)
        if speed is None:
            for e in rep.events:
                await self.sink.append(e)
        else:
            async for e in pace(rep.events, speed=speed, max_gap_s=max_gap_s, sleep=self.sleep):
                await self.sink.append(e)
        return rep


def _cli(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Write a REPLAY copy of a recorded run (.jsonl).")
    ap.add_argument("source", type=Path, help="recorded run events, one JSON object per line")
    ap.add_argument("--run-id", required=True, help="id of the new REPLAY run, e.g. run_REPLAY01")
    ap.add_argument("--out", type=Path, help="write replay events here (default: stdout)")
    ap.add_argument("--badge", type=Path, help="write the badge JSON here")
    args = ap.parse_args(argv)
    try:
        rep = build_replay(asyncio.run(JsonlEventSource(args.source).events()), args.run_id)
    except ReplayError as exc:
        print(f"cannot replay: {exc}", file=sys.stderr)
        return 2
    text = "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in rep.events)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    badge = json.dumps(rep.badge.as_dict(), ensure_ascii=False, indent=2)
    if args.badge:
        args.badge.write_text(badge + "\n", encoding="utf-8")
    print(rep.badge.label, file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli())

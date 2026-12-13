"""INF-09: a replay of a recorded run is event-identical except the envelope, always mode=REPLAY,
validates against contracts/events.schema.json, and carries badge data (BR-12)."""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from bebshax.demo import (
    JsonlEventSource,
    ListEventSink,
    ReplayError,
    ReplayService,
    build_replay,
    diff_except_mode,
    pace,
)

REPO = Path(__file__).resolve().parents[5]
FIX = REPO / "contracts" / "fixtures"
SCHEMA = Draft202012Validator(json.loads((REPO / "contracts" / "events.schema.json").read_text("utf-8")))
START = datetime(2026, 12, 26, 9, 0, tzinfo=timezone.utc)


def load(name: str) -> list[dict]:
    return asyncio.run(JsonlEventSource(FIX / name).events())


@pytest.mark.parametrize(
    "name", ["run_demo.events.jsonl", "run_policy_refused.events.jsonl", "run_degraded_budget.events.jsonl"]
)
def test_replay_is_event_identical_except_envelope(name):
    src = load(name)
    rep = build_replay(src, "run_REPLAY01", started_at=START)
    assert diff_except_mode(src, rep.events) == []
    assert {e["mode"] for e in rep.events} == {"REPLAY"}
    assert {e["run_id"] for e in rep.events} == {"run_REPLAY01"}
    assert rep.events[0]["ts"] == "2026-12-26T09:00:00.000Z"
    for e in rep.events:
        assert not list(SCHEMA.iter_errors(e)), e


def test_matches_hand_authored_replay_fixture():
    live, fixture = load("run_demo.events.jsonl"), load("run_demo_replay.events.jsonl")
    rep = build_replay(live, "run_REPLAY01", started_at=START)
    strip = lambda e: {k: v for k, v in e.items() if k not in ("run_id", "id", "ts")}  # noqa: E731
    assert [strip(e) for e in rep.events] == [strip(e) for e in fixture]


def test_badge_data():
    src = load("run_demo.events.jsonl")
    b = build_replay(src, "run_REPLAY01", started_at=START).badge
    assert b.mode == "REPLAY"
    assert b.replayed_from_run_id == src[0]["run_id"]
    assert b.source_mode == "LIVE" and b.recorded_status == "PUBLISHED" and not b.degraded
    assert b.label == f"REPLAY — recorded run from {src[0]['ts']}"
    assert b.as_dict()["label"].startswith("REPLAY")


def test_badge_never_hides_fake_or_degraded_source():
    b = build_replay(load("run_degraded_budget.events.jsonl"), "run_R2", started_at=START).badge
    assert b.degraded and "degraded" in b.label
    fake = [{**e, "mode": "FAKE"} for e in load("run_policy_refused.events.jsonl")]
    assert "FAKE run" in build_replay(fake, "run_R3", started_at=START).badge.label


def test_source_is_not_mutated():
    src = load("run_demo.events.jsonl")
    before = json.dumps(src)
    build_replay(src, "run_REPLAY01")
    assert json.dumps(src) == before


@pytest.mark.parametrize(
    "mutate,msg",
    [
        (lambda ev: [], "no events"),
        (lambda ev: ev[:-1], "not finished"),
        (lambda ev: [ev[0]] + ev[2:], "gapless"),
        (lambda ev: [{**e, "mode": "REPLAY"} for e in ev], "already a REPLAY"),
        (lambda ev: [ev[0] | {"mode": "FAKE"}] + ev[1:], "mixed modes"),
        (lambda ev: [ev[0] | {"run_id": "run_other"}] + ev[1:], "mixes runs"),
    ],
)
def test_rejects_unreplayable_sources(mutate, msg):
    with pytest.raises(ReplayError, match=msg):
        build_replay(mutate(load("run_policy_refused.events.jsonl")), "run_REPLAY01")


def test_rejects_reusing_the_source_run_id():
    src = load("run_policy_refused.events.jsonl")
    with pytest.raises(ReplayError):
        build_replay(src, src[0]["run_id"])


def test_pace_keeps_relative_timing_and_speed():
    rep = build_replay(load("run_demo.events.jsonl"), "run_R1", started_at=START)
    waits: list[float] = []

    async def fake_sleep(s):
        waits.append(s)

    async def collect(speed, cap=None):
        waits.clear()
        return [e async for e in pace(rep.events, speed=speed, max_gap_s=cap, sleep=fake_sleep)]

    out = asyncio.run(collect(1.0))
    assert out == rep.events
    total = (datetime.fromisoformat(rep.events[-1]["ts"].replace("Z", "+00:00")) - START).total_seconds()
    assert sum(waits) == pytest.approx(total)
    asyncio.run(collect(10.0))
    assert sum(waits) == pytest.approx(total / 10)
    asyncio.run(collect(1.0, cap=0.5))
    assert max(waits) <= 0.5
    with pytest.raises(ValueError):
        asyncio.run(collect(0))


def test_service_writes_all_events_to_sink():
    sink = ListEventSink()
    svc = ReplayService(JsonlEventSource(FIX / "run_demo.events.jsonl"), sink)
    src_id = load("run_demo.events.jsonl")[0]["run_id"]

    async def no_sleep(_):
        return None

    svc.sleep = no_sleep
    rep = asyncio.run(svc.replay(src_id, "run_SVC1", speed=50.0))
    assert sink.events == rep.events and len(sink.events) == 62

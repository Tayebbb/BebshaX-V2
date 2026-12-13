"""Unit tests for 30-day Run recording expiry and active Replay protection (Ticket 08)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import pytest
from sqlalchemy.sql.dml import Delete, Update
from sqlalchemy.sql.selectable import Select

from bebshax.data.models.runs import ACTIVE_STATES, Run, RunEvent
from bebshax.domain.runs.expiry import expire_run_recordings
from bebshax.domain.runs.reconcile import reconcile_terminal_job
from bebshax.domain.runs.store import PostgresRunStore


class _FakeMappings:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows

    def one(self) -> dict[str, Any]:
        assert len(self._rows) == 1
        return self._rows[0]

    def one_or_none(self) -> dict[str, Any] | None:
        return self._rows[0] if self._rows else None

    def all(self) -> list[dict[str, Any]]:
        return list(self._rows)


class _FakeResult:
    def __init__(self, rows: list[dict[str, Any]], *, rowcount: int = 0) -> None:
        self._rows = rows
        self.rowcount = rowcount

    def mappings(self) -> _FakeMappings:
        return _FakeMappings(self._rows)

    def scalar_one_or_none(self) -> Any:
        if not self._rows:
            return None
        return next(iter(self._rows[0].values()))


class _ExpirySession:
    def __init__(self) -> None:
        self.runs: dict[str, dict[str, Any]] = {}
        self.events: list[dict[str, Any]] = []

    def add_run(self, row: dict[str, Any]) -> None:
        self.runs[row["id"]] = dict(row)

    def add_event(self, row: dict[str, Any]) -> None:
        self.events.append(dict(row))

    async def execute(self, stmt, params=None) -> _FakeResult:
        if isinstance(stmt, Select):
            sql = str(stmt)
            if stmt._for_update_arg is not None:
                compiled = stmt.compile()
                vals = list(compiled.params.values())
                ws_id = next((v for v in vals if isinstance(v, str) and v.startswith("ws_")), None)
                run_id = next((v for v in vals if isinstance(v, str) and v.startswith("run_")), None)
                row = self.runs.get(run_id or "")
                if row is not None and row["workspace_id"] == ws_id:
                    return _FakeResult([dict(row)])
                return _FakeResult([])

            if "replayed_from_run_id" in sql:
                compiled = stmt.compile()
                vals = list(compiled.params.values())
                ws_id = next((v for v in vals if isinstance(v, str) and v.startswith("ws_")), None)
                src_id = next((v for v in vals if isinstance(v, str) and v.startswith("run_")), None)
                matches = [
                    {"id": r["id"]}
                    for r in self.runs.values()
                    if r["workspace_id"] == ws_id
                    and r.get("replayed_from_run_id") == src_id
                    and r["mode"] == "REPLAY"
                    and r["status"] in ACTIVE_STATES
                ]
                return _FakeResult(matches[:1])

            if "FROM run" in sql:
                compiled = stmt.compile()
                cutoff = next((v for v in compiled.params.values() if isinstance(v, datetime)), None)
                candidates = [
                    {"workspace_id": r["workspace_id"], "id": r["id"]}
                    for r in self.runs.values()
                    if r["status"] not in ACTIVE_STATES
                    and r.get("terminal_at") is not None
                    and r.get("recording_expired_at") is None
                    and (cutoff is None or r["terminal_at"] <= cutoff)
                ]
                return _FakeResult(candidates)

        if isinstance(stmt, Delete):
            compiled = stmt.compile()
            vals = list(compiled.params.values())
            ws_id = next((v for v in vals if isinstance(v, str) and v.startswith("ws_")), None)
            run_id = next((v for v in vals if isinstance(v, str) and v.startswith("run_")), None)
            before = len(self.events)
            self.events = [
                e for e in self.events if not (e["workspace_id"] == ws_id and e["run_id"] == run_id)
            ]
            return _FakeResult([], rowcount=before - len(self.events))

        if isinstance(stmt, Update):
            compiled = stmt.compile()
            vals = dict(compiled.params)
            ws_id = next((v for k, v in vals.items() if "workspace_id" in k), None)
            run_id = next((v for k, v in vals.items() if k.startswith("id_") or k == "id"), None)
            row = self.runs.get(run_id or "")
            if row is not None and (ws_id is None or row["workspace_id"] == ws_id):
                for key in ("status", "terminal_at", "recording_expired_at"):
                    if key in vals:
                        row[key] = vals[key]
            return _FakeResult([], rowcount=1 if row is not None else 0)

        raise AssertionError(f"Unexpected statement: {stmt}")


@pytest.mark.asyncio
async def test_expire_run_recordings_unit_expiry_and_retention_window() -> None:
    now = datetime(2026, 12, 13, 18, 0, 0, tzinfo=timezone.utc)
    session = _ExpirySession()

    # 31 days past terminal_at -> should expire as a unit, preserving snapshot/plan/usage
    old_id = "run_01OLD0000000000000000001"
    session.add_run(
        {
            "id": old_id,
            "workspace_id": "ws_1",
            "study_id": "std_1",
            "mode": "FAKE",
            "status": "PUBLISHED",
            "study_snapshot": {"decision_question": "Preserved question"},
            "plan": {"questions": [{"id": "q1"}]},
            "usage": {"calls": 3, "tokens_in": 100, "tokens_out": 50, "est_cost_usd": 0.01},
            "event_seq": 2,
            "terminal_at": now - timedelta(days=31),
            "recording_expired_at": None,
        }
    )
    session.add_event({"workspace_id": "ws_1", "run_id": old_id, "seq": 1, "type": "run.status_changed"})
    session.add_event({"workspace_id": "ws_1", "run_id": old_id, "seq": 2, "type": "run.completed"})

    # 29 days past terminal_at -> should NOT expire
    recent_id = "run_01REC0000000000000000001"
    session.add_run(
        {
            "id": recent_id,
            "workspace_id": "ws_1",
            "study_id": "std_1",
            "mode": "FAKE",
            "status": "PUBLISHED",
            "study_snapshot": {"decision_question": "Recent question"},
            "plan": None,
            "usage": {"calls": 1, "tokens_in": 10, "tokens_out": 5, "est_cost_usd": 0.0},
            "event_seq": 1,
            "terminal_at": now - timedelta(days=29),
            "recording_expired_at": None,
        }
    )
    session.add_event({"workspace_id": "ws_1", "run_id": recent_id, "seq": 1, "type": "run.completed"})

    # Active Run -> must NEVER expire
    active_id = "run_01ACT0000000000000000001"
    session.add_run(
        {
            "id": active_id,
            "workspace_id": "ws_1",
            "study_id": "std_1",
            "mode": "LIVE",
            "status": "RUNNING",
            "study_snapshot": {"decision_question": "Active question"},
            "plan": None,
            "usage": {"calls": 1, "tokens_in": 10, "tokens_out": 5, "est_cost_usd": 0.0},
            "event_seq": 1,
            "terminal_at": None,
            "recording_expired_at": None,
        }
    )
    session.add_event({"workspace_id": "ws_1", "run_id": active_id, "seq": 1, "type": "run.status_changed"})

    expired_count = await expire_run_recordings(session, now=now)
    assert expired_count == 1

    # Old Run: events deleted, recording_expired_at set, snapshot/plan/usage/event_seq preserved
    old_run = session.runs[old_id]
    assert old_run["recording_expired_at"] == now
    assert old_run["study_snapshot"] == {"decision_question": "Preserved question"}
    assert old_run["plan"] == {"questions": [{"id": "q1"}]}
    assert old_run["usage"]["calls"] == 3
    assert old_run["event_seq"] == 2
    assert [e for e in session.events if e["run_id"] == old_id] == []

    # Recent and active Runs: untouched
    assert session.runs[recent_id]["recording_expired_at"] is None
    assert len([e for e in session.events if e["run_id"] == recent_id]) == 1
    assert session.runs[active_id]["recording_expired_at"] is None
    assert len([e for e in session.events if e["run_id"] == active_id]) == 1


@pytest.mark.asyncio
async def test_expire_run_recordings_protects_active_replay_source_until_terminal() -> None:
    now = datetime(2026, 12, 13, 18, 0, 0, tzinfo=timezone.utc)
    session = _ExpirySession()

    source_id = "run_01SRC0000000000000000001"
    replay_id = "run_01RPL0000000000000000001"
    session.add_run(
        {
            "id": source_id,
            "workspace_id": "ws_1",
            "study_id": "std_1",
            "mode": "FAKE",
            "status": "PUBLISHED",
            "study_snapshot": {"decision_question": "Source question"},
            "plan": None,
            "usage": {"calls": 1, "tokens_in": 10, "tokens_out": 5, "est_cost_usd": 0.0},
            "event_seq": 2,
            "terminal_at": now - timedelta(days=35),
            "recording_expired_at": None,
        }
    )
    session.add_event({"workspace_id": "ws_1", "run_id": source_id, "seq": 1, "type": "run.status_changed"})
    session.add_event({"workspace_id": "ws_1", "run_id": source_id, "seq": 2, "type": "run.completed"})

    session.add_run(
        {
            "id": replay_id,
            "workspace_id": "ws_1",
            "study_id": "std_1",
            "mode": "REPLAY",
            "status": "QUEUED",
            "replayed_from_run_id": source_id,
            "event_seq": 0,
            "terminal_at": None,
            "recording_expired_at": None,
        }
    )

    # Active Replay protects source recording
    assert await expire_run_recordings(session, now=now) == 0
    assert session.runs[source_id]["recording_expired_at"] is None
    assert len([e for e in session.events if e["run_id"] == source_id]) == 2

    # Once Replay finishes (or fails terminally), source expires on next sweep
    session.runs[replay_id]["status"] = "FAILED_INTERNAL"
    session.runs[replay_id]["terminal_at"] = now

    assert await expire_run_recordings(session, now=now) == 1
    assert session.runs[source_id]["recording_expired_at"] == now
    assert [e for e in session.events if e["run_id"] == source_id] == []


@pytest.mark.asyncio
async def test_terminal_transitions_set_terminal_at_and_non_terminal_does_not() -> None:
    session = _ExpirySession()
    session.runs["run_01FLUSH00000000000000001"] = {
        "id": "run_01FLUSH00000000000000001",
        "workspace_id": "ws_1",
        "study_id": "std_1",
        "mode": "FAKE",
        "status": "PLANNING",
        "cancel_requested": False,
        "event_seq": 0,
        "version": 1,
        "terminal_at": None,
    }
    session.runs["run_01TERM000000000000000001"] = {
        "id": "run_01TERM000000000000000001",
        "workspace_id": "ws_1",
        "study_id": "std_1",
        "mode": "FAKE",
        "status": "RUNNING",
        "cancel_requested": False,
        "event_seq": 0,
        "version": 1,
        "terminal_at": None,
    }

    # Non-terminal flush (AWAITING_APPROVAL) leaves terminal_at as None
    store_plan = PostgresRunStore(
        session,
        workspace_id="ws_1",
        run_id="run_01FLUSH00000000000000001",
        mode="FAKE",
        initial_status="PLANNING",
    )
    await store_plan.flush(session, final_status="AWAITING_APPROVAL")
    assert session.runs["run_01FLUSH00000000000000001"]["terminal_at"] is None

    # Terminal flush (PUBLISHED) sets terminal_at
    store_pub = PostgresRunStore(
        session,
        workspace_id="ws_1",
        run_id="run_01TERM000000000000000001",
        mode="FAKE",
        initial_status="RUNNING",
    )
    await store_pub.flush(session, final_status="PUBLISHED")
    assert session.runs["run_01TERM000000000000000001"]["terminal_at"] is not None

"""Unit tests for the shared C-02 RunEvent writer in bebshax.domain.runs.events."""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

import jsonschema
import pytest
from sqlalchemy.sql.dml import Insert, Update
from sqlalchemy.sql.selectable import Select

from bebshax.data.models.runs import Run, RunEvent
from bebshax.domain.runs.events import append_run_event, serialize_run_event

_EVENTS_SCHEMA = json.loads(
    (Path(__file__).resolve().parents[5] / "contracts/events.schema.json").read_text()
)


class _FakeMappings:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows

    def one(self) -> dict[str, Any]:
        assert len(self._rows) == 1
        return self._rows[0]

    def one_or_none(self) -> dict[str, Any] | None:
        return self._rows[0] if self._rows else None


class _FakeResult:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows

    def mappings(self) -> _FakeMappings:
        return _FakeMappings(self._rows)

    def scalar_one_or_none(self) -> Any:
        if not self._rows:
            return None
        row = self._rows[0]
        return next(iter(row.values()))


class _EventSession:
    def __init__(self) -> None:
        self.runs: dict[str, dict[str, Any]] = {
            "run_01TEST000000000000000001": {
                "id": "run_01TEST000000000000000001",
                "workspace_id": "ws_1",
                "mode": "FAKE",
                "event_seq": 0,
            }
        }
        self.events: list[dict[str, Any]] = []

    async def execute(self, stmt: Any) -> _FakeResult:
        if isinstance(stmt, Select):
            table = stmt.column_descriptions[0]["entity"] if stmt.column_descriptions else None
            params = stmt.compile().params
            if "dedupe_key" in str(stmt):
                run_id = next((v for k, v in params.items() if "run_id" in k), None)
                dedupe_key = next((v for k, v in params.items() if "dedupe_key" in k), None)
                ws_id = next((v for k, v in params.items() if "workspace_id" in k), None)
                for ev in self.events:
                    if ev["run_id"] == run_id and ev["workspace_id"] == ws_id and ev["dedupe_key"] == dedupe_key:
                        return _FakeResult([{"seq": ev["seq"]}])
                return _FakeResult([])
        if isinstance(stmt, Update):
            params = stmt.compile().params
            run_id = next((v for k, v in params.items() if k.startswith("id")), None)
            ws_id = next((v for k, v in params.items() if "workspace_id" in k), None)
            run = self.runs.get(run_id)
            if run and run["workspace_id"] == ws_id:
                run["event_seq"] += 1
                return _FakeResult([{"event_seq": run["event_seq"]}])
            return _FakeResult([])
        if isinstance(stmt, Insert):
            params = dict(stmt.compile().params)
            now = datetime.now(timezone.utc)
            row = {
                "workspace_id": params["workspace_id"],
                "run_id": params["run_id"],
                "seq": params["seq"],
                "schema_version": params.get("schema_version", 1),
                "ts": now,
                "mode": params["mode"],
                "type": params["type"],
                "node": params.get("node"),
                "payload": params["payload"],
                "dedupe_key": params.get("dedupe_key"),
                "created_at": now,
            }
            self.events.append(row)
            return _FakeResult([row])
        raise AssertionError(f"Unexpected statement: {stmt}")


@pytest.mark.asyncio
async def test_append_run_event_allocates_gapless_seq_and_dedupes() -> None:
    session = _EventSession()
    ev1 = await append_run_event(
        session,  # type: ignore[arg-type]
        workspace_id="ws_1",
        run_id="run_01TEST000000000000000001",
        mode="FAKE",
        type_="run.status_changed",
        node=None,
        payload={"from": "PLANNING", "to": "AWAITING_APPROVAL"},
        dedupe_key="status:PLANNING->AWAITING_APPROVAL",
    )
    assert ev1 is not None
    assert ev1["seq"] == 1
    assert ev1["id"] == "run_01TEST000000000000000001:1"
    jsonschema.validate(ev1, _EVENTS_SCHEMA)

    # Duplicate dedupe_key should be ignored without advancing event_seq
    dup = await append_run_event(
        session,  # type: ignore[arg-type]
        workspace_id="ws_1",
        run_id="run_01TEST000000000000000001",
        mode="FAKE",
        type_="run.status_changed",
        node=None,
        payload={"from": "PLANNING", "to": "AWAITING_APPROVAL"},
        dedupe_key="status:PLANNING->AWAITING_APPROVAL",
    )
    assert dup is None
    assert session.runs["run_01TEST000000000000000001"]["event_seq"] == 1

    ev2 = await append_run_event(
        session,  # type: ignore[arg-type]
        workspace_id="ws_1",
        run_id="run_01TEST000000000000000001",
        mode="FAKE",
        type_="plan.ready",
        node="planner",
        payload={"plan_version": 1, "estimate": {"calls": 10, "tokens": 25000}},
        dedupe_key="plan.ready:1",
    )
    assert ev2 is not None
    assert ev2["seq"] == 2
    assert ev2["id"] == "run_01TEST000000000000000001:2"
    assert session.runs["run_01TEST000000000000000001"]["event_seq"] == 2
    jsonschema.validate(ev2, _EVENTS_SCHEMA)

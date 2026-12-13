"""Unit tests for the run.replay worker handler (Ticket 07)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy.sql.dml import Insert, Update
from sqlalchemy.sql.selectable import Select

from bebshax.demo.replay import diff_except_mode
from bebshax.domain.runs.events import serialize_run_event
from bebshax.domain.runs.reconcile import reconcile_terminal_job
from bebshax.domain.runs.store import LeaseLostError
from bebshax.jobs.handlers import default_handlers
from bebshax.jobs.queue import Job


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
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows

    def mappings(self) -> _FakeMappings:
        return _FakeMappings(self._rows)

    def scalar_one_or_none(self) -> Any:
        if not self._rows:
            return None
        return next(iter(self._rows[0].values()))


class _FakeTx:
    def __init__(self, session: "_ReplayWorkerSession") -> None:
        self._session = session
        self._snapshot_runs: dict[str, dict[str, Any]] | None = None
        self._snapshot_events: list[dict[str, Any]] | None = None

    async def __aenter__(self) -> "_FakeTx":
        self._session._in_tx = True
        self._snapshot_runs = {k: dict(v) for k, v in self._session.runs.items()}
        self._snapshot_events = [dict(e) for e in self._session.events]
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        self._session._in_tx = False
        if exc_type is not None and self._snapshot_runs is not None and self._snapshot_events is not None:
            self._session.runs = self._snapshot_runs
            self._session.events = self._snapshot_events


class _ReplayWorkerSession:
    def __init__(self, runs: dict[str, dict[str, Any]], events: list[dict[str, Any]]) -> None:
        self.runs = runs
        self.events = events
        self._in_tx = False

    def in_transaction(self) -> bool:
        return self._in_tx

    def begin(self) -> _FakeTx:
        return _FakeTx(self)

    async def commit(self) -> None:
        self._in_tx = False

    async def execute(self, stmt: Any) -> _FakeResult:
        sql = str(stmt)
        params = stmt.compile().params

        if isinstance(stmt, Select):
            if "FROM run_event" in sql:
                ws_id = next((v for k, v in params.items() if "workspace_id" in k), None)
                run_id = next((v for k, v in params.items() if "run_id" in k), None)
                dedupe_key = next((v for k, v in params.items() if "dedupe_key" in k), None)
                if dedupe_key is not None:
                    for ev in self.events:
                        if ev["run_id"] == run_id and ev.get("dedupe_key") == dedupe_key:
                            return _FakeResult([{"seq": ev["seq"]}])
                    return _FakeResult([])
                rows = [
                    dict(ev)
                    for ev in self.events
                    if ev["run_id"] == run_id and (ws_id is None or ev["workspace_id"] == ws_id)
                ]
                rows.sort(key=lambda e: e["seq"])
                return _FakeResult(rows)
            if "FROM run " in sql or "FROM run\n" in sql:
                ws_id = next((v for k, v in params.items() if "workspace_id" in k), None)
                run_id = next((v for k, v in params.items() if k.startswith("id")), None)
                row = self.runs.get(run_id)
                if row is not None and (ws_id is None or row["workspace_id"] == ws_id):
                    return _FakeResult([dict(row)])
                return _FakeResult([])
            return _FakeResult([])

        if isinstance(stmt, Insert):
            if stmt.table.name == "run_event":
                inserted = []
                # Handle both single-row and multi-row inserts
                values = stmt.compile().params
                if "run_id" in values and "seq" in values:
                    ev = {
                        "workspace_id": values["workspace_id"],
                        "run_id": values["run_id"],
                        "seq": values["seq"],
                        "schema_version": values.get("schema_version", 1),
                        "ts": values.get("ts") or datetime.now(timezone.utc),
                        "mode": values["mode"],
                        "type": values["type"],
                        "node": values.get("node"),
                        "payload": values["payload"],
                        "dedupe_key": values.get("dedupe_key"),
                    }
                    self.events.append(ev)
                    inserted.append(dict(ev))
                else:
                    # Multi-row insert: params suffixed with _m0, _m1, ...
                    idx = 0
                    while f"run_id_m{idx}" in values:
                        ev = {
                            "workspace_id": values[f"workspace_id_m{idx}"],
                            "run_id": values[f"run_id_m{idx}"],
                            "seq": values[f"seq_m{idx}"],
                            "schema_version": values.get(f"schema_version_m{idx}", 1),
                            "ts": values[f"ts_m{idx}"],
                            "mode": values[f"mode_m{idx}"],
                            "type": values[f"type_m{idx}"],
                            "node": values.get(f"node_m{idx}"),
                            "payload": values[f"payload_m{idx}"],
                            "dedupe_key": values.get(f"dedupe_key_m{idx}"),
                        }
                        self.events.append(ev)
                        inserted.append(dict(ev))
                        idx += 1
                return _FakeResult(inserted)
            return _FakeResult([])

        if isinstance(stmt, Update):
            if stmt.table.name == "run":
                run_id = next((v for k, v in params.items() if k.startswith("id")), None)
                row = self.runs.get(run_id)
                if row is not None:
                    if "status" in params:
                        row["status"] = params["status"]
                    if "failure" in params:
                        row["failure"] = params["failure"]
                    if "degraded" in params:
                        row["degraded"] = params["degraded"]
                    if "cancel_requested" in params:
                        row["cancel_requested"] = params["cancel_requested"]
                    if "event_seq" in params:
                        row["event_seq"] = params["event_seq"]
                    elif "event_seq" in sql and "event_seq + 1" in sql:
                        row["event_seq"] = int(row["event_seq"]) + 1
                    row["version"] = int(row["version"]) + 1
                    return _FakeResult([{"event_seq": row["event_seq"]}])
            return _FakeResult([])

        return _FakeResult([])


class _SessionFactory:
    def __init__(self, session: _ReplayWorkerSession) -> None:
        self._session = session

    def __call__(self) -> "_SessionFactory":
        return self

    async def __aenter__(self) -> _ReplayWorkerSession:
        return self._session

    async def __aexit__(self, exc_type, exc, tb) -> None:
        pass


def _make_job(run_id: str, workspace_id: str = "ws_1") -> Job:
    now = datetime.now(timezone.utc)
    return Job(
        id=uuid4(),
        kind="run.replay",
        payload={"run_id": run_id, "workspace_id": workspace_id},
        status="running",
        attempts=1,
        max_attempts=3,
        run_after=now,
        locked_at=now,
        last_error=None,
        result=None,
        idempotency_key=f"run.replay:{run_id}:1",
        run_id=run_id,
        cancel_requested=False,
        created_at=now,
        updated_at=now,
    )


def _source_events(
    run_id: str = "run_01SRC0000000000000000001",
    *,
    mode: str = "FAKE",
    status: str = "PUBLISHED",
    terminal_type: str = "run.completed",
) -> list[dict[str, Any]]:
    t0 = datetime(2026, 12, 13, 10, 0, 0, tzinfo=timezone.utc)
    return [
        {
            "workspace_id": "ws_1",
            "run_id": run_id,
            "seq": 1,
            "schema_version": 1,
            "ts": t0,
            "mode": mode,
            "type": "run.status_changed",
            "node": None,
            "payload": {"from": "PLANNING", "to": "RUNNING"},
        },
        {
            "workspace_id": "ws_1",
            "run_id": run_id,
            "seq": 2,
            "schema_version": 1,
            "ts": t0 + timedelta(seconds=3),
            "mode": mode,
            "type": "model.degraded",
            "node": "panel_fanout",
            "payload": {"reason": "fallback"},
        },
        {
            "workspace_id": "ws_1",
            "run_id": run_id,
            "seq": 3,
            "schema_version": 1,
            "ts": t0 + timedelta(seconds=8),
            "mode": mode,
            "type": terminal_type,
            "node": None,
            "payload": {"status": status},
        },
    ]


@pytest.mark.asyncio
async def test_run_replay_job_copies_events_and_outcome_with_zero_model_calls() -> None:
    from bebshax.jobs.run_replay import run_replay_job

    src_events = _source_events()
    runs = {
        "run_01SRC0000000000000000001": {
            "id": "run_01SRC0000000000000000001",
            "workspace_id": "ws_1",
            "mode": "FAKE",
            "status": "PUBLISHED",
            "failure": None,
            "degraded": True,
            "event_seq": 3,
            "version": 3,
        },
        "run_01RPL0000000000000000001": {
            "id": "run_01RPL0000000000000000001",
            "workspace_id": "ws_1",
            "mode": "REPLAY",
            "status": "QUEUED",
            "replayed_from_run_id": "run_01SRC0000000000000000001",
            "usage": {"calls": 0, "tokens_in": 0, "tokens_out": 0, "est_cost_usd": 0.0},
            "degraded": True,
            "failure": None,
            "event_seq": 0,
            "version": 1,
        },
    }
    session = _ReplayWorkerSession(runs, list(src_events))
    factory = _SessionFactory(session)

    result = await run_replay_job(
        _make_job("run_01RPL0000000000000000001"),
        session_factory=factory,  # type: ignore[arg-type]
    )
    assert result["status"] == "PUBLISHED"
    assert result["events_copied"] == 3

    replay_run = session.runs["run_01RPL0000000000000000001"]
    assert replay_run["status"] == "PUBLISHED"
    assert replay_run["event_seq"] == 3
    assert replay_run["usage"]["calls"] == 0

    copied = [
        serialize_run_event(e)
        for e in session.events
        if e["run_id"] == "run_01RPL0000000000000000001"
    ]
    source_serialized = [serialize_run_event(e) for e in src_events]
    assert diff_except_mode(source_serialized, copied) == []


@pytest.mark.asyncio
async def test_run_replay_job_preserves_failure_and_honors_lease_fencing() -> None:
    from bebshax.jobs.run_replay import run_replay_job

    src_events = _source_events(
        run_id="run_01FAIL000000000000000001",
        mode="LIVE",
        status="FAILED_PROVIDER",
        terminal_type="run.failed",
    )
    failure_obj = {"code": "PROVIDER_ERROR", "message": "upstream timeout"}
    runs = {
        "run_01FAIL000000000000000001": {
            "id": "run_01FAIL000000000000000001",
            "workspace_id": "ws_1",
            "mode": "LIVE",
            "status": "FAILED_PROVIDER",
            "failure": failure_obj,
            "degraded": False,
            "event_seq": 3,
            "version": 2,
        },
        "run_01RPL0000000000000000002": {
            "id": "run_01RPL0000000000000000002",
            "workspace_id": "ws_1",
            "mode": "REPLAY",
            "status": "QUEUED",
            "replayed_from_run_id": "run_01FAIL000000000000000001",
            "usage": {"calls": 0, "tokens_in": 0, "tokens_out": 0, "est_cost_usd": 0.0},
            "degraded": False,
            "failure": None,
            "event_seq": 0,
            "version": 1,
        },
    }
    session = _ReplayWorkerSession(runs, list(src_events))
    factory = _SessionFactory(session)

    async def _lost_lease() -> bool:
        return False

    with pytest.raises(LeaseLostError):
        await run_replay_job(
            _make_job("run_01RPL0000000000000000002"),
            session_factory=factory,  # type: ignore[arg-type]
            lease_check=_lost_lease,
        )
    assert session.runs["run_01RPL0000000000000000002"]["status"] == "QUEUED"
    assert [e for e in session.events if e["run_id"] == "run_01RPL0000000000000000002"] == []

    # Now succeed with valid lease
    res = await run_replay_job(
        _make_job("run_01RPL0000000000000000002"),
        session_factory=factory,  # type: ignore[arg-type]
    )
    assert res["status"] == "FAILED_PROVIDER"
    assert session.runs["run_01RPL0000000000000000002"]["failure"] == failure_obj


@pytest.mark.asyncio
async def test_replay_preparation_exhausted_reconciles_to_failed_internal() -> None:
    runs = {
        "run_01RPL0000000000000000003": {
            "id": "run_01RPL0000000000000000003",
            "workspace_id": "ws_1",
            "mode": "REPLAY",
            "status": "QUEUED",
            "cancel_requested": False,
            "event_seq": 0,
            "version": 1,
        }
    }
    session = _ReplayWorkerSession(runs, [])
    handlers = default_handlers(session_factory=_SessionFactory(session))  # type: ignore[arg-type]
    assert "run.replay" in handlers

    outcome = await reconcile_terminal_job(
        session,  # type: ignore[arg-type]
        workspace_id="ws_1",
        run_id="run_01RPL0000000000000000003",
        job_status="failed",
        last_error="worker crashed during copy",
    )
    assert outcome == "FAILED_INTERNAL"
    assert session.runs["run_01RPL0000000000000000003"]["status"] == "FAILED_INTERNAL"

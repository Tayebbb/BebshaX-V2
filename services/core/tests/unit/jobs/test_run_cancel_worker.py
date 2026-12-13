"""Unit tests for cooperative Run cancellation and publication race in worker handlers."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from langgraph.checkpoint.memory import InMemorySaver
import pytest
from sqlalchemy.sql.dml import Insert, Update
from sqlalchemy.sql.selectable import Select

from bebshax.agents.runner import ResearchRunner
from bebshax.agents.runtime import Deps
from bebshax.jobs.handlers import build_fake_gateway, run_execute_job, run_plan_job
from bebshax.jobs.queue import Job
from bebshax.jobs.worker import JobCancelledError
from bebshax.llm import Budget, Mode, RunContext
from bebshax.agents.ports import MemoryStore
from bebshax.tools.fakes import FakeTools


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
    def __init__(self, session: "_WorkerSession") -> None:
        self._session = session

    async def __aenter__(self) -> "_FakeTx":
        self._session._in_tx = True
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        self._session._in_tx = False


class _WorkerSession:
    def __init__(self, run_row: dict[str, Any], *, on_before_flush: Any = None) -> None:
        self._in_tx = False
        self.runs: dict[str, dict[str, Any]] = {run_row["id"]: run_row}
        self.steps: dict[tuple[str, str], dict[str, Any]] = {}
        self.events: list[dict[str, Any]] = []
        self.briefs: dict[str, dict[str, Any]] = {}
        self.claims: dict[str, dict[str, Any]] = {}
        self._on_before_flush = on_before_flush
        self._flush_hook_called = False

    def in_transaction(self) -> bool:
        return self._in_tx

    def begin(self) -> _FakeTx:
        if self._on_before_flush is not None and not self._flush_hook_called:
            self._flush_hook_called = True
            self._on_before_flush(self)
        return _FakeTx(self)

    async def commit(self) -> None:
        self._in_tx = False

    async def rollback(self) -> None:
        self._in_tx = False

    async def execute(self, stmt: Any) -> _FakeResult:
        sql = str(stmt)
        params = stmt.compile().params

        if isinstance(stmt, Select):
            if "FROM run_step" in sql:
                run_id = next((v for k, v in params.items() if "run_id" in k), None)
                step_key = next((v for k, v in params.items() if "step_key" in k), None)
                row = self.steps.get((run_id, step_key))
                return _FakeResult([row] if row else [])
            if "FROM run_event" in sql and "dedupe_key" in sql:
                run_id = next((v for k, v in params.items() if "run_id" in k), None)
                dedupe_key = next((v for k, v in params.items() if "dedupe_key" in k), None)
                for ev in self.events:
                    if ev["run_id"] == run_id and ev["dedupe_key"] == dedupe_key:
                        return _FakeResult([{"seq": ev["seq"]}])
                return _FakeResult([])
            if "FROM run " in sql:
                run_id = next((v for k, v in params.items() if k.startswith("id")), None)
                row = self.runs.get(run_id)
                if row is None:
                    return _FakeResult([])
                if "cancel_requested" in sql and "study_snapshot" not in sql:
                    return _FakeResult([{"cancel_requested": row["cancel_requested"]}])
                return _FakeResult([dict(row)])

        if isinstance(stmt, Update):
            if "UPDATE run " in sql:
                run_id = next((v for k, v in params.items() if k.startswith("id")), None)
                run = self.runs.get(run_id)
                if run is None:
                    return _FakeResult([])
                if "event_seq" in sql and "status" not in sql:
                    run["event_seq"] += 1
                    return _FakeResult([{"event_seq": run["event_seq"]}])
                for field in ("status", "plan", "plan_version", "usage", "degraded", "failure", "cancel_requested"):
                    if field in params:
                        run[field] = params[field]
                if "version" in sql:
                    run["version"] += 1
                return _FakeResult([dict(run)])

        if isinstance(stmt, Insert):
            if "INSERT INTO run_step" in sql:
                self.steps[(params["run_id"], params["step_key"])] = dict(params)
                return _FakeResult([dict(params)])
            if "INSERT INTO run_event" in sql:
                ev = {
                    "run_id": params["run_id"],
                    "workspace_id": params["workspace_id"],
                    "seq": params["seq"],
                    "type": params["type"],
                    "node": params.get("node"),
                    "payload": params["payload"],
                    "mode": params["mode"],
                    "dedupe_key": params.get("dedupe_key"),
                    "ts": datetime.now(timezone.utc),
                }
                self.events.append(ev)
                return _FakeResult([ev])
            if "INSERT INTO claim" in sql:
                self.claims[params["id"]] = dict(params)
                return _FakeResult([dict(params)])
            if "INSERT INTO brief" in sql:
                self.briefs[params["run_id"]] = dict(params)
                return _FakeResult([dict(params)])

        raise AssertionError(f"Unhandled SQL: {sql}")


class _SessionFactory:
    def __init__(self, session: _WorkerSession) -> None:
        self._session = session

    def __call__(self) -> "_SessionCtx":
        return _SessionCtx(self._session)


class _SessionCtx:
    def __init__(self, session: _WorkerSession) -> None:
        self._session = session

    async def __aenter__(self) -> _WorkerSession:
        return self._session

    async def __aexit__(self, exc_type, exc, tb) -> None:
        pass


def _make_run_row(*, status: str = "PLANNING", cancel_requested: bool = False) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    return {
        "id": "run_cancel_1",
        "workspace_id": "ws_1",
        "study_id": "std_1",
        "pack_id": "ppk_1",
        "study_snapshot": {
            "study_id": "std_1",
            "study_version": 1,
            "title": "Dhaka D2C subscription validation",
            "decision_question": "Should we launch a monthly subscription bundle in Dhaka?",
            "context": "Early-stage consumer brand.",
            "market": "Bangladesh",
            "lang": "en",
            "persona_pack": "bn_in_proxy",
            "pack_id": "ppk_1",
            "pack_version": 1,
            "scenarios": [
                {"id": "scn_A", "position": 1, "label": "A", "description": "Bundle"},
                {"id": "scn_B", "position": 2, "label": "B", "description": "Single"},
            ],
            "ready_source_ids": [],
        },
        "mode": "FAKE",
        "status": status,
        "seed": 42,
        "plan": None,
        "plan_version": 0,
        "budget": {"max_usd": 5.0, "max_calls": 220, "max_tokens": 600000},
        "usage": {"calls": 0, "tokens_in": 0, "tokens_out": 0, "est_cost_usd": 0.0},
        "degraded": False,
        "failure": None,
        "cancel_requested": cancel_requested,
        "replayed_from_run_id": None,
        "version": 1,
        "event_seq": 0,
        "created_at": now,
        "updated_at": now,
    }


def _make_job(kind: str, run_id: str) -> Job:
    now = datetime.now(timezone.utc)
    return Job(
        id=uuid4(),
        kind=kind,
        payload={"run_id": run_id, "workspace_id": "ws_1", "mode": "FAKE"},
        status="running",
        attempts=1,
        max_attempts=3,
        run_after=now,
        locked_at=now,
        last_error=None,
        result=None,
        idempotency_key=f"{kind}:{run_id}:1",
        run_id=run_id,
        cancel_requested=False,
        created_at=now,
        updated_at=now,
    )


async def _prepare_paused_run(session: _WorkerSession, saver: InMemorySaver) -> None:
    plan_job = _make_job("run.plan", "run_cancel_1")
    await run_plan_job(plan_job, session_factory=_SessionFactory(session), checkpointer=saver)
    assert session.runs["run_cancel_1"]["status"] == "AWAITING_APPROVAL"
    session.runs["run_cancel_1"]["status"] = "QUEUED"
    session.runs["run_cancel_1"]["version"] += 1


@pytest.mark.asyncio
async def test_publication_race_cancel_requested_before_flush_prevents_publish() -> None:
    session = _WorkerSession(_make_run_row())
    saver = InMemorySaver()
    await _prepare_paused_run(session, saver)

    # Simulate cancel_run committing cancel_requested=True right before worker flushes PUBLISHED.
    def _race_cancel(s: _WorkerSession) -> None:
        s.runs["run_cancel_1"]["cancel_requested"] = True
        s.runs["run_cancel_1"]["version"] += 1

    session._on_before_flush = _race_cancel
    exec_job = _make_job("run.execute", "run_cancel_1")
    result = await run_execute_job(exec_job, session_factory=_SessionFactory(session), checkpointer=saver)

    assert result["status"] == "CANCELLED"
    assert session.runs["run_cancel_1"]["status"] == "CANCELLED"
    assert not session.briefs, "Brief must NOT be persisted when cancellation wins the race"
    assert not session.claims
    event_types = [e["type"] for e in session.events]
    assert "run.cancelled" in event_types
    assert "run.completed" not in event_types
    assert "brief.published" not in event_types


@pytest.mark.asyncio
async def test_publication_race_already_cancelled_before_flush_does_not_overwrite() -> None:
    session = _WorkerSession(_make_run_row())
    saver = InMemorySaver()
    await _prepare_paused_run(session, saver)

    def _race_already_cancelled(s: _WorkerSession) -> None:
        s.runs["run_cancel_1"]["status"] = "CANCELLED"
        s.runs["run_cancel_1"]["cancel_requested"] = True
        s.runs["run_cancel_1"]["version"] += 1

    session._on_before_flush = _race_already_cancelled
    exec_job = _make_job("run.execute", "run_cancel_1")
    result = await run_execute_job(exec_job, session_factory=_SessionFactory(session), checkpointer=saver)

    assert result["status"] == "CANCELLED"
    assert session.runs["run_cancel_1"]["status"] == "CANCELLED"
    assert not session.briefs
    assert not session.claims


@pytest.mark.asyncio
async def test_run_execute_job_is_cancelled_at_start_transitions_run_to_cancelled() -> None:
    session = _WorkerSession(_make_run_row(status="QUEUED", cancel_requested=True))
    exec_job = _make_job("run.execute", "run_cancel_1")

    async def _always_cancelled() -> bool:
        return True

    with pytest.raises(JobCancelledError):
        await run_execute_job(exec_job, is_cancelled=_always_cancelled, session_factory=_SessionFactory(session))

    assert session.runs["run_cancel_1"]["status"] == "CANCELLED"
    assert [e["type"] for e in session.events] == ["run.status_changed", "run.cancelled"]


@pytest.mark.asyncio
async def test_run_execute_job_stops_cooperatively_at_checkpoint() -> None:
    session = _WorkerSession(_make_run_row())
    saver = InMemorySaver()
    await _prepare_paused_run(session, saver)

    # Flip cancel_requested=True on the first cancel_requested check inside step()
    original_execute = session.execute
    flipped = False

    async def _execute_with_mid_cancel(stmt: Any) -> _FakeResult:
        nonlocal flipped
        sql = str(stmt)
        if not flipped and isinstance(stmt, Select) and "cancel_requested" in sql and "study_snapshot" not in sql:
            flipped = True
            session.runs["run_cancel_1"]["cancel_requested"] = True
        return await original_execute(stmt)

    session.execute = _execute_with_mid_cancel  # type: ignore[method-assign]
    exec_job = _make_job("run.execute", "run_cancel_1")
    result = await run_execute_job(exec_job, session_factory=_SessionFactory(session), checkpointer=saver)

    assert result["status"] == "CANCELLED"
    assert session.runs["run_cancel_1"]["status"] == "CANCELLED"
    assert not session.briefs
    assert session.events[-1]["type"] == "run.cancelled"


@pytest.mark.asyncio
async def test_run_plan_job_is_cancelled_at_start_transitions_run_to_cancelled() -> None:
    session = _WorkerSession(_make_run_row(status="PLANNING", cancel_requested=True))
    plan_job = _make_job("run.plan", "run_cancel_1")

    async def _always_cancelled() -> bool:
        return True

    with pytest.raises(JobCancelledError):
        await run_plan_job(plan_job, is_cancelled=_always_cancelled, session_factory=_SessionFactory(session))

    assert session.runs["run_cancel_1"]["status"] == "CANCELLED"
    assert [e["type"] for e in session.events] == ["run.status_changed", "run.cancelled"]


"""Unit tests for worker run.execute handler, resume transitions, budget, and FAKE Brief persistence."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from langgraph.checkpoint.memory import InMemorySaver
import pytest
from sqlalchemy.sql.dml import Insert, Update
from sqlalchemy.sql.selectable import Select

from bebshax.jobs.handlers import run_execute_job, run_plan_job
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
    def __init__(self, session: "_ExecuteSession") -> None:
        self._session = session

    async def __aenter__(self) -> "_FakeTx":
        self._session._in_tx = True
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        self._session._in_tx = False


class _ExecuteSession:
    def __init__(self, run_row: dict[str, Any]) -> None:
        self._in_tx = False
        self.runs: dict[str, dict[str, Any]] = {run_row["id"]: run_row}
        self.steps: dict[tuple[str, str], dict[str, Any]] = {}
        self.events: list[dict[str, Any]] = []
        self.briefs: dict[str, dict[str, Any]] = {}
        self.claims: dict[str, dict[str, Any]] = {}

    def in_transaction(self) -> bool:
        return self._in_tx

    def begin(self) -> _FakeTx:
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
                for field in ("status", "plan", "plan_version", "usage", "degraded", "failure"):
                    if field in params:
                        run[field] = params[field]
                if "version" in sql:
                    run["version"] += 1
                return _FakeResult([dict(run)])

        if isinstance(stmt, Insert):
            if "INTO run_step" in sql:
                key = (params["run_id"], params["step_key"])
                if key not in self.steps:
                    self.steps[key] = dict(params)
                return _FakeResult([])
            if "INTO run_event" in sql:
                ev = {
                    "workspace_id": params["workspace_id"],
                    "run_id": params["run_id"],
                    "seq": params["seq"],
                    "schema_version": params["schema_version"],
                    "ts": datetime.now(timezone.utc),
                    "mode": params["mode"],
                    "type": params["type"],
                    "node": params.get("node"),
                    "payload": params["payload"],
                    "dedupe_key": params.get("dedupe_key"),
                }
                self.events.append(ev)
                return _FakeResult([ev])
            if "INTO claim" in sql:
                cid = params["id"]
                if cid not in self.claims:
                    self.claims[cid] = dict(params)
                return _FakeResult([])
            if "INTO brief" in sql:
                rid = params["run_id"]
                if rid not in self.briefs:
                    self.briefs[rid] = dict(params)
                return _FakeResult([])

        raise AssertionError(f"Unhandled SQL: {sql}")


class _SessionFactory:
    def __init__(self, session: _ExecuteSession) -> None:
        self._session = session

    def __call__(self) -> "_SessionFactory":
        return self

    async def __aenter__(self) -> _ExecuteSession:
        return self._session

    async def __aexit__(self, exc_type, exc, tb) -> None:
        return None


def _run_row(*, max_calls: int = 400, max_tokens: int = 2_000_000) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    return {
        "id": "run_exec01",
        "workspace_id": "ws_1",
        "study_id": "std_1",
        "pack_id": "ppk_1",
        "study_snapshot": {
            "study_id": "std_1",
            "study_version": 1,
            "title": "Dhaka D2C subscription validation",
            "decision_question": "Should we launch a monthly subscription bundle in Dhaka?",
            "context": "Early-stage Bangladeshi consumer brand testing pricing and retention.",
            "market": "Bangladesh",
            "lang": "en",
            "persona_pack": "bn_in_proxy",
            "pack_id": "ppk_1",
            "pack_version": 1,
            "scenarios": [
                {"id": "scn_A", "position": 1, "label": "A: Monthly bundle", "description": "BDT 999/month."},
                {"id": "scn_B", "position": 2, "label": "B: Pay-per-order", "description": "BDT 1,150 single."},
            ],
            "ready_source_ids": [],
        },
        "mode": "FAKE",
        "status": "PLANNING",
        "seed": 42,
        "plan": None,
        "plan_version": 0,
        "budget": {"max_usd": 5.0, "max_calls": max_calls, "max_tokens": max_tokens},
        "usage": {"calls": 0, "tokens_in": 0, "tokens_out": 0, "est_cost_usd": 0.0},
        "degraded": False,
        "failure": None,
        "cancel_requested": False,
        "replayed_from_run_id": None,
        "version": 1,
        "event_seq": 0,
        "created_at": now,
        "updated_at": now,
    }


def _make_job(kind: str, run_id: str, payload: dict[str, Any]) -> Job:
    now = datetime.now(timezone.utc)
    return Job(
        id=uuid4(),
        kind=kind,
        payload=payload,
        status="running",
        attempts=1,
        max_attempts=3,
        run_after=now,
        locked_at=now,
        idempotency_key=f"{kind}:{run_id}:1",
        run_id=run_id,
        last_error=None,
        result=None,
        cancel_requested=False,
        created_at=now,
        updated_at=now,
    )


@pytest.mark.asyncio
async def test_fresh_worker_resumes_from_checkpoint_and_publishes_fake_brief() -> None:
    session = _ExecuteSession(_run_row())
    factory = _SessionFactory(session)
    saver = InMemorySaver()

    # Worker 1: plan phase
    plan_job = _make_job("run.plan", "run_exec01", {"run_id": "run_exec01", "workspace_id": "ws_1", "mode": "FAKE"})
    plan_res = await run_plan_job(plan_job, session_factory=factory, checkpointer=saver)
    assert plan_res["status"] == "AWAITING_APPROVAL"
    planning_calls = session.runs["run_exec01"]["usage"]["calls"]
    assert planning_calls >= 1
    assert session.runs["run_exec01"]["usage"]["est_cost_usd"] == 0.0

    # Simulate POST /v1/runs/{id}:approve transitioning to QUEUED
    session.runs["run_exec01"]["status"] = "QUEUED"
    session.runs["run_exec01"]["version"] += 1
    session.runs["run_exec01"]["event_seq"] += 1
    session.events.append(
        {
            "workspace_id": "ws_1",
            "run_id": "run_exec01",
            "seq": session.runs["run_exec01"]["event_seq"],
            "schema_version": 1,
            "ts": datetime.now(timezone.utc),
            "mode": "FAKE",
            "type": "run.status_changed",
            "node": None,
            "payload": {"from": "AWAITING_APPROVAL", "to": "QUEUED"},
            "dedupe_key": "status:AWAITING_APPROVAL->QUEUED",
        }
    )

    # Worker 2 (fresh worker): resume from checkpoint and execute to PUBLISHED
    exec_job = _make_job(
        "run.execute",
        "run_exec01",
        {
            "run_id": "run_exec01",
            "workspace_id": "ws_1",
            "mode": "FAKE",
            "plan_version": 1,
            "plan_edited": False,
        },
    )
    exec_res = await run_execute_job(exec_job, session_factory=factory, checkpointer=saver)
    assert exec_res["status"] == "PUBLISHED"

    run = session.runs["run_exec01"]
    assert run["status"] == "PUBLISHED"
    assert run["usage"]["calls"] > planning_calls
    assert run["usage"]["est_cost_usd"] == 0.0

    # No event returned to AWAITING_APPROVAL after QUEUED
    status_transitions = [
        (e["payload"]["from"], e["payload"]["to"]) for e in session.events if e["type"] == "run.status_changed"
    ]
    assert ("QUEUED", "AWAITING_APPROVAL") not in status_transitions
    assert ("QUEUED", "RUNNING") in status_transitions
    assert ("RUNNING", "VERIFYING") in status_transitions
    assert ("VERIFYING", "PUBLISHED") in status_transitions

    # Gapless event sequence
    seqs = [e["seq"] for e in session.events]
    assert seqs == list(range(1, len(seqs) + 1))

    # brief.published + run.completed + durable labeled FAKE Brief
    pub_events = [e for e in session.events if e["type"] == "brief.published"]
    assert len(pub_events) == 1
    brief_id = pub_events[0]["payload"]["brief_id"]
    assert "run_exec01" in session.briefs
    brief = session.briefs["run_exec01"]
    assert brief["id"] == brief_id
    assert "FAKE" in brief["disclaimer"].upper()
    assert len(session.claims) >= 1
    assert any(e["type"] == "run.completed" for e in session.events)


@pytest.mark.asyncio
async def test_fresh_worker_resumes_with_edited_plan() -> None:
    session = _ExecuteSession(_run_row())
    factory = _SessionFactory(session)
    saver = InMemorySaver()

    plan_job = _make_job("run.plan", "run_exec01", {"run_id": "run_exec01", "workspace_id": "ws_1", "mode": "FAKE"})
    plan_res = await run_plan_job(plan_job, session_factory=factory, checkpointer=saver)
    assert plan_res["status"] == "AWAITING_APPROVAL"

    edited_plan = dict(session.runs["run_exec01"]["plan"])
    edited_plan["panel_spec"] = {**edited_plan["panel_spec"], "size": 16}
    session.runs["run_exec01"]["plan"] = edited_plan
    session.runs["run_exec01"]["plan_version"] = 2
    session.runs["run_exec01"]["status"] = "QUEUED"

    exec_job = _make_job(
        "run.execute",
        "run_exec01",
        {
            "run_id": "run_exec01",
            "workspace_id": "ws_1",
            "mode": "FAKE",
            "plan_version": 2,
            "plan_edited": True,
        },
    )
    exec_res = await run_execute_job(exec_job, session_factory=factory, checkpointer=saver)
    assert exec_res["status"] == "PUBLISHED"
    assert "run_exec01" in session.briefs


@pytest.mark.asyncio
async def test_cumulative_budget_exhaustion_reaches_durable_budget_exceeded() -> None:
    session = _ExecuteSession(_run_row(max_calls=3, max_tokens=2_000_000))
    factory = _SessionFactory(session)
    saver = InMemorySaver()

    plan_job = _make_job("run.plan", "run_exec01", {"run_id": "run_exec01", "workspace_id": "ws_1", "mode": "FAKE"})
    plan_res = await run_plan_job(plan_job, session_factory=factory, checkpointer=saver)
    assert plan_res["status"] == "AWAITING_APPROVAL"
    assert session.runs["run_exec01"]["usage"]["calls"] == 1

    session.runs["run_exec01"]["status"] = "QUEUED"
    exec_job = _make_job(
        "run.execute",
        "run_exec01",
        {"run_id": "run_exec01", "workspace_id": "ws_1", "mode": "FAKE", "plan_version": 1, "plan_edited": False},
    )
    exec_res = await run_execute_job(exec_job, session_factory=factory, checkpointer=saver)
    assert exec_res["status"] == "BUDGET_EXCEEDED"

    run = session.runs["run_exec01"]
    assert run["status"] == "BUDGET_EXCEEDED"
    assert run["usage"]["calls"] <= 3
    assert run["usage"]["est_cost_usd"] == 0.0
    assert run["failure"] is not None
    assert run["failure"]["code"] == "BUDGET_EXCEEDED"
    assert "run_exec01" not in session.briefs

    terminal_events = [e for e in session.events if e["type"] == "run.failed"]
    assert len(terminal_events) == 1
    assert terminal_events[0]["payload"]["status"] == "BUDGET_EXCEEDED"
    assert terminal_events[0]["payload"]["failure"]["code"] == "BUDGET_EXCEEDED"


@pytest.mark.asyncio
async def test_run_execute_redrive_passes_pinned_sources_and_pack_version_to_runner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from bebshax.agents.runner import ResearchRunner

    row = _run_row()
    row["status"] = "QUEUED"
    row["plan_version"] = 1
    row["study_snapshot"]["ready_source_ids"] = ["src_a", "src_b"]
    row["study_snapshot"]["pack"] = {"id": "pack_9", "slug": "bn_in_proxy", "version": 4}
    session = _ExecuteSession(row)
    factory = _SessionFactory(session)
    # Fresh empty checkpointer forces run_execute_job through the re-drive start() path.
    saver = InMemorySaver()

    captured: list[dict[str, Any]] = []
    orig_start = ResearchRunner.start

    async def _spy_start(self: ResearchRunner, initial_state: dict[str, Any]) -> Any:
        captured.append(initial_state)
        return await orig_start(self, initial_state)

    monkeypatch.setattr(ResearchRunner, "start", _spy_start)

    exec_job = _make_job(
        "run.execute",
        "run_exec01",
        {"run_id": "run_exec01", "workspace_id": "ws_1", "mode": "FAKE", "plan_version": 1, "plan_edited": False},
    )
    exec_res = await run_execute_job(exec_job, session_factory=factory, checkpointer=saver)
    assert exec_res["status"] == "PUBLISHED"
    assert len(captured) == 1
    initial_state = captured[0]
    assert initial_state["ready_source_ids"] == ["src_a", "src_b"]
    assert initial_state["pack"] == {"id": "pack_9", "slug": "bn_in_proxy", "version": 4}
    assert initial_state["persona_pack_version"] == 4
    assert initial_state["study"]["ready_source_ids"] == ["src_a", "src_b"]
    assert initial_state["study"]["pack"] == {"id": "pack_9", "slug": "bn_in_proxy", "version": 4}
    assert initial_state["study"]["persona_pack_version"] == 4

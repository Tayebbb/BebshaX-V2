"""Unit tests for the worker run.plan handler, PostgresRunStore, and outbox dispatch."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from langgraph.checkpoint.memory import InMemorySaver
import pytest
from sqlalchemy.sql.dml import Insert, Update
from sqlalchemy.sql.selectable import Select

from bebshax.agents.fake_llm import FakeLLM
from bebshax.agents.runner import ResearchRunner
from bebshax.agents.runtime import Deps
from bebshax.domain.runs.dispatch import create_dispatch, ensure_dispatched
from bebshax.jobs.handlers import build_fake_gateway, run_plan_job
from bebshax.jobs.queue import Job
from bebshax.llm import Budget, Mode, RunContext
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
    def __init__(self, run_row: dict[str, Any]) -> None:
        self._in_tx = False
        self.runs: dict[str, dict[str, Any]] = {run_row["id"]: run_row}
        self.steps: dict[tuple[str, str], dict[str, Any]] = {}
        self.events: list[dict[str, Any]] = []
        self.dispatches: list[dict[str, Any]] = []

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
                return _FakeResult([row])

        if isinstance(stmt, Update):
            if "UPDATE run_dispatch" in sql:
                rdp_id = next((v for k, v in params.items() if k.startswith("id")), None)
                for d in self.dispatches:
                    if d["id"] == rdp_id:
                        d["job_id"] = params["job_id"]
                        d["dispatched_at"] = params["dispatched_at"]
                        return _FakeResult([d])
                return _FakeResult([])
            if "UPDATE run " in sql:
                run_id = next((v for k, v in params.items() if k.startswith("id")), None)
                run = self.runs.get(run_id)
                if run is None:
                    return _FakeResult([])
                if "event_seq" in sql and "status" not in sql:
                    run["event_seq"] += 1
                    return _FakeResult([{"event_seq": run["event_seq"]}])
                for col in ("status", "plan", "plan_version", "usage", "degraded", "failure"):
                    if col in params:
                        run[col] = params[col]
                if "version" in sql:
                    run["version"] += 1
                return _FakeResult([run])

        if isinstance(stmt, Insert):
            now = datetime.now(timezone.utc)
            if "INTO run_step" in sql:
                key = (params["run_id"], params["step_key"])
                if key not in self.steps:
                    self.steps[key] = {
                        "workspace_id": params["workspace_id"],
                        "run_id": params["run_id"],
                        "step_key": params["step_key"],
                        "node": params["node"],
                        "status": params["status"],
                        "output": params["output"],
                    }
                return _FakeResult([self.steps[key]])
            if "INTO run_event" in sql:
                row = {
                    "workspace_id": params["workspace_id"],
                    "run_id": params["run_id"],
                    "seq": params["seq"],
                    "schema_version": 1,
                    "ts": now,
                    "mode": params["mode"],
                    "type": params["type"],
                    "node": params.get("node"),
                    "payload": params["payload"],
                    "dedupe_key": params.get("dedupe_key"),
                }
                self.events.append(row)
                return _FakeResult([row])
            if "INTO run_dispatch" in sql:
                row = {
                    "id": f"rdp_{len(self.dispatches) + 1}",
                    "workspace_id": params["workspace_id"],
                    "run_id": params["run_id"],
                    "phase": params["phase"],
                    "job_kind": params["job_kind"],
                    "idempotency_key": params["idempotency_key"],
                    "payload": params["payload"],
                    "job_id": None,
                    "dispatched_at": None,
                }
                self.dispatches.append(row)
                return _FakeResult([row])

        raise AssertionError(f"Unexpected SQL: {sql}")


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
        return None


def _sample_run(question: str = "Should we launch a weekly meal kit in Dhaka?") -> dict[str, Any]:
    return {
        "id": "run_01PLAN000000000000000001",
        "workspace_id": "ws_own",
        "study_id": "std_01OWN0000000000000000001",
        "pack_id": "ppk_01FAKEBNINPROXY00000000001",
        "mode": "FAKE",
        "status": "PLANNING",
        "seed": 42,
        "plan": None,
        "plan_version": 0,
        "budget": {"max_usd": 5.0, "max_calls": 220, "max_tokens": 600000},
        "usage": {"calls": 0, "tokens_in": 0, "tokens_out": 0, "est_cost_usd": 0.0},
        "degraded": False,
        "failure": None,
        "cancel_requested": False,
        "version": 1,
        "event_seq": 0,
        "study_snapshot": {
            "study_id": "std_01OWN0000000000000000001",
            "version": 1,
            "title": "Dhaka Meal Kit",
            "decision_question": question,
            "context": "Urban working parents",
            "market": {"region": "Dhaka"},
            "lang": "en",
            "persona_pack": "bn_in_proxy",
            "pack": {"id": "ppk_01FAKEBNINPROXY00000000001", "slug": "bn_in_proxy", "version": 1},
            "scenarios": [
                {"id": "scn_1", "position": 1, "label": "A", "description": "Weekly box"},
                {"id": "scn_2", "position": 2, "label": "B", "description": "Per order"},
            ],
            "ready_source_ids": [],
        },
    }


def _make_job(run_row: dict[str, Any]) -> Job:
    now = datetime.now(timezone.utc)
    return Job(
        id=uuid4(),
        kind="run.plan",
        payload={"run_id": run_row["id"], "workspace_id": run_row["workspace_id"], "mode": "FAKE"},
        status="running",
        attempts=1,
        max_attempts=3,
        last_error=None,
        result=None,
        run_after=now,
        created_at=now,
        updated_at=now,
        locked_at=now,
        idempotency_key=f"run.plan:{run_row['id']}:1",
        run_id=run_row["id"],
    )


@pytest.mark.asyncio
async def test_run_plan_job_persists_plan_checkpoint_and_awaiting_approval() -> None:
    run_row = _sample_run()
    session = _WorkerSession(run_row)
    saver = InMemorySaver()
    job = _make_job(run_row)

    result = await run_plan_job(
        job,
        session_factory=_SessionFactory(session),
        checkpointer=saver,
    )
    assert result["status"] == "AWAITING_APPROVAL"
    assert run_row["status"] == "AWAITING_APPROVAL"
    assert run_row["plan"] is not None
    assert run_row["plan_version"] == 1
    assert run_row["usage"]["est_cost_usd"] == 0.0
    assert run_row["usage"]["calls"] >= 1
    assert run_row["event_seq"] == len(session.events)
    assert [e["seq"] for e in session.events] == list(range(1, len(session.events) + 1))
    assert any(e["type"] == "plan.ready" for e in session.events)
    assert any(
        e["type"] == "run.status_changed" and e["payload"]["to"] == "AWAITING_APPROVAL"
        for e in session.events
    )

    # Checkpoint is durable and can be resumed by a fresh ResearchRunner instance
    saved_tuple = await saver.aget_tuple({"configurable": {"thread_id": run_row["id"]}})
    assert saved_tuple is not None


@pytest.mark.asyncio
async def test_run_plan_job_classifier_refusal_records_failed_policy() -> None:
    # "children" is a SOFT hit; FakeLLM with policy_verdict refusal triggers FAILED_POLICY
    run_row = _sample_run("Should we market a snack directly to school children?")
    session = _WorkerSession(run_row)
    saver = InMemorySaver()
    job = _make_job(run_row)

    result = await run_plan_job(
        job,
        session_factory=_SessionFactory(session),
        checkpointer=saver,
        fake_llm=FakeLLM(policy_verdict={"decision": "REFUSE", "category": "MINORS", "reason": "Targets minors directly."}),
    )
    assert result["status"] == "FAILED_POLICY"
    assert run_row["status"] == "FAILED_POLICY"
    assert run_row["failure"]["code"] == "POLICY_REFUSED"
    assert session.events[-1]["type"] == "run.failed"
    assert session.events[-1]["payload"]["status"] == "FAILED_POLICY"


@pytest.mark.asyncio
async def test_outbox_dispatch_retry_produces_one_job() -> None:
    run_row = _sample_run()
    session = _WorkerSession(run_row)

    class _Queue:
        def __init__(self) -> None:
            self.jobs: list[dict[str, Any]] = []

        async def enqueue(self, kind: str, payload: dict[str, Any], *, idempotency_key: str, run_id: str):
            for j in self.jobs:
                if j["idempotency_key"] == idempotency_key:
                    return type("J", (), {"id": j["id"]})()
            jid = uuid4()
            self.jobs.append({"id": jid, "kind": kind, "payload": payload, "idempotency_key": idempotency_key, "run_id": run_id})
            return type("J", (), {"id": jid})()

    queue = _Queue()
    dispatch_row = await create_dispatch(
        session,  # type: ignore[arg-type]
        workspace_id="ws_own",
        run_id=run_row["id"],
        phase="plan",
        job_kind="run.plan",
        payload={"run_id": run_row["id"], "workspace_id": "ws_own", "mode": "FAKE"},
    )
    jid1 = await ensure_dispatched(session, queue, dispatch_row)  # type: ignore[arg-type]
    jid2 = await ensure_dispatched(session, queue, dispatch_row)  # type: ignore[arg-type]
    assert jid1 == jid2
    assert len(queue.jobs) == 1


@pytest.mark.asyncio
async def test_run_plan_passes_pinned_sources_and_pack_version_to_runner(monkeypatch: pytest.MonkeyPatch) -> None:
    run_row = _sample_run()
    run_row["study_snapshot"]["ready_source_ids"] = ["src_1", "src_2"]
    run_row["study_snapshot"]["pack"] = {"id": "pack_1", "slug": "bn_in_proxy", "version": 7}
    session = _WorkerSession(run_row)
    saver = InMemorySaver()
    job = _make_job(run_row)

    captured: list[dict[str, Any]] = []
    orig_start = ResearchRunner.start

    async def _spy_start(self: ResearchRunner, initial_state: dict[str, Any]) -> Any:
        captured.append(initial_state)
        return await orig_start(self, initial_state)

    monkeypatch.setattr(ResearchRunner, "start", _spy_start)

    result = await run_plan_job(
        job,
        session_factory=_SessionFactory(session),
        checkpointer=saver,
    )
    assert result["status"] == "AWAITING_APPROVAL"
    assert len(captured) == 1
    initial_state = captured[0]
    assert initial_state["ready_source_ids"] == ["src_1", "src_2"]
    assert initial_state["pack"] == {"id": "pack_1", "slug": "bn_in_proxy", "version": 7}
    assert initial_state["persona_pack_version"] == 7
    assert initial_state["study"]["ready_source_ids"] == ["src_1", "src_2"]
    assert initial_state["study"]["pack"] == {"id": "pack_1", "slug": "bn_in_proxy", "version": 7}
    assert initial_state["study"]["persona_pack_version"] == 7

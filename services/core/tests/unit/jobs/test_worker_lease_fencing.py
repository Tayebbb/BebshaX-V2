"""Unit tests for worker lease fencing, step reuse, and event deduplication."""

from __future__ import annotations

import copy
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from langgraph.checkpoint.memory import InMemorySaver
import pytest
from sqlalchemy.sql.dml import Insert, Update
from sqlalchemy.sql.selectable import Select

from bebshax.agents.ports import MemoryStore
from bebshax.agents.runner import ResearchRunner
from bebshax.agents.runtime import Deps
from bebshax.domain.runs.store import LeaseLostError
from bebshax.jobs.handlers import build_fake_gateway, run_execute_job, run_plan_job
from bebshax.jobs.queue import Job
from bebshax.jobs.worker import JobWorker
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
    def __init__(self, session: "_FencedSession") -> None:
        self._session = session
        self._snapshot: tuple[Any, ...] | None = None

    async def __aenter__(self) -> "_FakeTx":
        self._session._in_tx = True
        self._snapshot = (
            copy.deepcopy(self._session.runs),
            copy.deepcopy(self._session.steps),
            copy.deepcopy(self._session.events),
            copy.deepcopy(self._session.briefs),
            copy.deepcopy(self._session.claims),
        )
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        self._session._in_tx = False
        if exc_type is not None and self._snapshot is not None:
            (
                self._session.runs,
                self._session.steps,
                self._session.events,
                self._session.briefs,
                self._session.claims,
            ) = self._snapshot


class _FencedSession:
    def __init__(self, run_row: dict[str, Any] | None) -> None:
        self._in_tx = False
        self.runs: dict[str, dict[str, Any]] = {run_row["id"]: run_row} if run_row is not None else {}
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
            if "FROM brief" in sql:
                run_id = next((v for k, v in params.items() if "run_id" in k), None)
                found = [b for b in self.briefs.values() if b["run_id"] == run_id]
                return _FakeResult(found)

        if isinstance(stmt, Update) and "UPDATE run " in sql:
            run_id = next((v for k, v in params.items() if k.startswith("id")), None)
            row = self.runs[run_id]
            if "event_seq" in sql:
                row["event_seq"] = int(row["event_seq"]) + 1
                return _FakeResult([{"event_seq": row["event_seq"]}])
            for field in ("status", "plan", "plan_version", "usage", "degraded", "failure"):
                if field in params:
                    row[field] = params[field]
            if "version" in sql:
                row["version"] = int(row["version"]) + 1
            return _FakeResult([])

        if isinstance(stmt, Insert):
            if "INTO run_step" in sql:
                key = (params["run_id"], params["step_key"])
                if key not in self.steps:
                    self.steps[key] = dict(params)
                return _FakeResult([])
            if "INTO run_event" in sql:
                ev = {
                    "run_id": params["run_id"],
                    "seq": params["seq"],
                    "schema_version": 1,
                    "ts": datetime.now(timezone.utc),
                    "mode": params["mode"],
                    "type": params["type"],
                    "node": params.get("node"),
                    "payload": params["payload"],
                    "dedupe_key": params.get("dedupe_key"),
                }
                self.events.append(ev)
                return _FakeResult([ev])
            if "INTO brief" in sql:
                self.briefs[params["id"]] = dict(params)
                return _FakeResult([])
            if "INTO claim" in sql:
                self.claims[params["id"]] = dict(params)
                return _FakeResult([])

        raise AssertionError(f"Unhandled SQL: {sql}")


class _SessionFactory:
    def __init__(self, session: _FencedSession) -> None:
        self._session = session

    def __call__(self) -> "_SessionFactory":
        return self

    async def __aenter__(self) -> _FencedSession:
        return self._session

    async def __aexit__(self, exc_type, exc, tb) -> None:
        pass


def _make_job(*, run_id: str, kind: str, attempts: int = 1) -> Job:
    now = datetime.now(timezone.utc)
    return Job(
        id=uuid4(),
        kind=kind,
        status="running",
        payload={"workspace_id": "ws_1", "run_id": run_id},
        attempts=attempts,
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


def _queued_run_row(run_id: str = "run_01FENCE000000000000000001") -> dict[str, Any]:
    return {
        "id": run_id,
        "workspace_id": "ws_1",
        "study_id": "std_1",
        "pack_id": "ppk_bn_in_proxy_v1",
        "mode": "FAKE",
        "status": "QUEUED",
        "seed": 42,
        "plan": None,
        "plan_version": 1,
        "budget": {"max_calls": 400, "max_tokens": 2_000_000},
        "usage": {"calls": 0, "tokens_in": 0, "tokens_out": 0, "est_cost_usd": 0.0},
        "degraded": False,
        "failure": None,
        "cancel_requested": False,
        "version": 2,
        "event_seq": 2,
        "study_snapshot": {
            "title": "Dhaka D2C subscription validation",
            "decision_question": "Should we launch a monthly subscription bundle in Dhaka?",
            "context": "Early-stage consumer brand.",
            "market": "Bangladesh",
            "lang": "en",
            "persona_pack": "bn_in_proxy",
            "scenarios": [
                {"id": "scn_A", "label": "A", "description": "Bundle"},
                {"id": "scn_B", "label": "B", "description": "Single"},
            ],
        },
    }


async def _seed_planning_checkpoint(run_row: dict[str, Any], saver: InMemorySaver) -> None:
    store = MemoryStore()
    store.register_run(run_row["id"], "FAKE")
    ctx = RunContext(run_id=run_row["id"], mode=Mode.FAKE, budget=Budget(max_calls=400, max_tokens=2_000_000))
    deps = Deps(
        run_id=run_row["id"],
        workspace_id=run_row["workspace_id"],
        gateway=build_fake_gateway(),
        llm_ctx=ctx,
        tools=FakeTools(store).registry(),
        store=store,
        data=store,
        gate=None,  # type: ignore[arg-type]
    )
    snap = run_row["study_snapshot"]
    await ResearchRunner(deps, saver).start(
        {
            "mode": "FAKE",
            "seed": run_row["seed"],
            "lang": snap["lang"],
            "persona_pack": snap["persona_pack"],
            "study": {
                "title": snap["title"],
                "decision_question": snap["decision_question"],
                "context": snap["context"],
                "market": snap["market"],
                "scenarios": snap["scenarios"],
            },
        }
    )


@pytest.mark.asyncio
async def test_lost_lease_aborts_execute_commit_and_replacement_completes_with_step_reuse() -> None:
    run_row = _queued_run_row()
    session = _FencedSession(run_row)
    saver = InMemorySaver()
    await _seed_planning_checkpoint(run_row, saver)

    # Seed an already-persisted step and deduped event from an earlier committed phase.
    session.events.append(
        {
            "run_id": run_row["id"],
            "seq": 1,
            "schema_version": 1,
            "ts": datetime.now(timezone.utc),
            "mode": "FAKE",
            "type": "run.status_changed",
            "node": None,
            "payload": {"from": "PLANNING", "to": "AWAITING_APPROVAL"},
            "dedupe_key": "status:PLANNING->AWAITING_APPROVAL",
        }
    )
    session.events.append(
        {
            "run_id": run_row["id"],
            "seq": 2,
            "schema_version": 1,
            "ts": datetime.now(timezone.utc),
            "mode": "FAKE",
            "type": "run.status_changed",
            "node": None,
            "payload": {"from": "AWAITING_APPROVAL", "to": "QUEUED"},
            "dedupe_key": "status:AWAITING_APPROVAL->QUEUED",
        }
    )

    async def _lost_lease() -> bool:
        return False

    job_attempt_1 = _make_job(run_id=run_row["id"], kind="run.execute", attempts=1)
    with pytest.raises(LeaseLostError):
        await run_execute_job(
            job_attempt_1,
            session_factory=_SessionFactory(session),  # type: ignore[arg-type]
            checkpointer=saver,
            lease_check=_lost_lease,
        )

    # Nothing committed when lease was lost!
    assert session.runs[run_row["id"]]["status"] == "QUEUED"
    assert session.runs[run_row["id"]]["event_seq"] == 2
    assert len(session.events) == 2
    assert len(session.briefs) == 0
    assert len(session.claims) == 0

    # Replacement worker with valid lease (attempt 2) completes cleanly.
    async def _valid_lease() -> bool:
        return True

    job_attempt_2 = _make_job(run_id=run_row["id"], kind="run.execute", attempts=2)
    result = await run_execute_job(
        job_attempt_2,
        session_factory=_SessionFactory(session),  # type: ignore[arg-type]
        checkpointer=saver,
        lease_check=_valid_lease,
    )
    assert result["status"] == "PUBLISHED"
    assert session.runs[run_row["id"]]["status"] == "PUBLISHED"
    assert len(session.briefs) == 1
    assert len(session.claims) > 0
    seqs = [ev["seq"] for ev in session.events]
    assert seqs == list(range(1, len(seqs) + 1))


@pytest.mark.asyncio
async def test_lost_lease_aborts_plan_commit() -> None:
    run_row = _queued_run_row("run_01FENCEPLAN000000000000001")
    run_row["status"] = "PLANNING"
    run_row["event_seq"] = 0
    session = _FencedSession(run_row)

    async def _lost_lease() -> bool:
        return False

    job = _make_job(run_id=run_row["id"], kind="run.plan", attempts=1)
    with pytest.raises(LeaseLostError):
        await run_plan_job(
            job,
            session_factory=_SessionFactory(session),  # type: ignore[arg-type]
            checkpointer=InMemorySaver(),
            lease_check=_lost_lease,
        )

    assert session.runs[run_row["id"]]["status"] == "PLANNING"
    assert session.runs[run_row["id"]]["event_seq"] == 0
    assert len(session.events) == 0
    assert len(session.steps) == 0


@pytest.mark.asyncio
async def test_deleted_run_cannot_be_recreated_by_late_worker() -> None:
    run_row = _queued_run_row("run_01DELETED000000000000001")
    saver = InMemorySaver()
    await _seed_planning_checkpoint(run_row, saver)

    session = _FencedSession(run_row)
    # Delete the Run before flush!
    original_begin = session.begin

    def _delete_before_flush() -> _FakeTx:
        session.runs.pop(run_row["id"], None)
        return original_begin()

    session.begin = _delete_before_flush  # type: ignore[method-assign]

    job = _make_job(run_id=run_row["id"], kind="run.execute", attempts=1)
    result = await run_execute_job(
        job,
        session_factory=_SessionFactory(session),  # type: ignore[arg-type]
        checkpointer=saver,
    )
    assert result["status"] == "NOT_FOUND"
    assert len(session.runs) == 0
    assert len(session.briefs) == 0
    assert len(session.claims) == 0
    assert len(session.events) == 0


@pytest.mark.asyncio
async def test_worker_handles_lease_lost_without_calling_fail_or_complete() -> None:
    job = _make_job(run_id="run_01WORKERFENCE00000000001", kind="run.execute", attempts=1)

    class _RecordingQueue:
        def __init__(self) -> None:
            self.completed = 0
            self.failed = 0
            self.cancelled = 0

        async def claim(self, kinds=None):
            return job

        async def is_cancel_requested(self, job_id) -> bool:
            return False

        async def refresh_lock(self, job_id, *, attempt=None) -> bool:
            return False

        async def complete(self, job_id, result=None, *, attempt=None) -> bool:
            self.completed += 1
            return True

        async def fail(self, job_id, error, *, attempt=None, **kwargs) -> str | None:
            self.failed += 1
            return "failed"

        async def mark_cancelled(self, job_id, *, attempt=None) -> bool:
            self.cancelled += 1
            return True

    async def _fenced_handler(j: Job) -> dict[str, Any]:
        raise LeaseLostError("lost lease")

    queue = _RecordingQueue()
    worker = JobWorker(queue, {"run.execute": _fenced_handler})  # type: ignore[arg-type]
    processed = await worker.run_once()
    assert processed is True
    assert queue.completed == 0
    assert queue.failed == 0
    assert queue.cancelled == 0

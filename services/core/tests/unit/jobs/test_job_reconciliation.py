"""Unit tests for exhausted/cancelled job reconciliation and transient retry path."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any
from uuid import uuid4

import jsonschema
import pytest
from sqlalchemy.sql.dml import Insert, Update
from sqlalchemy.sql.selectable import Select

from bebshax.domain.runs.reconcile import reconcile_terminal_job
from bebshax.jobs.queue import Job
from bebshax.jobs.reconcile import reconcile_runs
from bebshax.jobs.worker import JobWorker

_EVENTS_SCHEMA = json.loads((Path(__file__).resolve().parents[5] / "contracts/events.schema.json").read_text())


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
    def __init__(self, session: "_ReconcileSession") -> None:
        self._session = session

    async def __aenter__(self) -> "_FakeTx":
        self._session._in_tx = True
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        self._session._in_tx = False


class _ReconcileSession:
    def __init__(self, runs: dict[str, dict[str, Any]]) -> None:
        self.runs = runs
        self.events: list[dict[str, Any]] = []
        self.dispatches: list[dict[str, Any]] = []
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
            if "FROM run_dispatch" in sql:
                return _FakeResult([d for d in self.dispatches if d["dispatched_at"] is None])
            if "FROM run_event" in sql and "dedupe_key" in sql:
                run_id = next((v for k, v in params.items() if "run_id" in k), None)
                dedupe_key = next((v for k, v in params.items() if "dedupe_key" in k), None)
                for ev in self.events:
                    if ev["run_id"] == run_id and ev["dedupe_key"] == dedupe_key:
                        return _FakeResult([{"seq": ev["seq"]}])
                return _FakeResult([])
            if "FROM run " in sql:
                run_id = next((v for k, v in params.items() if k.startswith("id")), None)
                if run_id is not None:
                    row = self.runs.get(run_id)
                    return _FakeResult([dict(row)] if row is not None else [])
                # Active runs query
                active = [
                    dict(r)
                    for r in self.runs.values()
                    if r["status"] in ("PLANNING", "AWAITING_APPROVAL", "QUEUED", "RUNNING", "VERIFYING")
                ]
                return _FakeResult(active)

        if isinstance(stmt, Update) and "UPDATE run " in sql:
            run_id = next((v for k, v in params.items() if k.startswith("id")), None)
            row = self.runs[run_id]
            if "event_seq" in sql:
                row["event_seq"] = int(row["event_seq"]) + 1
                return _FakeResult([{"event_seq": row["event_seq"]}])
            for field in ("status", "cancel_requested", "failure"):
                if field in params:
                    row[field] = params[field]
            if "version" in sql:
                row["version"] = int(row["version"]) + 1
            return _FakeResult([])

        if isinstance(stmt, Insert) and "INTO run_event" in sql:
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

        raise AssertionError(f"Unhandled SQL: {sql}")


class _SessionFactory:
    def __init__(self, session: _ReconcileSession) -> None:
        self._session = session

    def __call__(self) -> "_SessionFactory":
        return self

    async def __aenter__(self) -> _ReconcileSession:
        return self._session

    async def __aexit__(self, exc_type, exc, tb) -> None:
        pass


def _make_job(
    *,
    run_id: str,
    workspace_id: str = "ws_1",
    kind: str = "run.execute",
    status: str = "running",
    attempts: int = 1,
    max_attempts: int = 3,
    last_error: str | None = None,
) -> Job:
    now = datetime.now(timezone.utc)
    return Job(
        id=uuid4(),
        kind=kind,
        status=status,
        payload={"workspace_id": workspace_id, "run_id": run_id},
        attempts=attempts,
        max_attempts=max_attempts,
        run_after=now,
        locked_at=now if status == "running" else None,
        last_error=last_error,
        result=None,
        idempotency_key=f"{kind}:{run_id}:1",
        run_id=run_id,
        cancel_requested=False,
        created_at=now,
        updated_at=now,
    )


def _validate_events(events: list[dict[str, Any]]) -> None:
    seqs = [ev["seq"] for ev in events]
    assert seqs == list(range(1, len(seqs) + 1))
    for ev in events:
        ts = ev["ts"].astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
        wire = {
            "schema_version": 1,
            "id": f"{ev['run_id']}:{ev['seq']}",
            "run_id": ev["run_id"],
            "seq": ev["seq"],
            "ts": ts,
            "mode": ev["mode"],
            "type": ev["type"],
            "node": ev["node"],
            "payload": ev["payload"],
        }
        jsonschema.validate(wire, _EVENTS_SCHEMA)


@pytest.mark.asyncio
async def test_transient_failure_uses_retry_path_and_exhaustion_reconciles_run() -> None:
    run_id = "run_01RETRY00000000000000001"
    session = _ReconcileSession(
        {
            run_id: {
                "id": run_id,
                "workspace_id": "ws_1",
                "mode": "FAKE",
                "status": "RUNNING",
                "cancel_requested": False,
                "failure": None,
                "version": 3,
                "event_seq": 0,
            }
        }
    )
    job = _make_job(run_id=run_id, attempts=1, max_attempts=2)

    class _FakeQueue:
        def __init__(self) -> None:
            self.current_job = job
            self.fail_calls: list[dict[str, Any]] = []

        async def claim(self, kinds=None):
            if self.current_job.status in ("queued", "running"):
                return self.current_job
            return None

        async def is_cancel_requested(self, job_id) -> bool:
            return False

        async def refresh_lock(self, job_id, *, attempt=None) -> bool:
            return True

        async def fail(self, job_id, error, *, attempt=None, retryable=True, **kwargs) -> str | None:
            self.fail_calls.append({"retryable": retryable, "attempt": attempt})
            if retryable and self.current_job.attempts < self.current_job.max_attempts:
                self.current_job = replace(self.current_job, status="queued")
                return "queued"
            self.current_job = replace(self.current_job, status="failed", last_error=str(error))
            return "failed"

    async def _flaky_handler(j: Job) -> dict[str, Any]:
        raise RuntimeError("transient network timeout")

    async def _on_terminal(j: Job, job_status: str, err: str | None) -> None:
        async with session.begin():
            await reconcile_terminal_job(
                session,  # type: ignore[arg-type]
                run_id=j.run_id or "",
                workspace_id="ws_1",
                job_status=job_status,
                last_error=err,
            )

    queue = _FakeQueue()
    worker = JobWorker(
        queue,  # type: ignore[arg-type]
        {"run.execute": _flaky_handler},
        on_job_terminal=_on_terminal,
    )

    # Attempt 1: transient retry -> Run stays active.
    assert await worker.run_once() is True
    assert queue.fail_calls[-1]["retryable"] is True
    assert queue.current_job.status == "queued"
    assert session.runs[run_id]["status"] == "RUNNING"

    # Attempt 2: exhausted -> Run reconciles to FAILED_INTERNAL with C-02 events.
    queue.current_job = replace(queue.current_job, attempts=2, status="running")
    assert await worker.run_once() is True
    assert queue.current_job.status == "failed"
    assert session.runs[run_id]["status"] == "FAILED_INTERNAL"
    assert session.runs[run_id]["failure"]["code"] == "INTERNAL"
    _validate_events(session.events)
    assert [e["type"] for e in session.events] == ["run.status_changed", "run.failed"]


@pytest.mark.asyncio
async def test_reconcile_runs_recovers_stale_failed_and_cancelled_jobs_without_handler() -> None:
    run_failed = "run_01STALEFAIL0000000000001"
    run_cancelled = "run_01STALECANC0000000000001"
    run_awaiting = "run_01AWAIT00000000000000001"
    session = _ReconcileSession(
        {
            run_failed: {
                "id": run_failed,
                "workspace_id": "ws_1",
                "mode": "FAKE",
                "status": "PLANNING",
                "cancel_requested": False,
                "failure": None,
                "version": 1,
                "event_seq": 0,
            },
            run_cancelled: {
                "id": run_cancelled,
                "workspace_id": "ws_2",
                "mode": "FAKE",
                "status": "QUEUED",
                "cancel_requested": True,
                "failure": None,
                "version": 2,
                "event_seq": 0,
            },
            run_awaiting: {
                "id": run_awaiting,
                "workspace_id": "ws_3",
                "mode": "FAKE",
                "status": "AWAITING_APPROVAL",
                "cancel_requested": False,
                "failure": None,
                "version": 2,
                "event_seq": 0,
            },
        }
    )

    class _SweepQueue:
        async def get_latest_jobs_for_runs(self, run_ids: list[str]) -> dict[str, Job]:
            return {
                run_failed: _make_job(
                    run_id=run_failed,
                    kind="run.plan",
                    status="failed",
                    attempts=3,
                    max_attempts=3,
                    last_error="StaleLockRecovered: running job exceeded 60s lock timeout",
                ),
                run_cancelled: _make_job(
                    run_id=run_cancelled,
                    workspace_id="ws_2",
                    status="cancelled",
                    attempts=1,
                    max_attempts=3,
                ),
                run_awaiting: _make_job(
                    run_id=run_awaiting,
                    status="succeeded",
                    attempts=1,
                    max_attempts=3,
                ),
            }

    summary = await reconcile_runs(
        _SessionFactory(session),  # type: ignore[arg-type]
        _SweepQueue(),  # type: ignore[arg-type]
    )
    assert summary["reconciled"] == 2
    assert session.runs[run_failed]["status"] == "FAILED_INTERNAL"
    assert session.runs[run_cancelled]["status"] == "CANCELLED"
    # AWAITING_APPROVAL whose plan job succeeded is untouched!
    assert session.runs[run_awaiting]["status"] == "AWAITING_APPROVAL"

    _validate_events([e for e in session.events if e["run_id"] == run_failed])
    _validate_events([e for e in session.events if e["run_id"] == run_cancelled])


@pytest.mark.asyncio
async def test_reconcile_ignores_deleted_and_already_terminal_runs() -> None:
    session = _ReconcileSession(
        {
            "run_pub": {
                "id": "run_pub",
                "workspace_id": "ws_1",
                "mode": "FAKE",
                "status": "PUBLISHED",
                "cancel_requested": False,
                "failure": None,
                "version": 4,
                "event_seq": 5,
            }
        }
    )

    assert (
        await reconcile_terminal_job(
            session,  # type: ignore[arg-type]
            run_id="run_deleted",
            workspace_id="ws_1",
            job_status="failed",
            last_error="boom",
        )
        == "NOT_FOUND"
    )
    assert "run_deleted" not in session.runs

    assert (
        await reconcile_terminal_job(
            session,  # type: ignore[arg-type]
            run_id="run_pub",
            workspace_id="ws_1",
            job_status="failed",
            last_error="late failure",
        )
        == "PUBLISHED"
    )
    assert session.runs["run_pub"]["status"] == "PUBLISHED"
    assert session.runs["run_pub"]["event_seq"] == 5
    assert len(session.events) == 0

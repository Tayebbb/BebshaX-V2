"""Unit tests for RunDispatch outbox recovery (reconcile_pending_dispatches)."""
from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy.sql.dml import Insert, Update
from sqlalchemy.sql.selectable import Select

from bebshax.domain.runs.dispatch import (
    EXECUTE_JOB_KIND,
    PLAN_JOB_KIND,
    create_dispatch,
    ensure_dispatched,
    reconcile_pending_dispatches,
)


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


class _FakeQueue:
    """In-memory INF-05 JobQueue double honoring idempotency_key uniqueness."""

    def __init__(self, *, fail_next_enqueue: bool = False) -> None:
        self.jobs: list[SimpleNamespace] = []
        self._by_key: dict[str, SimpleNamespace] = {}
        self.fail_next_enqueue = fail_next_enqueue
        self.enqueue_calls = 0

    async def enqueue(
        self,
        kind: str,
        payload: dict[str, Any],
        *,
        idempotency_key: str | None = None,
        run_id: str | None = None,
    ) -> SimpleNamespace:
        self.enqueue_calls += 1
        if self.fail_next_enqueue:
            self.fail_next_enqueue = False
            raise RuntimeError("transient queue failure before enqueue")
        if idempotency_key is not None and idempotency_key in self._by_key:
            return self._by_key[idempotency_key]
        job = SimpleNamespace(
            id=uuid4(),
            kind=kind,
            payload=payload,
            idempotency_key=idempotency_key,
            run_id=run_id,
        )
        self.jobs.append(job)
        if idempotency_key is not None:
            self._by_key[idempotency_key] = job
        return job


class _DispatchSession:
    def __init__(self, runs: dict[str, dict[str, Any]]) -> None:
        self.runs = runs
        self.dispatches: dict[str, dict[str, Any]] = {}
        self._in_tx = False

    def in_transaction(self) -> bool:
        return self._in_tx

    @asynccontextmanager
    async def begin(self):
        self._in_tx = True
        try:
            yield
        finally:
            self._in_tx = False

    async def commit(self) -> None:
        self._in_tx = False

    async def execute(self, stmt: Any) -> _FakeResult:
        sql = str(stmt)
        params = stmt.compile().params

        if isinstance(stmt, Insert) and "INTO run_dispatch" in sql:
            row = {
                "id": f"rdp_{len(self.dispatches) + 1:024d}",
                "workspace_id": params["workspace_id"],
                "run_id": params["run_id"],
                "phase": params["phase"],
                "job_kind": params["job_kind"],
                "idempotency_key": params["idempotency_key"],
                "payload": params["payload"],
                "job_id": None,
                "dispatched_at": None,
                "created_at": datetime.now(timezone.utc),
            }
            self.dispatches[row["id"]] = row
            return _FakeResult([row])

        if isinstance(stmt, Select) and "FROM run_dispatch" in sql:
            pending = [
                dict(d)
                for d in self.dispatches.values()
                if d["dispatched_at"] is None
            ]
            pending.sort(key=lambda d: d["created_at"])
            return _FakeResult(pending)

        if isinstance(stmt, Select) and "FROM run " in sql:
            run_id = next((v for k, v in params.items() if k.startswith("id")), None)
            ws_id = next((v for k, v in params.items() if "workspace_id" in k), None)
            row = self.runs.get(run_id)
            if row is None or (ws_id is not None and row["workspace_id"] != ws_id):
                return _FakeResult([])
            return _FakeResult([dict(row)])

        if isinstance(stmt, Update) and "UPDATE run_dispatch" in sql:
            rdp_id = next((v for k, v in params.items() if k.startswith("id")), None)
            row = self.dispatches[rdp_id]
            if "job_id" in params:
                row["job_id"] = params["job_id"]
            if "dispatched_at" in params:
                row["dispatched_at"] = params["dispatched_at"]
            return _FakeResult([{"job_id": row["job_id"]}])

        raise AssertionError(f"Unhandled SQL: {sql}")


@pytest.mark.asyncio
async def test_recover_dispatch_interrupted_before_enqueue() -> None:
    session = _DispatchSession(
        {
            "run_01": {
                "id": "run_01",
                "workspace_id": "ws_1",
                "status": "PLANNING",
                "cancel_requested": False,
            }
        }
    )
    queue = _FakeQueue(fail_next_enqueue=True)

    dispatch = await create_dispatch(
        session,  # type: ignore[arg-type]
        workspace_id="ws_1",
        run_id="run_01",
        phase="plan",
        job_kind=PLAN_JOB_KIND,
        payload={"workspace_id": "ws_1", "run_id": "run_01"},
    )
    with pytest.raises(RuntimeError, match="transient queue failure"):
        await ensure_dispatched(session, queue, dispatch)  # type: ignore[arg-type]

    assert len(queue.jobs) == 0
    assert session.dispatches[dispatch["id"]]["dispatched_at"] is None

    recovered = await reconcile_pending_dispatches(session, queue)  # type: ignore[arg-type]
    assert recovered == 1
    assert len(queue.jobs) == 1
    assert queue.jobs[0].idempotency_key == f"{PLAN_JOB_KIND}:run_01:1"
    assert session.dispatches[dispatch["id"]]["job_id"] == queue.jobs[0].id
    assert session.dispatches[dispatch["id"]]["dispatched_at"] is not None


@pytest.mark.asyncio
async def test_recover_dispatch_interrupted_after_enqueue_before_mark_dispatched() -> None:
    session = _DispatchSession(
        {
            "run_02": {
                "id": "run_02",
                "workspace_id": "ws_1",
                "status": "QUEUED",
                "cancel_requested": False,
            }
        }
    )
    queue = _FakeQueue()

    dispatch = await create_dispatch(
        session,  # type: ignore[arg-type]
        workspace_id="ws_1",
        run_id="run_02",
        phase="execute",
        job_kind=EXECUTE_JOB_KIND,
        payload={"workspace_id": "ws_1", "run_id": "run_02"},
    )
    # Simulate queue.enqueue succeeding, then process crashing before run_dispatch update.
    existing_job = await queue.enqueue(
        EXECUTE_JOB_KIND,
        dispatch["payload"],
        idempotency_key=dispatch["idempotency_key"],
        run_id="run_02",
    )
    assert session.dispatches[dispatch["id"]]["dispatched_at"] is None

    recovered = await reconcile_pending_dispatches(session, queue)  # type: ignore[arg-type]
    assert recovered == 1
    assert len(queue.jobs) == 1
    assert session.dispatches[dispatch["id"]]["job_id"] == existing_job.id
    assert session.dispatches[dispatch["id"]]["dispatched_at"] is not None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("run_row", "phase", "job_kind"),
    [
        (None, "plan", PLAN_JOB_KIND),
        ({"id": "run_x", "workspace_id": "ws_1", "status": "PUBLISHED", "cancel_requested": False}, "execute", EXECUTE_JOB_KIND),
        ({"id": "run_x", "workspace_id": "ws_1", "status": "CANCELLED", "cancel_requested": True}, "execute", EXECUTE_JOB_KIND),
        ({"id": "run_x", "workspace_id": "ws_1", "status": "QUEUED", "cancel_requested": True}, "execute", EXECUTE_JOB_KIND),
        ({"id": "run_x", "workspace_id": "ws_1", "status": "AWAITING_APPROVAL", "cancel_requested": False}, "plan", PLAN_JOB_KIND),
        ({"id": "run_x", "workspace_id": "ws_1", "status": "PLANNING", "cancel_requested": False}, "execute", EXECUTE_JOB_KIND),
    ],
)
async def test_recover_dispatch_skips_ineligible_or_deleted_runs(
    run_row: dict[str, Any] | None,
    phase: str,
    job_kind: str,
) -> None:
    runs = {"run_x": run_row} if run_row is not None else {}
    session = _DispatchSession(runs)
    queue = _FakeQueue()

    dispatch = await create_dispatch(
        session,  # type: ignore[arg-type]
        workspace_id="ws_1",
        run_id="run_x",
        phase=phase,
        job_kind=job_kind,
        payload={"workspace_id": "ws_1", "run_id": "run_x"},
    )

    recovered = await reconcile_pending_dispatches(session, queue)  # type: ignore[arg-type]
    assert recovered == 0
    assert len(queue.jobs) == 0
    # Pending row is marked resolved so it is not retried endlessly.
    assert session.dispatches[dispatch["id"]]["dispatched_at"] is not None
    assert session.dispatches[dispatch["id"]]["job_id"] is None

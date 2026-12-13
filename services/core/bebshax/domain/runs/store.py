"""Postgres-backed RunStore with atomic post-checkpoint flush for worker phases."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Awaitable, Callable

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.data.models.runs import Run, RunStep
from bebshax.domain.runs.events import append_run_event

TERMINAL_STATES = frozenset({
    "PUBLISHED",
    "CANCELLED",
    "BUDGET_EXCEEDED",
    "FAILED_POLICY",
    "FAILED_VALIDATION",
    "FAILED_LLM_OUTPUT",
    "FAILED_PROVIDER",
    "FAILED_INSUFFICIENT_DATA",
    "FAILED_INTERNAL",
})

_ALLOWED_TRANSITIONS: dict[str | None, frozenset[str]] = {
    None: frozenset({"PLANNING"}) | TERMINAL_STATES,
    "PLANNING": frozenset({"AWAITING_APPROVAL"}) | TERMINAL_STATES,
    "AWAITING_APPROVAL": frozenset({"QUEUED"}) | TERMINAL_STATES,
    "QUEUED": frozenset({"RUNNING"}) | TERMINAL_STATES,
    "RUNNING": frozenset({"VERIFYING", "PUBLISHED"}) | TERMINAL_STATES,
    "VERIFYING": frozenset({"PUBLISHED"}) | TERMINAL_STATES,
}


class LeaseLostError(Exception):
    """Raised when a worker attempts to commit after losing its INF-05 job lease."""


class PostgresRunStore:
    """Implements the agent RunStore protocol, buffering writes until checkpoint commit."""

    def __init__(
        self,
        session: AsyncSession,
        *,
        workspace_id: str,
        run_id: str,
        mode: str,
        initial_status: str,
    ) -> None:
        self._session = session
        self._workspace_id = workspace_id
        self._run_id = run_id
        self._mode = mode
        self._status: str | None = initial_status
        self._steps: dict[str, tuple[str, dict[str, Any]]] = {}
        self._pending_events: list[tuple[str, str | None, dict[str, Any], str | None]] = []
        self._dedupe: set[str] = set()

    async def get_step(self, run_id: str, step_key: str) -> dict[str, Any] | None:
        if step_key in self._steps:
            return self._steps[step_key][1]
        stmt = select(RunStep.output).where(
            RunStep.workspace_id == self._workspace_id,
            RunStep.run_id == run_id,
            RunStep.step_key == step_key,
        )
        res = await self._session.execute(stmt)
        row = res.mappings().one_or_none()
        return None if row is None else row["output"]

    async def put_step(self, run_id: str, step_key: str, output: dict[str, Any]) -> None:
        if step_key not in self._steps:
            node = step_key.split(":", 1)[0]
            self._steps[step_key] = (node, output)

    async def status(self, run_id: str) -> str | None:
        return self._status

    async def transition(self, run_id: str, to: str, reason: str | None = None) -> bool:
        if self._status == to or self._status in TERMINAL_STATES:
            return False
        allowed = _ALLOWED_TRANSITIONS.get(self._status, TERMINAL_STATES)
        if to not in allowed:
            return False
        prev = self._status
        self._status = to
        payload: dict[str, Any] = {"from": prev, "to": to}
        if reason:
            payload["reason"] = reason
        await self.emit(run_id, "run.status_changed", None, payload, dedupe_key=f"status:{prev}->{to}")
        return True

    async def cancel_requested(self, run_id: str) -> bool:
        stmt = select(Run.cancel_requested).where(
            Run.workspace_id == self._workspace_id,
            Run.id == run_id,
        )
        res = await self._session.execute(stmt)
        val = res.scalar_one_or_none()
        return bool(val)

    async def emit(
        self,
        run_id: str,
        type_: str,
        node: str | None,
        payload: dict[str, Any],
        dedupe_key: str | None = None,
    ) -> None:
        if dedupe_key is not None:
            if dedupe_key in self._dedupe:
                return
            self._dedupe.add(dedupe_key)
        self._pending_events.append((type_, node, payload, dedupe_key))

    @property
    def pending_events(self) -> list[tuple[str, str | None, dict[str, Any], str | None]]:
        return list(self._pending_events)

    async def flush(
        self,
        session: AsyncSession,
        *,
        final_status: str,
        plan: dict[str, Any] | None = None,
        plan_version: int | None = None,
        usage: dict[str, Any] | None = None,
        degraded: bool | None = None,
        failure: dict[str, Any] | None = None,
        lease_check: Callable[[], Awaitable[bool]] | None = None,
    ) -> str:
        """Persist Run state, completed steps, and C-02 events atomically under row lock."""
        lock_stmt = (
            select(Run.__table__)
            .where(Run.workspace_id == self._workspace_id, Run.id == self._run_id)
            .with_for_update()
        )
        locked_row = (await session.execute(lock_stmt)).mappings().one_or_none()
        if locked_row is None:
            return "NOT_FOUND"

        if lease_check is not None and not await lease_check():
            raise LeaseLostError(f"Worker lost lease for run {self._run_id}")

        current_status = str(locked_row["status"])
        if current_status in TERMINAL_STATES:
            return current_status

        effective_status = final_status
        events_to_append = list(self._pending_events)
        if bool(locked_row.get("cancel_requested")) and effective_status != "CANCELLED":
            effective_status = "CANCELLED"
            failure = None
            events_to_append = [
                ev
                for ev in events_to_append
                if ev[0] not in ("brief.published", "run.completed", "run.failed")
                and not (
                    ev[0] == "run.status_changed"
                    and ev[2].get("to") in ("VERIFYING", "PUBLISHED")
                )
            ]
            events_to_append.append(
                (
                    "run.status_changed",
                    None,
                    {"from": current_status, "to": "CANCELLED"},
                    f"status:{current_status}->CANCELLED",
                )
            )
            events_to_append.append(
                ("run.cancelled", None, {"status": "CANCELLED"}, "run.terminal")
            )

        values: dict[str, Any] = {"status": effective_status, "version": Run.version + 1}
        if effective_status in TERMINAL_STATES and locked_row.get("terminal_at") is None:
            values["terminal_at"] = datetime.now(timezone.utc)
        if plan is not None:
            values["plan"] = plan
        if plan_version is not None:
            values["plan_version"] = plan_version
        if usage is not None:
            values["usage"] = usage
        if degraded is not None:
            values["degraded"] = degraded
        if failure is not None:
            values["failure"] = failure

        await session.execute(
            update(Run)
            .where(Run.workspace_id == self._workspace_id, Run.id == self._run_id)
            .values(**values)
        )

        for step_key, (node, output) in self._steps.items():
            step_stmt = pg_insert(RunStep.__table__).values(
                workspace_id=self._workspace_id,
                run_id=self._run_id,
                step_key=step_key,
                node=node,
                status="COMPLETED",
                attempt=1,
                output=output,
            ).on_conflict_do_nothing(index_elements=["run_id", "step_key"])
            await session.execute(step_stmt)

        for type_, node, payload, dedupe_key in events_to_append:
            await append_run_event(
                session,
                workspace_id=self._workspace_id,
                run_id=self._run_id,
                mode=self._mode,
                type_=type_,
                node=node,
                payload=payload,
                dedupe_key=dedupe_key,
            )
        return effective_status


async def cancel_run_record(
    session: AsyncSession,
    *,
    workspace_id: str,
    run_id: str,
    mode: str,
    prev_status: str,
    terminal_at_is_none: bool,
    returning: bool = False,
) -> dict[str, Any] | None:
    """Mark a Run CANCELLED, append C-02 terminal events, and optionally return the updated Run row."""
    cancel_values: dict[str, Any] = {
        "status": "CANCELLED",
        "cancel_requested": True,
        "version": Run.version + 1,
    }
    if terminal_at_is_none:
        cancel_values["terminal_at"] = datetime.now(timezone.utc)
    upd_stmt = (
        update(Run)
        .where(Run.workspace_id == workspace_id, Run.id == run_id)
        .values(**cancel_values)
    )
    updated_run: dict[str, Any] | None = None
    if returning:
        res = await session.execute(upd_stmt.returning(Run.__table__))
        updated_run = dict(res.mappings().one())
    else:
        await session.execute(upd_stmt)
    await append_run_event(
        session,
        workspace_id=workspace_id,
        run_id=run_id,
        mode=mode,
        type_="run.status_changed",
        node=None,
        payload={"from": prev_status, "to": "CANCELLED"},
        dedupe_key=f"status:{prev_status}->CANCELLED",
    )
    await append_run_event(
        session,
        workspace_id=workspace_id,
        run_id=run_id,
        mode=mode,
        type_="run.cancelled",
        node=None,
        payload={"status": "CANCELLED"},
        dedupe_key="run.terminal",
    )
    if updated_run is not None:
        updated_run["event_seq"] = int(updated_run.get("event_seq") or 0) + 2
    return updated_run


async def cancel_run_in_worker(
    session: AsyncSession,
    *,
    workspace_id: str,
    run_id: str,
) -> str:
    """Transition an active Run to CANCELLED under row lock when worker observes cancellation."""
    async with session.begin():
        lock_stmt = (
            select(Run.__table__)
            .where(Run.workspace_id == workspace_id, Run.id == run_id)
            .with_for_update()
        )
        locked_row = (await session.execute(lock_stmt)).mappings().one_or_none()
        if locked_row is None:
            return "NOT_FOUND"
        prev_status = str(locked_row["status"])
        if prev_status in TERMINAL_STATES:
            return prev_status

        await cancel_run_record(
            session,
            workspace_id=workspace_id,
            run_id=run_id,
            mode=locked_row["mode"],
            prev_status=prev_status,
            terminal_at_is_none=locked_row.get("terminal_at") is None,
        )
    return "CANCELLED"

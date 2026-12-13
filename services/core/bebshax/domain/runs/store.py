"""Postgres-backed RunStore with atomic post-checkpoint flush for worker phases."""
from __future__ import annotations

from typing import Any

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
    ) -> None:
        """Persist Run state, completed steps, and C-02 events atomically."""
        values: dict[str, Any] = {"status": final_status, "version": Run.version + 1}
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

        for type_, node, payload, dedupe_key in self._pending_events:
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

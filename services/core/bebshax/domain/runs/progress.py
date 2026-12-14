"""Checkpoint-safe progress writes during a leased Run phase."""
from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.data.models.runs import Run
from bebshax.domain.runs.events import TERMINAL_STATES, append_run_event
from bebshax.domain.runs.store import LeaseLostError, PostgresRunStore

_BUFFERED_EVENTS = {"plan.ready", "brief.published", "run.completed", "run.failed", "run.cancelled"}


class DurableRunStore(PostgresRunStore):
    """Write progress between graph checkpoints and defer public phase boundaries to flush."""

    def __init__(
        self, session: AsyncSession, *, lease_check: Callable[[], Awaitable[bool]] | None, **kwargs: Any,
    ) -> None:
        super().__init__(session, **kwargs)
        self._lease_check = lease_check
        self._lock = asyncio.Lock()
        self._scope = (Run.workspace_id == self._workspace_id, Run.id == self._run_id)

    @asynccontextmanager
    async def write(self) -> AsyncIterator[AsyncSession]:
        async with self._lock, self._session.begin():
            status = await self._session.scalar(select(Run.status).where(*self._scope).with_for_update())
            if status is None or status in TERMINAL_STATES:
                raise LeaseLostError(f"Run {self._run_id} is no longer active")
            if self._lease_check is not None and not await self._lease_check():
                raise LeaseLostError(f"Worker lost lease for run {self._run_id}")
            yield self._session

    async def get_step(self, run_id: str, step_key: str) -> dict[str, Any] | None:
        async with self._lock, self._session.begin():
            return await super().get_step(run_id, step_key)

    async def cancel_requested(self, run_id: str) -> bool:
        async with self._lock, self._session.begin():
            return await super().cancel_requested(run_id)

    async def emit(self, run_id, type_, node, payload, dedupe_key=None):
        if (
            type_ in _BUFFERED_EVENTS
            or self._status in TERMINAL_STATES
            or type_ == "run.status_changed" and payload["to"] == "AWAITING_APPROVAL"
        ):
            await super().emit(run_id, type_, node, payload, dedupe_key)
            return

        async with self.write() as session:
            if type_ == "run.status_changed":
                await session.execute(update(Run).where(*self._scope).values(
                    status=payload["to"], version=Run.version + 1,
                ))
            await append_run_event(
                session, workspace_id=self._workspace_id, run_id=self._run_id, mode=self._mode,
                type_=type_, node=node, payload=payload, dedupe_key=dedupe_key,
            )

    async def put_step(self, run_id, step_key, output, *, node=None, completion=None):
        # Publication is reconstructed from the draft after a restart until the terminal commit.
        if node == "publish_gate":
            await super().put_step(run_id, step_key, output, node=node)
            if completion is not None:
                await super().emit(run_id, "node.completed", node, completion, f"{step_key}:completed")
            return

        async with self.write() as session:
            await self.insert_step(session, step_key, node or step_key, output)
            if completion is not None:
                await append_run_event(
                    session, workspace_id=self._workspace_id, run_id=self._run_id, mode=self._mode,
                    type_="node.completed", node=node, payload=completion, dedupe_key=f"{step_key}:completed",
                )

    async def save_usage(self, calls: int, tokens: int) -> None:
        async with self.write() as session:
            await session.execute(update(Run).where(*self._scope).values(usage={
                "calls": calls, "tokens_in": tokens, "tokens_out": 0, "est_cost_usd": 0.0,
            }))

    async def save_artifacts(self, artifacts: dict[str, Any]) -> None:
        async with self.write() as session:
            await session.execute(update(Run).where(*self._scope).values(fake_artifacts=artifacts))

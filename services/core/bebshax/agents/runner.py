"""Entry points the job worker (INF-05, Sazid) calls inside a leased job.

  start(state)        guard -> planner -> pauses at plan approval   (status AWAITING_APPROVAL)
  approve(plan, ver)  resumes the interrupt; runs to PUBLISHED or a terminal failure
  resume()            continues after a worker crash from the last checkpoint
  cancel_at_approval() ends a run paused at approval; a running run stops at its next step once
                      the API sets run.cancel_requested

All terminal failures become a status transition plus run.failed / run.cancelled (06 §5).
thread_id = run_id (ADR-001). Checkpointer: PostgresSaver in prod, InMemorySaver in tests.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.types import Command

from .graph import build
from .runtime import Deps, _safe_summary, classify_failure

MAX_CONCURRENCY = 8  # panel fan-out bound (05 §3 semaphore)


@dataclass
class Outcome:
    status: str
    interrupted: bool = False


class ResearchRunner:
    def __init__(self, deps: Deps, checkpointer: Any):
        self.d = deps
        self.app = build().compile(checkpointer=checkpointer)
        self.config: RunnableConfig = {"configurable": {"thread_id": deps.run_id}, "max_concurrency": MAX_CONCURRENCY}

    async def start(self, initial_state: dict) -> Outcome:
        await self.d.store.transition(self.d.run_id, "PLANNING")
        return await self._drive({**initial_state, "run_id": self.d.run_id, "workspace_id": self.d.workspace_id})

    async def approve(self, plan: dict | None = None, plan_version: int | None = None) -> Outcome:
        # Never resume with a falsy value: LangGraph would treat it as "no answer" and stay paused.
        value = {"approved": True, **({"plan": plan, "plan_version": plan_version} if plan else {})}
        return await self._drive(Command(resume=value))

    async def resume(self) -> Outcome:
        return await self._drive(None)

    async def cancel_at_approval(self) -> Outcome:
        """A run paused at plan approval has no worker running, so cancel resumes it with a cancel
        decision. A running run is cancelled by the API setting run.cancel_requested (BE-04); the
        next step() sees the flag and the run ends CANCELLED."""
        return await self._drive(Command(resume={"cancel": True}))

    async def _drive(self, payload: Any) -> Outcome:
        try:
            result = await self.app.ainvoke(payload, self.config, context=self.d, durability="sync")
        except Exception as exc:  # noqa: BLE001 - every failure becomes a terminal run state
            if self.d.retry_internal_errors and classify_failure(exc)[0] == "FAILED_INTERNAL":
                raise
            return await self._fail(exc)
        if "__interrupt__" in result:
            return Outcome(status="AWAITING_APPROVAL", interrupted=True)
        return Outcome(status=await self.d.store.status(self.d.run_id) or "PUBLISHED")

    async def _fail(self, exc: BaseException) -> Outcome:
        status, code = classify_failure(exc)
        msg = _safe_summary(exc)
        await self.d.store.transition(self.d.run_id, status, msg)
        if status == "CANCELLED":
            await self.d.emit("run.cancelled", None, {"status": status}, "run.terminal")
        else:
            await self.d.emit("run.failed", None, {"status": status, "failure": {"code": code, "message": msg}},
                              "run.terminal")
        return Outcome(status=status)

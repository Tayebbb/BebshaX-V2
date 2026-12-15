"""Per-run dependencies and the step wrapper every node goes through.

The AI-01 spike showed LangGraph re-executes a whole superstep after a crash, so idempotency is
ours: `step()` returns the stored output of a completed step_key instead of running it again
(04 §5). It also checks cancellation before each step and emits node.started / node.completed /
node.failed exactly once (events carry dedupe keys, so a re-executed node does not repeat them).
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Awaitable, Callable

from ..llm import BudgetExceeded, Gateway, InvalidOutput, ProviderError, ProviderUnavailable, RunContext
from ..tools import Scope, ToolError, ToolRegistry
from .ports import DataStore, InsufficientData, PublishGate, RunStore

CONTRACTS = Path(__file__).resolve().parents[4] / "contracts"


class RunCancelled(Exception):
    pass


class PolicyRefused(Exception):
    pass


class ValidationFailed(Exception):
    pass


# exception -> (terminal run status, events.schema error_code)
FAILURES: list[tuple[type, str, str]] = [
    (RunCancelled, "CANCELLED", "CANCELLED"),
    (PolicyRefused, "FAILED_POLICY", "POLICY_REFUSED"),
    (ValidationFailed, "FAILED_VALIDATION", "VALIDATION_FAILED"),
    (BudgetExceeded, "BUDGET_EXCEEDED", "BUDGET_EXCEEDED"),
    (InvalidOutput, "FAILED_LLM_OUTPUT", "LLM_OUTPUT_INVALID"),
    (ProviderUnavailable, "FAILED_PROVIDER", "PROVIDER_UNAVAILABLE"),
    (ProviderError, "FAILED_PROVIDER", "PROVIDER_UNAVAILABLE"),
    (InsufficientData, "FAILED_INSUFFICIENT_DATA", "INSUFFICIENT_DATA"),
]


def classify_failure(exc: BaseException) -> tuple[str, str]:
    for cls, status, code in FAILURES:
        if isinstance(exc, cls):
            if isinstance(exc, ProviderError) and exc.kind is not None:
                return status, exc.kind.value  # SAFETY_BLOCK, CONTEXT_LENGTH, ...
            return status, code
    return "FAILED_INTERNAL", "INTERNAL"


@dataclass
class Deps:
    """Injected through LangGraph's runtime context; never checkpointed."""
    run_id: str
    workspace_id: str
    gateway: Gateway
    llm_ctx: RunContext
    tools: ToolRegistry
    store: RunStore
    data: DataStore
    gate: PublishGate
    retry_internal_errors: bool = False
    # EV-03 ablation only ("Full − Critic"): skip the verifier and accept every claim unchecked. Only the
    # evaluation runner sets this; the product's run worker never does.
    ablation_no_critic: bool = False
    # Passage text seen by this process, keyed by chunk id. Never stored in run_step or checkpoints.
    passages: dict[str, str] = field(default_factory=dict, repr=False)

    @property
    def scope(self) -> Scope:
        return Scope(self.workspace_id, self.run_id)

    async def emit(self, type_: str, node: str | None, payload: dict, dedupe_key: str | None = None) -> None:
        await self.store.emit(self.run_id, type_, node, payload, dedupe_key)

    async def emit_budget(self, key: str) -> None:
        await self.emit("budget.updated", None, self.llm_ctx.budget.snapshot(), f"budget:{key}")

    async def tool(self, node: str, name: str, args: dict, step_key: str, call_id: str) -> dict:
        async def sink(t, p, k):
            await self.emit(t, node, p, k)
        return await self.tools.call(name, args, self.scope, node=node, on_event=sink, call_id=call_id, dedupe_prefix=step_key)

    async def check_cancel(self) -> None:
        if await self.store.cancel_requested(self.run_id):
            raise RunCancelled("cancel requested")


async def step(d: Deps, node: str, step_key: str, fn: Callable[[], Awaitable[dict]],
               summary: Callable[[dict], str] | None = None, *, events: bool = True) -> dict:
    """Run fn once per (run_id, step_key). Its result must be JSON-serializable."""
    await d.check_cancel()
    done = await d.store.get_step(d.run_id, step_key)
    if done is not None:
        return done["update"]
    if events:
        await d.emit("node.started", node, {"node": node, "step_key": step_key}, f"{step_key}:started")
    try:
        out = await fn()
    except (RunCancelled, ToolError, Exception) as exc:
        if events:
            _, code = classify_failure(exc)
            await d.emit("node.failed", node, {"node": node, "step_key": step_key, "error_code": code,
                                                "summary": _safe_summary(exc)}, f"{step_key}:failed")
        raise
    json.dumps(out)  # fail fast on anything that cannot be stored in run_step
    completion = None
    if events:
        completion = {"node": node, "step_key": step_key}
        if summary:
            completion["summary"] = summary(out)[:240]
    await d.store.put_step(d.run_id, step_key, {"update": out}, node=node, completion=completion)
    return out


def _safe_summary(exc: BaseException) -> str:
    """User-facing failure text. Never includes model output or chain-of-thought."""
    status, _ = classify_failure(exc)
    return {
        "CANCELLED": "The run was cancelled.",
        "FAILED_POLICY": str(exc)[:200] or "This study is outside what BebshaX supports.",
        "FAILED_VALIDATION": str(exc)[:200] or "The study input is not valid.",
        "BUDGET_EXCEEDED": "The run budget was reached; partial results are kept.",
        "FAILED_LLM_OUTPUT": "The model did not return a usable answer after a retry.",
        "FAILED_PROVIDER": "No model provider was available.",
        "FAILED_INSUFFICIENT_DATA": "Not enough evidence or valid panel responses to write a brief.",
    }.get(status, "An internal error stopped this step.")

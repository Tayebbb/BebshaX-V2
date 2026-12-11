"""Planner (LLM, reasoning tier) and AwaitApproval (HITL interrupt)."""
from __future__ import annotations

from langgraph.runtime import Runtime
from langgraph.types import interrupt

from ...llm import InvalidOutput, Tier
from ..runtime import Deps, RunCancelled, ValidationFailed, step
from ..state import ResearchState
from ..validation import plan_errors, schema, schema_errors
from ._llm import request

TOKENS_PER_CALL = 2500  # rough planning figure for the estimate shown before approval


def estimate(plan: dict, n_scenarios: int) -> dict:
    """Server-side estimate (the LLM's own numbers are ignored)."""
    panel = plan["panel_spec"]["size"] * n_scenarios
    variants = len(plan["sensitivity"]["variants"]) if plan["sensitivity"]["enabled"] else 0
    calls = 1 + 1 + panel * (1 + variants) + 1 + 1  # planner, evidence, panel (+ sweep), critic, synthesizer
    return {"calls": calls, "tokens": calls * TOKENS_PER_CALL}


async def planner(state: ResearchState, runtime: Runtime[Deps]) -> dict:
    d = runtime.context
    study = state["study"]

    async def run():
        req = request("planner", Tier.REASONING, {"lang": state["lang"], "study": study},
                      schema=schema("research_plan"), step_key="planner:v1", seed=state["seed"], max_output_tokens=4096)
        res = await d.gateway.generate(req, d.llm_ctx, max_repairs=2)
        plan = res.data
        problems = plan_errors(plan)
        if problems:
            raise InvalidOutput(f"plan failed checks: {'; '.join(problems)}")
        plan["estimate"] = estimate(plan, len(study["scenarios"]))
        return {"plan": plan, "plan_version": 1}

    out = await step(d, "planner", "planner:v1", run, lambda o: (
        f"Drafted a plan: {len(o['plan']['hypotheses'])} hypotheses, {len(o['plan']['questions'])} questions, "
        f"{len(o['plan']['evidence_queries'])} evidence queries."))
    await d.emit_budget("planner")
    await d.emit("plan.ready", "planner", {"plan_version": out["plan_version"], "estimate": out["plan"]["estimate"]},
                 "plan.ready:1")
    return out


async def await_approval(state: ResearchState, runtime: Runtime[Deps]) -> dict:
    """Code before interrupt() runs again on resume (AI-01), so it is all idempotent."""
    d = runtime.context
    await d.store.transition(d.run_id, "AWAITING_APPROVAL")
    await d.emit("node.started", "await_approval", {"node": "await_approval", "step_key": "await_approval"},
                 "await_approval:started")
    decision = interrupt({"plan_version": state["plan_version"], "estimate": state["plan"]["estimate"]})
    if decision.get("cancel"):
        raise RunCancelled("cancelled at plan approval")
    plan = decision.get("plan") or state["plan"]
    version = decision.get("plan_version", state["plan_version"])
    problems = schema_errors("research_plan", plan) or plan_errors(plan)
    if problems:
        raise ValidationFailed(f"Edited plan is not valid: {problems[0]}")
    plan = {**plan, "estimate": estimate(plan, len(state["study"]["scenarios"]))}
    await d.emit("node.completed", "await_approval", {"node": "await_approval", "step_key": "await_approval",
                                                      "summary": f"Plan version {version} approved."},
                 "await_approval:completed")
    await d.store.transition(d.run_id, "QUEUED")
    await d.store.transition(d.run_id, "RUNNING")
    return {"plan": plan, "plan_version": version, "replans_used": 0}

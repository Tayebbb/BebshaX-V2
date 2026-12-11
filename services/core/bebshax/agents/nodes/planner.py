"""Planner (LLM, reasoning tier) and AwaitApproval (HITL interrupt, FR-04).

Planner: schema + contract rules + quality rules (each hypothesis tested, neutral wording, real
paraphrases, no out-of-scope wording) are checked by the gateway; a failure is fed back as a repair,
at most twice (05 §4). The estimate is computed here, never taken from the model.

AwaitApproval: the founder may approve as is, approve an edited plan, or cancel. An edited plan
must name the next version (optimistic concurrency: a stale editor cannot overwrite a newer plan),
passes the contract rules, and is screened against BR-7 again, since an edit can add a question.
"""
from __future__ import annotations

from langgraph.runtime import Runtime
from langgraph.types import interrupt

from ...llm import Tier
from .. import policy
from ..runtime import Deps, RunCancelled, ValidationFailed, _safe_summary, classify_failure, step
from ..state import ResearchState
from ..validation import plan_errors, plan_quality_errors, schema, schema_errors
from ._llm import request
from .evidence import MAX_DECISIONS
from .guard import screen_or_refuse

TOKENS_PER_CALL = 2500  # rough planning figure for the estimate shown before approval
RUNNABLE_VARIANTS = {"PARAPHRASE", "REORDER"}  # ALT_MODEL arrives with AI-09


def estimate(plan: dict, n_scenarios: int) -> dict:
    """Server-side estimate of model calls and tokens (the model's own numbers are ignored)."""
    panel = plan["panel_spec"]["size"] * n_scenarios
    variants = len(RUNNABLE_VARIANTS & set(plan["sensitivity"]["variants"])) if plan["sensitivity"]["enabled"] else 0
    evidence = MAX_DECISIONS + 1  # search decisions + extraction (AI-05)
    calls = 1 + evidence + panel * (1 + variants) + 1 + 1  # planner, evidence, panel (+ sweep), critic, synthesizer
    return {"calls": calls, "tokens": calls * TOKENS_PER_CALL}


def _planner_checks(plan: dict) -> list[str]:
    out = plan_quality_errors(plan)
    sc = policy.screen(*policy.plan_texts(plan))
    if sc.hard:
        out.append(f"plan uses out-of-scope wording “{sc.hard[0].term}”; keep to the founder's product decision")
    return out


async def planner(state: ResearchState, runtime: Runtime[Deps]) -> dict:
    d = runtime.context
    study = state["study"]

    async def run():
        req = request("planner", Tier.REASONING, {"lang": state["lang"], "study": study},
                      schema=schema("research_plan"), step_key="planner:v1", seed=state["seed"], max_output_tokens=4096)
        plan = (await d.gateway.generate(req, d.llm_ctx, max_repairs=2, check=_planner_checks)).data
        plan["estimate"] = estimate(plan, len(study["scenarios"]))
        return {"plan": plan, "plan_version": 1}

    out = await step(d, "planner", "planner:v1", run, lambda o: (
        f"Drafted a plan: {len(o['plan']['hypotheses'])} hypotheses, {len(o['plan']['questions'])} questions, "
        f"{len(o['plan']['evidence_queries'])} evidence queries."))
    await d.emit_budget("planner")
    await d.emit("plan.ready", "planner", {"plan_version": out["plan_version"], "estimate": out["plan"]["estimate"]},
                 "plan.ready:1")
    return out


def read_decision(decision, current_version: int) -> tuple[dict | None, int]:
    """Validate the resume value's shape. Returns (edited plan or None, version to run)."""
    if not isinstance(decision, dict):
        raise ValidationFailed("The approval decision was not understood.")
    plan, version = decision.get("plan"), decision.get("plan_version")
    if plan is None:
        if version not in (None, current_version):
            raise ValidationFailed(f"Plan version {version} does not exist; the current version is {current_version}.")
        return None, current_version
    if not isinstance(plan, dict):
        raise ValidationFailed("The edited plan is not an object.")
    if type(version) is not int or version != current_version + 1:
        raise ValidationFailed(f"An edited plan must be version {current_version + 1}; got {version!r}. "
                               "Reload the plan and edit again.")
    return plan, version


async def await_approval(state: ResearchState, runtime: Runtime[Deps]) -> dict:
    """Code before interrupt() runs again on resume (AI-01), so it is all idempotent."""
    d = runtime.context
    await d.store.transition(d.run_id, "AWAITING_APPROVAL")
    await d.emit("node.started", "await_approval", {"node": "await_approval", "step_key": "await_approval"},
                 "await_approval:started")
    decision = interrupt({"plan_version": state["plan_version"], "estimate": state["plan"]["estimate"]})
    if isinstance(decision, dict) and decision.get("cancel"):
        raise RunCancelled("cancelled at plan approval")

    try:
        edited, version = read_decision(decision, state["plan_version"])
        plan = state["plan"]
        if edited is not None:
            problems = schema_errors("research_plan", edited) or plan_errors(edited)
            if problems:
                raise ValidationFailed(f"Edited plan is not valid: {problems[0]}")

            async def screen_edit():
                note = await screen_or_refuse(d, [*policy.study_texts(state["study"]), *policy.plan_texts(edited)],
                                              f"approval:policy:v{version}", state.get("seed"))
                return {"note": note}

            await step(d, "await_approval", f"approval:policy:v{version}", screen_edit, events=False)
            plan = edited
    except Exception as exc:
        await d.emit("node.failed", "await_approval", {
            "node": "await_approval", "step_key": "await_approval", "error_code": classify_failure(exc)[1],
            "summary": _safe_summary(exc)}, "await_approval:failed")
        raise

    plan = {**plan, "estimate": estimate(plan, len(state["study"]["scenarios"]))}
    summary = f"Plan version {version} approved" + (" after edits." if edited is not None else ".")
    await d.emit("node.completed", "await_approval", {"node": "await_approval", "step_key": "await_approval",
                                                      "summary": summary}, "await_approval:completed")
    await d.store.transition(d.run_id, "QUEUED")
    await d.store.transition(d.run_id, "RUNNING")
    return {"plan": plan, "plan_version": version, "replans_used": 0}

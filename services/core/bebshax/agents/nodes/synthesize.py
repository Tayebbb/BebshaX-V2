"""Synthesizer (LLM, reasoning tier) and the publish step (calls the PublishGate, BE-07).

The Synthesizer sees verified claim objects only, never raw source text (05 §5). Its draft is checked
by the rules in agents/brief.py (one repair), then enforced by code: unknown ids dropped, unsupported
claims moved out of the findings (BR-3), invented numbers and BR-4 wording stripped, missing validation
tests added from a fixed catalog, Bangla checked for a Bangla study. If no schema-valid draft comes back
at all, the run ends FAILED_LLM_OUTPUT (E10). BR-6: with no supported finding, no brief is written.
"""
from __future__ import annotations

from langgraph.runtime import Runtime

from ...llm import InvalidOutput, Tier
from ..brief import brief_errors, enforce
from ..ports import InsufficientData
from ..runtime import Deps, step
from ..state import ResearchState
from ..validation import schema
from ._llm import request


async def synthesizer(state: ResearchState, runtime: Runtime[Deps]) -> dict:
    d = runtime.context
    verdicts = state["critique"]["claims"]
    robust = {v["base_delta_stat_id"]: v["verdict"] for v in (state.get("robustness") or [])}
    lang = state["lang"]

    async def run():
        drafts = (state.get("evidence") or []) + (state.get("synthetic_claims") or [])
        if not any(verdicts[c["ref"]]["support"] in ("SUPPORTED", "PARTIAL") for c in drafts):
            raise InsufficientData("no supported finding")
        rows = []
        for c in drafts:
            stat = next((x["target_id"] for x in c["citations"] if x["target_kind"] == "PANEL_STAT"), None)
            rows.append({**c, **verdicts[c["ref"]], "robustness": robust.get(stat)})
        saved = await d.data.save_claims(d.run_id, rows)
        id_of = {c["ref"]: c["id"] for c in saved}
        contradictions = [{"claim_a_id": id_of[x["claim_a_ref"]], "claim_b_id": id_of[x["claim_b_ref"]],
                           "explanation": x["explanation"]}
                          for x in state["critique"].get("contradictions", [])
                          if x["claim_a_ref"] in id_of and x["claim_b_ref"] in id_of]
        inputs = [{"id": c["id"], "type": c["type"], "support": c["support"], "robustness": c["robustness"],
                   "text": c["text"]} for c in saved]
        req = request("synthesizer", Tier.REASONING, {
            "lang": lang, "decision_question": state["study"]["decision_question"],
            "scenarios": [s["label"] for s in state["study"]["scenarios"]], "claims": inputs,
            "contradictions": contradictions}, schema=schema("brief_draft"), step_key="synthesizer", seed=state["seed"],
            max_output_tokens=4096)
        last: list[dict] = []

        def check(x):
            last[:] = [x]
            return brief_errors(x, saved, contradictions, lang)

        try:
            draft = (await d.gateway.generate(req, d.llm_ctx, check=check)).data
        except InvalidOutput:
            if not last:
                raise  # no schema-valid draft at all (E10)
            draft = last[0]  # rules still broken after the repair: code fixes it below
        draft, fixes = enforce(draft, saved, contradictions, lang)
        return {"draft": draft, "claims": saved, "fixes": fixes, "contradictions": contradictions}

    def summary(o):
        text = f"Drafted the brief with a {len(o['draft']['validation_plan'])}-test validation plan."
        return text + (f" {len(o['fixes'])} correction(s) applied by the brief rules." if o["fixes"] else "")

    out = await step(d, "synthesizer", "synthesizer", run, summary)
    await d.emit_budget("synthesizer")
    return {"brief": {"draft": out["draft"], "fixes": out["fixes"], "contradictions": out["contradictions"]}}


async def publish(state: ResearchState, runtime: Runtime[Deps]) -> dict:
    d = runtime.context

    async def run():
        claims = await d.data.claims(d.run_id)
        return await d.gate.publish(d.run_id, state["brief"]["draft"], claims)

    out = await step(d, "publish_gate", "publish_gate", run, lambda o: (
        f"{o['withheld_claims']} claim(s) withheld from findings because they were not supported."
        if o["withheld_claims"] else "All findings passed the publish gate."))
    await d.emit("brief.published", None, {"brief_id": out["brief_id"], "claim_counts": out["claim_counts"],
                                           "withheld_claims": out["withheld_claims"]}, "brief.published")
    await d.store.transition(d.run_id, "PUBLISHED")
    await d.emit("run.completed", None, {"status": "PUBLISHED"}, "run.completed")
    return {"brief": {**state["brief"], **out}}

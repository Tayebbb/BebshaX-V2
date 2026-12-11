"""Synthesizer (LLM, reasoning tier) and the publish step (calls the PublishGate, BE-07).

The Synthesizer sees verified claim objects only, never raw source text (05 §5). It may reference
only existing claim ids. BR-6: with no supported finding at all, no brief is written.
"""
from __future__ import annotations

from langgraph.runtime import Runtime

from ...llm import InvalidOutput, Tier
from ..ports import InsufficientData
from ..runtime import Deps, step
from ..state import ResearchState
from ..validation import schema
from ._llm import request


async def synthesizer(state: ResearchState, runtime: Runtime[Deps]) -> dict:
    d = runtime.context
    verdicts = state["critique"]["claims"]
    robust = {v["base_delta_stat_id"]: v["verdict"] for v in (state.get("robustness") or [])}

    async def run():
        drafts = (state.get("evidence") or []) + (state.get("synthetic_claims") or [])
        if not any(verdicts[c["ref"]]["support"] in ("SUPPORTED", "PARTIAL") for c in drafts):
            raise InsufficientData("no supported finding")
        rows = []
        for c in drafts:
            stat = next((x["target_id"] for x in c["citations"] if x["target_kind"] == "PANEL_STAT"), None)
            rows.append({**c, **verdicts[c["ref"]], "robustness": robust.get(stat)})
        saved = await d.data.save_claims(d.run_id, rows)
        inputs = [{"id": c["id"], "type": c["type"], "support": c["support"], "robustness": c["robustness"],
                   "text": c["text"]} for c in saved]
        req = request("synthesizer", Tier.REASONING, {"lang": state["lang"], "decision_question":
                                                      state["study"]["decision_question"], "claims": inputs},
                      schema=schema("brief_draft"), step_key="synthesizer", seed=state["seed"], max_output_tokens=4096)
        draft = (await d.gateway.generate(req, d.llm_ctx)).data
        ids = {c["id"] for c in saved}
        unknown = sorted({i for s in draft["sections"] for i in s["claim_ids"]} - ids
                         | {v["claim_id"] for v in draft["validation_plan"]} - ids)
        if unknown:
            raise InvalidOutput(f"brief references unknown claim ids {unknown[:5]}")
        return {"draft": draft, "claims": saved}

    out = await step(d, "synthesizer", "synthesizer", run, lambda o: (
        f"Drafted the brief with a {len(o['draft']['validation_plan'])}-test validation plan."))
    await d.emit_budget("synthesizer")
    return {"brief": {"draft": out["draft"]}}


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

"""Critic/Verifier (deterministic citation resolution + LLM entailment) and bounded Replan.

Order matters (05 §3):
 1. Every citation goes through resolve_citation. A claim whose citations do not resolve is
    UNSUPPORTED, and the LLM cannot upgrade it.
 2. The LLM judges the rest. If its output is unusable after one repair, every claim it was
    asked about becomes UNSUPPORTED (fail safe).
AI-07 adds the exact SYNTHETIC number check (S7) and contradiction handling.
"""
from __future__ import annotations

from langgraph.runtime import Runtime

from ...llm import InvalidOutput, Tier
from ..runtime import Deps, step
from ..state import ResearchState
from ..validation import schema
from ._llm import request

MAX_EXTRA_QUERIES = 3


async def critic(state: ResearchState, runtime: Runtime[Deps]) -> dict:
    d = runtime.context
    await d.store.transition(d.run_id, "VERIFYING")
    pass_no = state.get("replans_used", 0)
    key = f"critic:{pass_no}"
    drafts = (state.get("evidence") or []) + (state.get("synthetic_claims") or [])

    async def run():
        resolved: dict[str, dict] = {}
        failed: set[str] = set()
        n_cit = 0
        await d.emit("tool.called", "critic", {"tool": "resolve_citation", "call_id": "batch",
                                               "args_summary": f"Citations of {len(drafts)} claims."}, f"{key}:rc:called")
        for c in drafts:
            texts = []
            for cit in c["citations"]:
                n_cit += 1
                args = {k: cit[k] for k in ("target_kind", "target_id", "quote") if k in cit}
                r = await d.tools.call("resolve_citation", args, d.scope, node="critic")
                if not r["resolved"]:
                    failed.add(c["ref"])
                texts.append(r.get("text") or (str(r["stat"]["value"]) if r.get("stat") else ""))
            if c["type"] != "ASSUMPTION" and not c["citations"]:
                failed.add(c["ref"])
            resolved[c["ref"]] = {"ref": c["ref"], "type": c["type"], "text": c["text"], "cited": texts,
                                  "deterministic": "UNSUPPORTED" if c["ref"] in failed else "OK"}
        await d.emit("tool.completed", "critic", {
            "tool": "resolve_citation", "call_id": "batch", "duration_ms": 0, "ok": True,
            "result_summary": f"{n_cit - len(failed)} of {n_cit} citations resolved."}, f"{key}:rc:completed")

        verdicts = {c["ref"]: {"support": "UNSUPPORTED", "reason": "Citation did not resolve.",
                               "check": "CITATION_RESOLUTION"} for c in drafts if c["ref"] in failed}
        gaps, contradictions = [], []
        if drafts:
            req = request("critic", Tier.REASONING, {"lang": state["lang"], "hypotheses": state["plan"]["hypotheses"],
                                                     "claims": list(resolved.values()), "replans_used": pass_no},
                          schema=schema("critique"), step_key=key, cache=True)
            try:
                crit = (await d.gateway.generate(req, d.llm_ctx)).data
                known = {c["ref"] for c in drafts}
                for v in crit["claims"]:
                    if v["claim_ref"] in known and v["claim_ref"] not in failed:
                        verdicts[v["claim_ref"]] = {"support": v["support"], "reason": v["reason"],
                                                    "check": v.get("check", "ENTAILMENT")}
                gaps = crit["gaps"]
                contradictions = [x for x in crit["contradictions"]
                                  if x["claim_a_ref"] in known and x["claim_b_ref"] in known]
            except InvalidOutput:
                pass  # fail safe: everything not judged stays UNSUPPORTED below
        for c in drafts:
            verdicts.setdefault(c["ref"], {"support": "UNSUPPORTED", "reason": "Not verified.", "check": "ENTAILMENT"})
        return {"critique": {"claims": verdicts, "contradictions": contradictions, "gaps": gaps,
                             "unresolved": len(failed)}}

    def summary(o):
        n = _counts(o["critique"])
        return f"Verified {len(o['critique']['claims'])} claims: {n['supported']} supported, {n['partial']} partial, {n['unsupported']} unsupported."

    out = await step(d, "critic", key, run, summary)
    n = _counts(out["critique"])
    await d.emit("critic.summary", "critic", {**n, "gaps": len(out["critique"]["gaps"]),
                                              "unresolved_citations": out["critique"]["unresolved"]}, f"{key}:summary")
    await d.emit_budget(key)
    b = d.llm_ctx.budget
    want = bool(out["critique"]["gaps"]) and pass_no == 0 and b.max_calls - b.used_calls >= 4
    return {**out, "want_replan": want}


def _counts(crit: dict) -> dict:
    vals = [v["support"] for v in crit["claims"].values()]
    return {k.lower(): vals.count(k) for k in ("SUPPORTED", "PARTIAL", "UNSUPPORTED", "CONTRADICTED")}


def after_critic(state: ResearchState) -> str:
    return "replan" if state.get("want_replan") else "synthesizer"


async def replan(state: ResearchState, runtime: Runtime[Deps]) -> dict:
    """Function, not LLM: turns Critic gaps into at most 3 extra evidence queries. Max once per run."""
    d = runtime.context

    async def run():
        qs = []
        for g in state["critique"]["gaps"]:
            q = (g.get("suggested_query") or g["missing"]).strip()
            if q and q not in qs and q not in state["plan"]["evidence_queries"]:
                qs.append(q[:300])
        return {"extra_queries": qs[:MAX_EXTRA_QUERIES]}

    out = await step(d, "replan", "replan", run, lambda o: f"Searching {len(o['extra_queries'])} more queries for gaps.")
    await d.emit("replan.started", "replan", {"reason": f"{len(state['critique']['gaps'])} coverage gap(s) found.",
                                              "added_queries": len(out["extra_queries"])}, "replan.started")
    return {"extra_queries": out["extra_queries"], "replans_used": 1}

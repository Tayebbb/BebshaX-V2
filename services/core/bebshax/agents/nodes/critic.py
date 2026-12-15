"""Critic/Verifier (AI-07): deterministic checks first, then one LLM entailment call, then bounded Replan.

Order matters (05 §3, S7):
 1. Citation resolution: every citation goes through resolve_citation. A claim with a citation that
    does not resolve, of the wrong kind (EVIDENCE must cite a CHUNK, SYNTHETIC a PANEL_STAT or
    RESPONSE), or with no citation, is UNSUPPORTED.
 2. Number match: every number in a SYNTHETIC claim must be a value of the statistic it cites (and a
    DELTA claim must state its effect); every number in an EVIDENCE claim must appear in the cited
    passage. A mismatch is UNSUPPORTED. A SYNTHETIC claim that passes is SUPPORTED without an LLM:
    its text comes from a fixed template over the statistic.
 3. The LLM judges entailment for the EVIDENCE and ASSUMPTION claims left. Cited passages reach it only
    as escaped untrusted blocks, so a source cannot instruct the verifier. Its answer must give each
    of those claims exactly one verdict (one repair otherwise). Nothing the LLM says can upgrade a
    claim that failed steps 1-2. If no schema-valid answer comes back, every claim it was asked about
    stays UNSUPPORTED (fail safe). If one does but still breaks a rule after the repair, only its
    unambiguous verdicts are used: a claim left out or judged twice stays UNSUPPORTED.
 4. Contradictions must name two different known claims; gaps must name a known hypothesis that has
    no supported evidence claim yet. Only then can a gap trigger the one replan.
"""
from __future__ import annotations

from dataclasses import replace
from html import escape

from langgraph.runtime import Runtime

from ...llm import InvalidOutput, Tier
from ..runtime import Deps, step
from ..state import ResearchState
from ..validation import schema
from ..policy import normalize
from ..verify import evidence_number_problems, synthetic_number_problems
from .evidence import MAX_DECISIONS
from ._llm import request, safe_json, untrusted_block

MAX_EXTRA_QUERIES = 3
# What one extra round can cost: search decisions + extraction, then the critic and the synthesizer, each
# with one repair. The round runs only if all of it fits, so it can never be what exhausts the budget.
REPLAN_CALLS = (MAX_DECISIONS + 1) + 2 + 2
REPLAN_TOKENS = REPLAN_CALLS * 4000
CITED_CHARS = 1500  # per cited passage shown to the LLM, centred on the quote when there is one
KINDS = {"EVIDENCE": {"CHUNK"}, "SYNTHETIC": {"PANEL_STAT", "RESPONSE"}, "ASSUMPTION": {"CHUNK", "PANEL_STAT", "RESPONSE"}}
OK_SUPPORT = ("SUPPORTED", "PARTIAL")


def _window(text: str, quote: str | None) -> str:
    if len(text) <= CITED_CHARS:
        return text
    i = text.lower().find((quote or "").lower()) if quote else -1
    start = max(0, min(len(text) - CITED_CHARS, i - CITED_CHARS // 3)) if i >= 0 else 0
    return text[start:start + CITED_CHARS]


async def check_citations(d: Deps, drafts: list[dict]) -> tuple[dict, dict, int]:
    """Steps 1-2. Returns (verdicts decided here, passages per claim, citations checked)."""
    decided: dict[str, dict] = {}
    passages: dict[str, list[str]] = {}
    n_cit = 0
    for c in drafts:
        texts, stats, problem = [], [], None
        if c["type"] != "ASSUMPTION" and not c["citations"]:
            problem = ("CITATION_RESOLUTION", "The claim cites nothing.")
        for cit in c["citations"]:
            n_cit += 1
            if cit["target_kind"] not in KINDS[c["type"]]:
                problem = problem or ("CITATION_RESOLUTION", f"A {c['type'].lower()} claim cannot cite a {cit['target_kind'].lower()}.")
                continue
            args = {k: cit[k] for k in ("target_kind", "target_id", "quote") if k in cit}
            r = await d.tools.call("resolve_citation", args, d.scope, node="critic")
            if not r["resolved"]:
                why = "The quoted words are not in the cited passage." if r.get("reason") == "QUOTE_MISMATCH" else "Citation did not resolve."
                problem = problem or ("QUOTE_MATCH" if r.get("reason") == "QUOTE_MISMATCH" else "CITATION_RESOLUTION", why)
                continue
            if r.get("stat"):
                stats.append(r["stat"])
            if r.get("text"):
                texts.append(_window(r["text"], cit.get("quote")))
        if problem is None and c["type"] == "SYNTHETIC":
            bad = synthetic_number_problems(c["text"], stats) if stats else ["no statistic to check against"]
            problem = ("NUMBER_MATCH", "Numbers do not match the panel statistics: " + "; ".join(bad)[:250]) if bad else None
            if not bad:
                decided[c["ref"]] = {"support": "SUPPORTED", "reason": "Every number matches the cited panel statistic.",
                                     "check": "NUMBER_MATCH"}
        elif problem is None and c["type"] == "EVIDENCE":
            missing = evidence_number_problems(c["text"], texts)
            if missing:
                problem = ("NUMBER_MATCH", "Not in the cited passage: " + ", ".join(f"{x:g}" for x in missing[:6]))
        if problem:
            decided[c["ref"]] = {"support": "UNSUPPORTED", "reason": problem[1][:300], "check": problem[0]}
        passages[c["ref"]] = texts
    return decided, passages, n_cit


def critique_errors(data: dict, asked: set[str], known: set[str], hypotheses: set[str]) -> list[str]:
    """Semantic rules for the LLM's answer (repaired once by the gateway)."""
    out = []
    refs = [v["claim_ref"] for v in data["claims"] if v["claim_ref"] in asked]
    missing = sorted(asked - set(refs))
    dup = sorted({r for r in refs if refs.count(r) > 1})
    if missing:
        out.append(f"give a verdict for every claim marked judge=true; missing {missing[:8]}")
    if dup:
        out.append(f"give exactly one verdict per claim; repeated {dup[:8]}")
    for x in data["contradictions"]:
        if x["claim_a_ref"] == x["claim_b_ref"] or not {x["claim_a_ref"], x["claim_b_ref"]} <= known:
            out.append(f"contradiction {x['claim_a_ref']}/{x['claim_b_ref']} must name two different listed claims")
    for g in data["gaps"]:
        if g["hypothesis_id"] not in hypotheses:
            out.append(f"gap names unknown hypothesis {g['hypothesis_id']}")
    return out


async def critic(state: ResearchState, runtime: Runtime[Deps]) -> dict:
    d = runtime.context
    await d.store.transition(d.run_id, "VERIFYING")
    pass_no = state.get("replans_used", 0)
    key = f"critic:{pass_no}"
    drafts = (state.get("evidence") or []) + (state.get("synthetic_claims") or [])
    hyp_ids = {h["id"] for h in state["plan"]["hypotheses"]}

    async def run():
        if d.ablation_no_critic:   # EV-03 "Full − Critic": nothing is checked, nothing is replanned
            claims = {c["ref"]: {"support": "SUPPORTED", "check": "ABLATED",
                                 "reason": "Verifier switched off for the EV-03 ablation; not checked."} for c in drafts}
            return {"critique": {"claims": claims, "contradictions": [], "gaps": [], "unresolved": 0,
                                 "verifier_ok": True}, "replan": {"queries": [], "skipped": None}}
        await d.emit("tool.called", "critic", {"tool": "resolve_citation", "call_id": "batch",
                                               "args_summary": f"Citations of {len(drafts)} claims."}, f"{key}:rc:called")
        decided, passages, n_cit = await check_citations(d, drafts)
        failed = sum(v["support"] == "UNSUPPORTED" for v in decided.values())
        unresolved = sum(v["check"] in ("CITATION_RESOLUTION", "QUOTE_MATCH") for v in decided.values())
        await d.emit("tool.completed", "critic", {
            "tool": "resolve_citation", "call_id": "batch", "duration_ms": 0, "ok": True,
            "result_summary": f"{n_cit} citations checked; {failed} claim(s) failed the citation or number check."},
            f"{key}:rc:completed")

        verdicts = dict(decided)
        asked = {c["ref"] for c in drafts if c["ref"] not in decided}
        known = {c["ref"] for c in drafts}
        gaps, contradictions, llm_ok = [], [], True
        if asked:
            claims_in, review_groups = [], []
            for c in drafts:
                ids = [f"{c['ref']}.{i + 1}" for i in range(len(passages[c["ref"]]))]
                claim = {"ref": c["ref"], "type": c["type"], "text": c["text"], "judge": c["ref"] in asked,
                         "cited_passages": ids, **({"hypothesis_id": c["hypothesis_id"]} if c.get("hypothesis_id") else {})}
                claims_in.append(claim)
                if ids or claim["judge"]:
                    review_groups.extend([f'<claim_review ref="{escape(c["ref"])}">', safe_json({"text": c["text"]}),
                                          *(untrusted_block(i, t) for i, t in zip(ids, passages[c["ref"]])),
                                          "</claim_review>"])
            req = request("critic", Tier.REASONING, {"lang": state["lang"], "hypotheses": state["plan"]["hypotheses"],
                                                     "claims": claims_in, "replans_used": pass_no},
                          schema=schema("critique"), step_key=key, cache=True, max_output_tokens=4096)
            req = replace(req, messages=({"role": "user", "content": "\n".join(
                [req.messages[0]["content"], *review_groups])},))
            last: list[dict] = []  # the last schema-valid answer, kept even if its rules still fail

            def check(x):
                last[:] = [x]
                return critique_errors(x, asked, known, hyp_ids)

            try:
                crit = (await d.gateway.generate(req, d.llm_ctx, check=check)).data
            except InvalidOutput:
                crit = last[0] if last else None  # rules still broken after the repair: keep what is unambiguous
            if crit is None:
                llm_ok = False  # fail safe: every claim it was asked about stays UNSUPPORTED below
            else:
                refs = [v["claim_ref"] for v in crit["claims"]]
                for v in crit["claims"]:
                    r = v["claim_ref"]
                    if r in asked and r not in verdicts and refs.count(r) == 1:
                        verdicts[r] = {"support": v["support"], "reason": v["reason"], "check": "ENTAILMENT"}
                seen = set()
                for x in crit["contradictions"]:
                    pair = frozenset((x["claim_a_ref"], x["claim_b_ref"]))
                    if len(pair) == 2 and pair <= known and pair not in seen:
                        seen.add(pair)
                        contradictions.append(x)
                gaps = crit["gaps"]
        for r in asked:
            verdicts.setdefault(r, {"support": "UNSUPPORTED", "check": "ENTAILMENT",
                                    "reason": "Not verified." if llm_ok else "The verifier's answer was unusable."})
        covered = {c.get("hypothesis_id") for c in drafts
                   if c["type"] == "EVIDENCE" and verdicts[c["ref"]]["support"] in OK_SUPPORT}
        gaps = [g for g in gaps if g["hypothesis_id"] in hyp_ids and g["hypothesis_id"] not in covered]
        crit = {"claims": verdicts, "contradictions": contradictions, "gaps": gaps,
                "unresolved": unresolved, "verifier_ok": llm_ok}
        return {"critique": crit, "replan": plan_replan(state, crit, d)}

    def summary(o):
        n = _counts(o["critique"])
        text = (f"Verified {len(o['critique']['claims'])} claims: {n['supported']} supported, {n['partial']} partial, "
                f"{n['unsupported']} unsupported, {n['contradicted']} contradicted.")
        if not o["critique"].get("verifier_ok", True):
            text += " The verifier's answer was unusable, so unchecked claims count as unsupported."
        r = o.get("replan") or {}
        if r.get("queries"):
            text += f" One extra research round for {len(o['critique']['gaps'])} gap(s)."
        elif r.get("skipped"):
            text += " No extra research round: " + _NO_REPLAN[r["skipped"]] + "."
        return text

    out = await step(d, "critic", key, run, summary)
    n = _counts(out["critique"])
    await d.emit("critic.summary", "critic", {**n, "gaps": len(out["critique"]["gaps"]),
                                              "unresolved_citations": out["critique"]["unresolved"]}, f"{key}:summary")
    await d.emit_budget(key)
    r = out.get("replan") or {}
    return {"critique": out["critique"], "want_replan": bool(r.get("queries")),
            "extra_queries": r.get("queries") or []}


_NO_REPLAN = {"ALREADY_USED": "the one extra round was already used", "NO_NEW_QUERIES": "every suggested search was already run",
              "BUDGET": "not enough budget left"}


def plan_replan(state: ResearchState, crit: dict, d: Deps) -> dict:
    """AI-11: decided inside the Critic's step, so a resumed run makes the same decision. At most one
    extra round per run; only with at least one search not already run (compared case- and
    space-insensitively); only if the whole round fits the remaining calls and tokens."""
    if not crit["gaps"]:
        return {"queries": [], "skipped": None}
    if state.get("replans_used", 0) >= 1:
        return {"queries": [], "skipped": "ALREADY_USED"}
    seen = {normalize(q) for q in (state.get("searched") or []) + list(state["plan"].get("evidence_queries") or [])}
    queries = []
    for g in crit["gaps"]:
        q = " ".join((g.get("suggested_query") or g["missing"]).split())[:300]
        if q and normalize(q) not in seen:
            seen.add(normalize(q))
            queries.append(q)
    queries = queries[:MAX_EXTRA_QUERIES]
    if not queries:
        return {"queries": [], "skipped": "NO_NEW_QUERIES"}
    b = d.llm_ctx.budget
    if b.max_calls - b.used_calls < REPLAN_CALLS or b.max_tokens - b.used_tokens < REPLAN_TOKENS:
        return {"queries": [], "skipped": "BUDGET"}
    return {"queries": queries, "skipped": None}


def _counts(crit: dict) -> dict:
    vals = [v["support"] for v in crit["claims"].values()]
    return {k.lower(): vals.count(k) for k in ("SUPPORTED", "PARTIAL", "UNSUPPORTED", "CONTRADICTED")}


def after_critic(state: ResearchState) -> str:
    return "replan" if state.get("want_replan") else "synthesizer"


async def replan(state: ResearchState, runtime: Runtime[Deps]) -> dict:
    """Function, not LLM: the queries were chosen in the Critic's step (plan_replan). Runs at most once."""
    d = runtime.context
    qs = state["extra_queries"]

    async def run():
        return {"extra_queries": qs}

    await step(d, "replan", "replan", run, lambda o: f"Searching {len(o['extra_queries'])} more queries for gaps.")
    await d.emit("replan.started", "replan", {"reason": f"{len(state['critique']['gaps'])} coverage gap(s) found.",
                                              "added_queries": len(qs)}, "replan.started")
    return {"extra_queries": qs, "replans_used": 1}

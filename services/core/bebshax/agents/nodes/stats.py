"""Stats (compute_stats) and the Robustness sweep (variant fan-out + compute_robustness).

SYNTHETIC claim drafts are built here deterministically from DELTA statistics, so their numbers come
straight from PanelStats (S7). Wording is a fixed template per language; labels such as SIMULATION
are added by the UI from the i18n catalog, not here.
"""
from __future__ import annotations

from langgraph.runtime import Runtime

from ...llm import Tier
from ..runtime import Deps, step
from ..state import ResearchState
from .panel import sends

TEMPLATE = {
    "en": "In this simulated panel, interest in “{b}” was {d:+.2f} points versus “{a}” on question {q} "
          "(95% interval {lo:+.2f} to {hi:+.2f}, N = {n}).",
    "bn": "এই সিমুলেটেড প্যানেলে প্রশ্ন {q}-এ “{a}”-এর তুলনায় “{b}”-তে আগ্রহ {d:+.2f} পয়েন্ট "
          "(৯৫% ব্যবধান {lo:+.2f} থেকে {hi:+.2f}, N = {n})।",
}


async def stats(state: ResearchState, runtime: Runtime[Deps]) -> dict:
    d = runtime.context
    valid = [r for r in state.get("responses", []) if r["variant"] == "BASE" and r["valid"]]

    async def run():
        if not valid:
            return {"stats_ready": False, "synthetic_claims": [], "question_ids": []}
        res = await d.tool("stats", "compute_stats", {"seed": state["seed"], "variant": "BASE"}, "stats:BASE", "c1")
        labels = {s["id"]: s["label"] for s in state["study"]["scenarios"]}
        start = len(state.get("evidence") or []) + 1
        claims = []
        for s in (x for x in res["stats"] if x["kind"] == "DELTA"):
            v = s["value"]
            text = TEMPLATE.get(state["lang"], TEMPLATE["en"]).format(
                a=labels.get(v["a"], v["a"]), b=labels.get(v["b"], v["b"]), d=v["mean"], lo=v["lo"], hi=v["hi"],
                n=s["n"], q=s["question_id"])
            claims.append({"ref": f"c{start + len(claims) + 100}", "type": "SYNTHETIC", "section": "PANEL", "text": text,
                           "citations": [{"target_kind": "PANEL_STAT", "target_id": s["stat_id"]}]})
        return {"stats_ready": True, "synthetic_claims": claims,
                "question_ids": sorted({s["question_id"] for s in res["stats"]})}

    out = await step(d, "stats", "stats:BASE", run, lambda o: (
        f"Statistics ready for {len(o['question_ids'])} question(s)." if o["stats_ready"]
        else "No valid panel responses; statistics skipped."))
    if out["stats_ready"]:
        await d.emit("stats.ready", "stats", {"question_ids": out["question_ids"]}, "stats.ready")
    return {"stats_ready": out["stats_ready"], "synthetic_claims": out["synthetic_claims"]}


ORDER = ("PARAPHRASE", "REORDER", "ALT_MODEL")  # cheapest and most informative first
RESERVE_CALLS = 3                               # critic + synthesizer + one repair must still fit
RESERVE_TOKENS = 3 * 4000


def variant_cost(state: ResearchState) -> int:
    return len(state["panel"]["persona_ids"]) * len(state["study"]["scenarios"])


def sweep_cost(state: ResearchState) -> int:
    s = state["plan"]["sensitivity"]
    return len(s["variants"]) * variant_cost(state)


def after_stats(state: ResearchState) -> str:
    return "robustness_start" if state.get("stats_ready") else "critic"


def alt_model_available(d: Deps) -> bool:
    """ALT_MODEL needs a second, different model: the reasoning tier's first route must not be the fast one."""
    try:
        fast = d.gateway.config.routes_for(d.llm_ctx.mode, Tier.FAST)[0]
        alt = d.gateway.config.routes_for(d.llm_ctx.mode, Tier.REASONING)[0]
    except LookupError:
        return False
    return (alt.provider, alt.model) != (fast.provider, fast.model)


async def robustness_start(state: ResearchState, runtime: Runtime[Deps]) -> dict:
    """Chooses which sweep variants to run (AI-09). Every variant that is not run says why:
    disabled in the plan, no second model, or not enough budget left. Variants are kept in ORDER while
    both the remaining calls and the remaining tokens (at the average tokens per call so far) cover them."""
    d = runtime.context
    s = state["plan"]["sensitivity"]
    b = d.llm_ctx.budget
    remaining = b.max_calls - b.used_calls
    if not (s["enabled"] and s["variants"]):
        await d.emit("robustness.skipped", "robustness",
                     {"reason": "DISABLED_IN_PLAN", "estimated_calls": 0, "remaining_calls": remaining}, "robustness.skipped")
        return {"robustness": [], "sweep": {"variants": [], "dropped": {}}}
    per = variant_cost(state)
    per_call_tokens = (b.used_tokens // b.used_calls) if b.used_calls else 2500
    tokens_left = b.max_tokens - b.used_tokens - RESERVE_TOKENS
    calls_left = remaining - RESERVE_CALLS
    chosen, dropped = [], {}
    for v in sorted(s["variants"], key=ORDER.index):
        if v == "ALT_MODEL" and not alt_model_available(d):
            dropped[v] = "NO_SECOND_MODEL"
        elif per > calls_left or per * per_call_tokens * (2 if v == "ALT_MODEL" else 1) > tokens_left:
            dropped[v] = "BUDGET"
        else:
            chosen.append(v)
            calls_left -= per
            tokens_left -= per * per_call_tokens * (2 if v == "ALT_MODEL" else 1)
    if not chosen:
        if any(r == "BUDGET" for r in dropped.values()):
            await d.emit("robustness.skipped", "robustness",
                         {"reason": "BUDGET", "estimated_calls": sweep_cost(state), "remaining_calls": remaining},
                         "robustness.skipped")
        else:
            await d.emit("robustness.skipped", "robustness",
                         {"reason": "DISABLED_IN_PLAN", "estimated_calls": 0, "remaining_calls": remaining},
                         "robustness.skipped")
        return {"robustness": [], "sweep": {"variants": [], "dropped": dropped}}
    await d.emit("node.started", "robustness", {"node": "robustness", "step_key": "robustness"}, "robustness:started")
    return {"robustness": None, "sweep": {"variants": chosen, "dropped": dropped}}


def dispatch_sweep(state: ResearchState):
    if state.get("robustness") == []:
        return "critic"
    out = []
    for v in state["sweep"]["variants"]:
        out.extend(sends(state, v))
    return out or "robustness_done"


async def robustness_done(state: ResearchState, runtime: Runtime[Deps]) -> dict:
    d = runtime.context
    variants = state["sweep"]["variants"]
    dropped = state["sweep"]["dropped"]

    async def run():
        for i, v in enumerate(variants):
            await d.tool("robustness", "compute_stats", {"seed": state["seed"], "variant": v}, "robustness", f"v{i}")
        res = await d.tool("robustness", "compute_robustness", {"seed": state["seed"], "variants": variants},
                           "robustness", "r1")
        return {"verdicts": res["verdicts"]}

    out = await step(d, "robustness", "robustness", run, lambda o: _verdict_summary(o["verdicts"]), events=False)
    counts = {k: sum(v["verdict"] == k for v in out["verdicts"]) for k in ("STABLE", "FRAGILE", "INCONCLUSIVE")}
    await d.emit("robustness.ready", "robustness",
                 {"question_ids": sorted({v["question_id"] for v in out["verdicts"]}), "verdict_counts": counts},
                 "robustness.ready")
    note = ("; not run: " + ", ".join(f"{v.lower()} ({_WHY[r]})" for v, r in dropped.items())) if dropped else ""
    await d.emit("node.completed", "robustness", {"node": "robustness", "step_key": "robustness",
                                                  "summary": _verdict_summary(out["verdicts"])[:-1] + f" (checked: "
                                                  + ", ".join(v.lower() for v in variants) + f"{note})."},
                 "robustness:completed")
    await d.emit_budget("robustness")
    return {"robustness": out["verdicts"]}


_WHY = {"BUDGET": "not enough budget", "NO_SECOND_MODEL": "no second model configured"}


def _verdict_summary(vs: list[dict]) -> str:
    c = {k: sum(v["verdict"] == k for v in vs) for k in ("STABLE", "FRAGILE", "INCONCLUSIVE")}
    return f"{c['STABLE']} stable, {c['FRAGILE']} fragile, {c['INCONCLUSIVE']} inconclusive finding(s)."

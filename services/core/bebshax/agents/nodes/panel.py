"""SelectPanel (function -> select_personas) and the Persona Respondent fan-out (LLM, fast tier).

One model call per persona x scenario x variant, each in a fresh context that contains only that
persona's card (S2). Each call is its own step_key, and the response is stored in the DataStore,
not only in graph state (AI-01: graph state is recovered per superstep only). A response that fails
the answer rules after one repair is stored as invalid and counted, never padded (E3).

AI-06 additions:
- Selected cards are re-checked here (BR-8 adult ages, region label present, no duplicates), so a
  bad selector result can never reach a prompt. Too few good cards -> the panel abstains.
- Each call gets its own seed derived from (run seed, persona, scenario, variant): reproducible,
  but no two personas share one random stream.
- Answer rules include a fidelity check: no stated age that contradicts the card, no "as an AI".
- A panel with zero valid responses ends the run FAILED_INSUFFICIENT_DATA (BR-6, E3), never padded.
- Concurrency: LangGraph's max_concurrency bounds the fan-out (runner.py) and the gateway bounds
  calls in flight and requests per minute per provider (BEBSHAX_<PROVIDER>_MAX_CONCURRENT / _RPM).
"""
from __future__ import annotations

from dataclasses import replace

from langgraph.runtime import Runtime
from langgraph.types import Command, Send

import zlib

from ...llm import InvalidOutput, Tier
from ..ports import InsufficientData
from ..runtime import Deps, step
from ..state import ResearchState
from ..validation import answer_errors, fidelity_errors, schema
from ._llm import request

PROGRESS_EVERY = 12
PERSONA_TIMEOUT_S = 45.0
ADULT_AGES = (18, 95)  # BR-8


def card_problems(card: dict) -> list[str]:
    out = []
    if not (card.get("region_label") or "").strip():
        out.append("no region label")
    age = (card.get("fields", {}).get("age") or {}).get("value")
    if age is not None and not (isinstance(age, int) and ADULT_AGES[0] <= age <= ADULT_AGES[1]):
        out.append(f"age {age!r} outside {ADULT_AGES[0]}-{ADULT_AGES[1]}")
    return out


def call_seed(seed: int, pid: str, scn: str, variant: str) -> int:
    return zlib.crc32(f"{seed}|{pid}|{scn}|{variant}".encode()) & 0x7FFFFFFF


async def select_panel(state: ResearchState, runtime: Runtime[Deps]) -> dict:
    d = runtime.context
    spec = state["plan"]["panel_spec"]

    async def run():
        res = await d.tool("select_panel", "select_personas",
                           {"size": spec["size"], "min_personas": spec["min_personas"], "facets": spec["facets"],
                            "query_text": spec.get("query_text", ""), "seed": state["seed"]}, "select_panel", "p1")
        if res["status"] == "ABSTAINED":
            return {"panel": {"status": "ABSTAINED", "persona_ids": [], "cards": {},
                              "abstain_reason": res.get("abstain_reason", "")}}
        cards, rejected = {}, 0
        for p in res["personas"]:
            card = p["card"]
            if card["persona_id"] in cards or card_problems(card):
                rejected += 1
                continue
            cards[card["persona_id"]] = card
        if len(cards) < spec["min_personas"]:
            return {"panel": {"status": "ABSTAINED", "persona_ids": [], "cards": {}, "rejected": rejected,
                              "abstain_reason": f"Only {len(cards)} usable personas; the plan needs {spec['min_personas']}."}}
        return {"panel": {"status": "SELECTED", "persona_ids": list(cards), "cards": cards, "rejected": rejected}}

    out = await step(d, "select_panel", "select_panel", run, lambda o: (
        (f"Panel of {len(o['panel']['persona_ids'])} personas selected"
         + (f"; {o['panel']['rejected']} card(s) rejected." if o["panel"].get("rejected") else "."))
        if o["panel"]["status"] == "SELECTED" else "No panel: not enough matching personas."))
    if out["panel"]["status"] == "SELECTED":
        await d.emit("node.started", "panel_fanout", {"node": "panel_fanout", "step_key": "panel:BASE"},
                     "panel:BASE:started")
    return out


def questions_for(plan: dict, variant: str) -> list[dict]:
    """The questions as one persona sees them under a variant (S4)."""
    out = []
    for q in plan["questions"]:
        shown = {"id": q["id"], "kind": q["kind"], "text": q["paraphrase"] if variant == "PARAPHRASE" else q["text"]}
        if "options" in q:
            shown["options"] = list(reversed(q["options"])) if variant == "REORDER" else list(q["options"])
        out.append(shown)
    return out


def sends(state: ResearchState, variant: str) -> list[Send]:
    panel = state["panel"]
    return [Send("respond", {
        "variant": variant, "persona": panel["cards"][pid], "scenario": s, "lang": state["lang"], "seed": state["seed"],
        "questions": questions_for(state["plan"], variant), "total": len(panel["persona_ids"]) * len(state["study"]["scenarios"]),
    }) for pid in panel["persona_ids"] for s in state["study"]["scenarios"]]


def dispatch_base(state: ResearchState):
    if state["panel"]["status"] != "SELECTED":
        return "panel_done"
    return sends(state, "BASE")


async def respond(task: dict, runtime: Runtime[Deps]) -> Command:
    d = runtime.context
    pid, scn, variant = task["persona"]["persona_id"], task["scenario"]["id"], task["variant"]
    key = f"panel:{variant}:{pid}:{scn}"

    async def run():
        inputs = {"lang": task["lang"], "persona": task["persona"],
                  "scenario": {"label": task["scenario"]["label"], "description": task["scenario"]["description"]},
                  "questions": task["questions"]}
        # ALT_MODEL (S4c): the same questions answered by the other model tier, to see whether a finding
        # is an artefact of one model.
        tier = Tier.REASONING if variant == "ALT_MODEL" else Tier.FAST
        req = request("persona_respondent", tier, inputs, schema=schema("panel_response"), step_key=key,
                      temperature=0.9, seed=call_seed(task["seed"], pid, scn, variant), max_output_tokens=1024)
        req = replace(req, timeout_s=PERSONA_TIMEOUT_S)
        answers, valid = None, False
        for attempt in range(2):  # one repair on rule violations (schema repairs happen in the gateway)
            try:
                answers = (await d.gateway.generate(req, d.llm_ctx)).data["answers"]
            except InvalidOutput:
                break
            problems = answer_errors(answers, task["questions"]) + fidelity_errors(answers, task["persona"])
            if not problems:
                valid = True
                break
            req = _with_feedback(req, problems)
        rec = {"persona_id": pid, "scenario_id": scn, "variant": variant, "valid": valid, "answers": answers or []}
        await d.data.save_response(d.run_id, rec)
        return {"persona_id": pid, "scenario_id": scn, "variant": variant, "valid": valid}

    ref = await step(d, "panel_fanout", key, run, events=False)
    rows = await d.data.responses(d.run_id, variant)
    done, invalid = len(rows), sum(not r["valid"] for r in rows)
    if done % PROGRESS_EVERY == 0 or done == task["total"]:
        await d.emit("panel.progress", "robustness" if variant != "BASE" else "panel_fanout",
                     {"completed": done, "total": task["total"], "invalid": invalid, "variant": variant},
                     f"progress:{variant}:{done}")
    return Command(update={"responses": [ref]}, goto="panel_done" if variant == "BASE" else "robustness_done")


def _with_feedback(req, problems: list[str]):
    note = {"role": "user", "content": "Your answers broke these rules: " + "; ".join(problems)[:600]
            + ". Answer again following the question kinds exactly."}
    return replace(req, messages=req.messages + (note,))


async def panel_done(state: ResearchState, runtime: Runtime[Deps]) -> dict:
    d = runtime.context
    base = [r for r in state.get("responses", []) if r["variant"] == "BASE"]
    if state["panel"]["status"] == "SELECTED":
        invalid = sum(not r["valid"] for r in base)
        if base and invalid == len(base):  # BR-6 / E3: a panel with zero valid responses ends the run
            await d.emit("node.failed", "panel_fanout", {
                "node": "panel_fanout", "step_key": "panel:BASE", "error_code": "INSUFFICIENT_DATA",
                "summary": f"All {invalid} panel responses were invalid; nothing was replaced or padded."},
                "panel:BASE:failed")
            raise InsufficientData("the panel produced zero valid responses (BR-6)")
        await d.emit("node.completed", "panel_fanout", {
            "node": "panel_fanout", "step_key": "panel:BASE",
            "summary": f"{len(base)} responses collected; {invalid} invalid response(s) counted, not replaced."},
            "panel:BASE:completed")
        await d.emit_budget("panel:BASE")
    return {}

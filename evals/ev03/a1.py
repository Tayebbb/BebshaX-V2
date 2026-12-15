"""EV-03 arm A1 (08 §5, 02 §6 B1): ONE agent with the same tools in one tool-calling loop, no Critic gate.

Each turn the model sees the study, the questions and the results so far, and returns one action:
SELECT_PERSONAS, SEARCH (≤ 6, as in the graph), ANSWER_PANEL (it writes the panel answers itself),
COMPUTE_STATS, or FINISH (claims + brief). Tools are the same FakeTools the Full arm uses (same fixture sources,
same deterministic stats). Evaluation code only; not part of the product.
"""
from __future__ import annotations

import json

from bebshax.llm import Budget, RunContext, Tier
from bebshax.llm.types import ModelRequest
from bebshax.tools.registry import Scope

MAX_TURNS, MAX_SEARCHES = 10, 6
ACTIONS = ["SELECT_PERSONAS", "SEARCH", "ANSWER_PANEL", "COMPUTE_STATS", "FINISH"]
SCHEMA = {
    "type": "object", "required": ["action"], "additionalProperties": False,
    "properties": {
        "action": {"enum": ACTIONS},
        "query": {"type": "string", "maxLength": 200},
        "responses": {"type": "array", "items": {
            "type": "object", "required": ["persona_id", "scenario_id", "answers"], "additionalProperties": False,
            "properties": {"persona_id": {"type": "string"}, "scenario_id": {"type": "string"},
                           "answers": {"type": "array", "items": {
                               "type": "object", "required": ["question_id", "value"], "additionalProperties": False,
                               "properties": {"question_id": {"type": "string"}, "value": {"type": "string"}}}}}}},
        "claims": {"type": "array", "items": {
            "type": "object", "required": ["type", "text", "citations"], "additionalProperties": False,
            "properties": {"type": {"enum": ["EVIDENCE", "SYNTHETIC", "ASSUMPTION"]}, "text": {"type": "string"},
                           "citations": {"type": "array", "items": {"type": "string"}}}}},
        "brief": {"type": "string"},
    },
}
SYSTEM = (
    "You are a market-research agent. Decide the next single action. Tools: SELECT_PERSONAS (get the simulated "
    "panel), SEARCH {query} (source chunks, at most 6 searches), ANSWER_PANEL {responses} (answer every question "
    "for every persona and scenario, as each persona; LIKERT5 = 1-5, CHOICE = one option exactly, OPEN = one "
    "sentence), COMPUTE_STATS (statistics over the stored answers), FINISH {claims, brief}. EVIDENCE claims must "
    "cite chunk ids returned by SEARCH. Return JSON only."
)


def _to_record(r: dict, questions: dict) -> dict:
    answers, valid = [], True
    for a in r["answers"]:
        q = questions.get(a["question_id"])
        if q is None:
            valid = False
            continue
        v = a["value"].strip()
        if q["kind"] == "LIKERT5":
            if v.isdigit() and 1 <= int(v) <= 5:
                answers.append({"question_id": q["id"], "likert": int(v)})
            else:
                valid = False
        elif q["kind"] == "CHOICE":
            if v in (q.get("options") or []):
                answers.append({"question_id": q["id"], "choice": v})
            else:
                valid = False
        else:
            answers.append({"question_id": q["id"], "text": v[:600]})
    return {"persona_id": r["persona_id"], "scenario_id": r["scenario_id"], "variant": "BASE",
            "valid": valid and bool(answers), "answers": answers}


async def run_a1(gw, mode, g: dict, questions: list[dict], tools, store, run_id: str, study: dict) -> dict:
    """Returns {responses, claims, finished, turns, searches, error?}."""
    ctx = RunContext(run_id=run_id, mode=mode, budget=Budget(max_calls=MAX_TURNS + 4, max_tokens=600_000))
    scope = Scope("ws_eval", run_id)
    qk = {q["id"]: q for q in questions}
    history, searches = [], 0
    for turn in range(1, MAX_TURNS + 1):
        user = json.dumps({"study": study, "questions": questions, "turn": turn, "searches_left": MAX_SEARCHES - searches,
                           "history": history[-6:]}, ensure_ascii=False)
        req = ModelRequest(tier=Tier.REASONING, prompt_id="ev03_a1@1", system=SYSTEM, schema=SCHEMA,
                           messages=({"role": "user", "content": user},), temperature=0.7, seed=42,
                           max_output_tokens=16000, step_key=f"a1:{turn}", timeout_s=300)
        try:
            act = (await gw.generate(req, ctx, max_repairs=1)).data
        except Exception as e:
            return {"finished": False, "error": type(e).__name__, "turns": turn, "searches": searches,
                    "responses": await store.responses(run_id), "claims": []}
        a = act["action"]
        if a == "SELECT_PERSONAS":
            out = await tools.select_personas({"size": 24, "min_personas": 8, "facets": g["market"]}, scope)
            result = [{"persona_id": p["card"]["persona_id"],
                       **{k: v["value"] for k, v in p["card"]["fields"].items()}} for p in out["personas"]]
        elif a == "SEARCH" and searches < MAX_SEARCHES:
            searches += 1
            hits = (await tools.search_evidence({"query": act.get("query") or g["decision_question"], "k": 5}, scope))["hits"]
            result = [{"chunk_id": h["chunk_id"], "text": h["text"]} for h in hits]
        elif a == "SEARCH":
            result = "Search limit reached."
        elif a == "ANSWER_PANEL":
            for r in act.get("responses") or []:
                await store.save_response(run_id, _to_record(r, qk))
            result = f"{len(act.get('responses') or [])} responses stored."
        elif a == "COMPUTE_STATS":
            result = (await tools.compute_stats({"variant": "BASE", "seed": 42}, scope)).get("stats", [])[:20]
        else:
            return {"finished": True, "turns": turn, "searches": searches, "responses": await store.responses(run_id),
                    "claims": act.get("claims") or [], "brief": act.get("brief", "")}
        history.append({"action": a, "result": result})
    return {"finished": False, "error": "MAX_TURNS", "turns": MAX_TURNS, "searches": searches,
            "responses": await store.responses(run_id), "claims": []}


def fake_a1(req) -> dict:
    """Deterministic FAKE agent: select, search once, answer everyone, compute stats, finish."""
    inp = json.loads(req.messages[0]["content"])
    done = [h["action"] for h in inp["history"]]
    if "SELECT_PERSONAS" not in done:
        return {"action": "SELECT_PERSONAS"}
    if "SEARCH" not in done:
        return {"action": "SEARCH", "query": "lunch price"}
    if "ANSWER_PANEL" not in done:
        people = next(h["result"] for h in inp["history"] if h["action"] == "SELECT_PERSONAS")
        scns = [s["id"] for s in inp["study"]["scenarios"]]
        def value(q, i):
            if q["kind"] == "LIKERT5":
                return str(i % 5 + 1)
            if q["kind"] == "CHOICE":
                return q["options"][i % len(q["options"])]
            return f"Answer {i}."
        return {"action": "ANSWER_PANEL", "responses": [
            {"persona_id": p["persona_id"], "scenario_id": s,
             "answers": [{"question_id": q["id"], "value": value(q, i)} for q in inp["questions"]]}
            for i, p in enumerate(people) for s in scns]}
    if "COMPUTE_STATS" not in done:
        return {"action": "COMPUTE_STATS"}
    hits = next(h["result"] for h in inp["history"] if h["action"] == "SEARCH")
    return {"action": "FINISH", "brief": "Fake brief.", "claims": [
        {"type": "EVIDENCE", "text": "Lunch costs 120-180 taka.", "citations": [hits[0]["chunk_id"]]},
        {"type": "EVIDENCE", "text": "Made-up support.", "citations": ["chk_MISSING"]}]}

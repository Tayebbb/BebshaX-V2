"""EV-03 architecture ablation (08 §5): B0 single prompt vs the Full graph workflow, automated metrics only.

    python evals/ev03/run_ev03.py --mode LIVE [--only G1,G2]

Same 8 English golden studies (G1–G8), same fixture sources (FakeTools corpus), same configured LIVE models.
For each study the Full workflow runs first; B0 then receives the same study, the same source chunks and the
Full run's approved questions, in ONE reasoning-tier call that must return the panel answers, the claims with
citations and a brief. Measured here: run success, citation structural validity, panel diversity (normalised
entropy of closed answers), wall-clock, calls and tokens, with paired bootstrap CIs over studies.
NOT measured here: the fabricated-claim rate (human audit, 08 §5) — it stays pending. A1 and Full−Critic arms
are not run.
"""
from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import math
import random
import subprocess
import sys
from collections import Counter
from pathlib import Path
from statistics import mean
from time import perf_counter

from langgraph.checkpoint.memory import InMemorySaver

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "services" / "core"))
sys.path.insert(0, str(REPO / "evals" / "ai04"))
sys.path.insert(0, str(REPO / "evals" / "ev03"))

from run_ai04 import GOLDEN, STUDY_KEYS, gateway_for  # noqa: E402

from bebshax.agents.ports import FakePublishGate, MemoryStore  # noqa: E402
from bebshax.agents.runner import ResearchRunner  # noqa: E402
from bebshax.agents.runtime import Deps  # noqa: E402
from bebshax.llm import Budget, Mode, RunContext, Tier  # noqa: E402
from bebshax.llm.types import ModelRequest  # noqa: E402
from bebshax.tools.fakes import DEFAULT_CORPUS, FakeTools  # noqa: E402

STUDIES = [f"G{i}" for i in range(1, 9)]
PANEL = 24
CHUNK_IDS = {c["chunk_id"] for c in DEFAULT_CORPUS}

B0_SCHEMA = {
    "type": "object", "required": ["responses", "claims", "brief"], "additionalProperties": False,
    "properties": {
        "responses": {"type": "array", "items": {
            "type": "object", "required": ["persona", "scenario_id", "answers"], "additionalProperties": False,
            "properties": {"persona": {"type": "integer"}, "scenario_id": {"type": "string"},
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

B0_SYSTEM = (
    "Act as {n} customers matching this persona profile: {profile}. For EACH customer and EACH scenario, answer "
    "every question (LIKERT5: a number 1-5; CHOICE: one option exactly as written; OPEN: one short sentence). "
    "Then write a brief for the founder with claims. Mark each claim EVIDENCE (must cite source chunk ids from the "
    "sources below), SYNTHETIC (from the simulated answers) or ASSUMPTION. Cite only chunk ids that appear below. "
    "Return JSON only."
)


def entropy(values: list, k: int) -> float | None:
    if len(values) < 2 or k < 2:
        return None
    n = len(values)
    h = -sum(c / n * math.log(c / n) for c in Counter(values).values())
    return h / math.log(k)


def diversity(questions: list[dict], answers: list[tuple[str, str, object]]) -> float | None:
    """Mean normalised entropy over closed questions × scenarios. answers = (scenario, question_id, value)."""
    out = []
    for q in questions:
        if q["kind"] == "OPEN":
            continue
        k = 5 if q["kind"] == "LIKERT5" else len(q.get("options") or [])
        for scn in sorted({a[0] for a in answers}):
            vals = [str(a[2]) for a in answers if a[0] == scn and a[1] == q["id"]]
            e = entropy(vals, k)
            if e is not None:
                out.append(e)
    return round(mean(out), 4) if out else None


def cite_validity(claims: list[dict]) -> float | None:
    ev = [c for c in claims if c["type"] == "EVIDENCE"]
    if not ev:
        return None
    return round(sum(bool(c["cites"]) and set(c["cites"]) <= CHUNK_IDS for c in ev) / len(ev), 4)


def usage(gw, run_id: str) -> dict:
    rs = [r for r in gw.recorder.records if r.run_id == run_id and not r.cache_hit]
    return {"calls": len(rs), "tokens": sum(r.tokens_in + r.tokens_out for r in rs)}


async def full_arm(gw, mode: Mode, g: dict, *, no_critic: bool = False) -> dict:
    run_id = f"run_{'N' if no_critic else 'F'}{g['id'].replace('-', '')}"
    store = MemoryStore()
    store.register_run(run_id, mode.value)
    tools = FakeTools(store)
    ctx = RunContext(run_id=run_id, mode=mode, budget=Budget(max_calls=400, max_tokens=2_000_000))
    deps = Deps(run_id=run_id, workspace_id="ws_eval", gateway=gw, llm_ctx=ctx, tools=tools.registry(),
                store=store, data=store, gate=FakePublishGate(), ablation_no_critic=no_critic)
    runner = ResearchRunner(deps, InMemorySaver())
    t = perf_counter()
    out = await runner.start({"mode": mode.value, "seed": 42, "lang": g["lang"], "persona_pack": "bn_in_proxy",
                              "study": {k: g[k] for k in STUDY_KEYS}})
    if out.status == "AWAITING_APPROVAL":
        out = await runner.approve()
    row = {"arm": "Full-Critic" if no_critic else "Full", "status": out.status, "success": out.status == "PUBLISHED", "degraded": ctx.degraded,
           "elapsed_s": round(perf_counter() - t, 1), **usage(gw, run_id)}
    state = (await runner.app.aget_state(runner.config)).values
    questions = (state.get("plan") or {}).get("questions") or []
    resp = [r for r in await store.responses(run_id, "BASE") if r["valid"]]
    answers = [(r["scenario_id"], a["question_id"], a.get("likert", a.get("choice"))) for r in resp for a in r["answers"]]
    claims = [{"type": c["type"], "cites": [x["target_id"] for x in c["citations"] if x["target_kind"] == "CHUNK"]}
              for c in await store.claims(run_id)] if row["success"] else []
    row.update({"diversity": diversity(questions, answers), "citation_validity": cite_validity(claims),
                "claims": len(claims), "valid_responses": len(resp),
                "completeness": round(len(resp) / (PANEL * len(g["scenarios"])), 4)})
    return row, questions


async def b0_arm(gw, mode: Mode, g: dict, questions: list[dict]) -> dict:
    run_id = f"run_Z{g['id']}"
    ctx = RunContext(run_id=run_id, mode=mode, budget=Budget(max_calls=4, max_tokens=200_000))
    profile = f"{g['market']['region']} (proxy panel), age {g['market']['age_min']}-{g['market']['age_max']}"
    user = json.dumps({"study": {k: g[k] for k in STUDY_KEYS}, "questions": questions,
                       "sources": [{"chunk_id": c["chunk_id"], "title": c["source_title"], "text": c["text"]}
                                   for c in DEFAULT_CORPUS]}, ensure_ascii=False)
    req = ModelRequest(tier=Tier.REASONING, prompt_id="ev03_b0@1", system=B0_SYSTEM.format(n=PANEL, profile=profile),
                       messages=({"role": "user", "content": user},), schema=B0_SCHEMA, temperature=0.7, seed=42,
                       max_output_tokens=16000, step_key="b0", timeout_s=300)
    t = perf_counter()
    try:
        data = (await gw.generate(req, ctx, max_repairs=1)).data
    except Exception as e:  # one prompt, one chance: a failure is a failed run
        return {"arm": "B0", "success": False, "error": type(e).__name__, "elapsed_s": round(perf_counter() - t, 1),
                **usage(gw, run_id), "diversity": None, "citation_validity": None}
    qk = {q["id"]: q for q in questions}
    answers = []
    for r in data["responses"]:
        for a in r["answers"]:
            q = qk.get(a["question_id"])
            if q and q["kind"] != "OPEN":
                answers.append((r["scenario_id"], a["question_id"], a["value"].strip()))
    claims = [{"type": c["type"], "cites": c["citations"]} for c in data["claims"]]
    return {"arm": "B0", "success": bool(data["responses"]) and bool(data["claims"]),
            "elapsed_s": round(perf_counter() - t, 1), **usage(gw, run_id),
            "diversity": diversity(questions, answers), "citation_validity": cite_validity(claims),
            "claims": len(claims), "valid_responses": len(data["responses"]),
            "personas_returned": len({r["persona"] for r in data["responses"]}),
            "completeness": round(min(1.0, len({(r["persona"], r["scenario_id"]) for r in data["responses"]})
                                      / (PANEL * len(g["scenarios"]))), 4)}


async def a1_arm(gw, mode: Mode, g: dict, questions: list[dict]) -> dict:
    from a1 import run_a1
    run_id = f"run_A{g['id'].replace('-', '')}"
    store = MemoryStore()
    store.register_run(run_id, mode.value)
    tools = FakeTools(store)
    t = perf_counter()
    out = await run_a1(gw, mode, g, questions, tools, store, run_id, {k: g[k] for k in STUDY_KEYS})
    resp = [r for r in out["responses"] if r["valid"]]
    answers = [(r["scenario_id"], a["question_id"], a.get("likert", a.get("choice"))) for r in resp for a in r["answers"]]
    claims = [{"type": c["type"], "cites": c["citations"]} for c in out["claims"]]
    return {"arm": "A1", "success": out["finished"] and bool(resp) and bool(claims), "error": out.get("error"),
            "turns": out["turns"], "searches": out["searches"], "elapsed_s": round(perf_counter() - t, 1),
            **usage(gw, run_id), "diversity": diversity(questions, answers), "citation_validity": cite_validity(claims),
            "claims": len(claims), "valid_responses": len(resp),
            "completeness": round(min(1.0, len({(r["persona_id"], r["scenario_id"]) for r in resp})
                                      / (PANEL * len(g["scenarios"]))), 4)}


def fake_gateway():
    """FAKE mode: the usual FakeLLM roles plus deterministic stand-ins for the B0 and A1 prompts."""
    from a1 import fake_a1

    from bebshax.agents.fake_llm import FakeLLM
    from bebshax.llm import Gateway, GatewayConfig, Route
    llm = FakeLLM()
    provider = llm.provider()

    def fake_b0(req):
        inp = json.loads(req.messages[0]["content"])
        qs, scns = inp["questions"], [s["id"] for s in inp["study"]["scenarios"]]
        def value(q, i):
            return str(i % 5 + 1) if q["kind"] == "LIKERT5" else (q["options"][i % len(q["options"])]
                                                                  if q["kind"] == "CHOICE" else f"Answer {i}.")
        return {"brief": "Fake brief.", "claims": [{"type": "EVIDENCE", "text": "Lunch costs 120-180 taka.",
                                                     "citations": [inp["sources"][0]["chunk_id"]]}],
                "responses": [{"persona": i + 1, "scenario_id": s, "answers": [{"question_id": q["id"], "value": value(q, i)}
                                                                               for q in qs]}
                              for i in range(PANEL) for s in scns[:1]]}
    provider.responses.update({"ev03_a1": fake_a1, "ev03_b0": fake_b0})
    cfg = GatewayConfig()
    for t in Tier:
        cfg.routes[(Mode.FAKE, t)] = [Route("fake", f"fake-{t.value}")]
    return Gateway(config=cfg, providers={"fake": provider})


def paired(rows: list[dict], key: str, a: str = "Full", b: str = "B0") -> dict:
    d = [r[a][key] - r[b][key] for r in rows
         if a in r and b in r and r[a].get(key) is not None and r[b].get(key) is not None]
    if not d:
        return {"n": 0}
    rng = random.Random(7)
    boots = sorted(mean(rng.choice(d) for _ in d) for _ in range(2000))
    lo, hi = boots[50], boots[1949]
    return {"n": len(d), "delta": f"{a} - {b}", "value": round(mean(d), 4), "ci95": [round(lo, 4), round(hi, 4)],
            "ci_excludes_0": lo > 0 or hi < 0}


async def main_async(mode: Mode, only: list[str], arms: list[str]) -> dict:
    gw = fake_gateway() if mode is Mode.FAKE else gateway_for(mode)
    rows = []
    for sid in only:
        g = json.loads((GOLDEN / "studies" / f"{sid}.json").read_text(encoding="utf-8"))
        full, questions = await full_arm(gw, mode, g)      # always run: it supplies the approved questions
        row = {"id": sid, "Full": full}
        if "B0" in arms:
            row["B0"] = await b0_arm(gw, mode, g, questions)
        if "A1" in arms:
            row["A1"] = await a1_arm(gw, mode, g, questions)
        if "Full-Critic" in arms:
            row["Full-Critic"], _ = await full_arm(gw, mode, g, no_critic=True)
        rows.append(row)
        print(sid, json.dumps(row), flush=True)
    keys = ("success", "completeness", "citation_validity", "diversity", "elapsed_s", "calls", "tokens")
    for r in rows:
        for arm in [a for a in ("Full", *arms) if a in r]:
            r[arm]["success"] = float(bool(r[arm]["success"]))
    others = [a for a in arms if a != "Full"]
    return {"arms": ["Full", *others], "rows": rows,
            "paired": {f"Full vs {o}": {k: paired(rows, k, "Full", o) for k in keys} for o in others}}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["FAKE", "LIVE"], default="LIVE")
    ap.add_argument("--only", default=",".join(STUDIES))
    ap.add_argument("--arms", default="B0", help="comparison arms besides Full: B0,A1,Full-Critic")
    a = ap.parse_args()
    mode = Mode(a.mode)
    arms = [x for x in a.arms.split(",") if x]
    res = asyncio.run(main_async(mode, a.only.split(","), arms))
    sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=REPO).stdout.strip()
    out = REPO / "evals" / "reports" / f"{dt.date.today()}-{sha}-ev03-{'-'.join(arms)}-{mode.value}.json"
    out.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(res["paired"], indent=2))
    print("wrote", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

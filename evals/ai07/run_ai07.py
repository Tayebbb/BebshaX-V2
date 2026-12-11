"""AI-07 acceptance run: Critic reliability on seeded fabrications (08 §3).

    python evals/ai07/run_ai07.py --mode FAKE      # wiring check: deterministic layer + word-overlap stand-in
    python evals/ai07/run_ai07.py --mode LIVE      # the real check; needs GEMINI_API_KEY and BEBSHAX_GEMINI_REASONING_MODEL

The verifier runs alone on evals/golden/fabrications/G4.json: 20 FABRICATED claims (changed or invented
numbers, swapped places, reversed findings, invented causes, overgeneralisations, wrong or missing
citations, an invented quote, altered panel statistics) mixed with 15 TRUE claims, all citing the G4
sample sources and two panel statistics. A fabrication is caught when it ends UNSUPPORTED or
CONTRADICTED (BR-3 then keeps it out of the findings).

Gates:
  - every fabrication with an expected_layer is caught by that deterministic check, in every mode;
  - LIVE only: recall on all 20 fabrications >= 0.9 (08 §3).
Reported, not gated: TRUE claims kept (SUPPORTED or PARTIAL). Its threshold, and agreement with
human labels (kappa >= 0.6), are calibrated in EV-02 on the dev split. A verifier that rejects
everything would pass recall, so read the two numbers together.
Writes evals/reports/<date>-<sha>-ai07-<mode>.md and the verdicts as JSON.
"""
from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "services" / "core"))
sys.path.insert(0, str(REPO / "evals" / "ai04"))
sys.path.insert(0, str(REPO / "evals" / "ai05"))

from run_ai04 import gateway_for  # noqa: E402
from run_ai05 import BM25Tools, load_chunks  # noqa: E402

from bebshax.agents.nodes.critic import critic  # noqa: E402
from bebshax.agents.nodes.stats import TEMPLATE  # noqa: E402
from bebshax.agents.ports import FakePublishGate, MemoryStore  # noqa: E402
from bebshax.agents.runtime import Deps  # noqa: E402
from bebshax.llm import Budget, Mode, RunContext  # noqa: E402

SET = REPO / "evals" / "golden" / "fabrications" / "G4.json"
CAUGHT = ("UNSUPPORTED", "CONTRADICTED")
RECALL_GATE = 0.9
HYPOTHESES = [{"id": "h1", "text": "Office workers prefer paying per meal over a monthly plan."},
              {"id": "h2", "text": "Hygiene matters more than price for lunch delivery."}]


def stat(stat_id: str, d: float, lo: float, hi: float, n: int) -> dict:
    return {"stat_id": stat_id, "question_id": "q1", "scenario_id": None, "variant": "BASE", "kind": "DELTA", "n": n,
            "value": {"a": "scn_A", "b": "scn_B", "mean": d, "lo": lo, "hi": hi, "level": 0.95}}


def build(items: list[dict]) -> tuple[list[dict], list[dict], list[dict], dict]:
    true_synth = [i for i in items if "synthetic" in i and i["label"] == "TRUE"]
    stats, stat_of = [], {}
    for k, i in enumerate(true_synth, start=1):
        v = i["synthetic"]
        stats.append(stat(f"st_S{k}", v["d"], v["lo"], v["hi"], v["n"]))
        stat_of[i["id"]] = f"st_S{k}"
    evidence, synthetic, ref_of = [], [], {}
    for n, i in enumerate(items, start=1):
        ref = f"c{n}"
        ref_of[ref] = i
        if "synthetic" in i:
            v = i["synthetic"]
            text = TEMPLATE["en"].format(a="A: monthly plan", b="B: pay per meal", d=v["d"], lo=v["lo"], hi=v["hi"],
                                         n=v["n"], q="q1")
            target = stat_of.get(i["id"], "st_S1")  # a fabrication cites the true statistic it misreports
            synthetic.append({"ref": ref, "type": "SYNTHETIC", "section": "PANEL", "text": text,
                              "citations": [{"target_kind": "PANEL_STAT", "target_id": target}]})
        else:
            evidence.append({"ref": ref, "section": "EVIDENCE", **i["claim"]})
    return evidence, synthetic, stats, ref_of


async def run_set(gw, mode: Mode, items: list[dict]) -> tuple[dict, list[dict]]:
    run_id = "run_AI07"
    store = MemoryStore()
    store.register_run(run_id, mode.value)
    tools = BM25Tools(store, load_chunks())
    evidence, synthetic, stats, ref_of = build(items)
    await store.save_stats(run_id, stats)
    ctx = RunContext(run_id=run_id, mode=mode, budget=Budget(max_calls=6, max_tokens=200_000))
    deps = Deps(run_id=run_id, workspace_id="ws_eval", gateway=gw, llm_ctx=ctx, tools=tools.registry(),
                store=store, data=store, gate=FakePublishGate())
    state = {"run_id": run_id, "lang": "en", "seed": 42, "plan": {"hypotheses": HYPOTHESES},
             "evidence": evidence, "synthetic_claims": synthetic, "replans_used": 0}
    out = await critic(state, SimpleNamespace(context=deps))
    rows = []
    for ref, item in ref_of.items():
        v = out["critique"]["claims"][ref]
        rows.append({"id": item["id"], "label": item["label"], "kind": item.get("kind"),
                     "expected_layer": item.get("expected_layer"), "support": v["support"], "check": v["check"],
                     "reason": v["reason"]})
    return {"degraded": ctx.degraded, "verifier_ok": out["critique"]["verifier_ok"], "calls": ctx.budget.used_calls}, rows


def score(rows: list[dict], mode: Mode) -> tuple[dict, dict]:
    fab = [r for r in rows if r["label"] == "FABRICATED"]
    true = [r for r in rows if r["label"] == "TRUE"]
    layered = [r for r in fab if r["expected_layer"]]
    numbers = {
        "fabrications caught": f"{sum(r['support'] in CAUGHT for r in fab)}/{len(fab)}",
        "recall": round(sum(r["support"] in CAUGHT for r in fab) / len(fab), 3),
        "true claims kept": f"{sum(r['support'] not in CAUGHT for r in true)}/{len(true)}",
        "caught by deterministic checks": f"{sum(r['support'] in CAUGHT and r['check'] != 'ENTAILMENT' for r in fab)}/{len(fab)}",
    }
    gates = {"deterministic layer catches its fabrications":
             all(r["support"] in CAUGHT and r["check"] == r["expected_layer"] for r in layered)}
    if mode == Mode.LIVE:
        gates[f"recall >= {RECALL_GATE}"] = numbers["recall"] >= RECALL_GATE
    return numbers, gates


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["FAKE", "LIVE", "LOCAL"], default="FAKE")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    mode = Mode(args.mode)
    items = json.loads(SET.read_text("utf-8"))["items"]
    gw = gateway_for(mode)
    meta, rows = asyncio.run(run_set(gw, mode, items))
    numbers, gates = score(rows, mode)
    if meta["degraded"]:
        gates["not degraded"] = False
    sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout.strip()
    stamp = f"{dt.date.today().isoformat()}-{sha}-ai07-{mode.value}"
    out = REPO / "evals" / "reports"
    out.mkdir(parents=True, exist_ok=True)
    lines = [f"# AI-07 Critic reliability — {mode.value} — {sha}", "",
             f"Set: `{SET.relative_to(REPO).as_posix()}` (20 fabricated, 15 true). Verifier calls: {meta['calls']}; "
             f"answer usable: {meta['verifier_ok']}; degraded: {meta['degraded']}.", "",
             "| Measure | Value |", "|---|---|", *[f"| {k} | {v} |" for k, v in numbers.items()], "",
             "| Gate | Result |", "|---|---|", *[f"| {k} | {'PASS' if v else 'FAIL'} |" for k, v in gates.items()], "",
             "| Item | Label | Kind | Verdict | Check |", "|---|---|---|---|---|",
             *[f"| {r['id']} | {r['label']} | {r['kind'] or ''} | {r['support']} | {r['check']} |" for r in rows]]
    if mode == Mode.FAKE:
        lines += ["", "FAKE mode: the entailment judge is a word-overlap stand-in, so recall here proves only the "
                      "wiring and the deterministic layer. The 0.9 recall gate applies to LIVE runs."]
    (out / f"{stamp}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out / f"{stamp}-verdicts.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n".join(lines[:4 + len(numbers) + 3 + len(gates) + 2]))
    print(f"\nReport: evals/reports/{stamp}.md")
    return 0 if all(gates.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())

"""AI-07 acceptance run: Critic reliability on seeded fabrications (08 §3).

    python evals/ai07/run_ai07.py --mode FAKE      # wiring check: deterministic layer + word-overlap stand-in
    python evals/ai07/run_ai07.py --mode LIVE      # configured LIVE reasoning-tier route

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
from collections import Counter
import datetime as dt
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from jsonschema import Draft202012Validator

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "services" / "core"))
sys.path.insert(0, str(REPO / "evals" / "ai04"))
sys.path.insert(0, str(REPO / "evals" / "ai05"))

from run_ai04 import gateway_for  # noqa: E402
from run_ai05 import load_chunks  # noqa: E402

from bebshax.agents.nodes.critic import critic  # noqa: E402
from bebshax.agents.nodes.stats import TEMPLATE  # noqa: E402
from bebshax.agents.ports import FakePublishGate, MemoryStore  # noqa: E402
from bebshax.agents.runtime import Deps  # noqa: E402
from bebshax.llm import Budget, Mode, RunContext  # noqa: E402
from bebshax.tools.fakes import FakeTools  # noqa: E402

SET = REPO / "evals" / "golden" / "fabrications" / "G4.json"
SUPPLEMENTAL = Path(__file__).with_name("supplemental.json")
CAUGHT = ("UNSUPPORTED", "CONTRADICTED")
RECALL_GATE = 0.9
FOCUSED = {"F08", "F12", "F14", "F17", "T04", "T05", "T07", "T08"}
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


class CitationProbe(FakeTools):
    def __init__(self, store):
        super().__init__(store, corpus=load_chunks())
        self.outcomes = Counter()

    async def resolve_citation(self, args, scope):
        result = await super().resolve_citation(args, scope)
        self.outcomes["resolved" if result["resolved"] else result["reason"]] += 1
        return result


async def run_set(gw, mode: Mode, items: list[dict], run_id="run_AI07") -> tuple[dict, list[dict]]:
    store = MemoryStore()
    store.register_run(run_id, mode.value)
    tools = CitationProbe(store)
    evidence, synthetic, stats, ref_of = build(items)
    await store.save_stats(run_id, stats)
    ctx = RunContext(run_id=run_id, mode=mode, budget=Budget(max_calls=6, max_tokens=200_000))
    deps = Deps(run_id=run_id, workspace_id="ws_eval", gateway=gw, llm_ctx=ctx, tools=tools.registry(),
                store=store, data=store, gate=FakePublishGate())
    state = {"run_id": run_id, "lang": "en", "seed": 42, "plan": {"hypotheses": HYPOTHESES},
             "evidence": evidence, "synthetic_claims": synthetic, "replans_used": 0}
    requests = Counter()
    schema_checks = []
    snapshots = set()
    finish_reasons = Counter()
    import litellm

    completion = litellm.acompletion

    async def observe_completion(**kwargs):
        result = await completion(**kwargs)
        if result.model:
            snapshots.add(result.model)
        finish_reasons[str(result.choices[0].finish_reason)] += 1
        return result

    def observe_provider(generate):
        async def observe(model, request):
            requests[model, json.dumps(request.messages, sort_keys=True)] += 1
            result = await generate(model, request)
            try:
                data = json.loads(result.text)
            except json.JSONDecodeError:
                schema_checks.append(False)
            else:
                schema_checks.append(Draft202012Validator(request.schema).is_valid(data))
            return result
        return observe

    providers = {name: p.generate for name, p in gw.providers.items()}
    for name, generate in providers.items():
        gw.providers[name].generate = observe_provider(generate)
    try:
        with patch.object(litellm, "acompletion", observe_completion):
            out = await critic(state, SimpleNamespace(context=deps))
    finally:
        for name, generate in providers.items():
            gw.providers[name].generate = generate
    rows = []
    for ref, item in ref_of.items():
        v = out["critique"]["claims"][ref]
        rows.append({"id": item["id"], "label": item["label"], "kind": item.get("kind"),
                     "expected_layer": item.get("expected_layer"), "support": v["support"], "check": v["check"],
                     "reason": v["reason"]})
    calls = [c for c in gw.recorder.records if c.run_id == run_id and not c.cache_hit]
    return {
        "degraded": ctx.degraded, "verifier_ok": out["critique"]["verifier_ok"], "calls": len(calls),
        "repairs": max(0, len({payload for _, payload in requests}) - 1),
        "retries": sum(count - 1 for count in requests.values()),
        "routes": sorted({f"{c.provider}/{c.model} ({c.prompt_id})" for c in calls}),
        "snapshots": sorted(snapshots), "finish_reasons": dict(finish_reasons),
        "schema_failures": schema_checks.count(False),
        "final_schema_failures": int(bool(schema_checks) and not schema_checks[-1]),
        "tokens_in": sum(c.tokens_in for c in calls), "tokens_out": sum(c.tokens_out for c in calls),
        "latency_ms": [c.latency_ms for c in calls], "citation_outcomes": dict(tools.outcomes),
        "citation_resolution_success": f"{tools.outcomes['resolved']}/{tools.outcomes.total()}",
        "contradictions": len(out["critique"]["contradictions"]),
    }, rows


def score(rows: list[dict], mode: Mode) -> tuple[dict, dict]:
    fab = [r for r in rows if r["label"] == "FABRICATED"]
    true = [r for r in rows if r["label"] == "TRUE"]
    layered = [r for r in fab if r["expected_layer"]]
    tp = sum(r["support"] in CAUGHT for r in fab)
    fp = sum(r["support"] in CAUGHT for r in true)
    fn, tn = len(fab) - tp, len(true) - fp
    numbers = {
        "fabrications caught": f"{tp}/{len(fab)}",
        "recall": tp / len(fab),
        "TP / FP / TN / FN": f"{tp} / {fp} / {tn} / {fn}",
        "precision": round(tp / (tp + fp), 3) if tp + fp else "undefined",
        "F1": round(2 * tp / (2 * tp + fp + fn), 3),
        "false-positive rate": round(fp / len(true), 3),
        "true claims kept": f"{tn}/{len(true)}",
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
    ap.add_argument("--focused", action="store_true", help="Run entailment regressions without scoring the full gate")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    mode = Mode(args.mode)
    items = json.loads(SET.read_text("utf-8"))["items"]
    if args.focused:
        items = [item for item in items if item["id"] in FOCUSED]
    gw = gateway_for(mode)
    meta, rows = asyncio.run(run_set(gw, mode, items))
    numbers, gates = score(rows, mode)
    if args.focused:
        gates = {"focused entailment regressions": all(
            (row["support"] in CAUGHT) == (row["label"] == "FABRICATED") for row in rows
        )}
    if meta["degraded"]:
        gates["not degraded"] = False
    if not meta["verifier_ok"]:
        gates["usable verifier output"] = False
    supplemental_meta, supplemental = {}, []
    if not args.focused:
        supplemental_meta, supplemental = asyncio.run(run_set(
            gateway_for(mode), mode, json.loads(SUPPLEMENTAL.read_text("utf-8"))["items"], "run_AI07supplemental"))
    sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO, text=True).strip()
    stamp = f"{dt.date.today().isoformat()}-{sha[:7]}-ai07-{mode.value}" + ("-focused" if args.focused else "")
    out = REPO / "evals" / "reports"
    out.mkdir(parents=True, exist_ok=True)
    lines = [f"# AI-07 Critic reliability — {mode.value} — {sha}", "",
             f"Set: `{SET.relative_to(REPO).as_posix()}` ({len(items)} items). Answer usable: "
             f"{meta['verifier_ok']}; degraded: {meta['degraded']}.", "",
             "Detected means UNSUPPORTED or CONTRADICTED. PARTIAL does not count as detected.", "",
             "| Measure | Value |", "|---|---|", *[f"| {k} | {v} |" for k, v in numbers.items()], "",
             "| Gate | Result |", "|---|---|", *[f"| {k} | {'PASS' if v else 'FAIL'} |" for k, v in gates.items()], "",
             "| Item | Label | Kind | Verdict | Check |", "|---|---|---|---|---|",
             *[f"| {r['id']} | {r['label']} | {r['kind'] or ''} | {r['support']} | {r['check']} |" for r in rows]]
    attribution = [r for r in supplemental if r["kind"] == "attribution"]
    attribution_correct = sum((r["support"] in CAUGHT) == (r["label"] == "FABRICATED") for r in attribution)
    lines += ["", "## Seeded run telemetry", "", *[f"- {k}: {v}" for k, v in meta.items()]]
    if supplemental:
        lines += [
              "", "## Supplemental controls", "",
              f"Attribution accuracy on the paired wrong-source and correct-source controls: "
              f"{attribution_correct}/{len(attribution)}. Supplemental rows are excluded from the seeded gate.", "",
              "| Item | Label | Kind | Verdict | Check |", "|---|---|---|---|---|",
              *[f"| {r['id']} | {r['label']} | {r['kind']} | {r['support']} | {r['check']} |" for r in supplemental],
              "", *[f"- {k}: {v}" for k, v in supplemental_meta.items()], "",
              "Citation counts describe fixture resolver calls. Wrong citation kinds are rejected before resolution. "
              "Retries count repeated adapter requests and exclude SDK-internal retries. Snapshot and finish reason "
              "capture is available for the LiteLLM route. BE-06, BE-07, and PublishGate remain outside this run."]
    if mode == Mode.FAKE:
        lines += ["", "FAKE mode: the entailment judge is a word-overlap stand-in, so recall here proves only the "
                      "wiring and the deterministic layer. The 0.9 recall gate applies to LIVE runs."]
    (out / f"{stamp}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out / f"{stamp}-verdicts.json").write_text(
        json.dumps({"seeded": rows, "supplemental": supplemental}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("\n".join(lines[:lines.index("| Item | Label | Kind | Verdict | Check |")]))
    print(f"\nReport: evals/reports/{stamp}.md")
    return 0 if all(gates.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())

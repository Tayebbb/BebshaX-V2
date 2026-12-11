"""AI-08 acceptance run: every golden study (G1–G8 plus the Bangla ones) goes through the whole workflow
to a published brief, and the brief obeys the brief rules.

    python evals/ai08/run_ai08.py --mode FAKE                  # all studies, pretend AI
    python evals/ai08/run_ai08.py --mode LIVE --only G4,G4-bn  # real models; a full run is ~100 model calls per study

Tools (search, personas, stats, citations, publish gate) are the stand-ins in tools/fakes.py until
Pantha's land, so this measures the agents, not retrieval. Gates per study (09 AI-08, 08 §7):
  - the run reaches PUBLISHED;
  - the final brief references only existing claim ids and passes every rule in agents/brief.py
    (BR-3 placement, no invented numbers, no BR-4 wording, a test for every uncertain claim);
  - Bangla studies: brief text and test descriptions are >= 90% Bengali script.
Also reported: sections, tests, and how many corrections code had to apply to the model's draft.
Writes evals/reports/<date>-<sha>-ai08-<mode>.md.
"""
from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import subprocess
import sys
from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "services" / "core"))
sys.path.insert(0, str(REPO / "evals" / "ai04"))

from run_ai04 import GOLDEN, STUDY_KEYS, gateway_for  # noqa: E402

from bebshax.agents.brief import BANGLA_SHARE, bangla_share, brief_errors  # noqa: E402
from bebshax.agents.ports import FakePublishGate, MemoryStore  # noqa: E402
from bebshax.agents.runner import ResearchRunner  # noqa: E402
from bebshax.agents.runtime import Deps  # noqa: E402
from bebshax.llm import Budget, Mode, RunContext  # noqa: E402
from bebshax.tools.fakes import FakeTools  # noqa: E402


async def run_study(gw, mode: Mode, g: dict) -> dict:
    run_id = f"run_B{g['id'].replace('-', '')}"
    store = MemoryStore()
    store.register_run(run_id, mode.value)
    ctx = RunContext(run_id=run_id, mode=mode, budget=Budget(max_calls=400, max_tokens=2_000_000))
    deps = Deps(run_id=run_id, workspace_id="ws_eval", gateway=gw, llm_ctx=ctx, tools=FakeTools(store).registry(),
                store=store, data=store, gate=FakePublishGate())
    runner = ResearchRunner(deps, InMemorySaver())
    out = await runner.start({"mode": mode.value, "seed": 42, "lang": g["lang"], "persona_pack": "bn_in_proxy",
                              "study": {k: g[k] for k in STUDY_KEYS}})
    if out.status == "AWAITING_APPROVAL":
        out = await runner.approve()
    row = {"id": g["id"], "lang": g["lang"], "status": out.status, "degraded": ctx.degraded, "calls": ctx.budget.used_calls}
    if out.status != "PUBLISHED":
        row["failure"] = next((e["payload"]["failure"] for e in store.events[run_id] if e["type"] == "run.failed"), None)
        return row
    syn = (await store.get_step(run_id, "synthesizer"))["update"]
    draft, claims = syn["draft"], await store.claims(run_id)
    texts = [s.get("text", "") for s in draft["sections"]] + [v["description"] for v in draft["validation_plan"]]
    row.update({
        "sections": [s["key"] for s in draft["sections"]], "tests": len(draft["validation_plan"]),
        "fixes": syn["fixes"], "rule_problems": brief_errors(draft, claims, syn["contradictions"], g["lang"]),
        "bangla": round(bangla_share(" ".join(texts)), 3) if g["lang"] == "bn" else None,
    })
    return row


def gates(row: dict) -> dict:
    out = {"published": row["status"] == "PUBLISHED"}
    if out["published"]:
        out["brief rules pass"] = not row["rule_problems"]
        if row["lang"] == "bn":
            out[f"Bangla >= {BANGLA_SHARE}"] = row["bangla"] >= BANGLA_SHARE
    out["not degraded"] = not row["degraded"]
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["FAKE", "LIVE", "LOCAL"], default="FAKE")
    ap.add_argument("--only", default="", help="comma-separated study ids, e.g. G4,G4-bn")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    mode = Mode(args.mode)
    only = {x.strip() for x in args.only.split(",") if x.strip()}
    studies = [json.loads(p.read_text("utf-8")) for p in sorted((GOLDEN / "studies").glob("*.json"))]
    studies = [g for g in studies if not only or g["id"] in only]
    gw = gateway_for(mode)

    async def all_rows():
        return [await run_study(gw, mode, g) for g in studies]

    rows = asyncio.run(all_rows())
    results = [(r, gates(r)) for r in rows]
    ok = all(all(gt.values()) for _, gt in results)
    sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout.strip()
    stamp = f"{dt.date.today().isoformat()}-{sha}-ai08-{mode.value}"
    lines = [f"# AI-08 brief writer — {mode.value} — {sha}", "",
             f"{len(rows)} studies; overall: {'PASS' if ok else 'FAIL'}.", "",
             "| Study | Status | Sections | Tests | Code fixes | Bangla | Gates |", "|---|---|---|---|---|---|---|"]
    for r, gt in results:
        failed = [k for k, v in gt.items() if not v]
        lines.append(f"| {r['id']} | {r['status']} | {', '.join(r.get('sections', []))} | {r.get('tests', '')} | "
                     f"{len(r.get('fixes', []))} | {r.get('bangla') if r.get('bangla') is not None else ''} | "
                     f"{'PASS' if not failed else 'FAIL: ' + ', '.join(failed)} |")
    details = [f"- {r['id']}: " + "; ".join(r["fixes"]) for r, _ in results if r.get("fixes")]
    problems = [f"- {r['id']}: " + "; ".join(r["rule_problems"]) for r, _ in results if r.get("rule_problems")]
    failures = [f"- {r['id']}: {r['failure']}" for r, _ in results if r.get("failure")]
    if details:
        lines += ["", "Corrections code applied to the model's drafts:", *details]
    if problems:
        lines += ["", "Rule problems left in published briefs (should be none):", *problems]
    if failures:
        lines += ["", "Failed runs:", *failures]
    if mode == Mode.FAKE:
        lines += ["", "FAKE mode proves the wiring and the rules; brief quality needs LIVE (and the EV-02 rubric)."]
    out = REPO / "evals" / "reports"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{stamp}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print(f"\nReport: evals/reports/{stamp}.md")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

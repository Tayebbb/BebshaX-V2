"""AI-09 + AI-11 acceptance run: the robustness sweep and the bounded replan on the demo study.

    python evals/ai09/run_ai09.py --mode FAKE                 # G4 + G4-bn and the controls, pretend AI
    python evals/ai09/run_ai09.py --mode LIVE --only G4,G4-bn # real models (~300 calls per study)

Per study it records what the sweep did (robustness.ready verdict counts, which variants ran and
which were dropped and why, robustness.skipped) and what the replan did (replan.started, how many
Critic passes). Gates:
  - AI-09 (09): verdicts are produced on the demo study; a sweep that cannot run emits
    robustness.skipped with a reason.
  - AI-11 (09): at most one replan per run (termination) and every replan emits replan.started.
The FAKE controls force the two edge cases the golden studies do not reach on their own: a sweep
disabled in the plan, and a verifier that reports the same gap on every pass.
Writes evals/reports/<date>-<sha>-ai09-<mode>.md (+ .json).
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

from bebshax.agents.fake_llm import FakeLLM  # noqa: E402
from bebshax.agents.ports import FakePublishGate, MemoryStore  # noqa: E402
from bebshax.agents.runner import ResearchRunner  # noqa: E402
from bebshax.agents.runtime import Deps  # noqa: E402
from bebshax.llm import Budget, Gateway, GatewayConfig, Mode, Route, RunContext, Tier  # noqa: E402
from bebshax.tools.fakes import FakeTools  # noqa: E402

DEMO = ("G4", "G4-bn")


def _fake_gateway(llm: FakeLLM) -> Gateway:
    cfg = GatewayConfig()
    for t in Tier:
        cfg.routes[(Mode.FAKE, t)] = [Route("fake", f"fake-{t.value}")]
    return Gateway(config=cfg, providers={"fake": llm.provider()})


def _gap_reply(inp: dict) -> dict:
    """A verifier that reports the same uncloseable gap on every pass (AI-11 termination control)."""
    return {"claims": [{"claim_ref": c["ref"], "support": "SUPPORTED", "reason": "Fine."}
                       for c in inp["claims"] if c["judge"]],
            "contradictions": [],
            "gaps": [{"hypothesis_id": inp["hypotheses"][-1]["id"], "missing": "Advance payment refunds.",
                      "suggested_query": "advance payment refund fears Dhaka"}]}


async def run_case(gw: Gateway, mode: Mode, case: str, g: dict) -> dict:
    run_id = f"run_X{case.replace('-', '').replace('_', '')}"
    store = MemoryStore()
    store.register_run(run_id, mode.value)
    tools = FakeTools(store)
    ctx = RunContext(run_id=run_id, mode=mode, budget=Budget(max_calls=600, max_tokens=3_000_000))
    deps = Deps(run_id=run_id, workspace_id="ws_eval", gateway=gw, llm_ctx=ctx, tools=tools.registry(),
                store=store, data=store, gate=FakePublishGate())
    runner = ResearchRunner(deps, InMemorySaver())
    out = await runner.start({"mode": mode.value, "seed": 42, "lang": g["lang"], "persona_pack": "bn_in_proxy",
                              "study": {k: g[k] for k in STUDY_KEYS}})
    if out.status == "AWAITING_APPROVAL":
        out = await runner.approve()
    events = store.events[run_id]
    types = [e["type"] for e in events]
    ready = next((e["payload"] for e in events if e["type"] == "robustness.ready"), None)
    skipped = next((e["payload"] for e in events if e["type"] == "robustness.skipped"), None)
    robustness_note = next((e["payload"].get("summary", "") for e in events
                            if e["type"] == "node.completed" and e["payload"]["node"] == "robustness"), "")
    claims = await store.claims(run_id) if out.status == "PUBLISHED" else []
    return {
        "case": case, "study": g["id"], "lang": g["lang"], "status": out.status, "degraded": ctx.degraded,
        "calls": ctx.budget.used_calls,
        "verdict_counts": (ready or {}).get("verdict_counts"),
        "sweep_note": robustness_note,
        "skipped": skipped,
        "replans": types.count("replan.started"),
        "critic_passes": types.count("critic.summary"),
        "claim_robustness": sorted({c.get("robustness") for c in claims if c.get("robustness")}),
    }


def gates(row: dict) -> dict:
    out = {"published": row["status"] == "PUBLISHED", "at most one replan": row["replans"] <= 1,
           "every extra Critic pass follows a replan event": row["critic_passes"] == 1 + row["replans"]}
    if row["case"] == "sweep-disabled":
        out["skip emits robustness.skipped"] = bool(row["skipped"]) and bool(row["skipped"].get("reason"))
    else:
        out["robustness verdicts produced"] = bool(row["verdict_counts"]) and sum(row["verdict_counts"].values()) >= 1
    if row["case"] == "gap-never-closes":
        out["replan started exactly once"] = row["replans"] == 1
    out["not degraded"] = not row["degraded"]
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["FAKE", "LIVE", "LOCAL"], default="FAKE")
    ap.add_argument("--only", default=",".join(DEMO), help="comma-separated study ids")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    mode = Mode(args.mode)
    studies = {p.stem: json.loads(p.read_text("utf-8")) for p in (GOLDEN / "studies").glob("*.json")}
    only = [x.strip() for x in args.only.split(",") if x.strip()]
    if set(only) - set(studies):
        ap.error("unknown study ID in --only")

    async def rows():
        out = []
        gw = gateway_for(mode)
        for sid in only:
            out.append(await run_case(gw, mode, sid, studies[sid]))
            print(f"{sid}: {out[-1]['status']} ({out[-1]['calls']} calls)", flush=True)
        if mode is Mode.FAKE:
            controls = {
                "sweep-disabled": FakeLLM(plan_overrides={"sensitivity": {"enabled": False, "variants": []}}),
                "gap-never-closes": FakeLLM(critic_reply=_gap_reply),
            }
            for case, llm in controls.items():
                out.append(await run_case(_fake_gateway(llm), mode, case, studies["G4"]))
                print(f"{case}: {out[-1]['status']}", flush=True)
        return out

    results = [(r, gates(r)) for r in asyncio.run(rows())]
    ok = all(all(g.values()) for _, g in results)
    sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO, text=True).strip()
    stamp = f"{dt.date.today().isoformat()}-{sha[:7]}-ai09-{mode.value}"
    lines = [f"# AI-09 robustness sweep + AI-11 replan — {mode.value} — {sha}", "",
             f"{len(results)} cases; overall: {'PASS' if ok else 'FAIL'}.", "",
             "| Case | Status | Verdicts | Sweep | Replans | Critic passes | Gates |", "|---|---|---|---|---|---|---|"]
    for r, g in results:
        failed = [k for k, v in g.items() if not v]
        verdicts = ", ".join(f"{k} {v}" for k, v in (r["verdict_counts"] or {}).items())
        sweep = r["sweep_note"] or (f"skipped: {r['skipped']['reason']}" if r["skipped"] else "")
        lines.append(f"| {r['case']} | {r['status']} | {verdicts} | {sweep[:160]} | {r['replans']} | "
                     f"{r['critic_passes']} | {'PASS' if not failed else 'FAIL: ' + ', '.join(failed)} |")
    lines += ["", "Panel selection, statistics, robustness scoring and citations used the FakeTools stand-ins, so this "
              "measures the workflow (variants, events, termination), not ML-05's scoring."]
    if mode is Mode.FAKE:
        lines += ["FAKE mode proves the wiring and the bounds; LIVE shows the same on real model output."]
    out = REPO / "evals" / "reports"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{stamp}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out / f"{stamp}.json").write_text(json.dumps([r for r, _ in results], ensure_ascii=False, indent=2) + "\n",
                                       encoding="utf-8")
    print("\n".join(lines))
    print(f"\nReport: evals/reports/{stamp}.md")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

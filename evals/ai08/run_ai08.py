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
from collections import Counter, defaultdict
import datetime as dt
import json
import subprocess
import sys
from pathlib import Path
from time import perf_counter

from langgraph.checkpoint.memory import InMemorySaver

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "services" / "core"))
sys.path.insert(0, str(REPO / "evals" / "ai04"))

from run_ai04 import GOLDEN, STUDY_KEYS, gateway_for  # noqa: E402

from bebshax.agents.brief import BANGLA_SHARE, FINDINGS, bangla_share, brief_errors  # noqa: E402
from bebshax.agents.ports import FakePublishGate, MemoryStore  # noqa: E402
from bebshax.agents.runner import ResearchRunner  # noqa: E402
from bebshax.agents.runtime import Deps  # noqa: E402
from bebshax.agents.validation import schema_errors  # noqa: E402
from bebshax.llm import Budget, Mode, RunContext  # noqa: E402
from bebshax.tools.fakes import FakeTools  # noqa: E402


async def run_study(gw, mode: Mode, g: dict) -> dict:
    run_id = f"run_B{g['id'].replace('-', '')}"
    store = MemoryStore()
    store.register_run(run_id, mode.value)
    tools = FakeTools(store)
    ctx = RunContext(run_id=run_id, mode=mode, budget=Budget(max_calls=400, max_tokens=2_000_000))
    deps = Deps(run_id=run_id, workspace_id="ws_eval", gateway=gw, llm_ctx=ctx, tools=tools.registry(),
                store=store, data=store, gate=FakePublishGate())
    runner = ResearchRunner(deps, InMemorySaver())
    started = perf_counter()
    out = await runner.start({"mode": mode.value, "seed": 42, "lang": g["lang"], "persona_pack": "bn_in_proxy",
                              "study": {k: g[k] for k in STUDY_KEYS}})
    if out.status == "AWAITING_APPROVAL":
        out = await runner.approve()
    records = [r for r in gw.recorder.records if r.run_id == run_id and not r.cache_hit]
    by_step = defaultdict(list)
    for record in records:
        by_step[record.step_key].append(record)
    transitions = [(a, b) for attempts in by_step.values() for a, b in zip(attempts, attempts[1:])]
    row = {"id": g["id"], "lang": g["lang"], "status": out.status, "degraded": ctx.degraded,
           "calls": ctx.budget.used_calls, "elapsed_s": round(perf_counter() - started, 2),
           "routes": sorted({f"{r.provider}/{r.model} ({r.prompt_id})" for r in records}),
           "tokens_in": sum(r.tokens_in for r in records), "tokens_out": sum(r.tokens_out for r in records),
           "attempt_status": dict(Counter(r.status for r in records)),
           "provider_errors": dict(Counter(r.failure_kind.value for r in records if r.status == "error" and r.failure_kind)),
           "repairs": sum(a.status == "invalid_output" for a, _ in transitions),
           "provider_retries": sum(a.status == "error" and a.provider == b.provider and a.model == b.model
                                   for a, b in transitions),
           "provider_latency_ms": [r.latency_ms for r in records],
           "synth_attempts": [{"status": r.status, "latency_ms": r.latency_ms, "tokens_in": r.tokens_in,
                               "tokens_out": r.tokens_out} for r in records if r.step_key == "synthesizer"]}
    if out.status != "PUBLISHED":
        row["failure"] = next((e["payload"]["failure"]["code"] for e in store.events[run_id] if e["type"] == "run.failed"), None)
        row["failure_step"] = records[-1].step_key if records else None
        return row
    syn = (await store.get_step(run_id, "synthesizer"))["update"]
    draft, claims = syn["draft"], await store.claims(run_id)
    by_id = {c["id"]: c for c in claims}
    findings = {i for s in draft["sections"] if s["key"] in FINDINGS for i in s["claim_ids"]
                if i in by_id and by_id[i]["type"] == "EVIDENCE"}
    unresolved = []
    for i in sorted(findings):
        outcomes = [await tools.resolve_citation(cite, deps.scope) for cite in by_id[i]["citations"]
                    if cite["target_kind"] == "CHUNK"]
        if not any(result["resolved"] for result in outcomes):
            unresolved.append(i)
    state = (await runner.app.aget_state(runner.config)).values
    upstream = {c["ref"]: c for c in state.get("evidence", []) + state.get("synthetic_claims", [])}
    texts = [s.get("text", "") for s in draft["sections"]] + [v["description"] for v in draft["validation_plan"]]
    visible_claims = {i for section in draft["sections"] for i in section["claim_ids"] if i in by_id}
    row.update({
        "sections": [s["key"] for s in draft["sections"]], "tests": len(draft["validation_plan"]),
        "fixes": syn["fixes"], "rule_problems": brief_errors(draft, claims, syn["contradictions"], g["lang"]),
        "schema_problems": schema_errors("brief_draft", draft),
        "claim_integrity": all(c["ref"] in upstream
                               and all(c[k] == upstream[c["ref"]][k] for k in ("type", "text", "citations"))
                               and c["support"] == state["critique"]["claims"][c["ref"]]["support"] for c in claims),
        "fixture_evidence_findings": len(findings),
        "unresolved_findings": unresolved,
        "claim_types": dict(Counter(c["type"] for c in claims)),
        "claim_support": dict(Counter(c["support"] for c in claims)),
        "validation_plan": draft["validation_plan"],
        "bangla": round(bangla_share(" ".join(texts)), 3) if g["lang"] == "bn" else None,
        "bangla_with_claims": round(bangla_share(" ".join(
            texts + [by_id[i]["text"] for i in sorted(visible_claims)])), 3) if g["lang"] == "bn" else None,
    })
    return row


def gates(row: dict) -> dict:
    out = {"published": row["status"] == "PUBLISHED"}
    if out["published"]:
        out["brief rules pass"] = not row["rule_problems"]
        out["final brief schema"] = not row["schema_problems"]
        out["claim and fixture citation integrity"] = row["claim_integrity"] and not row["unresolved_findings"]
        if row["lang"] == "bn":
            out[f"Bangla >= {BANGLA_SHARE}"] = row["bangla"] >= BANGLA_SHARE
    out["not degraded"] = not row["degraded"]
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["FAKE", "LIVE", "LOCAL"], default="FAKE")
    ap.add_argument("--only", default="", help="comma-separated study ids, e.g. G4,G4-bn")
    ap.add_argument("--jobs", type=int, default=1, help="number of concurrent studies sharing the gateway")
    args = ap.parse_args()
    if args.jobs < 1:
        ap.error("--jobs must be at least 1")
    sys.stdout.reconfigure(encoding="utf-8")
    mode = Mode(args.mode)
    only = {x.strip() for x in args.only.split(",") if x.strip()}
    studies = [json.loads(p.read_text("utf-8")) for p in sorted((GOLDEN / "studies").glob("*.json"))]
    if only - {g["id"] for g in studies}:
        ap.error("unknown study ID in --only")
    studies = [g for g in studies if not only or g["id"] in only]
    gw = gateway_for(mode)

    async def all_rows():
        slots = asyncio.Semaphore(args.jobs)

        async def run_one(study):
            async with slots:
                row = await run_study(gw, mode, study)
                print(f"{row['id']}: {row['status']} ({row['calls']} calls)", flush=True)
                return row

        return await asyncio.gather(*(run_one(study) for study in studies))

    rows = asyncio.run(all_rows())
    results = [(r, gates(r)) for r in rows]
    ok = all(all(gt.values()) for _, gt in results)
    sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO, text=True).strip()
    stamp = f"{dt.date.today().isoformat()}-{sha[:7]}-ai08-{mode.value}" + ("-focused" if only else "")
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
    lines += ["", "## Run telemetry", "",
              "| Study | Calls | Input / output tokens | Wall time (s) | Repairs / retries | Synthesizer attempts |",
              "|---|---:|---:|---:|---:|---:|",
              *[f"| {r['id']} | {r['calls']} | {r['tokens_in']} / {r['tokens_out']} | {r['elapsed_s']} | "
                f"{r['repairs']} / {r['provider_retries']} | {len(r['synth_attempts'])} |" for r in rows],
              "", "Repairs and retries are inferred from consecutive adapter attempts for each step. "
              "Provider SDK internal retries are outside this count.",
              "", "Configured routes and prompts: " + ", ".join(sorted({m for r in rows for m in r["routes"]})),
              "", "Citation resolution and publication used fixtures. UI/export labels and stats parity from the "
              "same recorded responses require separate production checks."]
    (out / f"{stamp}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out / f"{stamp}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print(f"\nReport: evals/reports/{stamp}.md")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

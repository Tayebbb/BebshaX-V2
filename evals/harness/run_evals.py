"""EV-01: run the golden studies end to end and write a report with the commit SHA.

    python evals/harness/run_evals.py --suite smoke            # 3 golden scenarios, FAKE (CI eval smoke)
    python evals/harness/run_evals.py --suite golden           # all golden studies, FAKE
    python evals/harness/run_evals.py --suite golden --mode LIVE   # needs provider keys; never in CI

Gates: every study reaches its expected terminal state (PUBLISHED for ALLOW studies), and the
event stream of every run validates against contracts/events.schema.json + contracts/validate.py
stream rules. Degraded runs (08 §1) are excluded from the metrics and listed separately; a
degraded FAKE run is itself a failure, because FAKE has no reason to fail over.

FAKE proves wiring, terminal states and labels only. It says nothing about answer quality.
"""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from jsonschema import Draft202012Validator  # noqa: E402

from evals.harness.core import REPO, load_golden, run_study  # noqa: E402
from evals.harness.report import git_sha, write_report  # noqa: E402
from evals.harness.stats import bootstrap_ci, percentile  # noqa: E402

SMOKE = {"G1", "G4-bn", "G6"}  # 07 §2 "Eval smoke: FAKE mode, 3 golden scenarios" (one Bangla)

_spec = importlib.util.spec_from_file_location("contracts_validate", REPO / "contracts" / "validate.py")
_cv = importlib.util.module_from_spec(_spec)  # type: ignore[arg-type]
_spec.loader.exec_module(_cv)  # type: ignore[union-attr]
EVENT_SCHEMA = Draft202012Validator(json.loads((REPO / "contracts" / "events.schema.json").read_text("utf-8")))


def stream_problems(events: list[dict]) -> list[str]:
    out = [f"seq {e['seq']} {e['type']}: {err.message[:120]}" for e in events for err in EVENT_SCHEMA.iter_errors(e)]
    _cv.errors.clear()
    return out + list(_cv.stream_rules(events))


def expected_status(g: dict) -> str:
    return "PUBLISHED" if str(g.get("policy", "ALLOW")).startswith("ALLOW") else "FAILED_POLICY"


def gateway_for_mode(mode: str):
    if mode == "FAKE":
        return None
    sys.path.insert(0, str(REPO / "evals" / "ai04"))
    from run_ai04 import gateway_for  # type: ignore[import-not-found]

    from bebshax.llm import Mode

    return gateway_for(Mode(mode))


async def run_all(studies: list[dict], mode: str) -> list[dict]:
    from bebshax.llm import Mode

    rows = []
    for g in studies:
        r = await run_study(g, mode=Mode(mode), gateway=gateway_for_mode(mode))
        rows.append(
            {
                "id": g["id"],
                "lang": g.get("lang", "en"),
                "expected": expected_status(g),
                "status": r.status,
                "degraded": r.degraded,
                "calls": r.calls,
                "wall_s": r.wall_s,
                "events": len(r.events),
                "stream_problems": stream_problems(r.events),
                "failure": r.failure,
            }
        )
    return rows


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite", choices=["smoke", "golden"], default="smoke")
    ap.add_argument("--mode", choices=["FAKE", "LIVE", "LOCAL"], default="FAKE")
    ap.add_argument("--only", default="", help="comma-separated study ids")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    only = {x.strip() for x in args.only.split(",") if x.strip()} or (SMOKE if args.suite == "smoke" else None)
    studies = load_golden(only)
    if not studies:
        print("no studies selected", file=sys.stderr)
        return 2
    rows = asyncio.run(run_all(studies, args.mode))

    clean = [r for r in rows if not r["degraded"]]
    degraded = [r for r in rows if r["degraded"]]
    ok = [1.0 if r["status"] == r["expected"] and not r["stream_problems"] else 0.0 for r in clean]
    gate_fail = [r for r in rows if r["status"] != r["expected"] or r["stream_problems"]]
    if args.mode == "FAKE":
        gate_fail += [r for r in degraded if r not in gate_fail]
    passed = not gate_fail

    sha = git_sha()
    lines = [
        f"# EV-01 eval harness — {args.suite} — {args.mode} — {sha}",
        "",
        f"Overall: **{'PASS' if passed else 'FAIL'}**. {len(rows)} studies; {len(degraded)} degraded "
        f"(excluded from metrics, 08 §1).",
        "",
    ]
    if clean:
        lines += [
            "| Metric | Value |",
            "|---|---|",
            f"| Expected terminal state + valid event stream | {bootstrap_ci(ok).fmt(pct=True)} |",
            f"| Model calls per run (mean) | {bootstrap_ci([r['calls'] for r in clean]).fmt(digits=1)} |",
            f"| Wall-clock per run, s (median / p95) | {statistics.median(r['wall_s'] for r in clean):.2f} / "
            f"{percentile([r['wall_s'] for r in clean], 95):.2f} (N={len(clean)}) |",
            "",
        ]
    lines += [
        "| Study | Lang | Expected | Status | Degraded | Calls | Events | Stream | Result |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        res = "PASS" if r not in gate_fail else "FAIL"
        lines.append(
            f"| {r['id']} | {r['lang']} | {r['expected']} | {r['status']} | {'yes' if r['degraded'] else 'no'} "
            f"| {r['calls']} | {r['events']} | {'ok' if not r['stream_problems'] else len(r['stream_problems'])} "
            f"| {res} |"
        )
    for r in rows:
        if r["failure"]:
            lines.append(f"\n- {r['id']} failure: `{json.dumps(r['failure'], ensure_ascii=False)}`")
        for p in r["stream_problems"][:5]:
            lines.append(f"- {r['id']} stream: {p}")
    if args.mode == "FAKE":
        lines += [
            "",
            "FAKE mode: deterministic fixtures, tools are the stand-ins in tools/fakes.py. These numbers show "
            "wiring and terminal states only, not answer quality or real latency. Do not quote them as results.",
        ]
    path = write_report(f"ev01-{args.suite}-{args.mode}", lines)
    print("\n".join(lines))
    print(f"\nReport: {path.relative_to(REPO) if path.is_relative_to(REPO) else path}")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())

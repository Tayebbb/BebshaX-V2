"""EV-05 latency and concurrency (08 §6, NFR-1).

    python e2e/load/run_load.py                                  # 3 concurrent FAKE runs, 0.2 s per model call
    python e2e/load/run_load.py --latency 1.5 --runs 3           # closer to LIVE call latency
    python e2e/load/run_load.py --api-base https://… --requests 200   # also API read p95

Measures, per concurrent demo-size run (G4-bn, 24 personas x 2 scenarios):
  - time from approval to the first progress event (NFR-1: <= 2 s),
  - wall clock to a terminal state (NFR-1: <= 6 min p50 — only meaningful LIVE),
  - model calls and tokens per run (cost per run = tokens x the C-00 verified price; not invented here).
With --api-base it also measures GET latency p50/p95 against read endpoints (08 §6: p95 <= 300 ms).

FAKE with injected latency tests the worker's concurrency and pacing, NOT provider speed. The
report says which mode ran and states pass/fail per target; it never assumes a LIVE result.
Writes evals/reports/<date>-<sha>-ev05-<mode>.md.
"""

from __future__ import annotations

import argparse
import asyncio
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO), str(REPO / "services" / "core")]

from evals.harness.core import Faults, fake_gateway, load_golden, make_runner  # noqa: E402
from evals.harness.report import git_sha, write_report  # noqa: E402
from evals.harness.stats import percentile  # noqa: E402

FIRST_PROGRESS_S = 2.0
RUN_P50_S = 6 * 60
API_P95_MS = 300.0


def _ts(e: dict) -> float:
    return datetime.fromisoformat(e["ts"].replace("Z", "+00:00")).timestamp()


async def one_run(i: int, latency_s: float) -> dict:
    g = load_golden({"G4-bn"})[0]
    gw = fake_gateway(faults=Faults(latency_s=latency_s), fast_retries=True)
    run_id = f"run_LOAD{i:02d}"
    runner, store, ctx = make_runner(run_id, gateway=gw)
    await runner.start(
        {
            "mode": "FAKE",
            "seed": 42,
            "lang": "bn",
            "persona_pack": "bn_in_proxy",
            "study": {k: g[k] for k in ("title", "decision_question", "context", "scenarios", "market")},
        }
    )
    n_before = len(store.events[run_id])
    t0 = time.time()
    out = await runner.approve()
    t1 = time.time()
    after = store.events[run_id][n_before:]
    progress = next((e for e in after if e["type"] in ("node.started", "panel.progress", "tool.called")), None)
    recs = [r for r in gw.recorder.records if not r.cache_hit]
    return {
        "run_id": run_id,
        "status": out.status,
        "degraded": ctx.degraded,
        "wall_s": t1 - t0,
        "first_progress_s": (_ts(progress) - t0) if progress else None,
        "calls": ctx.budget.used_calls,
        "tokens": sum(r.tokens_in + r.tokens_out for r in recs),
    }


async def api_reads(base: str, paths: list[str], n: int, concurrency: int) -> dict:
    import httpx

    lat: list[float] = []
    errors = 0
    sem = asyncio.Semaphore(concurrency)
    async with httpx.AsyncClient(base_url=base, timeout=30) as c:
        await c.get(paths[0])  # wake a scaled-to-zero instance; not measured

        async def hit(i: int) -> None:
            nonlocal errors
            async with sem:
                t = time.perf_counter()
                r = await c.get(paths[i % len(paths)])
                lat.append((time.perf_counter() - t) * 1000)
                errors += r.status_code >= 500

        await asyncio.gather(*(hit(i) for i in range(n)))
    return {"n": n, "p50": percentile(lat, 50), "p95": percentile(lat, 95), "errors_5xx": errors}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--latency", type=float, default=0.2, help="seconds added to every FAKE model call")
    ap.add_argument("--api-base", default="")
    ap.add_argument("--paths", default="/healthz,/readyz")
    ap.add_argument("--requests", type=int, default=200)
    ap.add_argument("--concurrency", type=int, default=10)
    args = ap.parse_args(argv)

    async def runs():
        return await asyncio.gather(*(one_run(i, args.latency) for i in range(args.runs)))

    t = time.time()
    rows = asyncio.run(runs())
    total = time.time() - t
    clean = [r for r in rows if not r["degraded"]]
    ok = all(r["status"] == "PUBLISHED" for r in rows)
    fp = [r["first_progress_s"] for r in clean if r["first_progress_s"] is not None]
    wall = [r["wall_s"] for r in clean]
    sha = git_sha()
    lines = [
        f"# EV-05 latency and concurrency — FAKE + {args.latency}s/call injected — {sha}",
        "",
        f"{args.runs} concurrent demo-size runs (G4-bn, 24 personas x 2 scenarios + sweep), total {total:.1f} s.",
        "",
        "| Target | Measured | Result |",
        "|---|---|---|",
        f"| All runs reach PUBLISHED | {sum(r['status'] == 'PUBLISHED' for r in rows)}/{len(rows)} | "
        f"{'PASS' if ok else 'FAIL'} |",
    ]
    if fp:
        lines.append(
            f"| First progress event <= {FIRST_PROGRESS_S:.0f} s after approval (max) | {max(fp):.3f} s | "
            f"{'PASS' if max(fp) <= FIRST_PROGRESS_S else 'FAIL'} |"
        )
    if wall:
        p50 = statistics.median(wall)
        lines.append(
            f"| Run wall clock p50 <= 6 min (FAKE+latency, not LIVE) | {p50:.1f} s (max {max(wall):.1f} s) | "
            f"{'PASS' if p50 <= RUN_P50_S else 'FAIL'} (FAKE) |"
        )
    api_ok = True
    if args.api_base:
        api = asyncio.run(api_reads(args.api_base, args.paths.split(","), args.requests, args.concurrency))
        api_ok = api["p95"] <= API_P95_MS and api["errors_5xx"] == 0
        lines.append(
            f"| API read p95 <= {API_P95_MS:.0f} ms ({args.paths}, N={api['n']}, c={args.concurrency}) | "
            f"p50 {api['p50']:.0f} ms, p95 {api['p95']:.0f} ms, 5xx {api['errors_5xx']} | "
            f"{'PASS' if api_ok else 'FAIL'} |"
        )
    else:
        lines.append("| API read p95 <= 300 ms | not measured (no --api-base; runs API is BE-04) | — |")
    lines += [
        "",
        "| Run | Status | Degraded | Wall s | First progress s | Model calls | Tokens (est.) |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        fps = f"{r['first_progress_s']:.3f}" if r["first_progress_s"] is not None else "—"
        lines.append(
            f"| {r['run_id']} | {r['status']} | {'yes' if r['degraded'] else 'no'} | {r['wall_s']:.1f} | {fps} | "
            f"{r['calls']} | {r['tokens']} |"
        )
    lines += [
        "",
        "Cost per run: model calls and FAKE token estimates only. Multiply LIVE token counts by the "
        "verified prices in docs/costs.md (C-00); no price is assumed here.",
        "NFR-1 (<= 6 min p50 LIVE) is **not established** by this FAKE run; it needs the same script with "
        "LIVE providers once keys and quotas are set (A-4).",
    ]
    path = write_report("ev05-FAKE", lines)
    print("\n".join(lines))
    print(f"\nReport: {path}")
    return 0 if ok and api_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

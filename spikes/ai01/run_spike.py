"""Drive the AI-01 scenarios; every step is a separate OS process (= a separate worker).

  python run_spike.py
Uses DATABASE_URL if set, otherwise starts an embedded Postgres with `pgserver` (pip install pgserver).
Exit 0 only if every assertion holds.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY = sys.executable


def db_url() -> str:
    if os.environ.get("DATABASE_URL"):
        return os.environ["DATABASE_URL"]
    import pgserver  # embedded Postgres 16 binaries
    return pgserver.get_server(Path(tempfile.gettempdir()) / "bebshax_ai01_pg", cleanup_mode=None).get_uri()


def step(env, *args, expect_rc=0) -> str:
    p = subprocess.run([PY, str(HERE / "spike.py"), *args], env=env, capture_output=True, text=True)
    out = (p.stdout + p.stderr).strip()
    print(f"$ spike.py {' '.join(args)}  -> rc={p.returncode}\n  " + out.replace("\n", "\n  "))
    if p.returncode != expect_rc:
        raise SystemExit(f"unexpected exit code {p.returncode} (wanted {expect_rc})")
    return p.stdout


def report(env, run_id) -> dict:
    out = step(env, "report", run_id)
    return json.loads(out[out.index("{"):])


def check(name, cond):
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}")
    return bool(cond)


def main() -> int:
    env = {**os.environ, "DATABASE_URL": db_url()}
    stamp = str(int(time.time()))
    ok = True

    print("\n== Scenario A: interrupt in worker 1, resume in worker 2, Send fan-out x24 ==")
    a = f"run_a{stamp}"
    step(env, "start", a)
    step(env, "resume", a)
    r = report(env, a)
    ok &= check("graph finished", r["graph_finished"])
    ok &= check("24 responses merged by reducer, all distinct", r["final_summary"] == {**r["final_summary"], "n": 24, "unique": 24})
    ok &= check("25 model calls (plan + 24), none duplicated", r["model_calls_total"] == 25 and not r["duplicated_model_calls"])
    ok &= check("await_approval re-executed on resume (2 runs)", r["node_executions"].get("await_approval") == 2)
    ok &= check("pre-interrupt side effect written once", r["plan_ready_events"] == 1)
    ok &= check("graph nodes ran in 2 separate processes (start, resume)", r["processes_involved"] == 2)

    print("\n== Scenario B: worker crashes mid fan-out (os._exit), worker 3 continues ==")
    b = f"run_b{stamp}"
    step(env, "start", b)
    step(env, "resume", b, "--crash-after", "12", expect_rc=137)
    mid = report(env, b)
    step(env, "continue", b)
    r = report(env, b)
    respond_runs = {k: v for k, v in r["node_executions"].items() if k.startswith("respond:")}
    reran = sorted(k for k, v in respond_runs.items() if v > 1)
    print(f"  respond steps re-executed by LangGraph after the crash: {len(reran)} of 24")
    ok &= check("crash happened before the fan-out finished", not mid["graph_finished"] and mid["model_calls_total"] < 25)
    ok &= check("graph finished after continue", r["graph_finished"])
    ok &= check("24 responses, all distinct (no lost or doubled results)", r["final_summary"]["n"] == 24 and r["final_summary"]["unique"] == 24)
    ok &= check("no duplicated model calls for any step", not r["duplicated_model_calls"] and r["model_calls_total"] == 25)
    ok &= check("plan not re-run after crash", r["node_executions"].get("plan") == 1)
    ok &= check("graph nodes ran in 3 separate processes", r["processes_involved"] == 3)

    print("\nRESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

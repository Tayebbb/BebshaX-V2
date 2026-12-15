"""INF-09 `make demo-seed` / `make demo-replay` (08 §7 reliability plan).

    python infra/scripts/demo_seed.py                 # record the demo study (G4-bn, Bangla) in FAKE mode,
                                                      # then build its labelled REPLAY copy + badge
    python infra/scripts/demo_seed.py --mode LIVE     # record a LIVE rehearsal instead (needs provider keys)

Writes (git-ignored) under .demo/:
    recordings/<date>-<sha>-<study>-<mode>.events.jsonl   the recorded run, mode = FAKE/LIVE as it really ran
    replays/<run_id>.events.jsonl + .badge.json           the REPLAY copy (mode = REPLAY on every event)

Honesty rules (BR-12, CloudCamp AI Usage 6): the recording keeps its true mode; the replay is always
mode=REPLAY and its badge names the source mode and timestamp, e.g. "REPLAY — recorded run from
2026-12-25T… (FAKE run)". A FAKE recording is never a stand-in for a LIVE result.

Not done here yet (needs Pantha's BE-01/BE-04 and ML-01): writing the demo workspace, study, sources
and both persona packs into Postgres, and serving the replay through POST /v1/runs/{id}:replay.
"""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO), str(REPO / "services" / "core")]

from bebshax.demo import build_replay, diff_except_mode  # noqa: E402
from bebshax.llm import Mode  # noqa: E402
from evals.harness.core import load_golden, run_study  # noqa: E402
from evals.harness.report import git_sha  # noqa: E402


def _rel(p: Path) -> Path:
    return p.relative_to(REPO) if p.is_relative_to(REPO) else p


DEMO_STUDY = "G4-bn"  # 08 §7: Nadia's Dhaka cloud-kitchen lunch box, written in Bangla


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["FAKE", "LIVE", "LOCAL"], default="FAKE")
    ap.add_argument("--study", default=DEMO_STUDY)
    ap.add_argument("--out", type=Path, default=REPO / ".demo")
    args = ap.parse_args(argv)

    gateway = None
    if args.mode != "FAKE":
        sys.path.insert(0, str(REPO / "evals" / "ai04"))
        from run_ai04 import gateway_for  # type: ignore[import-not-found]

        gateway = gateway_for(Mode(args.mode))
    study = load_golden({args.study})[0]
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d%H%M%S")
    rec = asyncio.run(run_study(study, run_id=f"run_DEMO{stamp}", mode=Mode(args.mode), gateway=gateway))
    if rec.status != "PUBLISHED":
        print(f"recording ended {rec.status}: {rec.failure}", file=sys.stderr)
        return 1

    (args.out / "recordings").mkdir(parents=True, exist_ok=True)
    (args.out / "replays").mkdir(parents=True, exist_ok=True)
    rec_path = args.out / "recordings" / f"{dt.date.today()}-{git_sha()}-{args.study}-{args.mode}.events.jsonl"
    rec_path.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in rec.events), encoding="utf-8")

    rep = build_replay(rec.events, f"run_REPLAY{stamp}")
    problems = diff_except_mode(rec.events, rep.events)
    if problems:
        print("replay is not event-identical:", *problems[:10], sep="\n  ", file=sys.stderr)
        return 1
    rep_path = args.out / "replays" / f"{rep.run_id}.events.jsonl"
    rep_path.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in rep.events), encoding="utf-8")
    rep_path.with_suffix("").with_suffix(".badge.json").write_text(
        json.dumps(rep.badge.as_dict(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    print(f"recorded  {rec.run_id}  {args.mode}  {rec.status}  {len(rec.events)} events  degraded={rec.degraded}")
    print(f"           -> {_rel(rec_path)}")
    print(f"replay    {rep.run_id}  REPLAY  event-identical except mode/run_id/id/ts")
    print(f"           -> {_rel(rep_path)}")
    print(f"badge     {rep.badge.label}")
    print("pending   DB seed of workspace/study/sources/persona packs (BE-01, BE-04, ML-01)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

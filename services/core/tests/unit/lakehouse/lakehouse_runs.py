"""Shared fixtures-as-functions for the lakehouse tests: real FAKE workflow runs with the real ML-04/ML-05 tools.

Not a conftest: the agents folder already has one, and both would import as the module `conftest`. Helpers from
the agents tests are imported through test_real_stats / test_skeleton, as test_lakehouse always did.
"""
from __future__ import annotations

import asyncio
import json
import sys
from functools import cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "agents"))
from test_real_stats import RealStatsHarness  # noqa: E402
from test_skeleton import initial  # noqa: E402


@cache
def _run(run_id: str, seed: int) -> str:
    h = RealStatsHarness(run_id=run_id)
    first = asyncio.run(h.runner.start({**initial(), "seed": seed}))
    assert first.status == "AWAITING_APPROVAL"
    assert asyncio.run(h.runner.approve()).status == "PUBLISHED"
    s = h.store
    step = s._steps.get((run_id, "robustness")) or {}
    verdicts = (step.get("update") or {}).get("verdicts", [])
    rec = {"run_id": run_id, "mode": "FAKE", "degraded": False, "seed": seed, "persona_pack": "bn_in_proxy@fake",
           "events": s.events[run_id], "responses": asyncio.run(s.responses(run_id)),
           "stats": asyncio.run(s.stats(run_id)), "claims": asyncio.run(s.claims(run_id)), "verdicts": verdicts,
           "accounting": {"calls": h.ctx.budget.used_calls, "tokens_in": h.ctx.budget.used_tokens,
                          "tokens_out": 0, "cost_usd": 0.0},
           "finished_at": "2026-12-14T00:00:00+00:00"}
    return json.dumps(rec, default=str)   # cached as text so every caller gets its own copy


def finished_run(run_id: str, seed: int, workspace="ws_A", study="std_1") -> dict:
    return {**json.loads(_run(run_id, seed)), "workspace_id": workspace, "study_id": study}


def canonical(stats):
    keys = ("stat_id", "question_id", "scenario_id", "variant", "kind", "n", "value")
    return sorted(json.dumps({k: s[k] for k in keys}, sort_keys=True) for s in stats)

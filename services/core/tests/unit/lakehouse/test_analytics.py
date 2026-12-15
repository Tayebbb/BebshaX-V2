"""AX-BE-04 analytical reads: real DuckDB queries over real Delta tables written from real FAKE runs.

Every figure is checked against the canonical run records it came from, never against the SQL's own output.
"""
from __future__ import annotations

from collections import Counter

import pytest
from lakehouse_runs import finished_run

from bebshax.lakehouse import analytics as an
from bebshax.lakehouse.reads import NotFound
from bebshax.lakehouse.store import Lakehouse


@pytest.fixture(scope="module")
def recorded(tmp_path_factory):
    lh = Lakehouse(str(tmp_path_factory.mktemp("lh")))
    runs = [finished_run(f"run_A{i}", i) for i in (1, 2, 3)]
    for r in runs:
        lh.project_run(r)
    lh.project_run(runs[1])                                          # a retried projection changes nothing
    live = {**finished_run("run_A1", 1), "run_id": "run_V1", "study_id": "std_live", "mode": "LIVE"}
    degraded = {**finished_run("run_A2", 2), "run_id": "run_V2", "study_id": "std_live", "mode": "LIVE",
                "degraded": True}
    for r in (live, degraded):
        lh.project_run(r)
    lh.project_run({**runs[0], "workspace_id": "ws_B"})             # same ids, someone else's workspace
    return lh, runs, live


def _ci(run, q="q1", scn="scn_A"):
    [s] = [s for s in run["stats"] if (s["question_id"], s["scenario_id"], s["variant"], s["kind"])
           == (q, scn, "BASE", "CI")]
    return s


def test_stat_trend_follows_the_canonical_stats_run_by_run(recorded):
    lh, runs, _ = recorded
    trend = an.stat_trend(lh, "ws_A", "std_1", "q1", "scn_A", include_test_runs=True)
    assert [t["run_id"] for t in trend] == ["run_A1", "run_A2", "run_A3"]
    for t, r in zip(trend, runs, strict=True):
        s = _ci(r)
        assert (t["stat_id"], t["n"]) == (s["stat_id"], s["n"])
        assert (t["mean"], t["lo"], t["hi"]) == (s["value"]["mean"], s["value"]["lo"], s["value"]["hi"])
    with pytest.raises(ValueError):
        an.stat_trend(lh, "ws_A", "std_1", "q1", "scn_A", kind="DIST")


def test_invalid_rates_match_the_panel(recorded):
    lh, runs, _ = recorded
    rates = an.invalid_rates(lh, "ws_A", "std_1", include_test_runs=True)
    assert [r["run_id"] for r in rates] == ["run_A1", "run_A2", "run_A3"]
    for got, r in zip(rates, runs, strict=True):
        valid = sum(x["valid"] for x in r["responses"])
        invalid = len(r["responses"]) - valid
        assert (got["n_valid"], got["n_invalid"]) == (valid, invalid)
        assert got["invalid_rate"] == round(invalid / len(r["responses"]), 4)


def test_cost_rollup_sums_the_accounting(recorded):
    lh, runs, _ = recorded
    got = an.cost_rollup(lh, "ws_A", "std_1", include_test_runs=True)
    assert got["runs"] == 3
    assert got["model_calls"] == sum(r["accounting"]["calls"] for r in runs) > 0
    assert got["tokens_in"] == sum(r["accounting"]["tokens_in"] for r in runs) > 0
    assert got["cost_usd"] == 0.0


def test_robustness_counts_match_ml05_verdicts(recorded):
    lh, runs, _ = recorded
    got = an.robustness_counts(lh, "ws_A", "std_1", include_test_runs=True)
    expected = Counter(v["verdict"] for r in runs for v in r["verdicts"])
    assert expected and got["total"] == dict(expected)
    assert got["per_run"]["run_A1"] == dict(Counter(v["verdict"] for v in runs[0]["verdicts"]))


def test_evidence_coverage_counts_claims_and_citations(recorded):
    lh, runs, _ = recorded
    got = an.evidence_coverage(lh, "ws_A", "std_1", include_test_runs=True)
    claims = [c for r in runs for c in r["claims"]]
    expected = Counter((c["type"], c["support"]) for c in claims)
    assert {(g["kind"], g["verdict"]): g["claims"] for g in got} == dict(expected)
    assert sum(g["citations"] for g in got) == sum(len(c["citations"]) for c in claims)
    assert sum(g["uncited"] for g in got) == sum(not c["citations"] for c in claims)


def test_test_and_degraded_runs_stay_out_of_live_aggregates(recorded):
    lh, _, live = recorded
    assert an.stat_trend(lh, "ws_A", "std_1", "q1", "scn_A") == []
    assert an.cost_rollup(lh, "ws_A", "std_1")["runs"] == 0
    rates = an.invalid_rates(lh, "ws_A", "std_live")
    assert [r["run_id"] for r in rates] == ["run_V1"]                # degraded LIVE run left out
    assert len(an.invalid_rates(lh, "ws_A", "std_live", include_test_runs=True)) == 2
    trend = an.stat_trend(lh, "ws_A", "std_live", "q1", "scn_A")
    assert [t["mean"] for t in trend] == [_ci(live)["value"]["mean"]]


def test_other_workspaces_get_not_found_and_never_leak(recorded):
    lh, runs, _ = recorded
    for fn in (an.invalid_rates, an.cost_rollup, an.robustness_counts, an.evidence_coverage):
        with pytest.raises(NotFound):
            fn(lh, "ws_C", "std_1", include_test_runs=True)
        with pytest.raises(NotFound):
            fn(lh, "ws_A", "std_missing", include_test_runs=True)
    with pytest.raises(NotFound):
        an.stat_trend(lh, "ws_C", "std_1", "q1", "scn_A")
    b = an.cost_rollup(lh, "ws_B", "std_1", include_test_runs=True)
    assert b["runs"] == 1 and b["model_calls"] == runs[0]["accounting"]["calls"]


def test_inputs_are_bound_not_spliced(recorded):
    lh, _, _ = recorded
    sneaky = "std_1' OR '1'='1"
    with pytest.raises(NotFound):
        an.cost_rollup(lh, "ws_A", sneaky, include_test_runs=True)
    assert an.stat_trend(lh, "ws_A", "std_1", "q1' OR '1'='1", "scn_A", include_test_runs=True) == []

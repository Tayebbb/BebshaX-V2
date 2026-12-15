"""Analytical reads over recorded runs: fixed, parameterised DuckDB queries, always scoped to one workspace.

Rules shared by every function here (10 §4.2, §4.3):
- No caller-supplied SQL, table names or paths. Inputs are bound as query parameters only.
- Every query filters on workspace_id and only counts runs that have a snapshot manifest in that workspace. A study
  with no snapshot in the caller's workspace raises NotFound, the same whether it is missing or someone else's.
- FAKE, REPLAY and degraded runs are left out of these aggregates unless `include_test_runs=True` is passed, so
  test runs never mix with live evaluation figures. A study that exists but has only such runs returns empty results.
- Gold statistics are read as projected from ML-04; nothing is recomputed here.
Results are plain dicts and lists.
"""
from __future__ import annotations

from .reads import NotFound, _arrow, _query
from .store import Lakehouse

# Runs of the study in the workspace that have a manifest; unless $all, only live, non-degraded runs.
_RUNS = ("WITH runs AS (SELECT run_id, ingested_at FROM snaps WHERE workspace_id = $ws AND study_id = $study "
         "AND ($all OR (mode IN ('LIVE', 'LOCAL') AND NOT degraded))) ")


def _run(lh: Lakehouse, workspace_id: str, study_id: str, include_test_runs: bool, sql: str,
         params: dict | None = None, **tables: str) -> list[dict]:
    snaps = _arrow(lh, "gold/snapshots", None)
    found = _query("SELECT count(*) AS n FROM snaps WHERE workspace_id = ? AND study_id = ?",
                   [workspace_id, study_id], snaps=snaps)
    if not found[0]["n"]:
        raise NotFound(study_id)
    bound = {"ws": workspace_id, "study": study_id, "all": bool(include_test_runs), **(params or {})}
    return _query(_RUNS + sql, bound, snaps=snaps, **{name: _arrow(lh, t, None) for name, t in tables.items()})


def stat_trend(lh: Lakehouse, workspace_id: str, study_id: str, question_id: str, scenario_id: str,
               variant: str = "BASE", kind: str = "CI", include_test_runs: bool = False) -> list[dict]:
    """One statistic's mean and interval across the study's runs, oldest run first."""
    if kind not in ("CI", "DELTA"):
        raise ValueError("Trends are available for CI and DELTA statistics only.")
    return _run(lh, workspace_id, study_id, include_test_runs, """
        SELECT s.run_id, s.stat_id, s.n,
               json_extract(s.value_json, '$.mean')::DOUBLE AS mean,
               json_extract(s.value_json, '$.lo')::DOUBLE AS lo,
               json_extract(s.value_json, '$.hi')::DOUBLE AS hi
        FROM stats s JOIN runs r USING (run_id)
        WHERE s.workspace_id = $ws AND s.question_id = $question AND s.scenario_id = $scenario
          AND s.variant = $variant AND s.kind = $kind
        ORDER BY r.ingested_at, s.run_id""",
                {"question": question_id, "scenario": scenario_id, "variant": variant, "kind": kind},
                stats="gold/panel_stats")


def invalid_rates(lh: Lakehouse, workspace_id: str, study_id: str, include_test_runs: bool = False) -> list[dict]:
    """Valid and invalid panel responses per run, with the invalid share (0 when a run had no responses)."""
    return _run(lh, workspace_id, study_id, include_test_runs, """
        SELECT u.run_id, u.n_valid, u.n_invalid,
               CASE WHEN u.n_valid + u.n_invalid = 0 THEN 0.0
                    ELSE round(u.n_invalid / (u.n_valid + u.n_invalid), 4) END AS invalid_rate
        FROM summary u JOIN runs r USING (run_id)
        WHERE u.workspace_id = $ws
        ORDER BY r.ingested_at, u.run_id""", summary="gold/run_summary")


def cost_rollup(lh: Lakehouse, workspace_id: str, study_id: str, include_test_runs: bool = False) -> dict:
    """Model calls, tokens and cost summed over the study's runs."""
    [row] = _run(lh, workspace_id, study_id, include_test_runs, """
        SELECT count(u.run_id) AS runs, coalesce(sum(u.model_calls), 0)::BIGINT AS model_calls,
               coalesce(sum(u.tokens_in), 0)::BIGINT AS tokens_in,
               coalesce(sum(u.tokens_out), 0)::BIGINT AS tokens_out,
               round(coalesce(sum(u.cost_usd), 0.0), 6) AS cost_usd
        FROM summary u JOIN runs r USING (run_id)
        WHERE u.workspace_id = $ws""", summary="gold/run_summary")
    return {"study_id": study_id, **row}


def robustness_counts(lh: Lakehouse, workspace_id: str, study_id: str, include_test_runs: bool = False) -> dict:
    """ML-05 verdicts counted per verdict, overall and per run."""
    rows = _run(lh, workspace_id, study_id, include_test_runs, """
        SELECT v.run_id, v.verdict, count(*)::BIGINT AS n
        FROM verdicts v JOIN runs r USING (run_id)
        WHERE v.workspace_id = $ws
        GROUP BY v.run_id, v.verdict, r.ingested_at
        ORDER BY r.ingested_at, v.run_id, v.verdict""", verdicts="gold/robustness")
    total: dict[str, int] = {}
    per_run: dict[str, dict[str, int]] = {}
    for r in rows:
        total[r["verdict"]] = total.get(r["verdict"], 0) + r["n"]
        per_run.setdefault(r["run_id"], {})[r["verdict"]] = r["n"]
    return {"study_id": study_id, "total": total, "per_run": per_run}


def evidence_coverage(lh: Lakehouse, workspace_id: str, study_id: str, include_test_runs: bool = False) -> list[dict]:
    """Claims by type and verification verdict, with citation totals and how many claims cite nothing."""
    return _run(lh, workspace_id, study_id, include_test_runs, """
        SELECT c.kind, c.verdict, count(*)::BIGINT AS claims,
               coalesce(sum(c.citation_count), 0)::BIGINT AS citations,
               count(*) FILTER (WHERE coalesce(c.citation_count, 0) = 0)::BIGINT AS uncited
        FROM claims c JOIN runs r USING (run_id)
        WHERE c.workspace_id = $ws
        GROUP BY c.kind, c.verdict
        ORDER BY c.kind, c.verdict""", claims="silver/claims")

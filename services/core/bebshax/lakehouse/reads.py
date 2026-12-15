"""Read side: DuckDB over pinned Delta versions, always scoped to one workspace (10 §4, §7).

There is no free-form SQL: each function runs one fixed, parameterised query. A run or study outside the
caller's workspace raises NotFound, the same as one that does not exist.
"""
from __future__ import annotations

import json

import duckdb

from .store import Lakehouse


class NotFound(Exception):
    pass


def _arrow(lh: Lakehouse, table: str, version: int | None):
    dt = lh.table(table, version)
    if dt is None:
        raise NotFound(table)
    return dt.to_pyarrow_dataset().to_table()


def _query(sql: str, params: list, **tables):
    con = duckdb.connect()
    try:
        for name, data in tables.items():
            con.register(name, data)
        cur = con.execute(sql, params)
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, r, strict=True)) for r in cur.fetchall()]
    finally:
        con.close()


def manifest(lh: Lakehouse, workspace_id: str, run_id: str) -> dict:
    rows = _query("SELECT * FROM s WHERE workspace_id = ? AND run_id = ?", [workspace_id, run_id],
                  s=_arrow(lh, "gold/snapshots", None))
    if not rows:
        raise NotFound(run_id)
    return {**rows[0], "versions": json.loads(rows[0]["versions_json"])}


def snapshot(lh: Lakehouse, workspace_id: str, run_id: str) -> dict:
    """The run's results exactly as they were when it was projected."""
    m = manifest(lh, workspace_id, run_id)
    v = m["versions"]
    scope = [workspace_id, run_id]
    stats = _query("SELECT stat_id, question_id, scenario_id, variant, kind, n, value_json FROM t "
                   "WHERE workspace_id = ? AND run_id = ? ORDER BY stat_id", scope,
                   t=_arrow(lh, "gold/panel_stats", v["gold/panel_stats"]))
    verdicts = _query("SELECT question_id, verdict, base_delta_stat_id, flipped_in FROM t "
                      "WHERE workspace_id = ? AND run_id = ? ORDER BY base_delta_stat_id", scope,
                      t=_arrow(lh, "gold/robustness", v["gold/robustness"]))
    [summary] = _query("SELECT seed, n_valid, n_invalid, model_calls, tokens_in, tokens_out, cost_usd, mode, degraded "
                       "FROM t WHERE workspace_id = ? AND run_id = ?", scope,
                       t=_arrow(lh, "gold/run_summary", v["gold/run_summary"]))
    for s in stats:
        s["value"] = json.loads(s.pop("value_json"))
    return {"snapshot_id": m["snapshot_id"], "run_id": run_id, "study_id": m["study_id"], "synthetic": m["synthetic"],
            "persona_pack": m["persona_pack"], "summary": summary, "stats": stats, "verdicts": verdicts}


def history(lh: Lakehouse, workspace_id: str, study_id: str) -> list[dict]:
    rows = _query("SELECT run_id, snapshot_id, mode, degraded, ingested_at FROM s "
                  "WHERE workspace_id = ? AND study_id = ? ORDER BY ingested_at, run_id",
                  [workspace_id, study_id], s=_arrow(lh, "gold/snapshots", None))
    if not rows:
        raise NotFound(study_id)
    return rows


def compare(lh: Lakehouse, workspace_id: str, left_run: str, right_run: str) -> dict:
    """Per-statistic comparison of two snapshots of the same study. Different studies cannot be compared."""
    a, b = snapshot(lh, workspace_id, left_run), snapshot(lh, workspace_id, right_run)
    if a["study_id"] != b["study_id"]:
        raise ValueError("Only runs of the same study can be compared.")
    right = {s["stat_id"]: s for s in b["stats"]}
    rows = []
    for s in a["stats"]:
        o = right.get(s["stat_id"])
        if o and s["kind"] in ("CI", "DELTA"):
            rows.append({"stat_id": s["stat_id"], "kind": s["kind"], "left": s["value"], "right": o["value"],
                         "left_n": s["n"], "right_n": o["n"],
                         "change": round(o["value"]["mean"] - s["value"]["mean"], 4)})
    return {"study_id": a["study_id"], "left": a["snapshot_id"], "right": b["snapshot_id"],
            "left_seed": a["summary"]["seed"], "right_seed": b["summary"]["seed"],
            "left_mode": a["summary"]["mode"], "right_mode": b["summary"]["mode"], "stats": rows}

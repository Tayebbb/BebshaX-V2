"""AX-BE-04 provenance and reproducibility (10 §4.1, §4.3).

Every row in every layer carries the canonical ids, run mode, degraded flag and schema version; snapshots keep
the synthetic flag; gold statistics equal the ML-04 output exactly. Snapshots read back identically across three
runs, a retried projection and a purge.
"""
from __future__ import annotations

import json

import pytest
from lakehouse_runs import canonical, finished_run

from bebshax.lakehouse import reads
from bebshax.lakehouse.schema import REQUIRED
from bebshax.lakehouse.store import Lakehouse
from bebshax.lakehouse.tables import SCHEMA_VERSION, TABLES


@pytest.fixture(scope="module")
def runs():
    return [finished_run("run_P1", 1), {**finished_run("run_P2", 2), "degraded": True},
            {**finished_run("run_P3", 3), "study_id": "std_2", "mode": "REPLAY"}]


def _rows(lh, table):
    return lh.table(table).to_pyarrow_dataset().to_table().to_pylist()


def test_every_row_in_every_layer_carries_its_provenance(tmp_path, runs):
    lh = Lakehouse(str(tmp_path))
    for r in runs:
        lh.project_run(r)
    by_run = {r["run_id"]: r for r in runs}
    for table in TABLES:
        rows = _rows(lh, table)
        assert {r["run_id"] for r in rows} == set(by_run), table
        for row in rows:
            rec = by_run[row["run_id"]]
            assert all(row[k] not in (None, "") for k in REQUIRED), (table, row)
            assert (row["workspace_id"], row["study_id"]) == (rec["workspace_id"], rec["study_id"])
            assert row["schema_version"] == SCHEMA_VERSION
            assert row["mode"] == rec["mode"] and row["degraded"] is rec["degraded"]
        keys = [(r["workspace_id"], r["run_id"], r["record_id"]) for r in rows]
        assert len(keys) == len(set(keys)), table                      # one row per canonical record

    assert all(r["provenance"] == "SYNTHETIC" for r in _rows(lh, "silver/responses"))
    for snap in _rows(lh, "gold/snapshots"):
        assert snap["synthetic"] is True and snap["persona_pack"] == "bn_in_proxy@fake"
    for r in runs:
        s = reads.snapshot(lh, "ws_A", r["run_id"])
        assert s["synthetic"] is True
        assert (s["summary"]["mode"], s["summary"]["degraded"]) == (r["mode"], r["degraded"])


def test_gold_stats_are_the_canonical_ml04_stats_exactly(tmp_path, runs):
    lh = Lakehouse(str(tmp_path))
    for r in runs:
        lh.project_run(r)
    for r in runs:
        assert canonical(reads.snapshot(lh, "ws_A", r["run_id"])["stats"]) == canonical(r["stats"])
        stored = [x for x in _rows(lh, "gold/panel_stats") if x["run_id"] == r["run_id"]]
        assert {x["record_id"]: json.loads(x["value_json"]) for x in stored} \
            == {s["stat_id"]: s["value"] for s in r["stats"]}
        verdicts = reads.snapshot(lh, "ws_A", r["run_id"])["verdicts"]
        assert sorted((v["question_id"], v["verdict"]) for v in verdicts) \
            == sorted((v["question_id"], v["verdict"]) for v in r["verdicts"])


def test_snapshots_reproduce_across_runs_a_retry_and_a_purge(tmp_path):
    lh = Lakehouse(str(tmp_path))
    runs = [finished_run(f"run_Q{i}", i) for i in (1, 2, 3)]
    manifests, seen = [], {}
    for r in runs:                                                   # read each snapshot right after it lands
        manifests.append(lh.project_run(r))
        seen[r["run_id"]] = reads.snapshot(lh, "ws_A", r["run_id"])
    assert len({json.dumps(m["versions"], sort_keys=True) for m in manifests}) == 3
    assert len({m["snapshot_id"] for m in manifests}) == 3

    counts = {t: len(_rows(lh, t)) for t in TABLES}
    lh.project_run(runs[1])                                          # retried projection: no new rows anywhere
    assert {t: len(_rows(lh, t)) for t in TABLES} == counts
    for rid, snap in seen.items():
        assert reads.snapshot(lh, "ws_A", rid) == snap

    lh.purge_run("ws_A", "run_Q2")
    with pytest.raises(reads.NotFound):
        reads.snapshot(lh, "ws_A", "run_Q2")
    for rid in ("run_Q1", "run_Q3"):
        assert reads.snapshot(lh, "ws_A", rid) == seen[rid]
        assert canonical(seen[rid]["stats"]) == canonical(next(r for r in runs if r["run_id"] == rid)["stats"])
    cmp = reads.compare(lh, "ws_A", "run_Q1", "run_Q3")
    assert (cmp["left_seed"], cmp["right_seed"]) == (1, 3) and cmp["stats"]
    assert [h["run_id"] for h in reads.history(lh, "ws_A", "std_1")] == ["run_Q1", "run_Q3"]

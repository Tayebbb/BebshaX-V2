"""AX-BE-04 acceptance (10 §4): two runs → distinct versioned manifests; the first snapshot reads back unchanged
after the second; retry does not double-count; exact stats parity with ML-04; workspace isolation; deletion policy.
Runs are real FAKE workflow runs with the real ML-04/ML-05 tools, not hand-made rows.
"""
from __future__ import annotations

import pytest
from lakehouse_runs import canonical, finished_run

from bebshax.lakehouse import reads
from bebshax.lakehouse.store import Lakehouse


@pytest.fixture(scope="module")
def runs():
    return finished_run("run_L1", 1), finished_run("run_L2", 2)


def test_snapshots_are_versioned_parity_exact_and_survive_later_runs(tmp_path, runs):
    lh = Lakehouse(str(tmp_path))
    r1, r2 = runs
    m1 = lh.project_run(r1)
    first = reads.snapshot(lh, "ws_A", "run_L1")
    assert canonical(first["stats"]) == canonical(r1["stats"])          # exact parity with ML-04
    assert first["synthetic"] is True and first["summary"]["seed"] == 1

    again = lh.project_run(r1)                                          # retried projection
    m2 = lh.project_run(r2)
    assert m2["versions"] != m1["versions"]
    n_stats = len(lh.table("gold/panel_stats").to_pyarrow_dataset().to_table())
    assert n_stats == len(r1["stats"]) + len(r2["stats"])               # no double count
    assert again["versions"]["gold/panel_stats"] >= m1["versions"]["gold/panel_stats"]
    assert reads.snapshot(lh, "ws_A", "run_L1")["stats"] == first["stats"]   # pinned versions unchanged

    hist = reads.history(lh, "ws_A", "std_1")
    assert [h["run_id"] for h in hist] == ["run_L1", "run_L2"]
    cmp = reads.compare(lh, "ws_A", "run_L1", "run_L2")
    assert cmp["left_seed"] == 1 and cmp["right_seed"] == 2 and cmp["stats"]


def test_other_workspaces_and_other_studies_are_refused(tmp_path, runs):
    lh = Lakehouse(str(tmp_path))
    r1, r2 = runs
    lh.project_run(r1)
    lh.project_run({**r2, "study_id": "std_2"})
    with pytest.raises(reads.NotFound):
        reads.snapshot(lh, "ws_B", "run_L1")
    with pytest.raises(reads.NotFound):
        reads.history(lh, "ws_B", "std_1")
    with pytest.raises(ValueError):
        reads.compare(lh, "ws_A", "run_L1", "run_L2")


def test_purged_run_is_gone_and_time_travel_cannot_restore_it(tmp_path, runs):
    lh = Lakehouse(str(tmp_path))
    r1, r2 = runs
    m1 = lh.project_run(r1)
    lh.project_run(r2)
    lh.purge_run("ws_A", "run_L1")
    with pytest.raises(reads.NotFound):
        reads.snapshot(lh, "ws_A", "run_L1")
    assert reads.snapshot(lh, "ws_A", "run_L2")["stats"]
    try:
        old = lh.table("gold/panel_stats", m1["versions"]["gold/panel_stats"]).to_pyarrow_dataset().to_table()
    except Exception:   # vacuumed data files: the old version can no longer be read at all
        old = None
    assert old is None or "run_L1" not in set(old.column("run_id").to_pylist())

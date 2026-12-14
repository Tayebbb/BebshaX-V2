"""AX-BE-04 retention: expire keeps the newest N runs readable and identical, removes older runs' data for good
(vacuumed, not just hidden), touches no other workspace, and still works together with purge."""
from __future__ import annotations

from pathlib import Path

import pyarrow.parquet as pq
import pytest
from lakehouse_runs import finished_run

from bebshax.lakehouse import analytics as an
from bebshax.lakehouse import reads
from bebshax.lakehouse.store import Lakehouse
from bebshax.lakehouse.tables import TABLES


@pytest.fixture(scope="module")
def runs():
    return [finished_run(f"run_R{i}", i) for i in (1, 2, 3)]


def _run_ids_on_disk(lh: Lakehouse) -> set[str]:
    """Every run id in every data file still on disk, whatever the Delta log says."""
    found = set()
    for t in TABLES:
        for f in Path(lh.path(t)).rglob("*.parquet"):
            found |= set(pq.read_table(f, columns=["run_id"]).column("run_id").to_pylist())
    return found


def _project_all(lh, runs):
    manifests = [lh.project_run(r) for r in runs]
    return manifests, {r["run_id"]: reads.snapshot(lh, "ws_A", r["run_id"]) for r in runs}


def test_expire_keeps_the_newest_runs_identical_and_destroys_the_rest(tmp_path, runs):
    lh = Lakehouse(str(tmp_path))
    manifests, before = _project_all(lh, runs)
    lh.project_run({**runs[0], "workspace_id": "ws_B"})
    b_before = reads.snapshot(lh, "ws_B", "run_R1")

    assert lh.expire("ws_A", keep_last=2) == ["run_R1"]
    with pytest.raises(reads.NotFound):
        reads.snapshot(lh, "ws_A", "run_R1")
    for rid in ("run_R2", "run_R3"):
        assert reads.snapshot(lh, "ws_A", rid) == before[rid]
    assert [h["run_id"] for h in reads.history(lh, "ws_A", "std_1")] == ["run_R2", "run_R3"]
    assert an.cost_rollup(lh, "ws_A", "std_1", include_test_runs=True)["runs"] == 2

    assert reads.snapshot(lh, "ws_B", "run_R1") == b_before            # another workspace is never expired
    try:                                                                # time travel cannot bring it back either
        old = lh.table("gold/panel_stats", manifests[0]["versions"]["gold/panel_stats"])
        old_rows = old.to_pyarrow_dataset().to_table().to_pylist()
    except Exception:
        old_rows = []
    assert not [r for r in old_rows if r["workspace_id"] == "ws_A" and r["run_id"] == "run_R1"]
    on_disk = {(r["workspace_id"], r["run_id"]) for t in TABLES if lh.table(t) is not None
               for r in lh.table(t).to_pyarrow_dataset().to_table(columns=["workspace_id", "run_id"]).to_pylist()}
    assert ("ws_A", "run_R1") not in on_disk and ("ws_B", "run_R1") in on_disk


def test_vacuum_leaves_no_expired_files_behind(tmp_path, runs):
    lh = Lakehouse(str(tmp_path))
    _project_all(lh, runs)
    assert "run_R1" in _run_ids_on_disk(lh)
    lh.expire("ws_A", keep_last=1)
    assert _run_ids_on_disk(lh) == {"run_R3"}


def test_expire_is_a_no_op_within_retention_and_refuses_zero(tmp_path, runs):
    lh = Lakehouse(str(tmp_path))
    assert lh.expire("ws_A", keep_last=3) == []                         # nothing written yet
    _, before = _project_all(lh, runs)
    assert lh.expire("ws_A", keep_last=3) == []
    assert lh.expire("ws_Z", keep_last=1) == []
    assert {rid: reads.snapshot(lh, "ws_A", rid) for rid in before} == before
    with pytest.raises(ValueError):
        lh.expire("ws_A", keep_last=0)


def test_purge_and_new_runs_still_work_after_retention(tmp_path, runs):
    lh = Lakehouse(str(tmp_path))
    _, before = _project_all(lh, runs)
    lh.expire("ws_A", keep_last=2)
    lh.purge_run("ws_A", "run_R2")
    with pytest.raises(reads.NotFound):
        reads.snapshot(lh, "ws_A", "run_R2")
    assert reads.snapshot(lh, "ws_A", "run_R3") == before["run_R3"]

    lh.project_run(runs[0])                                             # re-projected from the canonical record
    again = reads.snapshot(lh, "ws_A", "run_R1")
    assert again["stats"] == before["run_R1"]["stats"] and again["verdicts"] == before["run_R1"]["verdicts"]
    assert lh.expire("ws_A", keep_last=1) == ["run_R3"]
    assert reads.snapshot(lh, "ws_A", "run_R1")["stats"] == before["run_R1"]["stats"]
    assert _run_ids_on_disk(lh) == {"run_R1"}

"""AX-BE-04 write-time schema checks: bad rows, unknown tables and newer stored tables are refused with SchemaError,
and nothing is written when a record is refused. Bronze stays limited to its allowlisted columns."""
from __future__ import annotations

import pyarrow as pa
import pytest
from deltalake import write_deltalake
from lakehouse_runs import finished_run

from bebshax.lakehouse import reads
from bebshax.lakehouse.schema import BRONZE_ALLOWLIST, SchemaError, validate_rows
from bebshax.lakehouse.store import Lakehouse, _now, rows_for
from bebshax.lakehouse.tables import TABLES


@pytest.fixture(scope="module")
def run():
    return finished_run("run_S1", 1)


def _nothing_written(lh):
    assert all(lh.table(t) is None for t in TABLES)


def test_unknown_table_is_refused():
    with pytest.raises(SchemaError, match="Unknown"):
        validate_rows("gold/secrets", [])


def test_wrong_types_are_refused_and_nothing_is_written(tmp_path, run):
    lh = Lakehouse(str(tmp_path))
    bad = {**run, "seed": "one"}                                    # run_summary.seed is int64
    with pytest.raises(SchemaError, match="column type"):
        lh.project_run(bad)
    resp = dict(run["responses"][0])
    resp["answers"] = [{"question_id": "q1", "likert": "very"}]     # likert is int32
    with pytest.raises(SchemaError):
        lh.project_run({**run, "responses": [resp]})
    _nothing_written(lh)


def test_missing_ids_are_refused(tmp_path, run):
    lh = Lakehouse(str(tmp_path))
    for key in ("workspace_id", "study_id", "run_id", "mode"):
        with pytest.raises(SchemaError, match="required"):
            lh.project_run({**run, key: ""})
    row = rows_for(run, _now())["gold/panel_stats"][0]
    with pytest.raises(SchemaError, match="required"):
        validate_rows("gold/panel_stats", [{**row, "record_id": None}])
    with pytest.raises(SchemaError, match="boolean"):
        validate_rows("gold/panel_stats", [{**row, "degraded": "no"}])
    _nothing_written(lh)


def test_unexpected_columns_are_refused_not_dropped(run):
    ev = rows_for(run, _now())["bronze/run_events"][0]
    with pytest.raises(SchemaError, match="does not allow"):
        validate_rows("bronze/run_events", [{**ev, "summary": "Input and policy checks passed."}])
    with pytest.raises(SchemaError, match="does not allow"):
        validate_rows("bronze/run_events", [{**ev, "payload": {"text": "model output"}}])


def test_rows_from_another_schema_version_are_refused(run):
    row = rows_for(run, _now())["gold/run_summary"][0]
    with pytest.raises(SchemaError, match="schema_version"):
        validate_rows("gold/run_summary", [{**row, "schema_version": 2}])


def test_a_newer_stored_table_is_never_appended_to(tmp_path, run):
    lh = Lakehouse(str(tmp_path))
    newer = {**rows_for(run, _now())["gold/run_summary"][0], "schema_version": 2}
    write_deltalake(lh.path("gold/run_summary"), pa.Table.from_pylist([newer], schema=TABLES["gold/run_summary"]),
                    partition_by=["workspace_id"])
    with pytest.raises(SchemaError, match="schema_version"):
        lh.project_run(run)
    assert lh.table("gold/panel_stats") is None                     # refused before any layer was touched


def test_a_stored_table_with_a_different_layout_is_refused(tmp_path, run):
    lh = Lakehouse(str(tmp_path))
    other = pa.schema([("workspace_id", pa.string()), ("run_id", pa.string()), ("text", pa.string())])
    write_deltalake(lh.path("silver/claims"), pa.Table.from_pylist([], schema=other))
    with pytest.raises(SchemaError, match="layout"):
        lh.project_run(run)


def test_a_stored_table_marked_with_another_version_is_refused(tmp_path, run):
    lh = Lakehouse(str(tmp_path))
    write_deltalake(lh.path("gold/robustness"), pa.Table.from_pylist([], schema=TABLES["gold/robustness"]),
                    description="bebshax lakehouse schema_version=3")
    with pytest.raises(SchemaError, match="marked"):
        lh.project_run(run)


def test_bronze_is_sanitised_to_its_allowlist(tmp_path, run):
    assert set(TABLES["bronze/run_events"].names) <= BRONZE_ALLOWLIST
    lh = Lakehouse(str(tmp_path))
    lh.project_run(run)
    bronze = lh.table("bronze/run_events").to_pyarrow_dataset().to_table()
    assert set(bronze.column_names) <= BRONZE_ALLOWLIST
    assert bronze.num_rows == len(run["events"])
    # No free text from payloads, claims or panel answers survives anywhere in bronze.
    texts = {e["payload"]["summary"] for e in run["events"] if isinstance((e.get("payload") or {}).get("summary"), str)}
    texts |= {c["text"] for c in run["claims"]}
    texts |= {a["text"] for r in run["responses"] for a in r["answers"] if "text" in a}
    assert texts
    values = {v for col in bronze.columns for v in col.to_pylist() if isinstance(v, str)}
    assert not (values & texts)
    # Silver claims carry the verdict and a citation count, not the claim text or the quoted source.
    claims = lh.table("silver/claims").to_pyarrow_dataset().to_table()
    assert "text" not in claims.column_names and "quote" not in claims.column_names
    assert reads.snapshot(lh, "ws_A", "run_S1")["summary"]["seed"] == 1

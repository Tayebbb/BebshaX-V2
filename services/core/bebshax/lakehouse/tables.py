"""Delta table layout for the research lakehouse (AX-BE-04, 10 §4).

Bronze: sanitised run events (allowlisted fields only; no model text, no source text).
Silver: valid panel responses and claim verification results; invalid responses are only counted.
Gold:   per-run statistics (projected from the canonical ML-04 output, never recomputed), robustness verdicts,
        run summaries (cost, calls, mode) and snapshot manifests.
Every row carries workspace_id, study_id, run_id, a record id, the schema version, run mode and degraded flag.
Tables are partitioned by workspace_id. Writes are MERGE on (workspace_id, run_id, record_id): a retried
projection never double-counts.
"""
from __future__ import annotations

import pyarrow as pa

SCHEMA_VERSION = 1

_COMMON = [("workspace_id", pa.string()), ("study_id", pa.string()), ("run_id", pa.string()),
           ("record_id", pa.string()), ("schema_version", pa.int32()), ("mode", pa.string()),
           ("degraded", pa.bool_()), ("ingested_at", pa.string())]

TABLES: dict[str, pa.Schema] = {
    "bronze/run_events": pa.schema(_COMMON + [("seq", pa.int64()), ("type", pa.string()), ("node", pa.string()),
                                              ("ts", pa.string())]),
    "silver/responses": pa.schema(_COMMON + [("persona_id", pa.string()), ("scenario_id", pa.string()),
                                             ("variant", pa.string()), ("question_id", pa.string()),
                                             ("likert", pa.int32()), ("choice", pa.string()),
                                             ("provenance", pa.string())]),
    "silver/claims": pa.schema(_COMMON + [("claim_id", pa.string()), ("kind", pa.string()),
                                          ("verdict", pa.string()), ("citation_count", pa.int32())]),
    "gold/panel_stats": pa.schema(_COMMON + [("stat_id", pa.string()), ("question_id", pa.string()),
                                             ("scenario_id", pa.string()), ("variant", pa.string()),
                                             ("kind", pa.string()), ("n", pa.int64()), ("value_json", pa.string())]),
    "gold/robustness": pa.schema(_COMMON + [("question_id", pa.string()), ("verdict", pa.string()),
                                            ("base_delta_stat_id", pa.string()), ("flipped_in", pa.string())]),
    "gold/run_summary": pa.schema(_COMMON + [("seed", pa.int64()), ("n_valid", pa.int64()), ("n_invalid", pa.int64()),
                                             ("model_calls", pa.int64()), ("tokens_in", pa.int64()),
                                             ("tokens_out", pa.int64()), ("cost_usd", pa.float64()),
                                             ("finished_at", pa.string())]),
    "gold/snapshots": pa.schema(_COMMON + [("snapshot_id", pa.string()), ("versions_json", pa.string()),
                                           ("persona_pack", pa.string()), ("synthetic", pa.bool_())]),
}

PROJECTED = [t for t in TABLES if t != "gold/snapshots"]

"""Write-time schema checks for the research lakehouse (AX-BE-04, 10 §4.1).

Nothing reaches a Delta table unless every row fits that table's pyarrow schema exactly:
- the table must be one of the known layers (TABLES);
- a row may only carry the table's own columns, so an unexpected field (model output, source text, a prompt)
  is refused rather than silently dropped; bronze in particular stays limited to its allowlist;
- the provenance columns every row must carry (REQUIRED) cannot be missing or empty;
- values must convert to the column types without guessing;
- an existing table must have been written with this code's column layout and schema version. A table written
  by a newer (or older) layout is never appended to: that needs an explicit migration, not a silent mix.
"""
from __future__ import annotations

import pyarrow as pa
import pyarrow.compute as pc
from deltalake import DeltaTable

from .tables import SCHEMA_VERSION, TABLES


class SchemaError(ValueError):
    """A record or table that does not match the lakehouse schema. Nothing was written."""


REQUIRED = ("workspace_id", "study_id", "run_id", "record_id", "schema_version", "mode", "degraded", "ingested_at")

# Bronze keeps only these columns: ids and event metadata, never payload text (10 §4.1 "sanitized allowlisted").
BRONZE_ALLOWLIST = frozenset(REQUIRED) | {"seq", "type", "node", "ts"}

TABLE_DESCRIPTION = f"bebshax lakehouse schema_version={SCHEMA_VERSION}"


def schema_for(table: str) -> pa.Schema:
    if table not in TABLES:
        raise SchemaError(f"Unknown lakehouse table {table!r}.")
    return TABLES[table]


def validate_rows(table: str, rows: list[dict]) -> pa.Table:
    """Return the rows as an Arrow table in the exact table schema, or raise SchemaError."""
    schema = schema_for(table)
    if table.startswith("bronze/") and not set(schema.names) <= BRONZE_ALLOWLIST:
        raise SchemaError(f"{table} declares columns outside the bronze allowlist.")
    allowed = set(schema.names)
    for i, row in enumerate(rows):
        extra = set(row) - allowed
        if extra:
            raise SchemaError(f"{table} row {i} has columns the table does not allow: {sorted(extra)}.")
        missing = [k for k in REQUIRED if row.get(k) is None or row.get(k) == ""]
        if missing:
            raise SchemaError(f"{table} row {i} is missing required ids: {missing}.")
        if row["schema_version"] != SCHEMA_VERSION:
            raise SchemaError(f"{table} row {i} has schema_version {row['schema_version']}, "
                              f"this writer only writes {SCHEMA_VERSION}.")
        if not isinstance(row["degraded"], bool):
            raise SchemaError(f"{table} row {i}: degraded must be a boolean.")
    try:
        return pa.Table.from_pylist(rows, schema=schema)
    except (pa.ArrowInvalid, pa.ArrowTypeError, OverflowError) as e:
        raise SchemaError(f"{table}: a value does not fit the column type ({e}).") from e


def check_stored(table: str, dt: DeltaTable | None) -> None:
    """Refuse to write into an existing table whose stored layout or schema_version differs from this writer's."""
    if dt is None:
        return
    expected = schema_for(table)
    stored = pa.schema(dt.schema().to_arrow())
    if [(f.name, f.type) for f in stored] != [(f.name, f.type) for f in expected]:
        raise SchemaError(f"{table} on disk has a different column layout; migrate it before writing.")
    desc = dt.metadata().description
    if desc and desc != TABLE_DESCRIPTION:
        raise SchemaError(f"{table} on disk is marked {desc!r}; this writer is {TABLE_DESCRIPTION!r}.")
    versions = dt.to_pyarrow_dataset().to_table(columns=["schema_version"]).column("schema_version")
    if len(versions):
        seen = sorted(v for v in pc.unique(versions).to_pylist() if v is not None)
        if seen != [SCHEMA_VERSION]:
            raise SchemaError(f"{table} on disk holds schema_version {seen}; this writer is {SCHEMA_VERSION}.")

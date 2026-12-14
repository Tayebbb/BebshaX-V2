"""Unit tests for Chunk 4 Ticket 01 database models and migration metadata."""
from __future__ import annotations

import importlib.util
from pathlib import Path

from bebshax.data.models import ApiIdempotency, RunDispatch, RunEvent
from bebshax.data.repository import _TABLES


def test_run_lifecycle_models_have_required_columns() -> None:
    assert "request_hash" in ApiIdempotency.__table__.c
    assert "response_etag" in ApiIdempotency.__table__.c
    assert "dedupe_key" in RunEvent.__table__.c
    index_names = {idx.name for idx in RunEvent.__table__.indexes}
    assert "uq_run_event_dedupe" in index_names

    assert RunDispatch in _TABLES
    for col in (
        "id",
        "workspace_id",
        "run_id",
        "phase",
        "job_kind",
        "idempotency_key",
        "payload",
        "job_id",
        "dispatched_at",
        "created_at",
    ):
        assert col in RunDispatch.__table__.c


def test_migration_0006_links_to_0005() -> None:
    path = (
        Path(__file__).resolve().parents[3]
        / "bebshax/data/migrations/versions/0006_run_lifecycle_foundation.py"
    )
    assert path.exists()
    spec = importlib.util.spec_from_file_location("m0006", path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.revision == "0006_run_lifecycle_foundation"
    assert mod.down_revision == "0005_source_staged_upload"

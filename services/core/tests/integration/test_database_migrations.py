"""Run the application baseline against disposable PostgreSQL databases."""

from uuid import uuid4

from alembic import command
from alembic.migration import MigrationContext
import psycopg
import pytest
from sqlalchemy import create_engine, inspect

from bebshax.data.database import database_url
from bebshax.data.models import Base
from bebshax.jobs import apply_migrations

APPLICATION_TABLES = set("""
    user workspace study scenario source source_chunk run run_step run_event api_idempotency
    persona_pack panel_member panel_response panel_stat claim citation contradiction brief model_call
""".split())
POST_BASELINE_TABLES = {"source_ingestion_request", "source_staged_upload", "run_dispatch", "run_admission",
                        "projection_outbox", "interview", "interview_turn"}
POST_BASELINE_COLUMNS = {
    "source_chunk": {"embedding", "embedding_space"},
    "run": {"terminal_at", "recording_expired_at", "fake_artifacts"},
    "run_event": {"dedupe_key"},
    "api_idempotency": {"request_hash", "response_etag"},
}
QUEUE_TABLES = {"jobs", "jobs_schema_migrations"}
BASELINE = "0001_baseline"


def _queue_state(dsn):
    with psycopg.connect(dsn) as conn:
        return (
            conn.execute("SELECT * FROM jobs ORDER BY id").fetchall(),
            conn.execute("SELECT * FROM jobs_schema_migrations ORDER BY version").fetchall(),
        )


@pytest.mark.parametrize("with_queue", [False, True], ids=["empty", "queue-present"])
def test_baseline_round_trip(disposable_database, alembic_config, with_queue):
    config = alembic_config
    engine = create_engine(database_url())
    existing_tables = QUEUE_TABLES if with_queue else set()
    if with_queue:
        apply_migrations(disposable_database)
        with psycopg.connect(disposable_database) as conn:
            conn.execute(
                "INSERT INTO jobs (id, kind, payload, run_id, idempotency_key) VALUES (%s, %s, %s, %s, %s)",
                (uuid4(), "sample", '{"hello": "world"}', "run_Independent", "sample-key"),
            )
        original_queue = _queue_state(disposable_database)
        assert [len(rows) for rows in original_queue] == [1, 2]

    try:
        assert set(inspect(engine).get_table_names()) == existing_tables
        assert set(Base.metadata.tables) - POST_BASELINE_TABLES == APPLICATION_TABLES
        for first_upgrade in (True, False):
            command.upgrade(config, BASELINE)
            with engine.connect() as conn:
                assert MigrationContext.configure(conn).get_current_revision() == BASELINE
                inspector = inspect(conn)
                assert set(inspector.get_table_names()) == (
                    APPLICATION_TABLES | existing_tables | {"alembic_version"}
                )
                for name in APPLICATION_TABLES:
                    columns = {column["name"]: column for column in inspector.get_columns(name)}
                    expected_columns = set(Base.metadata.tables[name].c.keys()) - POST_BASELINE_COLUMNS.get(name, set())
                    assert set(columns) == expected_columns
                    assert columns["created_at"]["type"].timezone
                    assert not columns["created_at"]["nullable"]
                vector = next(c for c in inspector.get_columns("source_chunk") if c["name"] == "tsv")
                assert vector["computed"]["persisted"] and "simple" in vector["computed"]["sqltext"]
                gin = next(i for i in inspector.get_indexes("source_chunk") if i["name"] == "ix_source_chunk_tsv")
                assert gin["dialect_options"]["postgresql_using"] == "gin"
            if with_queue:
                assert _queue_state(disposable_database) == original_queue
            if first_upgrade:
                command.downgrade(config, "base")
                with engine.connect() as conn:
                    assert MigrationContext.configure(conn).get_current_revision() is None
                    assert set(inspect(conn).get_table_names()) == existing_tables | {"alembic_version"}
                if with_queue:
                    assert _queue_state(disposable_database) == original_queue
        command.upgrade(config, "head")
        command.check(config)
        assert set(inspect(engine).get_table_names()) == (
            APPLICATION_TABLES | POST_BASELINE_TABLES | existing_tables | {"alembic_version"}
        )
        if with_queue:
            assert _queue_state(disposable_database) == original_queue
    finally:
        engine.dispose()

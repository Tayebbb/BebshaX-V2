"""AX-BE-01: the projection outbox migrates up and down cleanly and is workspace-scoped and idempotent."""
from __future__ import annotations

from alembic import command
from sqlalchemy import create_engine, inspect

from bebshax.data.database import database_url


def test_outbox_round_trip_and_constraints(disposable_database, alembic_config):
    engine = create_engine(database_url())
    command.upgrade(alembic_config, "head")
    ins = inspect(engine)
    assert "projection_outbox" in ins.get_table_names()
    [fk] = ins.get_foreign_keys("projection_outbox")
    assert fk["constrained_columns"] == ["workspace_id", "run_id"] and fk["referred_table"] == "run"
    assert fk["options"].get("ondelete") == "CASCADE"
    uniques = {u["name"]: u["column_names"] for u in ins.get_unique_constraints("projection_outbox")}
    assert uniques["uq_projection_outbox_version"] == ["workspace_id", "run_id", "target", "source_version"]
    checks = {c["name"] for c in ins.get_check_constraints("projection_outbox")}
    assert {"ck_projection_outbox_target", "ck_projection_outbox_state"} <= checks
    command.downgrade(alembic_config, "0009_source_embedding_space")
    assert "projection_outbox" not in inspect(engine).get_table_names()
    command.upgrade(alembic_config, "head")
    assert "projection_outbox" in inspect(engine).get_table_names()
    engine.dispose()

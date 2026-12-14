"""Add terminal_at and recording_expired_at columns to run for 30-day recording expiry."""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0007_run_recording_expiry"
down_revision = "0006_run_lifecycle_foundation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("run", sa.Column("terminal_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("run", sa.Column("recording_expired_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index(
        "ix_run_recording_expiry",
        "run",
        ["terminal_at"],
        unique=False,
        postgresql_where=sa.text("terminal_at IS NOT NULL AND recording_expired_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index(
        "ix_run_recording_expiry",
        table_name="run",
        postgresql_where=sa.text("terminal_at IS NOT NULL AND recording_expired_at IS NULL"),
    )
    op.drop_column("run", "recording_expired_at")
    op.drop_column("run", "terminal_at")

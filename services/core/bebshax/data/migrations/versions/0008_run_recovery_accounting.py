"""Persist FAKE artifacts and Run admissions independently of Study retention."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0008_run_recovery_accounting"
down_revision = "0007_run_recording_expiry"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("run", sa.Column("fake_artifacts", JSONB(), server_default="{}", nullable=False))
    op.create_table(
        "run_admission",
        sa.Column("run_id", sa.String(40), primary_key=True),
        sa.Column("user_id", sa.String(40), sa.ForeignKey("user.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_run_admission_user_created_at", "run_admission", ["user_id", "created_at"])
    op.execute("""
        INSERT INTO run_admission (run_id, user_id, created_at)
        SELECT run.id, workspace.owner_user_id, run.created_at
        FROM run JOIN workspace ON workspace.id = run.workspace_id
        WHERE workspace.owner_user_id IS NOT NULL AND run.mode <> 'REPLAY'
          AND run.created_at > now() - interval '1 hour'
    """)

    op.execute("""
        UPDATE run SET terminal_at = COALESCE(
            (SELECT ts FROM run_event WHERE run_id = run.id AND seq = run.event_seq
             AND type IN ('run.completed', 'run.failed', 'run.cancelled')),
            updated_at
        )
        WHERE terminal_at IS NULL AND status NOT IN ('PLANNING', 'AWAITING_APPROVAL', 'QUEUED', 'RUNNING', 'VERIFYING')
    """)


def downgrade() -> None:
    op.drop_index("ix_run_admission_user_created_at", table_name="run_admission")
    op.drop_table("run_admission")
    op.drop_column("run", "fake_artifacts")

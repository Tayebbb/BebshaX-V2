"""Add durable source_ingestion_request table for BE-06 handoff."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0004_source_ingestion_request"
down_revision = "0003_demo_workspace_singleton"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "source_ingestion_request",
        sa.Column(
            "id",
            sa.String(length=40),
            server_default=sa.text("bebshax_resource_id('sir'::text)"),
            nullable=False,
        ),
        sa.Column("source_id", sa.String(length=40), nullable=False),
        sa.Column("job_kind", sa.String(length=64), server_default="source.ingest", nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="PENDING", nullable=False),
        sa.Column(
            "payload",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("workspace_id", sa.String(length=40), nullable=False),
        sa.CheckConstraint("status IN ('PENDING', 'DISPATCHED')", name=op.f("ck_source_ingestion_request_status")),
        sa.CheckConstraint("length(job_kind) >= 1", name=op.f("ck_source_ingestion_request_job_kind")),
        sa.CheckConstraint("length(idempotency_key) >= 1", name=op.f("ck_source_ingestion_request_idempotency_key")),
        sa.ForeignKeyConstraint(["workspace_id", "source_id"], ["source.workspace_id", "source.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_source_ingestion_request")),
        sa.UniqueConstraint("source_id", name=op.f("uq_source_ingestion_request_source_id")),
        sa.UniqueConstraint("idempotency_key", name=op.f("uq_source_ingestion_request_idempotency_key")),
    )


def downgrade():
    op.drop_table("source_ingestion_request")

"""Add private source_staged_upload table for durable file Source staging."""

from alembic import op
import sqlalchemy as sa

revision = "0005_source_staged_upload"
down_revision = "0004_source_ingestion_request"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "source_staged_upload",
        sa.Column(
            "id",
            sa.String(length=40),
            server_default=sa.text("bebshax_resource_id('ssu'::text)"),
            nullable=False,
        ),
        sa.Column("source_id", sa.String(length=40), nullable=False),
        sa.Column("content_type", sa.String(length=128), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("workspace_id", sa.String(length=40), nullable=False),
        sa.CheckConstraint("length(content_type) >= 1", name=op.f("ck_source_staged_upload_content_type")),
        sa.CheckConstraint("octet_length(content) <= 10485760", name=op.f("ck_source_staged_upload_max_bytes")),
        sa.ForeignKeyConstraint(["workspace_id", "source_id"], ["source.workspace_id", "source.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_source_staged_upload")),
        sa.UniqueConstraint("source_id", name=op.f("uq_source_staged_upload_source_id")),
    )


def downgrade():
    op.drop_table("source_staged_upload")

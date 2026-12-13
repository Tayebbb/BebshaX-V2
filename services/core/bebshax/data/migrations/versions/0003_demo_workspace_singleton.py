"""Enforce a single ownerless DEMO Workspace per environment."""

from alembic import op
import sqlalchemy as sa

revision = "0003_demo_workspace_singleton"
down_revision = "0002_source_chunk_embedding"
branch_labels = None
depends_on = None


def upgrade():
    op.create_index(
        "uq_workspace_demo_singleton",
        "workspace",
        ["kind"],
        unique=True,
        postgresql_where=sa.text("kind = 'DEMO'"),
    )


def downgrade():
    op.drop_index("uq_workspace_demo_singleton", table_name="workspace")

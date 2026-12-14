"""Track the verified embedding space on each Source Chunk."""

from alembic import op
import sqlalchemy as sa

revision = "0009_source_embedding_space"
down_revision = "0008_run_recovery_accounting"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("source_chunk", sa.Column("embedding_space", sa.String(64)))


def downgrade():
    op.drop_column("source_chunk", "embedding_space")

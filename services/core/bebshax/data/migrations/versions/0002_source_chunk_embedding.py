"""Store Gemini Embedding 2 vectors on Source Chunks."""

from alembic import op
from pgvector.sqlalchemy import VECTOR
import sqlalchemy as sa

revision = "0002_source_chunk_embedding"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.add_column("source_chunk", sa.Column("embedding", VECTOR(768), nullable=True))
    op.create_index(
        "ix_source_chunk_embedding",
        "source_chunk",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )


def downgrade():
    op.drop_index("ix_source_chunk_embedding", table_name="source_chunk")
    op.drop_column("source_chunk", "embedding")
    # The extension may have been provisioned separately or be used by other tables.

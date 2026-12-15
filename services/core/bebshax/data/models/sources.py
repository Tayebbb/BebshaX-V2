"""Ingested Sources, full-text search vectors, and optional embeddings."""

from pgvector.sqlalchemy import VECTOR
from sqlalchemy import (
    BigInteger, CheckConstraint, Computed, DateTime, Index, Integer, LargeBinary, String,
    UniqueConstraint, text,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import mapped_column

from .base import Base, Created, Scoped, Updated, allowed, reference, resource_id, study_reference


class Source(Created, Scoped, Base):
    __tablename__ = "source"

    id = resource_id("src")
    study_id = mapped_column(String(40), nullable=False)
    kind = mapped_column(String(8), nullable=False)
    uri = mapped_column(String(2048))
    title = mapped_column(String(300), nullable=False)
    content_hash = mapped_column(String(128))
    status = mapped_column(String(8), nullable=False, server_default="PENDING")
    bytes = mapped_column(BigInteger)
    error_message = mapped_column(String(1000))
    fetched_at = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        study_reference(),
        UniqueConstraint("workspace_id", "id"),
        UniqueConstraint("study_id", "content_hash"),
        Index("ix_source_study_cursor", study_id, text("created_at DESC"), text("id DESC")),
        allowed("kind", "URL FILE SEARCH"),
        allowed("status", "PENDING READY FAILED"),
        CheckConstraint("bytes >= 0", name="bytes"),
        CheckConstraint("length(title) >= 1", name="title"),
    )


class SourceChunk(Created, Scoped, Base):
    __tablename__ = "source_chunk"

    id = resource_id("chk")
    source_id = mapped_column(String(40), nullable=False)
    ordinal = mapped_column(Integer, nullable=False)
    text = mapped_column(String(4000), nullable=False)
    char_start = mapped_column(Integer, nullable=False)
    char_end = mapped_column(Integer, nullable=False)
    tsv = mapped_column(TSVECTOR, Computed("to_tsvector('simple'::regconfig, text)", persisted=True),
                        nullable=False)
    embedding = mapped_column(VECTOR(768), nullable=True)
    embedding_space = mapped_column(String(64), nullable=True)
    __table_args__ = (
        reference("workspace_id source_id", "source", "workspace_id id", cascade=True),
        UniqueConstraint("source_id", "ordinal"),
        CheckConstraint("ordinal >= 0", name="ordinal"),
        CheckConstraint("char_start >= 0 AND char_end > char_start", name="offsets"),
        Index("ix_source_chunk_tsv", tsv, postgresql_using="gin"),
        Index("ix_source_chunk_embedding", embedding, postgresql_using="hnsw",
              postgresql_ops={"embedding": "vector_cosine_ops"}),
    )


class SourceIngestionRequest(Created, Updated, Scoped, Base):
    """Durable application-owned ingestion handoff record for BE-06.

    Kept in the application schema (rather than the INF-05 `jobs` table) so
    Source creation commits atomically with its handoff record and cascades
    cleanly on Source or Study deletion without dispatching unknown job kinds
    to active workers before BE-06 is ready.
    """

    __tablename__ = "source_ingestion_request"

    id = resource_id("sir")
    source_id = mapped_column(String(40), nullable=False)
    job_kind = mapped_column(String(64), nullable=False, server_default="source.ingest")
    idempotency_key = mapped_column(String(128), nullable=False)
    status = mapped_column(String(16), nullable=False, server_default="PENDING")
    payload = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    __table_args__ = (
        reference("workspace_id source_id", "source", "workspace_id id", cascade=True),
        UniqueConstraint("source_id"),
        UniqueConstraint("idempotency_key"),
        allowed("status", "PENDING DISPATCHED"),
        CheckConstraint("length(job_kind) >= 1", name="job_kind"),
        CheckConstraint("length(idempotency_key) >= 1", name="idempotency_key"),
    )


class SourceStagedUpload(Created, Scoped, Base):
    """Private PostgreSQL staging bytes for uploaded file Sources awaiting BE-06."""

    __tablename__ = "source_staged_upload"

    id = resource_id("ssu")
    source_id = mapped_column(String(40), nullable=False)
    content_type = mapped_column(String(128), nullable=False)
    content = mapped_column(LargeBinary, nullable=False)
    __table_args__ = (
        reference("workspace_id source_id", "source", "workspace_id id", cascade=True),
        UniqueConstraint("source_id"),
        CheckConstraint("length(content_type) >= 1", name="content_type"),
        CheckConstraint("octet_length(content) <= 10485760", name="max_bytes"),
    )

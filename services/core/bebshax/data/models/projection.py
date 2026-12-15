"""Projection outbox (AX-BE-01, 10 §4–5): a published run's canonical records are projected into the
optional graph and lakehouse stores by worker jobs. The outbox row is written in the same transaction as
the canonical change, so a projection is never lost and never blocks the run.

One row per (workspace, run, target, source_version): re-enqueueing the same version is a no-op, a newer
version supersedes it. Status is separate from run success.
"""

from sqlalchemy import CheckConstraint, DateTime, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import mapped_column

from .base import Base, Created, Scoped, Updated, allowed, resource_id, run_reference


class ProjectionOutbox(Created, Updated, Scoped, Base):
    __tablename__ = "projection_outbox"

    id = resource_id("prj")
    run_id = mapped_column(String(40), nullable=False)
    target = mapped_column(String(16), nullable=False)
    source_version = mapped_column(Integer, nullable=False)
    state = mapped_column(String(16), nullable=False, server_default="PENDING")
    attempts = mapped_column(Integer, nullable=False, server_default="0")
    error_code = mapped_column(String(64))
    last_error = mapped_column(Text)
    processed_at = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        run_reference(),
        UniqueConstraint("workspace_id", "run_id", "target", "source_version", name="uq_projection_outbox_version"),
        Index("ix_projection_outbox_pending", "state", "created_at"),
        allowed("target", "GRAPH LAKEHOUSE"),
        allowed("state", "PENDING DONE ERROR STALE"),
        CheckConstraint("source_version >= 0", name="source_version"),
        CheckConstraint("attempts >= 0", name="attempts"),
    )

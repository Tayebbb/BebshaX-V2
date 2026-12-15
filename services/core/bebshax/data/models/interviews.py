"""Simulated persona interviews (AI-10, FR-15) and their turns."""

from sqlalchemy import Boolean, CheckConstraint, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import mapped_column

from .base import Base, Created, Scoped, allowed, reference, resource_id, run_reference


class Interview(Created, Scoped, Base):
    __tablename__ = "interview"

    id = resource_id("int")
    run_id = mapped_column(String(40), nullable=False)
    persona_id = mapped_column(String(64), nullable=False)
    probe = mapped_column(String(300), nullable=False)
    __table_args__ = (
        run_reference(),
        UniqueConstraint("workspace_id", "id"),
        Index("ix_interview_run_persona", run_id, persona_id),
    )


class InterviewTurn(Created, Scoped, Base):
    __tablename__ = "interview_turn"

    id = resource_id("trn")
    interview_id = mapped_column(String(40), nullable=False)
    ordinal = mapped_column(Integer, nullable=False)
    role = mapped_column(String(8), nullable=False)
    text = mapped_column(Text, nullable=False)
    drift_flag = mapped_column(Boolean, nullable=False, server_default="false")
    stated_facts = mapped_column(JSONB, nullable=False, server_default="[]")
    __table_args__ = (
        reference("workspace_id interview_id", "interview", "workspace_id id", cascade=True),
        UniqueConstraint("interview_id", "ordinal", "role"),
        allowed("role", "USER PERSONA"),
        CheckConstraint("ordinal >= 1", name="ordinal"),
    )

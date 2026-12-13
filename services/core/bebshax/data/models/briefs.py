"""Published research artifacts and durable Citation pointers."""

from sqlalchemy import CheckConstraint, DateTime, Index, Integer, String, Text, UniqueConstraint, text as sql_text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import mapped_column

from .base import Base, Created, Scoped, allowed, reference, resource_id, run_reference, run_study_reference
from .runs import NODES


class Claim(Created, Scoped, Base):
    __tablename__ = "claim"

    id = resource_id("clm")
    run_id = mapped_column(String(40), nullable=False)
    type = mapped_column(String(16), nullable=False)
    section = mapped_column(String(16), nullable=False)
    hypothesis_id = mapped_column(String(3))
    text = mapped_column(String(600), nullable=False)
    support = mapped_column(String(16), nullable=False)
    robustness = mapped_column(String(16))
    node = mapped_column(String(32), nullable=False)
    __table_args__ = (
        run_reference(),
        UniqueConstraint("workspace_id", "run_id", "id"),
        Index("ix_claim_run_section", run_id, section),
        Index("ix_claim_run_cursor", run_id, sql_text("created_at DESC"), sql_text("id DESC")),
        allowed("type", "EVIDENCE SYNTHETIC ASSUMPTION"),
        allowed("section", "SUMMARY EVIDENCE PANEL ROBUSTNESS CONTRADICTIONS ASSUMPTIONS VALIDATION_PLAN LIMITATIONS"),
        allowed("support", "SUPPORTED PARTIAL UNSUPPORTED CONTRADICTED"),
        allowed("robustness", "STABLE FRAGILE INCONCLUSIVE"),
        allowed("node", NODES),
        CheckConstraint("length(text) >= 5", name="text"),
        CheckConstraint("hypothesis_id ~ '^h[0-9]{1,2}$'", name="hypothesis_id"),
    )


class Citation(Created, Scoped, Base):
    __tablename__ = "citation"

    id = resource_id("cit")
    run_id = mapped_column(String(40), nullable=False)
    claim_id = mapped_column(String(40), nullable=False, index=True)
    target_kind = mapped_column(String(16), nullable=False)
    target_id = mapped_column(String(40), nullable=False)
    char_start = mapped_column(Integer)
    char_end = mapped_column(Integer)
    __table_args__ = (
        reference("workspace_id run_id claim_id", "claim", "workspace_id run_id id", cascade=True),
        allowed("target_kind", "CHUNK PANEL_STAT RESPONSE"),
        CheckConstraint(
            "(target_kind = 'CHUNK' AND target_id ~ '^chk_[0-9A-Za-z]+$') OR "
            "(target_kind = 'PANEL_STAT' AND target_id ~ '^st_[0-9A-Za-z]+$') OR "
            "(target_kind = 'RESPONSE' AND target_id ~ '^rsp_[0-9A-Za-z]+$')",
            name="target_prefix",
        ),
        CheckConstraint(
            "(char_start IS NULL AND char_end IS NULL) OR "
            "(target_kind = 'CHUNK' AND char_start IS NOT NULL AND char_end IS NOT NULL "
            "AND char_start >= 0 AND char_end > char_start)",
            name="offsets",
        ),
    )


class Contradiction(Created, Scoped, Base):
    __tablename__ = "contradiction"

    id = resource_id("ctr")
    run_id = mapped_column(String(40), nullable=False, index=True)
    claim_a_id = mapped_column(String(40), nullable=False)
    claim_b_id = mapped_column(String(40), nullable=False)
    explanation = mapped_column(Text, nullable=False)
    __table_args__ = (
        run_reference(),
        reference("workspace_id run_id claim_a_id", "claim", "workspace_id run_id id", cascade=True),
        reference("workspace_id run_id claim_b_id", "claim", "workspace_id run_id id", cascade=True),
        CheckConstraint("claim_a_id <> claim_b_id", name="distinct_claims"),
    )


class Brief(Created, Scoped, Base):
    __tablename__ = "brief"

    id = resource_id("brf")
    run_id = mapped_column(String(40), nullable=False, unique=True)
    study_id = mapped_column(String(40), nullable=False)
    sections = mapped_column(JSONB, nullable=False)
    validation_plan = mapped_column(JSONB, nullable=False)
    claim_counts = mapped_column(JSONB, nullable=False)
    withheld_claims_count = mapped_column(Integer, nullable=False, server_default=sql_text("0"))
    disclaimer = mapped_column(String(1000), nullable=False)
    attribution = mapped_column(String(1000), nullable=False)
    published_at = mapped_column(DateTime(timezone=True), nullable=False)
    __table_args__ = (
        run_study_reference(),
        CheckConstraint("withheld_claims_count >= 0", name="withheld_claims_count"),
        CheckConstraint("length(disclaimer) >= 1 AND length(attribution) >= 1", name="disclosure"),
    )

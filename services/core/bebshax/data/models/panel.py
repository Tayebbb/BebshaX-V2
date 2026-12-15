"""Selected personas, simulated results, and model accounting."""

from sqlalchemy import BigInteger, Boolean, CheckConstraint, Float, Index, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import mapped_column

from .base import (
    Base, Created, Scoped, allowed, reference, resource_id, run_reference,
    run_study_reference, scenario_reference,
)

VARIANTS = "BASE PARAPHRASE REORDER ALT_MODEL"


class PanelMember(Created, Scoped, Base):
    __tablename__ = "panel_member"

    run_id = mapped_column(String(40), primary_key=True)
    persona_id = mapped_column(String(64), primary_key=True)
    pack_id = mapped_column(String(40), nullable=False)
    rank = mapped_column(Integer, nullable=False)
    score = mapped_column(Float, nullable=False)
    card = mapped_column(JSONB, nullable=False)
    selection_meta = mapped_column(JSONB, nullable=False)
    __table_args__ = (
        reference("workspace_id run_id pack_id", "run", "workspace_id id pack_id", cascade=True),
        UniqueConstraint("workspace_id", "run_id", "persona_id"),
        Index("ix_panel_member_run_cursor", run_id, text("created_at DESC"), text("persona_id DESC")),
        CheckConstraint("rank >= 1", name="rank"),
    )


class ModelCall(Created, Scoped, Base):
    __tablename__ = "model_call"

    id = resource_id("mcl")
    run_id = mapped_column(String(40), nullable=False, index=True)
    step_key = mapped_column(Text)
    provider = mapped_column(Text, nullable=False)
    model = mapped_column(Text, nullable=False)
    prompt_id = mapped_column(Text, nullable=False)
    tokens_in = mapped_column(Integer, nullable=False)
    tokens_out = mapped_column(Integer, nullable=False)
    latency_ms = mapped_column(Integer, nullable=False)
    status = mapped_column(String(16), nullable=False)
    failure_kind = mapped_column(String(16))
    cache_hit = mapped_column(Boolean, nullable=False)
    degraded = mapped_column(Boolean, nullable=False)
    est_cost_micros = mapped_column(BigInteger)
    __table_args__ = (
        run_reference(),
        UniqueConstraint("workspace_id", "run_id", "id"),
        Index("ix_model_call_created_at", "created_at"),
        allowed("status", "ok error invalid_output"),
        allowed("failure_kind", "RATE_LIMIT QUOTA TIMEOUT SERVER AUTH INVALID_OUTPUT SAFETY_BLOCK CONTEXT_LENGTH"),
        CheckConstraint(
            "tokens_in >= 0 AND tokens_out >= 0 AND latency_ms >= 0 AND (est_cost_micros IS NULL OR est_cost_micros >= 0)",
            name="accounting",
        ),
    )


class PanelResponse(Created, Scoped, Base):
    __tablename__ = "panel_response"

    id = resource_id("rsp")
    run_id = mapped_column(String(40), nullable=False)
    study_id = mapped_column(String(40), nullable=False)
    persona_id = mapped_column(String(64), nullable=False)
    scenario_id = mapped_column(String(40), nullable=False)
    variant = mapped_column(String(16), nullable=False)
    answers = mapped_column(JSONB, nullable=False)
    valid = mapped_column(Boolean, nullable=False)
    model_call_id = mapped_column(String(40))
    __table_args__ = (
        run_study_reference(),
        scenario_reference(),
        reference("workspace_id run_id persona_id", "panel_member", "workspace_id run_id persona_id", cascade=True),
        # PostgreSQL 15+ can clear only the optional column of the composite FK.
        reference("workspace_id run_id model_call_id", "model_call", "workspace_id run_id id",
                  ondelete="SET NULL (model_call_id)"),
        UniqueConstraint("run_id", "persona_id", "scenario_id", "variant"),
        Index("ix_panel_response_run_cursor", run_id, text("created_at DESC"), text("id DESC")),
        Index("ix_panel_response_model_call", model_call_id),
        allowed("variant", VARIANTS),
        CheckConstraint(
            "CASE WHEN jsonb_typeof(answers) = 'array' "
            "THEN jsonb_array_length(answers) BETWEEN (CASE WHEN valid THEN 1 ELSE 0 END) AND 8 "
            "ELSE false END",
            name="answers",
        ),
    )


class PanelStat(Created, Scoped, Base):
    __tablename__ = "panel_stat"

    id = resource_id("st")
    run_id = mapped_column(String(40), nullable=False)
    study_id = mapped_column(String(40), nullable=False)
    question_id = mapped_column(String(16), nullable=False)
    scenario_id = mapped_column(String(40))
    variant = mapped_column(String(16), nullable=False)
    kind = mapped_column(String(16), nullable=False)
    n = mapped_column(Integer, nullable=False)
    value = mapped_column(JSONB, nullable=False)
    __table_args__ = (
        run_study_reference(),
        scenario_reference(),
        Index("ix_panel_stat_run_question", run_id, question_id),
        allowed("variant", VARIANTS),
        allowed("kind", "DIST CI DELTA DIVERSITY"),
        CheckConstraint("question_id ~ '^q[0-9]{1,2}$'", name="question_id"),
        CheckConstraint("n >= 0", name="n"),
    )

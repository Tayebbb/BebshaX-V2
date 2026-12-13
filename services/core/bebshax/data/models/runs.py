"""Pinned execution inputs and Run bookkeeping."""

from sqlalchemy import BigInteger, Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import mapped_column

from .base import Base, Created, Scoped, Updated, allowed, reference, resource_id, run_reference, study_reference
from .studies import PACK_SLUGS

MODES = "LIVE LOCAL FAKE REPLAY"
ACTIVE_STATES = ("PLANNING", "AWAITING_APPROVAL", "QUEUED", "RUNNING", "VERIFYING")
RUN_STATES = " ".join(ACTIVE_STATES) + (
    " PUBLISHED CANCELLED BUDGET_EXCEEDED FAILED_POLICY FAILED_VALIDATION FAILED_LLM_OUTPUT"
    " FAILED_PROVIDER FAILED_INSUFFICIENT_DATA FAILED_INTERNAL"
)
NODES = (
    "guard planner await_approval evidence_analyst select_panel panel_fanout stats "
    "robustness interviews critic replan synthesizer publish_gate"
)


class PersonaPack(Created, Base):
    __tablename__ = "persona_pack"

    id = resource_id("ppk")
    slug = mapped_column(String(16), nullable=False)
    version = mapped_column(Integer, nullable=False)
    dataset_revision = mapped_column(Text, nullable=False)
    manifest = mapped_column(JSONB, nullable=False)
    uri = mapped_column(Text, nullable=False)
    active = mapped_column(Boolean, nullable=False, server_default=text("false"))
    __table_args__ = (
        UniqueConstraint("slug", "version"),
        Index("uq_persona_pack_active_slug", slug, unique=True, postgresql_where=text("active")),
        allowed("slug", PACK_SLUGS),
        CheckConstraint("version >= 1", name="version"),
    )

    @property
    def versioned_id(self) -> str:
        return f"{self.slug}@{self.version}"


class Run(Created, Updated, Scoped, Base):
    __tablename__ = "run"

    id = resource_id("run")
    study_id = mapped_column(String(40), nullable=False)
    pack_id = mapped_column(String(40), nullable=False)
    study_snapshot = mapped_column(JSONB, nullable=False)
    mode = mapped_column(String(8), nullable=False)
    status = mapped_column(String(32), nullable=False, server_default="PLANNING")
    seed = mapped_column(BigInteger, nullable=False)
    plan = mapped_column(JSONB(none_as_null=True))
    plan_version = mapped_column(Integer, nullable=False, server_default=text("0"))
    budget = mapped_column(JSONB, nullable=False)
    usage = mapped_column(JSONB, nullable=False)
    degraded = mapped_column(Boolean, nullable=False, server_default=text("false"))
    failure = mapped_column(JSONB(none_as_null=True))
    cancel_requested = mapped_column(Boolean, nullable=False, server_default=text("false"))
    replayed_from_run_id = mapped_column(String(40))
    version = mapped_column(Integer, nullable=False, server_default=text("1"))
    event_seq = mapped_column(BigInteger, nullable=False, server_default=text("0"))
    terminal_at = mapped_column(DateTime(timezone=True))
    recording_expired_at = mapped_column(DateTime(timezone=True))
    fake_artifacts = mapped_column(JSONB, nullable=False, server_default=text("'{}'"))
    __table_args__ = (
        study_reference(),
        reference("pack_id", "persona_pack", "id"),
        reference("workspace_id study_id replayed_from_run_id", "run", "workspace_id study_id id"),
        UniqueConstraint("workspace_id", "id"),
        UniqueConstraint("workspace_id", "study_id", "id"),
        UniqueConstraint("workspace_id", "id", "pack_id"),
        Index("ix_run_study_cursor", study_id, text("created_at DESC"), text("id DESC")),
        Index("uq_run_workspace_active", "workspace_id", unique=True,
              postgresql_where=text(f"status IN {ACTIVE_STATES!r}")),
        Index(
            "ix_run_recording_expiry",
            "terminal_at",
            postgresql_where=text("terminal_at IS NOT NULL AND recording_expired_at IS NULL"),
        ),
        allowed("mode", MODES),
        allowed("status", RUN_STATES),
        CheckConstraint("version >= 1 AND event_seq >= 0 AND plan_version >= 0", name="counters"),
        CheckConstraint("jsonb_typeof(study_snapshot) = 'object'", name="study_snapshot"),
    )


class RunAdmission(Base):
    __tablename__ = "run_admission"

    run_id = mapped_column(String(40), primary_key=True)
    user_id = mapped_column(String(40), ForeignKey("user.id", ondelete="CASCADE"), nullable=False)
    created_at = mapped_column(DateTime(timezone=True), nullable=False)
    __table_args__ = (Index("ix_run_admission_user_created_at", "user_id", "created_at"),)


class RunStep(Created, Scoped, Base):
    __tablename__ = "run_step"

    run_id = mapped_column(String(40), primary_key=True)
    step_key = mapped_column(Text, primary_key=True)
    node = mapped_column(String(32), nullable=False)
    status = mapped_column(Text, nullable=False)
    attempt = mapped_column(Integer, nullable=False, server_default=text("1"))
    output = mapped_column(JSONB(none_as_null=True))
    started_at = mapped_column(DateTime(timezone=True))
    finished_at = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        run_reference(),
        allowed("node", NODES),
        CheckConstraint("attempt >= 1", name="attempt"),
    )


class RunEvent(Created, Scoped, Base):
    __tablename__ = "run_event"

    run_id = mapped_column(String(40), primary_key=True)
    seq = mapped_column(BigInteger, primary_key=True)
    schema_version = mapped_column(Integer, nullable=False, server_default=text("1"))
    ts = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    mode = mapped_column(String(8), nullable=False)
    type = mapped_column(Text, nullable=False)
    node = mapped_column(String(32))
    payload = mapped_column(JSONB, nullable=False)
    dedupe_key = mapped_column(Text)
    __table_args__ = (
        run_reference(),
        allowed("mode", MODES),
        allowed("node", NODES),
        Index(
            "uq_run_event_dedupe",
            run_id,
            dedupe_key,
            unique=True,
            postgresql_where=text("dedupe_key IS NOT NULL"),
        ),
        CheckConstraint("seq >= 1 AND schema_version = 1", name="envelope"),
        CheckConstraint("type ~ '^[a-z_]+[.][a-z_]+$'", name="type"),
        CheckConstraint("jsonb_typeof(payload) = 'object'", name="payload"),
    )

    @property
    def id(self) -> str:
        return f"{self.run_id}:{self.seq}"


class ApiIdempotency(Created, Scoped, Base):
    __tablename__ = "api_idempotency"

    workspace_id = mapped_column(String(40), primary_key=True)
    key = mapped_column(UUID(as_uuid=True), primary_key=True)
    study_id = mapped_column(String(40), nullable=False)
    endpoint = mapped_column(Text, nullable=False)
    request_hash = mapped_column(String(64), nullable=False, server_default="")
    response_status = mapped_column(Integer, nullable=False)
    response_body = mapped_column(JSONB, nullable=False)
    response_etag = mapped_column(String(32))
    expires_at = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    __table_args__ = (
        study_reference(),
        Index("ix_api_idempotency_study", study_id),
        CheckConstraint("response_status BETWEEN 100 AND 599", name="response_status"),
    )


class RunDispatch(Created, Scoped, Base):
    __tablename__ = "run_dispatch"

    id = resource_id("rdp")
    run_id = mapped_column(String(40), nullable=False)
    phase = mapped_column(String(32), nullable=False)
    job_kind = mapped_column(String(64), nullable=False)
    idempotency_key = mapped_column(Text, nullable=False)
    payload = mapped_column(JSONB, nullable=False)
    job_id = mapped_column(UUID(as_uuid=True))
    dispatched_at = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        run_reference(),
        UniqueConstraint("idempotency_key"),
        Index(
            "ix_run_dispatch_pending",
            "created_at",
            postgresql_where=text("dispatched_at IS NULL"),
        ),
    )

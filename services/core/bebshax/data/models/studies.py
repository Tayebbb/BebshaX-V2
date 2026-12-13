"""Identity, Workspace ownership, and Study inputs."""

from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, String, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import mapped_column

from .base import Base, Created, Scoped, Updated, allowed, resource_id, study_reference

PACK_SLUGS = "usa bn_in_proxy"


class User(Created, Base):
    __tablename__ = "user"

    id = resource_id("usr")
    firebase_uid = mapped_column(String(128), nullable=False, unique=True)
    email = mapped_column(String(320), nullable=False)
    display_name = mapped_column(String(120), nullable=False)
    __table_args__ = (CheckConstraint("length(display_name) >= 1", name="display_name"),)


class Workspace(Created, Base):
    __tablename__ = "workspace"

    id = resource_id("ws")
    owner_user_id = mapped_column(ForeignKey("user.id"), index=True)
    kind = mapped_column(String(8), nullable=False)
    name = mapped_column(String(120), nullable=False)
    __table_args__ = (
        allowed("kind", "PERSONAL DEMO"),
        CheckConstraint("kind <> 'PERSONAL' OR owner_user_id IS NOT NULL", name="personal_owner"),
        CheckConstraint("length(name) >= 1", name="name"),
        Index("uq_workspace_personal_owner", owner_user_id, unique=True,
              postgresql_where=text("kind = 'PERSONAL'")),
        Index("uq_workspace_demo_singleton", kind, unique=True,
              postgresql_where=text("kind = 'DEMO'")),
    )


class Study(Created, Updated, Scoped, Base):
    __tablename__ = "study"

    id = resource_id("std")
    workspace_id = mapped_column(ForeignKey("workspace.id"), nullable=False)
    title = mapped_column(String(120), nullable=False)
    decision_question = mapped_column(String(500), nullable=False)
    context = mapped_column(String(4000))
    market = mapped_column(JSONB, nullable=False)
    lang = mapped_column(String(2), nullable=False, server_default="en")
    persona_pack = mapped_column(String(16), nullable=False, server_default="usa")
    version = mapped_column(Integer, nullable=False, server_default=text("1"))
    __table_args__ = (
        UniqueConstraint("workspace_id", "id"),
        Index("ix_study_workspace_cursor", workspace_id, text("created_at DESC"), text("id DESC")),
        allowed("lang", "en bn"),
        allowed("persona_pack", PACK_SLUGS),
        CheckConstraint("length(title) >= 1", name="title"),
        CheckConstraint("length(decision_question) >= 15", name="decision_question"),
        CheckConstraint("version >= 1", name="version"),
        CheckConstraint(
            "jsonb_typeof(market) = 'object' AND "
            "(CASE WHEN NOT market ? 'age_min' THEN true "
            "WHEN jsonb_typeof(market->'age_min') = 'number' "
            "THEN (market->>'age_min')::numeric BETWEEN 18 AND 95 "
            "AND (market->>'age_min')::numeric = trunc((market->>'age_min')::numeric) "
            "ELSE false END) AND "
            "(CASE WHEN NOT market ? 'age_max' THEN true "
            "WHEN jsonb_typeof(market->'age_max') = 'number' "
            "THEN (market->>'age_max')::numeric BETWEEN 18 AND 95 "
            "AND (market->>'age_max')::numeric = trunc((market->>'age_max')::numeric) "
            "ELSE false END) AND "
            "(market->'age_min' <= market->'age_max') IS NOT FALSE",
            name="market_ages",
        ),
    )


class Scenario(Created, Scoped, Base):
    __tablename__ = "scenario"

    id = resource_id("scn")
    study_id = mapped_column(String(40), nullable=False)
    position = mapped_column(Integer, nullable=False)
    label = mapped_column(String(80), nullable=False)
    description = mapped_column(String(500), nullable=False)
    __table_args__ = (
        study_reference(),
        UniqueConstraint("workspace_id", "study_id", "id"),
        UniqueConstraint("study_id", "position"),
        Index("uq_scenario_study_label", study_id, text("lower(label)"), unique=True),
        CheckConstraint("position BETWEEN 1 AND 3", name="position"),
        CheckConstraint("length(label) >= 1 AND length(description) >= 1", name="text"),
    )

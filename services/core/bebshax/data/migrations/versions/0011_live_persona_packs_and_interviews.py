"""Register the LIVE Nemotron persona packs and add persona interview tables (ML-01, ML-06, AI-10)."""
from __future__ import annotations

import json
from pathlib import Path

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0011_live_packs_interviews"
down_revision = "0010_projection_outbox"
branch_labels = None
depends_on = None

_PACK_DIR = Path(__file__).resolve().parents[2] / "persona_packs"
_LIVE_PACKS = (("ppk_01LIVEUSA00000000000000002", "usa"), ("ppk_01LIVEBNINPROXY00000000002", "bn_in_proxy"))


def upgrade() -> None:
    conn = op.get_bind()
    for pack_id, slug in _LIVE_PACKS:
        manifest = json.loads((_PACK_DIR / f"{slug}.manifest.json").read_text(encoding="utf-8"))
        conn.execute(
            sa.text(
                "INSERT INTO persona_pack (id, slug, version, dataset_revision, manifest, uri, active) "
                "VALUES (:id, :slug, :version, :rev, CAST(:manifest AS jsonb), :uri, false) "
                "ON CONFLICT (slug, version) DO NOTHING"
            ),
            {"id": pack_id, "slug": slug, "version": manifest["version"], "rev": manifest["dataset_revision"],
             "manifest": json.dumps(manifest), "uri": f"bundle://persona_packs/{slug}.jsonl.gz"},
        )

    op.create_table(
        "interview",
        sa.Column("id", sa.String(length=40), server_default=sa.text("bebshax_resource_id('int'::text)"), nullable=False),
        sa.Column("run_id", sa.String(length=40), nullable=False),
        sa.Column("persona_id", sa.String(length=64), nullable=False),
        sa.Column("probe", sa.String(length=300), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("workspace_id", sa.String(length=40), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id", "run_id"], ["run.workspace_id", "run.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_interview")),
        sa.UniqueConstraint("workspace_id", "id", name=op.f("uq_interview_workspace_id_id")),
    )
    op.create_index("ix_interview_run_persona", "interview", ["run_id", "persona_id"], unique=False)
    op.create_table(
        "interview_turn",
        sa.Column("id", sa.String(length=40), server_default=sa.text("bebshax_resource_id('trn'::text)"), nullable=False),
        sa.Column("interview_id", sa.String(length=40), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(length=8), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("drift_flag", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("stated_facts", postgresql.JSONB(astext_type=sa.Text()), server_default="[]", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("workspace_id", sa.String(length=40), nullable=False),
        sa.CheckConstraint("role IN ('USER', 'PERSONA')", name=op.f("ck_interview_turn_role")),
        sa.CheckConstraint("ordinal >= 1", name=op.f("ck_interview_turn_ordinal")),
        sa.ForeignKeyConstraint(["workspace_id", "interview_id"], ["interview.workspace_id", "interview.id"],
                                ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_interview_turn")),
        sa.UniqueConstraint("interview_id", "ordinal", "role", name=op.f("uq_interview_turn_interview_id_ordinal_role")),
    )


def downgrade() -> None:
    op.drop_table("interview_turn")
    op.drop_index("ix_interview_run_persona", table_name="interview")
    op.drop_table("interview")
    conn = op.get_bind()
    for pack_id, _ in _LIVE_PACKS:
        conn.execute(sa.text("DELETE FROM persona_pack WHERE id = :id"), {"id": pack_id})

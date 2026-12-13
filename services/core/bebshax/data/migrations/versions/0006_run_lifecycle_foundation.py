"""Add run lifecycle foundation: idempotency hashes/ETags, event dedupe keys, run_dispatch outbox, and FAKE persona packs."""
from __future__ import annotations

import json

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0006_run_lifecycle_foundation"
down_revision = "0005_source_staged_upload"
branch_labels = None
depends_on = None

_FAKE_PACKS = (
    {
        "id": "ppk_01FAKEUSA00000000000000001",
        "slug": "usa",
        "version": 1,
        "dataset_revision": "fake-v1",
        "uri": "fixture://persona_pack/usa@1",
        "manifest": {
            "fixture": True,
            "mode": "FAKE",
            "provenance": "SYNTHETIC",
            "slug": "usa",
            "version": 1,
            "label": "FAKE USA Persona Pack v1 (Synthetic Fixture)",
            "segments": ["urban_professionals", "suburban_families", "college_graduates"],
        },
    },
    {
        "id": "ppk_01FAKEBNINPROXY00000000001",
        "slug": "bn_in_proxy",
        "version": 1,
        "dataset_revision": "fake-v1",
        "uri": "fixture://persona_pack/bn_in_proxy@1",
        "manifest": {
            "fixture": True,
            "mode": "FAKE",
            "provenance": "SYNTHETIC",
            "slug": "bn_in_proxy",
            "version": 1,
            "label": "FAKE Bangladesh/India Proxy Persona Pack v1 (Synthetic Fixture)",
            "segments": ["dhaka_middle_class", "chattogram_smb_owners", "sylhet_diaspora_households"],
        },
    },
)


def upgrade() -> None:
    op.add_column(
        "api_idempotency",
        sa.Column("request_hash", sa.String(length=64), server_default="", nullable=False),
    )
    op.add_column(
        "api_idempotency",
        sa.Column("response_etag", sa.String(length=32), nullable=True),
    )

    op.add_column("run_event", sa.Column("dedupe_key", sa.Text(), nullable=True))
    op.create_index(
        "uq_run_event_dedupe",
        "run_event",
        ["run_id", "dedupe_key"],
        unique=True,
        postgresql_where=sa.text("dedupe_key IS NOT NULL"),
    )

    op.create_table(
        "run_dispatch",
        sa.Column(
            "id",
            sa.String(length=40),
            server_default=sa.text("bebshax_resource_id('rdp'::text)"),
            nullable=False,
        ),
        sa.Column("run_id", sa.String(length=40), nullable=False),
        sa.Column("phase", sa.String(length=32), nullable=False),
        sa.Column("job_kind", sa.String(length=64), nullable=False),
        sa.Column("idempotency_key", sa.Text(), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("job_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("dispatched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("workspace_id", sa.String(length=40), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id", "run_id"], ["run.workspace_id", "run.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_run_dispatch")),
        sa.UniqueConstraint("idempotency_key", name=op.f("uq_run_dispatch_idempotency_key")),
    )
    op.create_index(
        "ix_run_dispatch_pending",
        "run_dispatch",
        ["created_at"],
        unique=False,
        postgresql_where=sa.text("dispatched_at IS NULL"),
    )

    conn = op.get_bind()
    for pack in _FAKE_PACKS:
        conn.execute(
            sa.text(
                """
                INSERT INTO persona_pack (id, slug, version, dataset_revision, manifest, uri, active)
                VALUES (:id, :slug, :version, :dataset_revision, CAST(:manifest AS jsonb), :uri, true)
                ON CONFLICT DO NOTHING
                """
            ),
            {
                "id": pack["id"],
                "slug": pack["slug"],
                "version": pack["version"],
                "dataset_revision": pack["dataset_revision"],
                "manifest": json.dumps(pack["manifest"]),
                "uri": pack["uri"],
            },
        )


def downgrade() -> None:
    conn = op.get_bind()
    for pack in _FAKE_PACKS:
        conn.execute(
            sa.text("""
                DELETE FROM persona_pack WHERE id = :id
                  AND NOT EXISTS (SELECT 1 FROM run WHERE pack_id = :id)
            """),
            {"id": pack["id"]},
        )

    op.drop_index("ix_run_dispatch_pending", table_name="run_dispatch", postgresql_where=sa.text("dispatched_at IS NULL"))
    op.drop_table("run_dispatch")

    op.drop_index("uq_run_event_dedupe", table_name="run_event", postgresql_where=sa.text("dedupe_key IS NOT NULL"))
    op.drop_column("run_event", "dedupe_key")

    op.drop_column("api_idempotency", "response_etag")
    op.drop_column("api_idempotency", "request_hash")

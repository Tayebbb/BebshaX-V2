"""Application database baseline

Revision ID: 0001_baseline
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0001_baseline'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # A fixed-width millisecond timestamp followed by random UUID bits.
    op.execute("""
        CREATE FUNCTION bebshax_resource_id(prefix text) RETURNS text
        LANGUAGE SQL VOLATILE STRICT AS $$
            SELECT prefix || '_' ||
                lpad(to_hex(floor(extract(epoch FROM clock_timestamp()) * 1000)::bigint), 12, '0') ||
                right(replace(gen_random_uuid()::text, '-', ''), 16)
        $$
    """)
    op.create_table('persona_pack',
        sa.Column('id', sa.String(length=40), server_default=sa.text("bebshax_resource_id('ppk'::text)"), nullable=False),
        sa.Column('slug', sa.String(length=16), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('dataset_revision', sa.Text(), nullable=False),
        sa.Column('manifest', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('uri', sa.Text(), nullable=False),
        sa.Column('active', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("slug IN ('usa', 'bn_in_proxy')", name=op.f('ck_persona_pack_slug')),
        sa.CheckConstraint('version >= 1', name=op.f('ck_persona_pack_version')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_persona_pack')),
        sa.UniqueConstraint('slug', 'version', name=op.f('uq_persona_pack_slug_version'))
    )
    op.create_index('uq_persona_pack_active_slug', 'persona_pack', ['slug'], unique=True, postgresql_where=sa.text('active'))
    op.create_table('user',
        sa.Column('id', sa.String(length=40), server_default=sa.text("bebshax_resource_id('usr'::text)"), nullable=False),
        sa.Column('firebase_uid', sa.String(length=128), nullable=False),
        sa.Column('email', sa.String(length=320), nullable=False),
        sa.Column('display_name', sa.String(length=120), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint('length(display_name) >= 1', name=op.f('ck_user_display_name')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_user')),
        sa.UniqueConstraint('firebase_uid', name=op.f('uq_user_firebase_uid'))
    )
    op.create_table('workspace',
        sa.Column('id', sa.String(length=40), server_default=sa.text("bebshax_resource_id('ws'::text)"), nullable=False),
        sa.Column('owner_user_id', sa.String(length=40), nullable=True),
        sa.Column('kind', sa.String(length=8), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("kind <> 'PERSONAL' OR owner_user_id IS NOT NULL", name=op.f('ck_workspace_personal_owner')),
        sa.CheckConstraint("kind IN ('PERSONAL', 'DEMO')", name=op.f('ck_workspace_kind')),
        sa.CheckConstraint('length(name) >= 1', name=op.f('ck_workspace_name')),
        sa.ForeignKeyConstraint(['owner_user_id'], ['user.id'], ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_workspace'))
    )
    op.create_index(op.f('ix_workspace_owner_user_id'), 'workspace', ['owner_user_id'], unique=False)
    op.create_index('uq_workspace_personal_owner', 'workspace', ['owner_user_id'], unique=True, postgresql_where=sa.text("kind = 'PERSONAL'"))
    op.create_table('study',
        sa.Column('id', sa.String(length=40), server_default=sa.text("bebshax_resource_id('std'::text)"), nullable=False),
        sa.Column('workspace_id', sa.String(length=40), nullable=False),
        sa.Column('title', sa.String(length=120), nullable=False),
        sa.Column('decision_question', sa.String(length=500), nullable=False),
        sa.Column('context', sa.String(length=4000), nullable=True),
        sa.Column('market', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('lang', sa.String(length=2), server_default='en', nullable=False),
        sa.Column('persona_pack', sa.String(length=16), server_default='usa', nullable=False),
        sa.Column('version', sa.Integer(), server_default=sa.text('1'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("jsonb_typeof(market) = 'object' AND (CASE WHEN NOT market ? 'age_min' THEN true WHEN jsonb_typeof(market->'age_min') = 'number' THEN (market->>'age_min')::numeric BETWEEN 18 AND 95 AND (market->>'age_min')::numeric = trunc((market->>'age_min')::numeric) ELSE false END) AND (CASE WHEN NOT market ? 'age_max' THEN true WHEN jsonb_typeof(market->'age_max') = 'number' THEN (market->>'age_max')::numeric BETWEEN 18 AND 95 AND (market->>'age_max')::numeric = trunc((market->>'age_max')::numeric) ELSE false END) AND (market->'age_min' <= market->'age_max') IS NOT FALSE", name=op.f('ck_study_market_ages')),
        sa.CheckConstraint("lang IN ('en', 'bn')", name=op.f('ck_study_lang')),
        sa.CheckConstraint("persona_pack IN ('usa', 'bn_in_proxy')", name=op.f('ck_study_persona_pack')),
        sa.CheckConstraint('length(decision_question) >= 15', name=op.f('ck_study_decision_question')),
        sa.CheckConstraint('length(title) >= 1', name=op.f('ck_study_title')),
        sa.CheckConstraint('version >= 1', name=op.f('ck_study_version')),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspace.id'], ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_study')),
        sa.UniqueConstraint('workspace_id', 'id', name=op.f('uq_study_workspace_id_id'))
    )
    op.create_index('ix_study_workspace_cursor', 'study', ['workspace_id', sa.literal_column('created_at DESC'), sa.literal_column('id DESC')], unique=False)
    op.create_table('api_idempotency',
        sa.Column('workspace_id', sa.String(length=40), nullable=False),
        sa.Column('key', sa.UUID(), nullable=False),
        sa.Column('study_id', sa.String(length=40), nullable=False),
        sa.Column('endpoint', sa.Text(), nullable=False),
        sa.Column('response_status', sa.Integer(), nullable=False),
        sa.Column('response_body', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint('response_status BETWEEN 100 AND 599', name=op.f('ck_api_idempotency_response_status')),
        sa.ForeignKeyConstraint(['workspace_id', 'study_id'], ['study.workspace_id', 'study.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('workspace_id', 'key', name=op.f('pk_api_idempotency'))
    )
    op.create_index(op.f('ix_api_idempotency_expires_at'), 'api_idempotency', ['expires_at'], unique=False)
    op.create_index('ix_api_idempotency_study', 'api_idempotency', ['study_id'], unique=False)
    op.create_table('run',
        sa.Column('id', sa.String(length=40), server_default=sa.text("bebshax_resource_id('run'::text)"), nullable=False),
        sa.Column('study_id', sa.String(length=40), nullable=False),
        sa.Column('pack_id', sa.String(length=40), nullable=False),
        sa.Column('study_snapshot', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('mode', sa.String(length=8), nullable=False),
        sa.Column('status', sa.String(length=32), server_default='PLANNING', nullable=False),
        sa.Column('seed', sa.BigInteger(), nullable=False),
        sa.Column('plan', postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True),
        sa.Column('plan_version', sa.Integer(), server_default=sa.text('0'), nullable=False),
        sa.Column('budget', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('usage', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('degraded', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('failure', postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True),
        sa.Column('cancel_requested', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('replayed_from_run_id', sa.String(length=40), nullable=True),
        sa.Column('version', sa.Integer(), server_default=sa.text('1'), nullable=False),
        sa.Column('event_seq', sa.BigInteger(), server_default=sa.text('0'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('workspace_id', sa.String(length=40), nullable=False),
        sa.CheckConstraint("jsonb_typeof(study_snapshot) = 'object'", name=op.f('ck_run_study_snapshot')),
        sa.CheckConstraint("mode IN ('LIVE', 'LOCAL', 'FAKE', 'REPLAY')", name=op.f('ck_run_mode')),
        sa.CheckConstraint("status IN ('PLANNING', 'AWAITING_APPROVAL', 'QUEUED', 'RUNNING', 'VERIFYING', 'PUBLISHED', 'CANCELLED', 'BUDGET_EXCEEDED', 'FAILED_POLICY', 'FAILED_VALIDATION', 'FAILED_LLM_OUTPUT', 'FAILED_PROVIDER', 'FAILED_INSUFFICIENT_DATA', 'FAILED_INTERNAL')", name=op.f('ck_run_status')),
        sa.CheckConstraint('version >= 1 AND event_seq >= 0 AND plan_version >= 0', name=op.f('ck_run_counters')),
        sa.ForeignKeyConstraint(['pack_id'], ['persona_pack.id'], ),
        sa.ForeignKeyConstraint(['workspace_id', 'study_id', 'replayed_from_run_id'], ['run.workspace_id', 'run.study_id', 'run.id'], ),
        sa.ForeignKeyConstraint(['workspace_id', 'study_id'], ['study.workspace_id', 'study.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_run')),
        sa.UniqueConstraint('workspace_id', 'id', 'pack_id', name=op.f('uq_run_workspace_id_id_pack_id')),
        sa.UniqueConstraint('workspace_id', 'id', name=op.f('uq_run_workspace_id_id')),
        sa.UniqueConstraint('workspace_id', 'study_id', 'id', name=op.f('uq_run_workspace_id_study_id_id'))
    )
    op.create_index('ix_run_study_cursor', 'run', ['study_id', sa.literal_column('created_at DESC'), sa.literal_column('id DESC')], unique=False)
    op.create_index('uq_run_workspace_active', 'run', ['workspace_id'], unique=True, postgresql_where=sa.text("status IN ('PLANNING', 'AWAITING_APPROVAL', 'QUEUED', 'RUNNING', 'VERIFYING')"))
    op.create_table('scenario',
        sa.Column('id', sa.String(length=40), server_default=sa.text("bebshax_resource_id('scn'::text)"), nullable=False),
        sa.Column('study_id', sa.String(length=40), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('label', sa.String(length=80), nullable=False),
        sa.Column('description', sa.String(length=500), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('workspace_id', sa.String(length=40), nullable=False),
        sa.CheckConstraint('length(label) >= 1 AND length(description) >= 1', name=op.f('ck_scenario_text')),
        sa.CheckConstraint('position BETWEEN 1 AND 3', name=op.f('ck_scenario_position')),
        sa.ForeignKeyConstraint(['workspace_id', 'study_id'], ['study.workspace_id', 'study.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_scenario')),
        sa.UniqueConstraint('study_id', 'position', name=op.f('uq_scenario_study_id_position')),
        sa.UniqueConstraint('workspace_id', 'study_id', 'id', name=op.f('uq_scenario_workspace_id_study_id_id'))
    )
    op.create_index('uq_scenario_study_label', 'scenario', ['study_id', sa.literal_column('lower(label)')], unique=True)
    op.create_table('source',
        sa.Column('id', sa.String(length=40), server_default=sa.text("bebshax_resource_id('src'::text)"), nullable=False),
        sa.Column('study_id', sa.String(length=40), nullable=False),
        sa.Column('kind', sa.String(length=8), nullable=False),
        sa.Column('uri', sa.String(length=2048), nullable=True),
        sa.Column('title', sa.String(length=300), nullable=False),
        sa.Column('content_hash', sa.String(length=128), nullable=True),
        sa.Column('status', sa.String(length=8), server_default='PENDING', nullable=False),
        sa.Column('bytes', sa.BigInteger(), nullable=True),
        sa.Column('error_message', sa.String(length=1000), nullable=True),
        sa.Column('fetched_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('workspace_id', sa.String(length=40), nullable=False),
        sa.CheckConstraint("kind IN ('URL', 'FILE', 'SEARCH')", name=op.f('ck_source_kind')),
        sa.CheckConstraint("status IN ('PENDING', 'READY', 'FAILED')", name=op.f('ck_source_status')),
        sa.CheckConstraint('bytes >= 0', name=op.f('ck_source_bytes')),
        sa.CheckConstraint('length(title) >= 1', name=op.f('ck_source_title')),
        sa.ForeignKeyConstraint(['workspace_id', 'study_id'], ['study.workspace_id', 'study.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_source')),
        sa.UniqueConstraint('study_id', 'content_hash', name=op.f('uq_source_study_id_content_hash')),
        sa.UniqueConstraint('workspace_id', 'id', name=op.f('uq_source_workspace_id_id'))
    )
    op.create_index('ix_source_study_cursor', 'source', ['study_id', sa.literal_column('created_at DESC'), sa.literal_column('id DESC')], unique=False)
    op.create_table('brief',
        sa.Column('id', sa.String(length=40), server_default=sa.text("bebshax_resource_id('brf'::text)"), nullable=False),
        sa.Column('run_id', sa.String(length=40), nullable=False),
        sa.Column('study_id', sa.String(length=40), nullable=False),
        sa.Column('sections', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('validation_plan', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('claim_counts', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('withheld_claims_count', sa.Integer(), server_default=sa.text('0'), nullable=False),
        sa.Column('disclaimer', sa.String(length=1000), nullable=False),
        sa.Column('attribution', sa.String(length=1000), nullable=False),
        sa.Column('published_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('workspace_id', sa.String(length=40), nullable=False),
        sa.CheckConstraint('length(disclaimer) >= 1 AND length(attribution) >= 1', name=op.f('ck_brief_disclosure')),
        sa.CheckConstraint('withheld_claims_count >= 0', name=op.f('ck_brief_withheld_claims_count')),
        sa.ForeignKeyConstraint(['workspace_id', 'study_id', 'run_id'], ['run.workspace_id', 'run.study_id', 'run.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_brief')),
        sa.UniqueConstraint('run_id', name=op.f('uq_brief_run_id'))
    )
    op.create_table('claim',
        sa.Column('id', sa.String(length=40), server_default=sa.text("bebshax_resource_id('clm'::text)"), nullable=False),
        sa.Column('run_id', sa.String(length=40), nullable=False),
        sa.Column('type', sa.String(length=16), nullable=False),
        sa.Column('section', sa.String(length=16), nullable=False),
        sa.Column('hypothesis_id', sa.String(length=3), nullable=True),
        sa.Column('text', sa.String(length=600), nullable=False),
        sa.Column('support', sa.String(length=16), nullable=False),
        sa.Column('robustness', sa.String(length=16), nullable=True),
        sa.Column('node', sa.String(length=32), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('workspace_id', sa.String(length=40), nullable=False),
        sa.CheckConstraint("hypothesis_id ~ '^h[0-9]{1,2}$'", name=op.f('ck_claim_hypothesis_id')),
        sa.CheckConstraint("node IN ('guard', 'planner', 'await_approval', 'evidence_analyst', 'select_panel', 'panel_fanout', 'stats', 'robustness', 'interviews', 'critic', 'replan', 'synthesizer', 'publish_gate')", name=op.f('ck_claim_node')),
        sa.CheckConstraint("robustness IN ('STABLE', 'FRAGILE', 'INCONCLUSIVE')", name=op.f('ck_claim_robustness')),
        sa.CheckConstraint("section IN ('SUMMARY', 'EVIDENCE', 'PANEL', 'ROBUSTNESS', 'CONTRADICTIONS', 'ASSUMPTIONS', 'VALIDATION_PLAN', 'LIMITATIONS')", name=op.f('ck_claim_section')),
        sa.CheckConstraint("support IN ('SUPPORTED', 'PARTIAL', 'UNSUPPORTED', 'CONTRADICTED')", name=op.f('ck_claim_support')),
        sa.CheckConstraint("type IN ('EVIDENCE', 'SYNTHETIC', 'ASSUMPTION')", name=op.f('ck_claim_type')),
        sa.CheckConstraint('length(text) >= 5', name=op.f('ck_claim_text')),
        sa.ForeignKeyConstraint(['workspace_id', 'run_id'], ['run.workspace_id', 'run.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_claim')),
        sa.UniqueConstraint('workspace_id', 'run_id', 'id', name=op.f('uq_claim_workspace_id_run_id_id'))
    )
    op.create_index('ix_claim_run_cursor', 'claim', ['run_id', sa.literal_column('created_at DESC'), sa.literal_column('id DESC')], unique=False)
    op.create_index('ix_claim_run_section', 'claim', ['run_id', 'section'], unique=False)
    op.create_table('model_call',
        sa.Column('id', sa.String(length=40), server_default=sa.text("bebshax_resource_id('mcl'::text)"), nullable=False),
        sa.Column('run_id', sa.String(length=40), nullable=False),
        sa.Column('step_key', sa.Text(), nullable=True),
        sa.Column('provider', sa.Text(), nullable=False),
        sa.Column('model', sa.Text(), nullable=False),
        sa.Column('prompt_id', sa.Text(), nullable=False),
        sa.Column('tokens_in', sa.Integer(), nullable=False),
        sa.Column('tokens_out', sa.Integer(), nullable=False),
        sa.Column('latency_ms', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('failure_kind', sa.String(length=16), nullable=True),
        sa.Column('cache_hit', sa.Boolean(), nullable=False),
        sa.Column('degraded', sa.Boolean(), nullable=False),
        sa.Column('est_cost_micros', sa.BigInteger(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('workspace_id', sa.String(length=40), nullable=False),
        sa.CheckConstraint("failure_kind IN ('RATE_LIMIT', 'QUOTA', 'TIMEOUT', 'SERVER', 'AUTH', 'INVALID_OUTPUT', 'SAFETY_BLOCK', 'CONTEXT_LENGTH')", name=op.f('ck_model_call_failure_kind')),
        sa.CheckConstraint("status IN ('ok', 'error', 'invalid_output')", name=op.f('ck_model_call_status')),
        sa.CheckConstraint('tokens_in >= 0 AND tokens_out >= 0 AND latency_ms >= 0 AND (est_cost_micros IS NULL OR est_cost_micros >= 0)', name=op.f('ck_model_call_accounting')),
        sa.ForeignKeyConstraint(['workspace_id', 'run_id'], ['run.workspace_id', 'run.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_model_call')),
        sa.UniqueConstraint('workspace_id', 'run_id', 'id', name=op.f('uq_model_call_workspace_id_run_id_id'))
    )
    op.create_index('ix_model_call_created_at', 'model_call', ['created_at'], unique=False)
    op.create_index(op.f('ix_model_call_run_id'), 'model_call', ['run_id'], unique=False)
    op.create_table('panel_member',
        sa.Column('run_id', sa.String(length=40), nullable=False),
        sa.Column('persona_id', sa.String(length=64), nullable=False),
        sa.Column('pack_id', sa.String(length=40), nullable=False),
        sa.Column('rank', sa.Integer(), nullable=False),
        sa.Column('score', sa.Float(), nullable=False),
        sa.Column('card', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('selection_meta', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('workspace_id', sa.String(length=40), nullable=False),
        sa.CheckConstraint('rank >= 1', name=op.f('ck_panel_member_rank')),
        sa.ForeignKeyConstraint(['workspace_id', 'run_id', 'pack_id'], ['run.workspace_id', 'run.id', 'run.pack_id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('run_id', 'persona_id', name=op.f('pk_panel_member')),
        sa.UniqueConstraint('workspace_id', 'run_id', 'persona_id', name=op.f('uq_panel_member_workspace_id_run_id_persona_id'))
    )
    op.create_index('ix_panel_member_run_cursor', 'panel_member', ['run_id', sa.literal_column('created_at DESC'), sa.literal_column('persona_id DESC')], unique=False)
    op.create_table('panel_stat',
        sa.Column('id', sa.String(length=40), server_default=sa.text("bebshax_resource_id('st'::text)"), nullable=False),
        sa.Column('run_id', sa.String(length=40), nullable=False),
        sa.Column('study_id', sa.String(length=40), nullable=False),
        sa.Column('question_id', sa.String(length=16), nullable=False),
        sa.Column('scenario_id', sa.String(length=40), nullable=True),
        sa.Column('variant', sa.String(length=16), nullable=False),
        sa.Column('kind', sa.String(length=16), nullable=False),
        sa.Column('n', sa.Integer(), nullable=False),
        sa.Column('value', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('workspace_id', sa.String(length=40), nullable=False),
        sa.CheckConstraint("kind IN ('DIST', 'CI', 'DELTA', 'DIVERSITY')", name=op.f('ck_panel_stat_kind')),
        sa.CheckConstraint("variant IN ('BASE', 'PARAPHRASE', 'REORDER', 'ALT_MODEL')", name=op.f('ck_panel_stat_variant')),
        sa.CheckConstraint('n >= 0', name=op.f('ck_panel_stat_n')),
        sa.CheckConstraint("question_id ~ '^q[0-9]{1,2}$'", name=op.f('ck_panel_stat_question_id')),
        sa.ForeignKeyConstraint(['workspace_id', 'study_id', 'run_id'], ['run.workspace_id', 'run.study_id', 'run.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['workspace_id', 'study_id', 'scenario_id'], ['scenario.workspace_id', 'scenario.study_id', 'scenario.id'], ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_panel_stat'))
    )
    op.create_index('ix_panel_stat_run_question', 'panel_stat', ['run_id', 'question_id'], unique=False)
    op.create_table('run_event',
        sa.Column('run_id', sa.String(length=40), nullable=False),
        sa.Column('seq', sa.BigInteger(), nullable=False),
        sa.Column('schema_version', sa.Integer(), server_default=sa.text('1'), nullable=False),
        sa.Column('ts', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('mode', sa.String(length=8), nullable=False),
        sa.Column('type', sa.Text(), nullable=False),
        sa.Column('node', sa.String(length=32), nullable=True),
        sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('workspace_id', sa.String(length=40), nullable=False),
        sa.CheckConstraint("jsonb_typeof(payload) = 'object'", name=op.f('ck_run_event_payload')),
        sa.CheckConstraint("mode IN ('LIVE', 'LOCAL', 'FAKE', 'REPLAY')", name=op.f('ck_run_event_mode')),
        sa.CheckConstraint("node IN ('guard', 'planner', 'await_approval', 'evidence_analyst', 'select_panel', 'panel_fanout', 'stats', 'robustness', 'interviews', 'critic', 'replan', 'synthesizer', 'publish_gate')", name=op.f('ck_run_event_node')),
        sa.CheckConstraint("type ~ '^[a-z_]+[.][a-z_]+$'", name=op.f('ck_run_event_type')),
        sa.CheckConstraint('seq >= 1 AND schema_version = 1', name=op.f('ck_run_event_envelope')),
        sa.ForeignKeyConstraint(['workspace_id', 'run_id'], ['run.workspace_id', 'run.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('run_id', 'seq', name=op.f('pk_run_event'))
    )
    op.create_table('run_step',
        sa.Column('run_id', sa.String(length=40), nullable=False),
        sa.Column('step_key', sa.Text(), nullable=False),
        sa.Column('node', sa.String(length=32), nullable=False),
        sa.Column('status', sa.Text(), nullable=False),
        sa.Column('attempt', sa.Integer(), server_default=sa.text('1'), nullable=False),
        sa.Column('output', postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('workspace_id', sa.String(length=40), nullable=False),
        sa.CheckConstraint("node IN ('guard', 'planner', 'await_approval', 'evidence_analyst', 'select_panel', 'panel_fanout', 'stats', 'robustness', 'interviews', 'critic', 'replan', 'synthesizer', 'publish_gate')", name=op.f('ck_run_step_node')),
        sa.CheckConstraint('attempt >= 1', name=op.f('ck_run_step_attempt')),
        sa.ForeignKeyConstraint(['workspace_id', 'run_id'], ['run.workspace_id', 'run.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('run_id', 'step_key', name=op.f('pk_run_step'))
    )
    op.create_table('source_chunk',
        sa.Column('id', sa.String(length=40), server_default=sa.text("bebshax_resource_id('chk'::text)"), nullable=False),
        sa.Column('source_id', sa.String(length=40), nullable=False),
        sa.Column('ordinal', sa.Integer(), nullable=False),
        sa.Column('text', sa.String(length=4000), nullable=False),
        sa.Column('char_start', sa.Integer(), nullable=False),
        sa.Column('char_end', sa.Integer(), nullable=False),
        sa.Column('tsv', postgresql.TSVECTOR(), sa.Computed("to_tsvector('simple'::regconfig, text)", persisted=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('workspace_id', sa.String(length=40), nullable=False),
        sa.CheckConstraint('char_start >= 0 AND char_end > char_start', name=op.f('ck_source_chunk_offsets')),
        sa.CheckConstraint('ordinal >= 0', name=op.f('ck_source_chunk_ordinal')),
        sa.ForeignKeyConstraint(['workspace_id', 'source_id'], ['source.workspace_id', 'source.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_source_chunk')),
        sa.UniqueConstraint('source_id', 'ordinal', name=op.f('uq_source_chunk_source_id_ordinal'))
    )
    op.create_index('ix_source_chunk_tsv', 'source_chunk', ['tsv'], unique=False, postgresql_using='gin')
    op.create_table('citation',
        sa.Column('id', sa.String(length=40), server_default=sa.text("bebshax_resource_id('cit'::text)"), nullable=False),
        sa.Column('run_id', sa.String(length=40), nullable=False),
        sa.Column('claim_id', sa.String(length=40), nullable=False),
        sa.Column('target_kind', sa.String(length=16), nullable=False),
        sa.Column('target_id', sa.String(length=40), nullable=False),
        sa.Column('char_start', sa.Integer(), nullable=True),
        sa.Column('char_end', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('workspace_id', sa.String(length=40), nullable=False),
        sa.CheckConstraint("(char_start IS NULL AND char_end IS NULL) OR (target_kind = 'CHUNK' AND char_start IS NOT NULL AND char_end IS NOT NULL AND char_start >= 0 AND char_end > char_start)", name=op.f('ck_citation_offsets')),
        sa.CheckConstraint("(target_kind = 'CHUNK' AND target_id ~ '^chk_[0-9A-Za-z]+$') OR (target_kind = 'PANEL_STAT' AND target_id ~ '^st_[0-9A-Za-z]+$') OR (target_kind = 'RESPONSE' AND target_id ~ '^rsp_[0-9A-Za-z]+$')", name=op.f('ck_citation_target_prefix')),
        sa.CheckConstraint("target_kind IN ('CHUNK', 'PANEL_STAT', 'RESPONSE')", name=op.f('ck_citation_target_kind')),
        sa.ForeignKeyConstraint(['workspace_id', 'run_id', 'claim_id'], ['claim.workspace_id', 'claim.run_id', 'claim.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_citation'))
    )
    op.create_index(op.f('ix_citation_claim_id'), 'citation', ['claim_id'], unique=False)
    op.create_table('contradiction',
        sa.Column('id', sa.String(length=40), server_default=sa.text("bebshax_resource_id('ctr'::text)"), nullable=False),
        sa.Column('run_id', sa.String(length=40), nullable=False),
        sa.Column('claim_a_id', sa.String(length=40), nullable=False),
        sa.Column('claim_b_id', sa.String(length=40), nullable=False),
        sa.Column('explanation', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('workspace_id', sa.String(length=40), nullable=False),
        sa.CheckConstraint('claim_a_id <> claim_b_id', name=op.f('ck_contradiction_distinct_claims')),
        sa.ForeignKeyConstraint(['workspace_id', 'run_id', 'claim_a_id'], ['claim.workspace_id', 'claim.run_id', 'claim.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['workspace_id', 'run_id', 'claim_b_id'], ['claim.workspace_id', 'claim.run_id', 'claim.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['workspace_id', 'run_id'], ['run.workspace_id', 'run.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_contradiction'))
    )
    op.create_index(op.f('ix_contradiction_run_id'), 'contradiction', ['run_id'], unique=False)
    op.create_table('panel_response',
        sa.Column('id', sa.String(length=40), server_default=sa.text("bebshax_resource_id('rsp'::text)"), nullable=False),
        sa.Column('run_id', sa.String(length=40), nullable=False),
        sa.Column('study_id', sa.String(length=40), nullable=False),
        sa.Column('persona_id', sa.String(length=64), nullable=False),
        sa.Column('scenario_id', sa.String(length=40), nullable=False),
        sa.Column('variant', sa.String(length=16), nullable=False),
        sa.Column('answers', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('valid', sa.Boolean(), nullable=False),
        sa.Column('model_call_id', sa.String(length=40), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('workspace_id', sa.String(length=40), nullable=False),
        sa.CheckConstraint("CASE WHEN jsonb_typeof(answers) = 'array' THEN jsonb_array_length(answers) BETWEEN (CASE WHEN valid THEN 1 ELSE 0 END) AND 8 ELSE false END", name=op.f('ck_panel_response_answers')),
        sa.CheckConstraint("variant IN ('BASE', 'PARAPHRASE', 'REORDER', 'ALT_MODEL')", name=op.f('ck_panel_response_variant')),
        sa.ForeignKeyConstraint(['workspace_id', 'run_id', 'model_call_id'], ['model_call.workspace_id', 'model_call.run_id', 'model_call.id'], ondelete='SET NULL (model_call_id)'),
        sa.ForeignKeyConstraint(['workspace_id', 'run_id', 'persona_id'], ['panel_member.workspace_id', 'panel_member.run_id', 'panel_member.persona_id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['workspace_id', 'study_id', 'run_id'], ['run.workspace_id', 'run.study_id', 'run.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['workspace_id', 'study_id', 'scenario_id'], ['scenario.workspace_id', 'scenario.study_id', 'scenario.id'], ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_panel_response')),
        sa.UniqueConstraint('run_id', 'persona_id', 'scenario_id', 'variant', name=op.f('uq_panel_response_run_id_persona_id_scenario_id_variant'))
    )
    op.create_index('ix_panel_response_model_call', 'panel_response', ['model_call_id'], unique=False)
    op.create_index('ix_panel_response_run_cursor', 'panel_response', ['run_id', sa.literal_column('created_at DESC'), sa.literal_column('id DESC')], unique=False)


def downgrade() -> None:
    op.drop_table('panel_response')
    op.drop_table('contradiction')
    op.drop_table('citation')
    op.drop_table('source_chunk')
    op.drop_table('run_step')
    op.drop_table('run_event')
    op.drop_table('panel_stat')
    op.drop_table('panel_member')
    op.drop_table('model_call')
    op.drop_table('claim')
    op.drop_table('brief')
    op.drop_table('source')
    op.drop_table('scenario')
    op.drop_table('run')
    op.drop_table('api_idempotency')
    op.drop_table('study')
    op.drop_table('workspace')
    op.drop_table('user')
    op.drop_table('persona_pack')
    op.execute("DROP FUNCTION bebshax_resource_id(text)")

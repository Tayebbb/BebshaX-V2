"""Add the projection outbox for the optional graph and lakehouse projections (AX-BE-01)."""

from alembic import op
import sqlalchemy as sa


revision = '0010_projection_outbox'
down_revision = '0009_source_embedding_space'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('projection_outbox',
    sa.Column('id', sa.String(length=40), server_default=sa.text("bebshax_resource_id('prj'::text)"), nullable=False),
    sa.Column('run_id', sa.String(length=40), nullable=False),
    sa.Column('target', sa.String(length=16), nullable=False),
    sa.Column('source_version', sa.Integer(), nullable=False),
    sa.Column('state', sa.String(length=16), server_default='PENDING', nullable=False),
    sa.Column('attempts', sa.Integer(), server_default='0', nullable=False),
    sa.Column('error_code', sa.String(length=64), nullable=True),
    sa.Column('last_error', sa.Text(), nullable=True),
    sa.Column('processed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('workspace_id', sa.String(length=40), nullable=False),
    sa.CheckConstraint("state IN ('PENDING', 'DONE', 'ERROR', 'STALE')", name=op.f('ck_projection_outbox_state')),
    sa.CheckConstraint("target IN ('GRAPH', 'LAKEHOUSE')", name=op.f('ck_projection_outbox_target')),
    sa.CheckConstraint('attempts >= 0', name=op.f('ck_projection_outbox_attempts')),
    sa.CheckConstraint('source_version >= 0', name=op.f('ck_projection_outbox_source_version')),
    sa.ForeignKeyConstraint(['workspace_id', 'run_id'], ['run.workspace_id', 'run.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_projection_outbox')),
    sa.UniqueConstraint('workspace_id', 'run_id', 'target', 'source_version', name='uq_projection_outbox_version')
    )
    op.create_index('ix_projection_outbox_pending', 'projection_outbox', ['state', 'created_at'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_projection_outbox_pending', table_name='projection_outbox')
    op.drop_table('projection_outbox')

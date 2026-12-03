"""add_m7_ai_interactions_and_feedback

Revision ID: f6a7b8c9d0e1
Revises: e5f6a7b8c9d0
Create Date: 2026-12-03 16:12:00.000000

Additive migration for M7 Grounded AI Assistant hardening (FR-066, FR-068, FR-069, FR-075, FR-076):
- ai_interaction
- ai_interaction_source
- ai_feedback
"""
from alembic import op
import sqlalchemy as sa
import sqlmodel


# revision identifiers, used by Alembic.
revision = 'f6a7b8c9d0e1'
down_revision = 'e5f6a7b8c9d0'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'ai_interaction',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('workspace_id', sa.Uuid(), nullable=False),
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('operation', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('model_id', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('prompt_version', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('scope_type', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('scope_value', sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column('as_of', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True),
        sa.Column('outcome', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('latency_ms', sa.Integer(), nullable=False),
        sa.Column('created_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['user.id']),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspace.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_ai_interaction_created_at'), 'ai_interaction', ['created_at'], unique=False)
    op.create_index(op.f('ix_ai_interaction_id'), 'ai_interaction', ['id'], unique=False)
    op.create_index(op.f('ix_ai_interaction_operation'), 'ai_interaction', ['operation'], unique=False)
    op.create_index(op.f('ix_ai_interaction_outcome'), 'ai_interaction', ['outcome'], unique=False)
    op.create_index(op.f('ix_ai_interaction_user_id'), 'ai_interaction', ['user_id'], unique=False)
    op.create_index(op.f('ix_ai_interaction_workspace_id'), 'ai_interaction', ['workspace_id'], unique=False)

    op.create_table(
        'ai_interaction_source',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('interaction_id', sa.Uuid(), nullable=False),
        sa.Column('entity_type', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('entity_id', sa.Uuid(), nullable=False),
        sa.Column('version_number', sa.Integer(), nullable=True),
        sa.Column('validated', sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(['interaction_id'], ['ai_interaction.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_ai_interaction_source_entity_id'), 'ai_interaction_source', ['entity_id'], unique=False)
    op.create_index(op.f('ix_ai_interaction_source_id'), 'ai_interaction_source', ['id'], unique=False)
    op.create_index(op.f('ix_ai_interaction_source_interaction_id'), 'ai_interaction_source', ['interaction_id'], unique=False)

    op.create_table(
        'ai_feedback',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('interaction_id', sa.Uuid(), nullable=False),
        sa.Column('workspace_id', sa.Uuid(), nullable=False),
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('rating', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('unsupported_claim', sa.Boolean(), nullable=False),
        sa.Column('notes', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('created_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(['interaction_id'], ['ai_interaction.id']),
        sa.ForeignKeyConstraint(['user_id'], ['user.id']),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspace.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_ai_feedback_id'), 'ai_feedback', ['id'], unique=False)
    op.create_index(op.f('ix_ai_feedback_interaction_id'), 'ai_feedback', ['interaction_id'], unique=False)
    op.create_index(op.f('ix_ai_feedback_user_id'), 'ai_feedback', ['user_id'], unique=False)
    op.create_index(op.f('ix_ai_feedback_workspace_id'), 'ai_feedback', ['workspace_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_ai_feedback_workspace_id'), table_name='ai_feedback')
    op.drop_index(op.f('ix_ai_feedback_user_id'), table_name='ai_feedback')
    op.drop_index(op.f('ix_ai_feedback_interaction_id'), table_name='ai_feedback')
    op.drop_index(op.f('ix_ai_feedback_id'), table_name='ai_feedback')
    op.drop_table('ai_feedback')

    op.drop_index(op.f('ix_ai_interaction_source_interaction_id'), table_name='ai_interaction_source')
    op.drop_index(op.f('ix_ai_interaction_source_id'), table_name='ai_interaction_source')
    op.drop_index(op.f('ix_ai_interaction_source_entity_id'), table_name='ai_interaction_source')
    op.drop_table('ai_interaction_source')

    op.drop_index(op.f('ix_ai_interaction_workspace_id'), table_name='ai_interaction')
    op.drop_index(op.f('ix_ai_interaction_user_id'), table_name='ai_interaction')
    op.drop_index(op.f('ix_ai_interaction_outcome'), table_name='ai_interaction')
    op.drop_index(op.f('ix_ai_interaction_operation'), table_name='ai_interaction')
    op.drop_index(op.f('ix_ai_interaction_id'), table_name='ai_interaction')
    op.drop_index(op.f('ix_ai_interaction_created_at'), table_name='ai_interaction')
    op.drop_table('ai_interaction')

"""add_m9_knowledge_gaps

Revision ID: d4e5f6a7b8c9
Revises: c3d4e5f6a7b8
Create Date: 2026-12-03 15:03:00.000000

Additive migration for M9 Knowledge Gap Identification (FR-085 .. FR-088):
- knowledge_gap (unique idempotency key per workspace/kind/subject_id/normalized_text)
- gap_review (append-only review history)
"""
from alembic import op
import sqlalchemy as sa
import sqlmodel


# revision identifiers, used by Alembic.
revision = 'd4e5f6a7b8c9'
down_revision = 'c3d4e5f6a7b8'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'knowledge_gap',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('workspace_id', sa.Uuid(), nullable=False),
        sa.Column('kind', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('subject_type', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('subject_id', sa.Uuid(), nullable=False),
        sa.Column('subject_version', sa.Integer(), nullable=True),
        sa.Column('normalized_text', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('title', sqlmodel.sql.sqltypes.AutoString(length=255), nullable=False),
        sa.Column('explanation', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('suggested_action', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('evidence_json', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('status', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('created_task_id', sa.Uuid(), nullable=True),
        sa.Column('created_note_id', sa.Uuid(), nullable=True),
        sa.Column('created_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.Column('resolved_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True),
        sa.ForeignKeyConstraint(['created_note_id'], ['knowledge_item.id']),
        sa.ForeignKeyConstraint(['created_task_id'], ['task.id']),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspace.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint(
            'workspace_id',
            'kind',
            'subject_id',
            'normalized_text',
            name='uq_knowledge_gap_key',
        ),
    )
    op.create_index('ix_knowledge_gap_id', 'knowledge_gap', ['id'], unique=False)
    op.create_index('ix_knowledge_gap_workspace_id', 'knowledge_gap', ['workspace_id'], unique=False)
    op.create_index('ix_knowledge_gap_kind', 'knowledge_gap', ['kind'], unique=False)
    op.create_index('ix_knowledge_gap_subject_id', 'knowledge_gap', ['subject_id'], unique=False)
    op.create_index('ix_knowledge_gap_status', 'knowledge_gap', ['status'], unique=False)

    op.create_table(
        'gap_review',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('gap_id', sa.Uuid(), nullable=False),
        sa.Column('workspace_id', sa.Uuid(), nullable=False),
        sa.Column('actor_id', sa.Uuid(), nullable=False),
        sa.Column('action', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('rationale', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('created_entity_type', sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column('created_entity_id', sa.Uuid(), nullable=True),
        sa.Column('at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(['actor_id'], ['user.id']),
        sa.ForeignKeyConstraint(['gap_id'], ['knowledge_gap.id']),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspace.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_gap_review_id', 'gap_review', ['id'], unique=False)
    op.create_index('ix_gap_review_gap_id', 'gap_review', ['gap_id'], unique=False)
    op.create_index('ix_gap_review_workspace_id', 'gap_review', ['workspace_id'], unique=False)
    op.create_index('ix_gap_review_actor_id', 'gap_review', ['actor_id'], unique=False)
    op.create_index('ix_gap_review_at', 'gap_review', ['at'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_gap_review_at', table_name='gap_review')
    op.drop_index('ix_gap_review_actor_id', table_name='gap_review')
    op.drop_index('ix_gap_review_workspace_id', table_name='gap_review')
    op.drop_index('ix_gap_review_gap_id', table_name='gap_review')
    op.drop_index('ix_gap_review_id', table_name='gap_review')
    op.drop_table('gap_review')

    op.drop_index('ix_knowledge_gap_status', table_name='knowledge_gap')
    op.drop_index('ix_knowledge_gap_subject_id', table_name='knowledge_gap')
    op.drop_index('ix_knowledge_gap_kind', table_name='knowledge_gap')
    op.drop_index('ix_knowledge_gap_workspace_id', table_name='knowledge_gap')
    op.drop_index('ix_knowledge_gap_id', table_name='knowledge_gap')
    op.drop_table('knowledge_gap')

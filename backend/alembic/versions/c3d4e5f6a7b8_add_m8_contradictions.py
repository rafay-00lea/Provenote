"""add_m8_contradictions

Revision ID: c3d4e5f6a7b8
Revises: b2c3d4e5f6a7
Create Date: 2026-12-03 14:42:00.000000

Additive migration for M8 Contradiction Detection (FR-078 .. FR-084):
- contradiction_candidate (unique canonical pair+versions per workspace)
- contradiction_review (append-only review history)
"""
from alembic import op
import sqlalchemy as sa
import sqlmodel


# revision identifiers, used by Alembic.
revision = 'c3d4e5f6a7b8'
down_revision = 'b2c3d4e5f6a7'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'contradiction_candidate',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('workspace_id', sa.Uuid(), nullable=False),
        sa.Column('source_a_type', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('source_a_id', sa.Uuid(), nullable=False),
        sa.Column('source_a_version', sa.Integer(), nullable=False),
        sa.Column('statement_a', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('source_b_type', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('source_b_id', sa.Uuid(), nullable=False),
        sa.Column('source_b_version', sa.Integer(), nullable=False),
        sa.Column('statement_b', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('type', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('confidence', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('explanation', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('method', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('status', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('temporal_note', sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column('review_flag_id', sa.Uuid(), nullable=True),
        sa.Column('supersede_note_id', sa.Uuid(), nullable=True),
        sa.Column('is_suggestion', sa.Boolean(), nullable=False),
        sa.Column('suggestion_label', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('created_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.Column('updated_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(['review_flag_id'], ['review_flag.id']),
        sa.ForeignKeyConstraint(['supersede_note_id'], ['knowledge_item.id']),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspace.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint(
            'workspace_id',
            'source_a_id',
            'source_a_version',
            'source_b_id',
            'source_b_version',
            name='uq_contradiction_pair_versions',
        ),
    )
    op.create_index('ix_contradiction_candidate_id', 'contradiction_candidate', ['id'], unique=False)
    op.create_index('ix_contradiction_candidate_workspace_id', 'contradiction_candidate', ['workspace_id'], unique=False)
    op.create_index('ix_contradiction_candidate_source_a_id', 'contradiction_candidate', ['source_a_id'], unique=False)
    op.create_index('ix_contradiction_candidate_source_b_id', 'contradiction_candidate', ['source_b_id'], unique=False)
    op.create_index('ix_contradiction_candidate_status', 'contradiction_candidate', ['status'], unique=False)
    op.create_index('ix_contradiction_candidate_review_flag_id', 'contradiction_candidate', ['review_flag_id'], unique=False)

    op.create_table(
        'contradiction_review',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('candidate_id', sa.Uuid(), nullable=False),
        sa.Column('workspace_id', sa.Uuid(), nullable=False),
        sa.Column('actor_id', sa.Uuid(), nullable=False),
        sa.Column('action', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('rationale', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(['actor_id'], ['user.id']),
        sa.ForeignKeyConstraint(['candidate_id'], ['contradiction_candidate.id']),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspace.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_contradiction_review_id', 'contradiction_review', ['id'], unique=False)
    op.create_index('ix_contradiction_review_candidate_id', 'contradiction_review', ['candidate_id'], unique=False)
    op.create_index('ix_contradiction_review_workspace_id', 'contradiction_review', ['workspace_id'], unique=False)
    op.create_index('ix_contradiction_review_actor_id', 'contradiction_review', ['actor_id'], unique=False)
    op.create_index('ix_contradiction_review_at', 'contradiction_review', ['at'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_contradiction_review_at', table_name='contradiction_review')
    op.drop_index('ix_contradiction_review_actor_id', table_name='contradiction_review')
    op.drop_index('ix_contradiction_review_workspace_id', table_name='contradiction_review')
    op.drop_index('ix_contradiction_review_candidate_id', table_name='contradiction_review')
    op.drop_index('ix_contradiction_review_id', table_name='contradiction_review')
    op.drop_table('contradiction_review')

    op.drop_index('ix_contradiction_candidate_review_flag_id', table_name='contradiction_candidate')
    op.drop_index('ix_contradiction_candidate_status', table_name='contradiction_candidate')
    op.drop_index('ix_contradiction_candidate_source_b_id', table_name='contradiction_candidate')
    op.drop_index('ix_contradiction_candidate_source_a_id', table_name='contradiction_candidate')
    op.drop_index('ix_contradiction_candidate_workspace_id', table_name='contradiction_candidate')
    op.drop_index('ix_contradiction_candidate_id', table_name='contradiction_candidate')
    op.drop_table('contradiction_candidate')

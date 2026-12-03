"""add_m5_knowledge_relationships

Revision ID: e5f6a7b8c9d0
Revises: d4e5f6a7b8c9
Create Date: 2026-12-03 16:00:00.000000

Additive migration for M5 Knowledge Graph and Linking (FR-051 .. FR-057):
- knowledge_relationship (unique edge key per workspace/from_id/to_id/type)
"""
from alembic import op
import sqlalchemy as sa
import sqlmodel


# revision identifiers, used by Alembic.
revision = 'e5f6a7b8c9d0'
down_revision = 'd4e5f6a7b8c9'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'knowledge_relationship',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('workspace_id', sa.Uuid(), nullable=False),
        sa.Column('from_type', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('from_id', sa.Uuid(), nullable=False),
        sa.Column('to_type', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('to_id', sa.Uuid(), nullable=False),
        sa.Column('type', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('origin', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('created_by', sa.Uuid(), nullable=False),
        sa.Column('created_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(['created_by'], ['user.id']),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspace.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint(
            'workspace_id',
            'from_id',
            'to_id',
            'type',
            name='uq_knowledge_relationship_edge',
        ),
    )
    op.create_index(op.f('ix_knowledge_relationship_created_by'), 'knowledge_relationship', ['created_by'], unique=False)
    op.create_index(op.f('ix_knowledge_relationship_from_id'), 'knowledge_relationship', ['from_id'], unique=False)
    op.create_index(op.f('ix_knowledge_relationship_id'), 'knowledge_relationship', ['id'], unique=False)
    op.create_index(op.f('ix_knowledge_relationship_origin'), 'knowledge_relationship', ['origin'], unique=False)
    op.create_index(op.f('ix_knowledge_relationship_to_id'), 'knowledge_relationship', ['to_id'], unique=False)
    op.create_index(op.f('ix_knowledge_relationship_type'), 'knowledge_relationship', ['type'], unique=False)
    op.create_index(op.f('ix_knowledge_relationship_workspace_id'), 'knowledge_relationship', ['workspace_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_knowledge_relationship_workspace_id'), table_name='knowledge_relationship')
    op.drop_index(op.f('ix_knowledge_relationship_type'), table_name='knowledge_relationship')
    op.drop_index(op.f('ix_knowledge_relationship_to_id'), table_name='knowledge_relationship')
    op.drop_index(op.f('ix_knowledge_relationship_origin'), table_name='knowledge_relationship')
    op.drop_index(op.f('ix_knowledge_relationship_id'), table_name='knowledge_relationship')
    op.drop_index(op.f('ix_knowledge_relationship_from_id'), table_name='knowledge_relationship')
    op.drop_index(op.f('ix_knowledge_relationship_created_by'), table_name='knowledge_relationship')
    op.drop_table('knowledge_relationship')

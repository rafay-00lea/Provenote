"""add_m2_notebooks_and_page_tree

Revision ID: a7b8c9d0e1f2
Revises: f6a7b8c9d0e1
Create Date: 2026-12-04 07:32:00.000000

Additive migration for M2 Notebooks & Hierarchical Page Tree (FR-017, FR-026):
- notebook
- page_node (unique per workspace_id + root_item_id)
"""
from alembic import op
import sqlalchemy as sa
import sqlmodel


# revision identifiers, used by Alembic.
revision = 'a7b8c9d0e1f2'
down_revision = 'f6a7b8c9d0e1'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'notebook',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('workspace_id', sa.Uuid(), nullable=False),
        sa.Column('name', sqlmodel.sql.sqltypes.AutoString(length=200), nullable=False),
        sa.Column('description', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('archived_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True),
        sa.Column('created_by', sa.Uuid(), nullable=False),
        sa.Column('created_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.Column('updated_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(['created_by'], ['user.id']),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspace.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_notebook_created_by'), 'notebook', ['created_by'], unique=False)
    op.create_index(op.f('ix_notebook_id'), 'notebook', ['id'], unique=False)
    op.create_index(op.f('ix_notebook_workspace_id'), 'notebook', ['workspace_id'], unique=False)

    op.create_table(
        'page_node',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('workspace_id', sa.Uuid(), nullable=False),
        sa.Column('root_item_id', sa.Uuid(), nullable=False),
        sa.Column('notebook_id', sa.Uuid(), nullable=True),
        sa.Column('parent_root_id', sa.Uuid(), nullable=True),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('archived_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True),
        sa.Column('created_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.Column('updated_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(['notebook_id'], ['notebook.id']),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspace.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('workspace_id', 'root_item_id', name='uq_page_node_workspace_root'),
    )
    op.create_index(op.f('ix_page_node_id'), 'page_node', ['id'], unique=False)
    op.create_index(op.f('ix_page_node_notebook_id'), 'page_node', ['notebook_id'], unique=False)
    op.create_index(op.f('ix_page_node_parent_root_id'), 'page_node', ['parent_root_id'], unique=False)
    op.create_index(op.f('ix_page_node_root_item_id'), 'page_node', ['root_item_id'], unique=False)
    op.create_index(op.f('ix_page_node_workspace_id'), 'page_node', ['workspace_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_page_node_workspace_id'), table_name='page_node')
    op.drop_index(op.f('ix_page_node_root_item_id'), table_name='page_node')
    op.drop_index(op.f('ix_page_node_parent_root_id'), table_name='page_node')
    op.drop_index(op.f('ix_page_node_notebook_id'), table_name='page_node')
    op.drop_index(op.f('ix_page_node_id'), table_name='page_node')
    op.drop_table('page_node')

    op.drop_index(op.f('ix_notebook_workspace_id'), table_name='notebook')
    op.drop_index(op.f('ix_notebook_id'), table_name='notebook')
    op.drop_index(op.f('ix_notebook_created_by'), table_name='notebook')
    op.drop_table('notebook')

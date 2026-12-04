"""add_m2_content_json_and_note_draft

Revision ID: b8c9d0e1f2a3
Revises: a7b8c9d0e1f2
Create Date: 2026-12-04 07:36:00.000000

Additive migration for M2 P2 Structured Content, Drafts & Conflict Protection (FR-014, FR-016, FR-030):
- Add nullable JSON column `content_json` on `knowledge_item`
- Create `note_draft` table (unique per workspace_id + root_item_id + user_id)
"""
from alembic import op
import sqlalchemy as sa
import sqlmodel


# revision identifiers, used by Alembic.
revision = 'b8c9d0e1f2a3'
down_revision = 'a7b8c9d0e1f2'
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if inspector.has_table('knowledge_item'):
        cols = {c['name'] for c in inspector.get_columns('knowledge_item')}
        if 'content_json' not in cols:
            op.add_column('knowledge_item', sa.Column('content_json', sa.JSON(), nullable=True))

    op.create_table(
        'note_draft',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('workspace_id', sa.Uuid(), nullable=False),
        sa.Column('root_item_id', sa.Uuid(), nullable=False),
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('content_json', sa.JSON(), nullable=False),
        sa.Column('base_version_number', sa.Integer(), nullable=False),
        sa.Column('updated_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['user.id']),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspace.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('workspace_id', 'root_item_id', 'user_id', name='uq_note_draft_ws_root_user'),
    )
    op.create_index(op.f('ix_note_draft_id'), 'note_draft', ['id'], unique=False)
    op.create_index(op.f('ix_note_draft_root_item_id'), 'note_draft', ['root_item_id'], unique=False)
    op.create_index(op.f('ix_note_draft_user_id'), 'note_draft', ['user_id'], unique=False)
    op.create_index(op.f('ix_note_draft_workspace_id'), 'note_draft', ['workspace_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_note_draft_workspace_id'), table_name='note_draft')
    op.drop_index(op.f('ix_note_draft_user_id'), table_name='note_draft')
    op.drop_index(op.f('ix_note_draft_root_item_id'), table_name='note_draft')
    op.drop_index(op.f('ix_note_draft_id'), table_name='note_draft')
    op.drop_table('note_draft')

    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if inspector.has_table('knowledge_item'):
        cols = {c['name'] for c in inspector.get_columns('knowledge_item')}
        if 'content_json' in cols:
            op.drop_column('knowledge_item', 'content_json')

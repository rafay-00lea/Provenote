"""extend_audit_event_polymorphic

Revision ID: a1b2c3d4e5f6
Revises: 4bb3c43a7983
Create Date: 2026-11-30 01:33:00.000000

Additive migration for FR-117: General append-only audit log.
- Makes workspace_id nullable (auth events and missing-workspace 404 denials have no workspace row)
- Keeps entity_id FK -> decision_record.id INTACT; makes entity_id nullable
  (set only for decision events; non-decision events leave entity_id NULL and use target_type/target_id)
- Adds target_type VARCHAR (nullable)
- Adds target_id UUID (nullable, indexed)
- Adds outcome VARCHAR (nullable; values: 'success' | 'denied' | 'failure')
- Adds occurred_at UTCDateTime (nullable, backfilled from created_at)
- Adds composite index ix_audit_event_workspace_occurred_at on (workspace_id, occurred_at)
- Backfills existing rows: target_type='decision', target_id=entity_id, outcome='success', occurred_at=created_at

Downgrade never deletes audit rows: drops only added indexes and columns,
leaving entity_id (and workspace_id) nullable so existing rows remain valid.
"""
from alembic import op
import sqlalchemy as sa
import sqlmodel


# revision identifiers, used by Alembic.
revision = 'a1b2c3d4e5f6'
down_revision = '4bb3c43a7983'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # batch_alter_table with recreate='auto' reflects existing FKs (including
    # entity_id -> decision_record.id and workspace_id -> workspace.id) and preserves them.
    with op.batch_alter_table('audit_event', recreate='auto') as batch_op:
        # 1. Make workspace_id nullable (auth events / unknown-workspace denials)
        batch_op.alter_column(
            'workspace_id',
            existing_type=sa.Uuid(),
            nullable=True,
        )
        # 2. Keep entity_id FK -> decision_record.id, make column nullable
        batch_op.alter_column(
            'entity_id',
            existing_type=sa.Uuid(),
            nullable=True,
        )
        # 3. Add polymorphic & timestamp columns
        batch_op.add_column(sa.Column('target_type', sqlmodel.sql.sqltypes.AutoString(), nullable=True))
        batch_op.add_column(sa.Column('target_id', sa.Uuid(), nullable=True))
        batch_op.add_column(sa.Column('outcome', sqlmodel.sql.sqltypes.AutoString(), nullable=True))
        batch_op.add_column(sa.Column('occurred_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True))

    # 4. Indexes for filtering & stable workspace audit timeline queries
    op.create_index('ix_audit_event_target_id', 'audit_event', ['target_id'], unique=False)
    op.create_index(
        'ix_audit_event_workspace_occurred_at',
        'audit_event',
        ['workspace_id', 'occurred_at'],
        unique=False,
    )

    # 5. Backfill existing decision audit rows without deleting or modifying legacy fields
    op.execute(
        "UPDATE audit_event "
        "SET target_type = 'decision', target_id = entity_id, outcome = 'success', occurred_at = created_at "
        "WHERE target_type IS NULL"
    )


def downgrade() -> None:
    # Never delete audit rows on downgrade. Drop only added indexes & columns;
    # leave entity_id and workspace_id nullable so non-decision/auth audit rows stay intact.
    op.drop_index('ix_audit_event_workspace_occurred_at', table_name='audit_event')
    op.drop_index('ix_audit_event_target_id', table_name='audit_event')

    with op.batch_alter_table('audit_event', recreate='auto') as batch_op:
        batch_op.drop_column('occurred_at')
        batch_op.drop_column('outcome')
        batch_op.drop_column('target_id')
        batch_op.drop_column('target_type')

"""add_owner_date_label_to_decisions

Revision ID: 0c8b3bb115d5
Revises: 4d5ed03545aa
Create Date: 2026-11-19 15:37:45.803493

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel


# revision identifiers, used by Alembic.
revision: str = '0c8b3bb115d5'
down_revision: Union[str, Sequence[str], None] = '4d5ed03545aa'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('decision_record', sa.Column('owner_id', sa.Uuid(), nullable=True))
    op.add_column('decision_record', sa.Column('decision_date', sa.DateTime(), nullable=True))
    op.create_foreign_key('fk_decision_record_owner_id', 'decision_record', 'user', ['owner_id'], ['id'])
    op.add_column('evidence_reference', sa.Column('relationship_label', sqlmodel.sql.sqltypes.AutoString(), nullable=False, server_default='supports'))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('evidence_reference', 'relationship_label')
    op.drop_constraint('fk_decision_record_owner_id', 'decision_record', type_='foreignkey')
    op.drop_column('decision_record', 'decision_date')
    op.drop_column('decision_record', 'owner_id')

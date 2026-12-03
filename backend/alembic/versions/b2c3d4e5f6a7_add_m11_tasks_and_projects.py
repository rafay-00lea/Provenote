"""add_m11_tasks_and_projects

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-12-03 14:06:00.000000

Additive migration for M11 (FR-096 .. FR-105):
- project
- project_link
- task
- task_event (append-only)
- task_suggestion (unique per workspace/note/version/normalized_text)
"""
from alembic import op
import sqlalchemy as sa
import sqlmodel


# revision identifiers, used by Alembic.
revision = 'b2c3d4e5f6a7'
down_revision = 'a1b2c3d4e5f6'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'project',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('workspace_id', sa.Uuid(), nullable=False),
        sa.Column('name', sqlmodel.sql.sqltypes.AutoString(length=255), nullable=False),
        sa.Column('goal', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('status', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('start_date', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True),
        sa.Column('end_date', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True),
        sa.Column('source_note_id', sa.Uuid(), nullable=True),
        sa.Column('created_by', sa.Uuid(), nullable=False),
        sa.Column('created_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.Column('updated_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(['created_by'], ['user.id']),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspace.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_project_id', 'project', ['id'], unique=False)
    op.create_index('ix_project_workspace_id', 'project', ['workspace_id'], unique=False)
    op.create_index('ix_project_status', 'project', ['status'], unique=False)
    op.create_index('ix_project_created_by', 'project', ['created_by'], unique=False)

    op.create_table(
        'project_link',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('project_id', sa.Uuid(), nullable=False),
        sa.Column('workspace_id', sa.Uuid(), nullable=False),
        sa.Column('entity_type', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('entity_id', sa.Uuid(), nullable=False),
        sa.Column('created_by', sa.Uuid(), nullable=False),
        sa.Column('created_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(['created_by'], ['user.id']),
        sa.ForeignKeyConstraint(['project_id'], ['project.id']),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspace.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('project_id', 'entity_type', 'entity_id', name='uq_project_link_entity'),
    )
    op.create_index('ix_project_link_id', 'project_link', ['id'], unique=False)
    op.create_index('ix_project_link_project_id', 'project_link', ['project_id'], unique=False)
    op.create_index('ix_project_link_workspace_id', 'project_link', ['workspace_id'], unique=False)
    op.create_index('ix_project_link_entity_id', 'project_link', ['entity_id'], unique=False)

    op.create_table(
        'task',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('workspace_id', sa.Uuid(), nullable=False),
        sa.Column('project_id', sa.Uuid(), nullable=True),
        sa.Column('title', sqlmodel.sql.sqltypes.AutoString(length=255), nullable=False),
        sa.Column('description', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('status', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('priority', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('due_date', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True),
        sa.Column('assignee_id', sa.Uuid(), nullable=True),
        sa.Column('source_type', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('source_id', sa.Uuid(), nullable=True),
        sa.Column('source_version', sa.Integer(), nullable=True),
        sa.Column('source_excerpt', sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column('created_by', sa.Uuid(), nullable=False),
        sa.Column('created_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.Column('updated_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(['assignee_id'], ['user.id']),
        sa.ForeignKeyConstraint(['created_by'], ['user.id']),
        sa.ForeignKeyConstraint(['project_id'], ['project.id']),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspace.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_task_id', 'task', ['id'], unique=False)
    op.create_index('ix_task_workspace_id', 'task', ['workspace_id'], unique=False)
    op.create_index('ix_task_project_id', 'task', ['project_id'], unique=False)
    op.create_index('ix_task_status', 'task', ['status'], unique=False)
    op.create_index('ix_task_due_date', 'task', ['due_date'], unique=False)
    op.create_index('ix_task_assignee_id', 'task', ['assignee_id'], unique=False)
    op.create_index('ix_task_source_id', 'task', ['source_id'], unique=False)
    op.create_index('ix_task_created_by', 'task', ['created_by'], unique=False)

    op.create_table(
        'task_event',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('task_id', sa.Uuid(), nullable=False),
        sa.Column('workspace_id', sa.Uuid(), nullable=False),
        sa.Column('actor_id', sa.Uuid(), nullable=False),
        sa.Column('event', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('from_value', sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column('to_value', sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column('at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(['actor_id'], ['user.id']),
        sa.ForeignKeyConstraint(['task_id'], ['task.id']),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspace.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_task_event_id', 'task_event', ['id'], unique=False)
    op.create_index('ix_task_event_task_id', 'task_event', ['task_id'], unique=False)
    op.create_index('ix_task_event_workspace_id', 'task_event', ['workspace_id'], unique=False)
    op.create_index('ix_task_event_actor_id', 'task_event', ['actor_id'], unique=False)
    op.create_index('ix_task_event_at', 'task_event', ['at'], unique=False)

    op.create_table(
        'task_suggestion',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('workspace_id', sa.Uuid(), nullable=False),
        sa.Column('source_note_id', sa.Uuid(), nullable=False),
        sa.Column('source_version', sa.Integer(), nullable=False),
        sa.Column('project_id', sa.Uuid(), nullable=True),
        sa.Column('text', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('normalized_text', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('status', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('method', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('created_task_id', sa.Uuid(), nullable=True),
        sa.Column('created_by', sa.Uuid(), nullable=False),
        sa.Column('created_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.Column('decided_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True),
        sa.Column('decided_by', sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(['created_by'], ['user.id']),
        sa.ForeignKeyConstraint(['created_task_id'], ['task.id']),
        sa.ForeignKeyConstraint(['decided_by'], ['user.id']),
        sa.ForeignKeyConstraint(['project_id'], ['project.id']),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspace.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint(
            'workspace_id',
            'source_note_id',
            'source_version',
            'normalized_text',
            name='uq_task_suggestion_note_ver_text',
        ),
    )
    op.create_index('ix_task_suggestion_id', 'task_suggestion', ['id'], unique=False)
    op.create_index('ix_task_suggestion_workspace_id', 'task_suggestion', ['workspace_id'], unique=False)
    op.create_index('ix_task_suggestion_source_note_id', 'task_suggestion', ['source_note_id'], unique=False)
    op.create_index('ix_task_suggestion_project_id', 'task_suggestion', ['project_id'], unique=False)
    op.create_index('ix_task_suggestion_status', 'task_suggestion', ['status'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_task_suggestion_status', table_name='task_suggestion')
    op.drop_index('ix_task_suggestion_project_id', table_name='task_suggestion')
    op.drop_index('ix_task_suggestion_source_note_id', table_name='task_suggestion')
    op.drop_index('ix_task_suggestion_workspace_id', table_name='task_suggestion')
    op.drop_index('ix_task_suggestion_id', table_name='task_suggestion')
    op.drop_table('task_suggestion')

    op.drop_index('ix_task_event_at', table_name='task_event')
    op.drop_index('ix_task_event_actor_id', table_name='task_event')
    op.drop_index('ix_task_event_workspace_id', table_name='task_event')
    op.drop_index('ix_task_event_task_id', table_name='task_event')
    op.drop_index('ix_task_event_id', table_name='task_event')
    op.drop_table('task_event')

    op.drop_index('ix_task_created_by', table_name='task')
    op.drop_index('ix_task_source_id', table_name='task')
    op.drop_index('ix_task_assignee_id', table_name='task')
    op.drop_index('ix_task_due_date', table_name='task')
    op.drop_index('ix_task_status', table_name='task')
    op.drop_index('ix_task_project_id', table_name='task')
    op.drop_index('ix_task_workspace_id', table_name='task')
    op.drop_index('ix_task_id', table_name='task')
    op.drop_table('task')

    op.drop_index('ix_project_link_entity_id', table_name='project_link')
    op.drop_index('ix_project_link_workspace_id', table_name='project_link')
    op.drop_index('ix_project_link_project_id', table_name='project_link')
    op.drop_index('ix_project_link_id', table_name='project_link')
    op.drop_table('project_link')

    op.drop_index('ix_project_created_by', table_name='project')
    op.drop_index('ix_project_status', table_name='project')
    op.drop_index('ix_project_workspace_id', table_name='project')
    op.drop_index('ix_project_id', table_name='project')
    op.drop_table('project')

import uuid
from datetime import datetime, timezone
from enum import Enum
from sqlalchemy import UniqueConstraint, event as sa_event
from sqlalchemy.orm import Session as SASession
from sqlmodel import Field, SQLModel


class ProjectStatus(str, Enum):
    PLANNED = "planned"
    ACTIVE = "active"
    COMPLETED = "completed"
    ARCHIVED = "archived"


class TaskStatus(str, Enum):
    TODO = "todo"
    IN_PROGRESS = "in_progress"
    BLOCKED = "blocked"
    DONE = "done"


class TaskPriority(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"


class TaskSourceType(str, Enum):
    NOTE = "note"
    DECISION = "decision"
    GAP = "gap"
    REVIEW = "review"
    MANUAL = "manual"


class TaskSuggestionStatus(str, Enum):
    SUGGESTED = "suggested"
    ACCEPTED = "accepted"
    REJECTED = "rejected"


class ProjectLinkEntityType(str, Enum):
    NOTE = "note"
    DECISION = "decision"


class Project(SQLModel, table=True):
    __tablename__ = "project"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True, index=True)
    workspace_id: uuid.UUID = Field(foreign_key="workspace.id", index=True, nullable=False)
    name: str = Field(max_length=255, nullable=False)
    goal: str = Field(default="", nullable=False)
    status: str = Field(default=ProjectStatus.ACTIVE.value, index=True, nullable=False)
    start_date: datetime | None = Field(default=None, nullable=True)
    end_date: datetime | None = Field(default=None, nullable=True)
    source_note_id: uuid.UUID | None = Field(default=None, nullable=True)
    created_by: uuid.UUID = Field(foreign_key="user.id", index=True, nullable=False)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class ProjectLink(SQLModel, table=True):
    __tablename__ = "project_link"
    __table_args__ = (
        UniqueConstraint("project_id", "entity_type", "entity_id", name="uq_project_link_entity"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True, index=True)
    project_id: uuid.UUID = Field(foreign_key="project.id", index=True, nullable=False)
    workspace_id: uuid.UUID = Field(foreign_key="workspace.id", index=True, nullable=False)
    entity_type: str = Field(nullable=False)  # note | decision
    entity_id: uuid.UUID = Field(index=True, nullable=False)
    created_by: uuid.UUID = Field(foreign_key="user.id", nullable=False)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class Task(SQLModel, table=True):
    __tablename__ = "task"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True, index=True)
    workspace_id: uuid.UUID = Field(foreign_key="workspace.id", index=True, nullable=False)
    project_id: uuid.UUID | None = Field(
        default=None, foreign_key="project.id", index=True, nullable=True
    )
    title: str = Field(max_length=255, nullable=False)
    description: str = Field(default="", nullable=False)
    status: str = Field(default=TaskStatus.TODO.value, index=True, nullable=False)
    priority: str = Field(default=TaskPriority.MEDIUM.value, nullable=False)
    due_date: datetime | None = Field(default=None, index=True, nullable=True)
    assignee_id: uuid.UUID | None = Field(
        default=None, foreign_key="user.id", index=True, nullable=True
    )
    source_type: str = Field(default=TaskSourceType.MANUAL.value, nullable=False)
    source_id: uuid.UUID | None = Field(default=None, index=True, nullable=True)
    source_version: int | None = Field(default=None, nullable=True)
    source_excerpt: str | None = Field(default=None, nullable=True)
    created_by: uuid.UUID = Field(foreign_key="user.id", index=True, nullable=False)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class TaskEvent(SQLModel, table=True):
    """Append-only history log for task creation, status changes, and completion (FR-105)."""
    __tablename__ = "task_event"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True, index=True)
    task_id: uuid.UUID = Field(foreign_key="task.id", index=True, nullable=False)
    workspace_id: uuid.UUID = Field(foreign_key="workspace.id", index=True, nullable=False)
    actor_id: uuid.UUID = Field(foreign_key="user.id", index=True, nullable=False)
    event: str = Field(nullable=False)
    from_value: str | None = Field(default=None, nullable=True)
    to_value: str | None = Field(default=None, nullable=True)
    at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        index=True,
        nullable=False,
    )


class TaskSuggestion(SQLModel, table=True):
    """Labelled suggestion generated from note action items or project breakdowns (FR-098 / FR-100)."""
    __tablename__ = "task_suggestion"
    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "source_note_id",
            "source_version",
            "normalized_text",
            name="uq_task_suggestion_note_ver_text",
        ),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True, index=True)
    workspace_id: uuid.UUID = Field(foreign_key="workspace.id", index=True, nullable=False)
    source_note_id: uuid.UUID = Field(index=True, nullable=False)
    source_version: int = Field(nullable=False)
    project_id: uuid.UUID | None = Field(
        default=None, foreign_key="project.id", index=True, nullable=True
    )
    text: str = Field(nullable=False)
    normalized_text: str = Field(nullable=False)
    status: str = Field(default=TaskSuggestionStatus.SUGGESTED.value, index=True, nullable=False)
    method: str = Field(default="rule", nullable=False)  # rule | ai | rule+ai
    created_task_id: uuid.UUID | None = Field(
        default=None, foreign_key="task.id", nullable=True
    )
    created_by: uuid.UUID = Field(foreign_key="user.id", nullable=False)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    decided_at: datetime | None = Field(default=None, nullable=True)
    decided_by: uuid.UUID | None = Field(default=None, foreign_key="user.id", nullable=True)


# ---------------------------------------------------------------------------
# Append-only guard for TaskEvent (FR-105)
# ---------------------------------------------------------------------------
@sa_event.listens_for(TaskEvent, "before_update")
def _deny_task_event_update(mapper, connection, target):
    raise RuntimeError("TaskEvent is append-only: updates are forbidden")


@sa_event.listens_for(TaskEvent, "before_delete")
def _deny_task_event_delete(mapper, connection, target):
    raise RuntimeError("TaskEvent is append-only: deletes are forbidden")


@sa_event.listens_for(SASession, "do_orm_execute")
def _deny_task_event_bulk_mutation(orm_execute_state):
    if not (orm_execute_state.is_delete or orm_execute_state.is_update):
        return
    if any(m.class_ is TaskEvent for m in orm_execute_state.all_mappers):
        raise RuntimeError(
            "TaskEvent is append-only: bulk updates and deletes are forbidden"
        )
    stmt_table = getattr(orm_execute_state.statement, "table", None)
    if stmt_table is not None and getattr(stmt_table, "name", None) == TaskEvent.__tablename__:
        raise RuntimeError(
            "TaskEvent is append-only: bulk updates and deletes are forbidden"
        )

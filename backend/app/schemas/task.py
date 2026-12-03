import uuid
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, field_validator
from app.models.task import (
    ProjectLinkEntityType,
    ProjectStatus,
    TaskPriority,
    TaskSourceType,
    TaskStatus,
)


def _strip_required(v: str, label: str) -> str:
    s = v.strip()
    if not s:
        raise ValueError(f"{label} cannot be empty or only whitespace")
    return s


# ---------------------------------------------------------------------------
# Project schemas (FR-099, FR-100, FR-104)
# ---------------------------------------------------------------------------

class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    goal: str = Field(default="", max_length=2000)
    status: ProjectStatus = ProjectStatus.ACTIVE
    start_date: datetime | None = None
    end_date: datetime | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        return _strip_required(v, "Project name")


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    goal: str | None = Field(default=None, max_length=2000)
    status: ProjectStatus | None = None
    start_date: datetime | None = None
    end_date: datetime | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str | None) -> str | None:
        if v is not None:
            return _strip_required(v, "Project name")
        return v


class ProjectFromNoteCreate(BaseModel):
    note_id: uuid.UUID
    name: str | None = Field(default=None, max_length=255)
    goal: str | None = Field(default=None, max_length=2000)
    start_date: datetime | None = None
    end_date: datetime | None = None


class ProjectLinkCreate(BaseModel):
    entity_type: ProjectLinkEntityType
    entity_id: uuid.UUID


class ProjectLinkedItemRead(BaseModel):
    id: uuid.UUID
    entity_type: str
    entity_id: uuid.UUID
    title: str | None = None
    status: str | None = None
    open_review_count: int = 0
    created_at: datetime


class ProjectRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    name: str
    goal: str
    status: str
    start_date: datetime | None = None
    end_date: datetime | None = None
    source_note_id: uuid.UUID | None = None
    created_by: uuid.UUID
    created_at: datetime
    updated_at: datetime
    # Computed progress (FR-104)
    total_tasks: int = 0
    done_tasks: int = 0
    progress_ratio: float = 0.0
    progress_percent: int = 0


# ---------------------------------------------------------------------------
# Task schemas (FR-096, FR-097, FR-101, FR-102, FR-103, FR-105)
# ---------------------------------------------------------------------------

class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    description: str = Field(default="", max_length=4000)
    project_id: uuid.UUID | None = None
    status: TaskStatus = TaskStatus.TODO
    priority: TaskPriority = TaskPriority.MEDIUM
    due_date: datetime | None = None
    assignee_id: uuid.UUID | None = None

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: str) -> str:
        return _strip_required(v, "Task title")


class TaskFromSourceCreate(BaseModel):
    source_type: TaskSourceType
    source_id: uuid.UUID
    source_version: int | None = None
    title: str | None = Field(default=None, max_length=255)
    description: str = Field(default="", max_length=4000)
    selected_text: str | None = Field(default=None, max_length=1000)
    project_id: uuid.UUID | None = None
    priority: TaskPriority = TaskPriority.MEDIUM
    due_date: datetime | None = None
    assignee_id: uuid.UUID | None = None


class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=4000)
    project_id: uuid.UUID | None = None
    priority: TaskPriority | None = None
    due_date: datetime | None = None
    assignee_id: uuid.UUID | None = None

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: str | None) -> str | None:
        if v is not None:
            return _strip_required(v, "Task title")
        return v


class TaskStatusUpdate(BaseModel):
    status: TaskStatus


class TaskEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    task_id: uuid.UUID
    actor_id: uuid.UUID
    actor_name: str | None = None
    event: str
    from_value: str | None = None
    to_value: str | None = None
    at: datetime


class TaskRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    project_id: uuid.UUID | None = None
    project_name: str | None = None
    title: str
    description: str
    status: str
    priority: str
    due_date: datetime | None = None
    assignee_id: uuid.UUID | None = None
    assignee_name: str | None = None
    source_type: str
    source_id: uuid.UUID | None = None
    source_version: int | None = None
    source_excerpt: str | None = None
    source_title: str | None = None
    is_due_soon: bool = False
    is_overdue: bool = False
    created_by: uuid.UUID
    created_at: datetime
    updated_at: datetime


class TaskDetailRead(TaskRead):
    events: list[TaskEventRead] = []


class TaskChecklistSyncRequest(BaseModel):
    direction: str = Field(default="task_to_note", pattern="^(task_to_note|note_to_task)$")


class TaskChecklistSyncResponse(BaseModel):
    task: TaskRead
    note_id: uuid.UUID | None = None
    note_version: int | None = None
    synced_direction: str
    changed: bool


# ---------------------------------------------------------------------------
# Suggestion schemas (FR-098, FR-100)
# ---------------------------------------------------------------------------

class TaskSuggestionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    source_note_id: uuid.UUID
    source_version: int
    project_id: uuid.UUID | None = None
    text: str
    status: str
    method: str
    is_suggestion: bool = True
    suggestion_label: str = "suggestion"
    created_task_id: uuid.UUID | None = None
    created_at: datetime
    decided_at: datetime | None = None


class TaskSuggestionAcceptRequest(BaseModel):
    title: str | None = Field(default=None, max_length=255)
    project_id: uuid.UUID | None = None
    priority: TaskPriority = TaskPriority.MEDIUM
    due_date: datetime | None = None
    assignee_id: uuid.UUID | None = None


class ProjectFromNoteResponse(BaseModel):
    project: ProjectRead
    suggested_tasks: list[TaskSuggestionRead] = []
    is_suggestion: bool = True
    suggestion_label: str = "suggestion"


class ProjectDetailRead(ProjectRead):
    tasks: list[TaskRead] = []
    linked_items: list[ProjectLinkedItemRead] = []
    open_review_count: int = 0
    suggested_tasks: list[TaskSuggestionRead] = []

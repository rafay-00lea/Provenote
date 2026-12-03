import uuid
from datetime import datetime
from typing import Annotated
from fastapi import APIRouter, Depends, Query, status
from sqlmodel import Session
from app.core.db import get_session
from app.core.deps import get_current_user, require_workspace_access
from app.models.task import TaskSourceType, TaskStatus, TaskSuggestionStatus
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember, WorkspaceRole
from app.schemas.task import (
    ProjectCreate,
    ProjectDetailRead,
    ProjectFromNoteCreate,
    ProjectFromNoteResponse,
    ProjectLinkCreate,
    ProjectLinkedItemRead,
    ProjectRead,
    ProjectUpdate,
    TaskChecklistSyncRequest,
    TaskChecklistSyncResponse,
    TaskCreate,
    TaskDetailRead,
    TaskFromSourceCreate,
    TaskRead,
    TaskStatusUpdate,
    TaskSuggestionAcceptRequest,
    TaskSuggestionRead,
    TaskUpdate,
)
from app.services.task_service import TaskService

router = APIRouter(
    prefix="/workspaces/{workspace_id}",
    tags=["Tasks & Projects"],
)


# ---------------------------------------------------------------------------
# Projects (FR-099, FR-100, FR-104)
# ---------------------------------------------------------------------------

@router.post("/projects", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
@router.post("/projects/", response_model=ProjectRead, status_code=status.HTTP_201_CREATED, include_in_schema=False)
def create_project(
    workspace_id: uuid.UUID,
    project_in: ProjectCreate,
    auth_context: Annotated[tuple[Workspace, WorkspaceMember], Depends(require_workspace_access(WorkspaceRole.EDITOR))],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> ProjectRead:
    return TaskService.create_project(session, workspace_id, project_in, current_user)


@router.get("/projects", response_model=list[ProjectRead])
@router.get("/projects/", response_model=list[ProjectRead], include_in_schema=False)
def list_projects(
    workspace_id: uuid.UUID,
    auth_context: Annotated[tuple[Workspace, WorkspaceMember], Depends(require_workspace_access(WorkspaceRole.VIEWER))],
    session: Annotated[Session, Depends(get_session)],
) -> list[ProjectRead]:
    return TaskService.list_projects(session, workspace_id)


@router.post("/projects/from-note", response_model=ProjectFromNoteResponse, status_code=status.HTTP_201_CREATED)
def create_project_from_note(
    workspace_id: uuid.UUID,
    req: ProjectFromNoteCreate,
    auth_context: Annotated[tuple[Workspace, WorkspaceMember], Depends(require_workspace_access(WorkspaceRole.EDITOR))],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> ProjectFromNoteResponse:
    return TaskService.create_project_from_note(session, workspace_id, req, current_user)


@router.get("/projects/{project_id}", response_model=ProjectDetailRead)
def get_project_detail(
    workspace_id: uuid.UUID,
    project_id: uuid.UUID,
    auth_context: Annotated[tuple[Workspace, WorkspaceMember], Depends(require_workspace_access(WorkspaceRole.VIEWER))],
    session: Annotated[Session, Depends(get_session)],
) -> ProjectDetailRead:
    return TaskService.get_project_detail(session, workspace_id, project_id)


@router.patch("/projects/{project_id}", response_model=ProjectRead)
def update_project(
    workspace_id: uuid.UUID,
    project_id: uuid.UUID,
    update_in: ProjectUpdate,
    auth_context: Annotated[tuple[Workspace, WorkspaceMember], Depends(require_workspace_access(WorkspaceRole.EDITOR))],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> ProjectRead:
    return TaskService.update_project(session, workspace_id, project_id, update_in, current_user)


@router.post("/projects/{project_id}/links", response_model=ProjectLinkedItemRead, status_code=status.HTTP_201_CREATED)
def link_project_entity(
    workspace_id: uuid.UUID,
    project_id: uuid.UUID,
    link_in: ProjectLinkCreate,
    auth_context: Annotated[tuple[Workspace, WorkspaceMember], Depends(require_workspace_access(WorkspaceRole.EDITOR))],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> ProjectLinkedItemRead:
    return TaskService.link_entity_to_project(session, workspace_id, project_id, link_in, current_user)


# ---------------------------------------------------------------------------
# Tasks (FR-096, FR-097, FR-101, FR-102, FR-103, FR-105)
# ---------------------------------------------------------------------------

@router.post("/tasks", response_model=TaskRead, status_code=status.HTTP_201_CREATED)
@router.post("/tasks/", response_model=TaskRead, status_code=status.HTTP_201_CREATED, include_in_schema=False)
def create_task(
    workspace_id: uuid.UUID,
    task_in: TaskCreate,
    auth_context: Annotated[tuple[Workspace, WorkspaceMember], Depends(require_workspace_access(WorkspaceRole.EDITOR))],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> TaskRead:
    return TaskService.create_task(session, workspace_id, task_in, current_user)


@router.get("/tasks", response_model=list[TaskRead])
@router.get("/tasks/", response_model=list[TaskRead], include_in_schema=False)
def list_tasks(
    workspace_id: uuid.UUID,
    auth_context: Annotated[tuple[Workspace, WorkspaceMember], Depends(require_workspace_access(WorkspaceRole.VIEWER))],
    session: Annotated[Session, Depends(get_session)],
    status_filter: TaskStatus | None = Query(default=None, alias="status"),
    assignee_id: uuid.UUID | None = Query(default=None),
    project_id: uuid.UUID | None = Query(default=None),
    source_type: TaskSourceType | None = Query(default=None),
    source_id: uuid.UUID | None = Query(default=None),
    due_before: datetime | None = Query(default=None),
    due_after: datetime | None = Query(default=None),
) -> list[TaskRead]:
    return TaskService.list_tasks(
        session,
        workspace_id,
        status_filter=status_filter,
        assignee_id=assignee_id,
        project_id=project_id,
        source_type=source_type,
        source_id=source_id,
        due_before=due_before,
        due_after=due_after,
    )


@router.get("/tasks/reminders", response_model=list[TaskRead])
def get_due_reminders(
    workspace_id: uuid.UUID,
    auth_context: Annotated[tuple[Workspace, WorkspaceMember], Depends(require_workspace_access(WorkspaceRole.VIEWER))],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
    days: int = Query(default=3, ge=0, le=90),
) -> list[TaskRead]:
    return TaskService.get_due_reminders(session, workspace_id, current_user, days=days)


@router.post("/tasks/from-source", response_model=TaskRead, status_code=status.HTTP_201_CREATED)
def create_task_from_source(
    workspace_id: uuid.UUID,
    req: TaskFromSourceCreate,
    auth_context: Annotated[tuple[Workspace, WorkspaceMember], Depends(require_workspace_access(WorkspaceRole.EDITOR))],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> TaskRead:
    return TaskService.create_task_from_source(session, workspace_id, req, current_user)


@router.get("/tasks/{task_id}", response_model=TaskDetailRead)
def get_task_detail(
    workspace_id: uuid.UUID,
    task_id: uuid.UUID,
    auth_context: Annotated[tuple[Workspace, WorkspaceMember], Depends(require_workspace_access(WorkspaceRole.VIEWER))],
    session: Annotated[Session, Depends(get_session)],
) -> TaskDetailRead:
    return TaskService.get_task_detail(session, workspace_id, task_id)


@router.patch("/tasks/{task_id}", response_model=TaskRead)
def update_task(
    workspace_id: uuid.UUID,
    task_id: uuid.UUID,
    update_in: TaskUpdate,
    auth_context: Annotated[tuple[Workspace, WorkspaceMember], Depends(require_workspace_access(WorkspaceRole.EDITOR))],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> TaskRead:
    return TaskService.update_task(session, workspace_id, task_id, update_in, current_user)


@router.patch("/tasks/{task_id}/status", response_model=TaskRead)
def update_task_status(
    workspace_id: uuid.UUID,
    task_id: uuid.UUID,
    status_in: TaskStatusUpdate,
    auth_context: Annotated[tuple[Workspace, WorkspaceMember], Depends(require_workspace_access(WorkspaceRole.EDITOR))],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> TaskRead:
    return TaskService.update_task_status(
        session, workspace_id, task_id, status_in.status, current_user
    )


@router.post("/tasks/{task_id}/sync-checklist", response_model=TaskChecklistSyncResponse)
def sync_task_checklist(
    workspace_id: uuid.UUID,
    task_id: uuid.UUID,
    req: TaskChecklistSyncRequest,
    auth_context: Annotated[tuple[Workspace, WorkspaceMember], Depends(require_workspace_access(WorkspaceRole.EDITOR))],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> TaskChecklistSyncResponse:
    return TaskService.sync_checklist(session, workspace_id, task_id, req.direction, current_user)


# ---------------------------------------------------------------------------
# Task Suggestions (FR-098)
# ---------------------------------------------------------------------------

@router.post("/notes/{note_id}/task-suggestions/scan", response_model=list[TaskSuggestionRead])
def scan_note_task_suggestions(
    workspace_id: uuid.UUID,
    note_id: uuid.UUID,
    auth_context: Annotated[tuple[Workspace, WorkspaceMember], Depends(require_workspace_access(WorkspaceRole.EDITOR))],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
    include_ai: bool = Query(default=True),
) -> list[TaskSuggestionRead]:
    return TaskService.scan_note_suggestions(
        session, workspace_id, note_id, current_user, include_ai=include_ai
    )


@router.get("/notes/{note_id}/task-suggestions", response_model=list[TaskSuggestionRead])
def list_note_task_suggestions(
    workspace_id: uuid.UUID,
    note_id: uuid.UUID,
    auth_context: Annotated[tuple[Workspace, WorkspaceMember], Depends(require_workspace_access(WorkspaceRole.VIEWER))],
    session: Annotated[Session, Depends(get_session)],
    status_filter: TaskSuggestionStatus | None = Query(default=None, alias="status"),
) -> list[TaskSuggestionRead]:
    return TaskService.list_note_suggestions(
        session, workspace_id, note_id, status_filter=status_filter
    )


@router.post("/task-suggestions/{suggestion_id}/accept", response_model=TaskRead, status_code=status.HTTP_201_CREATED)
def accept_task_suggestion(
    workspace_id: uuid.UUID,
    suggestion_id: uuid.UUID,
    auth_context: Annotated[tuple[Workspace, WorkspaceMember], Depends(require_workspace_access(WorkspaceRole.EDITOR))],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
    accept_in: TaskSuggestionAcceptRequest | None = None,
) -> TaskRead:
    return TaskService.accept_suggestion(
        session,
        workspace_id,
        suggestion_id,
        accept_in or TaskSuggestionAcceptRequest(),
        current_user,
    )


@router.post("/task-suggestions/{suggestion_id}/reject", response_model=TaskSuggestionRead)
def reject_task_suggestion(
    workspace_id: uuid.UUID,
    suggestion_id: uuid.UUID,
    auth_context: Annotated[tuple[Workspace, WorkspaceMember], Depends(require_workspace_access(WorkspaceRole.EDITOR))],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> TaskSuggestionRead:
    return TaskService.reject_suggestion(session, workspace_id, suggestion_id, current_user)

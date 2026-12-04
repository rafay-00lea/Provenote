import uuid
from typing import Annotated
from fastapi import APIRouter, Depends, Query, status
from sqlmodel import Session
from app.core.db import get_session
from app.core.deps import get_current_user, require_workspace_access
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember, WorkspaceRole
from app.schemas.notebook import (
    NotebookCreate,
    NotebookRead,
    NotebookUpdate,
    PageCreate,
    PageMoveRequest,
    PageRenameRequest,
    PageTreeItemRead,
    PageTreeResponse,
)
from app.services.notebook_service import MAX_TREE_CHILDREN, NotebookService

router = APIRouter(
    prefix="/workspaces/{workspace_id}",
    tags=["Notebooks & Page Tree"],
)


@router.post("/notebooks", response_model=NotebookRead, status_code=status.HTTP_201_CREATED)
def create_notebook(
    workspace_id: uuid.UUID,
    nb_in: NotebookCreate,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.EDITOR)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> NotebookRead:
    return NotebookService.create_notebook(session, workspace_id, nb_in, current_user)


@router.get("/notebooks", response_model=list[NotebookRead])
def list_notebooks(
    workspace_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.VIEWER)),
    ],
    session: Annotated[Session, Depends(get_session)],
    include_archived: bool = Query(default=False),
) -> list[NotebookRead]:
    return NotebookService.list_notebooks(
        session, workspace_id, include_archived=include_archived
    )


@router.patch("/notebooks/{notebook_id}", response_model=NotebookRead)
def update_notebook(
    workspace_id: uuid.UUID,
    notebook_id: uuid.UUID,
    nb_in: NotebookUpdate,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.EDITOR)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> NotebookRead:
    return NotebookService.update_notebook(session, workspace_id, notebook_id, nb_in, current_user)


@router.post("/notebooks/{notebook_id}/archive", response_model=NotebookRead)
def archive_notebook(
    workspace_id: uuid.UUID,
    notebook_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.EDITOR)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> NotebookRead:
    return NotebookService.archive_notebook(session, workspace_id, notebook_id, current_user)


@router.get("/page-tree", response_model=PageTreeResponse)
def get_page_tree(
    workspace_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.VIEWER)),
    ],
    session: Annotated[Session, Depends(get_session)],
    children_limit: int = Query(default=MAX_TREE_CHILDREN, ge=1, le=MAX_TREE_CHILDREN),
    children_offset: int = Query(default=0, ge=0),
) -> PageTreeResponse:
    return NotebookService.get_page_tree(
        session,
        workspace_id,
        children_limit=children_limit,
        children_offset=children_offset,
    )


@router.post("/pages", response_model=PageTreeItemRead, status_code=status.HTTP_201_CREATED)
def create_page(
    workspace_id: uuid.UUID,
    page_in: PageCreate,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.EDITOR)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> PageTreeItemRead:
    return NotebookService.create_page(session, workspace_id, page_in, current_user)


@router.patch("/pages/{root_id}/move", response_model=PageTreeItemRead)
def move_page(
    workspace_id: uuid.UUID,
    root_id: uuid.UUID,
    move_in: PageMoveRequest,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.EDITOR)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> PageTreeItemRead:
    return NotebookService.move_page(session, workspace_id, root_id, move_in, current_user)


@router.patch("/pages/{root_id}/rename", response_model=PageTreeItemRead)
def rename_page(
    workspace_id: uuid.UUID,
    root_id: uuid.UUID,
    rename_in: PageRenameRequest,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.EDITOR)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> PageTreeItemRead:
    return NotebookService.rename_page(session, workspace_id, root_id, rename_in, current_user)


@router.post("/pages/{root_id}/archive", response_model=PageTreeItemRead)
def archive_page(
    workspace_id: uuid.UUID,
    root_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.EDITOR)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> PageTreeItemRead:
    return NotebookService.archive_page(session, workspace_id, root_id, current_user)


@router.post("/pages/{root_id}/restore-page", response_model=PageTreeItemRead)
def restore_page(
    workspace_id: uuid.UUID,
    root_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.EDITOR)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> PageTreeItemRead:
    return NotebookService.restore_page(session, workspace_id, root_id, current_user)

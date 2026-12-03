import uuid
from typing import Annotated
from fastapi import APIRouter, Depends, status
from sqlmodel import Session
from app.core.db import get_session
from app.core.deps import get_current_user, require_workspace_access
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember, WorkspaceRole
from app.schemas.workspace import (
    WorkspaceCreate,
    WorkspaceDetailRead,
    WorkspaceMemberAdd,
    WorkspaceMemberRead,
    WorkspaceRead,
    WorkspaceUpdate,
)
from app.services.workspace_service import WorkspaceService

router = APIRouter(prefix="/workspaces", tags=["Workspaces"])

@router.post("/", response_model=WorkspaceRead, status_code=status.HTTP_201_CREATED)
def create_workspace(
    workspace_in: WorkspaceCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> WorkspaceRead:
    """Create a new workspace with current user as owner."""
    workspace = WorkspaceService.create_workspace(session, workspace_in, current_user)
    read = WorkspaceRead.model_validate(workspace)
    read.current_user_role = WorkspaceRole.OWNER.value
    return read

@router.get("/", response_model=list[WorkspaceRead])
def list_workspaces(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> list[WorkspaceRead]:
    """List all workspaces that current user owns or is a member of."""
    return WorkspaceService.list_user_workspaces(session, current_user)

@router.get("/{workspace_id}", response_model=WorkspaceDetailRead)
def get_workspace(
    workspace_id: uuid.UUID,
    auth_context: Annotated[tuple[Workspace, WorkspaceMember], Depends(require_workspace_access(WorkspaceRole.VIEWER))],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> WorkspaceDetailRead:
    """Get detailed information and member list for a workspace."""
    return WorkspaceService.get_workspace_detail(session, workspace_id, current_user)

@router.patch("/{workspace_id}", response_model=WorkspaceRead)
def update_workspace(
    workspace_id: uuid.UUID,
    update_in: WorkspaceUpdate,
    auth_context: Annotated[tuple[Workspace, WorkspaceMember], Depends(require_workspace_access(WorkspaceRole.EDITOR))],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> WorkspaceRead:
    """Update workspace details. Requires EDITOR or OWNER role."""
    workspace, membership = auth_context
    updated = WorkspaceService.update_workspace(session, workspace, update_in, changed_by=current_user.id)
    read = WorkspaceRead.model_validate(updated)
    read.current_user_role = membership.role if membership else WorkspaceRole.OWNER.value
    return read

@router.post("/{workspace_id}/members", response_model=WorkspaceMemberRead, status_code=status.HTTP_201_CREATED)
def add_workspace_member(
    workspace_id: uuid.UUID,
    member_in: WorkspaceMemberAdd,
    auth_context: Annotated[tuple[Workspace, WorkspaceMember], Depends(require_workspace_access(WorkspaceRole.OWNER))],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> WorkspaceMemberRead:
    """Add a member to the workspace. Requires OWNER role."""
    member = WorkspaceService.add_member(session, workspace_id, member_in, changed_by=current_user.id)
    target_user = session.get(User, member.user_id)
    return WorkspaceMemberRead(
        id=member.id,
        workspace_id=member.workspace_id,
        user_id=member.user_id,
        user_email=target_user.email if target_user else None,
        user_full_name=target_user.full_name if target_user else None,
        role=member.role,
        joined_at=member.joined_at,
    )

@router.delete("/{workspace_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_workspace_member(
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    auth_context: Annotated[tuple[Workspace, WorkspaceMember], Depends(require_workspace_access(WorkspaceRole.OWNER))],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> None:
    """Remove a member from the workspace. Requires OWNER role."""
    workspace, _ = auth_context
    WorkspaceService.remove_member(session, workspace, user_id, changed_by=current_user.id)

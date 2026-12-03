import uuid
from typing import Annotated
from fastapi import APIRouter, Depends
from sqlmodel import Session
from app.core.db import get_session
from app.core.deps import require_workspace_access
from app.models.workspace import Workspace, WorkspaceMember, WorkspaceRole
from app.schemas.dashboard import DashboardResponse
from app.services.dashboard_service import DashboardService

router = APIRouter(
    prefix="/workspaces/{workspace_id}/dashboard",
    tags=["Dashboard & Analytics"],
)


@router.get("", response_model=DashboardResponse)
@router.get("/", response_model=DashboardResponse, include_in_schema=False)
def get_workspace_dashboard(
    workspace_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.VIEWER)),
    ],
    session: Annotated[Session, Depends(get_session)],
) -> DashboardResponse:
    """Return authorized workspace counts, recent notes, and 10 latest activity events (FR-113, FR-114)."""
    return DashboardService.get_dashboard(session, workspace_id)

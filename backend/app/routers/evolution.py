import uuid
from typing import Annotated
from fastapi import APIRouter, Depends
from sqlmodel import Session
from app.core.db import get_session
from app.core.deps import get_current_user, require_workspace_access
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember, WorkspaceRole
from app.schemas.evolution import EvolutionTimelineRead
from app.services.evolution_service import EvolutionService

router = APIRouter(
    prefix="/workspaces/{workspace_id}/evolution",
    tags=["Evolution Timeline"],
)


@router.get("/note/{root_item_id}", response_model=EvolutionTimelineRead)
def get_note_evolution(
    workspace_id: uuid.UUID,
    root_item_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.VIEWER)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> EvolutionTimelineRead:
    """Return chronologically ordered evolution timeline for a note lineage (FR-092)."""
    return EvolutionService.get_note_evolution(
        session, workspace_id, root_item_id, current_user=current_user
    )


@router.get("/decision/{decision_id}", response_model=EvolutionTimelineRead)
def get_decision_evolution(
    workspace_id: uuid.UUID,
    decision_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.VIEWER)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> EvolutionTimelineRead:
    """Return chronologically ordered evolution timeline for a decision (FR-091, FR-094)."""
    return EvolutionService.get_decision_evolution(
        session, workspace_id, decision_id, current_user=current_user
    )

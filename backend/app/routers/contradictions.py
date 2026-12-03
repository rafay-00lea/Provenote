import uuid
from typing import Annotated
from fastapi import APIRouter, Depends, Query
from sqlmodel import Session
from app.core.db import get_session
from app.core.deps import get_current_user, require_workspace_access
from app.models.contradiction import ContradictionStatus, ContradictionType
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember, WorkspaceRole
from app.schemas.contradiction import (
    ContradictionCandidateRead,
    ContradictionDetailRead,
    ContradictionReviewRequest,
    ContradictionScanRequest,
    ContradictionScanResponse,
)
from app.services.contradiction_service import ContradictionService

router = APIRouter(
    prefix="/workspaces/{workspace_id}/contradictions",
    tags=["Contradiction Detection"],
)


@router.post("/scan", response_model=ContradictionScanResponse)
def scan_contradictions(
    workspace_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.EDITOR)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
    req: ContradictionScanRequest | None = None,
) -> ContradictionScanResponse:
    """Run contradiction analysis across the workspace or for a specific note (FR-080)."""
    payload = req or ContradictionScanRequest()
    return ContradictionService.scan_workspace(
        session,
        workspace_id,
        note_id=payload.note_id,
        include_ai=payload.include_ai,
        current_user=current_user,
    )


@router.get("", response_model=list[ContradictionCandidateRead])
@router.get("/", response_model=list[ContradictionCandidateRead], include_in_schema=False)
def list_contradictions(
    workspace_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.VIEWER)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
    status_filter: ContradictionStatus | None = Query(default=None, alias="status"),
    type_filter: ContradictionType | None = Query(default=None, alias="type"),
    note_id: uuid.UUID | None = Query(default=None),
) -> list[ContradictionCandidateRead]:
    """List contradiction candidates for the workspace (FR-078, FR-081)."""
    return ContradictionService.list_candidates(
        session,
        workspace_id,
        status_filter=status_filter,
        type_filter=type_filter,
        note_id=note_id,
        current_user=current_user,
    )


@router.get("/{candidate_id}", response_model=ContradictionDetailRead)
def get_contradiction_detail(
    workspace_id: uuid.UUID,
    candidate_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.VIEWER)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> ContradictionDetailRead:
    """Retrieve contradiction candidate details and review history."""
    return ContradictionService.get_candidate_detail(
        session, workspace_id, candidate_id, current_user=current_user
    )


@router.post("/{candidate_id}/review", response_model=ContradictionDetailRead)
def review_contradiction_candidate(
    workspace_id: uuid.UUID,
    candidate_id: uuid.UUID,
    req: ContradictionReviewRequest,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.EDITOR)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> ContradictionDetailRead:
    """Confirm, dismiss, defer, or resolve a contradiction candidate with rationale (FR-082)."""
    return ContradictionService.review_candidate(
        session, workspace_id, candidate_id, req, current_user
    )

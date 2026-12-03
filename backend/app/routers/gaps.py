import uuid
from typing import Annotated
from fastapi import APIRouter, Depends, Query
from sqlmodel import Session
from app.core.db import get_session
from app.core.deps import get_current_user, require_workspace_access
from app.models.gap import GapKind, GapStatus
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember, WorkspaceRole
from app.schemas.gap import (
    DecisionCompletenessRead,
    GapReviewRequest,
    GapScanResponse,
    KnowledgeGapRead,
)
from app.services.gap_service import GapService

router = APIRouter(
    prefix="/workspaces/{workspace_id}",
    tags=["Knowledge Gaps"],
)


@router.post("/gaps/scan", response_model=GapScanResponse)
def scan_knowledge_gaps(
    workspace_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.EDITOR)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> GapScanResponse:
    """Explicitly scan workspace notes & decisions for knowledge gaps (FR-085..FR-087)."""
    return GapService.scan_workspace(session, workspace_id, current_user=current_user)


@router.get("/gaps", response_model=list[KnowledgeGapRead])
@router.get("/gaps/", response_model=list[KnowledgeGapRead], include_in_schema=False)
def list_knowledge_gaps(
    workspace_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.VIEWER)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
    kind: GapKind | None = Query(default=None),
    status_filter: GapStatus | None = Query(default=None, alias="status"),
) -> list[KnowledgeGapRead]:
    """List workspace knowledge gaps with optional kind/status filters (FR-088)."""
    return GapService.list_gaps(
        session,
        workspace_id,
        kind_filter=kind,
        status_filter=status_filter,
        current_user=current_user,
    )


@router.post("/gaps/{gap_id}/review", response_model=KnowledgeGapRead)
def review_knowledge_gap(
    workspace_id: uuid.UUID,
    gap_id: uuid.UUID,
    req: GapReviewRequest,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.EDITOR)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> KnowledgeGapRead:
    """Accept (creating a task or stub note), dismiss, or defer a knowledge gap (FR-088)."""
    return GapService.review_gap(session, workspace_id, gap_id, req, current_user)


@router.get("/decisions/{decision_id}/completeness", response_model=DecisionCompletenessRead)
def get_decision_completeness(
    workspace_id: uuid.UUID,
    decision_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.VIEWER)),
    ],
    session: Annotated[Session, Depends(get_session)],
) -> DecisionCompletenessRead:
    """Evaluate decision record completeness (rationale, evidence, owner, review date) (FR-085)."""
    return GapService.get_decision_completeness(session, workspace_id, decision_id)

import uuid
from typing import Annotated
from fastapi import APIRouter, Depends, Query, status
from sqlmodel import Session
from app.core.db import get_session
from app.core.deps import get_current_user, require_workspace_access
from app.models.decision import DecisionStatus
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember, WorkspaceRole
from app.schemas.decision import (
    AuditEventRead,
    DecisionCreate,
    DecisionDetailRead,
    DecisionRead,
    DecisionStatusUpdate,
    DecisionUpdate,
    EvidenceCreate,
    EvidenceRead,
)
from app.services.decision_service import DecisionService

router = APIRouter(
    prefix="/workspaces/{workspace_id}/decisions",
    tags=["Decision Records & Provenance"],
)

@router.post("/", response_model=DecisionRead, status_code=status.HTTP_201_CREATED)
def create_decision(
    workspace_id: uuid.UUID,
    decision_in: DecisionCreate,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.EDITOR)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> DecisionRead:
    """Create a new decision record in the workspace. Requires EDITOR or OWNER role."""
    decision = DecisionService.create_decision(session, workspace_id, decision_in, current_user)
    read = DecisionRead.model_validate(decision)
    read.created_by_name = current_user.full_name
    return read

@router.get("/", response_model=list[DecisionRead])
def list_decisions(
    workspace_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.VIEWER)),
    ],
    session: Annotated[Session, Depends(get_session)],
    status_filter: DecisionStatus | None = Query(default=None, alias="status"),
) -> list[DecisionRead]:
    """List decision records in the workspace. Requires VIEWER, EDITOR, or OWNER role."""
    return DecisionService.list_decisions(session, workspace_id, status_filter=status_filter)

@router.get("/{decision_id}", response_model=DecisionDetailRead)
def get_decision_detail(
    workspace_id: uuid.UUID,
    decision_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.VIEWER)),
    ],
    session: Annotated[Session, Depends(get_session)],
) -> DecisionDetailRead:
    """Retrieve full decision details, linked evidence references, and change audit history."""
    return DecisionService.get_decision_detail(session, workspace_id, decision_id)

@router.put("/{decision_id}", response_model=DecisionDetailRead)
def update_decision(
    workspace_id: uuid.UUID,
    decision_id: uuid.UUID,
    update_in: DecisionUpdate,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.EDITOR)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> DecisionDetailRead:
    """Update decision metadata and record an audit event. Requires EDITOR or OWNER role."""
    return DecisionService.update_decision(
        session, workspace_id, decision_id, update_in, current_user
    )

@router.patch("/{decision_id}/status", response_model=DecisionDetailRead)
def update_decision_status(
    workspace_id: uuid.UUID,
    decision_id: uuid.UUID,
    status_in: DecisionStatusUpdate,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.EDITOR)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> DecisionDetailRead:
    """Update decision status and generate an audit record. Requires EDITOR or OWNER role."""
    return DecisionService.update_decision_status(
        session, workspace_id, decision_id, status_in, current_user
    )

@router.post(
    "/{decision_id}/evidence",
    response_model=EvidenceRead,
    status_code=status.HTTP_201_CREATED,
)
def attach_evidence(
    workspace_id: uuid.UUID,
    decision_id: uuid.UUID,
    evidence_in: EvidenceCreate,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.EDITOR)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> EvidenceRead:
    """
    Attach an existing knowledge item version as evidence for this decision.
    Enforces workspace isolation and records an audit event. Requires EDITOR or OWNER.
    """
    return DecisionService.attach_evidence(
        session, workspace_id, decision_id, evidence_in, current_user
    )

@router.get("/{decision_id}/evidence", response_model=list[EvidenceRead])
def list_decision_evidence(
    workspace_id: uuid.UUID,
    decision_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.VIEWER)),
    ],
    session: Annotated[Session, Depends(get_session)],
) -> list[EvidenceRead]:
    """List all evidence references linked to this decision."""
    return DecisionService.list_evidence(session, workspace_id, decision_id)

@router.get("/{decision_id}/history", response_model=list[AuditEventRead])
def get_decision_history(
    workspace_id: uuid.UUID,
    decision_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.VIEWER)),
    ],
    session: Annotated[Session, Depends(get_session)],
) -> list[AuditEventRead]:
    """Retrieve chronologically ordered audit events for this decision."""
    return DecisionService.get_decision_history(session, workspace_id, decision_id)

import uuid
from typing import Annotated
from fastapi import APIRouter, Depends, Query, status
from sqlmodel import Session
from app.core.db import get_session
from app.core.deps import get_current_user, require_workspace_access
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember, WorkspaceRole
from app.schemas.review import (
    ConflictCandidateCreate,
    ReviewActionLogRead,
    ReviewActionRequest,
    ReviewFlagRead,
)
from app.services.review_service import ReviewService

router = APIRouter(
    prefix="/workspaces/{workspace_id}/reviews",
    tags=["Stale Records & Conflict Review"],
)


@router.get("/", response_model=list[ReviewFlagRead])
def list_review_flags(
    workspace_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.VIEWER)),
    ],
    session: Annotated[Session, Depends(get_session)],
    flag_type: str | None = Query(default=None, description="Filter by flag type: stale or conflict"),
    status: str | None = Query(default=None, description="Filter by status: pending, confirmed, dismissed, deferred, resolved"),
) -> list[ReviewFlagRead]:
    """List review flags for the workspace. Requires VIEWER, EDITOR, or OWNER access."""
    return ReviewService.list_review_flags(session, workspace_id, flag_type=flag_type, status_filter=status)


@router.get("/stale", response_model=list[ReviewFlagRead])
def scan_and_list_stale_records(
    workspace_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.VIEWER)),
    ],
    session: Annotated[Session, Depends(get_session)],
) -> list[ReviewFlagRead]:
    """Scan workspace for records past their configured review date and return stale review flags."""
    return ReviewService.scan_stale_records(session, workspace_id)


@router.post("/conflicts", response_model=ReviewFlagRead, status_code=status.HTTP_201_CREATED)
def create_conflict_candidate(
    workspace_id: uuid.UUID,
    conflict_in: ConflictCandidateCreate,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.EDITOR)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> ReviewFlagRead:
    """
    Register a possible conflict candidate labelled as a suggestion.
    Requires EDITOR or OWNER role. Never automatically modifies source records.
    """
    return ReviewService.create_conflict_suggestion(session, workspace_id, conflict_in, current_user)


@router.get("/{flag_id}", response_model=ReviewFlagRead)
def get_review_flag(
    workspace_id: uuid.UUID,
    flag_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.VIEWER)),
    ],
    session: Annotated[Session, Depends(get_session)],
) -> ReviewFlagRead:
    """Retrieve details of a specific review flag. Requires VIEWER or higher."""
    flag = ReviewService.get_review_flag(session, workspace_id, flag_id)
    return ReviewService._to_read(session, flag)


@router.post("/{flag_id}/action", response_model=ReviewFlagRead)
def apply_review_action(
    workspace_id: uuid.UUID,
    flag_id: uuid.UUID,
    action_in: ReviewActionRequest,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.EDITOR)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> ReviewFlagRead:
    """
    Apply a review action (confirm, dismiss, defer, resolve) to a review flag.
    Records the reviewer and action. Requires EDITOR or OWNER role.
    """
    return ReviewService.apply_review_action(session, workspace_id, flag_id, action_in, current_user)


@router.post("/{flag_id}/dismiss", response_model=ReviewFlagRead)
def dismiss_review_flag(
    workspace_id: uuid.UUID,
    flag_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.EDITOR)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> ReviewFlagRead:
    """Dismiss a review flag and record the action. Requires EDITOR or OWNER role."""
    action_in = ReviewActionRequest(action="dismiss", notes="Dismissed by reviewer")
    return ReviewService.apply_review_action(session, workspace_id, flag_id, action_in, current_user)


@router.post("/{flag_id}/confirm", response_model=ReviewFlagRead)
def confirm_review_flag(
    workspace_id: uuid.UUID,
    flag_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.EDITOR)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> ReviewFlagRead:
    """Confirm a review flag and record the action. Requires EDITOR or OWNER role."""
    action_in = ReviewActionRequest(action="confirm", notes="Confirmed by reviewer")
    return ReviewService.apply_review_action(session, workspace_id, flag_id, action_in, current_user)


@router.post("/{flag_id}/defer", response_model=ReviewFlagRead)
def defer_review_flag(
    workspace_id: uuid.UUID,
    flag_id: uuid.UUID,
    action_in: ReviewActionRequest,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.EDITOR)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> ReviewFlagRead:
    """Defer a review flag and optionally update next review date. Requires EDITOR or OWNER role."""
    defer_action = ReviewActionRequest(action="defer", notes=action_in.notes, defer_until=action_in.defer_until)
    return ReviewService.apply_review_action(session, workspace_id, flag_id, defer_action, current_user)


@router.post("/{flag_id}/resolve", response_model=ReviewFlagRead)
def resolve_review_flag(
    workspace_id: uuid.UUID,
    flag_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.EDITOR)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> ReviewFlagRead:
    """Resolve a review flag and record the action. Requires EDITOR or OWNER role."""
    action_in = ReviewActionRequest(action="resolve", notes="Resolved by reviewer")
    return ReviewService.apply_review_action(session, workspace_id, flag_id, action_in, current_user)


@router.get("/{flag_id}/history", response_model=list[ReviewActionLogRead])
def get_review_history(
    workspace_id: uuid.UUID,
    flag_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.VIEWER)),
    ],
    session: Annotated[Session, Depends(get_session)],
) -> list[ReviewActionLogRead]:
    """Retrieve history of actions taken on a review flag. Requires VIEWER or higher."""
    return ReviewService.get_review_history(session, workspace_id, flag_id)

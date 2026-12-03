import uuid
from datetime import datetime, timezone
from typing import Annotated
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlmodel import Session, select
from app.core.db import get_session
from app.core.deps import require_workspace_access
from app.models.decision import AuditEvent
from app.models.workspace import Workspace, WorkspaceMember, WorkspaceRole
from app.schemas.decision import WorkspaceAuditEventRead, WorkspaceAuditLogPage

router = APIRouter(
    prefix="/workspaces/{workspace_id}/audit",
    tags=["Audit Log"],
)


def _normalize_query_dt(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


@router.get("", response_model=WorkspaceAuditLogPage)
@router.get("/", response_model=WorkspaceAuditLogPage, include_in_schema=False)
def list_workspace_audit_events(
    workspace_id: uuid.UUID,
    # ADMIN role will be granted access in Task 2 when WorkspaceRole.ADMIN is introduced.
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.OWNER)),
    ],
    session: Annotated[Session, Depends(get_session)],
    action: str | None = Query(default=None, description="Filter by exact action name"),
    actor_id: uuid.UUID | None = Query(default=None, description="Filter by actor UUID"),
    target_type: str | None = Query(default=None, description="Filter by target_type"),
    outcome: str | None = Query(default=None, description="Filter by outcome (success|denied|failure)"),
    date_from: datetime | None = Query(default=None, description="Filter occurred_at >= date_from"),
    date_to: datetime | None = Query(default=None, description="Filter occurred_at <= date_to"),
    limit: int = Query(default=50, ge=1, le=100, description="Page size (default 50, max 100)"),
    offset: int = Query(default=0, ge=0, description="Pagination offset"),
) -> WorkspaceAuditLogPage:
    """List append-only audit events for a workspace. Requires OWNER role (and ADMIN in Task 2)."""
    base_query = select(AuditEvent).where(AuditEvent.workspace_id == workspace_id)

    if action is not None:
        base_query = base_query.where(AuditEvent.action == action)
    if actor_id is not None:
        base_query = base_query.where(AuditEvent.changed_by == actor_id)
    if target_type is not None:
        base_query = base_query.where(AuditEvent.target_type == target_type)
    if outcome is not None:
        base_query = base_query.where(AuditEvent.outcome == outcome)

    norm_from = _normalize_query_dt(date_from)
    norm_to = _normalize_query_dt(date_to)
    if norm_from is not None:
        base_query = base_query.where(AuditEvent.occurred_at >= norm_from)
    if norm_to is not None:
        base_query = base_query.where(AuditEvent.occurred_at <= norm_to)

    count_query = select(func.count()).select_from(base_query.subquery())
    total = int(session.exec(count_query).one())

    rows = session.exec(
        base_query
        .order_by(AuditEvent.occurred_at.desc(), AuditEvent.id.asc())
        .offset(offset)
        .limit(limit)
    ).all()

    items = [
        WorkspaceAuditEventRead(
            id=row.id,
            workspace_id=row.workspace_id,
            actor_id=row.changed_by,
            action=row.action,
            target_type=row.target_type,
            target_id=row.target_id,
            outcome=row.outcome,
            details=row.details,
            occurred_at=row.occurred_at or row.created_at,
        )
        for row in rows
    ]
    return WorkspaceAuditLogPage(
        total=total,
        items=items,
        limit=limit,
        offset=offset,
    )

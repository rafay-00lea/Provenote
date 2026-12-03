import uuid
from datetime import datetime
from typing import Annotated
from fastapi import APIRouter, Depends, Query
from sqlmodel import Session
from app.core.db import get_session
from app.core.deps import require_workspace_access
from app.models.workspace import Workspace, WorkspaceMember, WorkspaceRole
from app.schemas.search import SearchResponse
from app.services.search_service import SearchService

router = APIRouter(
    prefix="/workspaces/{workspace_id}/search",
    tags=["Search & Retrieval"],
)


@router.get("", response_model=SearchResponse)
@router.get("/", response_model=SearchResponse, include_in_schema=False)
def search_workspace(
    workspace_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.VIEWER)),
    ],
    session: Annotated[Session, Depends(get_session)],
    q: str = Query(default="", max_length=500, description="Keyword query"),
    type: str = Query(default="all", description="note|decision|task|all"),
    tag: str | None = Query(default=None),
    author: str | None = Query(default=None),
    status: str | None = Query(default=None),
    source: str | None = Query(default=None),
    from_dt: datetime | None = Query(default=None, alias="from"),
    to_dt: datetime | None = Query(default=None, alias="to"),
    as_of: datetime | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
) -> SearchResponse:
    """Keyword & time-scoped search across authorized workspace records (FR-058, FR-059)."""
    return SearchService.search_workspace(
        session,
        workspace_id,
        q=q,
        entity_type=type,
        tag=tag,
        author=author,
        status_filter=status,
        source=source,
        from_dt=from_dt,
        to_dt=to_dt,
        as_of=as_of,
        page=page,
        limit=limit,
    )

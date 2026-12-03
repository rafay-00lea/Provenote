import uuid
from datetime import datetime
from typing import Annotated
from fastapi import APIRouter, Depends, Query, status
from sqlmodel import Session
from app.core.db import get_session
from app.core.deps import get_current_user, require_workspace_access
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember, WorkspaceRole
from app.schemas.graph import (
    GraphResponse,
    ImpactAnalysisRead,
    LinkCreate,
    LinkRead,
)
from app.services.graph_service import GraphService

router = APIRouter(
    prefix="/workspaces/{workspace_id}",
    tags=["Knowledge Graph & Linking"],
)


@router.post("/links", response_model=LinkRead, status_code=status.HTTP_201_CREATED)
def create_link(
    workspace_id: uuid.UUID,
    link_in: LinkCreate,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.EDITOR)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> LinkRead:
    """Create an explicit typed link between records (FR-051). Requires EDITOR+."""
    return GraphService.create_link(session, workspace_id, link_in, current_user)


@router.delete("/links/{link_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_link(
    workspace_id: uuid.UUID,
    link_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.EDITOR)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> None:
    """Delete an explicit or wiki-link relationship (FR-051). Requires EDITOR+."""
    GraphService.delete_link(session, workspace_id, link_id, current_user)


@router.get("/links", response_model=list[LinkRead])
def list_links(
    workspace_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.VIEWER)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
    entity: uuid.UUID | None = Query(default=None, description="Filter links involving this entity UUID"),
    type: str | None = Query(default=None, description="Filter by relationship type"),
) -> list[LinkRead]:
    """List workspace links or links involving a given entity (FR-051, FR-053)."""
    return GraphService.list_links(
        session,
        workspace_id,
        entity_id=entity,
        rel_type=type,
        current_user=current_user,
    )


@router.get("/notes/{note_id}/backlinks", response_model=list[LinkRead])
def get_note_backlinks(
    workspace_id: uuid.UUID,
    note_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.VIEWER)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> list[LinkRead]:
    """Return all incoming backlinks targeting this note (FR-052, FR-053)."""
    return GraphService.get_note_backlinks(session, workspace_id, note_id, current_user=current_user)


@router.get("/graph", response_model=GraphResponse)
def get_knowledge_graph(
    workspace_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.VIEWER)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
    types: list[str] | None = Query(default=None, description="Filter by node or edge types"),
    tag: str | None = Query(default=None, description="Filter notes by tag"),
    status_filter: str | None = Query(default=None, alias="status", description="Filter by node status"),
    from_date: datetime | None = Query(default=None),
    to_date: datetime | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=200),
) -> GraphResponse:
    """Return authorized graph nodes & edges with filters and configurable node limit <= 200 (FR-053, FR-056)."""
    return GraphService.get_graph(
        session,
        workspace_id,
        types=types,
        tag=tag,
        status_filter=status_filter,
        from_date=from_date,
        to_date=to_date,
        limit=limit,
        current_user=current_user,
    )


@router.get("/impact/{entity_type}/{entity_id}", response_model=ImpactAnalysisRead)
def get_impact_analysis(
    workspace_id: uuid.UUID,
    entity_type: str,
    entity_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.VIEWER)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> ImpactAnalysisRead:
    """Return directly linked records affected by a change and their relationship paths (FR-057)."""
    return GraphService.get_impact(
        session, workspace_id, entity_type, entity_id, current_user=current_user
    )

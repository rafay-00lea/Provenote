import logging
import uuid
from datetime import datetime
from typing import Annotated
from fastapi import APIRouter, Depends, Query, status
from sqlmodel import Session
from app.core.db import get_session
from app.core.deps import get_current_user, require_workspace_access
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember, WorkspaceRole
from app.schemas.knowledge import (
    KnowledgeItemCreate,
    KnowledgeItemRead,
    KnowledgeItemUpdate,
    KnowledgeVersionDiffRead,
)
from app.services.contradiction_service import ContradictionService
from app.services.graph_service import GraphService
from app.services.knowledge_service import KnowledgeService, _item_to_read

logger = logging.getLogger("contradictions")

router = APIRouter(
    prefix="/workspaces/{workspace_id}/knowledge",
    tags=["Temporal Knowledge"],
)

def _to_read(item, is_latest: bool | None = None) -> KnowledgeItemRead:
    read = _item_to_read(item)
    if is_latest is not None:
        read.is_latest = is_latest
    return read

@router.post("/", response_model=KnowledgeItemRead, status_code=status.HTTP_201_CREATED)
def create_knowledge_item(
    workspace_id: uuid.UUID,
    item_in: KnowledgeItemCreate,
    auth_context: Annotated[tuple[Workspace, WorkspaceMember], Depends(require_workspace_access(WorkspaceRole.EDITOR))],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> KnowledgeItemRead:
    """Create a new knowledge item in the workspace (Version 1). Requires EDITOR or OWNER role."""
    item = KnowledgeService.create_item(
        session, workspace_id, item_in, changed_by=current_user.id
    )
    try:
        GraphService.sync_wiki_links_for_note(session, workspace_id, item, current_user.id)
    except Exception:
        logger.exception("Post-save wiki-link sync failed on create without blocking note save")
    try:
        ContradictionService.scan_workspace(
            session, workspace_id, note_id=item.id, current_user=current_user
        )
    except Exception:
        logger.exception("Post-save contradiction scan failed on create without blocking note save")
    return _to_read(item)

@router.get("/", response_model=list[KnowledgeItemRead])
def list_knowledge_items(
    workspace_id: uuid.UUID,
    auth_context: Annotated[tuple[Workspace, WorkspaceMember], Depends(require_workspace_access(WorkspaceRole.VIEWER))],
    session: Annotated[Session, Depends(get_session)],
    latest_only: bool = Query(default=True, description="Filter for latest non-superseded versions only"),
    search: str | None = Query(default=None, description="Search in title and content"),
    tag: str | None = Query(default=None, description="Filter by tag"),
    include_archived: bool = Query(default=False, description="Include archived items"),
) -> list[KnowledgeItemRead]:
    """List knowledge items in the workspace. Requires VIEWER, EDITOR, or OWNER role."""
    items = KnowledgeService.list_items(
        session,
        workspace_id,
        latest_only=latest_only,
        search=search,
        tag=tag,
        include_archived=include_archived,
    )
    return [_to_read(item) for item in items]

@router.get("/{item_id}", response_model=KnowledgeItemRead)
def get_knowledge_item(
    workspace_id: uuid.UUID,
    item_id: uuid.UUID,
    auth_context: Annotated[tuple[Workspace, WorkspaceMember], Depends(require_workspace_access(WorkspaceRole.VIEWER))],
    session: Annotated[Session, Depends(get_session)],
    before: datetime | None = Query(default=None, description="Point-in-time cutoff before timestamp"),
    cutoff: datetime | None = Query(default=None, description="Point-in-time cutoff timestamp"),
    as_of: datetime | None = Query(default=None, description="Point-in-time as-of timestamp"),
    timestamp: datetime | None = Query(default=None, description="Point-in-time timestamp alias"),
) -> KnowledgeItemRead:
    """Retrieve a specific knowledge item version by ID. Historical versions remain permanently accessible."""
    if before is not None or cutoff is not None or as_of is not None or timestamp is not None:
        item = KnowledgeService.get_latest_version(
            session,
            workspace_id,
            item_id,
            before=before,
            cutoff=cutoff,
            as_of=as_of,
            timestamp=timestamp,
        )
        return _to_read(item, is_latest=True)
    item = KnowledgeService.get_item(session, workspace_id, item_id)
    return _to_read(item)

@router.put("/{item_id}", response_model=KnowledgeItemRead)
@router.post("/{item_id}/versions", response_model=KnowledgeItemRead, status_code=status.HTTP_201_CREATED)
def update_knowledge_item(
    workspace_id: uuid.UUID,
    item_id: uuid.UUID,
    update_in: KnowledgeItemUpdate,
    auth_context: Annotated[tuple[Workspace, WorkspaceMember], Depends(require_workspace_access(WorkspaceRole.EDITOR))],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> KnowledgeItemRead:
    """
    Update a knowledge item by creating a new version.
    The previous version is marked superseded and permanently preserved. Requires EDITOR or OWNER.
    """
    new_item = KnowledgeService.update_item(
        session, workspace_id, item_id, update_in, changed_by=current_user.id
    )
    try:
        GraphService.sync_wiki_links_for_note(session, workspace_id, new_item, current_user.id)
    except Exception:
        logger.exception("Post-save wiki-link sync failed on update without blocking note save")
    try:
        ContradictionService.scan_workspace(
            session, workspace_id, note_id=new_item.id, current_user=current_user
        )
    except Exception:
        logger.exception("Post-save contradiction scan failed on update without blocking note save")
    return _to_read(new_item)

@router.get("/{item_id}/history", response_model=list[KnowledgeItemRead])
def get_knowledge_history(
    workspace_id: uuid.UUID,
    item_id: uuid.UUID,
    auth_context: Annotated[tuple[Workspace, WorkspaceMember], Depends(require_workspace_access(WorkspaceRole.VIEWER))],
    session: Annotated[Session, Depends(get_session)],
    before: datetime | None = Query(default=None, description="Cutoff timestamp: return versions created before this time"),
    after: datetime | None = Query(default=None, description="Cutoff timestamp: return versions created at/after this time"),
    cutoff: datetime | None = Query(default=None, description="Cutoff timestamp for point-in-time historical retrieval"),
    as_of: datetime | None = Query(default=None, description="Point-in-time cutoff alias"),
    timestamp: datetime | None = Query(default=None, description="Point-in-time cutoff alias"),
    until: datetime | None = Query(default=None, description="Upper bound cutoff alias"),
    since: datetime | None = Query(default=None, description="Lower bound cutoff alias"),
) -> list[KnowledgeItemRead]:
    """Retrieve complete version history for a knowledge item ordered chronologically. Supports cutoff time filtering."""
    history = KnowledgeService.get_history(
        session,
        workspace_id,
        item_id,
        before=before,
        after=after,
        cutoff=cutoff,
        as_of=as_of,
        timestamp=timestamp,
        until=until,
        since=since,
    )
    from sqlmodel import select as _select
    import json as _json
    from app.models.decision import AuditEvent

    reads = [_to_read(item) for item in history]
    if reads:
        item_ids = [r.id for r in reads]
        events = list(
            session.exec(
                _select(AuditEvent)
                .where(AuditEvent.target_id.in_(item_ids))
                .order_by(AuditEvent.created_at.desc())
            ).all()
        )
        ev_by_item: dict[uuid.UUID, AuditEvent] = {}
        for ev in events:
            if ev.target_id and ev.target_id not in ev_by_item:
                ev_by_item[ev.target_id] = ev
        user_ids = {ev.changed_by for ev in ev_by_item.values() if ev.changed_by}
        users = (
            {u.id: u.full_name for u in session.exec(_select(User).where(User.id.in_(user_ids))).all()}
            if user_ids
            else {}
        )
        for r in reads:
            ev = ev_by_item.get(r.id)
            if ev:
                r.changed_by_name = users.get(ev.changed_by)
                if ev.details:
                    try:
                        parsed = _json.loads(ev.details)
                        r.change_summary = parsed.get("reason")
                    except Exception:
                        pass
    return reads

@router.get("/{item_id}/latest", response_model=KnowledgeItemRead)
def get_latest_knowledge_version(
    workspace_id: uuid.UUID,
    item_id: uuid.UUID,
    auth_context: Annotated[tuple[Workspace, WorkspaceMember], Depends(require_workspace_access(WorkspaceRole.VIEWER))],
    session: Annotated[Session, Depends(get_session)],
    before: datetime | None = Query(default=None, description="Cutoff before timestamp"),
    after: datetime | None = Query(default=None, description="Cutoff after timestamp"),
    cutoff: datetime | None = Query(default=None, description="Cutoff timestamp"),
    as_of: datetime | None = Query(default=None, description="Point-in-time as-of timestamp"),
    timestamp: datetime | None = Query(default=None, description="Point-in-time timestamp alias"),
) -> KnowledgeItemRead:
    """Retrieve the latest active (non-superseded) version in the lineage, or the latest version as of a cutoff time."""
    latest = KnowledgeService.get_latest_version(
        session,
        workspace_id,
        item_id,
        before=before,
        after=after,
        cutoff=cutoff,
        as_of=as_of,
        timestamp=timestamp,
    )
    return _to_read(latest, is_latest=True)

@router.get("/{item_id}/as-of", response_model=KnowledgeItemRead)
def get_knowledge_as_of(
    workspace_id: uuid.UUID,
    item_id: uuid.UUID,
    auth_context: Annotated[tuple[Workspace, WorkspaceMember], Depends(require_workspace_access(WorkspaceRole.VIEWER))],
    session: Annotated[Session, Depends(get_session)],
    before: datetime | None = Query(default=None, description="Cutoff before timestamp"),
    after: datetime | None = Query(default=None, description="Cutoff after timestamp"),
    cutoff: datetime | None = Query(default=None, description="Cutoff timestamp"),
    as_of: datetime | None = Query(default=None, description="Point-in-time as-of timestamp"),
    timestamp: datetime | None = Query(default=None, description="Point-in-time timestamp alias"),
) -> KnowledgeItemRead:
    """Retrieve the active knowledge version as of a specified cutoff time."""
    item = KnowledgeService.get_latest_version(
        session,
        workspace_id,
        item_id,
        before=before,
        after=after,
        cutoff=cutoff,
        as_of=as_of,
        timestamp=timestamp,
    )
    return _to_read(item, is_latest=True)

@router.get("/{item_id}/compare/{other_item_id}", response_model=KnowledgeVersionDiffRead)
def compare_knowledge_versions(
    workspace_id: uuid.UUID,
    item_id: uuid.UUID,
    other_item_id: uuid.UUID,
    auth_context: Annotated[tuple[Workspace, WorkspaceMember], Depends(require_workspace_access(WorkspaceRole.VIEWER))],
    session: Annotated[Session, Depends(get_session)],
) -> KnowledgeVersionDiffRead:
    """Compare two versions of a knowledge item and return detailed differences."""
    return KnowledgeService.compare_versions(session, workspace_id, item_id, other_item_id)

@router.patch("/{item_id}/archive", response_model=KnowledgeItemRead)
def archive_knowledge_item(
    workspace_id: uuid.UUID,
    item_id: uuid.UUID,
    auth_context: Annotated[tuple[Workspace, WorkspaceMember], Depends(require_workspace_access(WorkspaceRole.EDITOR))],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> KnowledgeItemRead:
    """Archive a knowledge item. Requires EDITOR or OWNER role. This is a metadata-only operation."""
    archived = KnowledgeService.archive_item(
        session, workspace_id, item_id, changed_by=current_user.id
    )
    return _to_read(archived)

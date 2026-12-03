"""
graph_service.py — M5 Knowledge Graph & Linking (FR-051, FR-052, FR-053, FR-056, FR-057).

Responsibilities:
  - Explicit typed links CRUD (supports, contradicts, supersedes, derived-from, depends-on, relates-to)
  - Wiki-link `[[Title]]` synchronization on note create/update (resolved links only; leaves unresolved
    references untouched for M9 Knowledge Gap detection)
  - Backlinks lookup for notes
  - Graph assembly reusing KnowledgeRelationship + EvidenceReference + ReviewFlag("conflict")
    + ContradictionCandidate + ProjectLink + Task source links (limit <= 200, type/tag/status/time filters)
  - Direct-neighbour Impact Analysis with explicit relationship paths
  - Strict workspace authorization & non-disclosing placeholders for restricted nodes
"""
from datetime import datetime, timezone
import hashlib
import re
import uuid
from fastapi import HTTPException, status
from sqlmodel import Session, select
from app.models.contradiction import ContradictionCandidate, ContradictionStatus
from app.models.decision import DecisionRecord, EvidenceReference
from app.models.graph import (
    KnowledgeRelationship,
    RelationshipOrigin,
    RelationshipType,
)
from app.models.knowledge import KnowledgeItem
from app.models.review import ReviewFlag, ReviewFlagType
from app.models.task import Project, ProjectLink, Task
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember
from app.schemas.graph import (
    GraphEdgeRead,
    GraphNodeRead,
    GraphResponse,
    ImpactAnalysisRead,
    ImpactedRecordRead,
    LinkCreate,
    LinkRead,
)
from app.services.audit_service import emit_audit_event
from app.services.knowledge_service import _deserialize_list

CODE_BLOCK_RE = re.compile(r"```.*?```", re.DOTALL)
WIKI_LINK_RE = re.compile(r"\[\[([^\]\r\n]{1,200})\]\]")
MAX_GRAPH_LIMIT = 200


def _norm_dt(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def extract_wiki_link_titles(content: str) -> list[str]:
    """Extract unique [[Title]] targets outside fenced code blocks."""
    cleaned = CODE_BLOCK_RE.sub(" ", content or "")
    seen: set[str] = set()
    titles: list[str] = []
    for m in WIKI_LINK_RE.finditer(cleaned):
        raw = m.group(1).strip()
        if not raw:
            continue
        low = raw.lower()
        if low not in seen:
            seen.add(low)
            titles.append(raw)
    return titles


def _can_read_workspace(session: Session, workspace_id: uuid.UUID, user: User | None) -> bool:
    if user is None:
        return False
    ws = session.get(Workspace, workspace_id)
    if not ws:
        return False
    if ws.owner_id == user.id:
        return True
    member = session.exec(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == user.id,
        )
    ).first()
    return member is not None


def _opaque_restricted_key(entity_id: uuid.UUID | None) -> str:
    digest = hashlib.sha256(str(entity_id or uuid.uuid4()).encode("utf-8")).hexdigest()[:12]
    return f"restricted:{digest}"


def _resolve_entity(
    session: Session,
    workspace_id: uuid.UUID,
    entity_type: str,
    entity_id: uuid.UUID,
    current_user: User | None = None,
) -> tuple[bool, str, str | None, list[str], datetime | None, uuid.UUID]:
    """
    Resolve an entity within `workspace_id`.
    Returns: (readable, title, status, tags, created_at, canonical_id).
    Never discloses title/content/tags of records outside `workspace_id` or unreadable to `current_user`.
    """
    if current_user is not None and not _can_read_workspace(session, workspace_id, current_user):
        return (False, "Restricted record", None, [], None, entity_id)

    if entity_type in ("note", "version", "knowledge_item"):
        rec = session.get(KnowledgeItem, entity_id)
        if rec is None:
            # Might have been passed as root_item_id; check latest in workspace
            rec = session.exec(
                select(KnowledgeItem)
                .where(
                    KnowledgeItem.workspace_id == workspace_id,
                    KnowledgeItem.root_item_id == entity_id,
                )
                .order_by(KnowledgeItem.version_number.desc())
            ).first()
        if rec is None or rec.workspace_id != workspace_id:
            return (False, "Restricted record", None, [], None, entity_id)
        note_status = "archived" if rec.is_archived else ("superseded" if rec.superseded_by_id else "active")
        canonical = rec.id if entity_type == "version" else rec.root_item_id
        return (
            True,
            rec.title,
            note_status,
            _deserialize_list(rec.tags),
            _norm_dt(rec.created_at),
            canonical,
        )

    if entity_type in ("decision", "decision_record"):
        dec = session.get(DecisionRecord, entity_id)
        if dec is None or dec.workspace_id != workspace_id:
            return (False, "Restricted record", None, [], None, entity_id)
        return (True, dec.title, dec.status, [], _norm_dt(dec.created_at), dec.id)

    if entity_type == "task":
        task = session.get(Task, entity_id)
        if task is None or task.workspace_id != workspace_id:
            return (False, "Restricted record", None, [], None, entity_id)
        return (True, task.title, task.status, [], _norm_dt(task.created_at), task.id)

    if entity_type == "project":
        proj = session.get(Project, entity_id)
        if proj is None or proj.workspace_id != workspace_id:
            return (False, "Restricted record", None, [], None, entity_id)
        return (True, proj.name, proj.status, [], _norm_dt(proj.created_at), proj.id)

    return (False, "Restricted record", None, [], None, entity_id)


def _require_entity_in_workspace(
    session: Session, workspace_id: uuid.UUID, entity_type: str, entity_id: uuid.UUID
) -> uuid.UUID:
    readable, _, _, _, _, canonical = _resolve_entity(session, workspace_id, entity_type, entity_id)
    if not readable:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"{entity_type} record not found in this workspace",
        )
    return canonical


def _user_name_map(session: Session, user_ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    if not user_ids:
        return {}
    users = session.exec(select(User).where(User.id.in_(list(user_ids)))).all()
    return {u.id: u.full_name for u in users}


def _collect_reused_workspace_edges(
    session: Session, workspace_id: uuid.UUID
) -> list[tuple[str, uuid.UUID, str, uuid.UUID, str, str, datetime | None, str]]:
    """
    Read existing EvidenceReference, ReviewFlag('conflict'), ContradictionCandidate, ProjectLink,
    and Task source links without migrating them.
    Returns tuples: (from_type, from_id, to_type, to_id, rel_type, origin, created_at, edge_id).
    """
    reused: list[tuple[str, uuid.UUID, str, uuid.UUID, str, str, datetime | None, str]] = []

    # 1) EvidenceReference: note -> decision
    decisions = session.exec(
        select(DecisionRecord).where(DecisionRecord.workspace_id == workspace_id)
    ).all()
    dec_ids = [d.id for d in decisions]
    if dec_ids:
        ev_refs = session.exec(
            select(EvidenceReference).where(EvidenceReference.decision_id.in_(dec_ids))
        ).all()
        for er in ev_refs:
            reused.append(
                (
                    "note",
                    er.knowledge_version_id,
                    "decision",
                    er.decision_id,
                    er.relationship_label or RelationshipType.SUPPORTS.value,
                    "evidence",
                    _norm_dt(er.created_at),
                    f"evidence:{er.id}",
                )
            )

    # 2) ReviewFlag 'conflict' with suggested_conflict_id
    flags = session.exec(
        select(ReviewFlag).where(
            ReviewFlag.workspace_id == workspace_id,
            ReviewFlag.flag_type == ReviewFlagType.CONFLICT.value,
            ReviewFlag.suggested_conflict_id.is_not(None),  # type: ignore
        )
    ).all()
    for fl in flags:
        if fl.suggested_conflict_id is None:
            continue
        src_type = "note" if fl.entity_type == "knowledge_item" else "decision"
        reused.append(
            (
                src_type,
                fl.entity_id,
                "note",
                fl.suggested_conflict_id,
                RelationshipType.CONTRADICTS.value,
                "review_flag",
                _norm_dt(fl.created_at),
                f"review_flag:{fl.id}",
            )
        )

    # 3) Confirmed / resolved ContradictionCandidate
    cands = session.exec(
        select(ContradictionCandidate).where(
            ContradictionCandidate.workspace_id == workspace_id,
            ContradictionCandidate.status.in_(
                [ContradictionStatus.CONFIRMED.value, ContradictionStatus.RESOLVED.value]
            ),
        )
    ).all()
    for c in cands:
        reused.append(
            (
                c.source_a_type,
                c.source_a_id,
                c.source_b_type,
                c.source_b_id,
                RelationshipType.CONTRADICTS.value,
                "contradiction",
                _norm_dt(c.created_at),
                f"contradiction:{c.id}",
            )
        )

    # 4) ProjectLink: project -> entity
    p_links = session.exec(
        select(ProjectLink).where(ProjectLink.workspace_id == workspace_id)
    ).all()
    for pl in p_links:
        reused.append(
            (
                "project",
                pl.project_id,
                pl.entity_type,
                pl.entity_id,
                RelationshipType.RELATES_TO.value,
                "project_link",
                _norm_dt(pl.created_at),
                f"project_link:{pl.id}",
            )
        )

    # 5) Task source links: task -> source
    tasks = session.exec(
        select(Task).where(
            Task.workspace_id == workspace_id,
            Task.source_id.is_not(None),  # type: ignore
        )
    ).all()
    for t in tasks:
        if t.source_id is None or t.source_type not in ("note", "decision"):
            continue
        reused.append(
            (
                "task",
                t.id,
                t.source_type,
                t.source_id,
                RelationshipType.DERIVED_FROM.value,
                "task_source",
                _norm_dt(t.created_at),
                f"task_source:{t.id}",
            )
        )

    return reused


class GraphService:
    @staticmethod
    def create_link(
        session: Session,
        workspace_id: uuid.UUID,
        link_in: LinkCreate,
        current_user: User,
    ) -> LinkRead:
        if link_in.from_id == link_in.to_id and link_in.from_type == link_in.to_type:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot link a record to itself",
            )

        _require_entity_in_workspace(session, workspace_id, link_in.from_type.value, link_in.from_id)
        _require_entity_in_workspace(session, workspace_id, link_in.to_type.value, link_in.to_id)

        existing = session.exec(
            select(KnowledgeRelationship).where(
                KnowledgeRelationship.workspace_id == workspace_id,
                KnowledgeRelationship.from_id == link_in.from_id,
                KnowledgeRelationship.to_id == link_in.to_id,
                KnowledgeRelationship.type == link_in.type.value,
            )
        ).first()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This typed link already exists between the selected records",
            )

        rel = KnowledgeRelationship(
            workspace_id=workspace_id,
            from_type=link_in.from_type.value,
            from_id=link_in.from_id,
            to_type=link_in.to_type.value,
            to_id=link_in.to_id,
            type=link_in.type.value,
            origin=RelationshipOrigin.EXPLICIT.value,
            created_by=current_user.id,
            created_at=datetime.now(timezone.utc),
        )
        session.add(rel)
        session.flush()

        emit_audit_event(
            session=session,
            workspace_id=workspace_id,
            action="relationship_created",
            changed_by=current_user.id,
            target_type="relationship",
            target_id=rel.id,
            outcome="success",
            details={"relationship_label": rel.type},
        )
        session.commit()
        session.refresh(rel)

        return GraphService._rel_to_read(session, workspace_id, rel, current_user)

    @staticmethod
    def delete_link(
        session: Session,
        workspace_id: uuid.UUID,
        link_id: uuid.UUID,
        current_user: User,
    ) -> None:
        rel = session.exec(
            select(KnowledgeRelationship).where(
                KnowledgeRelationship.id == link_id,
                KnowledgeRelationship.workspace_id == workspace_id,
            )
        ).first()
        if not rel:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Relationship link not found in this workspace",
            )

        emit_audit_event(
            session=session,
            workspace_id=workspace_id,
            action="relationship_deleted",
            changed_by=current_user.id,
            target_type="relationship",
            target_id=rel.id,
            outcome="success",
            details={"relationship_label": rel.type},
        )
        session.delete(rel)
        session.commit()

    @staticmethod
    def sync_wiki_links_for_note(
        session: Session,
        workspace_id: uuid.UUID,
        note: KnowledgeItem,
        actor_id: uuid.UUID,
    ) -> list[KnowledgeRelationship]:
        """
        Parse [[Title]] wiki-links from `note` (latest version) and synchronize
        origin='wiki_link' KnowledgeRelationship rows for resolved targets in `workspace_id`.
        Unresolved links are left untouched for the M9 knowledge gap scanner.
        """
        titles = extract_wiki_link_titles(note.content)
        title_keys = {t.lower() for t in titles}

        # Resolve targets among latest non-archived notes in the same workspace
        latest_notes = session.exec(
            select(KnowledgeItem).where(
                KnowledgeItem.workspace_id == workspace_id,
                KnowledgeItem.superseded_by_id.is_(None),
                KnowledgeItem.is_archived == False,  # noqa: E712
            )
        ).all()
        by_title: dict[str, KnowledgeItem] = {}
        for item in latest_notes:
            if item.root_item_id == note.root_item_id:
                continue
            by_title[item.title.strip().lower()] = item

        desired_target_ids: set[uuid.UUID] = {
            by_title[tk].root_item_id for tk in title_keys if tk in by_title
        }

        existing_wiki = list(
            session.exec(
                select(KnowledgeRelationship).where(
                    KnowledgeRelationship.workspace_id == workspace_id,
                    KnowledgeRelationship.from_id == note.root_item_id,
                    KnowledgeRelationship.origin == RelationshipOrigin.WIKI_LINK.value,
                )
            ).all()
        )
        existing_by_target = {r.to_id: r for r in existing_wiki}

        # Remove stale wiki-links no longer present in the latest note content
        for target_id, rel in existing_by_target.items():
            if target_id not in desired_target_ids:
                session.delete(rel)

        # Add newly resolved wiki-links (skip if an explicit relates-to link already exists)
        created_or_kept: list[KnowledgeRelationship] = []
        for target_id in desired_target_ids:
            if target_id in existing_by_target:
                created_or_kept.append(existing_by_target[target_id])
                continue
            dup = session.exec(
                select(KnowledgeRelationship).where(
                    KnowledgeRelationship.workspace_id == workspace_id,
                    KnowledgeRelationship.from_id == note.root_item_id,
                    KnowledgeRelationship.to_id == target_id,
                    KnowledgeRelationship.type == RelationshipType.RELATES_TO.value,
                )
            ).first()
            if dup:
                created_or_kept.append(dup)
                continue

            new_rel = KnowledgeRelationship(
                workspace_id=workspace_id,
                from_type="note",
                from_id=note.root_item_id,
                to_type="note",
                to_id=target_id,
                type=RelationshipType.RELATES_TO.value,
                origin=RelationshipOrigin.WIKI_LINK.value,
                created_by=actor_id,
                created_at=datetime.now(timezone.utc),
            )
            session.add(new_rel)
            created_or_kept.append(new_rel)

        session.commit()
        return created_or_kept

    @staticmethod
    def _rel_to_read(
        session: Session,
        workspace_id: uuid.UUID,
        rel: KnowledgeRelationship,
        current_user: User | None,
        names: dict[uuid.UUID, str] | None = None,
    ) -> LinkRead:
        f_ok, f_title, _, _, _, _ = _resolve_entity(
            session, workspace_id, rel.from_type, rel.from_id, current_user
        )
        t_ok, t_title, _, _, _, _ = _resolve_entity(
            session, workspace_id, rel.to_type, rel.to_id, current_user
        )
        actor_map = names if names is not None else _user_name_map(session, {rel.created_by})
        return LinkRead(
            id=rel.id,
            workspace_id=rel.workspace_id,
            from_type=rel.from_type,
            from_id=rel.from_id if f_ok else None,
            from_title=f_title,
            from_restricted=not f_ok,
            to_type=rel.to_type,
            to_id=rel.to_id if t_ok else None,
            to_title=t_title,
            to_restricted=not t_ok,
            type=rel.type,
            origin=rel.origin,
            readonly=False,
            created_by=rel.created_by,
            created_by_name=actor_map.get(rel.created_by),
            created_at=rel.created_at,
        )

    @staticmethod
    def _entity_match_ids(session: Session, workspace_id: uuid.UUID, entity_id: uuid.UUID) -> set[uuid.UUID]:
        ids = {entity_id}
        note = session.exec(
            select(KnowledgeItem).where(
                KnowledgeItem.workspace_id == workspace_id,
                (KnowledgeItem.id == entity_id) | (KnowledgeItem.root_item_id == entity_id),
            )
        ).first()
        if note:
            versions = session.exec(
                select(KnowledgeItem.id).where(
                    KnowledgeItem.workspace_id == workspace_id,
                    KnowledgeItem.root_item_id == note.root_item_id,
                )
            ).all()
            ids.add(note.root_item_id)
            ids.update(versions)
        return ids

    @staticmethod
    def list_links(
        session: Session,
        workspace_id: uuid.UUID,
        *,
        entity_id: uuid.UUID | None = None,
        rel_type: str | None = None,
        current_user: User | None = None,
    ) -> list[LinkRead]:
        query = select(KnowledgeRelationship).where(
            KnowledgeRelationship.workspace_id == workspace_id
        )
        match_ids = (
            GraphService._entity_match_ids(session, workspace_id, entity_id)
            if entity_id is not None
            else None
        )
        if match_ids is not None:
            id_list = list(match_ids)
            query = query.where(
                (KnowledgeRelationship.from_id.in_(id_list))
                | (KnowledgeRelationship.to_id.in_(id_list))
            )
        if rel_type:
            query = query.where(KnowledgeRelationship.type == rel_type)
        query = query.order_by(KnowledgeRelationship.created_at.desc())
        rows = list(session.exec(query).all())

        names = _user_name_map(session, {r.created_by for r in rows})
        results = [
            GraphService._rel_to_read(session, workspace_id, r, current_user, names)
            for r in rows
        ]

        # Also include reused EvidenceReference & ReviewFlag('conflict') edges
        for f_type, f_id, t_type, t_id, r_type, origin, created_at, _ in _collect_reused_workspace_edges(
            session, workspace_id
        ):
            if rel_type and r_type != rel_type:
                continue
            if match_ids is not None and f_id not in match_ids and t_id not in match_ids:
                continue
            if origin not in ("evidence", "review_flag"):
                continue
            f_ok, f_title, _, _, _, _ = _resolve_entity(session, workspace_id, f_type, f_id, current_user)
            t_ok, t_title, _, _, _, _ = _resolve_entity(session, workspace_id, t_type, t_id, current_user)
            results.append(
                LinkRead(
                    id=None,
                    workspace_id=workspace_id,
                    from_type=f_type,
                    from_id=f_id if f_ok else None,
                    from_title=f_title,
                    from_restricted=not f_ok,
                    to_type=t_type,
                    to_id=t_id if t_ok else None,
                    to_title=t_title,
                    to_restricted=not t_ok,
                    type=r_type,
                    origin=origin,
                    readonly=True,
                    created_by=None,
                    created_by_name=None,
                    created_at=created_at or datetime.now(timezone.utc),
                )
            )

        return results

    @staticmethod
    def get_note_backlinks(
        session: Session,
        workspace_id: uuid.UUID,
        note_id: uuid.UUID,
        current_user: User | None = None,
    ) -> list[LinkRead]:
        target = session.exec(
            select(KnowledgeItem).where(
                KnowledgeItem.workspace_id == workspace_id,
                (KnowledgeItem.id == note_id) | (KnowledgeItem.root_item_id == note_id),
            )
        ).first()
        if not target:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Knowledge note not found in this workspace",
            )
        match_ids = GraphService._entity_match_ids(session, workspace_id, target.root_item_id)
        all_links = GraphService.list_links(
            session, workspace_id, entity_id=target.root_item_id, current_user=current_user
        )
        # Backlinks are incoming links where this note lineage is the target (`to_id`)
        return [lnk for lnk in all_links if lnk.to_id in match_ids]

    @staticmethod
    def get_graph(
        session: Session,
        workspace_id: uuid.UUID,
        *,
        types: list[str] | None = None,
        tag: str | None = None,
        status_filter: str | None = None,
        from_date: datetime | None = None,
        to_date: datetime | None = None,
        limit: int = 100,
        current_user: User | None = None,
    ) -> GraphResponse:
        effective_limit = max(1, min(limit, MAX_GRAPH_LIMIT))
        entity_type_filter: set[str] = set()
        edge_type_filter: set[str] = set()
        valid_entity_types = {"note", "version", "decision", "task", "project"}
        valid_edge_types = {rt.value for rt in RelationshipType}

        for raw_t in types or []:
            for part in raw_t.split(","):
                tok = part.strip().lower()
                if not tok:
                    continue
                if tok in valid_entity_types:
                    entity_type_filter.add(tok)
                elif tok in valid_edge_types:
                    edge_type_filter.add(tok)

        norm_from = _norm_dt(from_date)
        norm_to = _norm_dt(to_date)
        tag_low = tag.strip().lower() if tag and tag.strip() else None
        status_low = status_filter.strip().lower() if status_filter and status_filter.strip() else None

        nodes_by_key: dict[str, GraphNodeRead] = {}
        edges: list[GraphEdgeRead] = []
        seen_edge_keys: set[tuple[str, str, str]] = set()

        def _register_node(
            e_type: str,
            e_id: uuid.UUID,
            *,
            strict_workspace_node: bool = False,
        ) -> str | None:
            readable, title, st, tags, created_at, canonical_id = _resolve_entity(
                session, workspace_id, e_type, e_id, current_user
            )
            if not readable:
                if strict_workspace_node:
                    return None
                r_key = _opaque_restricted_key(e_id)
                if r_key not in nodes_by_key:
                    nodes_by_key[r_key] = GraphNodeRead(
                        key=r_key,
                        entity_type=e_type,
                        entity_id=None,
                        title="Restricted record",
                        status=None,
                        tags=[],
                        created_at=None,
                        restricted=True,
                    )
                return r_key

            norm_type = "note" if e_type == "knowledge_item" else e_type
            node_key = f"{norm_type}:{canonical_id}"
            if node_key in nodes_by_key:
                return node_key

            if entity_type_filter and norm_type not in entity_type_filter:
                return None
            if tag_low and not any(t.lower() == tag_low for t in tags):
                return None
            if status_low and (st or "").lower() != status_low:
                return None
            if norm_from and created_at and created_at < norm_from:
                return None
            if norm_to and created_at and created_at > norm_to:
                return None

            nodes_by_key[node_key] = GraphNodeRead(
                key=node_key,
                entity_type=norm_type,
                entity_id=canonical_id,
                title=title,
                status=st,
                tags=tags,
                created_at=created_at,
                restricted=False,
            )
            return node_key

        # Seed workspace nodes (latest notes, decisions, tasks, projects)
        if not entity_type_filter or "note" in entity_type_filter:
            notes = session.exec(
                select(KnowledgeItem).where(
                    KnowledgeItem.workspace_id == workspace_id,
                    KnowledgeItem.superseded_by_id.is_(None),
                )
            ).all()
            for n in notes:
                _register_node("note", n.root_item_id, strict_workspace_node=True)

        if not entity_type_filter or "decision" in entity_type_filter:
            for d in session.exec(
                select(DecisionRecord).where(DecisionRecord.workspace_id == workspace_id)
            ).all():
                _register_node("decision", d.id, strict_workspace_node=True)

        if not entity_type_filter or "task" in entity_type_filter:
            for t in session.exec(select(Task).where(Task.workspace_id == workspace_id)).all():
                _register_node("task", t.id, strict_workspace_node=True)

        if not entity_type_filter or "project" in entity_type_filter:
            for p in session.exec(select(Project).where(Project.workspace_id == workspace_id)).all():
                _register_node("project", p.id, strict_workspace_node=True)

        # Collect edges from KnowledgeRelationship + reused tables
        raw_edges: list[tuple[str, uuid.UUID, str, uuid.UUID, str, str, uuid.UUID | None, datetime | None, str]] = []
        for rel in session.exec(
            select(KnowledgeRelationship).where(KnowledgeRelationship.workspace_id == workspace_id)
        ).all():
            raw_edges.append(
                (
                    rel.from_type,
                    rel.from_id,
                    rel.to_type,
                    rel.to_id,
                    rel.type,
                    rel.origin,
                    rel.created_by,
                    _norm_dt(rel.created_at),
                    str(rel.id),
                )
            )
        for f_type, f_id, t_type, t_id, r_type, origin, created_at, eid in _collect_reused_workspace_edges(
            session, workspace_id
        ):
            raw_edges.append((f_type, f_id, t_type, t_id, r_type, origin, None, created_at, eid))

        for f_type, f_id, t_type, t_id, r_type, origin, actor, created_at, eid in raw_edges:
            if edge_type_filter and r_type not in edge_type_filter:
                continue
            src_key = _register_node(f_type, f_id, strict_workspace_node=False)
            dst_key = _register_node(t_type, t_id, strict_workspace_node=False)
            if not src_key or not dst_key:
                continue
            dedup = (src_key, dst_key, r_type)
            if dedup in seen_edge_keys:
                continue
            seen_edge_keys.add(dedup)
            edges.append(
                GraphEdgeRead(
                    id=eid,
                    source=src_key,
                    target=dst_key,
                    type=r_type,
                    origin=origin,
                    created_by=actor,
                    created_at=created_at,
                )
            )

        all_nodes = list(nodes_by_key.values())
        truncated = len(all_nodes) > effective_limit
        capped_nodes = all_nodes[:effective_limit]
        allowed_keys = {n.key for n in capped_nodes}
        capped_edges = [e for e in edges if e.source in allowed_keys and e.target in allowed_keys]

        return GraphResponse(
            workspace_id=workspace_id,
            limit=effective_limit,
            total_nodes=len(capped_nodes),
            total_edges=len(capped_edges),
            truncated=truncated,
            nodes=capped_nodes,
            edges=capped_edges,
        )

    @staticmethod
    def get_impact(
        session: Session,
        workspace_id: uuid.UUID,
        entity_type: str,
        entity_id: uuid.UUID,
        current_user: User | None = None,
    ) -> ImpactAnalysisRead:
        ok, subj_title, _, _, _, canonical_id = _resolve_entity(
            session, workspace_id, entity_type, entity_id, current_user
        )
        if not ok:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"{entity_type} record not found in this workspace",
            )

        match_ids = (
            GraphService._entity_match_ids(session, workspace_id, entity_id)
            if entity_type in ("note", "version")
            else {entity_id, canonical_id}
        )

        # Combine KnowledgeRelationship + reused edges
        candidates: list[tuple[str, uuid.UUID, str, uuid.UUID, str, str]] = []
        for rel in session.exec(
            select(KnowledgeRelationship).where(KnowledgeRelationship.workspace_id == workspace_id)
        ).all():
            candidates.append(
                (rel.from_type, rel.from_id, rel.to_type, rel.to_id, rel.type, rel.origin)
            )
        for f_type, f_id, t_type, t_id, r_type, origin, _, _ in _collect_reused_workspace_edges(
            session, workspace_id
        ):
            candidates.append((f_type, f_id, t_type, t_id, r_type, origin))

        affected: list[ImpactedRecordRead] = []
        seen: set[tuple[str, str, str, str]] = set()

        for f_type, f_id, t_type, t_id, r_type, origin in candidates:
            if f_id in match_ids and t_id not in match_ids:
                direction = "outgoing"
                nb_type, nb_id = t_type, t_id
            elif t_id in match_ids and f_id not in match_ids:
                direction = "incoming"
                nb_type, nb_id = f_type, f_id
            else:
                continue

            nb_ok, nb_title, nb_status, _, _, nb_canon = _resolve_entity(
                session, workspace_id, nb_type, nb_id, current_user
            )
            dedup_key = (nb_type, str(nb_canon if nb_ok else nb_id), r_type, direction)
            if dedup_key in seen:
                continue
            seen.add(dedup_key)

            display_target = nb_title if nb_ok else "Restricted record"
            if direction == "outgoing":
                path = f"{subj_title} --[{r_type}]--> {display_target}"
            else:
                path = f"{display_target} --[{r_type}]--> {subj_title}"

            affected.append(
                ImpactedRecordRead(
                    entity_type="note" if nb_type == "knowledge_item" else nb_type,
                    entity_id=nb_canon if nb_ok else None,
                    title=display_target,
                    status=nb_status if nb_ok else None,
                    restricted=not nb_ok,
                    relationship_type=r_type,
                    direction=direction,
                    origin=origin,
                    relationship_path=path,
                )
            )

        return ImpactAnalysisRead(
            subject_type=entity_type,
            subject_id=canonical_id,
            subject_title=subj_title,
            total_affected=len(affected),
            affected=affected,
        )

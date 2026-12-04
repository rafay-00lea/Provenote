"""
notebook_service.py — M2 Notebooks & Hierarchical Page Tree (FR-017, FR-026).

Design:
  - Pages map 1:1 to KnowledgeItem lineages (`root_item_id`).
  - Placement/nesting/position/archive live in `notebook` and `page_node` tables.
  - Notes without a `page_node` row (legacy data) appear under a virtual "Unfiled" group
    and receive a `page_node` when moved or archived.
  - Same-workspace validation and cycle prevention enforced before every mutation.
"""
from datetime import datetime, timezone
import hashlib
import json
import uuid
from fastapi import HTTPException, status
from sqlmodel import Session, select
from app.models.knowledge import KnowledgeItem, NoteDraft
from app.models.notebook import Notebook, PageNode
from app.models.user import User
from app.schemas.knowledge import KnowledgeItemCreate, KnowledgeItemRead, KnowledgeItemUpdate
from app.schemas.notebook import (
    DraftRead,
    DraftUpsertRequest,
    NotebookCreate,
    NotebookRead,
    NotebookTreeGroupRead,
    NotebookUpdate,
    PageCreate,
    PageMoveRequest,
    PageRenameRequest,
    PageRestoreRequest,
    PageTreeItemRead,
    PageTreeResponse,
    PageVersionCreateRequest,
)
from app.services.audit_service import emit_audit_event
from app.services.template_service import get_template
from app.services.knowledge_service import (
    KnowledgeService,
    _deserialize_list,
    _item_to_read,
    _serialize_list,
)
from app.services.content_service import derive_text, validate_content_json
from app.services.contradiction_service import ContradictionService
from app.services.graph_service import GraphService
from app.services.knowledge_service import KnowledgeService, _deserialize_list, _item_to_read

MAX_TREE_CHILDREN = 200


class NotebookService:
    @staticmethod
    def create_notebook(
        session: Session,
        workspace_id: uuid.UUID,
        nb_in: NotebookCreate,
        current_user: User,
    ) -> NotebookRead:
        now = datetime.now(timezone.utc)
        nb = Notebook(
            workspace_id=workspace_id,
            name=nb_in.name,
            description=nb_in.description,
            position=nb_in.position,
            created_by=current_user.id,
            created_at=now,
            updated_at=now,
        )
        session.add(nb)
        session.flush()
        emit_audit_event(
            session=session,
            workspace_id=workspace_id,
            action="notebook_created",
            changed_by=current_user.id,
            target_type="notebook",
            target_id=nb.id,
            outcome="success",
            details={"status": "active"},
        )
        session.commit()
        session.refresh(nb)
        return NotebookRead.model_validate(nb)

    @staticmethod
    def list_notebooks(
        session: Session, workspace_id: uuid.UUID, *, include_archived: bool = False
    ) -> list[NotebookRead]:
        query = select(Notebook).where(Notebook.workspace_id == workspace_id)
        if not include_archived:
            query = query.where(Notebook.archived_at.is_(None))
        query = query.order_by(Notebook.position.asc(), Notebook.created_at.asc())
        return [NotebookRead.model_validate(n) for n in session.exec(query).all()]

    @staticmethod
    def _get_notebook(
        session: Session, workspace_id: uuid.UUID, notebook_id: uuid.UUID
    ) -> Notebook:
        nb = session.exec(
            select(Notebook).where(
                Notebook.id == notebook_id,
                Notebook.workspace_id == workspace_id,
            )
        ).first()
        if not nb:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Notebook not found in this workspace",
            )
        return nb

    @staticmethod
    def update_notebook(
        session: Session,
        workspace_id: uuid.UUID,
        notebook_id: uuid.UUID,
        nb_in: NotebookUpdate,
        current_user: User,
    ) -> NotebookRead:
        nb = NotebookService._get_notebook(session, workspace_id, notebook_id)
        changed: list[str] = []
        if nb_in.name is not None and nb_in.name != nb.name:
            nb.name = nb_in.name
            changed.append("name")
        if nb_in.description is not None and nb_in.description != nb.description:
            nb.description = nb_in.description
            changed.append("description")
        if nb_in.position is not None and nb_in.position != nb.position:
            nb.position = nb_in.position
            changed.append("position")
        if changed:
            nb.updated_at = datetime.now(timezone.utc)
            session.add(nb)
            emit_audit_event(
                session=session,
                workspace_id=workspace_id,
                action="notebook_updated",
                changed_by=current_user.id,
                target_type="notebook",
                target_id=nb.id,
                outcome="success",
                details={"updated_fields": changed},
            )
            session.commit()
            session.refresh(nb)
        return NotebookRead.model_validate(nb)

    @staticmethod
    def archive_notebook(
        session: Session,
        workspace_id: uuid.UUID,
        notebook_id: uuid.UUID,
        current_user: User,
    ) -> NotebookRead:
        nb = NotebookService._get_notebook(session, workspace_id, notebook_id)
        if nb.archived_at is not None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Notebook is already archived",
            )
        now = datetime.now(timezone.utc)
        nb.archived_at = now
        nb.updated_at = now
        session.add(nb)
        emit_audit_event(
            session=session,
            workspace_id=workspace_id,
            action="notebook_archived",
            changed_by=current_user.id,
            target_type="notebook",
            target_id=nb.id,
            outcome="success",
            details={"status": "archived"},
        )
        session.commit()
        session.refresh(nb)
        return NotebookRead.model_validate(nb)

    @staticmethod
    def _get_latest_by_root(
        session: Session, workspace_id: uuid.UUID, root_id: uuid.UUID
    ) -> KnowledgeItem:
        item = session.exec(
            select(KnowledgeItem)
            .where(
                KnowledgeItem.workspace_id == workspace_id,
                (KnowledgeItem.root_item_id == root_id) | (KnowledgeItem.id == root_id),
            )
            .order_by(KnowledgeItem.version_number.desc())
        ).first()
        if not item:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Page lineage not found in this workspace",
            )
        return item

    @staticmethod
    def create_page(
        session: Session,
        workspace_id: uuid.UUID,
        page_in: PageCreate,
        current_user: User,
    ) -> PageTreeItemRead:
        resolved_notebook_id = page_in.notebook_id
        if resolved_notebook_id is not None:
            nb = NotebookService._get_notebook(session, workspace_id, resolved_notebook_id)
            if nb.archived_at is not None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Cannot create a page inside an archived notebook",
                )

        if page_in.parent_root_id is not None:
            parent_latest = NotebookService._get_latest_by_root(
                session, workspace_id, page_in.parent_root_id
            )
            parent_node = session.exec(
                select(PageNode).where(
                    PageNode.workspace_id == workspace_id,
                    PageNode.root_item_id == parent_latest.root_item_id,
                )
            ).first()
            if parent_node and parent_node.archived_at is not None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Cannot nest a page under an archived parent page",
                )
            if resolved_notebook_id is None and parent_node is not None:
                resolved_notebook_id = parent_node.notebook_id
            parent_root_id = parent_latest.root_item_id
        else:
            parent_root_id = None

        content_json = None
        if page_in.template_key:
            tpl = get_template(page_in.template_key)
            if tpl is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Template '{page_in.template_key}' not found",
                )
            content_json = tpl["content_json"]

        body = page_in.content.strip() or page_in.title
        item = KnowledgeService.create_item(
            session,
            workspace_id,
            KnowledgeItemCreate(title=page_in.title, content=body, content_json=content_json),
            changed_by=current_user.id,
        )
        try:
            GraphService.sync_wiki_links_for_note(session, workspace_id, item, current_user.id)
        except Exception:
            pass

        now = datetime.now(timezone.utc)
        node = PageNode(
            workspace_id=workspace_id,
            root_item_id=item.root_item_id,
            notebook_id=resolved_notebook_id,
            parent_root_id=parent_root_id,
            position=0,
            created_at=now,
            updated_at=now,
        )
        session.add(node)
        emit_audit_event(
            session=session,
            workspace_id=workspace_id,
            action="page_created",
            changed_by=current_user.id,
            target_type="page",
            target_id=item.root_item_id,
            outcome="success",
            details={"version_number": item.version_number},
        )
        session.commit()
        session.refresh(node)

        return PageTreeItemRead(
            root_item_id=item.root_item_id,
            latest_item_id=item.id,
            title=item.title,
            version_number=item.version_number,
            notebook_id=node.notebook_id,
            parent_root_id=node.parent_root_id,
            position=node.position,
            archived_at=node.archived_at,
        )

    @staticmethod
    def move_page(
        session: Session,
        workspace_id: uuid.UUID,
        root_id: uuid.UUID,
        move_in: PageMoveRequest,
        current_user: User,
    ) -> PageTreeItemRead:
        latest = NotebookService._get_latest_by_root(session, workspace_id, root_id)
        canonical_root = latest.root_item_id

        if move_in.notebook_id is not None:
            nb = NotebookService._get_notebook(session, workspace_id, move_in.notebook_id)
            if nb.archived_at is not None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Cannot move a page into an archived notebook",
                )

        target_parent_root: uuid.UUID | None = None
        if move_in.parent_root_id is not None:
            parent_latest = NotebookService._get_latest_by_root(
                session, workspace_id, move_in.parent_root_id
            )
            target_parent_root = parent_latest.root_item_id
            if target_parent_root == canonical_root:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Cannot move a page into itself",
                )

            # Cycle check: walk ancestors of target_parent_root
            all_nodes = session.exec(
                select(PageNode).where(PageNode.workspace_id == workspace_id)
            ).all()
            parent_map = {n.root_item_id: n.parent_root_id for n in all_nodes}
            cursor: uuid.UUID | None = target_parent_root
            visited: set[uuid.UUID] = set()
            while cursor is not None and cursor not in visited:
                visited.add(cursor)
                if cursor == canonical_root:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Cannot move a page into one of its descendants",
                    )
                cursor = parent_map.get(cursor)

        node = session.exec(
            select(PageNode).where(
                PageNode.workspace_id == workspace_id,
                PageNode.root_item_id == canonical_root,
            )
        ).first()
        now = datetime.now(timezone.utc)
        if node is None:
            node = PageNode(
                workspace_id=workspace_id,
                root_item_id=canonical_root,
                notebook_id=move_in.notebook_id,
                parent_root_id=target_parent_root,
                position=move_in.position,
                created_at=now,
                updated_at=now,
            )
        else:
            node.notebook_id = move_in.notebook_id
            node.parent_root_id = target_parent_root
            node.position = move_in.position
            node.updated_at = now
        session.add(node)

        emit_audit_event(
            session=session,
            workspace_id=workspace_id,
            action="page_moved",
            changed_by=current_user.id,
            target_type="page",
            target_id=canonical_root,
            outcome="success",
            details={"status": "moved"},
        )
        session.commit()
        session.refresh(node)

        return PageTreeItemRead(
            root_item_id=canonical_root,
            latest_item_id=latest.id,
            title=latest.title,
            version_number=latest.version_number,
            notebook_id=node.notebook_id,
            parent_root_id=node.parent_root_id,
            position=node.position,
            archived_at=node.archived_at,
        )

    @staticmethod
    def rename_page(
        session: Session,
        workspace_id: uuid.UUID,
        root_id: uuid.UUID,
        rename_in: PageRenameRequest,
        current_user: User,
    ) -> PageTreeItemRead:
        latest = NotebookService._get_latest_by_root(session, workspace_id, root_id)
        canonical_root = latest.root_item_id

        if latest.title != rename_in.title:
            latest = KnowledgeService.update_item(
                session,
                workspace_id,
                latest.id,
                KnowledgeItemUpdate(
                    title=rename_in.title,
                    content=latest.content,
                    tags=_deserialize_list(latest.tags),
                    source_references=_deserialize_list(latest.source_references),
                    review_date=latest.review_date,
                    reason=f"Renamed page to '{rename_in.title}'",
                ),
                changed_by=current_user.id,
            )

        node = session.exec(
            select(PageNode).where(
                PageNode.workspace_id == workspace_id,
                PageNode.root_item_id == canonical_root,
            )
        ).first()
        return PageTreeItemRead(
            root_item_id=canonical_root,
            latest_item_id=latest.id,
            title=latest.title,
            version_number=latest.version_number,
            notebook_id=node.notebook_id if node else None,
            parent_root_id=node.parent_root_id if node else None,
            position=node.position if node else 0,
            archived_at=node.archived_at if node else None,
        )

    @staticmethod
    def archive_page(
        session: Session,
        workspace_id: uuid.UUID,
        root_id: uuid.UUID,
        current_user: User,
    ) -> PageTreeItemRead:
        latest = NotebookService._get_latest_by_root(session, workspace_id, root_id)
        canonical_root = latest.root_item_id
        node = session.exec(
            select(PageNode).where(
                PageNode.workspace_id == workspace_id,
                PageNode.root_item_id == canonical_root,
            )
        ).first()
        now = datetime.now(timezone.utc)
        if node is None:
            node = PageNode(
                workspace_id=workspace_id,
                root_item_id=canonical_root,
                notebook_id=None,
                parent_root_id=None,
                position=0,
                archived_at=now,
                created_at=now,
                updated_at=now,
            )
        else:
            if node.archived_at is not None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Page is already archived",
                )
            node.archived_at = now
            node.updated_at = now
        session.add(node)

        emit_audit_event(
            session=session,
            workspace_id=workspace_id,
            action="page_archived",
            changed_by=current_user.id,
            target_type="page",
            target_id=canonical_root,
            outcome="success",
            details={"status": "archived"},
        )
        session.commit()
        session.refresh(node)

        return PageTreeItemRead(
            root_item_id=canonical_root,
            latest_item_id=latest.id,
            title=latest.title,
            version_number=latest.version_number,
            notebook_id=node.notebook_id,
            parent_root_id=node.parent_root_id,
            position=node.position,
            archived_at=node.archived_at,
        )

    @staticmethod
    def restore_page(
        session: Session,
        workspace_id: uuid.UUID,
        root_id: uuid.UUID,
        current_user: User,
    ) -> PageTreeItemRead:
        latest = NotebookService._get_latest_by_root(session, workspace_id, root_id)
        canonical_root = latest.root_item_id
        node = session.exec(
            select(PageNode).where(
                PageNode.workspace_id == workspace_id,
                PageNode.root_item_id == canonical_root,
            )
        ).first()
        if not node or node.archived_at is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Page is not archived",
            )
        node.archived_at = None
        node.updated_at = datetime.now(timezone.utc)
        session.add(node)

        emit_audit_event(
            session=session,
            workspace_id=workspace_id,
            action="page_restored",
            changed_by=current_user.id,
            target_type="page",
            target_id=canonical_root,
            outcome="success",
            details={"status": "active"},
        )
        session.commit()
        session.refresh(node)

        return PageTreeItemRead(
            root_item_id=canonical_root,
            latest_item_id=latest.id,
            title=latest.title,
            version_number=latest.version_number,
            notebook_id=node.notebook_id,
            parent_root_id=node.parent_root_id,
            position=node.position,
            archived_at=node.archived_at,
        )

    @staticmethod
    def get_page_tree(
        session: Session,
        workspace_id: uuid.UUID,
        *,
        children_limit: int = MAX_TREE_CHILDREN,
        children_offset: int = 0,
        tag: str | None = None,
    ) -> PageTreeResponse:
        safe_limit = max(1, min(children_limit, MAX_TREE_CHILDREN))
        safe_offset = max(0, children_offset)

        notebooks = list(
            session.exec(
                select(Notebook)
                .where(
                    Notebook.workspace_id == workspace_id,
                    Notebook.archived_at.is_(None),
                )
                .order_by(Notebook.position.asc(), Notebook.created_at.asc())
            ).all()
        )
        active_nb_ids = {nb.id for nb in notebooks}

        latest_items = list(
            session.exec(
                select(KnowledgeItem).where(
                    KnowledgeItem.workspace_id == workspace_id,
                    KnowledgeItem.superseded_by_id.is_(None),
                    KnowledgeItem.is_archived == False,  # noqa: E712
                )
            ).all()
        )
        tag_filter = tag.strip().lower() if tag and tag.strip() else None
        if tag_filter:
            latest_items = [
                it
                for it in latest_items
                if any(t.lower() == tag_filter for t in _deserialize_list(it.tags))
            ]
        item_by_root = {it.root_item_id: it for it in latest_items}

        page_nodes = list(
            session.exec(
                select(PageNode)
                .where(PageNode.workspace_id == workspace_id)
                .order_by(PageNode.position.asc(), PageNode.created_at.asc())
            ).all()
        )
        node_by_root = {pn.root_item_id: pn for pn in page_nodes}

        # Build PageTreeItemRead for all non-archived placed pages
        tree_items: dict[uuid.UUID, PageTreeItemRead] = {}
        for root_id, pn in node_by_root.items():
            if pn.archived_at is not None:
                continue
            ki = item_by_root.get(root_id)
            if not ki:
                continue
            nb_id = pn.notebook_id if pn.notebook_id in active_nb_ids else None
            tree_items[root_id] = PageTreeItemRead(
                root_item_id=root_id,
                latest_item_id=ki.id,
                title=ki.title,
                version_number=ki.version_number,
                notebook_id=nb_id,
                parent_root_id=pn.parent_root_id,
                position=pn.position,
                archived_at=None,
                tags=_deserialize_list(ki.tags),
            )

        # Attach nested children to parents (paginated if > 200)
        root_pages_by_notebook: dict[uuid.UUID | None, list[PageTreeItemRead]] = {}
        children_bucket: dict[uuid.UUID, list[PageTreeItemRead]] = {}
        for item in tree_items.values():
            if item.parent_root_id and item.parent_root_id in tree_items:
                children_bucket.setdefault(item.parent_root_id, []).append(item)
            else:
                root_pages_by_notebook.setdefault(item.notebook_id, []).append(item)

        for parent_id, ch_list in children_bucket.items():
            parent_item = tree_items[parent_id]
            parent_item.children_total = len(ch_list)
            sliced = ch_list[safe_offset : safe_offset + safe_limit]
            parent_item.has_more_children = (safe_offset + safe_limit) < len(ch_list)
            parent_item.children = sliced

        # Legacy/unplaced notes with no PageNode go into virtual "Unfiled"
        unfiled_pages = list(root_pages_by_notebook.get(None, []))
        for root_id, ki in item_by_root.items():
            if root_id not in node_by_root:
                unfiled_pages.append(
                    PageTreeItemRead(
                        root_item_id=root_id,
                        latest_item_id=ki.id,
                        title=ki.title,
                        version_number=ki.version_number,
                        notebook_id=None,
                        parent_root_id=None,
                        position=0,
                        tags=_deserialize_list(ki.tags),
                    )
                )

        groups: list[NotebookTreeGroupRead] = []
        for nb in notebooks:
            nb_pages = root_pages_by_notebook.get(nb.id, [])
            groups.append(
                NotebookTreeGroupRead(
                    id=nb.id,
                    name=nb.name,
                    description=nb.description,
                    position=nb.position,
                    is_unfiled=False,
                    children_total=len(nb_pages),
                    has_more_children=(safe_offset + safe_limit) < len(nb_pages),
                    pages=nb_pages[safe_offset : safe_offset + safe_limit],
                )
            )

        if unfiled_pages:
            groups.append(
                NotebookTreeGroupRead(
                    id=None,
                    name="Unfiled",
                    description="Notes without an assigned notebook",
                    position=999999,
                    is_unfiled=True,
                    children_total=len(unfiled_pages),
                    has_more_children=(safe_offset + safe_limit) < len(unfiled_pages),
                    pages=unfiled_pages[safe_offset : safe_offset + safe_limit],
                )
            )

        return PageTreeResponse(
            workspace_id=workspace_id,
            children_limit=safe_limit,
            children_offset=safe_offset,
            notebooks=groups,
        )

    @staticmethod
    def upsert_draft(
        session: Session,
        workspace_id: uuid.UUID,
        root_id: uuid.UUID,
        draft_in: DraftUpsertRequest,
        current_user: User,
    ) -> DraftRead:
        latest = NotebookService._get_latest_by_root(session, workspace_id, root_id)
        canonical_root = latest.root_item_id
        validated = validate_content_json(draft_in.content_json)

        existing = session.exec(
            select(NoteDraft).where(
                NoteDraft.workspace_id == workspace_id,
                NoteDraft.root_item_id == canonical_root,
                NoteDraft.user_id == current_user.id,
            )
        ).first()
        now = datetime.now(timezone.utc)
        if existing:
            existing.content_json = validated
            existing.base_version_number = draft_in.base_version_number
            existing.updated_at = now
            session.add(existing)
            session.commit()
            session.refresh(existing)
            return DraftRead.model_validate(existing)

        draft = NoteDraft(
            workspace_id=workspace_id,
            root_item_id=canonical_root,
            user_id=current_user.id,
            content_json=validated,
            base_version_number=draft_in.base_version_number,
            updated_at=now,
        )
        session.add(draft)
        session.commit()
        session.refresh(draft)
        return DraftRead.model_validate(draft)

    @staticmethod
    def get_draft(
        session: Session,
        workspace_id: uuid.UUID,
        root_id: uuid.UUID,
        current_user: User,
    ) -> DraftRead:
        latest = NotebookService._get_latest_by_root(session, workspace_id, root_id)
        draft = session.exec(
            select(NoteDraft).where(
                NoteDraft.workspace_id == workspace_id,
                NoteDraft.root_item_id == latest.root_item_id,
                NoteDraft.user_id == current_user.id,
            )
        ).first()
        if not draft:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No draft found for this user and page",
            )
        return DraftRead.model_validate(draft)

    @staticmethod
    def _content_hash(title: str, derived_content: str, content_json: dict | None) -> str:
        payload = json.dumps(
            {
                "title": title,
                "content": derived_content,
                "content_json": content_json,
            },
            sort_keys=True,
            ensure_ascii=False,
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    @staticmethod
    def create_page_version(
        session: Session,
        workspace_id: uuid.UUID,
        root_id: uuid.UUID,
        req: PageVersionCreateRequest,
        current_user: User,
    ) -> KnowledgeItemRead:
        validated = validate_content_json(req.content_json)
        latest = NotebookService._get_latest_by_root(session, workspace_id, root_id)
        canonical_root = latest.root_item_id

        # Optimistic concurrency guard (FR-030, NFR-019)
        if req.base_version_number != latest.version_number:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "message": "Version conflict: page has been updated since you started editing",
                    "latest_version_number": latest.version_number,
                    "latest_version_id": str(latest.id),
                },
            )

        target_title = req.title if req.title is not None else latest.title
        derived = derive_text(validated) or target_title
        new_hash = NotebookService._content_hash(target_title, derived, validated)
        old_hash = NotebookService._content_hash(
            latest.title, latest.content, getattr(latest, "content_json", None)
        )

        # Delete caller's draft if present
        caller_draft = session.exec(
            select(NoteDraft).where(
                NoteDraft.workspace_id == workspace_id,
                NoteDraft.root_item_id == canonical_root,
                NoteDraft.user_id == current_user.id,
            )
        ).first()

        if new_hash == old_hash:
            if caller_draft is not None:
                session.delete(caller_draft)
                session.commit()
            return _item_to_read(latest)

        new_item = KnowledgeService.update_item(
            session,
            workspace_id,
            latest.id,
            KnowledgeItemUpdate(
                title=target_title,
                content=derived,
                content_json=validated,
                tags=_deserialize_list(latest.tags),
                source_references=_deserialize_list(latest.source_references),
                review_date=latest.review_date,
                reason=req.change_summary,
            ),
            changed_by=current_user.id,
        )
        if caller_draft is not None:
            session.delete(caller_draft)
            session.commit()

        try:
            GraphService.sync_wiki_links_for_note(session, workspace_id, new_item, current_user.id)
        except Exception:
            pass
        try:
            ContradictionService.scan_workspace(
                session, workspace_id, note_id=new_item.id, current_user=current_user
            )
        except Exception:
            pass

        return _item_to_read(new_item)

    @staticmethod
    def update_page_tags(
        session: Session,
        workspace_id: uuid.UUID,
        root_id: uuid.UUID,
        tags: list[str],
        current_user: User,
    ) -> KnowledgeItemRead:
        """Update tags on the latest version in-place without creating an empty version."""
        latest = NotebookService._get_latest_by_root(session, workspace_id, root_id)
        cleaned: list[str] = []
        seen: set[str] = set()
        for raw in tags:
            s = raw.strip()
            if s and s.lower() not in seen:
                seen.add(s.lower())
                cleaned.append(s)

        old_tags = _deserialize_list(latest.tags)
        if old_tags != cleaned:
            latest.tags = _serialize_list(cleaned)
            latest.updated_at = datetime.now(timezone.utc)
            session.add(latest)
            emit_audit_event(
                session=session,
                workspace_id=workspace_id,
                action="page_tags_updated",
                changed_by=current_user.id,
                target_type="page",
                target_id=latest.root_item_id,
                outcome="success",
                details={"updated_fields": ["tags"]},
            )
            session.commit()
            session.refresh(latest)

        return _item_to_read(latest)

    @staticmethod
    def restore_page_version(
        session: Session,
        workspace_id: uuid.UUID,
        root_id: uuid.UUID,
        req: PageRestoreRequest,
        current_user: User,
    ) -> KnowledgeItemRead:
        """Create a new immutable version from an older version_number without mutating history."""
        latest = NotebookService._get_latest_by_root(session, workspace_id, root_id)
        canonical_root = latest.root_item_id

        if req.base_version_number != latest.version_number:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "message": "Page has a newer version",
                    "latest_version_number": latest.version_number,
                    "latest_version_id": str(latest.id),
                },
            )

        target = session.exec(
            select(KnowledgeItem).where(
                KnowledgeItem.workspace_id == workspace_id,
                KnowledgeItem.root_item_id == canonical_root,
                KnowledgeItem.version_number == req.version_number,
            )
        ).first()
        if not target:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Version {req.version_number} not found",
            )

        new_item = KnowledgeService.update_item(
            session,
            workspace_id,
            latest.id,
            KnowledgeItemUpdate(
                title=target.title,
                content=target.content,
                content_json=target.content_json,
                tags=_deserialize_list(latest.tags),
                source_references=_deserialize_list(latest.source_references),
                review_date=latest.review_date,
                reason=f"Restored v{req.version_number}",
            ),
            changed_by=current_user.id,
        )

        caller_draft = session.exec(
            select(NoteDraft).where(
                NoteDraft.workspace_id == workspace_id,
                NoteDraft.root_item_id == canonical_root,
                NoteDraft.user_id == current_user.id,
            )
        ).first()
        if caller_draft is not None:
            session.delete(caller_draft)

        emit_audit_event(
            session=session,
            workspace_id=workspace_id,
            action="page_version_restored",
            changed_by=current_user.id,
            target_type="page",
            target_id=canonical_root,
            outcome="success",
            details={"version_number": new_item.version_number},
        )
        session.commit()
        session.refresh(new_item)
        return _item_to_read(new_item)

    @staticmethod
    def list_archived_pages(
        session: Session,
        workspace_id: uuid.UUID,
    ) -> list[PageTreeItemRead]:
        archived_nodes = list(
            session.exec(
                select(PageNode)
                .where(
                    PageNode.workspace_id == workspace_id,
                    PageNode.archived_at.is_not(None),
                )
                .order_by(PageNode.archived_at.desc())
            ).all()
        )
        if not archived_nodes:
            return []
        latest_items = list(
            session.exec(
                select(KnowledgeItem).where(
                    KnowledgeItem.workspace_id == workspace_id,
                    KnowledgeItem.superseded_by_id.is_(None),
                )
            ).all()
        )
        by_root = {it.root_item_id: it for it in latest_items}
        results: list[PageTreeItemRead] = []
        for pn in archived_nodes:
            ki = by_root.get(pn.root_item_id)
            if not ki:
                continue
            results.append(
                PageTreeItemRead(
                    root_item_id=pn.root_item_id,
                    latest_item_id=ki.id,
                    title=ki.title,
                    version_number=ki.version_number,
                    notebook_id=pn.notebook_id,
                    parent_root_id=pn.parent_root_id,
                    position=pn.position,
                    archived_at=pn.archived_at,
                    tags=_deserialize_list(ki.tags),
                )
            )
        return results

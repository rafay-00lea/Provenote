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
import uuid
from fastapi import HTTPException, status
from sqlmodel import Session, select
from app.models.knowledge import KnowledgeItem
from app.models.notebook import Notebook, PageNode
from app.models.user import User
from app.schemas.knowledge import KnowledgeItemCreate, KnowledgeItemUpdate
from app.schemas.notebook import (
    NotebookCreate,
    NotebookRead,
    NotebookTreeGroupRead,
    NotebookUpdate,
    PageCreate,
    PageMoveRequest,
    PageRenameRequest,
    PageTreeItemRead,
    PageTreeResponse,
)
from app.services.audit_service import emit_audit_event
from app.services.graph_service import GraphService
from app.services.knowledge_service import KnowledgeService, _deserialize_list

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

        body = page_in.content.strip() or page_in.title
        item = KnowledgeService.create_item(
            session,
            workspace_id,
            KnowledgeItemCreate(title=page_in.title, content=body),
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

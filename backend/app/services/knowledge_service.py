import difflib
import json
import uuid
from datetime import datetime, timezone
from fastapi import HTTPException, status
from sqlmodel import Session, select, or_
from app.models.knowledge import KnowledgeItem
from app.schemas.knowledge import (
    KnowledgeItemCreate,
    KnowledgeItemRead,
    KnowledgeItemUpdate,
    KnowledgeVersionDiffRead,
)
from app.services.audit_service import emit_audit_event
from app.services.content_service import derive_text, validate_content_json


def _serialize_list(values: list[str]) -> str:
    """Serialize a Python list to JSON string for DB storage."""
    return json.dumps(values) if values else ""


def _deserialize_list(raw: str) -> list[str]:
    """Deserialize a JSON string from DB back to a Python list."""
    if not raw:
        return []
    try:
        result = json.loads(raw)
        return result if isinstance(result, list) else []
    except (json.JSONDecodeError, TypeError):
        return []


def _normalize_dt(val: str | datetime | None) -> datetime | None:
    """Normalize string or naive/aware datetime to UTC-aware datetime."""
    if val is None:
        return None
    if isinstance(val, str):
        val = val.strip()
        if not val:
            return None
        if val.endswith("Z"):
            val = val[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(val)
        except ValueError:
            return None
    elif isinstance(val, datetime):
        dt = val
    else:
        return None

    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _item_to_read(item: KnowledgeItem) -> KnowledgeItemRead:
    """Convert a KnowledgeItem ORM object to a KnowledgeItemRead schema
    with proper deserialization of tags and source_references."""
    now = datetime.now(timezone.utc)
    is_stale = False
    stale_reason = None
    review_date = getattr(item, "review_date", None)
    if review_date is not None:
        norm_review_date = _normalize_dt(review_date)
        if norm_review_date and norm_review_date < now:
            is_stale = True
            stale_reason = f"Record review date ({norm_review_date.strftime('%Y-%m-%d')}) is overdue"

    data = {
        "id": item.id,
        "workspace_id": item.workspace_id,
        "title": item.title,
        "content": item.content,
        "content_json": getattr(item, "content_json", None),
        "root_item_id": item.root_item_id,
        "version_number": item.version_number,
        "superseded_by_id": item.superseded_by_id,
        "valid_from": item.valid_from,
        "valid_until": item.valid_until,
        "tags": _deserialize_list(item.tags),
        "source_references": _deserialize_list(item.source_references),
        "is_archived": item.is_archived,
        "review_date": review_date,
        "is_stale": is_stale,
        "stale_reason": stale_reason,
        "created_at": item.created_at,
        "updated_at": item.updated_at,
        "is_latest": item.superseded_by_id is None,
    }
    return KnowledgeItemRead(**data)


class KnowledgeService:
    @staticmethod
    def create_item(
        session: Session, workspace_id: uuid.UUID, item_in: KnowledgeItemCreate,
        changed_by: uuid.UUID | None = None,
    ) -> KnowledgeItem:
        now = datetime.now(timezone.utc)
        item_id = uuid.uuid4()
        resolved_json = (
            validate_content_json(item_in.content_json)
            if item_in.content_json is not None
            else None
        )
        resolved_content = (
            (derive_text(resolved_json) or item_in.title)
            if resolved_json is not None
            else item_in.content
        )

        item = KnowledgeItem(
            id=item_id,
            workspace_id=workspace_id,
            title=item_in.title,
            content=resolved_content,
            content_json=resolved_json,
            root_item_id=item_id,
            version_number=1,
            superseded_by_id=None,
            valid_from=now,
            valid_until=None,
            tags=_serialize_list(item_in.tags),
            source_references=_serialize_list(item_in.source_references),
            is_archived=False,
            review_date=_normalize_dt(item_in.review_date),
            created_at=now,
            updated_at=now,
        )
        session.add(item)
        session.flush()

        # Audit: knowledge item created (FR-117). Body text is NOT stored.
        if changed_by is not None:
            emit_audit_event(
                session=session,
                workspace_id=workspace_id,
                action="knowledge_created",
                changed_by=changed_by,
                target_type="knowledge",
                target_id=item.id,
                outcome="success",
                details={"version_number": item.version_number, "status": "active"},
            )

        session.commit()
        session.refresh(item)
        return item

    @staticmethod
    def get_item(
        session: Session, workspace_id: uuid.UUID, item_id: uuid.UUID
    ) -> KnowledgeItem:
        item = session.exec(
            select(KnowledgeItem).where(
                KnowledgeItem.id == item_id,
                KnowledgeItem.workspace_id == workspace_id,
            )
        ).first()

        if not item:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Knowledge item not found in this workspace",
            )
        return item

    @staticmethod
    def update_item(
        session: Session,
        workspace_id: uuid.UUID,
        item_id: uuid.UUID,
        update_in: KnowledgeItemUpdate,
        changed_by: uuid.UUID | None = None,
    ) -> KnowledgeItem:
        current_item = KnowledgeService.get_item(session, workspace_id, item_id)

        if current_item.superseded_by_id is not None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Version {current_item.version_number} is already superseded. You can only update the latest active version.",
            )

        now = datetime.now(timezone.utc)
        new_item_id = uuid.uuid4()
        new_version_number = current_item.version_number + 1
        resolved_json = (
            validate_content_json(update_in.content_json)
            if update_in.content_json is not None
            else None
        )
        resolved_content = (
            (derive_text(resolved_json) or update_in.title)
            if resolved_json is not None
            else update_in.content
        )

        new_item = KnowledgeItem(
            id=new_item_id,
            workspace_id=workspace_id,
            title=update_in.title,
            content=resolved_content,
            content_json=resolved_json,
            root_item_id=current_item.root_item_id,
            version_number=new_version_number,
            superseded_by_id=None,
            valid_from=now,
            valid_until=None,
            tags=_serialize_list(update_in.tags),
            source_references=_serialize_list(update_in.source_references),
            is_archived=current_item.is_archived,
            review_date=_normalize_dt(update_in.review_date) if update_in.review_date is not None else current_item.review_date,
            created_at=now,
            updated_at=now,
        )
        session.add(new_item)
        session.flush()

        # Mark previous version as superseded without modifying historical content
        current_item.superseded_by_id = new_item_id
        current_item.valid_until = now
        current_item.updated_at = now
        session.add(current_item)

        # Audit: knowledge item updated (FR-117). Body text is NOT stored.
        if changed_by is not None:
            audit_details: dict[str, str | int] = {"version_number": new_item.version_number}
            if update_in.reason and update_in.reason.strip():
                audit_details["reason"] = update_in.reason.strip()
            emit_audit_event(
                session=session,
                workspace_id=workspace_id,
                action="knowledge_updated",
                changed_by=changed_by,
                target_type="knowledge",
                target_id=new_item.id,
                outcome="success",
                details=audit_details,
            )

        session.commit()
        session.refresh(new_item)
        return new_item

    @staticmethod
    def get_history(
        session: Session,
        workspace_id: uuid.UUID,
        item_id: uuid.UUID,
        before: datetime | str | None = None,
        after: datetime | str | None = None,
        cutoff: datetime | str | None = None,
        as_of: datetime | str | None = None,
        timestamp: datetime | str | None = None,
        until: datetime | str | None = None,
        since: datetime | str | None = None,
    ) -> list[KnowledgeItem]:
        reference_item = KnowledgeService.get_item(session, workspace_id, item_id)

        query = select(KnowledgeItem).where(
            KnowledgeItem.workspace_id == workspace_id,
            KnowledgeItem.root_item_id == reference_item.root_item_id,
        )

        cutoff_dt = _normalize_dt(cutoff or as_of or timestamp or until)
        before_dt = _normalize_dt(before)
        since_dt = _normalize_dt(since)
        after_dt = _normalize_dt(after)

        if cutoff_dt is not None:
            query = query.where(KnowledgeItem.created_at <= cutoff_dt)
        elif before_dt is not None:
            query = query.where(KnowledgeItem.created_at < before_dt)

        if since_dt is not None:
            query = query.where(KnowledgeItem.created_at >= since_dt)
        elif after_dt is not None:
            # Check if after_dt acts as a lower bound filter (records created >= after_dt)
            items_after = session.exec(
                query.where(KnowledgeItem.created_at >= after_dt).order_by(KnowledgeItem.version_number.asc())
            ).all()
            if items_after:
                return list(items_after)
            # If no items match created_at >= after_dt, it was passed as a point-in-time cutoff (i.e. cutoff after V2)
            query = query.where(KnowledgeItem.created_at <= after_dt)

        query = query.order_by(KnowledgeItem.version_number.asc())
        return list(session.exec(query).all())

    @staticmethod
    def get_latest_version(
        session: Session,
        workspace_id: uuid.UUID,
        item_id: uuid.UUID,
        cutoff: datetime | str | None = None,
        as_of: datetime | str | None = None,
        timestamp: datetime | str | None = None,
        before: datetime | str | None = None,
        after: datetime | str | None = None,
    ) -> KnowledgeItem:
        reference_item = KnowledgeService.get_item(session, workspace_id, item_id)

        cutoff_dt = _normalize_dt(cutoff or as_of or timestamp)
        before_dt = _normalize_dt(before)
        after_dt = _normalize_dt(after)

        if cutoff_dt is not None or before_dt is not None or after_dt is not None:
            query = select(KnowledgeItem).where(
                KnowledgeItem.workspace_id == workspace_id,
                KnowledgeItem.root_item_id == reference_item.root_item_id,
            )
            if cutoff_dt is not None:
                query = query.where(KnowledgeItem.created_at <= cutoff_dt)
            elif before_dt is not None:
                query = query.where(KnowledgeItem.created_at < before_dt)
            elif after_dt is not None:
                match_after = session.exec(
                    query.where(KnowledgeItem.created_at >= after_dt).order_by(KnowledgeItem.version_number.desc())
                ).first()
                if match_after:
                    return match_after
                query = query.where(KnowledgeItem.created_at <= after_dt)

            query = query.order_by(KnowledgeItem.version_number.desc())
            latest_match = session.exec(query).first()
            if latest_match:
                return latest_match
            if cutoff_dt is not None or before_dt is not None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="No version recorded before this time",
                )

        latest = session.exec(
            select(KnowledgeItem)
            .where(
                KnowledgeItem.workspace_id == workspace_id,
                KnowledgeItem.root_item_id == reference_item.root_item_id,
                KnowledgeItem.superseded_by_id.is_(None),
            )
        ).first()

        if not latest:
            latest = session.exec(
                select(KnowledgeItem)
                .where(
                    KnowledgeItem.workspace_id == workspace_id,
                    KnowledgeItem.root_item_id == reference_item.root_item_id,
                )
                .order_by(KnowledgeItem.version_number.desc())
            ).first()

        return latest or reference_item

    @staticmethod
    def compare_versions(
        session: Session,
        workspace_id: uuid.UUID,
        v1_id: uuid.UUID,
        v2_id: uuid.UUID,
    ) -> KnowledgeVersionDiffRead:
        item_1 = KnowledgeService.get_item(session, workspace_id, v1_id)
        item_2 = KnowledgeService.get_item(session, workspace_id, v2_id)

        title_changed = item_1.title != item_2.title
        title_diff = (
            f"- {item_1.title}\n+ {item_2.title}" if title_changed else ""
        )

        content_changed = item_1.content != item_2.content
        diff_lines = list(
            difflib.unified_diff(
                item_1.content.splitlines(),
                item_2.content.splitlines(),
                fromfile=f"version_{item_1.version_number}",
                tofile=f"version_{item_2.version_number}",
                lineterm="",
            )
        )
        content_diff = "\n".join(diff_lines)
        lines_added = sum(
            1
            for line in diff_lines
            if line.startswith("+") and not line.startswith("+++")
        )
        lines_removed = sum(
            1
            for line in diff_lines
            if line.startswith("-") and not line.startswith("---")
        )

        read_1 = _item_to_read(item_1)
        read_2 = _item_to_read(item_2)

        return KnowledgeVersionDiffRead(
            version_1=read_1,
            version_2=read_2,
            title_changed=title_changed,
            title_diff=title_diff,
            content_changed=content_changed,
            content_diff=content_diff,
            lines_added=lines_added,
            lines_removed=lines_removed,
        )

    @staticmethod
    def list_items(
        session: Session,
        workspace_id: uuid.UUID,
        latest_only: bool = True,
        search: str | None = None,
        tag: str | None = None,
        include_archived: bool = False,
    ) -> list[KnowledgeItem]:
        query = select(KnowledgeItem).where(KnowledgeItem.workspace_id == workspace_id)
        if latest_only:
            query = query.where(KnowledgeItem.superseded_by_id.is_(None))
        if not include_archived:
            query = query.where(KnowledgeItem.is_archived == False)  # noqa: E712
        if search:
            pattern = f"%{search}%"
            query = query.where(
                or_(
                    KnowledgeItem.title.ilike(pattern),
                    KnowledgeItem.content.ilike(pattern),
                )
            )
        if tag:
            # Tags are stored as JSON arrays; use a LIKE match against the serialized string
            query = query.where(KnowledgeItem.tags.ilike(f'%"{tag}"%'))
        query = query.order_by(KnowledgeItem.updated_at.desc())
        return list(session.exec(query).all())

    @staticmethod
    def archive_item(
        session: Session,
        workspace_id: uuid.UUID,
        item_id: uuid.UUID,
        changed_by: uuid.UUID | None = None,
    ) -> KnowledgeItem:
        """Archive the latest version of a knowledge item lineage.
        This is a metadata operation — it does NOT create a new version."""
        item = KnowledgeService.get_item(session, workspace_id, item_id)
        # Resolve to the latest version in the lineage
        latest = KnowledgeService.get_latest_version(session, workspace_id, item_id)
        if latest.is_archived:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Knowledge item is already archived",
            )
        latest.is_archived = True
        latest.updated_at = datetime.now(timezone.utc)
        session.add(latest)

        # Audit: knowledge item archived (FR-117). Body text is NOT stored.
        if changed_by is not None:
            emit_audit_event(
                session=session,
                workspace_id=workspace_id,
                action="knowledge_archived",
                changed_by=changed_by,
                target_type="knowledge",
                target_id=latest.id,
                outcome="success",
                details={"version_number": latest.version_number, "status": "archived"},
            )

        session.commit()
        session.refresh(latest)
        return latest

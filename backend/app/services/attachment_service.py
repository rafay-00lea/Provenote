import re
import uuid
from pathlib import Path
from fastapi import HTTPException, UploadFile, status
from sqlmodel import Session, select

from app.models.knowledge import KnowledgeItem
from app.models.notebook import Attachment
from app.models.user import User
from app.services.audit_service import emit_audit_event
from app.services.storage_service import get_storage

MAX_ATTACHMENT_BYTES = 5 * 1024 * 1024  # 5 MB

ALLOWED_EXTENSION_MIMES: dict[str, set[str]] = {
    ".png": {"image/png"},
    ".jpg": {"image/jpeg", "image/jpg"},
    ".jpeg": {"image/jpeg", "image/jpg"},
    ".pdf": {"application/pdf"},
    ".txt": {"text/plain"},
    ".docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/zip",
    },
}


def sanitize_filename(raw_name: str | None) -> str:
    base = (raw_name or "").replace("\\", "/").split("/")[-1].strip()
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", base).lstrip(".")
    return cleaned[:200] or "attachment"


def _resolve_canonical_root(session: Session, workspace_id: uuid.UUID, root_id: uuid.UUID) -> uuid.UUID:
    item = session.exec(
        select(KnowledgeItem)
        .where(
            KnowledgeItem.workspace_id == workspace_id,
            (KnowledgeItem.root_item_id == root_id) | (KnowledgeItem.id == root_id),
        )
        .order_by(KnowledgeItem.version_number.desc(), KnowledgeItem.created_at.desc())
    ).first()
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Page not found")
    return item.root_item_id or item.id


class AttachmentService:
    @staticmethod
    async def upload_attachment(
        session: Session,
        workspace_id: uuid.UUID,
        root_id: uuid.UUID,
        file: UploadFile,
        current_user: User,
    ) -> Attachment:
        canonical_root = _resolve_canonical_root(session, workspace_id, root_id)
        safe_name = sanitize_filename(file.filename)
        ext = Path(safe_name).suffix.lower()
        if ext not in ALLOWED_EXTENSION_MIMES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unsupported file extension. Allowed: png, jpg, jpeg, pdf, txt, docx",
            )

        declared_mime = (file.content_type or "").split(";")[0].strip().lower()
        if declared_mime not in ALLOWED_EXTENSION_MIMES[ext]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"MIME type '{declared_mime or 'unknown'}' does not match extension '{ext}'",
            )

        data = await file.read(MAX_ATTACHMENT_BYTES + 1)
        if len(data) > MAX_ATTACHMENT_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail="Attachment exceeds 5 MB limit",
            )
        if len(data) == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Empty attachment is not allowed",
            )

        storage_key = f"{workspace_id}/{canonical_root}/{uuid.uuid4().hex}{ext}"
        storage = get_storage()
        storage.save(storage_key, data)

        att = Attachment(
            workspace_id=workspace_id,
            root_item_id=canonical_root,
            filename=safe_name,
            mime=declared_mime,
            size=len(data),
            storage_key=storage_key,
            uploaded_by=current_user.id,
        )
        session.add(att)
        session.flush()
        emit_audit_event(
            session=session,
            workspace_id=workspace_id,
            action="attachment_uploaded",
            changed_by=current_user.id,
            target_type="attachment",
            target_id=att.id,
            outcome="success",
            details={"status": "uploaded"},
        )
        session.commit()
        session.refresh(att)
        return att

    @staticmethod
    def list_attachments(
        session: Session,
        workspace_id: uuid.UUID,
        root_id: uuid.UUID,
    ) -> list[Attachment]:
        canonical_root = _resolve_canonical_root(session, workspace_id, root_id)
        return list(
            session.exec(
                select(Attachment)
                .where(
                    Attachment.workspace_id == workspace_id,
                    Attachment.root_item_id == canonical_root,
                )
                .order_by(Attachment.created_at.desc())
            ).all()
        )

    @staticmethod
    def get_attachment_for_download(
        session: Session,
        workspace_id: uuid.UUID,
        root_id: uuid.UUID,
        attachment_id: uuid.UUID,
    ) -> tuple[Attachment, bytes]:
        canonical_root = _resolve_canonical_root(session, workspace_id, root_id)
        att = session.exec(
            select(Attachment).where(
                Attachment.id == attachment_id,
                Attachment.workspace_id == workspace_id,
                Attachment.root_item_id == canonical_root,
            )
        ).first()
        if not att:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attachment not found")
        storage = get_storage()
        try:
            data = storage.read(att.storage_key)
        except FileNotFoundError:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attachment file missing")
        return att, data

    @staticmethod
    def delete_attachment(
        session: Session,
        workspace_id: uuid.UUID,
        root_id: uuid.UUID,
        attachment_id: uuid.UUID,
        current_user: User,
    ) -> None:
        canonical_root = _resolve_canonical_root(session, workspace_id, root_id)
        att = session.exec(
            select(Attachment).where(
                Attachment.id == attachment_id,
                Attachment.workspace_id == workspace_id,
                Attachment.root_item_id == canonical_root,
            )
        ).first()
        if not att:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attachment not found")

        storage = get_storage()
        storage.delete(att.storage_key)
        emit_audit_event(
            session=session,
            workspace_id=workspace_id,
            action="attachment_deleted",
            changed_by=current_user.id,
            target_type="attachment",
            target_id=att.id,
            outcome="success",
            details={"status": "deleted"},
        )
        session.delete(att)
        session.commit()

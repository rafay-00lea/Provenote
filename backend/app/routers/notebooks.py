import uuid
from typing import Annotated
from fastapi import APIRouter, Depends, File, Query, Response, UploadFile, status
from sqlmodel import Session
from app.core.db import get_session
from app.core.deps import get_current_user, require_workspace_access
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember, WorkspaceRole
from app.schemas.knowledge import KnowledgeItemRead
from app.schemas.notebook import (
    AttachmentRead,
    DraftRead,
    DraftUpsertRequest,
    NotebookCreate,
    NotebookRead,
    NotebookUpdate,
    PageCreate,
    PageMoveRequest,
    PageRenameRequest,
    PageRestoreRequest,
    PageTagsUpdateRequest,
    PageTreeItemRead,
    PageTreeResponse,
    PageVersionCreateRequest,
    TemplateRead,
)
from app.services.attachment_service import AttachmentService
from app.services.notebook_service import MAX_TREE_CHILDREN, NotebookService
from app.services.template_service import list_templates

router = APIRouter(
    prefix="/workspaces/{workspace_id}",
    tags=["Notebooks & Page Tree"],
)


@router.post("/notebooks", response_model=NotebookRead, status_code=status.HTTP_201_CREATED)
def create_notebook(
    workspace_id: uuid.UUID,
    nb_in: NotebookCreate,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.EDITOR)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> NotebookRead:
    return NotebookService.create_notebook(session, workspace_id, nb_in, current_user)


@router.get("/notebooks", response_model=list[NotebookRead])
def list_notebooks(
    workspace_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.VIEWER)),
    ],
    session: Annotated[Session, Depends(get_session)],
    include_archived: bool = Query(default=False),
) -> list[NotebookRead]:
    return NotebookService.list_notebooks(
        session, workspace_id, include_archived=include_archived
    )


@router.patch("/notebooks/{notebook_id}", response_model=NotebookRead)
def update_notebook(
    workspace_id: uuid.UUID,
    notebook_id: uuid.UUID,
    nb_in: NotebookUpdate,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.EDITOR)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> NotebookRead:
    return NotebookService.update_notebook(session, workspace_id, notebook_id, nb_in, current_user)


@router.post("/notebooks/{notebook_id}/archive", response_model=NotebookRead)
def archive_notebook(
    workspace_id: uuid.UUID,
    notebook_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.EDITOR)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> NotebookRead:
    return NotebookService.archive_notebook(session, workspace_id, notebook_id, current_user)


@router.get("/page-tree", response_model=PageTreeResponse)
def get_page_tree(
    workspace_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.VIEWER)),
    ],
    session: Annotated[Session, Depends(get_session)],
    children_limit: int = Query(default=MAX_TREE_CHILDREN, ge=1, le=MAX_TREE_CHILDREN),
    children_offset: int = Query(default=0, ge=0),
    tag: str | None = Query(default=None),
) -> PageTreeResponse:
    return NotebookService.get_page_tree(
        session,
        workspace_id,
        children_limit=children_limit,
        children_offset=children_offset,
        tag=tag,
    )


@router.get("/templates", response_model=list[TemplateRead])
def get_page_templates(
    workspace_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.VIEWER)),
    ],
) -> list[TemplateRead]:
    return [TemplateRead(**tpl) for tpl in list_templates()]


@router.post("/pages", response_model=PageTreeItemRead, status_code=status.HTTP_201_CREATED)
def create_page(
    workspace_id: uuid.UUID,
    page_in: PageCreate,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.EDITOR)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> PageTreeItemRead:
    return NotebookService.create_page(session, workspace_id, page_in, current_user)


@router.patch("/pages/{root_id}/move", response_model=PageTreeItemRead)
def move_page(
    workspace_id: uuid.UUID,
    root_id: uuid.UUID,
    move_in: PageMoveRequest,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.EDITOR)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> PageTreeItemRead:
    return NotebookService.move_page(session, workspace_id, root_id, move_in, current_user)


@router.patch("/pages/{root_id}/rename", response_model=PageTreeItemRead)
def rename_page(
    workspace_id: uuid.UUID,
    root_id: uuid.UUID,
    rename_in: PageRenameRequest,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.EDITOR)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> PageTreeItemRead:
    return NotebookService.rename_page(session, workspace_id, root_id, rename_in, current_user)


@router.post("/pages/{root_id}/archive", response_model=PageTreeItemRead)
def archive_page(
    workspace_id: uuid.UUID,
    root_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.EDITOR)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> PageTreeItemRead:
    return NotebookService.archive_page(session, workspace_id, root_id, current_user)


@router.post("/pages/{root_id}/restore-page", response_model=PageTreeItemRead)
def restore_page(
    workspace_id: uuid.UUID,
    root_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.EDITOR)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> PageTreeItemRead:
    return NotebookService.restore_page(session, workspace_id, root_id, current_user)


@router.put("/pages/{root_id}/draft", response_model=DraftRead)
def upsert_page_draft(
    workspace_id: uuid.UUID,
    root_id: uuid.UUID,
    draft_in: DraftUpsertRequest,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.EDITOR)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> DraftRead:
    """Save/overwrite caller's working draft without creating a version or audit spam (FR-016)."""
    return NotebookService.upsert_draft(session, workspace_id, root_id, draft_in, current_user)


@router.get("/pages/{root_id}/draft", response_model=DraftRead)
def get_page_draft(
    workspace_id: uuid.UUID,
    root_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.VIEWER)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> DraftRead:
    """Return the caller's own working draft for this page (FR-016)."""
    return NotebookService.get_draft(session, workspace_id, root_id, current_user)


@router.post("/pages/{root_id}/versions", response_model=KnowledgeItemRead)
def create_page_version(
    workspace_id: uuid.UUID,
    root_id: uuid.UUID,
    req: PageVersionCreateRequest,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.EDITOR)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> KnowledgeItemRead:
    """Create a new immutable version with optimistic concurrency & change-hash check (FR-030, FR-031)."""
    return NotebookService.create_page_version(session, workspace_id, root_id, req, current_user)


@router.patch("/pages/{root_id}/tags", response_model=KnowledgeItemRead)
def update_page_tags(
    workspace_id: uuid.UUID,
    root_id: uuid.UUID,
    req: PageTagsUpdateRequest,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.EDITOR)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> KnowledgeItemRead:
    return NotebookService.update_page_tags(session, workspace_id, root_id, req.tags, current_user)


@router.post(
    "/pages/{root_id}/attachments",
    response_model=AttachmentRead,
    status_code=status.HTTP_201_CREATED,
)
async def upload_page_attachment(
    workspace_id: uuid.UUID,
    root_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.EDITOR)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
    file: UploadFile = File(...),
) -> AttachmentRead:
    return await AttachmentService.upload_attachment(
        session, workspace_id, root_id, file, current_user
    )


@router.get("/pages/{root_id}/attachments", response_model=list[AttachmentRead])
def list_page_attachments(
    workspace_id: uuid.UUID,
    root_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.VIEWER)),
    ],
    session: Annotated[Session, Depends(get_session)],
) -> list[AttachmentRead]:
    return AttachmentService.list_attachments(session, workspace_id, root_id)


@router.get("/pages/{root_id}/attachments/{attachment_id}/download")
def download_page_attachment(
    workspace_id: uuid.UUID,
    root_id: uuid.UUID,
    attachment_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.VIEWER)),
    ],
    session: Annotated[Session, Depends(get_session)],
) -> Response:
    att, data = AttachmentService.get_attachment_for_download(
        session, workspace_id, root_id, attachment_id
    )
    return Response(
        content=data,
        media_type=att.mime,
        headers={
            "Content-Disposition": f'attachment; filename="{att.filename}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/pages/archived", response_model=list[PageTreeItemRead])
def list_archived_pages(
    workspace_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.VIEWER)),
    ],
    session: Annotated[Session, Depends(get_session)],
) -> list[PageTreeItemRead]:
    return NotebookService.list_archived_pages(session, workspace_id)


@router.post("/pages/{root_id}/restore", response_model=KnowledgeItemRead)
def restore_page_version(
    workspace_id: uuid.UUID,
    root_id: uuid.UUID,
    req: PageRestoreRequest,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.EDITOR)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> KnowledgeItemRead:
    return NotebookService.restore_page_version(session, workspace_id, root_id, req, current_user)


@router.delete(
    "/pages/{root_id}/attachments/{attachment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_page_attachment(
    workspace_id: uuid.UUID,
    root_id: uuid.UUID,
    attachment_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.EDITOR)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> Response:
    AttachmentService.delete_attachment(
        session, workspace_id, root_id, attachment_id, current_user
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)

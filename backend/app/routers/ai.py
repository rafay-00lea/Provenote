import uuid
from typing import Annotated
from fastapi import APIRouter, Depends, Query, status
from sqlmodel import Session
from app.core.db import get_session
from app.core.deps import get_current_user, require_workspace_access
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember, WorkspaceRole
from app.schemas.ai import (
    AIAnswerResponse,
    AIFeedbackCreate,
    AIFeedbackRead,
    AIInteractionRead,
    AIQuestionRequest,
    AISummarizeRequest,
    AISummarizeResponse,
)
from app.services.ai_service import AIService

router = APIRouter(
    prefix="/workspaces/{workspace_id}",
    tags=["AI Question Answering"],
)


@router.post("/ai/query", response_model=AIAnswerResponse, status_code=status.HTTP_200_OK)
@router.post("/ai/ask", response_model=AIAnswerResponse, status_code=status.HTTP_200_OK)
@router.post("/ask", response_model=AIAnswerResponse, status_code=status.HTTP_200_OK)
def ask_question(
    workspace_id: uuid.UUID,
    request: AIQuestionRequest,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.VIEWER)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> AIAnswerResponse:
    """
    Ask an evidence-based question against the workspace's temporal knowledge base.
    Requires VIEWER, EDITOR, or OWNER access to the workspace.
    """
    return AIService.answer_question(
        session,
        workspace_id,
        request.question,
        current_user=current_user,
        scope_type=request.scope_type,
        scope_id=request.scope_id,
        scope_tag=request.scope_tag,
        as_of=request.as_of,
    )


@router.post("/ai/summarize", response_model=AISummarizeResponse, status_code=status.HTTP_200_OK)
def summarize_scope(
    workspace_id: uuid.UUID,
    request: AISummarizeRequest,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.VIEWER)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> AISummarizeResponse:
    """Summarize a note, tag/notebook set, decision, or workspace with AI-generated label & validated citations (FR-069)."""
    return AIService.summarize_scope(
        session,
        workspace_id,
        current_user=current_user,
        scope_type=request.scope_type,
        scope_id=request.scope_id,
        scope_tag=request.scope_tag,
        as_of=request.as_of,
    )


@router.post(
    "/ai/interactions/{interaction_id}/feedback",
    response_model=AIFeedbackRead,
    status_code=status.HTTP_201_CREATED,
)
def submit_ai_feedback(
    workspace_id: uuid.UUID,
    interaction_id: uuid.UUID,
    feedback_in: AIFeedbackCreate,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.VIEWER)),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> AIFeedbackRead:
    """Rate an AI answer or report an unsupported claim (FR-075)."""
    return AIService.submit_feedback(
        session, workspace_id, interaction_id, feedback_in, current_user
    )


@router.get("/ai/interactions", response_model=list[AIInteractionRead])
def list_ai_interactions(
    workspace_id: uuid.UUID,
    auth_context: Annotated[
        tuple[Workspace, WorkspaceMember],
        Depends(require_workspace_access(WorkspaceRole.VIEWER)),
    ],
    session: Annotated[Session, Depends(get_session)],
    limit: int = Query(default=50, ge=1, le=100),
) -> list[AIInteractionRead]:
    """List AI interaction audit logs (model_id, prompt_version, sources, outcome, latency) (FR-076)."""
    return AIService.list_interactions(session, workspace_id, limit=limit)

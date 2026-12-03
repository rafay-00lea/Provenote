import uuid
from typing import Annotated
from fastapi import APIRouter, Depends, status
from sqlmodel import Session
from app.core.db import get_session
from app.core.deps import require_workspace_access
from app.models.workspace import Workspace, WorkspaceMember, WorkspaceRole
from app.schemas.ai import AIAnswerResponse, AIQuestionRequest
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
    session: Annotated[Session, Depends(get_session)],
) -> AIAnswerResponse:
    """
    Ask an evidence-based question against the workspace's temporal knowledge base.
    Requires VIEWER, EDITOR, or OWNER access to the workspace.
    """
    return AIService.answer_question(session, workspace_id, request.question)

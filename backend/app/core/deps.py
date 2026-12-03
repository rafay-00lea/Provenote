import logging
import uuid
from typing import Annotated, Callable
from fastapi import Depends, HTTPException, Path, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlmodel import Session, select
from app.core.db import get_session
from app.core.security import decode_access_token
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember, WorkspaceRole
from app.services.audit_service import emit_isolated_audit_event

# Security logger
logger = logging.getLogger("security")

# Security scheme
security = HTTPBearer(auto_error=False)

# Role level map for hierarchical RBAC
ROLE_HIERARCHY: dict[str, int] = {
    WorkspaceRole.VIEWER.value: 10,
    WorkspaceRole.EDITOR.value: 20,
    WorkspaceRole.OWNER.value: 30,
}

def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(security)],
    session: Annotated[Session, Depends(get_session)],
) -> User:
    if not credentials:
        logger.warning("Authentication failed: credentials not provided")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    token = credentials.credentials
    payload = decode_access_token(token)
    if not payload:
        logger.warning("Authentication failed: invalid or expired token")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    user_id_str = payload.get("sub")
    if not user_id_str:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token payload missing user identifier",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    try:
        user_uuid = uuid.UUID(user_id_str)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Malformed user identifier in token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    user = session.get(User, user_uuid)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User associated with token does not exist",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    if not user.is_active:
        emit_isolated_audit_event(
            session=session,
            workspace_id=None,
            action="access_denied",
            changed_by=user.id,
            target_type="auth",
            target_id=user.id,
            outcome="denied",
            details={"reason": "account_inactive"},
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive",
        )
    
    return user

def require_workspace_access(
    required_role: WorkspaceRole = WorkspaceRole.VIEWER
) -> Callable:
    """
    Dependency factory to enforce workspace membership and RBAC permissions.
    Extracts workspace_id from path parameters.
    """
    def workspace_validator(
        workspace_id: Annotated[uuid.UUID, Path(...)],
        current_user: Annotated[User, Depends(get_current_user)],
        session: Annotated[Session, Depends(get_session)],
    ) -> tuple[Workspace, WorkspaceMember]:
        # Fetch workspace
        workspace = session.get(Workspace, workspace_id)
        if not workspace:
            emit_isolated_audit_event(
                session=session,
                workspace_id=None,
                action="access_denied",
                changed_by=current_user.id,
                target_type="workspace",
                target_id=workspace_id,
                outcome="denied",
                details={"reason": "workspace_not_found", "required_role": required_role.value},
            )
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Workspace not found",
            )
        
        # Check membership
        statement = select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == current_user.id,
        )
        membership = session.exec(statement).first()
        
        # If superuser or workspace owner, grant owner permission
        if current_user.is_superuser:
            role_value = WorkspaceRole.OWNER.value
        elif membership:
            role_value = membership.role
        elif workspace.owner_id == current_user.id:
            role_value = WorkspaceRole.OWNER.value
        else:
            logger.warning(
                f"Unauthorized workspace access: user '{current_user.id}' attempted to access workspace '{workspace_id}' without membership"
            )
            emit_isolated_audit_event(
                session=session,
                workspace_id=workspace_id,
                action="access_denied",
                changed_by=current_user.id,
                target_type="workspace",
                target_id=workspace_id,
                outcome="denied",
                details={"reason": "not_a_member", "required_role": required_role.value},
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have access to this workspace",
            )
        
        user_level = ROLE_HIERARCHY.get(role_value, 0)
        required_level = ROLE_HIERARCHY.get(required_role.value, 10)
        
        if user_level < required_level:
            logger.warning(
                f"Unauthorized action: user '{current_user.id}' has role '{role_value}' but required '{required_role.value}' for workspace '{workspace_id}'"
            )
            emit_isolated_audit_event(
                session=session,
                workspace_id=workspace_id,
                action="access_denied",
                changed_by=current_user.id,
                target_type="workspace",
                target_id=workspace_id,
                outcome="denied",
                details={
                    "reason": "insufficient_role",
                    "role": role_value,
                    "required_role": required_role.value,
                },
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient workspace permissions. Required: {required_role.value}, Actual: {role_value}",
            )
        
        # Return workspace and membership (or synthesized member for owner if needed)
        return (workspace, membership)
    
    return workspace_validator

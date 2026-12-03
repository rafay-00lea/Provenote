import logging
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session
from app.core.db import get_session
from app.core.deps import get_current_user
from app.core.security import create_access_token
from app.models.user import User
from app.schemas.auth import Token
from app.schemas.user import UserCreate, UserLogin, UserRead
from app.services.auth_service import AuthService
from app.services.audit_service import emit_audit_event, emit_isolated_audit_event

logger = logging.getLogger("security")

router = APIRouter(prefix="/auth", tags=["Authentication"])

@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def register(
    user_in: UserCreate,
    session: Annotated[Session, Depends(get_session)],
) -> User:
    """Register a new user account with default personal workspace."""
    return AuthService.register_user(session, user_in)

@router.post("/login", response_model=Token)
def login(
    user_in: UserLogin,
    session: Annotated[Session, Depends(get_session)],
) -> Token:
    """Authenticate with email and password to receive a JWT access token."""
    user = AuthService.authenticate_user(session, user_in.email, user_in.password)
    if not user:
        # Always return the same response and never log passwords or raw emails (NFR-006).
        logger.warning("Failed login attempt: invalid credentials")

        # Audit: if user exists (wrong password), emit a failure row via an isolated
        # session/commit before raising HTTP 401.
        # If user does not exist, skip the DB row (no changed_by UUID available).
        # The external response is identical in both cases. (FR-117 / NFR-006)
        known_user = AuthService.find_user_by_email(session, user_in.email)
        if known_user:
            emit_isolated_audit_event(
                session=session,
                workspace_id=None,
                action="login_failure",
                changed_by=known_user.id,
                target_type="auth",
                target_id=known_user.id,
                outcome="failure",
                details={"reason": "invalid_credentials"},
            )

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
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
            detail="Account is inactive",
        )

    # Audit: successful login (FR-117). No email/password stored in details.
    emit_audit_event(
        session=session,
        workspace_id=None,
        action="login_success",
        changed_by=user.id,
        target_type="auth",
        target_id=user.id,
        outcome="success",
        details={"status": "authenticated"},
    )
    session.commit()

    token = create_access_token(subject=str(user.id))
    return Token(access_token=token, token_type="bearer")

@router.get("/me", response_model=UserRead)
def get_me(
    current_user: Annotated[User, Depends(get_current_user)],
) -> User:
    """Get profile information for the authenticated user."""
    return current_user

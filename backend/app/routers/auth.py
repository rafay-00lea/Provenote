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
        logger.warning(f"Failed login attempt for email: '{user_in.email}'")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is inactive",
        )
    
    token = create_access_token(subject=str(user.id))
    return Token(access_token=token, token_type="bearer")

@router.get("/me", response_model=UserRead)
def get_me(
    current_user: Annotated[User, Depends(get_current_user)],
) -> User:
    """Get profile information for the authenticated user."""
    return current_user

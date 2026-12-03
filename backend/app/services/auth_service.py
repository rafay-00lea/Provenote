from datetime import datetime, timezone
from fastapi import HTTPException, status
from sqlmodel import Session, select
from app.core.security import get_password_hash, verify_password
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember, WorkspaceRole, WorkspaceType
from app.schemas.user import UserCreate
from app.services.audit_service import emit_audit_event

class AuthService:
    @staticmethod
    def register_user(session: Session, user_in: UserCreate) -> User:
        # Check if email is already registered
        existing = session.exec(select(User).where(User.email == user_in.email.lower())).first()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A user with this email address already exists",
            )
        
        # Hash password and create user
        hashed_password = get_password_hash(user_in.password)
        now = datetime.now(timezone.utc)
        user = User(
            email=user_in.email.lower(),
            full_name=user_in.full_name,
            hashed_password=hashed_password,
            created_at=now,
            updated_at=now,
        )
        session.add(user)
        session.flush()  # Populates user.id
        
        # Create default personal workspace
        personal_ws = Workspace(
            name=f"{user.full_name}'s Personal Workspace",
            description="Default personal workspace for notes, decisions, and temporal knowledge.",
            type=WorkspaceType.PERSONAL.value,
            owner_id=user.id,
            created_at=now,
            updated_at=now,
        )
        session.add(personal_ws)
        session.flush()  # Populates personal_ws.id
        
        # Add owner membership
        member = WorkspaceMember(
            workspace_id=personal_ws.id,
            user_id=user.id,
            role=WorkspaceRole.OWNER.value,
            joined_at=now,
        )
        session.add(member)

        # Audit: user registration (FR-117). No email/password stored in details.
        emit_audit_event(
            session=session,
            workspace_id=personal_ws.id,
            action="user_registered",
            changed_by=user.id,
            target_type="auth",
            target_id=user.id,
            outcome="success",
            details={"role": WorkspaceRole.OWNER.value, "workspace_type": WorkspaceType.PERSONAL.value},
        )

        session.commit()
        session.refresh(user)
        return user

    @staticmethod
    def authenticate_user(session: Session, email: str, password: str) -> User | None:
        user = session.exec(select(User).where(User.email == email.lower())).first()
        if not user:
            return None
        if not verify_password(password, user.hashed_password):
            return None
        return user

    @staticmethod
    def find_user_by_email(session: Session, email: str) -> User | None:
        """Lookup user by email without revealing existence to the caller's response.
        Used ONLY for internal audit logging on login failure (not exposed in responses)."""
        return session.exec(select(User).where(User.email == email.lower())).first()

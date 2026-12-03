import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import TYPE_CHECKING
from sqlalchemy import UniqueConstraint
from sqlmodel import Field, Relationship, SQLModel

if TYPE_CHECKING:
    from app.models.user import User

class WorkspaceRole(str, Enum):
    OWNER = "owner"
    EDITOR = "editor"
    VIEWER = "viewer"

class WorkspaceType(str, Enum):
    PERSONAL = "personal"
    TEAM = "team"

class WorkspaceMember(SQLModel, table=True):
    __tablename__ = "workspace_member"
    __table_args__ = (
        UniqueConstraint("workspace_id", "user_id", name="uq_workspace_user_member"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    workspace_id: uuid.UUID = Field(foreign_key="workspace.id", index=True, nullable=False)
    user_id: uuid.UUID = Field(foreign_key="user.id", index=True, nullable=False)
    role: str = Field(default=WorkspaceRole.VIEWER.value, nullable=False)
    joined_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    workspace: "Workspace" = Relationship(back_populates="members")
    user: "User" = Relationship(back_populates="memberships")

# Alias for relational terminology
Membership = WorkspaceMember

class Workspace(SQLModel, table=True):
    __tablename__ = "workspace"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True, index=True)
    name: str = Field(max_length=255, nullable=False)
    description: str | None = Field(default=None, max_length=1000)
    type: str = Field(default=WorkspaceType.PERSONAL.value, nullable=False)
    owner_id: uuid.UUID = Field(foreign_key="user.id", index=True, nullable=False)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    members: list[WorkspaceMember] = Relationship(back_populates="workspace", cascade_delete=True)

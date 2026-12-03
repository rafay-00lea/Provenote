import uuid
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, field_validator
from app.models.workspace import WorkspaceRole, WorkspaceType

class WorkspaceBase(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=1000)

    @field_validator("name")
    @classmethod
    def validate_name_not_empty(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Workspace name cannot be empty or only whitespace")
        return stripped

class WorkspaceCreate(WorkspaceBase):
    type: WorkspaceType = WorkspaceType.PERSONAL

class WorkspaceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=1000)

    @field_validator("name")
    @classmethod
    def validate_name_not_empty(cls, v: str | None) -> str | None:
        if v is not None:
            stripped = v.strip()
            if not stripped:
                raise ValueError("Workspace name cannot be empty or only whitespace")
            return stripped
        return v

class WorkspaceMemberAdd(BaseModel):
    user_id: uuid.UUID | None = None
    email: str | None = None
    role: WorkspaceRole = WorkspaceRole.VIEWER

class WorkspaceMemberUpdate(BaseModel):
    role: WorkspaceRole

class WorkspaceMemberRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    user_id: uuid.UUID
    user_email: str | None = None
    user_full_name: str | None = None
    role: str
    joined_at: datetime

class WorkspaceRead(WorkspaceBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    type: str
    owner_id: uuid.UUID
    created_at: datetime
    updated_at: datetime
    current_user_role: str | None = None

class WorkspaceDetailRead(WorkspaceRead):
    members: list[WorkspaceMemberRead] = []

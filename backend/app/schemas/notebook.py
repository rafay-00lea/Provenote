import uuid
from datetime import datetime
from typing import Any
from pydantic import BaseModel, ConfigDict, Field, field_validator


class NotebookCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=1000)
    position: int = 0

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Notebook name cannot be empty")
        return s


class NotebookUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=1000)
    position: int | None = None

    @field_validator("name")
    @classmethod
    def validate_opt_name(cls, v: str | None) -> str | None:
        if v is not None:
            s = v.strip()
            if not s:
                raise ValueError("Notebook name cannot be empty")
            return s
        return v


class NotebookRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    name: str
    description: str
    position: int
    archived_at: datetime | None = None
    created_by: uuid.UUID
    created_at: datetime
    updated_at: datetime


class PageCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    notebook_id: uuid.UUID | None = None
    parent_root_id: uuid.UUID | None = None
    content: str = Field(default="")
    template_key: str | None = None

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Page title cannot be empty")
        return s


class PageMoveRequest(BaseModel):
    notebook_id: uuid.UUID | None = None
    parent_root_id: uuid.UUID | None = None
    position: int = 0


class PageRenameRequest(BaseModel):
    title: str = Field(min_length=1, max_length=255)

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Page title cannot be empty")
        return s


class PageTreeItemRead(BaseModel):
    root_item_id: uuid.UUID
    latest_item_id: uuid.UUID
    title: str
    version_number: int
    notebook_id: uuid.UUID | None = None
    parent_root_id: uuid.UUID | None = None
    position: int = 0
    archived_at: datetime | None = None
    tags: list[str] = Field(default_factory=list)
    children_total: int = 0
    has_more_children: bool = False
    children: list["PageTreeItemRead"] = Field(default_factory=list)


PageTreeItemRead.model_rebuild()


class NotebookTreeGroupRead(BaseModel):
    id: uuid.UUID | None = None
    name: str
    description: str = ""
    position: int = 0
    is_unfiled: bool = False
    children_total: int = 0
    has_more_children: bool = False
    pages: list[PageTreeItemRead] = Field(default_factory=list)


class PageTreeResponse(BaseModel):
    workspace_id: uuid.UUID
    children_limit: int
    children_offset: int
    notebooks: list[NotebookTreeGroupRead] = Field(default_factory=list)


class DraftUpsertRequest(BaseModel):
    content_json: dict[str, Any]
    base_version_number: int = Field(ge=1)


class DraftRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    root_item_id: uuid.UUID
    user_id: uuid.UUID
    content_json: dict[str, Any]
    base_version_number: int
    updated_at: datetime


class PageVersionCreateRequest(BaseModel):
    content_json: dict[str, Any]
    title: str | None = Field(default=None, min_length=1, max_length=255)
    base_version_number: int = Field(ge=1)
    change_summary: str | None = Field(default=None, max_length=500)

    @field_validator("title")
    @classmethod
    def validate_opt_title(cls, v: str | None) -> str | None:
        if v is not None:
            s = v.strip()
            if not s:
                raise ValueError("Title cannot be empty")
            return s
        return v


class PageTagsUpdateRequest(BaseModel):
    tags: list[str] = Field(default_factory=list)


class TemplateRead(BaseModel):
    key: str
    name: str
    description: str
    content_json: dict[str, Any]


class PageRestoreRequest(BaseModel):
    version_number: int = Field(ge=1)
    base_version_number: int = Field(ge=1)


class AttachmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    root_item_id: uuid.UUID
    filename: str
    mime: str
    size: int
    uploaded_by: uuid.UUID
    created_at: datetime

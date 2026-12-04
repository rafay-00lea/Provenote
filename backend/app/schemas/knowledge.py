import uuid
from datetime import datetime
from typing import Any
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

class KnowledgeItemBase(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    content: str = Field(default="")
    content_json: dict[str, Any] | None = None

    @field_validator("title")
    @classmethod
    def validate_title_not_empty(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Title cannot be empty or only whitespace")
        return stripped

    @model_validator(mode="after")
    def validate_content_or_json(self) -> "KnowledgeItemBase":
        if self.content_json is None and not (self.content or "").strip():
            raise ValueError("Content cannot be empty or only whitespace")
        return self

class KnowledgeItemCreate(KnowledgeItemBase):
    tags: list[str] = Field(default_factory=list)
    source_references: list[str] = Field(default_factory=list)
    review_date: datetime | None = None

class KnowledgeItemUpdate(KnowledgeItemBase):
    tags: list[str] = Field(default_factory=list)
    source_references: list[str] = Field(default_factory=list)
    review_date: datetime | None = None
    reason: str | None = Field(default=None, max_length=500)

class KnowledgeItemRead(KnowledgeItemBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    root_item_id: uuid.UUID
    version_number: int
    superseded_by_id: uuid.UUID | None = None
    valid_from: datetime
    valid_until: datetime | None = None
    tags: list[str] = Field(default_factory=list)
    source_references: list[str] = Field(default_factory=list)
    is_archived: bool = False
    review_date: datetime | None = None
    is_stale: bool = False
    stale_reason: str | None = None
    created_at: datetime
    updated_at: datetime
    is_latest: bool = True
    change_summary: str | None = None
    changed_by_name: str | None = None

class KnowledgeVersionDiffRead(BaseModel):
    version_1: KnowledgeItemRead
    version_2: KnowledgeItemRead
    title_changed: bool
    title_diff: str
    content_changed: bool
    content_diff: str
    lines_added: int
    lines_removed: int

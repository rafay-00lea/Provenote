import uuid
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field


class ReviewFlagBase(BaseModel):
    entity_type: str = "knowledge_item"
    entity_id: uuid.UUID
    flag_type: str = "stale"
    reason: str
    is_suggestion: bool = True
    suggestion_label: str = "suggestion"


class ConflictCandidateCreate(BaseModel):
    entity_id: uuid.UUID
    suggested_conflict_id: uuid.UUID
    reason: str = Field(min_length=1, max_length=1000)
    entity_type: str = "knowledge_item"


class ReviewActionRequest(BaseModel):
    action: str = Field(description="One of: confirm, dismiss, defer, resolve")
    notes: str | None = None
    defer_until: datetime | None = None


class ReviewFlagRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    entity_type: str
    entity_id: uuid.UUID
    flag_type: str
    status: str
    reason: str
    is_suggestion: bool
    suggestion_label: str
    suggested_conflict_id: uuid.UUID | None = None
    suggested_conflict_title: str | None = None
    review_date: datetime | None = None
    reviewed_by: uuid.UUID | None = None
    reviewed_by_name: str | None = None
    action_taken: str | None = None
    action_notes: str | None = None
    reviewed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class ReviewActionLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    flag_id: uuid.UUID
    workspace_id: uuid.UUID
    reviewer_id: uuid.UUID
    reviewer_name: str | None = None
    action: str
    notes: str | None = None
    created_at: datetime

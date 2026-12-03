import uuid
from datetime import datetime
from pydantic import BaseModel, Field


class DashboardCounts(BaseModel):
    notes: int = 0
    decisions: int = 0
    open_tasks: int = 0
    pending_reviews: int = 0
    open_contradictions: int = 0
    open_gaps: int = 0


class DashboardNoteItem(BaseModel):
    id: uuid.UUID
    root_item_id: uuid.UUID
    title: str
    version_number: int
    updated_at: datetime


class DashboardActivityItem(BaseModel):
    id: uuid.UUID
    at: datetime
    action: str
    target_type: str | None = None
    target_id: uuid.UUID | None = None
    actor_id: uuid.UUID
    actor_name: str | None = None
    summary: str


class DashboardResponse(BaseModel):
    workspace_id: uuid.UUID
    counts: DashboardCounts
    recent_notes: list[DashboardNoteItem] = Field(default_factory=list)
    activity_feed: list[DashboardActivityItem] = Field(default_factory=list)

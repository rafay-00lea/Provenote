import uuid
from datetime import datetime
from pydantic import BaseModel, Field


class SearchResultItem(BaseModel):
    id: uuid.UUID
    root_item_id: uuid.UUID | None = None
    type: str  # note | decision | task
    title: str
    snippet: str
    version_number: int | None = None
    status: str | None = None
    tags: list[str] = Field(default_factory=list)
    author_id: uuid.UUID | None = None
    author_name: str | None = None
    source: str | None = None
    last_modified: datetime
    recorded_at: datetime


class SearchResponse(BaseModel):
    query: str
    workspace_id: uuid.UUID
    total: int
    page: int
    limit: int
    time_basis: str
    items: list[SearchResultItem] = Field(default_factory=list)

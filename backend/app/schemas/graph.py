import uuid
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field
from app.models.graph import RelationshipEntityType, RelationshipType


class LinkCreate(BaseModel):
    from_type: RelationshipEntityType
    from_id: uuid.UUID
    to_type: RelationshipEntityType
    to_id: uuid.UUID
    type: RelationshipType


class LinkEndpointRead(BaseModel):
    entity_type: str
    entity_id: uuid.UUID | None = None
    title: str
    restricted: bool = False


class LinkRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID | None = None
    workspace_id: uuid.UUID
    from_type: str
    from_id: uuid.UUID | None = None
    from_title: str = ""
    from_restricted: bool = False
    to_type: str
    to_id: uuid.UUID | None = None
    to_title: str = ""
    to_restricted: bool = False
    type: str
    origin: str = "explicit"  # explicit | wiki_link | evidence | review_flag | project_link | task_source
    readonly: bool = False
    created_by: uuid.UUID | None = None
    created_by_name: str | None = None
    created_at: datetime


class GraphNodeRead(BaseModel):
    key: str
    entity_type: str
    entity_id: uuid.UUID | None = None
    title: str
    status: str | None = None
    tags: list[str] = Field(default_factory=list)
    created_at: datetime | None = None
    restricted: bool = False


class GraphEdgeRead(BaseModel):
    id: str
    source: str
    target: str
    type: str
    origin: str
    created_by: uuid.UUID | None = None
    created_at: datetime | None = None


class GraphResponse(BaseModel):
    workspace_id: uuid.UUID
    limit: int
    total_nodes: int
    total_edges: int
    truncated: bool = False
    nodes: list[GraphNodeRead] = Field(default_factory=list)
    edges: list[GraphEdgeRead] = Field(default_factory=list)


class ImpactedRecordRead(BaseModel):
    entity_type: str
    entity_id: uuid.UUID | None = None
    title: str
    status: str | None = None
    restricted: bool = False
    relationship_type: str
    direction: str  # outgoing | incoming
    origin: str
    relationship_path: str


class ImpactAnalysisRead(BaseModel):
    subject_type: str
    subject_id: uuid.UUID
    subject_title: str
    total_affected: int
    affected: list[ImpactedRecordRead] = Field(default_factory=list)

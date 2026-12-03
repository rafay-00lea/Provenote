import uuid
from datetime import datetime
from pydantic import BaseModel, Field


class EvolutionSourceRef(BaseModel):
    entity_type: str
    entity_id: uuid.UUID | None = None
    version_number: int | None = None
    previous_version_id: uuid.UUID | None = None
    label: str = ""
    restricted: bool = False


class EvolutionHighlight(BaseModel):
    outcome_changed: bool = False
    rationale_changed: bool = False
    previous_outcome: str | None = None
    new_outcome: str | None = None
    previous_rationale: str | None = None
    new_rationale: str | None = None


class EvolutionEventRead(BaseModel):
    at: datetime
    type: str
    actor_id: uuid.UUID | None = None
    actor_name: str | None = None
    title: str
    detail: str
    source_ref: EvolutionSourceRef
    highlights: EvolutionHighlight | None = None


class EvolutionTimelineRead(BaseModel):
    subject_type: str  # note | decision
    subject_id: uuid.UUID
    workspace_id: uuid.UUID
    title: str
    total_events: int = 0
    has_history_beyond_initial: bool = False
    events: list[EvolutionEventRead] = Field(default_factory=list)

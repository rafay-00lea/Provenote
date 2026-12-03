import uuid
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, field_validator


class GapEvidenceItem(BaseModel):
    entity_type: str  # note | decision
    entity_id: uuid.UUID
    title: str
    readable: bool = True


class GapReviewRequest(BaseModel):
    action: str = Field(pattern="^(accept|dismiss|defer)$")
    rationale: str = Field(min_length=1, max_length=2000)
    create: str | None = Field(
        default=None,
        pattern="^(task|note)$",
        description="Required when action=accept: create a 'task' or stub 'note'",
    )

    @field_validator("rationale")
    @classmethod
    def validate_rationale(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Rationale is required and cannot be empty")
        return s


class GapReviewRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    gap_id: uuid.UUID
    actor_id: uuid.UUID
    actor_name: str | None = None
    action: str
    rationale: str
    created_entity_type: str | None = None
    created_entity_id: uuid.UUID | None = None
    at: datetime


class KnowledgeGapRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    kind: str
    subject_type: str
    subject_id: uuid.UUID
    subject_version: int | None = None
    subject_readable: bool = True
    title: str
    explanation: str
    suggested_action: str
    evidence: list[GapEvidenceItem] = []
    status: str
    created_task_id: uuid.UUID | None = None
    created_note_id: uuid.UUID | None = None
    created_at: datetime
    resolved_at: datetime | None = None
    reviews: list[GapReviewRead] = []


class GapScanResponse(BaseModel):
    new_gaps: int
    auto_closed_questions: int
    total_open: int
    gaps: list[KnowledgeGapRead] = []


class DecisionCompletenessRead(BaseModel):
    decision_id: uuid.UUID
    has_rationale: bool
    has_evidence: bool
    has_owner: bool
    has_review_date: bool
    is_complete: bool
    missing_elements: list[str] = []

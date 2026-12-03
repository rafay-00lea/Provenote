import uuid
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, field_validator
from app.models.contradiction import (
    ContradictionStatus,
    ContradictionType,
)


class ContradictionScanRequest(BaseModel):
    note_id: uuid.UUID | None = None
    include_ai: bool = True


class ContradictionReviewRequest(BaseModel):
    action: str = Field(pattern="^(confirm|dismiss|defer|resolve)$")
    rationale: str = Field(min_length=1, max_length=2000)
    supersede_source_id: uuid.UUID | None = Field(
        default=None,
        description="Optional note ID to mark superseded by the other source when action=resolve",
    )

    @field_validator("rationale")
    @classmethod
    def validate_rationale(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Rationale is required and cannot be empty")
        return s


class ContradictionReviewRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    candidate_id: uuid.UUID
    actor_id: uuid.UUID
    actor_name: str | None = None
    action: str
    rationale: str
    at: datetime


class ContradictionCandidateRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    source_a_type: str
    source_a_id: uuid.UUID
    source_a_version: int
    source_a_title: str | None = None
    source_a_readable: bool = True
    statement_a: str
    source_b_type: str
    source_b_id: uuid.UUID
    source_b_version: int
    source_b_title: str | None = None
    source_b_readable: bool = True
    statement_b: str
    type: str
    confidence: str
    explanation: str
    method: str
    status: str
    temporal_note: str | None = None
    review_flag_id: uuid.UUID | None = None
    supersede_note_id: uuid.UUID | None = None
    is_suggestion: bool = True
    suggestion_label: str = "suggestion"
    created_at: datetime
    updated_at: datetime


class ContradictionDetailRead(ContradictionCandidateRead):
    reviews: list[ContradictionReviewRead] = []


class ContradictionScanResponse(BaseModel):
    scanned_pairs: int
    temporal_annotated_count: int = 0
    temporal_annotations: list[str] = []
    candidates: list[ContradictionCandidateRead] = []


class ContradictionFilterParams(BaseModel):
    status: ContradictionStatus | None = None
    type: ContradictionType | None = None

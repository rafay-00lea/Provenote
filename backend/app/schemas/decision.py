import uuid
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, field_validator
from app.models.decision import DecisionStatus

class DecisionBase(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    decision_question: str = Field(min_length=1)
    selected_outcome: str = Field(min_length=1)
    rationale: str = Field(min_length=1)

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Title cannot be empty or only whitespace")
        return s

    @field_validator("decision_question")
    @classmethod
    def validate_question(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Decision question cannot be empty or only whitespace")
        return s

    @field_validator("selected_outcome")
    @classmethod
    def validate_outcome(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Selected outcome cannot be empty or only whitespace")
        return s

    @field_validator("rationale")
    @classmethod
    def validate_rationale(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Rationale cannot be empty or only whitespace")
        return s

class DecisionCreate(DecisionBase):
    status: DecisionStatus = DecisionStatus.PROPOSED
    owner_id: uuid.UUID | None = None
    decision_date: datetime | None = None

class DecisionUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    decision_question: str | None = Field(default=None, min_length=1)
    selected_outcome: str | None = Field(default=None, min_length=1)
    rationale: str | None = Field(default=None, min_length=1)
    owner_id: uuid.UUID | None = None
    decision_date: datetime | None = None

    @field_validator("title", "decision_question", "selected_outcome", "rationale")
    @classmethod
    def validate_optional_fields(cls, v: str | None) -> str | None:
        if v is not None:
            s = v.strip()
            if not s:
                raise ValueError("Field cannot be empty or only whitespace")
            return s
        return v

class DecisionStatusUpdate(BaseModel):
    status: DecisionStatus
    reason: str | None = Field(default=None, max_length=1000)
    superseded_by_decision_id: uuid.UUID | None = None

class EvidenceCreate(BaseModel):
    knowledge_version_id: uuid.UUID
    evidence_description: str = Field(default="", max_length=1000)
    relationship_label: str = Field(default="supports", max_length=100)

class EvidenceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    decision_id: uuid.UUID
    knowledge_item_id: uuid.UUID
    knowledge_version_id: uuid.UUID
    knowledge_item_title: str | None = None
    version_number: int | None = None
    evidence_description: str
    relationship_label: str = "supports"
    is_latest_version: bool = True
    created_at: datetime

class AuditEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    entity_type: str
    entity_id: uuid.UUID
    action: str
    changed_by: uuid.UUID
    changed_by_name: str | None = None
    details: str
    created_at: datetime


class WorkspaceAuditEventRead(BaseModel):
    """Workspace audit log item for GET /api/workspaces/{id}/audit (FR-117).
    Returns actor_id (no email) and occurred_at."""
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID | None = None
    actor_id: uuid.UUID
    action: str
    target_type: str | None = None
    target_id: uuid.UUID | None = None
    outcome: str | None = None
    details: str
    occurred_at: datetime


class WorkspaceAuditLogPage(BaseModel):
    """Paginated response for GET /api/workspaces/{id}/audit (FR-117)."""
    total: int
    items: list[WorkspaceAuditEventRead]
    limit: int
    offset: int

class DecisionRead(DecisionBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    status: str
    owner_id: uuid.UUID | None = None
    decision_date: datetime | None = None
    created_by: uuid.UUID
    created_by_name: str | None = None
    created_at: datetime
    updated_at: datetime
    evidence_count: int = 0

class DecisionDetailRead(DecisionRead):
    evidence: list[EvidenceRead] = []
    audit_history: list[AuditEventRead] = []

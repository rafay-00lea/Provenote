import uuid
from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator


class AICitation(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    version_number: int | None = None
    snippet: str
    workspace_id: uuid.UUID
    entity_type: str = "knowledge_item"
    validated: bool = True


class AIQuestionRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    scope_type: Literal["workspace", "note", "tag", "notebook", "decision"] = "workspace"
    scope_id: uuid.UUID | None = None
    scope_tag: str | None = Field(default=None, max_length=100)
    as_of: datetime | None = None

    @field_validator("question")
    @classmethod
    def validate_question_not_empty(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Question cannot be empty or only whitespace")
        return s


class AIAnswerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    question: str
    answer: str
    has_sufficient_evidence: bool
    citations: list[AICitation] = []
    model_used: str | None = None
    prompt_version: str = "v1.0"
    validated_sources: bool = True
    invalid_citations_removed: int = 0
    scope_type: str = "workspace"
    interaction_id: uuid.UUID | None = None


class AISummarizeRequest(BaseModel):
    scope_type: Literal["workspace", "note", "tag", "notebook", "decision"] = "note"
    scope_id: uuid.UUID | None = None
    scope_tag: str | None = Field(default=None, max_length=100)
    as_of: datetime | None = None


class AISummarizeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    is_ai_generated: bool = True
    label: str = "AI-generated summary"
    summary: str
    has_sufficient_evidence: bool
    citations: list[AICitation] = []
    validated_sources: bool = True
    invalid_citations_removed: int = 0
    model_used: str | None = None
    prompt_version: str = "v1.0"
    scope_type: str = "note"
    interaction_id: uuid.UUID | None = None


class AIFeedbackCreate(BaseModel):
    rating: Literal["up", "down"]
    unsupported_claim: bool = False
    notes: str = Field(default="", max_length=1000)


class AIFeedbackRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    interaction_id: uuid.UUID
    workspace_id: uuid.UUID
    user_id: uuid.UUID
    rating: str
    unsupported_claim: bool
    notes: str
    created_at: datetime


class AIInteractionSourceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    entity_type: str
    entity_id: uuid.UUID
    version_number: int | None = None
    validated: bool


class AIInteractionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    user_id: uuid.UUID
    operation: str
    model_id: str
    prompt_version: str
    scope_type: str
    scope_value: str | None = None
    as_of: datetime | None = None
    outcome: str
    latency_ms: int
    created_at: datetime
    sources: list[AIInteractionSourceRead] = []
    feedback_count: int = 0

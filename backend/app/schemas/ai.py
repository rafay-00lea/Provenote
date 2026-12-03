import uuid
from pydantic import BaseModel, ConfigDict, Field, field_validator


class AICitation(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    version_number: int | None = None
    snippet: str
    workspace_id: uuid.UUID
    entity_type: str = "knowledge_item"


class AIQuestionRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)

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

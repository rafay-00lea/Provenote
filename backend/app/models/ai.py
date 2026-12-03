import uuid
from datetime import datetime, timezone
from sqlmodel import Field, SQLModel


class AIInteraction(SQLModel, table=True):
    """Audit/observability record for every grounded AI ask/summarize call (FR-076). Never stores secrets."""

    __tablename__ = "ai_interaction"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True, index=True)
    workspace_id: uuid.UUID = Field(foreign_key="workspace.id", index=True, nullable=False)
    user_id: uuid.UUID = Field(foreign_key="user.id", index=True, nullable=False)
    operation: str = Field(default="ask", index=True, nullable=False)  # ask | summarize
    model_id: str = Field(default="mock-provider", nullable=False)
    prompt_version: str = Field(default="v1.0", nullable=False)
    scope_type: str = Field(default="workspace", nullable=False)
    scope_value: str | None = Field(default=None, nullable=True)
    as_of: datetime | None = Field(default=None, nullable=True)
    outcome: str = Field(default="success", index=True, nullable=False)
    latency_ms: int = Field(default=0, nullable=False)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        index=True,
        nullable=False,
    )


class AIInteractionSource(SQLModel, table=True):
    """Source record citations associated with an AIInteraction (FR-066, FR-076)."""

    __tablename__ = "ai_interaction_source"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True, index=True)
    interaction_id: uuid.UUID = Field(
        foreign_key="ai_interaction.id", index=True, nullable=False
    )
    entity_type: str = Field(default="knowledge_item", nullable=False)
    entity_id: uuid.UUID = Field(index=True, nullable=False)
    version_number: int | None = Field(default=None, nullable=True)
    validated: bool = Field(default=True, nullable=False)


class AIFeedback(SQLModel, table=True):
    """User rating and unsupported-claim report for an AIInteraction (FR-075)."""

    __tablename__ = "ai_feedback"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True, index=True)
    interaction_id: uuid.UUID = Field(
        foreign_key="ai_interaction.id", index=True, nullable=False
    )
    workspace_id: uuid.UUID = Field(foreign_key="workspace.id", index=True, nullable=False)
    user_id: uuid.UUID = Field(foreign_key="user.id", index=True, nullable=False)
    rating: str = Field(nullable=False)  # up | down
    unsupported_claim: bool = Field(default=False, nullable=False)
    notes: str = Field(default="", nullable=False)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

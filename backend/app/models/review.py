import uuid
from datetime import datetime, timezone
from enum import Enum
from sqlmodel import Field, SQLModel


class ReviewFlagType(str, Enum):
    STALE = "stale"
    CONFLICT = "conflict"


class ReviewStatus(str, Enum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    DISMISSED = "dismissed"
    DEFERRED = "deferred"
    RESOLVED = "resolved"


class ReviewFlag(SQLModel, table=True):
    __tablename__ = "review_flag"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True, index=True)
    workspace_id: uuid.UUID = Field(foreign_key="workspace.id", index=True, nullable=False)
    entity_type: str = Field(default="knowledge_item", nullable=False)  # "knowledge_item" or "decision_record"
    entity_id: uuid.UUID = Field(index=True, nullable=False)
    flag_type: str = Field(default=ReviewFlagType.STALE.value, nullable=False, index=True)
    status: str = Field(default=ReviewStatus.PENDING.value, nullable=False, index=True)
    reason: str = Field(nullable=False)

    # Conflict candidates are explicitly labelled as suggestions
    is_suggestion: bool = Field(default=True, nullable=False)
    suggestion_label: str = Field(default="suggestion", nullable=False)
    suggested_conflict_id: uuid.UUID | None = Field(default=None, nullable=True)
    suggested_conflict_title: str | None = Field(default=None, nullable=True)

    # Review timing & action tracking
    review_date: datetime | None = Field(default=None, nullable=True)
    reviewed_by: uuid.UUID | None = Field(default=None, foreign_key="user.id", nullable=True)
    action_taken: str | None = Field(default=None, nullable=True)
    action_notes: str | None = Field(default=None, nullable=True)
    reviewed_at: datetime | None = Field(default=None, nullable=True)

    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class ReviewActionLog(SQLModel, table=True):
    __tablename__ = "review_action_log"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True, index=True)
    flag_id: uuid.UUID = Field(foreign_key="review_flag.id", index=True, nullable=False)
    workspace_id: uuid.UUID = Field(foreign_key="workspace.id", index=True, nullable=False)
    reviewer_id: uuid.UUID = Field(foreign_key="user.id", index=True, nullable=False)
    action: str = Field(nullable=False)
    notes: str | None = Field(default=None, nullable=True)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import TYPE_CHECKING
from sqlmodel import Field, Relationship, SQLModel

if TYPE_CHECKING:
    from app.models.knowledge import KnowledgeItem
    from app.models.user import User
    from app.models.workspace import Workspace

class DecisionStatus(str, Enum):
    PROPOSED = "proposed"
    ACTIVE = "active"
    UNDER_REVIEW = "under_review"
    SUPERSEDED = "superseded"
    REVOKED = "revoked"

class DecisionRecord(SQLModel, table=True):
    __tablename__ = "decision_record"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True, index=True)
    workspace_id: uuid.UUID = Field(foreign_key="workspace.id", index=True, nullable=False)
    title: str = Field(max_length=255, nullable=False)
    decision_question: str = Field(nullable=False)
    selected_outcome: str = Field(nullable=False)
    rationale: str = Field(nullable=False)
    owner_id: uuid.UUID | None = Field(default=None, foreign_key="user.id", nullable=True)
    decision_date: datetime | None = Field(default=None, nullable=True)
    status: str = Field(default=DecisionStatus.PROPOSED.value, nullable=False, index=True)
    created_by: uuid.UUID = Field(foreign_key="user.id", index=True, nullable=False)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    evidence_references: list["EvidenceReference"] = Relationship(
        back_populates="decision", cascade_delete=True
    )
    audit_events: list["AuditEvent"] = Relationship(
        back_populates="decision", cascade_delete=True
    )

class EvidenceReference(SQLModel, table=True):
    __tablename__ = "evidence_reference"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True, index=True)
    decision_id: uuid.UUID = Field(foreign_key="decision_record.id", index=True, nullable=False)
    knowledge_item_id: uuid.UUID = Field(index=True, nullable=False)
    knowledge_version_id: uuid.UUID = Field(
        foreign_key="knowledge_item.id", index=True, nullable=False
    )
    evidence_description: str = Field(default="", nullable=False)
    relationship_label: str = Field(default="supports", nullable=False)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    decision: DecisionRecord = Relationship(back_populates="evidence_references")

class AuditEvent(SQLModel, table=True):
    __tablename__ = "audit_event"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True, index=True)
    workspace_id: uuid.UUID = Field(foreign_key="workspace.id", index=True, nullable=False)
    entity_type: str = Field(default="decision", nullable=False)
    entity_id: uuid.UUID = Field(foreign_key="decision_record.id", index=True, nullable=False)
    action: str = Field(nullable=False)  # created, updated, status_changed, evidence_attached
    changed_by: uuid.UUID = Field(foreign_key="user.id", index=True, nullable=False)
    details: str = Field(default="", nullable=False)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    decision: DecisionRecord = Relationship(back_populates="audit_events")

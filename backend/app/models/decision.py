import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import TYPE_CHECKING, Optional
from sqlalchemy import Index, event as sa_event
from sqlalchemy.orm import Session as SASession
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
    __table_args__ = (
        Index("ix_audit_event_workspace_occurred_at", "workspace_id", "occurred_at"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True, index=True)
    # workspace_id is nullable: auth events (login/register) and 404 unknown-workspace
    # denials have no workspace row in the DB.
    workspace_id: uuid.UUID | None = Field(
        default=None, foreign_key="workspace.id", index=True, nullable=True
    )
    entity_type: str = Field(default="decision", nullable=False)
    # entity_id keeps its FK -> decision_record.id (nullable: set only for decision events).
    entity_id: uuid.UUID | None = Field(
        default=None, foreign_key="decision_record.id", index=True, nullable=True
    )
    action: str = Field(nullable=False)
    changed_by: uuid.UUID = Field(foreign_key="user.id", index=True, nullable=False)
    details: str = Field(default="", nullable=False)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # Polymorphic & timeline fields (FR-117 / migration a1b2c3d4e5f6)
    target_type: str | None = Field(default=None, nullable=True)
    target_id: uuid.UUID | None = Field(default=None, index=True, nullable=True)
    # outcome: 'success' | 'denied' | 'failure'
    outcome: str | None = Field(default=None, nullable=True)
    occurred_at: datetime | None = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=True,
    )

    decision: Optional[DecisionRecord] = Relationship(back_populates="audit_events")


# ---------------------------------------------------------------------------
# Append-only guards (FR-117)
# Raises RuntimeError before any ORM update/delete OR bulk update()/delete()
# statement executes against AuditEvent.
#
# Optional DB-level hardening (NOT implemented here — for PostgreSQL deployment):
#   CREATE OR REPLACE FUNCTION deny_audit_mutation() RETURNS trigger AS $$
#   BEGIN RAISE EXCEPTION 'audit_event is append-only'; END;
#   $$ LANGUAGE plpgsql;
#   CREATE TRIGGER audit_event_immutable
#     BEFORE UPDATE OR DELETE ON audit_event
#     FOR EACH ROW EXECUTE PROCEDURE deny_audit_mutation();
# ---------------------------------------------------------------------------
@sa_event.listens_for(AuditEvent, "before_update")
def _deny_audit_update(mapper, connection, target):
    raise RuntimeError("AuditEvent is append-only: updates are forbidden")


@sa_event.listens_for(AuditEvent, "before_delete")
def _deny_audit_delete(mapper, connection, target):
    raise RuntimeError("AuditEvent is append-only: deletes are forbidden")


@sa_event.listens_for(SASession, "do_orm_execute")
def _deny_audit_bulk_mutation(orm_execute_state):
    if not (orm_execute_state.is_delete or orm_execute_state.is_update):
        return
    if any(m.class_ is AuditEvent for m in orm_execute_state.all_mappers):
        raise RuntimeError(
            "AuditEvent is append-only: bulk updates and deletes are forbidden"
        )
    stmt_table = getattr(orm_execute_state.statement, "table", None)
    if stmt_table is not None and getattr(stmt_table, "name", None) == AuditEvent.__tablename__:
        raise RuntimeError(
            "AuditEvent is append-only: bulk updates and deletes are forbidden"
        )

import uuid
from datetime import datetime, timezone
from enum import Enum
from sqlalchemy import UniqueConstraint, event as sa_event
from sqlalchemy.orm import Session as SASession
from sqlmodel import Field, SQLModel


class GapKind(str, Enum):
    INCOMPLETE_DECISION = "incomplete_decision"
    UNDEFINED_CONCEPT = "undefined_concept"
    BROKEN_LINK = "broken_link"
    OPEN_QUESTION = "open_question"
    SPARSE_TOPIC = "sparse_topic"


class GapStatus(str, Enum):
    OPEN = "open"
    ACCEPTED = "accepted"
    DISMISSED = "dismissed"
    DEFERRED = "deferred"
    CLOSED = "closed"


class KnowledgeGap(SQLModel, table=True):
    """Identified knowledge gap with idempotent workspace/kind/subject/normalized_text key (FR-085..FR-088)."""

    __tablename__ = "knowledge_gap"
    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "kind",
            "subject_id",
            "normalized_text",
            name="uq_knowledge_gap_key",
        ),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True, index=True)
    workspace_id: uuid.UUID = Field(foreign_key="workspace.id", index=True, nullable=False)
    kind: str = Field(index=True, nullable=False)
    subject_type: str = Field(nullable=False)  # decision | note | concept | tag
    subject_id: uuid.UUID = Field(index=True, nullable=False)
    subject_version: int | None = Field(default=None, nullable=True)
    normalized_text: str = Field(nullable=False)
    title: str = Field(max_length=255, nullable=False)
    explanation: str = Field(nullable=False)
    suggested_action: str = Field(nullable=False)
    evidence_json: str = Field(default="[]", nullable=False)
    status: str = Field(default=GapStatus.OPEN.value, index=True, nullable=False)
    created_task_id: uuid.UUID | None = Field(
        default=None, foreign_key="task.id", nullable=True
    )
    created_note_id: uuid.UUID | None = Field(
        default=None, foreign_key="knowledge_item.id", nullable=True
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    resolved_at: datetime | None = Field(default=None, nullable=True)


class GapReview(SQLModel, table=True):
    """Append-only review audit history for knowledge gaps (FR-088)."""

    __tablename__ = "gap_review"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True, index=True)
    gap_id: uuid.UUID = Field(foreign_key="knowledge_gap.id", index=True, nullable=False)
    workspace_id: uuid.UUID = Field(foreign_key="workspace.id", index=True, nullable=False)
    actor_id: uuid.UUID = Field(foreign_key="user.id", index=True, nullable=False)
    action: str = Field(nullable=False)  # accept | dismiss | defer
    rationale: str = Field(nullable=False)
    created_entity_type: str | None = Field(default=None, nullable=True)  # task | note
    created_entity_id: uuid.UUID | None = Field(default=None, nullable=True)
    at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        index=True,
        nullable=False,
    )


# ---------------------------------------------------------------------------
# Append-only guard for GapReview
# ---------------------------------------------------------------------------
@sa_event.listens_for(GapReview, "before_update")
def _deny_gap_review_update(mapper, connection, target):
    raise RuntimeError("GapReview is append-only: updates are forbidden")


@sa_event.listens_for(GapReview, "before_delete")
def _deny_gap_review_delete(mapper, connection, target):
    raise RuntimeError("GapReview is append-only: deletes are forbidden")


@sa_event.listens_for(SASession, "do_orm_execute")
def _deny_gap_review_bulk_mutation(orm_execute_state):
    if not (orm_execute_state.is_delete or orm_execute_state.is_update):
        return
    if any(m.class_ is GapReview for m in orm_execute_state.all_mappers):
        raise RuntimeError(
            "GapReview is append-only: bulk updates and deletes are forbidden"
        )
    stmt_table = getattr(orm_execute_state.statement, "table", None)
    if (
        stmt_table is not None
        and getattr(stmt_table, "name", None) == GapReview.__tablename__
    ):
        raise RuntimeError(
            "GapReview is append-only: bulk updates and deletes are forbidden"
        )

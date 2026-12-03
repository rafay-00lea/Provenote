import uuid
from datetime import datetime, timezone
from enum import Enum
from sqlalchemy import UniqueConstraint, event as sa_event
from sqlalchemy.orm import Session as SASession
from sqlmodel import Field, SQLModel


class ContradictionType(str, Enum):
    DIRECT = "direct"
    NUMERIC = "numeric"
    DECISION_VS_EVIDENCE = "decision_vs_evidence"
    TEMPORAL = "temporal"


class ContradictionConfidence(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class ContradictionMethod(str, Enum):
    RULE = "rule"
    AI = "ai"
    RULE_AI = "rule+ai"


class ContradictionStatus(str, Enum):
    SUGGESTED = "suggested"
    CONFIRMED = "confirmed"
    DISMISSED = "dismissed"
    DEFERRED = "deferred"
    RESOLVED = "resolved"


class ContradictionCandidate(SQLModel, table=True):
    """Detected contradiction candidate — always labelled as a suggestion (FR-078..FR-084)."""

    __tablename__ = "contradiction_candidate"
    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "source_a_id",
            "source_a_version",
            "source_b_id",
            "source_b_version",
            name="uq_contradiction_pair_versions",
        ),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True, index=True)
    workspace_id: uuid.UUID = Field(foreign_key="workspace.id", index=True, nullable=False)
    source_a_type: str = Field(nullable=False)  # note | decision
    source_a_id: uuid.UUID = Field(index=True, nullable=False)
    source_a_version: int = Field(default=1, nullable=False)
    statement_a: str = Field(nullable=False)

    source_b_type: str = Field(nullable=False)  # note | decision
    source_b_id: uuid.UUID = Field(index=True, nullable=False)
    source_b_version: int = Field(default=1, nullable=False)
    statement_b: str = Field(nullable=False)

    type: str = Field(default=ContradictionType.DIRECT.value, nullable=False)
    confidence: str = Field(default=ContradictionConfidence.MEDIUM.value, nullable=False)
    explanation: str = Field(nullable=False)
    method: str = Field(default=ContradictionMethod.RULE.value, nullable=False)
    status: str = Field(default=ContradictionStatus.SUGGESTED.value, index=True, nullable=False)
    temporal_note: str | None = Field(default=None, nullable=True)

    review_flag_id: uuid.UUID | None = Field(
        default=None, foreign_key="review_flag.id", index=True, nullable=True
    )
    supersede_note_id: uuid.UUID | None = Field(
        default=None, foreign_key="knowledge_item.id", nullable=True
    )
    is_suggestion: bool = Field(default=True, nullable=False)
    suggestion_label: str = Field(default="suggestion", nullable=False)

    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class ContradictionReview(SQLModel, table=True):
    """Append-only review decision history for contradiction candidates (FR-082)."""

    __tablename__ = "contradiction_review"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True, index=True)
    candidate_id: uuid.UUID = Field(
        foreign_key="contradiction_candidate.id", index=True, nullable=False
    )
    workspace_id: uuid.UUID = Field(foreign_key="workspace.id", index=True, nullable=False)
    actor_id: uuid.UUID = Field(foreign_key="user.id", index=True, nullable=False)
    action: str = Field(nullable=False)  # confirm | dismiss | defer | resolve
    rationale: str = Field(nullable=False)
    at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        index=True,
        nullable=False,
    )


# ---------------------------------------------------------------------------
# Append-only guard for ContradictionReview
# ---------------------------------------------------------------------------
@sa_event.listens_for(ContradictionReview, "before_update")
def _deny_contradiction_review_update(mapper, connection, target):
    raise RuntimeError("ContradictionReview is append-only: updates are forbidden")


@sa_event.listens_for(ContradictionReview, "before_delete")
def _deny_contradiction_review_delete(mapper, connection, target):
    raise RuntimeError("ContradictionReview is append-only: deletes are forbidden")


@sa_event.listens_for(SASession, "do_orm_execute")
def _deny_contradiction_review_bulk_mutation(orm_execute_state):
    if not (orm_execute_state.is_delete or orm_execute_state.is_update):
        return
    if any(m.class_ is ContradictionReview for m in orm_execute_state.all_mappers):
        raise RuntimeError(
            "ContradictionReview is append-only: bulk updates and deletes are forbidden"
        )
    stmt_table = getattr(orm_execute_state.statement, "table", None)
    if (
        stmt_table is not None
        and getattr(stmt_table, "name", None) == ContradictionReview.__tablename__
    ):
        raise RuntimeError(
            "ContradictionReview is append-only: bulk updates and deletes are forbidden"
        )

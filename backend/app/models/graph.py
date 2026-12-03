import uuid
from datetime import datetime, timezone
from enum import Enum
from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel


class RelationshipType(str, Enum):
    SUPPORTS = "supports"
    CONTRADICTS = "contradicts"
    SUPERSEDES = "supersedes"
    DERIVED_FROM = "derived-from"
    DEPENDS_ON = "depends-on"
    RELATES_TO = "relates-to"


class RelationshipEntityType(str, Enum):
    NOTE = "note"
    VERSION = "version"
    DECISION = "decision"
    TASK = "task"
    PROJECT = "project"


class RelationshipOrigin(str, Enum):
    EXPLICIT = "explicit"
    WIKI_LINK = "wiki_link"


class KnowledgeRelationship(SQLModel, table=True):
    """Explicit typed links and resolved [[wiki-link]] edges (FR-051, FR-052)."""

    __tablename__ = "knowledge_relationship"
    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "from_id",
            "to_id",
            "type",
            name="uq_knowledge_relationship_edge",
        ),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True, index=True)
    workspace_id: uuid.UUID = Field(foreign_key="workspace.id", index=True, nullable=False)
    from_type: str = Field(nullable=False)  # note | version | decision | task | project
    from_id: uuid.UUID = Field(index=True, nullable=False)
    to_type: str = Field(nullable=False)  # note | version | decision | task | project
    to_id: uuid.UUID = Field(index=True, nullable=False)
    type: str = Field(index=True, nullable=False)
    origin: str = Field(default=RelationshipOrigin.EXPLICIT.value, index=True, nullable=False)
    created_by: uuid.UUID = Field(foreign_key="user.id", index=True, nullable=False)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

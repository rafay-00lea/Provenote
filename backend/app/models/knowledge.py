import uuid
from datetime import datetime, timezone
from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel

class KnowledgeItem(SQLModel, table=True):
    __tablename__ = "knowledge_item"
    __table_args__ = (
        UniqueConstraint("root_item_id", "version_number", name="uq_knowledge_root_version"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True, index=True)
    workspace_id: uuid.UUID = Field(foreign_key="workspace.id", index=True, nullable=False)
    title: str = Field(max_length=255, nullable=False)
    content: str = Field(nullable=False)
    root_item_id: uuid.UUID = Field(index=True, nullable=False)
    version_number: int = Field(default=1, nullable=False, index=True)
    superseded_by_id: uuid.UUID | None = Field(
        default=None,
        foreign_key="knowledge_item.id",
        nullable=True,
    )
    valid_from: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    valid_until: datetime | None = Field(default=None, nullable=True)
    tags: str = Field(default="", nullable=False)
    source_references: str = Field(default="", nullable=False)
    is_archived: bool = Field(default=False, nullable=False)
    review_date: datetime | None = Field(default=None, nullable=True)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

# Alias for versioned knowledge entity terminology
KnowledgeVersion = KnowledgeItem

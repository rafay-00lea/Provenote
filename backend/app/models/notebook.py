import uuid
from datetime import datetime, timezone
from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel


class Notebook(SQLModel, table=True):
    """Hierarchical notebook container for organizing pages within a workspace (FR-017)."""

    __tablename__ = "notebook"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True, index=True)
    workspace_id: uuid.UUID = Field(foreign_key="workspace.id", index=True, nullable=False)
    name: str = Field(max_length=200, nullable=False)
    description: str = Field(default="", nullable=False)
    position: int = Field(default=0, nullable=False)
    archived_at: datetime | None = Field(default=None, nullable=True)
    created_by: uuid.UUID = Field(foreign_key="user.id", index=True, nullable=False)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class PageNode(SQLModel, table=True):
    """Tree placement for a KnowledgeItem lineage (`root_item_id`) inside a notebook/parent page (FR-017)."""

    __tablename__ = "page_node"
    __table_args__ = (
        UniqueConstraint("workspace_id", "root_item_id", name="uq_page_node_workspace_root"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True, index=True)
    workspace_id: uuid.UUID = Field(foreign_key="workspace.id", index=True, nullable=False)
    root_item_id: uuid.UUID = Field(index=True, nullable=False)
    notebook_id: uuid.UUID | None = Field(
        default=None, foreign_key="notebook.id", index=True, nullable=True
    )
    parent_root_id: uuid.UUID | None = Field(default=None, index=True, nullable=True)
    position: int = Field(default=0, nullable=False)
    archived_at: datetime | None = Field(default=None, nullable=True)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class Attachment(SQLModel, table=True):
    __tablename__ = "attachment"
    __table_args__ = (
        UniqueConstraint("storage_key", name="uq_attachment_storage_key"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True, index=True)
    workspace_id: uuid.UUID = Field(foreign_key="workspace.id", index=True, nullable=False)
    root_item_id: uuid.UUID = Field(index=True, nullable=False)
    filename: str = Field(max_length=255, nullable=False)
    mime: str = Field(max_length=150, nullable=False)
    size: int = Field(nullable=False)
    storage_key: str = Field(max_length=255, nullable=False)
    uploaded_by: uuid.UUID = Field(foreign_key="user.id", index=True, nullable=False)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

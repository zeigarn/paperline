"""Workflows with one mutable draft and immutable published versions."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import ForeignKey, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from paperline.persistence.base import Base, Json, WithCreatedAt, WithId


class Workflow(WithId, WithCreatedAt, Base):
    __tablename__ = "workflows"

    name: Mapped[str]
    description: Mapped[str] = mapped_column(server_default=text("''"))
    draft_graph: Mapped[Json]
    # Increases with every change of the draft. A client must name the revision that it edited.
    draft_revision: Mapped[int] = mapped_column(server_default=text("1"))
    created_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime] = mapped_column(server_default=text("now()"))
    archived_at: Mapped[datetime | None]


class WorkflowVersion(WithId, WithCreatedAt, Base):
    """A trigger in the database rejects every change of these rows (migration 0002)."""

    __tablename__ = "workflow_versions"

    workflow_id: Mapped[UUID] = mapped_column(ForeignKey("workflows.id"))
    version_number: Mapped[int]
    graph: Mapped[Json]
    note: Mapped[str] = mapped_column(server_default=text("''"))
    published_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))

    __table_args__ = (
        UniqueConstraint("workflow_id", "version_number"),
        # Target of the composite foreign key of workflow_runs.
        UniqueConstraint("workflow_id", "id"),
    )

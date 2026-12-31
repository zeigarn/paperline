"""Runs, node runs and their attempts. A node run is also the entry in the task queue."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    LargeBinary,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from paperline.domain.planner import NodeStatus, RunStatus
from paperline.persistence.base import Base, Json, WithCreatedAt, WithId


def _one_of(column: str, values: list[str]) -> str:
    return f"{column} IN ({', '.join(repr(str(value)) for value in values)})"


class Run(WithId, WithCreatedAt, Base):
    __tablename__ = "workflow_runs"

    workflow_id: Mapped[UUID]
    workflow_version_id: Mapped[UUID]
    status: Mapped[str]
    input: Mapped[Json]
    document_id: Mapped[UUID | None] = mapped_column(ForeignKey("documents.id"))
    started_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    idempotency_key: Mapped[str]
    request_hash: Mapped[bytes] = mapped_column(LargeBinary)
    rerun_of_id: Mapped[UUID | None] = mapped_column(ForeignKey("workflow_runs.id"))
    finished_at: Mapped[datetime | None]
    error_code: Mapped[str | None]
    error_message: Mapped[str | None]
    error_node_id: Mapped[str | None]

    __table_args__ = (
        # A run cannot point to a version of another workflow.
        ForeignKeyConstraint(
            ["workflow_id", "workflow_version_id"],
            ["workflow_versions.workflow_id", "workflow_versions.id"],
        ),
        UniqueConstraint("workflow_id", "started_by", "idempotency_key"),
        CheckConstraint(_one_of("status", list(RunStatus)), name="known_status"),
        CheckConstraint(
            "(status IN ('succeeded', 'failed', 'cancelled')) = (finished_at IS NOT NULL)",
            name="finished_has_time",
        ),
        Index("ix_workflow_runs_status_id", "status", "id"),
        Index("ix_workflow_runs_created_at", "created_at"),
        Index("ix_workflow_runs_started_by_status", "started_by", "status"),
        Index("ix_workflow_runs_document_id", "document_id"),
    )


class NodeRun(WithId, Base):
    __tablename__ = "node_runs"

    run_id: Mapped[UUID] = mapped_column(ForeignKey("workflow_runs.id"))
    node_id: Mapped[str]
    node_type: Mapped[str]
    status: Mapped[str]
    taken_port: Mapped[str | None]
    output: Mapped[Json | None] = mapped_column(JSONB(none_as_null=True))
    error_code: Mapped[str | None]
    error_message: Mapped[str | None]

    attempt_count: Mapped[int] = mapped_column(server_default=text("0"))
    max_attempts: Mapped[int]
    timeout_seconds: Mapped[int]

    # The queue: a queued node is due at `available_at`. A running node belongs to the holder of
    # `lease_token` until `lease_expires_at`.
    available_at: Mapped[datetime | None]
    lease_token: Mapped[UUID | None]
    lease_owner: Mapped[str | None]
    lease_expires_at: Mapped[datetime | None]

    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]

    __table_args__ = (
        UniqueConstraint("run_id", "node_id"),
        CheckConstraint(_one_of("status", list(NodeStatus)), name="known_status"),
        CheckConstraint(
            "(status = 'running') = (lease_token IS NOT NULL) AND "
            "(lease_token IS NULL) = (lease_expires_at IS NULL)",
            name="lease_exactly_while_running",
        ),
        CheckConstraint(
            "status <> 'queued' OR available_at IS NOT NULL", name="queued_has_due_time"
        ),
        Index(
            "ix_node_runs_queue",
            "available_at",
            "id",
            postgresql_where=text("status = 'queued'"),
        ),
        Index(
            "ix_node_runs_leases",
            "lease_expires_at",
            postgresql_where=text("status = 'running'"),
        ),
    )


ATTEMPT_OUTCOMES = ["running", "succeeded", "waiting", "failed", "lease_expired", "cancelled"]


class NodeAttempt(WithId, Base):
    __tablename__ = "node_attempts"

    node_run_id: Mapped[UUID] = mapped_column(ForeignKey("node_runs.id"))
    attempt_number: Mapped[int]
    worker_id: Mapped[str]
    outcome: Mapped[str] = mapped_column(server_default=text("'running'"))
    error_code: Mapped[str | None]
    error_message: Mapped[str | None]
    started_at: Mapped[datetime] = mapped_column(server_default=text("now()"))
    finished_at: Mapped[datetime | None]

    __table_args__ = (
        UniqueConstraint("node_run_id", "attempt_number"),
        CheckConstraint(_one_of("outcome", ATTEMPT_OUTCOMES), name="known_outcome"),
        CheckConstraint("(outcome = 'running') = (finished_at IS NULL)", name="finished_has_time"),
        Index("ix_node_attempts_started_at", "started_at"),
    )


class ApprovalRequest(WithId, WithCreatedAt, Base):
    """The payload is stored as text, so that the hash covers exactly these bytes."""

    __tablename__ = "approval_requests"

    node_run_id: Mapped[UUID] = mapped_column(ForeignKey("node_runs.id"), unique=True)
    status: Mapped[str] = mapped_column(server_default=text("'pending'"))
    instructions: Mapped[str]
    payload: Mapped[str]
    payload_hash: Mapped[bytes] = mapped_column(LargeBinary)
    allow_self_approval: Mapped[bool]
    decided_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None]
    comment: Mapped[str] = mapped_column(server_default=text("''"))
    # A hash of the values that identify the case, if the workflow names them and all are there.
    case_key: Mapped[bytes | None] = mapped_column(LargeBinary)

    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'cancelled')", name="known_status"
        ),
        CheckConstraint(
            "(status IN ('approved', 'rejected')) = (decided_by IS NOT NULL) AND "
            "(decided_by IS NULL) = (decided_at IS NULL)",
            name="decision_has_author",
        ),
        CheckConstraint("payload_hash = sha256(convert_to(payload, 'UTF8'))", name="hash_matches"),
        Index("ix_approval_requests_pending", "id", postgresql_where=text("status = 'pending'")),
        Index(
            "ix_approval_requests_case_key",
            "case_key",
            postgresql_where=text("case_key IS NOT NULL"),
        ),
    )


class Record(WithId, WithCreatedAt, Base):
    __tablename__ = "records"

    # Unique: a node run saves at most one record, no matter how often it is attempted.
    node_run_id: Mapped[UUID] = mapped_column(ForeignKey("node_runs.id"), unique=True)
    collection: Mapped[str]
    data: Mapped[Json]

    __table_args__ = (Index("ix_records_collection_id", "collection", "id"),)


class RunEvent(WithCreatedAt, Base):
    """The execution log. Rows are only ever added."""

    __tablename__ = "run_events"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    run_id: Mapped[UUID] = mapped_column(ForeignKey("workflow_runs.id"))
    node_run_id: Mapped[UUID | None] = mapped_column(ForeignKey("node_runs.id"))
    level: Mapped[str]
    event_type: Mapped[str]
    data: Mapped[Json]

    __table_args__ = (
        CheckConstraint("level IN ('info', 'warning', 'error')", name="known_level"),
        Index("ix_run_events_run_id_id", "run_id", "id"),
    )


class WorkerSeen(Base):
    """Last sign of life of each worker, for the status page. Not used for correctness."""

    __tablename__ = "workers"

    id: Mapped[str] = mapped_column(primary_key=True)
    started_at: Mapped[datetime] = mapped_column(server_default=text("now()"))
    last_seen_at: Mapped[datetime] = mapped_column(server_default=text("now()"))
    version: Mapped[str]
    ai_provider: Mapped[str]
    ai_model: Mapped[str]
    ai_available: Mapped[bool]
    ai_detail: Mapped[str]

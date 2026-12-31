from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from paperline.api.deps import Db, allow
from paperline.api.schemas import Cursor, Limit, NumberCursor, Page, PersonOut, page
from paperline.persistence.models import (
    ApprovalRequest,
    AuditEvent,
    NodeRun,
    Record,
    Run,
    StoredDocument,
    User,
    WebhookDestination,
    Workflow,
)
from paperline.security.permissions import Permission

router = APIRouter()


class AuditOut(BaseModel):
    id: int
    at: datetime
    actor: PersonOut | None
    action: str
    target_type: str
    target_id: UUID | None
    # The name as it is today. The details keep what was written at the time.
    target_name: str | None
    # Where to read more, for a run and for the approval in a run
    run_id: UUID | None
    details: dict[str, Any]


class RecordOut(BaseModel):
    id: UUID
    collection: str
    data: dict[str, Any]
    run_id: UUID
    created_at: datetime


@router.get("/audit-events", tags=["audit"])
def list_audit_events(
    db: Db,
    action: str | None = None,
    cursor: NumberCursor = None,
    limit: Limit = 50,
    _: User = allow(Permission.AUDIT_READ),
) -> Page[AuditOut]:
    """Newest first. `action` filters by the beginning, for example `user.`."""
    query = (
        select(AuditEvent, User)
        .outerjoin(User, User.id == AuditEvent.actor_id)
        .order_by(AuditEvent.id.desc())
        .limit(limit + 1)
    )
    if action:
        query = query.where(AuditEvent.action.startswith(action, autoescape=True))
    if cursor is not None:
        query = query.where(AuditEvent.id < cursor)
    rows = db.execute(query).all()
    names, runs = _targets(db, [event for event, _ in rows])
    items = [
        AuditOut(
            id=event.id,
            at=event.created_at,
            actor=PersonOut(id=actor.id, display_name=actor.display_name) if actor else None,
            action=event.action,
            target_type=event.target_type,
            target_id=event.target_id,
            target_name=names.get(event.target_id),
            run_id=runs.get(event.target_id),
            details=event.details,
        )
        for event, actor in rows
    ]
    return page(items, limit, items)


def _targets(
    db: Session, events: list[AuditEvent]
) -> tuple[dict[UUID | None, str], dict[UUID | None, UUID]]:
    """The names of the targets and the runs that they belong to."""

    def ids(target_type: str) -> list[UUID]:
        return [e.target_id for e in events if e.target_type == target_type and e.target_id]

    names: dict[UUID | None, str] = {}
    runs: dict[UUID | None, UUID] = {}
    for query in (
        select(User.id, User.display_name).where(User.id.in_(ids("user"))),
        select(Workflow.id, Workflow.name).where(Workflow.id.in_(ids("workflow"))),
        select(WebhookDestination.id, WebhookDestination.name).where(
            WebhookDestination.id.in_(ids("destination"))
        ),
        select(StoredDocument.id, StoredDocument.filename).where(
            StoredDocument.id.in_(ids("document"))
        ),
    ):
        names.update({target_id: name for target_id, name in db.execute(query)})
    for target_id, run_id, name in db.execute(
        select(Run.id, Run.id, Workflow.name)
        .join(Workflow, Workflow.id == Run.workflow_id)
        .where(Run.id.in_(ids("run")))
        .union_all(
            select(ApprovalRequest.id, Run.id, Workflow.name)
            .join(NodeRun, NodeRun.id == ApprovalRequest.node_run_id)
            .join(Run, Run.id == NodeRun.run_id)
            .join(Workflow, Workflow.id == Run.workflow_id)
            .where(ApprovalRequest.id.in_(ids("approval")))
        )
    ):
        names[target_id], runs[target_id] = name, run_id
    return names, runs


@router.get("/records", tags=["records"])
def list_records(
    db: Db,
    collection: str | None = None,
    cursor: Cursor = None,
    limit: Limit = 25,
    _: User = allow(Permission.RECORD_READ),
) -> Page[RecordOut]:
    """What the workflows saved, newest first."""
    query = (
        select(Record, NodeRun.run_id)
        .join(NodeRun, NodeRun.id == Record.node_run_id)
        .order_by(Record.id.desc())
        .limit(limit + 1)
    )
    if collection:
        query = query.where(Record.collection == collection)
    if cursor is not None:
        query = query.where(Record.id < cursor)
    items = [
        RecordOut(
            id=record.id,
            collection=record.collection,
            data=record.data,
            run_id=run_id,
            created_at=record.created_at,
        )
        for record, run_id in db.execute(query)
    ]
    return page(items, limit, items)


@router.get("/records/collections", tags=["records"])
def list_collections(db: Db, _: User = allow(Permission.RECORD_READ)) -> list[str]:
    return list(db.scalars(select(Record.collection).distinct().order_by(Record.collection)))

from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import select

from paperline.api.deps import Db, allow
from paperline.api.schemas import Cursor, Limit, NumberCursor, Page, PersonOut, page
from paperline.persistence.models import AuditEvent, NodeRun, Record, User
from paperline.security.permissions import Permission

router = APIRouter()


class AuditOut(BaseModel):
    id: int
    at: datetime
    actor: PersonOut | None
    action: str
    target_type: str
    target_id: UUID | None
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
    items = [
        AuditOut(
            id=event.id,
            at=event.created_at,
            actor=PersonOut(id=actor.id, display_name=actor.display_name) if actor else None,
            action=event.action,
            target_type=event.target_type,
            target_id=event.target_id,
            details=event.details,
        )
        for event, actor in db.execute(query)
    ]
    return page(items, limit, items)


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

from datetime import datetime, timedelta
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import func, select, text

from paperline import __version__
from paperline.api.deps import AppSettings, Db, allow
from paperline.domain.planner import NodeStatus
from paperline.engine.presence import SILENT_SECONDS
from paperline.persistence.models import NodeRun, StoredDocument, User, WorkerSeen
from paperline.security.permissions import Permission

router = APIRouter(prefix="/system", tags=["system"])


class WorkerOut(BaseModel):
    id: str
    version: str
    started_at: datetime
    last_seen_at: datetime
    # A lost worker stays in the list for a day. One that was stopped on purpose is removed.
    is_alive: bool
    is_busy: bool
    ai_provider: str
    ai_model: str
    ai_available: bool
    ai_detail: str


class Queue(BaseModel):
    # Due now, but no worker has taken them yet
    due: int
    oldest_due_seconds: float | None
    # Wait for their next attempt after a failure
    delayed: int
    running: int


class Storage(BaseModel):
    documents: int
    bytes: int


class SystemStatus(BaseModel):
    version: str
    database_version: str
    schema_revision: str
    workers: list[WorkerOut]
    queue: Queue
    storage: Storage
    # Addresses in the private network that webhooks may reach. Usually empty.
    private_webhook_hosts: list[str]


@router.get("/status")
def get_system_status(
    db: Db, settings: AppSettings, _: User = allow(Permission.SYSTEM_READ)
) -> SystemStatus:
    """What the API and the workers know about themselves. No setting and no secret is shown."""
    is_queued = NodeRun.status == NodeStatus.QUEUED
    is_due = NodeRun.available_at <= func.now()
    waiting_time: Any = func.extract("epoch", func.now() - NodeRun.available_at)
    due, oldest, delayed, running = db.execute(
        select(
            func.count().filter(is_queued, is_due),
            func.max(waiting_time).filter(is_queued, is_due),
            func.count().filter(is_queued, ~is_due),
            func.count().filter(NodeRun.status == NodeStatus.RUNNING),
        ).where(NodeRun.status.in_([NodeStatus.QUEUED, NodeStatus.RUNNING]))
    ).one()

    busy = (
        select(NodeRun.id)
        .where(NodeRun.status == NodeStatus.RUNNING, NodeRun.lease_owner == WorkerSeen.id)
        .exists()
    )
    is_alive = WorkerSeen.last_seen_at > func.now() - timedelta(seconds=SILENT_SECONDS)
    workers = db.execute(
        select(WorkerSeen, is_alive, busy).order_by(is_alive.desc(), WorkerSeen.started_at)
    )
    documents, size = db.execute(
        select(func.count(), func.coalesce(func.sum(StoredDocument.size_bytes), 0))
    ).one()
    return SystemStatus(
        version=__version__,
        database_version=db.execute(text("SHOW server_version")).scalar_one(),
        schema_revision=db.execute(text("SELECT version_num FROM alembic_version")).scalar_one(),
        workers=[
            WorkerOut(
                id=worker.id,
                version=worker.version,
                started_at=worker.started_at,
                last_seen_at=worker.last_seen_at,
                is_alive=alive,
                is_busy=alive and works,
                ai_provider=worker.ai_provider,
                ai_model=worker.ai_model,
                ai_available=worker.ai_available,
                ai_detail=worker.ai_detail,
            )
            for worker, alive, works in workers
        ],
        queue=Queue(due=due, oldest_due_seconds=oldest, delayed=delayed, running=running),
        storage=Storage(documents=documents, bytes=size),
        private_webhook_hosts=list(settings.webhook_allowed_private_hosts),
    )

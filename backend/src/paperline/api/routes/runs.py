import hashlib
from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Header, Response
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from paperline.api.deps import AppSettings, CurrentUser, Db, allow
from paperline.api.errors import ApiError, not_found
from paperline.api.routes.documents import DocumentOut, RunWithDocument, document_out, used_in
from paperline.api.routes.workflows import get_workflow_or_404
from paperline.api.schemas import (
    Body,
    Cursor,
    Limit,
    NumberCursor,
    Page,
    PersonOut,
    page,
)
from paperline.domain.graph import Graph
from paperline.domain.inputs import InvalidInput
from paperline.domain.planner import FINAL_RUN, RunStatus
from paperline.domain.trust import problems_of
from paperline.engine.results import canonical_json
from paperline.engine.runs import Refused, cancel_run, find_run, read_trigger_input, start_run
from paperline.persistence.audit import audit
from paperline.persistence.models import (
    AiCall,
    ApprovalRequest,
    NodeAttempt,
    NodeRun,
    Run,
    RunEvent,
    StoredDocument,
    User,
    Workflow,
    WorkflowVersion,
)
from paperline.security.permissions import Permission
from paperline.settings import Settings

router = APIRouter(tags=["runs"])

IdempotencyKey = Annotated[
    str,
    Header(description="Repeat the request with the same key to get the same run"),
    StringConstraints(min_length=8, max_length=100, pattern=r"^[\x21-\x7e]+$"),
]


class RunCreate(Body):
    input: dict[str, str | int | float | bool | None] = Field(default_factory=dict)
    document_id: UUID | None = None


class WorkflowRef(BaseModel):
    id: UUID
    name: str


class RunOut(BaseModel):
    id: UUID
    workflow: WorkflowRef
    version_number: int
    status: RunStatus
    started_by: PersonOut
    created_at: datetime
    finished_at: datetime | None
    error_code: str | None
    error_message: str | None
    error_node_id: str | None


class AiCallOut(BaseModel):
    provider: str
    model: str
    prompt_version: str
    status: str
    raw_response: str | None
    problem: str | None
    duration_ms: int
    input_tokens: int | None
    output_tokens: int | None


class AttemptOut(BaseModel):
    attempt_number: int
    outcome: str
    worker_id: str
    started_at: datetime
    finished_at: datetime | None
    error_code: str | None
    error_message: str | None
    ai_calls: list[AiCallOut]


class NodeRunOut(BaseModel):
    node_id: str
    name: str
    type: str
    status: str
    taken_port: str | None
    output: dict[str, Any] | None
    error_code: str | None
    error_message: str | None
    attempt_count: int
    max_attempts: int
    available_at: datetime | None
    started_at: datetime | None
    finished_at: datetime | None
    attempts: list[AttemptOut]
    approval_id: UUID | None


class RunDetail(RunOut):
    input: dict[str, Any]
    document: DocumentOut | None
    # Other runs with a file that has the same bytes
    same_document: list[RunWithDocument]
    rerun_of_id: UUID | None
    graph: Graph
    nodes: list[NodeRunOut]


class EventOut(BaseModel):
    id: int
    at: datetime
    level: str
    event_type: str
    node_id: str | None
    data: dict[str, Any]


def refused(error: Refused) -> ApiError:
    status = {"conflict": 409, "forbidden": 403}[error.kind]
    return ApiError(status, error.code, error.message)


def _run_out(run: Run, workflow: Workflow, version_number: int, user: User) -> RunOut:
    return RunOut(
        id=run.id,
        workflow=WorkflowRef(id=workflow.id, name=workflow.name),
        version_number=version_number,
        status=RunStatus(run.status),
        started_by=PersonOut(id=user.id, display_name=user.display_name),
        created_at=run.created_at,
        finished_at=run.finished_at,
        error_code=run.error_code,
        error_message=run.error_message,
        error_node_id=run.error_node_id,
    )


def _with_names() -> Any:
    return (
        select(Run, Workflow, WorkflowVersion.version_number, User)
        .join(Workflow, Workflow.id == Run.workflow_id)
        .join(WorkflowVersion, WorkflowVersion.id == Run.workflow_version_id)
        .join(User, User.id == Run.started_by)
    )


def _load(db: Session, run_id: UUID) -> RunOut:
    row = db.execute(_with_names().where(Run.id == run_id)).one_or_none()
    if row is None:
        raise not_found("This run")
    return _run_out(*row)


def _start(
    db: Session,
    settings: Settings,
    user: User,
    workflow_id: UUID,
    body: RunCreate,
    key: str,
    rerun_of_id: UUID | None = None,
) -> tuple[UUID, bool]:
    workflow = get_workflow_or_404(db, workflow_id)
    request = {"body": body.model_dump(mode="json"), "rerun_of": str(rerun_of_id)}
    request_hash = hashlib.sha256(canonical_json(request).encode()).digest()
    # Before all other checks. Their result can have changed since the first request, for example
    # because the run that it started is now the last one that the person may have.
    try:
        if existing := find_run(db, workflow_id, user.id, key, request_hash):
            return existing.id, False
    except Refused as error:
        raise refused(error) from error
    if workflow.archived_at is not None:
        raise ApiError(409, "WORKFLOW_ARCHIVED", "This workflow is archived.")
    version = db.scalar(
        select(WorkflowVersion)
        .where(WorkflowVersion.workflow_id == workflow_id)
        .order_by(WorkflowVersion.version_number.desc())
        .limit(1)
    )
    if version is None:
        raise ApiError(409, "NOT_PUBLISHED", "Publish the workflow before you start it.")

    graph = Graph.model_validate(version.graph)
    if problems_of(graph):
        # Only possible for a version that an older release has published with weaker rules.
        raise ApiError(
            409,
            "VERSION_NOT_SAFE",
            "This version could send a webhook without the approval that it needs. Open the draft,"
            " correct what the check reports and publish it again.",
        )
    try:
        output = read_trigger_input(db, graph, body.input, body.document_id)
    except InvalidInput as error:
        raise ApiError(
            422, "INVALID_INPUT", "The input is not valid.", issues=error.problems
        ) from error

    active = db.scalar(
        select(func.count())
        .select_from(Run)
        .where(Run.started_by == user.id, Run.status.not_in(FINAL_RUN))
    )
    if (active or 0) >= settings.max_active_runs_per_user:
        raise ApiError(
            429, "TOO_MANY_RUNS", "You have too many active runs. Wait until some have ended."
        )
    try:
        run, created = start_run(
            db,
            version,
            started_by=user.id,
            trigger_output=output,
            idempotency_key=key,
            request_hash=request_hash,
            document_id=body.document_id,
            rerun_of_id=rerun_of_id,
        )
    except Refused as error:
        raise refused(error) from error
    if created:
        audit(db, user.id, "run.started", "run", run.id, workflow_id=str(workflow_id))
        db.flush()
    return run.id, created


@router.post(
    "/workflows/{workflow_id}/runs",
    status_code=201,
    responses={200: {"description": "This key was already used: the existing run"}},
)
def create_run(
    workflow_id: UUID,
    body: RunCreate,
    response: Response,
    idempotency_key: IdempotencyKey,
    db: Db,
    settings: AppSettings,
    user: User = allow(Permission.RUN_START),
) -> RunOut:
    """Starts the latest published version."""
    run_id, created = _start(db, settings, user, workflow_id, body, idempotency_key)
    response.status_code = 201 if created else 200
    return _load(db, run_id)


@router.get("/runs")
def list_runs(
    db: Db,
    _: CurrentUser,
    status: RunStatus | None = None,
    workflow_id: UUID | None = None,
    cursor: Cursor = None,
    limit: Limit = 25,
) -> Page[RunOut]:
    """Newest first."""
    query = _with_names().order_by(Run.id.desc()).limit(limit + 1)
    if status is not None:
        query = query.where(Run.status == status)
    if workflow_id is not None:
        query = query.where(Run.workflow_id == workflow_id)
    if cursor is not None:
        query = query.where(Run.id < cursor)
    items = [_run_out(*row) for row in db.execute(query)]
    return page(items, limit, items)


def _attempts(db: Session, node_run_ids: list[UUID]) -> dict[UUID, list[AttemptOut]]:
    rows = db.scalars(
        select(NodeAttempt)
        .where(NodeAttempt.node_run_id.in_(node_run_ids))
        .order_by(NodeAttempt.attempt_number)
    ).all()
    calls: dict[UUID, list[AiCallOut]] = {}
    for call in db.scalars(
        select(AiCall)
        .where(AiCall.node_attempt_id.in_([row.id for row in rows]))
        .order_by(AiCall.position)
    ):
        calls.setdefault(call.node_attempt_id, []).append(
            AiCallOut.model_validate(call, from_attributes=True)
        )
    result: dict[UUID, list[AttemptOut]] = {}
    for row in rows:
        result.setdefault(row.node_run_id, []).append(
            AttemptOut(
                attempt_number=row.attempt_number,
                outcome=row.outcome,
                worker_id=row.worker_id,
                started_at=row.started_at,
                finished_at=row.finished_at,
                error_code=row.error_code,
                error_message=row.error_message,
                ai_calls=calls.get(row.id, []),
            )
        )
    return result


@router.get("/runs/{run_id}")
def get_run(run_id: UUID, db: Db, _: CurrentUser) -> RunDetail:
    summary = _load(db, run_id)
    run = db.get_one(Run, run_id)
    version = db.get_one(WorkflowVersion, run.workflow_version_id)
    graph = Graph.model_validate(version.graph)

    nodes = {n.node_id: n for n in db.scalars(select(NodeRun).where(NodeRun.run_id == run_id))}
    ids = [node.id for node in nodes.values()]
    attempts = _attempts(db, ids)
    document = db.get(StoredDocument, run.document_id) if run.document_id else None
    approvals = {
        node_run_id: approval_id
        for node_run_id, approval_id in db.execute(
            select(ApprovalRequest.node_run_id, ApprovalRequest.id).where(
                ApprovalRequest.node_run_id.in_(ids)
            )
        )
    }
    return RunDetail(
        **summary.model_dump(),
        input=run.input,
        document=document_out(document) if document else None,
        same_document=used_in(db, document.sha256, run_id) if document else [],
        rerun_of_id=run.rerun_of_id,
        graph=graph,
        nodes=[
            NodeRunOut(
                node_id=node.id,
                name=node.name,
                type=node.type,
                status=nodes[node.id].status,
                taken_port=nodes[node.id].taken_port,
                output=nodes[node.id].output,
                error_code=nodes[node.id].error_code,
                error_message=nodes[node.id].error_message,
                attempt_count=nodes[node.id].attempt_count,
                max_attempts=nodes[node.id].max_attempts,
                available_at=nodes[node.id].available_at,
                started_at=nodes[node.id].started_at,
                finished_at=nodes[node.id].finished_at,
                attempts=attempts.get(nodes[node.id].id, []),
                approval_id=approvals.get(nodes[node.id].id),
            )
            for node in graph.nodes
        ],
    )


@router.get("/runs/{run_id}/events")
def list_run_events(
    run_id: UUID, db: Db, _: CurrentUser, cursor: NumberCursor = None, limit: Limit = 100
) -> Page[EventOut]:
    """The execution log, oldest first."""
    if db.get(Run, run_id) is None:
        raise not_found("This run")
    query = (
        select(RunEvent, NodeRun.node_id)
        .outerjoin(NodeRun, NodeRun.id == RunEvent.node_run_id)
        .where(RunEvent.run_id == run_id)
        .order_by(RunEvent.id)
        .limit(limit + 1)
    )
    if cursor is not None:
        query = query.where(RunEvent.id > cursor)
    items = [
        EventOut(
            id=event.id,
            at=event.created_at,
            level=event.level,
            event_type=event.event_type,
            node_id=node_id,
            data=event.data,
        )
        for event, node_id in db.execute(query)
    ]
    return page(items, limit, items)


@router.post("/runs/{run_id}/cancel")
def cancel(run_id: UUID, db: Db, user: User = allow(Permission.RUN_START)) -> RunOut:
    """Takes effect at once. The result of a step that is being executed is discarded."""
    try:
        run = cancel_run(db, run_id)
    except Refused as error:
        raise refused(error) from error
    if run is None:
        raise not_found("This run")
    audit(db, user.id, "run.cancelled", "run", run.id)
    db.flush()
    return _load(db, run_id)


@router.post("/runs/{run_id}/rerun", status_code=201)
def rerun(
    run_id: UUID,
    response: Response,
    idempotency_key: IdempotencyKey,
    db: Db,
    settings: AppSettings,
    user: User = allow(Permission.RUN_START),
) -> RunOut:
    """Starts a new run with the same input and the latest version of the workflow."""
    old = db.get(Run, run_id)
    if old is None:
        raise not_found("This run")
    values = {} if old.document_id else old.input
    body = RunCreate(input=values, document_id=old.document_id)
    new_id, created = _start(db, settings, user, old.workflow_id, body, idempotency_key, old.id)
    response.status_code = 201 if created else 200
    return _load(db, new_id)

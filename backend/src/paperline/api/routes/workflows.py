from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Header, Response
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session

from paperline.api.deps import CurrentUser, Db, allow
from paperline.api.errors import ApiError, not_found
from paperline.api.schemas import Body, LongText, PersonOut, ShortText
from paperline.domain.graph import Graph
from paperline.domain.node_types import NODE_TYPES
from paperline.domain.validation import Issue, validate_graph
from paperline.persistence.audit import audit
from paperline.persistence.models import (
    Run,
    User,
    WebhookDestination,
    Workflow,
    WorkflowVersion,
)
from paperline.security.permissions import Permission
from paperline.templates import Template, load_templates

router = APIRouter(tags=["workflows"])


class NodeTypeOut(BaseModel):
    name: str
    title: str
    description: str
    group: str
    timeout_seconds: int
    max_attempts: int
    settings_schema: dict[str, Any]


class LastRun(BaseModel):
    id: UUID
    status: str
    created_at: datetime


class WorkflowOut(BaseModel):
    id: UUID
    name: str
    description: str
    latest_version: int | None
    has_unpublished_changes: bool
    trigger: str | None
    last_run: LastRun | None
    updated_at: datetime
    archived: bool


class WorkflowCreate(Body):
    name: ShortText
    description: LongText = ""
    graph: Graph | None = None


class WorkflowUpdate(Body):
    name: ShortText | None = None
    description: LongText | None = None
    archived: bool | None = None


class DraftOut(BaseModel):
    graph: Graph
    revision: int
    issues: list[Issue]


class PublishRequest(Body):
    revision: int
    note: LongText = ""


class VersionOut(BaseModel):
    id: UUID
    version_number: int
    note: str
    published_by: PersonOut
    created_at: datetime


class VersionDetail(VersionOut):
    graph: Graph


def get_workflow_or_404(db: Session, workflow_id: UUID, *, lock: bool = False) -> Workflow:
    workflow = db.get(Workflow, workflow_id, with_for_update=lock or None)
    if workflow is None:
        raise not_found("This workflow")
    return workflow


def _trigger(graph: dict[str, Any]) -> str | None:
    types = [node["type"] for node in graph["nodes"]]
    return next((t for t in types if t in NODE_TYPES and NODE_TYPES[t].is_trigger), None)


def _describe(db: Session, workflows: list[Workflow]) -> list[WorkflowOut]:
    ids = [workflow.id for workflow in workflows]
    versions = {
        version.workflow_id: version
        for version in db.scalars(
            select(WorkflowVersion)
            .ext(distinct_on(WorkflowVersion.workflow_id))
            .where(WorkflowVersion.workflow_id.in_(ids))
            .order_by(WorkflowVersion.workflow_id, WorkflowVersion.version_number.desc())
        )
    }
    runs = {
        run.workflow_id: run
        for run in db.scalars(
            select(Run)
            .ext(distinct_on(Run.workflow_id))
            .where(Run.workflow_id.in_(ids))
            .order_by(Run.workflow_id, Run.id.desc())
        )
    }
    result = []
    for workflow in workflows:
        version, run = versions.get(workflow.id), runs.get(workflow.id)
        published: Any = version.graph if version else workflow.draft_graph
        result.append(
            WorkflowOut(
                id=workflow.id,
                name=workflow.name,
                description=workflow.description,
                latest_version=version.version_number if version else None,
                has_unpublished_changes=version is None or version.graph != workflow.draft_graph,
                trigger=_trigger(published),
                last_run=LastRun(id=run.id, status=run.status, created_at=run.created_at)
                if run
                else None,
                updated_at=workflow.updated_at,
                archived=workflow.archived_at is not None,
            )
        )
    return result


@router.get("/node-types")
def list_node_types(_: CurrentUser) -> list[NodeTypeOut]:
    """The building blocks of a workflow, with a JSON Schema of their settings."""
    return [
        NodeTypeOut(
            name=kind.name,
            title=kind.title,
            description=kind.description,
            group=kind.group,
            timeout_seconds=kind.timeout_seconds,
            max_attempts=kind.max_attempts,
            settings_schema=kind.config.model_json_schema(),
        )
        for kind in NODE_TYPES.values()
    ]


@router.get("/workflow-templates")
def list_templates(_: User = allow(Permission.WORKFLOW_EDIT)) -> list[Template]:
    """Complete workflows to start from."""
    return load_templates()


@router.get("/workflows")
def list_workflows(db: Db, _: CurrentUser, archived: bool = False) -> list[WorkflowOut]:
    condition = Workflow.archived_at.is_not(None) if archived else Workflow.archived_at.is_(None)
    rows = db.scalars(select(Workflow).where(condition).order_by(func.lower(Workflow.name)))
    return _describe(db, list(rows))


@router.post("/workflows", status_code=201)
def create_workflow(
    body: WorkflowCreate, db: Db, user: User = allow(Permission.WORKFLOW_EDIT)
) -> WorkflowOut:
    workflow = Workflow(
        name=body.name,
        description=body.description,
        draft_graph=(body.graph or Graph()).model_dump(mode="json"),
        created_by=user.id,
    )
    db.add(workflow)
    db.flush()
    audit(db, user.id, "workflow.created", "workflow", workflow.id, name=body.name)
    return _describe(db, [workflow])[0]


@router.get("/workflows/{workflow_id}")
def get_workflow(workflow_id: UUID, db: Db, _: CurrentUser) -> WorkflowOut:
    return _describe(db, [get_workflow_or_404(db, workflow_id)])[0]


@router.patch("/workflows/{workflow_id}")
def update_workflow(
    workflow_id: UUID,
    body: WorkflowUpdate,
    db: Db,
    user: User = allow(Permission.WORKFLOW_EDIT),
) -> WorkflowOut:
    """An archived workflow cannot be started. Its history stays."""
    workflow = get_workflow_or_404(db, workflow_id, lock=True)
    changes = body.model_dump(exclude_none=True)
    if body.name is not None:
        workflow.name = body.name
    if body.description is not None:
        workflow.description = body.description
    if body.archived is not None:
        workflow.archived_at = func.now() if body.archived else None
    workflow.updated_at = func.now()
    audit(db, user.id, "workflow.updated", "workflow", workflow.id, **changes)
    db.flush()
    return _describe(db, [workflow])[0]


def _issues(db: Session, graph: Graph) -> list[Issue]:
    active = db.scalars(select(WebhookDestination.id).where(WebhookDestination.is_active))
    return validate_graph(graph, set(active))


def _draft(db: Session, workflow: Workflow, response: Response) -> DraftOut:
    graph = Graph.model_validate(workflow.draft_graph)
    response.headers["ETag"] = f'"{workflow.draft_revision}"'
    return DraftOut(graph=graph, revision=workflow.draft_revision, issues=_issues(db, graph))


def _check_revision(workflow: Workflow, revision: int) -> None:
    if workflow.draft_revision != revision:
        raise ApiError(
            412,
            "DRAFT_CHANGED",
            "Somebody else has changed this draft. Load it again before you save.",
        )


@router.get("/workflows/{workflow_id}/draft")
def get_draft(
    workflow_id: UUID, response: Response, db: Db, _: User = allow(Permission.WORKFLOW_EDIT)
) -> DraftOut:
    return _draft(db, get_workflow_or_404(db, workflow_id), response)


@router.put("/workflows/{workflow_id}/draft")
def save_draft(
    workflow_id: UUID,
    graph: Graph,
    response: Response,
    db: Db,
    if_match: Annotated[str, Header(description="The revision you edited, for example `3`")],
    user: User = allow(Permission.WORKFLOW_EDIT),
) -> DraftOut:
    """A draft can be saved with errors. The answer lists what is missing for publishing."""
    number = if_match.strip().removeprefix("W/").strip('"')
    if not number.isdecimal():
        raise ApiError(400, "INVALID_REVISION", "The If-Match header must be a revision.")
    workflow = get_workflow_or_404(db, workflow_id, lock=True)
    _check_revision(workflow, int(number))
    workflow.draft_graph = graph.model_dump(mode="json")
    workflow.draft_revision += 1
    workflow.updated_at = func.now()
    audit(db, user.id, "draft.saved", "workflow", workflow.id, revision=workflow.draft_revision)
    db.flush()
    return _draft(db, workflow, response)


@router.post("/workflows/{workflow_id}/draft/validate")
def validate_draft(
    workflow_id: UUID, graph: Graph, db: Db, _: User = allow(Permission.WORKFLOW_EDIT)
) -> list[Issue]:
    """Checks a graph without saving it."""
    get_workflow_or_404(db, workflow_id)
    return _issues(db, graph)


@router.post("/workflows/{workflow_id}/versions", status_code=201)
def publish_version(
    workflow_id: UUID,
    body: PublishRequest,
    db: Db,
    user: User = allow(Permission.WORKFLOW_PUBLISH),
) -> VersionOut:
    """Turns the draft into the next version. Runs that are active keep their version."""
    workflow = get_workflow_or_404(db, workflow_id, lock=True)
    _check_revision(workflow, body.revision)
    issues = _issues(db, Graph.model_validate(workflow.draft_graph))
    errors = [issue.model_dump() for issue in issues if issue.severity == "error"]
    if errors:
        raise ApiError(
            422, "WORKFLOW_INVALID", "The workflow has errors and cannot be published.",
            issues=errors,
        )  # fmt: skip
    latest = db.scalar(
        select(func.max(WorkflowVersion.version_number)).where(
            WorkflowVersion.workflow_id == workflow.id
        )
    )
    version = WorkflowVersion(
        workflow_id=workflow.id,
        version_number=(latest or 0) + 1,
        graph=workflow.draft_graph,
        note=body.note,
        published_by=user.id,
    )
    db.add(version)
    db.flush()
    audit(
        db, user.id, "workflow.published", "workflow", workflow.id, version=version.version_number
    )
    return _version(version, user)


def _version(version: WorkflowVersion, publisher: User) -> VersionOut:
    return VersionOut(
        id=version.id,
        version_number=version.version_number,
        note=version.note,
        published_by=PersonOut(id=publisher.id, display_name=publisher.display_name),
        created_at=version.created_at,
    )


@router.get("/workflows/{workflow_id}/versions")
def list_versions(workflow_id: UUID, db: Db, _: CurrentUser) -> list[VersionOut]:
    get_workflow_or_404(db, workflow_id)
    rows = db.execute(
        select(WorkflowVersion, User)
        .join(User, User.id == WorkflowVersion.published_by)
        .where(WorkflowVersion.workflow_id == workflow_id)
        .order_by(WorkflowVersion.version_number.desc())
    )
    return [_version(version, publisher) for version, publisher in rows]


@router.get("/workflows/{workflow_id}/versions/{number}")
def get_version(workflow_id: UUID, number: int, db: Db, _: CurrentUser) -> VersionDetail:
    row = db.execute(
        select(WorkflowVersion, User)
        .join(User, User.id == WorkflowVersion.published_by)
        .where(WorkflowVersion.workflow_id == workflow_id, WorkflowVersion.version_number == number)
    ).one_or_none()
    if row is None:
        raise not_found("This version")
    version, publisher = row
    return VersionDetail(
        **_version(version, publisher).model_dump(), graph=Graph.model_validate(version.graph)
    )

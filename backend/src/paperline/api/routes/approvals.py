import json
from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, Field, StringConstraints, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session, aliased

from paperline.api.deps import Db, allow
from paperline.api.errors import not_found
from paperline.api.routes.destinations import origin_of
from paperline.api.routes.documents import DocumentOut, document_out
from paperline.api.routes.runs import WorkflowRef, refused
from paperline.api.schemas import Body, Cursor, Limit, LongText, Page, PersonOut, page
from paperline.domain.graph import Graph, Topology
from paperline.domain.node_types import Approval, SaveRecord, SendWebhook
from paperline.domain.planner import NodeStatus
from paperline.domain.trust import check_behind, depends_on_ai, is_proposal, steps_of
from paperline.engine.repeats import MOST_SHOWN, Effect, find_similar
from paperline.engine.runs import Refused, decide_approval
from paperline.persistence.audit import audit
from paperline.persistence.models import (
    ApprovalRequest,
    NodeRun,
    Run,
    StoredDocument,
    User,
    WebhookDestination,
    Workflow,
    WorkflowVersion,
)
from paperline.security.permissions import Permission

router = APIRouter(prefix="/approvals", tags=["approvals"])


class ApprovalOut(BaseModel):
    id: UUID
    status: Literal["pending", "approved", "rejected", "cancelled"]
    step: str
    workflow: WorkflowRef
    run_id: UUID
    started_by: PersonOut
    created_at: datetime
    decided_by: PersonOut | None
    decided_at: datetime | None
    # False for a run that the user started, if the workflow does not allow self-approval.
    can_decide: bool


class ShownValue(BaseModel):
    key: str
    label: str
    value: Any
    # True if a model proposed the value, so that the page can mark it.
    from_ai: bool
    # Also true for the result of a rule or a branch that looked at a proposal.
    depends_on_ai: bool
    # The result of a step "Check rules" that found something wrong.
    failed_check: bool


class Consequence(BaseModel):
    step: str
    kind: Literal["record", "webhook"]
    # The collection, or the name and the host of the destination.
    target: str


class SimilarRequest(BaseModel):
    """A request in another run with the same document, or with the same identifying values."""

    approval_id: UUID
    run_id: UUID
    workflow: str
    status: Literal["pending", "approved", "rejected"]
    created_at: datetime
    decided_by: PersonOut | None
    decided_at: datetime | None
    same_document: bool
    same_values: bool
    effects: list[Effect]
    # It was approved and had an effect, or still can have one.
    needs_confirmation: bool


class ApprovalDetail(ApprovalOut):
    # What the workflow can do after each decision, so that nobody decides without knowing it.
    consequences: list[Consequence]
    consequences_of_rejection: list[Consequence]
    similar: list[SimilarRequest]
    # Keys of the values that identify the case. `None` for `compared` if the workflow names none,
    # `False` if one of them is missing, so that only the document could be compared.
    unique_by: list[str]
    compared: bool | None
    instructions: str
    comment: str
    fields: list[ShownValue]
    payload_hash: str
    document: DocumentOut | None
    # The text that the workflow read, as an accessible alternative to the original file.
    document_text: str | None


class Decision(Body):
    decision: Literal["approved", "rejected"]
    # The hash of the request that was on the screen. It ties the decision to these values.
    payload_hash: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
    comment: LongText = ""
    # The earlier requests with `needs_confirmation` that the approver has seen and checked.
    confirmed_repeats: list[UUID] = Field(default_factory=list, max_length=1000)

    @model_validator(mode="after")
    def explain_rejection(self) -> "Decision":
        if self.decision == "rejected" and not self.comment:
            raise ValueError("Explain why you reject the request.")
        return self


_Decider = aliased(User)


def _query() -> Any:
    return (
        select(ApprovalRequest, NodeRun.node_id, Run, Workflow, WorkflowVersion, User, _Decider)
        .join(NodeRun, NodeRun.id == ApprovalRequest.node_run_id)
        .join(Run, Run.id == NodeRun.run_id)
        .join(Workflow, Workflow.id == Run.workflow_id)
        .join(WorkflowVersion, WorkflowVersion.id == Run.workflow_version_id)
        .join(User, User.id == Run.started_by)
        .outerjoin(_Decider, _Decider.id == ApprovalRequest.decided_by)
    )


def _out(row: Any, user: User) -> ApprovalOut:
    approval, node_id, run, workflow, version, starter, decider = row
    graph = Graph.model_validate(version.graph)
    return ApprovalOut(
        id=approval.id,
        status=approval.status,
        step=next(node.name for node in graph.nodes if node.id == node_id),
        workflow=WorkflowRef(id=workflow.id, name=workflow.name),
        run_id=run.id,
        started_by=PersonOut(id=starter.id, display_name=starter.display_name),
        created_at=approval.created_at,
        decided_by=PersonOut(id=decider.id, display_name=decider.display_name) if decider else None,
        decided_at=approval.decided_at,
        can_decide=approval.status == "pending"
        and (approval.allow_self_approval or run.started_by != user.id),
    )


@router.get("")
def list_approvals(
    db: Db,
    state: Literal["pending", "closed"] = "pending",
    cursor: Cursor = None,
    limit: Limit = 25,
    user: User = allow(Permission.APPROVAL_DECIDE),
) -> Page[ApprovalOut]:
    """Pending requests start with the oldest one, closed requests with the newest one."""
    query = _query().limit(limit + 1)
    if state == "pending":
        query = query.where(ApprovalRequest.status == "pending").order_by(ApprovalRequest.id)
        if cursor is not None:
            query = query.where(ApprovalRequest.id > cursor)
    else:
        query = query.where(ApprovalRequest.status != "pending").order_by(ApprovalRequest.id.desc())
        if cursor is not None:
            query = query.where(ApprovalRequest.id < cursor)
    items = [_out(row, user) for row in db.execute(query)]
    return page(items, limit, items)


def _similar(db: Session, approval: ApprovalRequest, run: Run) -> list[SimilarRequest]:
    result = []
    found = find_similar(db, approval, run)
    # All that have to be confirmed, however many. Of the others, only the latest ones.
    must = [item for item in found if item.needs_confirmation]
    others = [item for item in found if not item.needs_confirmation]
    for item in must + others[: max(0, MOST_SHOWN - len(must))]:
        decider = db.get(User, item.approval.decided_by) if item.approval.decided_by else None
        result.append(
            SimilarRequest(
                approval_id=item.approval.id,
                run_id=item.run.id,
                workflow=db.get_one(Workflow, item.run.workflow_id).name,
                status=item.approval.status,
                created_at=item.approval.created_at,
                decided_by=PersonOut(id=decider.id, display_name=decider.display_name)
                if decider
                else None,
                decided_at=item.approval.decided_at,
                same_document=item.same_document,
                same_values=item.same_values,
                effects=list(item.effects),
                needs_confirmation=item.needs_confirmation,
            )
        )
    return result


def _consequences(db: Session, graph: Graph, node_id: str, port: str) -> list[Consequence]:
    topology = Topology((node.id for node in graph.nodes), graph.edges)
    first = {edge.target for edge in topology.outgoing[node_id] if edge.port == port}
    after = first | topology.reachable_from(first)
    result = []
    for node in graph.nodes:
        if node.id not in after:
            continue
        if node.type == "record.save":
            config = SaveRecord.model_validate(node.config)
            result.append(Consequence(step=node.name, kind="record", target=config.collection))
        elif node.type == "webhook.send":
            destination = db.get(
                WebhookDestination, SendWebhook.model_validate(node.config).destination_id
            )
            target = f"{destination.name}, {origin_of(destination.url)}" if destination else ""
            result.append(Consequence(step=node.name, kind="webhook", target=target))
    return result


def _detail(db: Db, approval_id: UUID, user: User) -> ApprovalDetail:
    row = db.execute(_query().where(ApprovalRequest.id == approval_id)).one_or_none()
    if row is None:
        raise not_found("This request")
    approval, node_id, run, _, version, *_ = row
    graph = Graph.model_validate(version.graph)
    steps = steps_of(graph)
    _, config = steps[node_id]
    assert isinstance(config, Approval)
    sources = {field.key: field.value for field in config.fields}
    document = db.get(StoredDocument, run.document_id) if run.document_id else None
    failed_checks = set(
        db.scalars(
            select(NodeRun.node_id).where(
                NodeRun.run_id == run.id,
                NodeRun.node_type == "validate",
                NodeRun.taken_port == "invalid",
            )
        )
    )
    read = db.scalar(
        select(NodeRun.output).where(
            NodeRun.run_id == run.id,
            NodeRun.node_type == "document.read",
            NodeRun.status == NodeStatus.SUCCEEDED,
        )
    )
    return ApprovalDetail(
        **_out(row, user).model_dump(),
        instructions=approval.instructions,
        comment=approval.comment,
        fields=[
            ShownValue(
                **field,
                from_ai=is_proposal(steps, sources[field["key"]]),
                depends_on_ai=depends_on_ai(steps, sources[field["key"]]),
                failed_check=check_behind(steps, sources[field["key"]]) in failed_checks,
            )
            for field in json.loads(approval.payload)["fields"]
        ],
        consequences=_consequences(db, graph, node_id, "approved"),
        consequences_of_rejection=_consequences(db, graph, node_id, "rejected"),
        similar=_similar(db, approval, run),
        unique_by=config.unique_by,
        compared=approval.case_key is not None if config.unique_by else None,
        payload_hash=approval.payload_hash.hex(),
        document=document_out(document) if document else None,
        document_text=str(read["text"]) if read else None,
    )


@router.get("/{approval_id}")
def get_approval(
    approval_id: UUID, db: Db, user: User = allow(Permission.APPROVAL_DECIDE)
) -> ApprovalDetail:
    return _detail(db, approval_id, user)


@router.post("/{approval_id}/decision")
def decide(
    approval_id: UUID, body: Decision, db: Db, user: User = allow(Permission.APPROVAL_DECIDE)
) -> ApprovalDetail:
    """Approves or rejects exactly the values that belong to `payload_hash`."""
    try:
        approval = decide_approval(
            db,
            approval_id,
            user=user,
            decision=body.decision,
            payload_hash=body.payload_hash,
            comment=body.comment,
            confirmed_repeats=body.confirmed_repeats,
        )
    except Refused as error:
        raise refused(error) from error
    if approval is None:
        raise not_found("This request")
    audit(db, user.id, f"approval.{body.decision}", "approval", approval_id, hash=body.payload_hash)
    db.flush()
    return _detail(db, approval_id, user)

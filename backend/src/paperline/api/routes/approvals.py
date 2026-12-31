import json
from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, StringConstraints, model_validator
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


class Consequence(BaseModel):
    step: str
    kind: Literal["record", "webhook"]
    # The collection, or the name and the host of the destination.
    target: str


class ApprovalDetail(ApprovalOut):
    # What the workflow can do after "approved", so that nobody approves without knowing it.
    consequences: list[Consequence]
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


def _fields_from_ai(graph: Graph, node_id: str) -> set[str]:
    types = {node.id: node.type for node in graph.nodes}
    config = next(node.config for node in graph.nodes if node.id == node_id)
    return {
        field.key
        for field in Approval.model_validate(config).fields
        if types[field.value.node_id].startswith("ai.")
    }


def _consequences(db: Session, graph: Graph, node_id: str) -> list[Consequence]:
    topology = Topology((node.id for node in graph.nodes), graph.edges)
    first = {edge.target for edge in topology.outgoing[node_id] if edge.port == "approved"}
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
    from_ai = _fields_from_ai(graph, node_id)
    document = db.get(StoredDocument, run.document_id) if run.document_id else None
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
            ShownValue(**field, from_ai=field["key"] in from_ai)
            for field in json.loads(approval.payload)["fields"]
        ],
        consequences=_consequences(db, graph, node_id),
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
        )
    except Refused as error:
        raise refused(error) from error
    if approval is None:
        raise not_found("This request")
    audit(db, user.id, f"approval.{body.decision}", "approval", approval_id, hash=body.payload_hash)
    db.flush()
    return _detail(db, approval_id, user)

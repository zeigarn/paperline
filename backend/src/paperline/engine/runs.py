"""What people can do with runs: start, cancel, and decide an approval."""

import json
from collections.abc import Collection, Mapping
from typing import Literal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from paperline.domain.graph import Graph
from paperline.domain.inputs import InvalidInput, read_input
from paperline.domain.node_types import NODE_TYPES, ManualTrigger
from paperline.domain.planner import FINAL_RUN, NodeStatus, RunStatus
from paperline.engine.repeats import find_similar, lock_case
from paperline.engine.transitions import (
    cancel,
    continue_run,
    lock_node,
    lock_run,
    log,
    resume_after_decision,
)
from paperline.persistence.models import (
    ApprovalRequest,
    NodeRun,
    Run,
    StoredDocument,
    User,
    WorkflowVersion,
)


class Refused(Exception):
    """The request is understood, but the current state or a rule does not allow it."""

    def __init__(self, code: str, message: str, kind: Literal["conflict", "forbidden"]) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.kind = kind


def read_trigger_input(
    session: Session, graph: Graph, data: Mapping[str, object], document_id: UUID | None
) -> dict[str, object]:
    """Checks what a person entered. The result is the output of the trigger node.

    Raises InvalidInput with one entry per problem.
    """
    trigger = next(node for node in graph.nodes if NODE_TYPES[node.type].is_trigger)
    needs_document = trigger.type == "trigger.document"
    config = ManualTrigger() if needs_document else ManualTrigger.model_validate(trigger.config)
    problems: list[dict[str, object]] = []
    result: dict[str, object] = {}
    try:
        result = dict(read_input(config, data))
    except InvalidInput as error:
        problems = error.problems
    document = session.get(StoredDocument, document_id) if document_id else None
    if needs_document and document is None:
        problems.append({"path": ["document_id"], "message": "Upload a document first."})
    elif not needs_document and document_id is not None:
        problems.append({"path": ["document_id"], "message": "The workflow uses no document."})
    if problems:
        raise InvalidInput(problems)
    if document is not None:
        result |= {"filename": document.filename, "sha256": document.sha256.hex()}
    return result


def find_run(
    session: Session, workflow_id: UUID, started_by: UUID, idempotency_key: str, request_hash: bytes
) -> Run | None:
    """The run that this request has already started."""
    found = session.scalar(
        select(Run).where(
            Run.workflow_id == workflow_id,
            Run.started_by == started_by,
            Run.idempotency_key == idempotency_key,
        )
    )
    if found is not None and found.request_hash != request_hash:
        raise Refused(
            "IDEMPOTENCY_KEY_REUSED",
            "This idempotency key was already used for a different request.",
            "conflict",
        )
    return found


def start_run(
    session: Session,
    version: WorkflowVersion,
    *,
    started_by: UUID,
    trigger_output: Mapping[str, object],
    idempotency_key: str,
    request_hash: bytes,
    document_id: UUID | None = None,
    rerun_of_id: UUID | None = None,
) -> tuple[Run, bool]:
    """Creates the run with all its nodes. Returns the existing run for a repeated request.

    The unique constraint decides, not a query before the insert: two identical requests at the same
    time would both find nothing.
    """
    run_id = session.scalar(
        insert(Run)
        .values(
            workflow_id=version.workflow_id,
            workflow_version_id=version.id,
            status=RunStatus.RUNNING,
            input=dict(trigger_output),
            started_by=started_by,
            idempotency_key=idempotency_key,
            request_hash=request_hash,
            document_id=document_id,
            rerun_of_id=rerun_of_id,
        )
        .on_conflict_do_nothing(
            index_elements=[Run.workflow_id, Run.started_by, Run.idempotency_key]
        )
        .returning(Run.id)
    )
    if run_id is None:
        existing = find_run(session, version.workflow_id, started_by, idempotency_key, request_hash)
        assert existing is not None
        return existing, False

    graph = Graph.model_validate(version.graph)
    for node in graph.nodes:
        kind = NODE_TYPES[node.type]
        done = kind.is_trigger
        session.add(
            NodeRun(
                run_id=run_id,
                node_id=node.id,
                node_type=node.type,
                status=NodeStatus.SUCCEEDED if done else NodeStatus.PENDING,
                taken_port="out" if done else None,
                output=dict(trigger_output) if done else None,
                started_at=func.now() if done else None,
                finished_at=func.now() if done else None,
                max_attempts=node.max_attempts or kind.max_attempts,
                timeout_seconds=node.timeout_seconds or kind.timeout_seconds,
            )
        )
    run = lock_run(session, run_id)
    assert run is not None
    log(session, run_id, "run_started", data={"version": version.version_number})
    continue_run(session, run, graph)
    return run, True


def cancel_run(session: Session, run_id: UUID) -> Run | None:
    run = lock_run(session, run_id)
    if run is None:
        return None
    if RunStatus(run.status) in FINAL_RUN:
        raise Refused("RUN_FINISHED", "This run has already ended.", "conflict")
    cancel(session, run)
    return run


def decide_approval(
    session: Session,
    approval_id: UUID,
    *,
    user: User,
    decision: Literal["approved", "rejected"],
    payload_hash: str,
    comment: str,
    confirmed_repeats: Collection[UUID] = (),
) -> ApprovalRequest | None:
    """Records a decision about exactly the payload that the approver saw, and continues the run."""
    found = session.execute(
        select(NodeRun.id, NodeRun.run_id)
        .join(ApprovalRequest, ApprovalRequest.node_run_id == NodeRun.id)
        .where(ApprovalRequest.id == approval_id)
    ).one_or_none()
    if found is None:
        return None
    node_run_id, run_id = found
    run = lock_run(session, run_id)
    node = lock_node(session, node_run_id)
    assert run is not None
    # Read only now: another approver may have decided while this request waited for the lock.
    approval = session.get_one(ApprovalRequest, approval_id, populate_existing=True)

    if approval.status != "pending" or node.status != NodeStatus.WAITING:
        raise Refused("ALREADY_DECIDED", "This request is no longer open.", "conflict")
    if run.started_by == user.id and not approval.allow_self_approval:
        raise Refused(
            "SELF_APPROVAL",
            "You started this run, so somebody else has to decide.",
            "forbidden",
        )
    if approval.payload_hash.hex() != payload_hash:
        raise Refused(
            "PAYLOAD_MISMATCH",
            "The decision does not belong to the values of this request. Load it again.",
            "conflict",
        )

    repeats: list[str] = []
    if decision == "approved":
        repeats = _confirm_repeats(session, approval, run, confirmed_repeats, comment)

    approval.status = decision
    approval.decided_by = user.id
    approval.decided_at = func.now()
    approval.comment = comment
    data: dict[str, object] = {"decision": decision, "by": str(user.id), "hash": payload_hash}
    if repeats:
        data["confirmed_repeats"] = repeats
    log(session, run_id, "approval_decided", node=node, data=data)
    output = {
        "decision": decision,
        "decided_by": user.display_name,
        "comment": comment,
        "values": approved_values(approval.payload),
    }
    resume_after_decision(session, run, node, output, decision)
    return approval


def _confirm_repeats(
    session: Session,
    approval: ApprovalRequest,
    run: Run,
    confirmed: Collection[UUID],
    comment: str,
) -> list[str]:
    """Refuses to approve a case a second time, unless the approver knows about the first time."""
    lock_case(session, approval, run)
    # After the lock: this sees what the other approver has decided a moment ago.
    earlier = {
        item.approval.id for item in find_similar(session, approval, run) if item.needs_confirmation
    }
    if not earlier <= set(confirmed):
        raise Refused(
            "REPEATED_CASE",
            "The same case was approved before. Load the request again and check the earlier one.",
            "conflict",
        )
    if earlier and not comment:
        raise Refused(
            "REPEAT_NEEDS_REASON",
            "Say in the comment why the same case is approved again.",
            "conflict",
        )
    return sorted(str(item) for item in earlier)


def approved_values(payload: str) -> dict[str, object]:
    return {field["key"]: field["value"] for field in json.loads(payload)["fields"]}

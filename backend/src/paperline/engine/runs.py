"""What people can do with runs: start, cancel, and decide an approval."""

import json
from collections.abc import Mapping
from typing import Literal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from paperline.domain.graph import Graph
from paperline.domain.node_types import NODE_TYPES
from paperline.domain.planner import FINAL_RUN, NodeStatus, RunStatus
from paperline.engine.transitions import (
    cancel,
    continue_run,
    lock_node,
    lock_run,
    log,
    resume_after_decision,
)
from paperline.persistence.models import ApprovalRequest, NodeRun, Run, User, WorkflowVersion


class Refused(Exception):
    """The request is understood, but the current state or a rule does not allow it."""

    def __init__(self, code: str, message: str, kind: Literal["conflict", "forbidden"]) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.kind = kind


def start_run(
    session: Session,
    version: WorkflowVersion,
    *,
    started_by: UUID,
    trigger_output: Mapping[str, object],
    idempotency_key: str,
    request_hash: bytes,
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
            rerun_of_id=rerun_of_id,
        )
        .on_conflict_do_nothing(
            index_elements=[Run.workflow_id, Run.started_by, Run.idempotency_key]
        )
        .returning(Run.id)
    )
    if run_id is None:
        existing = session.scalars(
            select(Run).where(
                Run.workflow_id == version.workflow_id,
                Run.started_by == started_by,
                Run.idempotency_key == idempotency_key,
            )
        ).one()
        if existing.request_hash != request_hash:
            raise Refused(
                "IDEMPOTENCY_KEY_REUSED",
                "This idempotency key was already used for a different request.",
                "conflict",
            )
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

    approval.status = decision
    approval.decided_by = user.id
    approval.decided_at = func.now()
    approval.comment = comment
    data: dict[str, object] = {"decision": decision, "by": str(user.id), "hash": payload_hash}
    log(session, run_id, "approval_decided", node=node, data=data)
    output = {
        "decision": decision,
        "decided_by": user.display_name,
        "comment": comment,
        "values": approved_values(approval.payload),
    }
    resume_after_decision(session, run, node, output, decision)
    return approval


def approved_values(payload: str) -> dict[str, object]:
    return {field["key"]: field["value"] for field in json.loads(payload)["fields"]}

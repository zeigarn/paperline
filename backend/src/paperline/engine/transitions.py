"""Every change of the state of a run. All functions work inside the transaction of the caller.

Lock order: first the run, then its nodes. The claim and the renewal of a lease touch only one node
row and never the run, so there is no cycle of locks. The run lock is FOR NO KEY UPDATE: inserting
a log row with a foreign key to the run is not blocked by it.
"""

import random
from collections.abc import Mapping
from datetime import timedelta
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from paperline.domain.graph import Graph
from paperline.domain.node_types import NODE_TYPES
from paperline.domain.planner import (
    FINAL_NODE,
    FINAL_RUN,
    NodeState,
    NodeStatus,
    RunStatus,
    advance,
    run_status,
)
from paperline.domain.retry import Failure, retry_delay
from paperline.engine.results import Completed, WaitForApproval
from paperline.persistence.models import (
    ApprovalRequest,
    NodeAttempt,
    NodeRun,
    Record,
    Run,
    RunEvent,
    WorkflowVersion,
)

_ACTIVE_NODE = [status for status in NodeStatus if status not in FINAL_NODE]
TECHNICAL_FAILURES = frozenset({"INTERNAL_ERROR", "WORKER_LOST"})
_NO_LEASE = {"lease_token": None, "lease_owner": None, "lease_expires_at": None}


def lock_run(session: Session, run_id: UUID) -> Run | None:
    """Serialises all state changes of one run."""
    return session.scalar(
        select(Run)
        .where(Run.id == run_id)
        .with_for_update(key_share=True)
        .execution_options(populate_existing=True)
    )


def lock_node(session: Session, node_run_id: UUID) -> NodeRun:
    return session.scalars(
        select(NodeRun)
        .where(NodeRun.id == node_run_id)
        .with_for_update(key_share=True)
        .execution_options(populate_existing=True)
    ).one()


def log(
    session: Session,
    run_id: UUID,
    event_type: str,
    *,
    node: NodeRun | None = None,
    level: str = "info",
    data: Mapping[str, object] | None = None,
) -> None:
    session.add(
        RunEvent(
            run_id=run_id,
            node_run_id=node.id if node else None,
            level=level,
            event_type=event_type,
            data=dict(data or {}),
        )
    )


def _graph(session: Session, run: Run) -> Graph:
    version = session.get_one(WorkflowVersion, run.workflow_version_id)
    return Graph.model_validate(version.graph)


def _states(session: Session, run_id: UUID) -> dict[str, NodeState]:
    rows = session.execute(
        select(NodeRun.node_id, NodeRun.status, NodeRun.taken_port).where(NodeRun.run_id == run_id)
    )
    return {node_id: NodeState(NodeStatus(status), port) for node_id, status, port in rows}


def continue_run(session: Session, run: Run, graph: Graph | None = None) -> None:
    """Starts or skips the nodes that became ready, and updates the status of the run."""
    session.flush()
    states = _states(session, run.id)
    plan = advance(graph or _graph(session, run), states)
    if plan.queue:
        session.execute(
            update(NodeRun)
            .where(NodeRun.run_id == run.id, NodeRun.node_id.in_(plan.queue))
            .values(status=NodeStatus.QUEUED, available_at=func.now())
        )
        states |= {node: NodeState(NodeStatus.QUEUED) for node in plan.queue}
    if plan.skip:
        session.execute(
            update(NodeRun)
            .where(NodeRun.run_id == run.id, NodeRun.node_id.in_(plan.skip))
            .values(status=NodeStatus.SKIPPED, finished_at=func.now())
        )
        states |= {node: NodeState(NodeStatus.SKIPPED) for node in plan.skip}
        log(session, run.id, "nodes_skipped", data={"nodes": list(plan.skip)})
    _set_run_status(session, run, run_status(states))


def _set_run_status(session: Session, run: Run, status: RunStatus) -> None:
    if run.status == status:
        return
    run.status = status
    if status in FINAL_RUN:
        run.finished_at = func.now()
        level = "info" if status is RunStatus.SUCCEEDED else "warning"
        log(session, run.id, f"run_{status}", level=level)


def _close_attempt(
    session: Session, node: NodeRun, outcome: str, failure: Failure | None = None
) -> None:
    session.execute(
        update(NodeAttempt)
        .where(
            NodeAttempt.node_run_id == node.id,
            NodeAttempt.attempt_number == node.attempt_count,
            NodeAttempt.outcome == "running",
        )
        .values(
            outcome=outcome,
            finished_at=func.now(),
            error_code=failure.code if failure else None,
            error_message=failure.message if failure else None,
        )
    )


def _release(node: NodeRun) -> None:
    node.lease_token = None
    node.lease_owner = None
    node.lease_expires_at = None


def complete(session: Session, run: Run, node: NodeRun, result: Completed) -> None:
    """The result of the current attempt becomes the result of the node."""
    output: dict[str, object] = dict(result.output)
    if result.record is not None:
        # In the same transaction as the node result: either both exist or none.
        record = Record(
            node_run_id=node.id,
            collection=result.record.collection,
            data=dict(result.record.data),
        )
        session.add(record)
        session.flush()
        output["record_id"] = str(record.id)
    _close_attempt(session, node, "succeeded")
    _release(node)
    _succeed(session, run, node, output, result.port)


def _succeed(
    session: Session,
    run: Run,
    node: NodeRun,
    output: Mapping[str, object],
    port: str,
    problem: Failure | None = None,
) -> None:
    node.status = NodeStatus.SUCCEEDED
    node.taken_port = port
    node.output = dict(output)
    node.error_code = problem.code if problem else None
    node.error_message = problem.message if problem else None
    node.finished_at = func.now()
    data: dict[str, object] = {"port": port}
    if problem:
        data |= {"code": problem.code, "message": problem.message}
    log(
        session,
        run.id,
        "node_succeeded",
        node=node,
        level="warning" if problem else "info",
        data=data,
    )
    continue_run(session, run)


def wait_for_approval(session: Session, run: Run, node: NodeRun, wait: WaitForApproval) -> None:
    """The node gives back its worker. It can now wait for weeks and survives every restart."""
    session.add(
        ApprovalRequest(
            node_run_id=node.id,
            instructions=wait.instructions,
            payload=wait.payload,
            payload_hash=wait.payload_hash,
            allow_self_approval=wait.allow_self_approval,
            case_key=wait.case_key,
        )
    )
    _close_attempt(session, node, "waiting")
    _release(node)
    node.status = NodeStatus.WAITING
    log(session, run.id, "approval_requested", node=node, data={"hash": wait.payload_hash.hex()})
    continue_run(session, run)


def resume_after_decision(
    session: Session, run: Run, node: NodeRun, output: Mapping[str, object], port: str
) -> None:
    _succeed(session, run, node, output, port)


def fail_attempt(
    session: Session,
    run: Run,
    node: NodeRun,
    failure: Failure,
    rng: random.Random,
    *,
    outcome: str = "failed",
) -> None:
    """Repeats the node later, or fails it together with the run."""
    # Loaded first: a query after the changes below would write a half-changed row.
    graph = _graph(session, run)
    _close_attempt(session, node, outcome, failure)
    _release(node)
    node.error_code = failure.code
    node.error_message = failure.message
    delay = retry_delay(failure, node.attempt_count, node.max_attempts, rng)
    data: dict[str, object] = {
        "code": failure.code,
        "message": failure.message,
        "attempt": node.attempt_count,
    }
    if delay is not None:
        node.status = NodeStatus.QUEUED
        node.available_at = func.now() + delay
        data["next_attempt_in_seconds"] = round(delay / timedelta(seconds=1), 1)
        log(session, run.id, "node_will_retry", node=node, level="warning", data=data)
        continue_run(session, run, graph)
        return

    if (port := _fallback_port(graph, node, failure)) is not None:
        _succeed(session, run, node, {}, port, failure)
        return

    node.status = NodeStatus.FAILED
    node.finished_at = func.now()
    log(session, run.id, "node_failed", node=node, level="error", data=data)
    session.flush()
    _stop_active_nodes(session, run)
    run.error_code = failure.code
    run.error_message = failure.message
    run.error_node_id = node.node_id
    _set_run_status(session, run, RunStatus.FAILED)


def _fallback_port(graph: Graph, node: NodeRun, failure: Failure) -> str | None:
    """An AI node that gives up can go on with its second port, if somebody connected it.

    Defects and lost workers are not a kind of AI answer. They always fail the run.
    """
    port = NODE_TYPES[node.node_type].fallback_port
    connected = any(e.source == node.node_id and e.port == port for e in graph.edges)
    return port if connected and failure.code not in TECHNICAL_FAILURES else None


def cancel(session: Session, run: Run) -> None:
    """Takes effect at once. A worker that still executes a node loses its lease."""
    _stop_active_nodes(session, run)
    _set_run_status(session, run, RunStatus.CANCELLED)


def _stop_active_nodes(session: Session, run: Run) -> None:
    # If a worker claims a node at this moment, the update waits for it and then sees "running".
    stopped = session.scalars(
        update(NodeRun)
        .where(NodeRun.run_id == run.id, NodeRun.status.in_(_ACTIVE_NODE))
        .values(status=NodeStatus.CANCELLED, finished_at=func.now(), **_NO_LEASE)
        .returning(NodeRun.id)
        .execution_options(synchronize_session=False)
    ).all()
    if not stopped:
        return
    session.execute(
        update(NodeAttempt)
        .where(NodeAttempt.node_run_id.in_(stopped), NodeAttempt.outcome == "running")
        .values(outcome="cancelled", finished_at=func.now())
    )
    session.execute(
        update(ApprovalRequest)
        .where(ApprovalRequest.node_run_id.in_(stopped), ApprovalRequest.status == "pending")
        .values(status="cancelled")
    )

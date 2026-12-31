"""Taking work from the queue, keeping it, and finding work that was lost."""

import random
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import timedelta
from uuid import UUID, uuid4

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from paperline.domain.planner import NodeStatus
from paperline.domain.retry import Failure
from paperline.engine.results import AiCallLog, Completed, WaitForApproval
from paperline.engine.transitions import (
    complete,
    fail_attempt,
    lock_node,
    lock_run,
    log,
    wait_for_approval,
)
from paperline.persistence.database import SessionFactory
from paperline.persistence.models import AiCall, NodeAttempt, NodeRun

WORKER_LOST = Failure(
    "WORKER_LOST",
    "The worker stopped before the step was finished.",
    retryable=True,
    worker_lost=True,
)


@dataclass(frozen=True)
class Claim:
    """The right to finish one attempt. It is worth nothing once the token has been replaced."""

    node_run_id: UUID
    run_id: UUID
    node_id: str
    node_type: str
    attempt: int
    timeout_seconds: int
    lease_token: UUID


def claim_next(factory: SessionFactory, worker_id: str, lease: timedelta) -> Claim | None:
    """Takes the node that has been due for the longest time.

    SKIP LOCKED makes parallel workers pass over a row that another one is taking, so they neither
    wait for each other nor take the same node.
    """
    due = (
        select(NodeRun.id)
        .where(NodeRun.status == NodeStatus.QUEUED, NodeRun.available_at <= func.now())
        .order_by(NodeRun.available_at, NodeRun.id)
        .limit(1)
        .with_for_update(skip_locked=True)
        .scalar_subquery()
    )
    with factory.begin() as session:
        node = session.scalar(
            update(NodeRun)
            .where(NodeRun.id == due)
            .values(
                status=NodeStatus.RUNNING,
                lease_token=uuid4(),
                lease_owner=worker_id,
                lease_expires_at=func.now() + lease,
                attempt_count=NodeRun.attempt_count + 1,
                started_at=func.coalesce(NodeRun.started_at, func.now()),
            )
            .returning(NodeRun)
            .execution_options(synchronize_session=False)
        )
        if node is None:
            return None
        assert node.lease_token is not None
        session.add(
            NodeAttempt(node_run_id=node.id, attempt_number=node.attempt_count, worker_id=worker_id)
        )
        data: dict[str, object] = {"attempt": node.attempt_count, "worker": worker_id}
        log(session, node.run_id, "node_started", node=node, data=data)
        return Claim(
            node_run_id=node.id,
            run_id=node.run_id,
            node_id=node.node_id,
            node_type=node.node_type,
            attempt=node.attempt_count,
            timeout_seconds=node.timeout_seconds,
            lease_token=node.lease_token,
        )


def renew(factory: SessionFactory, claim: Claim, lease: timedelta) -> bool:
    """False means that the node belongs to somebody else now, or was cancelled."""
    with factory.begin() as session:
        renewed = session.scalar(
            update(NodeRun)
            .where(NodeRun.id == claim.node_run_id, NodeRun.lease_token == claim.lease_token)
            .values(lease_expires_at=func.now() + lease)
            .returning(NodeRun.id)
        )
        return renewed is not None


def finish(
    factory: SessionFactory,
    claim: Claim,
    result: Completed | WaitForApproval | Failure,
    rng: random.Random,
    ai_calls: Sequence[AiCallLog] = (),
) -> bool:
    """Stores the result if the claim is still valid. Returns False if it came too late.

    The token is a fencing token. A worker can be frozen for longer than its lease, for example by a
    paused virtual machine, and it does not know that it was replaced. The database does.
    """
    with factory.begin() as session:
        run = lock_run(session, claim.run_id)
        node = lock_node(session, claim.node_run_id)
        assert run is not None
        if node.status != NodeStatus.RUNNING or node.lease_token != claim.lease_token:
            data: dict[str, object] = {"attempt": claim.attempt}
            log(session, run.id, "late_result_discarded", node=node, level="warning", data=data)
            return False
        _save_ai_calls(session, claim, ai_calls)
        match result:
            case Completed():
                complete(session, run, node, result)
            case WaitForApproval():
                wait_for_approval(session, run, node, result)
            case Failure():
                fail_attempt(session, run, node, result, rng)
        return True


def _save_ai_calls(session: Session, claim: Claim, calls: Sequence[AiCallLog]) -> None:
    if not calls:
        return
    attempt_id = session.scalars(
        select(NodeAttempt.id).where(
            NodeAttempt.node_run_id == claim.node_run_id,
            NodeAttempt.attempt_number == claim.attempt,
        )
    ).one()
    session.add_all(
        AiCall(node_attempt_id=attempt_id, position=position, **asdict(call))
        for position, call in enumerate(calls, start=1)
    )


def recover_lost(factory: SessionFactory, rng: random.Random) -> int:
    """Applies the retry rule to nodes whose worker stopped renewing the lease.

    The first query takes no lock, because the run must be locked before the node. Therefore every
    node is checked again once the locks are held.
    """
    with factory() as session:
        candidates = session.execute(
            select(NodeRun.id, NodeRun.run_id, NodeRun.lease_token)
            .where(NodeRun.status == NodeStatus.RUNNING, NodeRun.lease_expires_at < func.now())
            .order_by(NodeRun.lease_expires_at)
            .limit(20)
        ).all()

    recovered = 0
    for node_run_id, run_id, token in candidates:
        with factory.begin() as session:
            run = lock_run(session, run_id)
            node = lock_node(session, node_run_id)
            assert run is not None
            expired = session.scalar(
                select(NodeRun.lease_expires_at < func.now()).where(NodeRun.id == node_run_id)
            )
            if node.lease_token != token or not expired:
                continue
            fail_attempt(session, run, node, WORKER_LOST, rng, outcome="lease_expired")
            recovered += 1
    return recovered

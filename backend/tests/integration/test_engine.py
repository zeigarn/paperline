"""The execution rules with a real database: order, retries, waiting, cancelling, idempotency."""

import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import DBAPIError, IntegrityError

from paperline.engine.results import Completed, NodeContext, NodeFailed
from paperline.engine.runs import Refused, cancel_run, decide_approval
from paperline.persistence.database import SessionFactory
from paperline.persistence.models import (
    ApprovalRequest,
    NodeAttempt,
    NodeRun,
    Record,
    Run,
    RunEvent,
    User,
    WorkflowVersion,
)
from tests.engine_support import (
    add_user,
    make_worker,
    nodes_of,
    publish,
    run_of,
    start,
    statuses,
    work,
)
from tests.graphs import MANUAL, branch, graph, invoice, record, ref

pytestmark = pytest.mark.integration


@pytest.fixture
def user(session_factory: SessionFactory) -> UUID:
    return add_user(session_factory, "operator")


def events(factory: SessionFactory, run_id: UUID) -> list[str]:
    with factory() as session:
        return list(
            session.scalars(
                select(RunEvent.event_type).where(RunEvent.run_id == run_id).order_by(RunEvent.id)
            )
        )


def make_due(factory: SessionFactory) -> None:
    """Instead of sleeping until the next attempt."""
    with factory.begin() as session:
        session.execute(
            update(NodeRun).where(NodeRun.status == "queued").values(available_at=func.now())
        )


def test_a_branch_runs_one_side_and_skips_the_other(
    session_factory: SessionFactory, user: UUID
) -> None:
    value = graph(
        {
            "start": MANUAL, "choose": branch(value=100), "low": record(), "after_low": record(),
            "high": record(amount=ref("start.amount")), "end": record(),
        },
        "start.out > choose", "choose.high > high", "choose.else > low", "low.out > after_low",
        "high.out > end", "after_low.out > end",
    )  # fmt: skip
    run_id = start(session_factory, publish(session_factory, value, user), user, amount="250.00")
    assert work(make_worker(session_factory)) == 3
    assert statuses(session_factory, run_id) == {
        "start": "succeeded", "choose": "succeeded", "high": "succeeded",
        "low": "skipped", "after_low": "skipped", "end": "succeeded",
    }  # fmt: skip
    assert run_of(session_factory, run_id).status == "succeeded"
    with session_factory() as session:
        saved = session.scalars(select(Record).order_by(Record.id)).all()
    assert [row.data for row in saved] == [{"amount": "250.00"}, {"done": True}]
    high = nodes_of(session_factory, run_id)["high"]
    assert high.output == {"record_id": str(saved[0].id)}


def test_a_temporary_failure_is_repeated_and_then_succeeds(
    session_factory: SessionFactory, user: UUID
) -> None:
    calls: list[int] = []

    def unstable(context: NodeContext) -> Completed:
        calls.append(context.attempt)
        if context.attempt < 3:
            raise NodeFailed("AI_UNAVAILABLE", "No answer.", retryable=True)
        return Completed({"total": "1"})

    value = invoice()
    next(node for node in value.nodes if node.id == "extract").max_attempts = 3
    run_id = start(session_factory, publish(session_factory, value, user), user)
    worker = make_worker(session_factory, ai__extract=unstable)
    for _ in range(3):
        make_due(session_factory)
        work(worker)
    assert calls == [1, 2, 3]
    assert run_of(session_factory, run_id).status == "waiting"
    extract = nodes_of(session_factory, run_id)["extract"]
    assert (extract.status, extract.error_code) == ("succeeded", None)
    with session_factory() as session:
        attempts = session.execute(
            select(NodeAttempt.outcome, NodeAttempt.error_code)
            .where(NodeAttempt.node_run_id == extract.id)
            .order_by(NodeAttempt.attempt_number)
        ).all()
    assert [tuple(row) for row in attempts] == [
        ("failed", "AI_UNAVAILABLE"),
        ("failed", "AI_UNAVAILABLE"),
        ("succeeded", None),
    ]


def test_a_retry_is_not_executed_before_its_time(
    session_factory: SessionFactory, user: UUID
) -> None:
    def busy(_: NodeContext) -> Completed:
        raise NodeFailed("AI_UNAVAILABLE", "x", retryable=True, retry_after_seconds=60)

    run_id = start(session_factory, publish(session_factory, invoice(), user), user)
    worker = make_worker(session_factory, ai__extract=busy)
    assert work(worker) == 2
    assert work(worker) == 0
    assert run_of(session_factory, run_id).status == "running"


@pytest.mark.parametrize("retryable", [True, False])
def test_a_final_failure_ends_the_run_and_all_open_nodes(
    session_factory: SessionFactory, user: UUID, retryable: bool
) -> None:
    def broken(context: NodeContext) -> Completed:
        if context.node_id == "bad":
            raise NodeFailed("BROKEN", "It does not work.", retryable=retryable)
        return Completed({})

    bad = ("record.save", {"collection": "x", "data": {"a": 1}})
    value = graph(
        {"start": MANUAL, "bad": bad, "other": record(), "end": record()},
        "start.out > bad", "bad.out > other", "start.out > end", "other.out > end",
    )  # fmt: skip
    value.nodes[1].max_attempts = 2
    run_id = start(session_factory, publish(session_factory, value, user), user)
    worker = make_worker(session_factory, record__save=broken)
    for _ in range(3):
        make_due(session_factory)
        work(worker)
    run = run_of(session_factory, run_id)
    assert (run.status, run.error_code, run.error_node_id) == ("failed", "BROKEN", "bad")
    assert nodes_of(session_factory, run_id)["bad"].attempt_count == (2 if retryable else 1)
    assert statuses(session_factory, run_id) == {
        "start": "succeeded", "bad": "failed", "other": "cancelled", "end": "cancelled",
    }  # fmt: skip


def test_a_defect_in_a_handler_fails_the_node_without_leaking_the_details(
    session_factory: SessionFactory, user: UUID
) -> None:
    def defect(_: NodeContext) -> Completed:
        raise ValueError("text of a confidential document")

    run_id = start(session_factory, publish(session_factory, invoice(), user), user)
    work(make_worker(session_factory, document__read=defect))
    run = run_of(session_factory, run_id)
    assert (run.status, run.error_code) == ("failed", "INTERNAL_ERROR")
    assert "confidential" not in (run.error_message or "")


def test_a_result_after_the_deadline_is_a_timeout(
    session_factory: SessionFactory, user: UUID
) -> None:
    value = invoice()
    value.nodes[1].timeout_seconds = 1

    def slow(_: NodeContext) -> Completed:
        threading.Event().wait(1.1)
        return Completed({"text": "x", "pages": 1, "characters": 1})

    run_id = start(session_factory, publish(session_factory, value, user), user)
    work(make_worker(session_factory, document__read=slow))
    assert run_of(session_factory, run_id).error_code == "TIMEOUT"


class TestApproval:
    def waiting(self, factory: SessionFactory, user: UUID) -> tuple[UUID, ApprovalRequest]:
        run_id = start(factory, publish(factory, invoice(), user), user)
        work(make_worker(factory))
        assert run_of(factory, run_id).status == "waiting"
        with factory() as session:
            node_id = nodes_of(factory, run_id)["approve"].id
            query = select(ApprovalRequest).where(ApprovalRequest.node_run_id == node_id)
            return run_id, session.scalars(query).one()

    def decide(
        self, factory: SessionFactory, approval: ApprovalRequest, user: UUID, **change: Any
    ) -> ApprovalRequest | None:
        arguments = {
            "decision": "approved", "comment": "", "payload_hash": approval.payload_hash.hex(),
        } | change  # fmt: skip
        with factory.begin() as session:
            return decide_approval(
                session, approval.id, user=session.get_one(User, user), **arguments
            )

    def test_a_waiting_run_needs_no_worker_and_continues_after_the_decision(
        self, session_factory: SessionFactory, user: UUID
    ) -> None:
        run_id, approval = self.waiting(session_factory, user)
        node = nodes_of(session_factory, run_id)["approve"]
        assert (node.lease_token, node.lease_owner) == (None, None)
        approver = add_user(session_factory, "approver", name="Nora")
        self.decide(session_factory, approval, approver, comment="Fine")
        # A new worker, as after a restart.
        assert work(make_worker(session_factory)) == 1
        assert run_of(session_factory, run_id).status == "succeeded"
        assert nodes_of(session_factory, run_id)["approve"].output == {
            "decision": "approved", "decided_by": "Nora", "comment": "Fine",
            "values": {"total": "12.50"},
        }  # fmt: skip

    def test_a_rejection_is_a_result_and_not_a_failure(
        self, session_factory: SessionFactory, user: UUID
    ) -> None:
        run_id, approval = self.waiting(session_factory, user)
        self.decide(session_factory, approval, add_user(session_factory), decision="rejected")
        assert run_of(session_factory, run_id).status == "succeeded"
        assert statuses(session_factory, run_id)["send"] == "skipped"

    def test_the_person_who_started_the_run_cannot_decide(
        self, session_factory: SessionFactory, user: UUID
    ) -> None:
        run_id, approval = self.waiting(session_factory, user)
        with pytest.raises(Refused, match="somebody else"):
            self.decide(session_factory, approval, user)
        assert run_of(session_factory, run_id).status == "waiting"

    def test_a_decision_about_other_values_is_refused(
        self, session_factory: SessionFactory, user: UUID
    ) -> None:
        _, approval = self.waiting(session_factory, user)
        with pytest.raises(Refused) as caught:
            self.decide(session_factory, approval, add_user(session_factory), payload_hash="00")
        assert caught.value.code == "PAYLOAD_MISMATCH"

    def test_the_database_refuses_a_changed_payload(
        self, session_factory: SessionFactory, user: UUID
    ) -> None:
        _, approval = self.waiting(session_factory, user)
        changed = approval.payload.replace("12.50", "99.00")
        with (
            pytest.raises(IntegrityError, match="hash_matches"),
            session_factory.begin() as session,
        ):
            session.execute(
                update(ApprovalRequest)
                .where(ApprovalRequest.id == approval.id)
                .values(payload=changed)
            )

    def test_only_one_of_many_simultaneous_decisions_counts(
        self, session_factory: SessionFactory, user: UUID
    ) -> None:
        run_id, approval = self.waiting(session_factory, user)
        approvers = [add_user(session_factory) for _ in range(8)]
        barrier = threading.Barrier(len(approvers))

        def attempt(index: int) -> str:
            barrier.wait()
            decision = "approved" if index % 2 else "rejected"
            try:
                self.decide(session_factory, approval, approvers[index], decision=decision)
            except Refused as error:
                return error.code
            return decision

        with ThreadPoolExecutor(len(approvers)) as pool:
            results = list(pool.map(attempt, range(len(approvers))))
        assert results.count("ALREADY_DECIDED") == len(approvers) - 1
        assert events(session_factory, run_id).count("approval_decided") == 1

    def test_cancelling_closes_the_request(
        self, session_factory: SessionFactory, user: UUID
    ) -> None:
        run_id, approval = self.waiting(session_factory, user)
        with session_factory.begin() as session:
            cancel_run(session, run_id)
        with pytest.raises(Refused, match="no longer open"):
            self.decide(session_factory, approval, add_user(session_factory))
        assert run_of(session_factory, run_id).status == "cancelled"


def test_a_cancelled_run_discards_the_result_of_the_current_node(
    session_factory: SessionFactory, user: UUID
) -> None:
    run_id = start(session_factory, publish(session_factory, invoice(), user), user)

    def cancelled_meanwhile(_: NodeContext) -> Completed:
        with session_factory.begin() as session:
            cancel_run(session, run_id)
        return Completed({"text": "late", "pages": 1, "characters": 4})

    work(make_worker(session_factory, document__read=cancelled_meanwhile))
    assert run_of(session_factory, run_id).status == "cancelled"
    read = nodes_of(session_factory, run_id)["read"]
    assert (read.status, read.output) == ("cancelled", None)
    assert events(session_factory, run_id)[-1] == "late_result_discarded"
    with pytest.raises(Refused, match="already ended"), session_factory.begin() as session:
        cancel_run(session, run_id)


def test_twenty_identical_requests_create_one_run(
    session_factory: SessionFactory, user: UUID
) -> None:
    version = publish(session_factory, invoice(), user)
    barrier = threading.Barrier(20)

    def request(_: int) -> UUID:
        with session_factory() as warm:
            warm.execute(text("SELECT 1"))
        barrier.wait()
        return start(session_factory, version, user, key="same")

    # More connections than the pool allows at once: some requests also have to wait for one.
    with ThreadPoolExecutor(20) as pool:
        results = set(pool.map(request, range(20)))
    assert len(results) == 1
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(Run)) == 1
        assert session.scalar(select(func.count()).select_from(NodeRun)) == 5


def test_a_key_cannot_be_reused_for_other_input(
    session_factory: SessionFactory, user: UUID
) -> None:
    version = publish(session_factory, invoice(), user)
    first = start(session_factory, version, user, key="k", amount="1")
    assert start(session_factory, version, user, key="k", amount="1") == first
    with pytest.raises(Refused) as caught:
        start(session_factory, version, user, key="k", amount="2")
    assert caught.value.code == "IDEMPOTENCY_KEY_REUSED"
    # Another person has an own set of keys.
    assert start(session_factory, version, add_user(session_factory), key="k") != first


def test_published_versions_cannot_be_changed(session_factory: SessionFactory, user: UUID) -> None:
    version = publish(session_factory, invoice(), user)
    for statement in ("UPDATE workflow_versions SET note = 'x'", "DELETE FROM workflow_versions"):
        with (
            pytest.raises(DBAPIError, match="cannot be changed"),
            session_factory.begin() as session,
        ):
            session.execute(text(statement))
    with session_factory() as session:
        assert session.get(WorkflowVersion, version) is not None

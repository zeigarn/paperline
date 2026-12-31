"""Two transactions at the same moment, and workers that lose their lease."""

import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import UUID

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.exc import OperationalError

from paperline.domain.planner import NodeStatus
from paperline.engine.queue import claim_next, finish, recover_lost, renew
from paperline.engine.results import Completed, NodeContext, RecordToSave
from paperline.engine.runs import cancel_run
from paperline.engine.worker import Worker, WorkerOptions
from paperline.persistence.database import SessionFactory
from paperline.persistence.models import NodeAttempt, NodeRun, Record, RunEvent
from tests.engine_support import (
    FAST,
    HANDLERS,
    SEEDED,
    add_user,
    make_worker,
    nodes_of,
    publish,
    run_of,
    start,
    statuses,
    work,
)
from tests.graphs import MANUAL, graph, record

pytestmark = pytest.mark.integration

LEASE = timedelta(seconds=30)


@pytest.fixture
def user(session_factory: SessionFactory) -> UUID:
    return add_user(session_factory, "operator")


def saved(collection: str = "results") -> Completed:
    return Completed({}, record=RecordToSave(collection, {"done": True}))


def expire(factory: SessionFactory) -> None:
    with factory.begin() as session:
        session.execute(
            update(NodeRun)
            .where(NodeRun.status == "running")
            .values(lease_expires_at=func.now() - timedelta(seconds=1))
        )


def test_two_nodes_that_finish_together_start_the_join_exactly_once(
    session_factory: SessionFactory, user: UUID
) -> None:
    """Without the lock on the run, each transaction can see the other node as unfinished."""
    value = graph(
        {"start": MANUAL, "a": record(), "b": record(), "join": record()},
        "start.out > a", "start.out > b", "a.out > join", "b.out > join",
    )  # fmt: skip
    version = publish(session_factory, value, user)
    for _ in range(40):
        run_id = start(session_factory, version, user)
        claims = [claim_next(session_factory, f"w{i}", LEASE) for i in range(2)]
        barrier = threading.Barrier(2)

        def store(index: int, barrier: threading.Barrier = barrier, claims: list = claims) -> bool:  # type: ignore[type-arg]
            barrier.wait()
            return finish(session_factory, claims[index], saved(), SEEDED)

        with ThreadPoolExecutor(2) as pool:
            assert list(pool.map(store, range(2))) == [True, True]
        assert statuses(session_factory, run_id)["join"] == "queued"
        assert work(make_worker(session_factory)) == 1
        assert run_of(session_factory, run_id).status == "succeeded"


def test_parallel_workers_never_take_the_same_node(
    session_factory: SessionFactory, user: UUID
) -> None:
    nodes = {f"n{i}": record() for i in range(10)}
    value = graph({"start": MANUAL} | nodes, *(f"start.out > {n}" for n in nodes))
    version = publish(session_factory, value, user)
    runs = [start(session_factory, version, user) for _ in range(6)]
    executed: Counter[UUID] = Counter()
    lock = threading.Lock()

    def count(context: NodeContext) -> Completed:
        with lock:
            executed[context.node_run_id] += 1
        return saved()

    def loop(_: int) -> int:
        return work(make_worker(session_factory, record__save=count))

    with ThreadPoolExecutor(6) as pool:
        shares = list(pool.map(loop, range(6)))
    assert sum(shares) == 60
    assert set(executed.values()) == {1}
    assert all(run_of(session_factory, run_id).status == "succeeded" for run_id in runs)
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(Record)) == 60


class TestLostLease:
    def one_node(self, factory: SessionFactory, user: UUID, attempts: int = 3) -> UUID:
        value = graph({"start": MANUAL, "a": record()}, "start.out > a")
        value.nodes[1].max_attempts = attempts
        return start(factory, publish(factory, value, user), user)

    def test_the_result_of_a_replaced_worker_is_discarded(
        self, session_factory: SessionFactory, user: UUID
    ) -> None:
        run_id = self.one_node(session_factory, user)
        frozen = claim_next(session_factory, "frozen", LEASE)
        assert frozen is not None
        expire(session_factory)
        assert recover_lost(session_factory, SEEDED) == 1
        with session_factory.begin() as session:
            session.execute(update(NodeRun).values(available_at=func.now()))
        replacement = claim_next(session_factory, "replacement", LEASE)
        assert replacement is not None

        assert not renew(session_factory, frozen, LEASE)
        assert not finish(session_factory, frozen, saved("frozen"), SEEDED)
        assert statuses(session_factory, run_id)["a"] == "running"
        assert finish(session_factory, replacement, saved("replacement"), SEEDED)
        assert not finish(session_factory, frozen, saved("frozen"), SEEDED)

        with session_factory() as session:
            assert session.scalars(select(Record.collection)).all() == ["replacement"]
            outcomes = select(NodeAttempt.outcome).order_by(NodeAttempt.attempt_number)
            assert session.scalars(outcomes).all() == ["lease_expired", "succeeded"]
            discarded = select(func.count()).where(RunEvent.event_type == "late_result_discarded")
            assert session.scalar(discarded) == 2

    @pytest.mark.parametrize(("attempts", "tried"), [(1, 3), (4, 4)])
    def test_a_node_that_always_kills_its_worker_is_not_repeated_forever(
        self, session_factory: SessionFactory, user: UUID, attempts: int, tried: int
    ) -> None:
        """A lost worker is rarely the fault of the step, so three attempts are the minimum."""
        run_id = self.one_node(session_factory, user, attempts=attempts)
        for number in range(tried):
            assert run_of(session_factory, run_id).status == "running", number
            with session_factory.begin() as session:
                session.execute(
                    update(NodeRun)
                    .where(NodeRun.status == "queued")
                    .values(available_at=func.now())
                )
            assert claim_next(session_factory, "w", LEASE) is not None
            expire(session_factory)
            recover_lost(session_factory, SEEDED)
        run = run_of(session_factory, run_id)
        assert (run.status, run.error_code) == ("failed", "WORKER_LOST")

    def test_a_valid_lease_is_left_alone(self, session_factory: SessionFactory, user: UUID) -> None:
        self.one_node(session_factory, user)
        assert claim_next(session_factory, "w", LEASE) is not None
        assert recover_lost(session_factory, SEEDED) == 0

    def test_many_workers_recover_a_lost_node_once(
        self, session_factory: SessionFactory, user: UUID
    ) -> None:
        self.one_node(session_factory, user, attempts=10)
        for _ in range(8):
            with session_factory.begin() as session:
                session.execute(update(NodeRun).values(available_at=func.now()))
            assert claim_next(session_factory, "w", LEASE) is not None
            expire(session_factory)
            with ThreadPoolExecutor(5) as pool:
                counts = pool.map(lambda _: recover_lost(session_factory, SEEDED), range(5))
            assert sum(counts) == 1

    def test_a_step_can_take_longer_than_the_lease(
        self, session_factory: SessionFactory, user: UUID
    ) -> None:
        run_id = self.one_node(session_factory, user)

        def slow(_: NodeContext) -> Completed:
            time.sleep(FAST.lease_seconds * 1.6)
            return saved()

        def recover_meanwhile() -> None:
            for _ in range(10):
                time.sleep(0.2)
                recover_lost(session_factory, SEEDED)

        thread = threading.Thread(target=recover_meanwhile)
        thread.start()
        work(make_worker(session_factory, record__save=slow))
        thread.join()
        assert nodes_of(session_factory, run_id)["a"].attempt_count == 1
        assert run_of(session_factory, run_id).status == "succeeded"

    def test_a_handler_that_ignores_its_timeout_ends_the_worker(
        self, session_factory: SessionFactory, user: UUID
    ) -> None:
        value = graph({"start": MANUAL, "a": record()}, "start.out > a")
        value.nodes[1].timeout_seconds = 1
        start(session_factory, publish(session_factory, value, user), user)
        released = threading.Event()

        def hang(_: NodeContext) -> Completed:
            assert released.wait(10), "The worker was not ended."
            return saved()

        worker = Worker(
            session_factory, HANDLERS | {"record.save": hang}, FAST, on_hang=released.set
        )
        worker.run_once()
        assert released.is_set()

    def test_a_handler_that_hangs_after_a_cancellation_ends_the_worker_too(
        self, session_factory: SessionFactory, user: UUID
    ) -> None:
        value = graph({"start": MANUAL, "a": record()}, "start.out > a")
        value.nodes[1].timeout_seconds = 1
        run_id = start(session_factory, publish(session_factory, value, user), user)
        released = threading.Event()

        def hang(_: NodeContext) -> Completed:
            with session_factory.begin() as session:
                cancel_run(session, run_id)
            assert released.wait(10), "The worker was not ended."
            return saved()

        worker = Worker(
            session_factory, HANDLERS | {"record.save": hang}, FAST, on_hang=released.set
        )
        worker.run_once()
        assert released.is_set()
        assert run_of(session_factory, run_id).status == "cancelled"

    def test_a_lost_database_is_no_defect_of_the_step(
        self, session_factory: SessionFactory, user: UUID, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        run_id = self.one_node(session_factory, user, attempts=1)

        def unavailable(*_: object) -> NodeContext:
            raise OperationalError("SELECT 1", {}, Exception("the connection is lost"))

        with monkeypatch.context() as patch:
            patch.setattr("paperline.engine.worker.load_context", unavailable)
            with pytest.raises(OperationalError):
                make_worker(session_factory).run_once()
        expire(session_factory)
        assert recover_lost(session_factory, SEEDED) == 1
        with session_factory.begin() as session:
            session.execute(update(NodeRun).values(available_at=func.now()))
        work(make_worker(session_factory))
        assert run_of(session_factory, run_id).status == "succeeded"


def test_the_database_refuses_a_running_node_without_a_lease(
    session_factory: SessionFactory, user: UUID
) -> None:
    value = graph({"start": MANUAL, "a": record()}, "start.out > a")
    start(session_factory, publish(session_factory, value, user), user)
    with pytest.raises(Exception, match="lease_exactly_while_running"):  # noqa: SIM117
        with session_factory.begin() as session:
            session.execute(
                update(NodeRun).where(NodeRun.node_id == "a").values(status=NodeStatus.RUNNING)
            )


def test_a_heartbeat_that_is_too_slow_is_refused() -> None:
    with pytest.raises(ValueError, match="heartbeat"):
        WorkerOptions(lease_seconds=10, heartbeat_seconds=8)

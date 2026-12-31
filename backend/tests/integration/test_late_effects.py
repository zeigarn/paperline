"""A worker that lost its step must not start anything outside of the database any more.

A late *result* is discarded by its token. A late *request* cannot be discarded, so the worker asks
once more at the last moment: after the connection is open and before the first byte is sent.
"""

import os
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta
from typing import Any
from uuid import UUID

import httpcore
import pytest
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import OperationalError

from paperline import deadline
from paperline.ai.ollama import OllamaProvider
from paperline.engine.queue import recover_lost
from paperline.engine.runs import cancel_run
from paperline.engine.worker import Worker
from paperline.nodes.ai import AiNodes
from paperline.nodes.webhook import WebhookSender
from paperline.persistence.database import SessionFactory
from paperline.persistence.models import NodeAttempt, NodeRun, WebhookDestination
from paperline.receiver import Receiver
from paperline.security import outbound
from tests.ai.test_ollama import FakeOllama, piece, send
from tests.conftest import BACKEND, WEBHOOK_SECRET
from tests.engine_support import (
    FAST,
    SEEDED,
    add_user,
    make_worker,
    publish,
    run_of,
    start,
    statuses,
    work,
)
from tests.graphs import MANUAL, graph, ref

pytestmark = pytest.mark.integration


@pytest.fixture
def run_id(session_factory: SessionFactory, receiver: Receiver) -> UUID:
    """A run whose next step sends a webhook to the receiver."""
    user = add_user(session_factory)
    with session_factory.begin() as session:
        target = WebhookDestination(
            name="Accounting", url=f"http://127.0.0.1:{receiver.server_port}/",
            secret_name="WEBHOOK_SECRET_T", created_by=user,
        )  # fmt: skip
        session.add(target)
        session.flush()
        config = {"destination_id": str(target.id), "data": {"amount": ref("start.amount")}}
    value = graph({"start": MANUAL, "send": ("webhook.send", config)}, "start.out > send")
    return start(session_factory, publish(session_factory, value, user), user, amount="12.50")


@pytest.fixture
def sender(receiver: Receiver) -> WebhookSender:
    address = f"127.0.0.1:{receiver.server_port}"
    return WebhookSender((address,), {"WEBHOOK_SECRET_T": WEBHOOK_SECRET})


class Pause:
    """Holds one thread at a place in the code until the test lets it go on."""

    def __init__(self) -> None:
        self.reached = threading.Event()
        self.go_on = threading.Event()

    def here(self) -> None:
        if threading.current_thread().name == "slow" and not self.reached.is_set():
            self.reached.set()
            assert self.go_on.wait(20)


@pytest.fixture(params=["before the lookup", "after the connection"])
def pause(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> Pause:
    pause = Pause()
    if request.param == "before the lookup":
        look_up = outbound._look_up

        def slow_lookup(*arguments: object) -> list[str]:
            pause.here()
            return look_up(*arguments)  # type: ignore[arg-type]

        monkeypatch.setattr(outbound, "_look_up", slow_lookup)
    else:
        connect = httpcore.SyncBackend.connect_tcp

        def slow_connect(*arguments: object, **more: object) -> object:
            stream = connect(*arguments, **more)  # type: ignore[arg-type]
            pause.here()
            return stream

        monkeypatch.setattr(deadline.httpcore.SyncBackend, "connect_tcp", slow_connect)
    return pause


@contextmanager
def slow_worker(worker: Worker, pause: Pause) -> Iterator[None]:
    """A second worker thread that stands still at the pause while the test does something else."""
    thread = threading.Thread(target=worker.run_once, name="slow")
    thread.start()
    try:
        assert pause.reached.wait(20)
        yield
    finally:
        pause.go_on.set()
        thread.join(20)


def make_due(factory: SessionFactory) -> None:
    with factory.begin() as session:
        session.execute(
            update(NodeRun).where(NodeRun.status == "queued").values(available_at=func.now())
        )


def lose_lease(factory: SessionFactory) -> None:
    """As after a long standstill. The heartbeat of the test worker may renew it in between."""
    for _ in range(50):
        with factory.begin() as session:
            session.execute(
                update(NodeRun)
                .where(NodeRun.status == "running")
                .values(lease_expires_at=func.now() - timedelta(seconds=1))
            )
        if recover_lost(factory, SEEDED):
            return
    raise AssertionError("The lease was never lost.")


def test_a_replaced_worker_does_not_send_any_more(
    session_factory: SessionFactory, receiver: Receiver, run_id: UUID, sender: WebhookSender,
    pause: Pause,
) -> None:  # fmt: skip
    with slow_worker(make_worker(session_factory, webhook__send=sender), pause):
        lose_lease(session_factory)
        make_due(session_factory)
        work(make_worker(session_factory, webhook__send=sender))
        assert run_of(session_factory, run_id).status == "succeeded"
    [message] = receiver.messages.values()
    assert message.requests == 1, "the replaced worker has sent the message again"
    with session_factory() as session:
        outcomes = select(NodeAttempt.outcome).order_by(NodeAttempt.attempt_number)
        assert session.scalars(outcomes).all() == ["lease_expired", "succeeded"]


def test_nothing_is_sent_after_a_cancellation(
    session_factory: SessionFactory, receiver: Receiver, run_id: UUID, sender: WebhookSender,
    pause: Pause,
) -> None:  # fmt: skip
    with (
        slow_worker(make_worker(session_factory, webhook__send=sender), pause),
        session_factory.begin() as session,
    ):
        cancel_run(session, run_id)
    assert receiver.messages == {}
    assert run_of(session_factory, run_id).status == "cancelled"
    assert statuses(session_factory, run_id)["send"] == "cancelled"


def test_cancelling_and_sending_at_the_same_moment_never_contradict_each_other(
    session_factory: SessionFactory, receiver: Receiver, sender: WebhookSender, run_id: UUID
) -> None:
    """If the cancellation came first, nothing is sent. The order in the database decides."""
    version = run_of(session_factory, run_id).workflow_version_id
    user = run_of(session_factory, run_id).started_by
    work(make_worker(session_factory, webhook__send=sender))
    receiver.messages.clear()
    seen = {"sent": 0, "stopped": 0}
    for number in range(25):
        current = start(session_factory, version, user, amount="1")
        worker = make_worker(session_factory, webhook__send=sender)
        thread = threading.Thread(target=worker.run_once)
        thread.start()
        time.sleep(number * 0.002)
        cancelled_at = _cancel(session_factory, current)
        thread.join(20)
        with session_factory() as session:
            node = session.scalars(select(NodeRun).where(NodeRun.run_id == current)).all()
            send = next(item for item in node if item.node_id == "send")
        if str(send.id) in receiver.messages:
            seen["sent"] += 1
        else:
            assert cancelled_at, "nothing was sent although nobody had cancelled"
            seen["stopped"] += 1
    assert seen["sent"] + seen["stopped"] == 25


def _cancel(factory: SessionFactory, run_id: UUID) -> bool:
    from paperline.engine.runs import Refused

    try:
        with factory.begin() as session:
            cancel_run(session, run_id)
    except Refused:
        return False
    return True


def test_without_the_database_nothing_is_sent(
    session_factory: SessionFactory, receiver: Receiver, run_id: UUID, sender: WebhookSender,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    """Then nobody can know if the step still belongs to this worker. It is tried again later."""

    def unavailable(*_: object) -> bool:
        raise OperationalError("SELECT 1", {}, Exception("the connection is lost"))

    with monkeypatch.context() as patch:
        patch.setattr("paperline.engine.worker.renew", unavailable)
        with pytest.raises(OperationalError):
            make_worker(session_factory, webhook__send=sender).run_once()
    assert receiver.messages == {}
    lose_lease(session_factory)
    make_due(session_factory)
    work(make_worker(session_factory, webhook__send=sender))
    assert [message.requests for message in receiver.messages.values()] == [1]


def test_a_frozen_process_does_not_send_after_it_wakes_up(
    database_url: str, session_factory: SessionFactory, receiver: Receiver, run_id: UUID,
    sender: WebhookSender,
) -> None:  # fmt: skip
    """A real process that stands still, also with its heartbeat, for longer than its lease."""
    process = subprocess.Popen(
        [sys.executable, "-m", "tests.frozen_worker", database_url],
        cwd=BACKEND,
        env=os.environ
        | {"RECEIVER": f"127.0.0.1:{receiver.server_port}", "WEBHOOK_SECRET_T": WEBHOOK_SECRET},
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    assert process.stdin is not None
    assert process.stdout is not None
    try:
        assert process.stdout.readline().strip() == "frozen"
        time.sleep(FAST.lease_seconds + 0.2)  # nobody touches the lease here: it really runs out
        assert recover_lost(session_factory, SEEDED) == 1
        make_due(session_factory)
        work(make_worker(session_factory, webhook__send=sender))
        assert run_of(session_factory, run_id).status == "succeeded"
        process.stdin.write("wake up\n")
        process.stdin.flush()
        assert process.wait(30) == 0
    finally:
        process.kill()
        process.wait(30)
        process.stdin.close()
        process.stdout.close()
    assert [message.requests for message in receiver.messages.values()] == [1]
    with session_factory() as session:
        late = text("SELECT count(*) FROM run_events WHERE event_type = 'late_result_discarded'")
        assert session.scalar(late) == 1


@pytest.fixture
def ollama() -> Iterator[FakeOllama]:
    fake = FakeOllama()
    yield fake
    fake.server.shutdown()
    fake.server.server_close()


@pytest.fixture
def reading(session_factory: SessionFactory) -> UUID:
    """A run whose next step asks a model."""
    config = {"source": ref("start.amount"), "fields": [{"key": "total", "type": "decimal"}]}
    value = graph({"start": MANUAL, "extract": ("ai.extract", config)}, "start.out > extract")
    user = add_user(session_factory)
    return start(session_factory, publish(session_factory, value, user), user, amount="12.50")


def reader(factory: SessionFactory, ollama: FakeOllama) -> Worker:
    nodes = AiNodes(OllamaProvider(ollama.url, "test", 4096))
    return make_worker(factory, ai__extract=nodes.extract)


def test_a_model_is_not_asked_to_correct_an_answer_after_a_cancellation(
    session_factory: SessionFactory, ollama: FakeOllama, reading: UUID
) -> None:
    """It would get the document again, and keep the model and the worker busy for nothing."""

    def cancel_and_answer_badly(handler: Any) -> None:
        if len(ollama.requests) == 1:
            with session_factory.begin() as session:
                cancel_run(session, reading)
        send(handler, piece("{}", done=True, done_reason="stop"))

    ollama.reply = cancel_and_answer_badly
    reader(session_factory, ollama).run_once()
    assert len(ollama.requests) == 1
    assert run_of(session_factory, reading).status == "cancelled"


@pytest.mark.parametrize("pause", ["after the connection"], indirect=True)
def test_a_model_is_not_asked_by_a_replaced_worker(
    session_factory: SessionFactory, ollama: FakeOllama, reading: UUID, pause: Pause
) -> None:
    answer = piece('{"total": "12.50"}', done=True, done_reason="stop")
    ollama.reply = lambda handler: send(handler, answer)
    with slow_worker(reader(session_factory, ollama), pause):
        lose_lease(session_factory)
        make_due(session_factory)
        work(reader(session_factory, ollama))
        assert run_of(session_factory, reading).status == "succeeded"
    assert len(ollama.requests) == 1

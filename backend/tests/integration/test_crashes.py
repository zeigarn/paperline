"""Workers are real processes here, and they are killed without a chance to clean up."""

import os
import subprocess
import sys
import time
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import func, select, update

from paperline.nodes.webhook import WebhookSender
from paperline.persistence.database import SessionFactory
from paperline.persistence.models import NodeAttempt, NodeRun, Record, WebhookDestination
from paperline.receiver import Receiver
from tests.conftest import BACKEND, WEBHOOK_SECRET
from tests.engine_support import (
    FAST,
    add_user,
    make_worker,
    nodes_of,
    publish,
    run_of,
    start,
    work,
)
from tests.graphs import MANUAL, graph, record, ref

pytestmark = pytest.mark.integration


def crash_worker(url: str, moment: str, **variables: str) -> subprocess.Popen[str]:
    return subprocess.Popen(
        [sys.executable, "-m", "tests.crash_worker", url, moment],
        cwd=BACKEND,
        env=os.environ | variables,
        stdout=subprocess.PIPE,
        text=True,
    )


def wait_and_recover(factory: SessionFactory, **handlers: Any) -> None:
    """A healthy worker, started later, as `docker compose` would do it."""
    time.sleep(FAST.lease_seconds + 0.2)
    worker = make_worker(factory, **handlers)
    work(worker)
    with factory.begin() as session:  # do not wait for the retry delay
        session.execute(
            update(NodeRun).where(NodeRun.status == "queued").values(available_at=func.now())
        )
    work(worker)


@pytest.fixture
def run_id(session_factory: SessionFactory) -> UUID:
    user = add_user(session_factory)
    value = graph(
        {"start": MANUAL, "first": record(), "second": record()},
        "start.out > first", "first.out > second",
    )  # fmt: skip
    return start(session_factory, publish(session_factory, value, user), user)


def outcomes(factory: SessionFactory, run_id: UUID) -> list[str]:
    first = nodes_of(factory, run_id)["first"]
    with factory() as session:
        query = select(NodeAttempt.outcome).where(NodeAttempt.node_run_id == first.id)
        return list(session.scalars(query.order_by(NodeAttempt.attempt_number)))


@pytest.mark.parametrize(
    ("moment", "expected"),
    [
        # The result was never stored, so the step is executed again.
        ("during", ["lease_expired", "succeeded"]),
        ("before_commit", ["lease_expired", "succeeded"]),
        # The result was stored, so the step must not be executed again.
        ("after_commit", ["succeeded"]),
    ],
)
def test_a_killed_worker_loses_nothing_and_repeats_nothing_that_was_stored(
    database_url: str,
    session_factory: SessionFactory,
    run_id: UUID,
    moment: str,
    expected: list[str],
) -> None:
    process = crash_worker(database_url, moment)
    if moment == "during":
        assert process.stdout is not None
        assert process.stdout.readline().strip() == "executing"
        process.kill()
    assert process.wait(30) != 0
    process.stdout.close()  # type: ignore[union-attr]

    wait_and_recover(session_factory)

    assert run_of(session_factory, run_id).status == "succeeded"
    assert outcomes(session_factory, run_id) == expected
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(Record)) == 2


def test_a_worker_that_dies_while_sending_repeats_the_message_with_the_same_id(
    database_url: str, session_factory: SessionFactory, receiver: Receiver
) -> None:
    """The one case that no sender can prevent: the message arrived, but the answer was lost."""
    user = add_user(session_factory)
    address = f"127.0.0.1:{receiver.server_port}"
    with session_factory.begin() as session:
        target = WebhookDestination(
            name="Slow", url=f"http://{address}/?wait=1", secret_name="WEBHOOK_SECRET_T",
            created_by=user,
        )  # fmt: skip
        session.add(target)
        session.flush()
        config = {"destination_id": str(target.id), "data": {"amount": ref("start.amount")}}
    value = graph({"start": MANUAL, "send": ("webhook.send", config)}, "start.out > send")
    run_id = start(session_factory, publish(session_factory, value, user), user, amount="12.50")

    process = crash_worker(database_url, "never", RECEIVER=address, WEBHOOK_SECRET_T=WEBHOOK_SECRET)
    limit = time.monotonic() + 20
    while not receiver.messages and time.monotonic() < limit:
        time.sleep(0.02)
    process.kill()
    process.wait(30)
    process.stdout.close()  # type: ignore[union-attr]

    sender = WebhookSender((address,), {"WEBHOOK_SECRET_T": WEBHOOK_SECRET})
    wait_and_recover(session_factory, webhook__send=sender)

    assert run_of(session_factory, run_id).status == "succeeded"
    # Two requests, but one message: the receiver acts once.
    [message] = receiver.messages.values()
    assert (message.requests, message.data) == (2, {"amount": "12.50"})
    assert message.id == str(nodes_of(session_factory, run_id)["send"].id)

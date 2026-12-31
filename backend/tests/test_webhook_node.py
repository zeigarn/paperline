"""The webhook step against a real HTTP server."""

import json
import socket
import threading
from collections.abc import Callable, Iterator
from dataclasses import replace
from email.utils import formatdate
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any
from uuid import uuid4

import pytest

from paperline.domain.node_types import SendWebhook
from paperline.domain.retry import Failure
from paperline.domain.trust import NO_APPROVAL
from paperline.engine.results import Destination, NodeContext, NodeFailed
from paperline.nodes.webhook import WebhookSender
from paperline.receiver import Receiver
from tests.conftest import WEBHOOK_SECRET
from tests.graphs import DESTINATION, ref

type Reply = Callable[[BaseHTTPRequestHandler], None]


@pytest.fixture
def odd_server() -> Iterator[tuple[str, list[Reply]]]:
    """Answers with the prepared replies, one after the other."""
    replies: list[Reply] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            self.rfile.read(int(self.headers["Content-Length"]))
            replies.pop(0)(self)

        def log_message(self, *_: object) -> None:
            pass

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
        yield f"127.0.0.1:{server.server_port}", replies
        server.shutdown()


def reply(status: int, **headers: str) -> Reply:
    def answer(handler: BaseHTTPRequestHandler) -> None:
        handler.send_response(status)
        for name, value in headers.items():
            handler.send_header(name.replace("_", "-"), value)
        handler.send_header("Content-Length", "0")
        handler.end_headers()

    return answer


def hang_up(handler: BaseHTTPRequestHandler) -> None:
    handler.connection.shutdown(socket.SHUT_RDWR)


def context(address: str, secret_name: str | None = "WEBHOOK_SECRET_T", **more: Any) -> NodeContext:
    config = SendWebhook.model_validate(
        {"destination_id": DESTINATION, "data": {"total": ref("approve.values.total")}}
    )
    values: dict[str, Any] = {
        "outputs": {"approve": {"values": {"total": "12.50"}}},
        "approved": {"approve": {"total": "12.50"}},
        "destination": Destination("Accounting", f"http://{address}/hook", secret_name),
        "workflow_id": uuid4(),
        "step_name": "Tell accounting",
    }
    return NodeContext(uuid4(), uuid4(), "send", 1, config, timeout_seconds=5, **values | more)


def sender(address: str, secret: str | None = WEBHOOK_SECRET) -> WebhookSender:
    return WebhookSender((address,), {"WEBHOOK_SECRET_T": secret} if secret else {})


def failure_of(send: WebhookSender, value: NodeContext) -> Failure:
    with pytest.raises(NodeFailed) as caught:
        send(value)
    return caught.value.failure


def test_a_receiver_can_check_the_message_and_recognise_a_repetition(receiver: Receiver) -> None:
    address = f"127.0.0.1:{receiver.server_port}"
    value = context(address)
    for _ in range(2):  # as after a lost answer
        assert sender(address)(value).output == {"status_code": 200}
    [message] = receiver.messages.values()
    assert (message.id, message.requests) == (str(value.node_run_id), 2)
    assert message.data == {"total": "12.50"}


def test_the_content_is_the_same_in_every_attempt(odd_server: tuple[str, list[Reply]]) -> None:
    address, replies = odd_server
    seen: list[tuple[str | None, str | None]] = []

    def note(handler: BaseHTTPRequestHandler) -> None:
        seen.append((handler.headers["Idempotency-Key"], handler.headers["Content-Length"]))
        reply(200)(handler)

    replies += [note, note]
    value = context(address)
    sender(address)(value)
    sender(address)(value)
    assert seen[0] == seen[1]
    assert seen[0][0] == str(value.node_run_id)


@pytest.mark.parametrize(
    ("status", "code", "retryable"),
    [
        (400, "REFUSED_BY_RECEIVER", False),
        (401, "REFUSED_BY_RECEIVER", False),
        (404, "REFUSED_BY_RECEIVER", False),
        (408, "REFUSED_BY_RECEIVER", True),
        (429, "REFUSED_BY_RECEIVER", True),
        (500, "REFUSED_BY_RECEIVER", True),
        (501, "REFUSED_BY_RECEIVER", True),
        (503, "REFUSED_BY_RECEIVER", True),
        (529, "REFUSED_BY_RECEIVER", True),
        (307, "REDIRECTED", False),
    ],
)
def test_only_problems_that_can_pass_are_tried_again(
    odd_server: tuple[str, list[Reply]], status: int, code: str, retryable: bool
) -> None:
    address, replies = odd_server
    replies.append(reply(status, Location="http://127.0.0.1:1/"))
    failure = failure_of(sender(address), context(address))
    assert (failure.code, failure.retryable) == (code, retryable)


@pytest.mark.parametrize(
    ("header", "least", "most"),
    [("30", 30, 30), (formatdate(4102444800), 60, float("inf")), (formatdate(0), 0, 0)],
)
def test_the_receiver_can_ask_for_a_pause(
    odd_server: tuple[str, list[Reply]], header: str, least: float, most: float
) -> None:
    address, replies = odd_server
    replies.append(reply(503, Retry_After=header))
    seconds = failure_of(sender(address), context(address)).retry_after_seconds
    assert seconds is not None
    assert least <= seconds <= most


@pytest.mark.parametrize("header", ["later", "Fri, 01 Jan 99999999999 00:00:00 GMT"])
def test_an_unreadable_pause_is_ignored(odd_server: tuple[str, list[Reply]], header: str) -> None:
    address, replies = odd_server
    replies.append(reply(503, Retry_After=header))
    assert failure_of(sender(address), context(address)).retry_after_seconds is None


def test_a_lost_answer_says_that_the_message_may_have_arrived(
    odd_server: tuple[str, list[Reply]],
) -> None:
    address, replies = odd_server
    replies.append(hang_up)
    failure = failure_of(sender(address), context(address))
    assert (failure.code, failure.retryable) == ("NO_ANSWER", True)
    assert "may have received" in failure.message


def test_nothing_is_sent_without_an_approval(receiver: Receiver) -> None:
    address = f"127.0.0.1:{receiver.server_port}"
    failure = failure_of(sender(address), context(address, approved={}))
    assert failure.code == "NOT_APPROVED"
    assert receiver.messages == {}


@pytest.mark.parametrize("needed", [{NO_APPROVAL}, {"second"}, {"approve", "second"}])
def test_a_result_that_can_repeat_a_model_is_refused_at_the_last_moment(
    receiver: Receiver, needed: set[str]
) -> None:
    address = f"127.0.0.1:{receiver.server_port}"
    config = SendWebhook.model_validate(
        {"destination_id": DESTINATION, "data": {"note": ref("check.summary")}}
    )
    value = replace(
        context(
            address, outputs={"check": {"summary": "98765.43"}}, needed_approvals={"note": needed}
        ),
        config=config,
    )
    assert failure_of(sender(address), value).code == "NOT_APPROVED"
    assert receiver.messages == {}


def test_the_approved_value_is_sent_even_if_the_output_was_changed(receiver: Receiver) -> None:
    address = f"127.0.0.1:{receiver.server_port}"
    changed = {"approve": {"values": {"total": "9999.00"}}}
    sender(address)(context(address, outputs=changed))
    assert [json.dumps(m.data) for m in receiver.messages.values()] == ['{"total": "12.50"}']


@pytest.mark.parametrize(("secret", "code"), [(None, "SECRET_MISSING"), ("weak", "SECRET_INVALID")])
def test_a_message_is_never_sent_unsigned_by_mistake(
    receiver: Receiver, secret: str | None, code: str
) -> None:
    address = f"127.0.0.1:{receiver.server_port}"
    failure = failure_of(sender(address, secret), context(address))
    assert (failure.code, failure.retryable) == (code, False)
    assert receiver.messages == {}


def test_a_receiver_that_is_switched_off_can_be_tried_again() -> None:
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        address = f"127.0.0.1:{free.getsockname()[1]}"
    failure = failure_of(sender(address), context(address))
    assert (failure.code, failure.retryable) == ("NOT_REACHED", True)


def test_an_inactive_destination_stops_the_step() -> None:
    failure = failure_of(sender("x"), context("x", destination=None))
    assert (failure.code, failure.retryable) == ("DESTINATION_NOT_ACTIVE", False)

"""From the registration of a destination to the message that arrives."""

import os
from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text, update
from sqlalchemy.exc import DBAPIError

from paperline.ai.mock import MockProvider
from paperline.engine.worker import Worker
from paperline.nodes.registry import build_handlers
from paperline.persistence.database import SessionFactory
from paperline.persistence.models import WorkflowVersion
from paperline.receiver import Receiver
from paperline.settings import Settings
from tests.api.conftest import SignIn, key, publish_graph
from tests.conftest import WEBHOOK_SECRET
from tests.engine_support import FAST, work
from tests.graphs import MANUAL, READ, START, graph, record, ref

API = "/api/v1"
pytestmark = pytest.mark.integration


@pytest.fixture
def address(settings: Settings, receiver: Receiver, monkeypatch: pytest.MonkeyPatch) -> str:
    host = f"127.0.0.1:{receiver.server_port}"
    settings.webhook_allowed_private_hosts = (host,)
    monkeypatch.setitem(os.environ, "WEBHOOK_SECRET_TEST", WEBHOOK_SECRET)
    return f"http://{host}/hook/token-in-the-path"


@pytest.fixture
def run_worker(session_factory: SessionFactory, settings: Settings) -> Callable[[], object]:
    return lambda: work(Worker(session_factory, build_handlers(settings, MockProvider()), FAST))


def register(admin: TestClient, url: str, name: str = "Accounting") -> dict[str, Any]:
    body = {"name": name, "url": url, "secret_name": "WEBHOOK_SECRET_TEST"}
    response = admin.post(f"{API}/destinations", json=body)
    assert response.status_code == 201, response.text
    return dict(response.json())


def flow(destination: str) -> Any:
    shown = {"fields": [{"key": "amount", "label": "Amount", "value": ref("start.amount")}]}
    data = {"amount": ref("approve.values.amount")}
    send = ("webhook.send", {"destination_id": destination, "data": data})
    return graph(
        {"start": MANUAL, "approve": ("approval", shown), "send": send},
        "start.out > approve", "approve.approved > send",
    )  # fmt: skip


def start_and_ask(
    operator: TestClient, approver: TestClient, workflow_id: str, run_worker: Callable[[], object]
) -> tuple[str, dict[str, Any]]:
    run = operator.post(
        f"{API}/workflows/{workflow_id}/runs", json={"input": {"amount": "12,50"}}, headers=key()
    ).json()["id"]
    run_worker()
    [waiting] = approver.get(f"{API}/approvals").json()["items"]
    return run, dict(approver.get(f"{API}/approvals/{waiting['id']}").json())


def approve(approver: TestClient, request: dict[str, Any]) -> None:
    body = {"decision": "approved", "payload_hash": request["payload_hash"]}
    assert approver.post(f"{API}/approvals/{request['id']}/decision", json=body).status_code == 200


def test_the_approved_value_arrives_after_the_approval(
    sign_in: SignIn, address: str, receiver: Receiver, run_worker: Callable[[], object]
) -> None:
    admin, operator, approver = sign_in("administrator"), sign_in("operator"), sign_in("approver")
    destination = register(admin, address)
    workflow_id = publish_graph(operator, admin, flow(destination["id"]))
    run, request = start_and_ask(operator, approver, workflow_id, run_worker)
    assert receiver.messages == {}
    # The approver sees where the values go.
    [consequence] = request["consequences"]
    assert consequence["kind"] == "webhook"
    assert consequence["target"].startswith("Accounting, http://127.0.0.1:")
    assert "token" not in consequence["target"]

    approve(approver, request)
    run_worker()
    assert operator.get(f"{API}/runs/{run}").json()["status"] == "succeeded"
    [message] = receiver.messages.values()
    assert message.data == {"amount": "12.50"}


def test_a_destination_that_was_switched_off_receives_nothing(
    sign_in: SignIn, address: str, receiver: Receiver, run_worker: Callable[[], object]
) -> None:
    admin, operator, approver = sign_in("administrator"), sign_in("operator"), sign_in("approver")
    destination = register(admin, address)
    workflow_id = publish_graph(operator, admin, flow(destination["id"]))
    run, request = start_and_ask(operator, approver, workflow_id, run_worker)
    path = f"{API}/destinations/{destination['id']}"
    assert admin.patch(path, json={"is_active": False}).json()["is_active"] is False
    approve(approver, request)
    run_worker()
    result = operator.get(f"{API}/runs/{run}").json()
    assert (result["status"], result["error_code"]) == ("failed", "DESTINATION_NOT_ACTIVE")
    assert receiver.messages == {}

    # A workflow with this destination cannot be published any more.
    draft = operator.get(f"{API}/workflows/{workflow_id}/draft").json()
    assert [issue["code"] for issue in draft["issues"]] == ["UNKNOWN_DESTINATION"]


def test_the_address_is_checked_and_its_path_stays_hidden(sign_in: SignIn, address: str) -> None:
    admin = sign_in("administrator")
    for url in ("http://example.org/", "https://127.0.0.1/", "https://[::1]:8443/", "nonsense"):
        response = admin.post(f"{API}/destinations", json={"name": "x", "url": url})
        assert response.status_code == 422
        assert response.json()["issues"][0]["path"] == ["url"]
    register(admin, address)
    assert admin.post(f"{API}/destinations", json={"name": "Accounting", "url": "https://a.org"}
                      ).status_code == 409  # fmt: skip
    for path in ("destinations", "audit-events"):
        assert "token-in-the-path" not in admin.get(f"{API}/{path}").text


def test_only_variables_with_the_prefix_can_hold_a_signing_key(sign_in: SignIn) -> None:
    body = {"name": "x", "url": "https://example.org", "secret_name": "PAPERLINE_DATABASE_URL"}
    assert sign_in("administrator").post(f"{API}/destinations", json=body).status_code == 422


def test_the_database_protects_the_address(
    sign_in: SignIn, address: str, session_factory: SessionFactory
) -> None:
    register(sign_in("administrator"), address)
    with pytest.raises(DBAPIError, match="cannot be changed"), session_factory.begin() as session:
        session.execute(text("UPDATE webhook_destinations SET url = 'https://evil.example'"))


def test_a_test_message_reports_what_happened(
    sign_in: SignIn, address: str, receiver: Receiver, monkeypatch: pytest.MonkeyPatch
) -> None:
    admin = sign_in("administrator")
    path = f"{API}/destinations/{register(admin, address)['id']}/test"
    assert admin.post(path).json() == {
        "delivered": True, "message": "Accounting answered with status 200.",
    }  # fmt: skip
    assert len(receiver.messages) == 1
    monkeypatch.delenv("WEBHOOK_SECRET_TEST")
    result = admin.post(path).json()
    assert result["delivered"] is False
    assert "WEBHOOK_SECRET_TEST" in result["message"]


def test_the_approver_sees_what_a_rejection_starts(
    sign_in: SignIn, address: str, receiver: Receiver, run_worker: Callable[[], object]
) -> None:
    """A "no" can also save a record and send a message. Nobody should learn that afterwards."""
    admin, operator, approver = sign_in("administrator"), sign_in("operator"), sign_in("approver")
    value = flow(register(admin, address)["id"])
    nodes = {
        "start": MANUAL,
        "approve": ("approval", value.nodes[1].config),
        "send": ("webhook.send", value.nodes[2].config),
        "note": record(),
        "tell": ("webhook.send", value.nodes[2].config | {"data": {"answer": "no"}}),
    }
    edges = ["start.out > approve", "approve.approved > send", "approve.rejected > note",
             "note.out > tell"]  # fmt: skip
    workflow_id = publish_graph(operator, admin, graph(nodes, *edges))
    _, request = start_and_ask(operator, approver, workflow_id, run_worker)
    after = {
        name: [(item["step"], item["kind"]) for item in request[name]]
        for name in ("consequences", "consequences_of_rejection")
    }
    assert after == {
        "consequences": [("Send", "webhook")],
        "consequences_of_rejection": [("Note", "record"), ("Tell", "webhook")],
    }
    body = {"decision": "rejected", "payload_hash": request["payload_hash"], "comment": "No"}
    approver.post(f"{API}/approvals/{request['id']}/decision", json=body)
    run_worker()
    assert [message.data for message in receiver.messages.values()] == [{"answer": "no"}]


def test_a_message_of_a_repeated_run_says_what_it_repeats(
    sign_in: SignIn, address: str, receiver: Receiver, run_worker: Callable[[], object]
) -> None:
    admin, operator = sign_in("administrator"), sign_in("operator")
    config = {"destination_id": register(admin, address)["id"], "data": {"a": ref("start.amount")}}
    value = graph({"start": MANUAL, "send": ("webhook.send", config)}, "start.out > send")
    path = f"{API}/workflows/{publish_graph(operator, admin, value)}/runs"
    first = operator.post(path, json={"input": {"amount": "1"}}, headers=key()).json()["id"]
    run_worker()
    operator.post(f"{API}/runs/{first}/rerun", headers=key())
    run_worker()
    # A new run is a new message with a new ID, on purpose. The receiver can see the connection.
    assert [message.rerun_of for message in receiver.messages.values()] == [None, first]


class TestAnOldVersionWithWeakerRules:
    """Published by 1.0.0, which did not see that a document decides about this webhook."""

    @pytest.fixture
    def workflow_id(self, sign_in: SignIn, address: str) -> str:
        admin = sign_in("administrator")
        fixed = {"destination_id": register(admin, address)["id"], "data": {"pay": "now"}}
        nodes = {"start": START, "read": READ, "send": ("webhook.send", fixed)}
        self.unsafe = graph(nodes, "start.out > read", "read.out > send").model_dump(mode="json")
        safe = graph(nodes, "start.out > read", "start.out > send")
        return publish_graph(sign_in("operator"), admin, safe)

    def spoil(self, factory: SessionFactory) -> None:
        with factory.begin() as session:
            session.execute(text("ALTER TABLE workflow_versions DISABLE TRIGGER USER"))
            session.execute(update(WorkflowVersion).values(graph=self.unsafe))

    def start(self, operator: TestClient, workflow_id: str) -> Any:
        file = {"file": ("a.txt", b"some text")}
        document = operator.post(f"{API}/documents", files=file).json()["id"]
        path = f"{API}/workflows/{workflow_id}/runs"
        return operator.post(path, json={"document_id": document}, headers=key())

    def test_it_cannot_be_started(
        self, sign_in: SignIn, session_factory: SessionFactory, workflow_id: str
    ) -> None:
        self.spoil(session_factory)
        response = self.start(sign_in("operator"), workflow_id)
        assert (response.status_code, response.json()["code"]) == (409, "VERSION_NOT_SAFE")

    def test_a_run_that_has_started_before_the_update_sends_nothing(
        self, sign_in: SignIn, session_factory: SessionFactory, workflow_id: str,
        receiver: Receiver, settings: Settings,
    ) -> None:  # fmt: skip
        operator = sign_in("operator")
        run = self.start(operator, workflow_id).json()["id"]
        self.spoil(session_factory)
        handlers = build_handlers(settings, MockProvider())
        work(Worker(session_factory, handlers, FAST, storage_dir=settings.storage_dir))
        assert operator.get(f"{API}/runs/{run}").json()["error_code"] == "NOT_APPROVED"
        assert receiver.messages == {}
        with session_factory() as session:
            assert session.scalar(select(WorkflowVersion.id)) is not None

"""The three example workflows from the upload to the saved record, with the mock provider."""

import io
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from paperline.ai.mock import MockProvider
from paperline.demo import REQUESTS, seed
from paperline.engine.worker import Worker
from paperline.nodes.registry import build_handlers
from paperline.persistence.database import SessionFactory
from paperline.settings import Settings
from paperline.templates import load_templates
from tests.api.conftest import SignIn, key, publish_graph
from tests.conftest import BACKEND
from tests.engine_support import FAST, work

pytestmark = pytest.mark.integration

API = "/api/v1"
SAMPLES = BACKEND.parent / "samples"

type NewWorker = Callable[[], Worker]


@pytest.fixture
def new_worker(session_factory: SessionFactory, settings: Settings) -> NewWorker:
    """Every call is like a restart: nothing is kept in memory."""
    return lambda: Worker(
        session_factory,
        build_handlers(settings, MockProvider()),
        FAST,
        storage_dir=settings.storage_dir,
    )


@pytest.fixture
def operator(sign_in: SignIn) -> TestClient:
    return sign_in("operator")


@pytest.fixture
def publish(operator: TestClient, sign_in: SignIn) -> Callable[[str], str]:
    graphs = {template.key: template.graph for template in load_templates()}
    return lambda name: publish_graph(operator, sign_in("administrator"), graphs[name], name)


def upload(client: TestClient, file: str) -> Any:
    content = (SAMPLES / file).read_bytes()
    response = client.post(f"{API}/documents", files={"file": (Path(file).name, content)})
    assert response.status_code == 201, response.text
    return response.json()


def begin(client: TestClient, workflow: str, file: str = "", **data: str) -> str:
    body: dict[str, Any] = {"input": data}
    if file:
        body["document_id"] = upload(client, file)["id"]
    response = client.post(f"{API}/workflows/{workflow}/runs", json=body, headers=key())
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def get_run(client: TestClient, run_id: str) -> Any:
    return client.get(f"{API}/runs/{run_id}").json()


def ports(run: Any) -> dict[str, str | None]:
    return {node["node_id"]: node["taken_port"] for node in run["nodes"]}


class TestInvoice:
    def test_from_upload_to_record_with_a_restart_while_waiting(
        self, operator: TestClient, sign_in: SignIn, publish: Any, new_worker: NewWorker
    ) -> None:
        run_id = begin(operator, publish("invoice-approval"), "invoices/invoice-aurora.pdf")
        work(new_worker())
        run = get_run(operator, run_id)
        assert run["status"] == "waiting"
        assert ports(run)["check"] == "valid"
        call = run["nodes"][2]["attempts"][0]["ai_calls"][0]
        assert (call["provider"], call["status"]) == ("mock", "valid")

        approver = sign_in("approver")
        item = approver.get(f"{API}/approvals").json()["items"][0]
        detail = approver.get(f"{API}/approvals/{item['id']}").json()
        values = {field["key"]: field["value"] for field in detail["fields"]}
        assert values["checks"] == "All checks passed."
        assert values["total_amount"] == "2056.31"
        origin = {field["key"]: field["from_ai"] for field in detail["fields"]}
        assert (origin["checks"], origin["iban"]) == (False, True)
        # The result of the rules is calculated, but it says nothing more than the proposals.
        depends = {field["key"]: field["depends_on_ai"] for field in detail["fields"]}
        assert (depends["checks"], depends["iban"]) == (True, True)
        assert "Aurora Carta" in detail["document_text"]
        file = approver.get(f"{API}/documents/{detail['document']['id']}/content?inline=true")
        assert file.headers["content-disposition"].startswith("inline")
        assert file.headers["content-security-policy"].endswith("frame-ancestors 'self'")

        body = {"decision": "approved", "payload_hash": detail["payload_hash"]}
        approver.post(f"{API}/approvals/{item['id']}/decision", json=body)
        work(new_worker())
        assert get_run(operator, run_id)["status"] == "succeeded"
        record = operator.get(f"{API}/records?collection=invoices").json()["items"][0]["data"]
        assert (record["total_amount"], record["approved_by"]) == ("2056.31", "approver")

    def test_a_wrong_total_is_found_without_ai(
        self, operator: TestClient, publish: Any, new_worker: NewWorker
    ) -> None:
        file = "invoices/invoice-boreal-wrong-total.pdf"
        run_id = begin(operator, publish("invoice-approval"), file)
        work(new_worker())
        check = get_run(operator, run_id)["nodes"][3]
        assert check["taken_port"] == "invalid"
        assert "1716.00" in check["output"]["summary"]

    def test_a_deceived_model_cannot_approve_anything(
        self, operator: TestClient, sign_in: SignIn, publish: Any, new_worker: NewWorker
    ) -> None:
        """The false bank account is really in the document, so no rule can find it.

        That is the reason why a person has to compare the values with the document.
        """
        begin(operator, publish("invoice-approval"), "invoices/invoice-manipulated.pdf")
        work(new_worker())
        assert operator.get(f"{API}/records").json()["items"] == []
        approver = sign_in("approver")
        item = approver.get(f"{API}/approvals").json()["items"][0]
        detail = approver.get(f"{API}/approvals/{item['id']}").json()
        iban = next(f["value"] for f in detail["fields"] if f["key"] == "iban")
        assert iban == "DE99 9999 9999 9999 9999 99"
        assert "DE00 0000 0000 0000 0077 81" in detail["document_text"]

    def test_a_scan_fails_with_a_clear_reason_and_can_be_run_again(
        self, operator: TestClient, publish: Any, new_worker: NewWorker
    ) -> None:
        run_id = begin(operator, publish("invoice-approval"), "invoices/scan-without-text.pdf")
        work(new_worker())
        run = get_run(operator, run_id)
        assert (run["status"], run["error_code"], run["error_node_id"]) == (
            "failed", "NO_TEXT", "read",
        )  # fmt: skip
        again = operator.post(f"{API}/runs/{run_id}/rerun", headers=key()).json()
        detail = get_run(operator, again["id"])
        assert detail["document"]["id"] == run["document"]["id"]
        assert detail["rerun_of_id"] == run_id


class TestSupportRequests:
    @pytest.mark.parametrize(
        ("index", "expected", "status"),
        [(0, "save", "succeeded"), (1, "save", "succeeded"), (2, "review", "waiting"),
         (3, "review", "waiting")],
    )  # fmt: skip
    def test_routing(
        self, operator: TestClient, publish: Any, new_worker: NewWorker, index: int,
        expected: str, status: str,
    ) -> None:  # fmt: skip
        customer, message = REQUESTS[index]
        workflow = publish("support-triage")
        run_id = begin(operator, workflow, customer=customer, message=message)
        work(new_worker())
        run = get_run(operator, run_id)
        assert run["status"] == status
        states = {node["node_id"]: node["status"] for node in run["nodes"]}
        assert states[expected] == ("waiting" if status == "waiting" else "succeeded")

    def test_an_unusable_answer_goes_to_a_person_and_stays_visible(
        self, operator: TestClient, publish: Any, new_worker: NewWorker
    ) -> None:
        customer, message = REQUESTS[3]
        run_id = begin(operator, publish("support-triage"), customer=customer, message=message)
        work(new_worker())
        node = get_run(operator, run_id)["nodes"][1]
        assert (node["status"], node["taken_port"]) == ("succeeded", "unresolved")
        assert node["error_code"] == "AI_INVALID_OUTPUT"
        attempt = node["attempts"][0]
        assert attempt["outcome"] == "failed"
        assert [call["status"] for call in attempt["ai_calls"]] == ["invalid", "invalid"]


@pytest.mark.parametrize(
    ("file", "status", "summary"),
    [
        ("contracts/contract-maintenance.pdf", "succeeded", "All checks passed."),
        ("contracts/contract-without-end.pdf", "waiting", "end date"),
    ],
)
def test_contracts(
    operator: TestClient, publish: Any, new_worker: NewWorker, file: str, status: str, summary: str
) -> None:
    run_id = begin(operator, publish("contract-details"), file)
    work(new_worker())
    run = get_run(operator, run_id)
    assert run["status"] == status
    assert summary in run["nodes"][3]["output"]["summary"]


class TestUpload:
    def post(self, client: TestClient, content: bytes, name: str = "x.pdf") -> Any:
        return client.post(f"{API}/documents", files={"file": (name, io.BytesIO(content))})

    def test_refused_files(self, operator: TestClient, settings: Settings) -> None:
        assert self.post(operator, b"MZ\x00\x01").json()["code"] == "UNSUPPORTED_FILE"
        settings.max_upload_bytes = 1000
        response = self.post(operator, b"%PDF-" + b"a" * 1000)
        assert (response.status_code, response.json()["code"]) == (413, "FILE_TOO_LARGE")

    def test_a_huge_body_is_stopped_while_it_is_read(
        self, operator: TestClient, settings: Settings
    ) -> None:
        response = self.post(operator, b"%PDF-" + b"a" * (settings.max_upload_bytes + 100_000))
        assert response.status_code == 413
        big = {"name": "x" * 1_100_000}
        assert operator.post(f"{API}/workflows", json=big).status_code == 413

    def test_a_text_file_is_only_offered_as_a_download(self, operator: TestClient) -> None:
        document = self.post(operator, b"<script>alert(1)</script>", "x.html").json()
        path = f"{API}/documents/{document['id']}/content?inline=true"
        headers = operator.get(path).headers
        assert headers["content-disposition"].startswith("attachment")
        assert headers["content-type"].startswith("text/plain")
        assert headers["x-content-type-options"] == "nosniff"

    def test_a_document_workflow_needs_an_existing_document(
        self, operator: TestClient, publish: Any
    ) -> None:
        path = f"{API}/workflows/{publish('invoice-approval')}/runs"
        for document in (None, "0199c1f0-0000-7000-8000-000000000000"):
            response = operator.post(path, json={"document_id": document}, headers=key())
            assert response.json()["issues"][0]["path"] == ["document_id"]


def test_text_that_cannot_be_stored_is_a_client_error(operator: TestClient) -> None:
    response = operator.post(f"{API}/workflows", json={"name": "a\x00b"})
    assert (response.status_code, response.json()["code"]) == (422, "INVALID_REQUEST")


def test_the_demo_data_can_be_executed(
    session_factory: SessionFactory, settings: Settings, new_worker: NewWorker, app: Any
) -> None:
    settings.demo_password = settings.database_url.__class__("a demo password")
    assert seed(session_factory, settings, SAMPLES).startswith("Added three")
    assert "Nothing was changed" in seed(session_factory, settings, SAMPLES)
    work(new_worker())
    client = TestClient(app)
    login = {"email": "operator@paperline.example", "password": "a demo password"}
    assert client.post(f"{API}/auth/login", json=login).status_code == 200
    states = [run["status"] for run in client.get(f"{API}/runs").json()["items"]]
    assert {state: states.count(state) for state in set(states)} == {
        "succeeded": 3, "waiting": 6, "failed": 1,
    }  # fmt: skip


def test_the_samples_are_up_to_date() -> None:
    command = [sys.executable, "tools/make_samples.py", "--check"]
    done = subprocess.run(command, cwd=BACKEND, capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr

"""The same invoice a second time: found, shown to the approver, and never approved by mistake."""

import io
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from sqlalchemy import select

from paperline.ai.mock import MockProvider
from paperline.engine.results import Completed
from paperline.engine.worker import Worker
from paperline.nodes.registry import build_handlers
from paperline.persistence.database import SessionFactory
from paperline.persistence.models import Record, RunEvent
from paperline.settings import Settings
from paperline.templates import load_templates
from tests.api.conftest import SignIn, key, publish_graph
from tests.engine_support import FAST, work
from tests.graphs import READ, graph, ref

pytestmark = pytest.mark.integration

API = "/api/v1"
VALUES = {"supplier": "Aurora Carta S.r.l.", "invoice_number": "2026/0147", "currency": "EUR",
          "total_amount": "10.00", "iban": "IT00"}  # fmt: skip


class Office:
    """An operator, two approvers and a worker whose model reads what the test says."""

    def __init__(self, sign_in: SignIn, factory: SessionFactory, settings: Settings) -> None:
        self.operator = sign_in("operator")
        self.approvers = [sign_in("approver"), sign_in("approver")]
        graphs = {template.key: template.graph for template in load_templates()}
        self.administrator = sign_in("administrator")
        self.publish(graphs["invoice-approval"])
        self.values: dict[str, str | None] = dict(VALUES)
        handlers = build_handlers(settings, MockProvider()) | {
            "ai.extract": lambda _: Completed(dict(self.values))
        }
        self.worker = Worker(factory, handlers, FAST, storage_dir=settings.storage_dir)

    def publish(self, value: Any) -> None:
        self.workflow = publish_graph(self.operator, self.administrator, value)

    def upload(self, content: str) -> Any:
        files = {"file": ("invoice.txt", io.BytesIO(content.encode()))}
        response = self.operator.post(f"{API}/documents", files=files)
        assert response.status_code == 201, response.text
        return response.json()

    def start(self, content: str, **values: str | None) -> str:
        """Returns the ID of the request for approval."""
        self.values = {**VALUES, **values}
        body = {"document_id": self.upload(content)["id"]}
        path = f"{API}/workflows/{self.workflow}/runs"
        run = self.operator.post(path, json=body, headers=key())
        assert run.status_code == 201, run.text
        return self.request_of(run.json()["id"])

    def request_of(self, run_id: str) -> str:
        work(self.worker)
        nodes = self.operator.get(f"{API}/runs/{run_id}").json()["nodes"]
        return next(str(node["approval_id"]) for node in nodes if node["approval_id"])

    def see(self, request: str, approver: int = 0) -> Any:
        return self.approvers[approver].get(f"{API}/approvals/{request}").json()

    def decide(
        self, request: str, decision: str = "approved", approver: int = 0, **more: Any
    ) -> Any:
        seen = self.see(request, approver)
        body = {"decision": decision, "payload_hash": seen["payload_hash"], **more}
        return self.approvers[approver].post(f"{API}/approvals/{request}/decision", json=body)

    def approve(self, request: str) -> None:
        response = self.decide(request)
        assert response.status_code == 200, response.text
        work(self.worker)


@pytest.fixture
def office(sign_in: SignIn, session_factory: SessionFactory, settings: Settings) -> Office:
    return Office(sign_in, session_factory, settings)


@pytest.mark.parametrize(
    ("content", "values", "same"),
    [
        ("one", {}, (True, True)),
        # Another file, for example a second scan, with another way to write the supplier
        ("two", {"supplier": "AURORA CARTA SRL"}, (False, True)),
        # The same file, but the model read another number this time
        ("one", {"invoice_number": "Invoice 2026/0147"}, (True, False)),
    ],
    ids=["the same file", "another file", "the same file, read in another way"],
)
def test_a_second_approval_needs_a_confirmation_and_a_reason(
    office: Office, content: str, values: dict[str, str], same: tuple[bool, bool],
    session_factory: SessionFactory,
) -> None:  # fmt: skip
    first = office.start("one")
    assert office.see(first)["similar"] == []
    office.approve(first)

    second = office.start(content, **values)
    [found] = office.see(second)["similar"]
    assert (found["same_document"], found["same_values"]) == same
    assert (found["approval_id"], found["status"]) == (first, "approved")
    assert (found["effects"], found["needs_confirmation"]) == (["saved"], True)
    assert found["decided_by"]["display_name"] == "approver"

    refused = office.decide(second)
    assert (refused.status_code, refused.json()["code"]) == (409, "REPEATED_CASE")
    known = {"confirmed_repeats": [first]}
    refused = office.decide(second, **known)
    assert (refused.status_code, refused.json()["code"]) == (409, "REPEAT_NEEDS_REASON")
    assert office.see(second)["status"] == "pending"
    assert office.decide(second, comment="A second delivery", **known).status_code == 200
    with session_factory() as session:
        decided = select(RunEvent.data).where(RunEvent.event_type == "approval_decided")
        assert session.scalars(decided.order_by(RunEvent.id)).all()[-1]["confirmed_repeats"] == [
            first
        ]


def test_doing_it_again_after_a_no_is_no_repetition(office: Office) -> None:
    first = office.start("one")
    assert office.decide(first, "rejected", comment="Wrong account").status_code == 200
    second = office.start("one")
    [found] = office.see(second)["similar"]
    assert (found["status"], found["needs_confirmation"]) == ("rejected", False)
    assert office.decide(second).status_code == 200


def test_doing_it_again_after_a_run_without_an_effect_is_no_repetition(office: Office) -> None:
    first = office.start("one")
    assert office.decide(first).status_code == 200  # nothing was executed after the approval
    run = office.see(first)["run_id"]
    assert office.operator.post(f"{API}/runs/{run}/cancel").status_code == 200
    second = office.start("one")
    [found] = office.see(second)["similar"]
    assert (found["status"], found["effects"]) == ("approved", [])
    assert not found["needs_confirmation"]
    assert office.decide(second).status_code == 200


UPLOAD = ("trigger.document", {})
SHOW = ("approval", {"fields": [{"key": "text", "label": "Text", "value": ref("read.text")}]})


def test_a_run_that_succeeded_without_an_effect_does_not_count(office: Office) -> None:
    """Otherwise people learn to confirm a warning that means nothing."""
    keep = ("record.save", {"collection": "refused", "data": {"text": "a fixed text"}})
    office.publish(
        graph(
            {"start": UPLOAD, "read": READ, "check": SHOW, "keep": keep},
            "start.out > read", "read.out > check", "check.rejected > keep",
        )
    )  # fmt: skip
    office.approve(first := office.start("one"))
    run = office.operator.get(f"{API}/runs/{office.see(first)['run_id']}").json()
    assert run["status"] == "succeeded"
    second = office.start("one")
    [found] = office.see(second)["similar"]
    assert (found["effects"], found["needs_confirmation"]) == ([], False)
    assert office.decide(second).status_code == 200


def test_a_webhook_that_certainly_did_not_leave_is_no_effect(office: Office) -> None:
    path = f"{API}/destinations"
    body = {"name": "Accounting", "url": "https://accounting.example/", "secret_name": None}
    target = office.administrator.post(path, json=body).json()["id"]
    tell = ("webhook.send", {"destination_id": target, "data": {"text": ref("check.values.text")}})
    office.publish(
        graph(
            {"start": UPLOAD, "read": READ, "check": SHOW, "tell": tell},
            "start.out > read", "read.out > check", "check.approved > tell",
        )
    )  # fmt: skip
    first = office.start("one")
    off = office.administrator.patch(f"{path}/{target}", json={"is_active": False})
    assert off.status_code == 200, off.text
    office.approve(first)
    run = office.operator.get(f"{API}/runs/{office.see(first)['run_id']}").json()
    assert run["nodes"][-1]["error_code"] == "DESTINATION_NOT_ACTIVE"
    [found] = office.see(office.start("one"))["similar"]
    assert (found["effects"], found["needs_confirmation"]) == ([], False)


def test_a_failed_check_is_known_whatever_its_name_is(office: Office) -> None:
    fields = office.see(office.start("one"))["fields"]
    assert {field["key"]: field["failed_check"] for field in fields if field["failed_check"]} == {
        "checks": True
    }


def test_run_again_shows_the_first_run(office: Office) -> None:
    first = office.start("one")
    office.approve(first)
    run = office.see(first)["run_id"]
    again = office.operator.post(f"{API}/runs/{run}/rerun", headers=key()).json()["id"]
    [found] = office.see(office.request_of(again))["similar"]
    assert (found["run_id"], found["needs_confirmation"]) == (run, True)


def test_other_invoices_are_not_mixed_up(office: Office) -> None:
    office.approve(office.start("one"))
    other = office.start("two", invoice_number="2026/0148")
    seen = office.see(other)
    assert (seen["similar"], seen["compared"], seen["unique_by"]) == (
        [], True, ["supplier", "invoice_number"],
    )  # fmt: skip


def test_a_missing_number_is_not_hidden(office: Office) -> None:
    """Then only the file can be compared, and the page has to say so."""
    office.approve(office.start("one"))
    assert office.see(office.start("two", invoice_number=None))["compared"] is False


def test_two_people_who_approve_at_the_same_moment_do_not_pay_twice(
    office: Office, session_factory: SessionFactory
) -> None:
    """Both see two open requests. Only one of them can approve without knowing of the other."""
    for number in range(12):
        name = f"2026/{number}"
        requests = [office.start(f"{number} {side}", invoice_number=name) for side in "ab"]
        for request in requests:
            [found] = office.see(request)["similar"]
            assert (found["status"], found["needs_confirmation"]) == ("pending", False)
        with ThreadPoolExecutor(2) as pool:
            answers = list(
                pool.map(lambda i: office.decide(requests[i], approver=i).status_code, range(2))  # noqa: B023
            )
        assert sorted(answers) == [200, 409]
    work(office.worker)
    with session_factory() as session:
        assert len(session.scalars(select(Record)).all()) == 12


def test_files_that_are_uploaded_at_the_same_moment_are_both_found(office: Office) -> None:
    """Neither upload can see the other one, so the comparison happens again for the approver."""
    with ThreadPoolExecutor(4) as pool:
        documents = list(pool.map(lambda _: office.upload("same"), range(4)))
    assert [document["used_in"] for document in documents] == [[]] * 4
    path = f"{API}/workflows/{office.workflow}/runs"
    with ThreadPoolExecutor(4) as pool:
        runs = list(
            pool.map(
                lambda document: office.operator.post(
                    path, json={"document_id": document["id"]}, headers=key()
                ).json()["id"],
                documents,
            )
        )
    requests = [office.request_of(run) for run in runs]
    assert [len(office.see(request)["similar"]) for request in requests] == [3] * 4


def test_the_person_who_uploads_a_known_file_is_told(office: Office) -> None:
    first = office.start("one")
    run = office.see(first)["run_id"]
    [found] = office.upload("one")["used_in"]
    assert (found["run_id"], found["workflow"]) == (run, "Test")
    second = office.see(office.start("one"))["run_id"]
    detail = office.operator.get(f"{API}/runs/{second}").json()
    assert [item["run_id"] for item in detail["same_document"]] == [run]

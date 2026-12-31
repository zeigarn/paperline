from typing import Any

import pytest
from fastapi.testclient import TestClient

from paperline.persistence.database import SessionFactory
from paperline.settings import Settings
from tests.api.conftest import SignIn, key, publish_graph
from tests.engine_support import ask, make_worker, work
from tests.graphs import MANUAL, graph, record, ref

pytestmark = pytest.mark.integration

API = "/api/v1"


def simple(**data: object) -> Any:
    return graph({"start": MANUAL, "save": record(**data)}, "start.out > save")


def with_approval() -> Any:
    fields = [{"key": "total", "label": "Total", "value": ref("start.amount")}]
    return graph(
        {"start": MANUAL, "approve": ("approval", {"fields": fields}), "save": record()},
        "start.out > approve", "approve.approved > save",
    )  # fmt: skip


class TestDraftsAndVersions:
    def test_a_draft_can_have_errors_but_cannot_be_published(self, sign_in: SignIn) -> None:
        operator, admin = sign_in("operator"), sign_in("administrator")
        workflow = operator.post(f"{API}/workflows", json={"name": "Invoices"}).json()
        path = f"{API}/workflows/{workflow['id']}"
        draft = operator.get(f"{path}/draft").json()
        assert [issue["code"] for issue in draft["issues"]] == ["NO_TRIGGER"]
        refused = admin.post(f"{path}/versions", json={"revision": 1})
        assert refused.json()["code"] == "WORKFLOW_INVALID"
        assert refused.json()["issues"][0]["code"] == "NO_TRIGGER"

    def test_two_tabs_cannot_overwrite_each_other(self, sign_in: SignIn) -> None:
        operator = sign_in("operator")
        workflow = operator.post(f"{API}/workflows", json={"name": "Invoices"}).json()
        path = f"{API}/workflows/{workflow['id']}/draft"
        etag = operator.get(path).headers["etag"]
        body = simple().model_dump(mode="json")
        assert operator.put(path, json=body, headers={"If-Match": etag}).json()["revision"] == 2
        late = operator.put(path, json=body, headers={"If-Match": etag})
        assert (late.status_code, late.json()["code"]) == (412, "DRAFT_CHANGED")

    def test_publishing_needs_the_revision_that_was_reviewed(self, sign_in: SignIn) -> None:
        operator, admin = sign_in("operator"), sign_in("administrator")
        workflow_id = publish_graph(operator, admin, simple())
        path = f"{API}/workflows/{workflow_id}"
        body = simple(extra="new").model_dump(mode="json")
        operator.put(f"{path}/draft", json=body, headers={"If-Match": "1"})
        assert admin.get(path).json()["has_unpublished_changes"] is True
        assert admin.post(f"{path}/versions", json={"revision": 1}).status_code == 412
        assert admin.post(f"{path}/versions", json={"revision": 2}).json()["version_number"] == 2
        assert admin.get(path).json()["has_unpublished_changes"] is False
        versions = operator.get(f"{path}/versions").json()
        assert [version["version_number"] for version in versions] == [2, 1]
        old = operator.get(f"{path}/versions/1").json()
        assert old["graph"]["nodes"][1]["config"]["data"] == {"done": True}

    def test_a_graph_with_unknown_parts_is_refused(self, sign_in: SignIn) -> None:
        body = {"name": "x", "graph": {"nodes": [], "edges": [], "script": "rm"}}
        assert sign_in("operator").post(f"{API}/workflows", json=body).status_code == 422


class TestRuns:
    @pytest.fixture
    def operator(self, sign_in: SignIn) -> TestClient:
        return sign_in("operator")

    @pytest.fixture
    def workflow(self, operator: TestClient, sign_in: SignIn) -> str:
        return publish_graph(operator, sign_in("administrator"), simple(a=ref("start.amount")))

    def begin(self, client: TestClient, workflow: str, **more: Any) -> Any:
        arguments = {"json": {"input": {"amount": "1.234,50"}}, "headers": key()} | more
        return client.post(f"{API}/workflows/{workflow}/runs", **arguments)

    def test_from_start_to_saved_record(
        self, operator: TestClient, workflow: str, session_factory: SessionFactory
    ) -> None:
        started = self.begin(operator, workflow)
        assert (started.status_code, started.json()["status"]) == (201, "running")
        work(make_worker(session_factory))
        run = operator.get(f"{API}/runs/{started.json()['id']}").json()
        assert run["status"] == "succeeded"
        assert run["input"] == {"amount": "1234.50"}
        assert [(n["node_id"], n["status"]) for n in run["nodes"]] == [
            ("start", "succeeded"), ("save", "succeeded"),
        ]  # fmt: skip
        assert run["nodes"][1]["attempts"][0]["outcome"] == "succeeded"
        records = operator.get(f"{API}/records?collection=results").json()["items"]
        assert records[0]["data"] == {"a": "1234.50"}
        events = operator.get(f"{API}/runs/{run['id']}/events").json()["items"]
        assert [e["event_type"] for e in events] == [
            "run_started", "node_started", "node_succeeded", "run_succeeded",
        ]  # fmt: skip

    def test_repeating_a_request_returns_the_same_run(
        self, operator: TestClient, workflow: str
    ) -> None:
        headers = key()
        first = self.begin(operator, workflow, headers=headers)
        second = self.begin(operator, workflow, headers=headers)
        assert (first.status_code, second.status_code) == (201, 200)
        assert first.json()["id"] == second.json()["id"]
        other = self.begin(operator, workflow, headers=headers, json={"input": {"amount": 1}})
        assert other.json()["code"] == "IDEMPOTENCY_KEY_REUSED"
        assert self.begin(operator, workflow, headers={}).status_code == 422

    def test_a_repeated_request_finds_its_run_whatever_has_changed_since(
        self, operator: TestClient, workflow: str, settings: Settings
    ) -> None:
        """The first answer was lost. The person must not get an error or start a second run."""
        settings.max_active_runs_per_user = 1
        headers = key()
        first = self.begin(operator, workflow, headers=headers).json()["id"]
        assert self.begin(operator, workflow).status_code == 429
        assert self.begin(operator, workflow, headers=headers).json()["id"] == first
        archived = operator.patch(f"{API}/workflows/{workflow}", json={"archived": True})
        assert archived.status_code == 200
        assert self.begin(operator, workflow).json()["code"] == "WORKFLOW_ARCHIVED"
        assert self.begin(operator, workflow, headers=headers).json()["id"] == first

    @pytest.mark.parametrize(
        ("data", "path"),
        [({}, "amount"), ({"amount": "1,234"}, "amount"), ({"amount": 1, "x": 1}, "x")],
    )
    def test_invalid_input_names_the_field(
        self, operator: TestClient, workflow: str, data: dict[str, object], path: str
    ) -> None:
        body = self.begin(operator, workflow, json={"input": data}).json()
        assert body["code"] == "INVALID_INPUT"
        assert body["issues"][0]["path"] == ["input", path]

    def test_only_published_and_active_workflows_start(
        self, operator: TestClient, workflow: str
    ) -> None:
        draft = operator.post(f"{API}/workflows", json={"name": "Draft"}).json()["id"]
        assert self.begin(operator, draft).json()["code"] == "NOT_PUBLISHED"
        operator.patch(f"{API}/workflows/{workflow}", json={"archived": True})
        assert self.begin(operator, workflow).json()["code"] == "WORKFLOW_ARCHIVED"

    def test_a_run_keeps_its_version(
        self, operator: TestClient, workflow: str, sign_in: SignIn, session_factory: SessionFactory
    ) -> None:
        run_id = self.begin(operator, workflow).json()["id"]
        path = f"{API}/workflows/{workflow}"
        changed = simple(a="changed").model_dump(mode="json")
        operator.put(f"{path}/draft", json=changed, headers={"If-Match": "1"})
        sign_in("administrator").post(f"{path}/versions", json={"revision": 2})
        work(make_worker(session_factory))
        assert operator.get(f"{API}/runs/{run_id}").json()["version_number"] == 1
        assert operator.get(f"{API}/records").json()["items"][0]["data"] == {"a": "1234.50"}

        again = operator.post(f"{API}/runs/{run_id}/rerun", headers=key()).json()
        assert again["version_number"] == 2
        assert operator.get(f"{API}/runs/{again['id']}").json()["rerun_of_id"] == run_id

    def test_the_number_of_active_runs_is_limited(
        self, operator: TestClient, workflow: str, settings: Settings
    ) -> None:
        settings.max_active_runs_per_user = 2
        results = [self.begin(operator, workflow).status_code for _ in range(3)]
        assert results == [201, 201, 429]

    def test_cancelling_works_once(self, operator: TestClient, workflow: str) -> None:
        run_id = self.begin(operator, workflow).json()["id"]
        path = f"{API}/runs/{run_id}/cancel"
        assert operator.post(path).json()["status"] == "cancelled"
        assert operator.post(path).json()["code"] == "RUN_FINISHED"

    def test_pages_do_not_repeat_or_skip_rows(self, operator: TestClient, workflow: str) -> None:
        created = [self.begin(operator, workflow).json()["id"] for _ in range(5)]
        seen: list[str] = []
        cursor = ""
        for _ in range(3):
            page = operator.get(f"{API}/runs?limit=2{cursor}").json()
            seen += [run["id"] for run in page["items"]]
            self.begin(operator, workflow)  # a new row must not move the next page
            cursor = f"&cursor={page['next_cursor']}"
        assert page["next_cursor"] is None
        assert seen == created[::-1]
        assert operator.get(f"{API}/runs?status=succeeded").json()["items"] == []


class TestApprovals:
    def test_the_decision_belongs_to_the_values_on_the_screen(
        self, sign_in: SignIn, session_factory: SessionFactory
    ) -> None:
        operator, approver = sign_in("operator"), sign_in("approver")
        workflow = publish_graph(operator, sign_in("administrator"), with_approval())
        started = operator.post(
            f"{API}/workflows/{workflow}/runs", json={"input": {"amount": 5}}, headers=key()
        ).json()
        work(make_worker(session_factory, approval=ask))

        item = approver.get(f"{API}/approvals").json()["items"][0]
        assert (item["run_id"], item["step"], item["can_decide"]) == (
            started["id"],
            "Approve",
            True,
        )
        path = f"{API}/approvals/{item['id']}"
        detail = approver.get(path).json()
        assert detail["fields"] == [
            {
                "key": "total",
                "label": "Total",
                "value": "12.50",
                "from_ai": False,
                "depends_on_ai": False,
                "failed_check": False,
            }
        ]

        def decide(**body: str) -> Any:
            return approver.post(f"{path}/decision", json={"decision": "approved"} | body)

        assert decide(payload_hash="0" * 64).json()["code"] == "PAYLOAD_MISMATCH"
        without_reason = decide(decision="rejected", payload_hash=detail["payload_hash"])
        assert without_reason.status_code == 422
        done = decide(payload_hash=detail["payload_hash"], comment="ok").json()
        assert (done["status"], done["comment"]) == ("approved", "ok")
        assert decide(payload_hash=detail["payload_hash"]).json()["code"] == "ALREADY_DECIDED"
        assert approver.get(f"{API}/approvals").json()["items"] == []
        assert len(approver.get(f"{API}/approvals?state=closed").json()["items"]) == 1

        work(make_worker(session_factory))
        assert operator.get(f"{API}/runs/{started['id']}").json()["status"] == "succeeded"

    def test_nobody_decides_about_their_own_run(
        self, sign_in: SignIn, session_factory: SessionFactory
    ) -> None:
        both = sign_in("operator", "approver")
        workflow = publish_graph(both, sign_in("administrator"), with_approval())
        both.post(f"{API}/workflows/{workflow}/runs", json={"input": {"amount": 5}}, headers=key())
        work(make_worker(session_factory))
        item = both.get(f"{API}/approvals").json()["items"][0]
        assert item["can_decide"] is False
        path = f"{API}/approvals/{item['id']}"
        body = {"decision": "approved", "payload_hash": both.get(path).json()["payload_hash"]}
        response = both.post(f"{path}/decision", json=body)
        assert (response.status_code, response.json()["code"]) == (403, "SELF_APPROVAL")

"""Every route with every role. A new route that is missing here fails the first test."""

import pytest
from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from tests.api.conftest import SignIn

pytestmark = pytest.mark.integration

PUBLIC = {"public"}
ANYBODY = {"administrator", "operator", "approver"}
EDITORS = {"administrator", "operator"}
ADMIN, OPERATOR, APPROVER = {"administrator"}, {"operator"}, {"approver"}

ACCESS = {
    "GET /health/live": PUBLIC,
    "GET /health/ready": PUBLIC,
    "POST /auth/login": PUBLIC,
    "POST /auth/logout": ANYBODY,
    "GET /auth/me": ANYBODY,
    "POST /auth/password": ANYBODY,
    "GET /users": ADMIN,
    "POST /users": ADMIN,
    "PATCH /users/{user_id}": ADMIN,
    "GET /node-types": ANYBODY,
    "GET /workflow-templates": EDITORS,
    "GET /workflows": ANYBODY,
    "POST /workflows": EDITORS,
    "GET /workflows/{workflow_id}": ANYBODY,
    "PATCH /workflows/{workflow_id}": EDITORS,
    "GET /workflows/{workflow_id}/draft": EDITORS,
    "PUT /workflows/{workflow_id}/draft": EDITORS,
    "POST /workflows/{workflow_id}/draft/validate": EDITORS,
    "GET /workflows/{workflow_id}/versions": ANYBODY,
    "POST /workflows/{workflow_id}/versions": ADMIN,
    "GET /workflows/{workflow_id}/versions/{number}": ANYBODY,
    "POST /documents": OPERATOR,
    "GET /documents/{document_id}": ANYBODY,
    "GET /documents/{document_id}/content": ANYBODY,
    "POST /workflows/{workflow_id}/runs": OPERATOR,
    "GET /runs": ANYBODY,
    "GET /runs/{run_id}": ANYBODY,
    "GET /runs/{run_id}/events": ANYBODY,
    "POST /runs/{run_id}/cancel": OPERATOR,
    "POST /runs/{run_id}/rerun": OPERATOR,
    "GET /approvals": APPROVER,
    "GET /approvals/{approval_id}": APPROVER,
    "POST /approvals/{approval_id}/decision": APPROVER,
    "GET /records": EDITORS,
    "GET /records/collections": EDITORS,
    "GET /destinations": EDITORS,
    "POST /destinations": ADMIN,
    "PATCH /destinations/{destination_id}": ADMIN,
    "POST /destinations/{destination_id}/test": ADMIN,
    "GET /audit-events": ADMIN,
    "GET /metrics/overview": ANYBODY,
    "GET /metrics/steps": ANYBODY,
    "GET /system/status": ADMIN,
}
PREFIX = "/api/v1"


def routes(app: FastAPI) -> set[str]:
    return {
        f"{method} {path.removeprefix(PREFIX)}"
        for path, operations in app.openapi()["paths"].items()
        for method in (name.upper() for name in operations)
    }


def test_the_table_lists_every_route(app: FastAPI) -> None:
    assert routes(app) == set(ACCESS)
    hidden = [r.path for r in app.routes if isinstance(r, APIRoute) and not r.include_in_schema]
    assert hidden == []


def call(client: TestClient, route: str) -> int:
    method, path = route.split(" ")
    unknown = "0199c1f0-0000-7000-8000-000000000000"
    for name in ("user_id", "workflow_id", "run_id", "approval_id", "document_id",
                 "destination_id"):  # fmt: skip
        path = path.replace(f"{{{name}}}", unknown)
    path = path.replace("{number}", "1")
    body = {} if method in ("POST", "PUT", "PATCH") else None
    return client.request(method, PREFIX + path, json=body).status_code


def test_without_a_session_only_public_routes_answer(app: FastAPI) -> None:
    for route, allowed in ACCESS.items():
        status = call(TestClient(app), route)
        # An empty login is refused as invalid (422) and not as unauthorised.
        assert (status != 401) is (allowed == PUBLIC), f"{route}: {status}"


@pytest.mark.parametrize("role", sorted(ANYBODY))
def test_each_role_reaches_exactly_its_routes(sign_in: SignIn, role: str) -> None:
    client = sign_in(role)
    # Signing out ends the session, so it comes last.
    for route, allowed in sorted(ACCESS.items(), key=lambda item: "logout" in item[0]):
        status = call(client, route)
        expected = allowed != PUBLIC and role not in allowed
        assert (status in (401, 403)) is expected, f"{role} {route}: {status}"


def test_a_user_with_several_roles_can_do_everything_of_each(sign_in: SignIn) -> None:
    client = sign_in("operator", "approver")
    assert client.get(f"{PREFIX}/approvals").status_code == 200
    assert client.get(f"{PREFIX}/records").status_code == 200
    assert client.get(f"{PREFIX}/users").status_code == 403

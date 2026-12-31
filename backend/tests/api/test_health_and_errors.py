import re

import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient
from pydantic import SecretStr

from paperline.api.app import create_app
from paperline.persistence.database import SessionFactory
from paperline.settings import Settings

pytestmark = pytest.mark.integration

ORIGIN = "http://localhost:8088"


@pytest.fixture
def client(session_factory: SessionFactory) -> TestClient:
    settings = Settings(database_url=SecretStr("unused"), _env_file=None)
    app = create_app(settings, session_factory)
    router = APIRouter()

    @router.post("/test/echo")
    def echo(password: int) -> int:
        return password

    @router.get("/test/crash")
    def crash() -> None:
        raise RuntimeError("secret detail")

    app.include_router(router)
    return TestClient(app, raise_server_exceptions=False)


def test_health(client: TestClient) -> None:
    assert client.get("/api/v1/health/live").json() == {"status": "ok"}
    assert client.get("/api/v1/health/ready").json() == {"status": "ok"}


def test_an_unexpected_error_does_not_leak_details(client: TestClient) -> None:
    response = client.get("/test/crash")
    assert response.status_code == 500
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json()["code"] == "INTERNAL_ERROR"
    assert "secret detail" not in response.text


def test_a_validation_error_does_not_repeat_the_value(client: TestClient) -> None:
    response = client.post("/test/echo?password=hunter2")
    assert response.status_code == 422
    assert response.json()["issues"][0]["path"] == ["query", "password"]
    assert "hunter2" not in response.text


def test_unknown_routes_use_the_same_format(client: TestClient) -> None:
    body = client.get("/api/v1/nothing").json()
    assert body["code"] == "NOT_FOUND"
    assert body["request_id"]


@pytest.mark.parametrize(
    ("headers", "status"),
    [
        ({"Origin": ORIGIN}, 200),
        ({}, 200),
        ({"Origin": "https://evil.example"}, 403),
        ({"Origin": "null"}, 403),
        ({"Origin": ORIGIN + ".evil.example"}, 403),
        ({"Sec-Fetch-Site": "cross-site"}, 403),
        ({"Sec-Fetch-Site": "same-site"}, 403),
    ],
)
def test_changing_requests_from_other_sites_are_refused(
    client: TestClient, headers: dict[str, str], status: int
) -> None:
    assert client.post("/test/echo?password=1", headers=headers).status_code == status


def test_security_headers_are_present(client: TestClient) -> None:
    headers = client.get("/api/v1/health/live").headers
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["cache-control"] == "no-store"
    assert "default-src 'none'" in headers["content-security-policy"]


def test_the_page_of_the_api_loads_nothing_from_another_server(client: TestClient) -> None:
    page = client.get("/api/docs")
    assert page.status_code == 200
    assert "http" not in page.headers["content-security-policy"]
    assert "script-src" not in page.headers["content-security-policy"]  # so 'self' counts
    files = re.findall(r'(?:src|href)="([^"]+)"', page.text)
    assert len(files) == 4
    for file in files:
        assert file == "data:," or client.get(file).status_code == 200, file
    assert "http" not in client.get("/api/docs/files/start.js").text

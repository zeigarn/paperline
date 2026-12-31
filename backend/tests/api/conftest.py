from collections.abc import Callable
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr

from paperline.api.app import create_app
from paperline.persistence.database import SessionFactory
from paperline.persistence.models import User, UserRole
from paperline.security.passwords import hash_password
from paperline.settings import Settings

PASSWORD = "correct horse battery"
# Hashing is slow on purpose, so it is done once.
PASSWORD_HASH = hash_password(PASSWORD)

type SignIn = Callable[..., TestClient]


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        database_url=SecretStr("unused"), storage_dir=tmp_path, cookie_secure=False,
        ai_provider="mock", _env_file=None,
    )  # fmt: skip


@pytest.fixture
def app(session_factory: SessionFactory, settings: Settings) -> FastAPI:
    return create_app(settings, session_factory)


def add_account(factory: SessionFactory, *roles: str, email: str | None = None) -> str:
    email = email or f"{uuid4().hex[:12]}@example.org"
    with factory.begin() as session:
        session.add(
            User(
                email=email,
                display_name="-".join(roles) or "nobody",
                password_hash=PASSWORD_HASH,
                roles=[UserRole(role=role) for role in roles],
            )
        )
    return email


@pytest.fixture
def sign_in(app: FastAPI, session_factory: SessionFactory) -> SignIn:
    """`sign_in("operator")` creates a user with this role and returns their client."""

    def create(*roles: str) -> TestClient:
        client = TestClient(app)
        email = add_account(session_factory, *roles)
        body = {"email": email, "password": PASSWORD}
        assert client.post("/api/v1/auth/login", json=body).status_code == 200
        return client

    return create


def key() -> dict[str, str]:
    return {"Idempotency-Key": uuid4().hex}


def publish_graph(editor: TestClient, admin: TestClient, graph: Any, name: str = "Test") -> str:
    content = graph.model_dump(mode="json")
    created = editor.post("/api/v1/workflows", json={"name": name, "graph": content})
    assert created.status_code == 201, created.text
    workflow_id = str(created.json()["id"])
    published = admin.post(f"/api/v1/workflows/{workflow_id}/versions", json={"revision": 1})
    assert published.status_code == 201, published.text
    return workflow_id

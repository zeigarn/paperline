from datetime import timedelta
from typing import ClassVar

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from paperline.persistence.database import SessionFactory
from paperline.persistence.models import AuditEvent, LoginThrottle, User, UserSession
from tests.api.conftest import PASSWORD, SignIn, add_account

pytestmark = pytest.mark.integration

LOGIN = "/api/v1/auth/login"
ME = "/api/v1/auth/me"


def attempt(app: FastAPI, email: str, password: str = "wrong") -> int:
    body = {"email": email, "password": password}
    return TestClient(app).post(LOGIN, json=body).status_code


def test_the_cookie_is_protected_and_the_token_is_not_stored(
    app: FastAPI, session_factory: SessionFactory
) -> None:
    client = TestClient(app)
    email = add_account(session_factory, "operator")
    response = client.post(LOGIN, json={"email": email.upper(), "password": PASSWORD})
    assert response.json()["permissions"] == [
        "document:upload", "record:read", "run:start", "workflow:edit",
    ]  # fmt: skip
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=strict" in cookie
    token = client.cookies["paperline_session"]
    with session_factory() as session:
        assert token.encode() not in session.scalars(select(UserSession.token_hash)).one()


def test_unknown_accounts_and_wrong_passwords_look_the_same(
    app: FastAPI, session_factory: SessionFactory
) -> None:
    email = add_account(session_factory, "operator")
    client = TestClient(app)
    answers = [
        client.post(LOGIN, json={"email": address, "password": "wrong"}).json()
        for address in (email, "nobody@example.org")
    ]
    assert answers[0]["code"] == answers[1]["code"] == "WRONG_CREDENTIALS"
    assert answers[0]["title"] == answers[1]["title"]


def test_signing_out_ends_the_session_on_the_server(sign_in: SignIn) -> None:
    client = sign_in("operator")
    token = client.cookies["paperline_session"]
    assert client.post("/api/v1/auth/logout").status_code == 204
    assert client.get(ME, headers={"Cookie": f"paperline_session={token}"}).status_code == 401


@pytest.mark.parametrize("change", ["expired", "inactive"])
def test_a_session_ends_with_time_and_with_the_account(
    sign_in: SignIn, session_factory: SessionFactory, change: str
) -> None:
    client = sign_in("operator")
    with session_factory.begin() as session:
        if change == "expired":
            past = func.now() - timedelta(seconds=1)
            session.execute(update(UserSession).values(expires_at=past))
        else:
            session.execute(update(User).values(is_active=False))
    assert client.get(ME).status_code == 401


def test_repeated_failures_have_to_wait_even_with_the_right_password(
    app: FastAPI, session_factory: SessionFactory
) -> None:
    email, other = (add_account(session_factory, "operator") for _ in range(2))
    assert [attempt(app, email) for _ in range(6)] == [401] * 5 + [429]
    assert attempt(app, email, PASSWORD) == 429
    assert attempt(app, other, PASSWORD) == 200

    with session_factory.begin() as session:
        session.execute(update(LoginThrottle).values(blocked_until=func.now()))
    assert attempt(app, email, PASSWORD) == 200
    assert attempt(app, email) == 401, "a correct password resets the count"


def test_one_address_cannot_try_many_accounts(app: FastAPI) -> None:
    results = [attempt(app, f"user{i}@example.org") for i in range(31)]
    assert results == [401] * 30 + [429]


def test_changing_the_password_ends_the_other_sessions(
    app: FastAPI, session_factory: SessionFactory
) -> None:
    email = add_account(session_factory, "operator")
    first, second = TestClient(app), TestClient(app)
    for client in (first, second):
        client.post(LOGIN, json={"email": email, "password": PASSWORD})
    body = {"current_password": "wrong", "new_password": "a much better password"}
    assert first.post("/api/v1/auth/password", json=body).status_code == 403
    body["current_password"] = PASSWORD
    assert first.post("/api/v1/auth/password", json=body).status_code == 204
    assert first.get(ME).status_code == 200
    assert second.get(ME).status_code == 401
    assert attempt(app, email, PASSWORD) == 401


class TestUserManagement:
    NEW: ClassVar[dict[str, object]] = {
        "email": "new@example.org", "display_name": "New", "password": "long enough password",
        "roles": ["approver"],
    }  # fmt: skip

    def test_create_change_and_deactivate(self, app: FastAPI, sign_in: SignIn) -> None:
        admin = sign_in("administrator")
        user = admin.post("/api/v1/users", json=self.NEW)
        assert user.status_code == 201
        assert "password" not in user.text
        client = TestClient(app)
        client.post(LOGIN, json={"email": "new@example.org", "password": self.NEW["password"]})
        path = f"/api/v1/users/{user.json()['id']}"

        changed = admin.patch(path, json={"roles": ["operator", "approver"]}).json()
        assert changed["roles"] == ["approver", "operator"]
        assert client.get(ME).json()["roles"] == ["approver", "operator"], "takes effect at once"

        admin.patch(path, json={"is_active": False})
        admin.patch(path, json={"is_active": True})
        assert client.get(ME).status_code == 401, "old sessions do not come back"

    def test_the_same_email_cannot_be_used_twice(self, sign_in: SignIn) -> None:
        admin = sign_in("administrator")
        assert admin.post("/api/v1/users", json=self.NEW).status_code == 201
        again = self.NEW | {"email": "NEW@example.org"}
        assert admin.post("/api/v1/users", json=again).json()["code"] == "EMAIL_IN_USE"

    @pytest.mark.parametrize(
        "change", [{"password": "short"}, {"roles": []}, {"roles": ["owner"]}, {"email": "x"},
                   {"is_admin": True}],
    )  # fmt: skip
    def test_invalid_users_are_refused(self, sign_in: SignIn, change: dict[str, object]) -> None:
        response = sign_in("administrator").post("/api/v1/users", json=self.NEW | change)
        assert response.status_code == 422

    def test_administrators_cannot_lock_themselves_out(self, sign_in: SignIn) -> None:
        admin = sign_in("administrator")
        path = f"/api/v1/users/{admin.get(ME).json()['id']}"
        for change in ({"is_active": False}, {"roles": ["operator"]}):
            assert admin.patch(path, json=change).json()["code"] == "OWN_ACCOUNT"

    def test_the_audit_log_has_no_password(
        self, sign_in: SignIn, session_factory: SessionFactory
    ) -> None:
        admin = sign_in("administrator")
        user_id = admin.post("/api/v1/users", json=self.NEW).json()["id"]
        admin.patch(f"/api/v1/users/{user_id}", json={"password": "another long password"})
        with session_factory() as session:
            events = session.scalars(select(AuditEvent).order_by(AuditEvent.id)).all()
        assert [e.action for e in events] == ["user.signed_in", "user.created", "user.updated"]
        assert events[-1].details == {"password": "replaced"}
        assert events[-1].request_id is not None

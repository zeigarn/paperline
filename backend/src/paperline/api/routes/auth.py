from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, StringConstraints
from sqlalchemy import func, select

from paperline.api.deps import (
    SESSION_COOKIE,
    AppSettings,
    CurrentUser,
    CurrentUserId,
    Db,
    Factory,
    signed_in,
)
from paperline.api.errors import ApiError
from paperline.api.schemas import Body, Email
from paperline.persistence.audit import audit
from paperline.persistence.database import SessionFactory
from paperline.persistence.models import User
from paperline.security.passwords import LONGEST, SHORTEST, hash_password, verify_password
from paperline.security.permissions import permissions_of
from paperline.security.sessions import close_all_sessions, close_session, open_session
from paperline.security.throttle import count_attempt, forget_failures, forget_old_attempts

router = APIRouter(prefix="/auth", tags=["auth"])

NewPassword = Annotated[str, StringConstraints(min_length=SHORTEST, max_length=LONGEST)]


class Login(Body):
    email: Email
    password: Annotated[str, StringConstraints(max_length=LONGEST)]


class PasswordChange(Body):
    current_password: Annotated[str, StringConstraints(max_length=LONGEST)]
    new_password: NewPassword


class Me(BaseModel):
    id: UUID
    email: str
    display_name: str
    roles: list[str]
    permissions: list[str]


def _me(user: User) -> Me:
    return Me(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        roles=sorted(user.role_names),
        permissions=sorted(permissions_of(user.role_names)),
    )


def _count(factory: SessionFactory, *attempts: tuple[str, str]) -> None:
    """Stops at the first one that has to wait: a blocked address cannot block more accounts."""
    # Own transaction: the count must stay even if this request ends with an error.
    with factory.begin() as db:
        wait = next(
            (wait for kind, value in attempts if (wait := count_attempt(db, kind, value))), 0
        )
        forget_old_attempts(db)
    if wait:
        raise ApiError(
            429,
            "TOO_MANY_ATTEMPTS",
            f"Too many attempts. Try again in {wait} seconds.",
            headers={"Retry-After": str(wait)},
        )


@router.post("/login")
def login(
    body: Login, request: Request, response: Response, factory: Factory, settings: AppSettings
) -> Me:
    """Sets the session cookie. Repeated failures have to wait longer and longer."""
    address = request.client.host if request.client else "unknown"
    _count(factory, ("address", address), ("account", body.email))

    with factory.begin() as db:
        user = db.scalar(select(User).where(func.lower(User.email) == body.email))
        checked = user.password_hash if user else None
        correct = verify_password(body.password, checked)
        if user is not None and correct:
            # A new password can have been set during the check. The session would survive this, so
            # look again and hold the row. Not earlier: waiting would show that the account exists.
            db.refresh(user, with_for_update={"key_share": True})
        if user is None or not correct or user.password_hash != checked or not user.is_active:
            raise ApiError(401, "WRONG_CREDENTIALS", "The email or the password is wrong.")
        forget_failures(db, "account", body.email)
        token = open_session(db, user.id, settings.session_hours)
        audit(db, user.id, "user.signed_in", "user", user.id)
        result = _me(user)

    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=settings.session_hours * 3600,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
        path="/api",
    )
    return result


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, user: CurrentUser, db: Db) -> None:
    close_session(db, request.cookies[SESSION_COOKIE])
    audit(db, user.id, "user.signed_out", "user", user.id)
    response.delete_cookie(SESSION_COOKIE, path="/api")


@router.get("/me")
def me(user: CurrentUser) -> Me:
    return _me(user)


@router.post("/password", status_code=204)
def change_password(
    body: PasswordChange, request: Request, user_id: CurrentUserId, factory: Factory
) -> None:
    """Ends all other sessions of the user."""
    # Somebody at an unlocked computer must not be able to guess the password either.
    _count(factory, ("person", str(user_id)))
    with factory.begin() as db:
        user = signed_in(request, db)
        db.refresh(user, with_for_update={"key_share": True})
        if not verify_password(body.current_password, user.password_hash):
            raise ApiError(403, "WRONG_PASSWORD", "The current password is wrong.")
        forget_failures(db, "person", str(user_id))
        user.password_hash = hash_password(body.new_password)
        close_all_sessions(db, user.id, except_token=request.cookies[SESSION_COOKIE])
        audit(db, user.id, "user.password_changed", "user", user.id)

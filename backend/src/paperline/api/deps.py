"""What the routes need: the transaction, the settings and the signed-in user."""

from collections.abc import Callable, Iterator
from typing import Annotated, Any, cast
from uuid import UUID

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from paperline.api.errors import ApiError
from paperline.persistence.database import SessionFactory
from paperline.persistence.models import User
from paperline.security.permissions import Permission, permissions_of
from paperline.security.sessions import find_user
from paperline.settings import Settings

SESSION_COOKIE = "paperline_session"


def get_app_settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


def get_session_factory(request: Request) -> SessionFactory:
    return cast(SessionFactory, request.app.state.session_factory)


def get_session(request: Request) -> Iterator[Session]:
    """One transaction per request. It is committed before the response is sent."""
    with get_session_factory(request).begin() as session:
        yield session


Db = Annotated[Session, Depends(get_session, scope="function")]
AppSettings = Annotated[Settings, Depends(get_app_settings)]
Factory = Annotated[SessionFactory, Depends(get_session_factory)]


def signed_in(request: Request, db: Db) -> User:
    token = request.cookies.get(SESSION_COOKIE)
    user = find_user(db, token) if token else None
    if user is None:
        raise ApiError(401, "NOT_SIGNED_IN", "Sign in to continue.")
    return user


CurrentUser = Annotated[User, Depends(signed_in)]


def signed_in_id(request: Request, factory: Factory) -> UUID:
    """For a route that needs transactions of its own. A request that holds one connection while it
    waits for a second one could use up all of them, together with a few others."""
    with factory.begin() as db:
        return signed_in(request, db).id


CurrentUserId = Annotated[UUID, Depends(signed_in_id)]


def allow(permission: Permission) -> Any:
    """Use as `user: User = allow(...)`. A test checks that every route has such a dependency."""

    def check(user: CurrentUser) -> User:
        if permission not in permissions_of(user.role_names):
            raise ApiError(403, "FORBIDDEN", "Your role does not allow this.")
        return user

    cast(Any, check).permission = permission
    return Depends(check)


def permission_of(call: Callable[..., object] | None) -> Permission | None:
    return cast(Permission | None, getattr(call, "permission", None))

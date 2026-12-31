from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from paperline.api.deps import Db, allow
from paperline.api.errors import ApiError, not_found
from paperline.api.routes.auth import NewPassword
from paperline.api.schemas import Body, Email, Role, ShortText
from paperline.persistence.audit import audit
from paperline.persistence.models import User, UserRole
from paperline.security.passwords import hash_password
from paperline.security.permissions import Permission
from paperline.security.sessions import close_all_sessions

router = APIRouter(prefix="/users", tags=["users"])

Roles = Annotated[set[Role], Field(min_length=1)]


class UserOut(BaseModel):
    id: UUID
    email: str
    display_name: str
    roles: list[str]
    is_active: bool
    created_at: datetime


class UserCreate(Body):
    email: Email
    display_name: ShortText
    password: NewPassword
    roles: Roles


class UserUpdate(Body):
    display_name: ShortText | None = None
    roles: Roles | None = None
    is_active: bool | None = None
    password: NewPassword | None = None


def _out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        roles=sorted(user.role_names),
        is_active=user.is_active,
        created_at=user.created_at,
    )


@router.get("")
def list_users(db: Db, _: User = allow(Permission.USER_MANAGE)) -> list[UserOut]:
    return [_out(user) for user in db.scalars(select(User).order_by(User.display_name))]


@router.post("", status_code=201)
def create_user(body: UserCreate, db: Db, admin: User = allow(Permission.USER_MANAGE)) -> UserOut:
    user = User(
        email=body.email,
        display_name=body.display_name,
        password_hash=hash_password(body.password),
        roles=[UserRole(role=role) for role in sorted(body.roles)],
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError as error:
        raise ApiError(409, "EMAIL_IN_USE", "There is already a user with this email.") from error
    audit(db, admin.id, "user.created", "user", user.id, roles=sorted(body.roles))
    db.refresh(user)
    return _out(user)


@router.patch("/{user_id}")
def update_user(
    user_id: UUID, body: UserUpdate, db: Db, admin: User = allow(Permission.USER_MANAGE)
) -> UserOut:
    """Deactivating a user or setting a password ends all sessions of the user."""
    # Locked for the same reason as at sign-in: see there.
    user = db.get(User, user_id, with_for_update={"key_share": True})
    if user is None:
        raise not_found("This user")
    if user.id == admin.id and (
        body.is_active is False or (body.roles is not None and "administrator" not in body.roles)
    ):
        raise ApiError(409, "OWN_ACCOUNT", "You cannot take away your own administrator access.")

    changes: dict[str, object] = {}
    if body.display_name is not None:
        user.display_name = changes["display_name"] = body.display_name
    if body.roles is not None and body.roles != user.role_names:
        changes["roles"] = sorted(body.roles)
        user.roles = [
            next((r for r in user.roles if r.role == role), None) or UserRole(role=role)
            for role in sorted(body.roles)
        ]
    if body.is_active is not None:
        user.is_active = changes["is_active"] = body.is_active
    if body.password is not None:
        user.password_hash = hash_password(body.password)
        changes["password"] = "replaced"  # noqa: S105
    if body.is_active is False or body.password is not None:
        close_all_sessions(db, user.id)
    audit(db, admin.id, "user.updated", "user", user.id, **changes)
    db.flush()
    return _out(user)

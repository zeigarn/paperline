"""Login sessions: a random token in the browser, only its hash in the database."""

import hashlib
import secrets
from datetime import timedelta
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from paperline.persistence.models import User, UserSession


def _hash(token: str) -> bytes:
    # The token has 256 random bits, so a fast hash is enough. Passwords need a slow one.
    return hashlib.sha256(token.encode()).digest()


def open_session(session: Session, user_id: UUID, hours: int) -> str:
    token = secrets.token_urlsafe(32)
    session.add(
        UserSession(
            user_id=user_id,
            token_hash=_hash(token),
            expires_at=func.now() + timedelta(hours=hours),
        )
    )
    return token


def find_user(session: Session, token: str) -> User | None:
    found = session.scalar(
        select(UserSession).where(
            UserSession.token_hash == _hash(token),
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > func.now(),
        )
    )
    return found.user if found is not None and found.user.is_active else None


def close_session(session: Session, token: str) -> None:
    session.execute(
        update(UserSession)
        .where(UserSession.token_hash == _hash(token), UserSession.revoked_at.is_(None))
        .values(revoked_at=func.now())
    )


def close_all_sessions(session: Session, user_id: UUID, *, except_token: str | None = None) -> None:
    statement = update(UserSession).where(
        UserSession.user_id == user_id, UserSession.revoked_at.is_(None)
    )
    if except_token is not None:
        statement = statement.where(UserSession.token_hash != _hash(except_token))
    session.execute(statement.values(revoked_at=func.now()))

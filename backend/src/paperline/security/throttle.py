"""Slows down password guessing, per account and per network address."""

import hashlib
from datetime import timedelta

from sqlalchemy import case, delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from paperline.persistence.models import LoginThrottle

FREE_ATTEMPTS = {"account": 5, "address": 30}
LONGEST_BLOCK_SECONDS = 900
FORGET_AFTER = timedelta(minutes=15)


def _key(kind: str, value: str) -> bytes:
    return hashlib.sha256(f"{kind}:{value.lower()}".encode()).digest()


def count_attempt(session: Session, kind: str, value: str) -> int:
    """Counts the attempt before the password is checked. Returns the seconds to wait, or 0.

    Counting afterwards would let an attacker send a hundred guesses at once, all of which are
    checked before the first one is counted.
    """
    key = _key(kind, value)
    waiting = session.scalar(
        select(func.ceil(func.extract("epoch", LoginThrottle.blocked_until - func.now()))).where(
            LoginThrottle.key == key, LoginThrottle.blocked_until > func.now()
        )
    )
    if waiting is not None:
        return max(1, int(waiting))

    failures = case(
        (LoginThrottle.updated_at < func.now() - FORGET_AFTER, 1), else_=LoginThrottle.failures + 1
    )
    over = failures - FREE_ATTEMPTS[kind]
    seconds = func.least(LONGEST_BLOCK_SECONDS, func.power(2, func.least(over, 20)))
    session.execute(
        insert(LoginThrottle)
        .values(key=key, failures=1)
        .on_conflict_do_update(
            index_elements=[LoginThrottle.key],
            set_={
                "failures": failures,
                "updated_at": func.now(),
                "blocked_until": case(
                    (over >= 0, func.now() + func.make_interval(0, 0, 0, 0, 0, 0, seconds)),
                    else_=None,
                ),
            },
        )
    )
    return 0


def forget_failures(session: Session, email: str) -> None:
    """After a correct password. The address keeps its count: attackers can have accounts too."""
    session.execute(delete(LoginThrottle).where(LoginThrottle.key == _key("account", email)))

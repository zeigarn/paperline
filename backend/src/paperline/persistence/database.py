"""Engine and sessions. Everything is synchronous: concurrency comes from processes."""

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

type SessionFactory = sessionmaker[Session]


def make_engine(url: str, *, pool_size: int = 10) -> Engine:
    return create_engine(
        url,
        pool_size=pool_size,
        max_overflow=5,
        pool_pre_ping=True,
        # The values of a statement can be a document or a password hash. They must not be in a log.
        hide_parameters=True,
        # A transaction that hangs must not hold its locks forever.
        connect_args={
            "options": "-c timezone=utc -c lock_timeout=10000"
            " -c idle_in_transaction_session_timeout=60000"
        },
    )


def make_session_factory(engine: Engine) -> SessionFactory:
    # Objects stay readable after a commit. Code that needs fresh data must query again.
    return sessionmaker(engine, expire_on_commit=False)

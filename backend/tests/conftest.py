"""A migrated template database per test process, and a fresh copy of it per test.

The engine tests need real commits and several connections, so they cannot run inside one
transaction that is rolled back. Copying a small template takes a few milliseconds.
"""

import base64
import os
import threading
from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, make_url, text
from sqlalchemy.pool import NullPool

from paperline.persistence.database import SessionFactory, make_engine, make_session_factory
from paperline.receiver import Receiver

BACKEND = Path(__file__).parent.parent
WEBHOOK_SECRET = "whsec_" + base64.b64encode(b"a key that is only for tests").decode()

# The settings of the developer must not change what the tests see.
for _name in [name for name in os.environ if name.startswith("PAPERLINE_")]:
    if _name != "PAPERLINE_TEST_DATABASE_URL":
        del os.environ[_name]


def alembic_config(url: str) -> Config:
    config = Config(str(BACKEND / "alembic.ini"))
    config.attributes["url"] = url
    return config


@pytest.fixture(scope="session")
def server() -> Iterator[Engine]:
    url = os.environ.get("PAPERLINE_TEST_DATABASE_URL")
    if not url:
        if os.environ.get("CI"):
            pytest.fail("PAPERLINE_TEST_DATABASE_URL is not set")
        pytest.skip("PAPERLINE_TEST_DATABASE_URL is not set")
    engine = create_engine(url, isolation_level="AUTOCOMMIT", poolclass=NullPool)
    yield engine
    engine.dispose()


def _create(server: Engine, name: str, template: str | None = None) -> str:
    suffix = f' TEMPLATE "{template}" STRATEGY wal_log' if template else ""
    with server.connect() as connection:
        connection.execute(text(f'CREATE DATABASE "{name}"{suffix}'))
    return (
        make_url(str(server.url.render_as_string(False))).set(database=name).render_as_string(False)
    )


def _drop(server: Engine, name: str) -> None:
    with server.connect() as connection:
        connection.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))


@pytest.fixture(scope="session")
def template_database(server: Engine) -> Iterator[str]:
    name = f"paperline_template_{uuid4().hex[:12]}"
    command.upgrade(alembic_config(_create(server, name)), "head")
    yield name
    _drop(server, name)


@pytest.fixture
def empty_database_url(server: Engine) -> Iterator[str]:
    name = f"paperline_empty_{uuid4().hex[:12]}"
    yield _create(server, name)
    _drop(server, name)


@pytest.fixture
def database_url(server: Engine, template_database: str) -> Iterator[str]:
    name = f"paperline_test_{uuid4().hex[:12]}"
    yield _create(server, name, template_database)
    _drop(server, name)


@pytest.fixture
def db_engine(database_url: str) -> Iterator[Engine]:
    engine = make_engine(database_url)
    yield engine
    engine.dispose()


@pytest.fixture
def session_factory(db_engine: Engine) -> SessionFactory:
    return make_session_factory(db_engine)


@pytest.fixture
def receiver() -> Iterator[Receiver]:
    """A small system that checks signatures and recognises repeated messages."""
    with Receiver(("127.0.0.1", 0), WEBHOOK_SECRET) as server:
        threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
        yield server
        server.shutdown()

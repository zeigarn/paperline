"""The log of an error must be useful, but it must not contain a document or a password hash."""

import json
import logging

import pytest
from sqlalchemy import insert
from sqlalchemy.exc import IntegrityError, OperationalError

from paperline.logs import JsonFormatter
from paperline.persistence.database import SessionFactory, make_engine
from paperline.persistence.models import User

SECRET = "IT00 X000 0000 0000 0000 0001 471"


def written(error: Exception, *, messages: bool = False) -> str:
    record = logging.LogRecord(
        "paperline", logging.ERROR, __file__, 1, "failed", None, (type(error), error, None)
    )
    line = JsonFormatter(messages=messages).format(record)
    assert json.loads(line)["message"] == "failed"
    return line


def read(value: str) -> float:
    try:
        return float(value)
    except ValueError as error:
        raise RuntimeError(f"cannot read {value}") from error


def test_an_error_is_logged_without_its_message_but_with_its_cause() -> None:
    with pytest.raises(RuntimeError) as caught:
        read(SECRET)
    line = written(caught.value)
    assert SECRET not in line
    assert all(part in line for part in ("RuntimeError", "ValueError", "test_logs.py", "in read"))
    assert SECRET in written(caught.value, messages=True)


@pytest.mark.integration
def test_a_database_error_is_logged_without_the_values(session_factory: SessionFactory) -> None:
    person = {"email": "a@example.org", "display_name": "A", "password_hash": SECRET}
    twice = insert(User).values([person, person])
    with session_factory() as session, pytest.raises(IntegrityError) as caught:
        session.execute(twice)
    line = written(caught.value)
    assert SECRET not in line
    assert "a@example.org" not in line
    assert "23505" in line
    # Also not in the message, which is written for lost connections and with the level DEBUG
    assert SECRET not in str(caught.value)


def test_a_lost_connection_is_logged_with_its_reason() -> None:
    engine = make_engine("postgresql+psycopg://nobody@127.0.0.1:1/none")
    with pytest.raises(OperationalError) as caught:
        engine.connect()
    assert "127.0.0.1" in written(caught.value)

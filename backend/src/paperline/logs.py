"""Structured logs: one JSON object per line."""

import json
import logging
import sys
import traceback
from contextvars import ContextVar
from datetime import UTC, datetime

from sqlalchemy.exc import DBAPIError, OperationalError

request_id: ContextVar[str | None] = ContextVar("request_id", default=None)

_STANDARD = set(logging.makeLogRecord({}).__dict__) | {"message", "asctime", "taskName"}


def describe(error: BaseException, *, message: bool) -> list[str]:
    """The kind and the place of an error, with everything that caused it.

    Its message can repeat a value of a document, so it is left out unless `message` is set. A
    problem with the connection to the database is the exception: it names no value.
    """
    lines: list[str] = []
    current: BaseException | None = error
    while current is not None and len(lines) < 200:
        kind = f"{type(current).__module__}.{type(current).__qualname__}"
        if isinstance(current, DBAPIError):
            kind += f" ({getattr(current.orig, 'sqlstate', None) or 'no code'})"
        safe = message or isinstance(current, OperationalError)
        lines.append(f"{kind}: {current}" if safe else kind)
        for frame in traceback.extract_tb(current.__traceback__):
            lines.append(f"  {frame.filename}:{frame.lineno} in {frame.name}")
        current = current.__cause__ or current.__context__
    return lines


class JsonFormatter(logging.Formatter):
    def __init__(self, *, messages: bool = False) -> None:
        super().__init__()
        self._messages = messages

    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, object] = {
            "at": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname.lower(),
            "logger": record.name,
            "message": record.getMessage(),
        }
        if (current := request_id.get()) is not None:
            entry["request_id"] = current
        entry.update({k: v for k, v in record.__dict__.items() if k not in _STANDARD})
        if record.exc_info and record.exc_info[1] is not None:
            entry["exception"] = describe(record.exc_info[1], message=self._messages)
        return json.dumps(entry, default=str, ensure_ascii=False)


def configure_logging(level: str) -> None:
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(JsonFormatter(messages=level == "DEBUG"))
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)
    # The access log is replaced by our own request log, which has no query strings.
    logging.getLogger("uvicorn.access").disabled = True
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("pypdf").setLevel(logging.ERROR)

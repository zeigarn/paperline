"""Tells the status page that a worker lives and which model it can reach.

This runs in its own thread, because a step can take minutes. The engine itself never reads it: a
lost worker is recognised by its lease.
"""

import logging
import threading
from collections.abc import Callable
from datetime import timedelta

from sqlalchemy import delete, func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import DBAPIError

from paperline import __version__
from paperline.persistence.database import SessionFactory
from paperline.persistence.models import WorkerSeen

logger = logging.getLogger(__name__)

REPORT_SECONDS = 10
# A worker that has been silent for longer is shown as lost.
SILENT_SECONDS = 35
FORGET_HOURS = 24


class Presence:
    def __init__(
        self,
        factory: SessionFactory,
        worker_id: str,
        describe_ai: Callable[[], dict[str, object]],
        every_seconds: float = REPORT_SECONDS,
    ) -> None:
        self._factory = factory
        self._id = worker_id
        self._describe_ai = describe_ai
        self._every = every_seconds
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="presence", daemon=True)

    def __enter__(self) -> None:
        self._thread.start()

    def __exit__(self, *_: object) -> None:
        """A worker that stops on purpose signs off. Only a lost one stays in the list."""
        self._stop.set()
        self._thread.join()
        try:
            with self._factory.begin() as session:
                session.execute(delete(WorkerSeen).where(WorkerSeen.id == self._id))
        except DBAPIError:
            logger.warning("sign_off_failed", exc_info=True)

    def _run(self) -> None:
        while True:
            try:
                self.report()
            except DBAPIError:
                logger.warning("report_failed", exc_info=True)
            if self._stop.wait(self._every):
                return

    def report(self) -> None:
        values = {"version": __version__, **self._describe_ai()}
        with self._factory.begin() as session:
            session.execute(
                insert(WorkerSeen)
                .values(id=self._id, **values)
                .on_conflict_do_update(
                    index_elements=[WorkerSeen.id], set_={**values, "last_seen_at": func.now()}
                )
            )
            session.execute(
                delete(WorkerSeen).where(
                    WorkerSeen.last_seen_at < func.now() - timedelta(hours=FORGET_HOURS)
                )
            )

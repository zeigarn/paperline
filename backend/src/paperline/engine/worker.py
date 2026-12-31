"""The worker process: claim a node, execute it without an open transaction, store the result."""

import json
import logging
import os
import random
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import timedelta
from pathlib import Path
from typing import cast
from uuid import uuid4

from pydantic import JsonValue
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import DBAPIError

from paperline.domain.graph import Graph
from paperline.domain.node_types import NODE_TYPES, SendWebhook
from paperline.domain.retry import Failure
from paperline.engine.queue import Claim, claim_next, finish, recover_lost, renew
from paperline.engine.results import (
    AiCallLog,
    Completed,
    Destination,
    Document,
    Handlers,
    NodeContext,
    NodeFailed,
    Result,
    canonical_json,
    storable,
)
from paperline.persistence.database import SessionFactory
from paperline.persistence.models import (
    ApprovalRequest,
    NodeRun,
    Run,
    StoredDocument,
    WebhookDestination,
    WorkerSeen,
    Workflow,
    WorkflowVersion,
)

logger = logging.getLogger(__name__)

LARGEST_OUTPUT_BYTES = 1_000_000


@dataclass(frozen=True)
class WorkerOptions:
    lease_seconds: float = 30
    heartbeat_seconds: float = 10
    poll_seconds: float = 1
    recovery_seconds: float = 5
    timeout_grace_seconds: float = 15

    def __post_init__(self) -> None:
        if self.heartbeat_seconds * 2 > self.lease_seconds:
            raise ValueError("The heartbeat must be at least twice as frequent as the lease ends.")

    @property
    def lease(self) -> timedelta:
        return timedelta(seconds=self.lease_seconds)


def _end_process() -> None:
    os._exit(70)


class LeaseKeeper:
    """Renews the lease in a second thread while the handler works.

    A handler that ignores its timeout would keep the node forever. After the timeout and a grace
    period, the keeper ends the whole process: the lease runs out and another worker takes over.
    """

    def __init__(
        self,
        factory: SessionFactory,
        claim: Claim,
        options: WorkerOptions,
        on_hang: Callable[[], None],
    ) -> None:
        self._factory = factory
        self._claim = claim
        self._options = options
        self._on_hang = on_hang
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="lease-keeper", daemon=True)

    def __enter__(self) -> None:
        self._thread.start()

    def __exit__(self, *_: object) -> None:
        self._stop.set()
        self._thread.join()

    def _run(self) -> None:
        limit = time.monotonic() + self._claim.timeout_seconds + self._options.timeout_grace_seconds
        while not self._stop.wait(self._options.heartbeat_seconds):
            if time.monotonic() > limit:
                logger.critical("handler_hangs", extra={"node_run_id": self._claim.node_run_id})
                self._on_hang()
                return
            try:
                if not renew(self._factory, self._claim, self._options.lease):
                    logger.warning("lease_lost", extra={"node_run_id": self._claim.node_run_id})
                    return
            except DBAPIError:
                # The next heartbeat tries again. If the lease runs out before, the token protects.
                logger.warning("heartbeat_failed", exc_info=True)


def load_context(factory: SessionFactory, claim: Claim, storage_dir: Path) -> NodeContext:
    with factory() as session:
        run = session.get_one(Run, claim.run_id)
        version = session.get_one(WorkflowVersion, run.workflow_version_id)
        node = next(n for n in Graph.model_validate(version.graph).nodes if n.id == claim.node_id)
        rows = session.query(NodeRun.node_id, NodeRun.output).filter(NodeRun.run_id == run.id)
        outputs = {node_id: output for node_id, output in rows}
        stored = session.get(StoredDocument, run.document_id) if run.document_id else None
        workflow = session.get_one(Workflow, run.workflow_id)
        config = NODE_TYPES[claim.node_type].config.model_validate(node.config)
        destination = None
        if isinstance(config, SendWebhook):
            found = session.get(WebhookDestination, config.destination_id)
            if found is not None and found.is_active:
                destination = Destination(found.name, found.url, found.secret_name)
        decided = session.execute(
            select(NodeRun.node_id, ApprovalRequest.payload)
            .join(ApprovalRequest, ApprovalRequest.node_run_id == NodeRun.id)
            .where(NodeRun.run_id == run.id, ApprovalRequest.status == "approved")
        ).all()
    return NodeContext(
        run_id=claim.run_id,
        node_run_id=claim.node_run_id,
        node_id=claim.node_id,
        attempt=claim.attempt,
        config=config,
        outputs=outputs,  # type: ignore[arg-type]
        timeout_seconds=claim.timeout_seconds,
        document=Document(
            path=storage_dir / stored.storage_key,
            filename=stored.filename,
            media_type=stored.media_type,
            sha256=stored.sha256.hex(),
        )
        if stored
        else None,
        workflow_name=workflow.name,
        step_name=node.name,
        destination=destination,
        approved={
            node_id: {field["key"]: field["value"] for field in json.loads(payload)["fields"]}
            for node_id, payload in decided
        },
    )


class Worker:
    def __init__(
        self,
        factory: SessionFactory,
        handlers: Handlers,
        options: WorkerOptions | None = None,
        *,
        storage_dir: Path = Path(),
        name: str = "worker",
        on_hang: Callable[[], None] = _end_process,
    ) -> None:
        self.id = f"{name}-{uuid4().hex[:8]}"
        self._factory = factory
        self._handlers = handlers
        self._options = options or WorkerOptions()
        self._storage_dir = storage_dir
        self._on_hang = on_hang
        self._random = random.Random()  # noqa: S311 - only spreads delays
        self._next_recovery = 0.0

    def run(self, stop: threading.Event) -> None:
        """Works until `stop` is set. The current node is always finished first."""
        logger.info("worker_started", extra={"worker": self.id})
        while not stop.is_set():
            try:
                busy = self.run_once()
            except DBAPIError:
                logger.warning("database_unavailable", exc_info=True)
                busy = False
            if not busy:
                stop.wait(self._options.poll_seconds * self._random.uniform(0.75, 1.25))
        logger.info("worker_stopped", extra={"worker": self.id})

    def run_once(self) -> bool:
        """Executes at most one node. Returns False if there was nothing to do."""
        self._recover_if_due()
        claim = claim_next(self._factory, self.id, self._options.lease)
        if claim is None:
            return False
        with LeaseKeeper(self._factory, claim, self._options, self._on_hang):
            calls: list[AiCallLog] = []
            result = self._execute(claim, calls)
            self._store(claim, result, calls)
        return True

    def _recover_if_due(self) -> None:
        if time.monotonic() < self._next_recovery:
            return
        self._next_recovery = time.monotonic() + self._options.recovery_seconds
        with self._factory.begin() as session:
            statement = insert(WorkerSeen).values(id=self.id)
            session.execute(
                statement.on_conflict_do_update(
                    index_elements=[WorkerSeen.id], set_={"last_seen_at": func.now()}
                )
            )
        if recovered := recover_lost(self._factory, self._random):
            logger.warning("lost_nodes_recovered", extra={"count": recovered})

    def _execute(self, claim: Claim, calls: list[AiCallLog]) -> Result | Failure:
        started = time.monotonic()
        try:
            handler = self._handlers[claim.node_type]
            context = load_context(self._factory, claim, self._storage_dir)
            context = replace(context, ai_calls=calls)
            result = handler(context)
            context.remaining()  # A result after the deadline is a timeout, not a success.
            if isinstance(result, Completed):
                result = replace(result, output=cast(dict[str, JsonValue], storable(result.output)))
                if len(canonical_json(result.output).encode()) > LARGEST_OUTPUT_BYTES:
                    raise NodeFailed("OUTPUT_TOO_LARGE", "The result of the step is too large.")
        except NodeFailed as error:
            return error.failure
        except Exception:
            # The details go to the log and not to the user: they can contain document text.
            logger.exception("handler_failed", extra={"node_run_id": claim.node_run_id})
            return Failure("INTERNAL_ERROR", "The step failed unexpectedly.", retryable=True)
        finally:
            logger.info(
                "node_executed",
                extra={
                    "run_id": claim.run_id,
                    "node": claim.node_id,
                    "attempt": claim.attempt,
                    "duration_ms": round((time.monotonic() - started) * 1000),
                },
            )
        return result

    def _store(self, claim: Claim, result: Result | Failure, calls: list[AiCallLog]) -> None:
        """Repeats the commit after a lost connection. This is safe because of the lease token."""
        for attempt in range(5):
            try:
                finish(self._factory, claim, result, self._random, calls)
                return
            except DBAPIError:
                logger.warning("result_not_stored", exc_info=True)
                time.sleep(0.2 * 2**attempt)
        # The lease runs out and the node is attempted again.
        logger.error("result_lost", extra={"node_run_id": claim.node_run_id})

"""A published workflow and fake handlers for tests of the engine."""

import hashlib
import json
import random
from collections.abc import Mapping
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select

from paperline.domain.conditions import choose_case
from paperline.domain.graph import Graph
from paperline.domain.node_types import Branch, SaveRecord
from paperline.domain.validation import validate_graph
from paperline.engine.results import (
    Completed,
    NodeContext,
    RecordToSave,
    WaitForApproval,
    canonical_json,
)
from paperline.engine.runs import start_run
from paperline.engine.worker import Worker, WorkerOptions
from paperline.persistence.database import SessionFactory
from paperline.persistence.models import NodeRun, Run, User, UserRole, Workflow, WorkflowVersion

FAST = WorkerOptions(
    lease_seconds=1.5, heartbeat_seconds=0.3, poll_seconds=0.05, recovery_seconds=0.2,
    timeout_grace_seconds=0.3,
)  # fmt: skip


def add_user(factory: SessionFactory, *roles: str, name: str = "Test") -> UUID:
    with factory.begin() as session:
        user = User(
            email=f"{uuid4().hex}@example.org",
            display_name=name,
            password_hash="unused",
            roles=[UserRole(role=role) for role in roles],
        )
        session.add(user)
        session.flush()
        return user.id


def publish(factory: SessionFactory, graph: Graph, user: UUID) -> UUID:
    assert [i for i in validate_graph(graph) if i.severity == "error"] == []
    with factory.begin() as session:
        content = graph.model_dump(mode="json")
        workflow = Workflow(name="Test", draft_graph=content, created_by=user)
        session.add(workflow)
        session.flush()
        version = WorkflowVersion(
            workflow_id=workflow.id, version_number=1, graph=content, published_by=user
        )
        session.add(version)
        session.flush()
        return version.id


def start(
    factory: SessionFactory, version_id: UUID, user: UUID, key: str | None = None, **data: object
) -> UUID:
    with factory.begin() as session:
        run, _ = start_run(
            session,
            session.get_one(WorkflowVersion, version_id),
            started_by=user,
            trigger_output=data,
            idempotency_key=key or uuid4().hex,
            request_hash=hashlib.sha256(canonical_json(data).encode()).digest(),
        )
        return run.id


def save(context: NodeContext) -> Completed:
    assert isinstance(context.config, SaveRecord)
    data = context.data(context.config.data)
    return Completed({}, record=RecordToSave(context.config.collection, data))


def choose(context: NodeContext) -> Completed:
    assert isinstance(context.config, Branch)
    port = choose_case(context.config.cases, context.outputs)
    return Completed({"case": port}, port=port)


def ask(context: NodeContext) -> WaitForApproval:
    payload = {"fields": [{"key": "total", "label": "Total", "value": "12.50"}],
               "node_run_id": str(context.node_run_id)}  # fmt: skip
    return WaitForApproval(canonical_json(payload), "Please check", False)


HANDLERS: dict[str, Any] = {
    "record.save": save,
    "branch": choose,
    "approval": ask,
    "document.read": lambda _: Completed({"text": "text", "pages": 1, "characters": 4}),
    "ai.extract": lambda _: Completed({"total": "12.50"}),
    "webhook.send": lambda _: Completed({"status_code": 200}),
}


def make_worker(factory: SessionFactory, **handlers: Any) -> Worker:
    """Handler names use "__" for the point: document__read=..."""
    named = {name.replace("__", "."): handler for name, handler in handlers.items()}
    return Worker(factory, HANDLERS | named, FAST, on_hang=lambda: None)


def work(worker: Worker, limit: int = 100) -> int:
    """Runs until there is nothing due. Returns the number of executed nodes."""
    for count in range(limit):
        if not worker.run_once():
            return count
    raise AssertionError("The worker does not come to an end.")


def run_of(factory: SessionFactory, run_id: UUID) -> Run:
    with factory() as session:
        return session.get_one(Run, run_id)


def nodes_of(factory: SessionFactory, run_id: UUID) -> Mapping[str, NodeRun]:
    with factory() as session:
        rows = session.scalars(select(NodeRun).where(NodeRun.run_id == run_id))
        return {row.node_id: row for row in rows}


def statuses(factory: SessionFactory, run_id: UUID) -> dict[str, str]:
    return {node_id: node.status for node_id, node in nodes_of(factory, run_id).items()}


def payload_values(payload: str) -> dict[str, object]:
    return {field["key"]: field["value"] for field in json.loads(payload)["fields"]}


SEEDED = random.Random(7)

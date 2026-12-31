"""Measures how many steps the engine executes in a second with 1, 2, 4 and 8 worker processes.

The steps do almost nothing, so this is the cost of the engine itself: taking a step from the queue,
storing the attempt, the result and the log, and planning what comes next. A step that asks a model
takes seconds, and then the model is the limit.

    python tools/measure_throughput.py

It creates a database of its own on the server of PAPERLINE_TEST_DATABASE_URL and removes it.
"""

import argparse
import hashlib
import multiprocessing
import os
import platform
import subprocess
import sys
import time
from pathlib import Path
from uuid import uuid4

from sqlalchemy import create_engine, func, make_url, select, text

from paperline.ai.mock import MockProvider
from paperline.domain.graph import Graph
from paperline.engine.runs import start_run
from paperline.engine.worker import Worker, WorkerOptions
from paperline.nodes.registry import build_handlers
from paperline.persistence.database import SessionFactory, make_engine, make_session_factory
from paperline.persistence.models import NodeRun, User, Workflow, WorkflowVersion
from paperline.settings import Settings

AMOUNT = {"$ref": "nodes.start.output.amount"}
GRAPH = {
    "nodes": [
        {
            "id": "start",
            "type": "trigger.manual",
            "name": "Start",
            "config": {"fields": [{"key": "amount", "label": "Amount", "type": "decimal"}]},
        },
        {
            "id": "check",
            "type": "validate",
            "name": "Check",
            "config": {"rules": [{"kind": "required", "field": AMOUNT}]},
        },
        {
            "id": "choose",
            "type": "branch",
            "name": "Choose",
            "config": {
                "cases": [
                    {
                        "name": "high",
                        "label": "High",
                        "conditions": [{"field": AMOUNT, "operator": "greater_than", "value": 100}],
                    }
                ]
            },
        },
        {
            "id": "save",
            "type": "record.save",
            "name": "Save",
            "config": {"collection": "measured", "data": {"amount": AMOUNT}},
        },
    ],
    "edges": [
        {"source": "start", "port": "out", "target": "check"},
        {"source": "check", "port": "valid", "target": "choose"},
        {"source": "choose", "port": "high", "target": "save"},
    ],
}
STEPS = 3  # the start needs no worker


def prepare(factory: SessionFactory) -> tuple[WorkflowVersion, User]:
    content = Graph.model_validate(GRAPH).model_dump(mode="json")
    with factory.begin() as session:
        user = User(email="measure@example.org", display_name="Measure", password_hash="", roles=[])
        session.add(user)
        session.flush()
        workflow = Workflow(name="Measure", description="", draft_graph=content, created_by=user.id)
        session.add(workflow)
        session.flush()
        version = WorkflowVersion(
            workflow_id=workflow.id,
            version_number=1,
            graph=content,
            note="",
            published_by=user.id,
        )
        session.add(version)
    return version, user


def work(url: str, ready: object, go: object) -> None:
    factory = make_session_factory(make_engine(url, pool_size=2))
    settings = Settings(database_url=url, _env_file=None)
    worker = Worker(factory, build_handlers(settings, MockProvider()), WorkerOptions())
    ready.release()  # type: ignore[attr-defined]
    go.wait()  # type: ignore[attr-defined]
    while worker.run_once():
        pass


def measure(url: str, factory: SessionFactory, workers: int, runs: int) -> float:
    version, user = prepare_once(factory)
    for _ in range(runs):
        with factory.begin() as session:
            start_run(
                session,
                version,
                started_by=user.id,
                trigger_output={"amount": "250"},
                idempotency_key=uuid4().hex,
                request_hash=hashlib.sha256(b"").digest(),
            )
    context = multiprocessing.get_context("spawn")
    ready, go = context.Semaphore(0), context.Event()
    processes = [context.Process(target=work, args=(url, ready, go)) for _ in range(workers)]
    for process in processes:
        process.start()
    for _ in processes:
        ready.acquire()
    begin = time.perf_counter()
    go.set()
    for process in processes:
        process.join()
    seconds = time.perf_counter() - begin
    with factory() as session:
        open_steps = session.scalar(
            select(func.count()).select_from(NodeRun).where(NodeRun.status != "succeeded")
        )
    if open_steps:
        raise SystemExit(f"{open_steps} steps were not executed.")
    return runs * STEPS / seconds


_prepared: tuple[WorkflowVersion, User] | None = None


def prepare_once(factory: SessionFactory) -> tuple[WorkflowVersion, User]:
    global _prepared
    _prepared = _prepared or prepare(factory)
    return _prepared


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=400, help="runs for each measurement")
    arguments = parser.parse_args()
    server = make_url(os.environ["PAPERLINE_TEST_DATABASE_URL"])
    name = f"paperline_measure_{uuid4().hex[:8]}"
    url = server.set(database=name).render_as_string(hide_password=False)
    admin = create_engine(server, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        version = connection.execute(text("SHOW server_version")).scalar_one()
        connection.execute(text(f"CREATE DATABASE {name}"))
    try:
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=Path(__file__).parents[1],
            env={**os.environ, "PAPERLINE_DATABASE_URL": url},
            check=True,
            capture_output=True,
        )
        engine = make_engine(url)
        factory = make_session_factory(engine)
        print(f"{platform.system()} {platform.release()}, {platform.processor()}")
        print(f"{os.cpu_count()} logical processors, PostgreSQL {version}")
        for workers in (1, 2, 4, 8):
            result = measure(url, factory, workers, arguments.runs)
            print(f"{workers} workers: {result:.0f} steps per second")
        engine.dispose()
    finally:
        with admin.connect() as connection:
            connection.execute(text(f"DROP DATABASE {name} WITH (FORCE)"))


if __name__ == "__main__":
    main()

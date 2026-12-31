from datetime import timedelta

import pytest
from sqlalchemy import func, select, update

from paperline import __version__
from paperline.engine.presence import FORGET_HOURS, SILENT_SECONDS, Presence
from paperline.persistence.database import SessionFactory
from paperline.persistence.models import NodeRun, WorkerSeen
from tests.api.conftest import SignIn, key, publish_graph
from tests.engine_support import add_user, publish, start
from tests.graphs import MANUAL, graph, record

pytestmark = pytest.mark.integration

AI: dict[str, object] = {
    "ai_provider": "mock",
    "ai_model": "stored-answers",
    "ai_available": True,
    "ai_detail": "Ready.",
}


def presence(factory: SessionFactory, name: str) -> Presence:
    return Presence(factory, name, lambda: AI)


def last_seen(factory: SessionFactory, name: str, ago: timedelta) -> None:
    with factory.begin() as session:
        session.execute(
            update(WorkerSeen).where(WorkerSeen.id == name).values(last_seen_at=func.now() - ago)
        )


def test_a_silent_worker_is_shown_as_lost(session_factory: SessionFactory, sign_in: SignIn) -> None:
    for name in ("worker-a", "worker-b"):
        presence(session_factory, name).report()
    last_seen(session_factory, "worker-a", timedelta(seconds=SILENT_SECONDS + 1))
    status = sign_in("administrator").get("/api/v1/system/status").json()
    assert [(w["id"], w["is_alive"]) for w in status["workers"]] == [
        ("worker-b", True), ("worker-a", False)
    ]  # fmt: skip
    assert status["workers"][0]["version"] == status["version"] == __version__
    assert status["workers"][0]["ai_detail"] == "Ready."
    assert status["private_webhook_hosts"] == []


def test_a_worker_signs_off_and_old_ones_are_forgotten(session_factory: SessionFactory) -> None:
    presence(session_factory, "lost").report()
    last_seen(session_factory, "lost", timedelta(hours=FORGET_HOURS, minutes=1))
    with presence(session_factory, "tidy") as _:
        pass
    with session_factory() as session:
        assert session.scalars(select(WorkerSeen.id)).all() == []


def test_the_queue_separates_due_work_from_later_attempts(
    session_factory: SessionFactory, sign_in: SignIn
) -> None:
    user = add_user(session_factory, "operator")
    content = graph({"start": MANUAL, "save": record()}, "start.out > save")
    version = publish(session_factory, content, user)
    late, _ = (start(session_factory, version, user) for _ in range(2))
    client = sign_in("administrator")
    with session_factory.begin() as session:
        session.execute(
            update(NodeRun)
            .where(NodeRun.run_id == late, NodeRun.node_id == "save")
            .values(available_at=func.now() + timedelta(minutes=5))
        )
    queue = client.get("/api/v1/system/status").json()["queue"]
    assert (queue["due"], queue["delayed"], queue["running"]) == (1, 1, 0)
    assert 0 <= queue["oldest_due_seconds"] < 60


def test_the_audit_log_names_what_was_changed(
    session_factory: SessionFactory, sign_in: SignIn
) -> None:
    editor, admin = sign_in("operator"), sign_in("administrator")
    content = graph({"start": MANUAL, "save": record()}, "start.out > save")
    workflow_id = publish_graph(editor, admin, content, name="Orders")
    started = editor.post(
        f"/api/v1/workflows/{workflow_id}/runs", json={"input": {"amount": "1"}}, headers=key()
    ).json()
    events = {event["action"]: event for event in admin.get("/api/v1/audit-events").json()["items"]}
    assert events["workflow.published"]["target_name"] == "Orders"
    assert events["workflow.published"]["run_id"] is None
    assert events["run.started"]["target_name"] == "Orders"
    assert events["run.started"]["run_id"] == started["id"]
    assert events["user.signed_in"]["target_name"] in {"operator", "administrator"}

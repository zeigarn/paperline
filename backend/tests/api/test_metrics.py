"""Each number of the overview, checked with runs whose times are known."""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from paperline.engine.results import NodeContext, NodeFailed
from paperline.persistence.database import SessionFactory
from paperline.persistence.models import ApprovalRequest, NodeAttempt, NodeRun, Run
from tests.api.conftest import SignIn
from tests.engine_support import add_user, make_worker, nodes_of, publish, run_of, start, work
from tests.graphs import MANUAL, graph, record, ref

pytestmark = pytest.mark.integration

SAVE = graph({"start": MANUAL, "save": record()}, "start.out > save")
ASKING = ("approval", {"fields": [{"key": "total", "label": "T", "value": ref("start.amount")}]})
ASK = graph(
    {"start": MANUAL, "ask": ASKING, "save": record()}, "start.out > ask", "ask.approved > save"
)


def overview(client: TestClient, **query: Any) -> dict[str, Any]:
    response = client.get("/api/v1/metrics/overview", params=query)
    assert response.status_code == 200, response.text
    return dict(response.json())


def steps(client: TestClient, **query: Any) -> list[dict[str, Any]]:
    response = client.get("/api/v1/metrics/steps", params=query)
    assert response.status_code == 200, response.text
    return list(response.json())


def set_seconds(factory: SessionFactory, run_id: UUID, seconds: float) -> None:
    """Every attempt of the run took this long."""
    nodes = select(NodeRun.id).where(NodeRun.run_id == run_id)
    with factory.begin() as session:
        session.execute(
            update(NodeAttempt)
            .where(NodeAttempt.node_run_id.in_(nodes))
            .values(finished_at=NodeAttempt.started_at + timedelta(seconds=seconds))
        )


def test_an_empty_system_has_no_invented_numbers(sign_in: SignIn) -> None:
    result = overview(sign_in("operator"), days=7)
    assert result["now"] == {"running": 0, "waiting": 0}
    assert len(result["days"]) == 7
    assert {day["succeeded"] + day["failed"] + day["open"] for day in result["days"]} == {0}
    nothing = {"count": 0, "median_seconds": None, "p95_seconds": None}
    assert result["processing"] == result["waiting"] == nothing
    assert steps(sign_in("operator")) == []


def test_runs_are_counted_by_their_result_on_the_day_they_started(
    session_factory: SessionFactory, sign_in: SignIn
) -> None:
    user = add_user(session_factory, "operator")
    version = publish(session_factory, SAVE, user)
    good, old = (start(session_factory, version, user) for _ in range(2))
    work(make_worker(session_factory))
    start(session_factory, version, user)
    now = datetime.now(UTC)
    with session_factory.begin() as session:
        for run_id, days in ((good, 2), (old, 7)):
            session.execute(
                update(Run).where(Run.id == run_id).values(created_at=now - timedelta(days=days))
            )
    result = overview(sign_in("approver"), days=7)
    assert result["days"][4]["succeeded"] == 1
    assert result["days"][6]["open"] == 1
    # The run of seven days ago is outside of a period of seven days that includes today.
    assert sum(day["succeeded"] for day in result["days"]) == 1
    assert sum(day["succeeded"] for day in overview(sign_in("approver"), days=30)["days"]) == 2
    assert result["now"] == {"running": 1, "waiting": 0}


def test_a_day_begins_at_midnight_of_the_reader(
    session_factory: SessionFactory, sign_in: SignIn
) -> None:
    user = add_user(session_factory, "operator")
    run_id = start(session_factory, publish(session_factory, SAVE, user), user)
    client = sign_in("operator")
    # Two places that are 25 hours apart never have the same date.
    west, east = "Pacific/Pago_Pago", "Pacific/Kiritimati"
    for zone in (west, east):
        result = overview(client, days=7, time_zone=zone)
        assert result["days"][-1]["open"] == 1
    with session_factory.begin() as session:
        first = datetime.fromisoformat(overview(client, days=7, time_zone=east)["days"][0]["day"])
        # The last minute before the first day in the east
        moment = first.replace(tzinfo=UTC) - timedelta(hours=14, minutes=1)
        session.execute(update(Run).where(Run.id == run_id).values(created_at=moment))
    assert sum(day["open"] for day in overview(client, days=7, time_zone=east)["days"]) == 0
    answer = client.get("/api/v1/metrics/overview", params={"time_zone": "Mars/Base"})
    assert (answer.status_code, answer.json()["code"]) == (422, "UNKNOWN_TIME_ZONE")


def test_processing_is_the_median_and_not_the_average(
    session_factory: SessionFactory, sign_in: SignIn
) -> None:
    user = add_user(session_factory, "operator")
    version = publish(session_factory, SAVE, user)
    for seconds in (1, 2, 3, 4, 990):
        run_id = start(session_factory, version, user)
        work(make_worker(session_factory))
        set_seconds(session_factory, run_id, seconds)
    result = overview(sign_in("operator"))["processing"]
    assert (result["count"], result["median_seconds"]) == (5, 3)
    assert result["p95_seconds"] == pytest.approx(4 + 0.8 * 986)


def test_waiting_for_a_person_is_not_processing(
    session_factory: SessionFactory, sign_in: SignIn
) -> None:
    user = add_user(session_factory, "operator")
    run_id = start(session_factory, publish(session_factory, ASK, user), user)
    work(make_worker(session_factory))
    with session_factory.begin() as session:
        session.execute(update(ApprovalRequest).values(created_at=func.now() - timedelta(hours=3)))
    client = sign_in("approver")
    assert overview(client)["now"] == {"running": 0, "waiting": 1}
    item = client.get("/api/v1/approvals").json()["items"][0]
    detail = client.get(f"/api/v1/approvals/{item['id']}").json()
    body = {"decision": "approved", "payload_hash": detail["payload_hash"]}
    decided = client.post(f"/api/v1/approvals/{item['id']}/decision", json=body)
    assert decided.status_code == 200, decided.text
    work(make_worker(session_factory))
    assert run_of(session_factory, run_id).status == "succeeded"
    set_seconds(session_factory, run_id, 2)

    result = overview(client)
    assert result["decisions"] == {"approved": 1, "rejected": 0}
    assert result["waiting"]["median_seconds"] == pytest.approx(3 * 3600, abs=60)
    # Asking and saving: two attempts with two seconds each
    assert result["processing"]["median_seconds"] == 4
    assert [step["node_id"] for step in steps(client)] == ["save"]


def test_a_step_counts_once_however_often_it_was_tried(
    session_factory: SessionFactory, sign_in: SignIn
) -> None:
    user = add_user(session_factory, "operator")
    version = publish(session_factory, SAVE, user)

    def fails_first(context: NodeContext) -> Any:
        if context.attempt == 1:
            raise NodeFailed("BUSY", "Busy", retryable=True)
        raise NodeFailed("BROKEN", "Broken")

    failed = start(session_factory, version, user)
    worker = make_worker(session_factory, record__save=fails_first)
    work(worker)
    with session_factory.begin() as session:
        session.execute(update(NodeRun).values(available_at=func.now()))
    work(worker)
    assert nodes_of(session_factory, failed)["save"].attempt_count == 2
    good = start(session_factory, version, user)
    work(make_worker(session_factory))
    set_seconds(session_factory, good, 5)

    [step] = steps(sign_in("operator"))
    assert (step["finished"], step["failed"], step["retried"]) == (2, 1, 1)
    assert step["most_common_error"] == "BROKEN"
    assert step["name"] == "Save"
    assert step["durations"] == {"count": 1, "median_seconds": 5, "p95_seconds": 5}


def test_numbers_of_one_workflow(session_factory: SessionFactory, sign_in: SignIn) -> None:
    user = add_user(session_factory, "operator")
    first, second = (publish(session_factory, SAVE, user) for _ in range(2))
    run_id = start(session_factory, first, user)
    start(session_factory, second, user)
    work(make_worker(session_factory))
    workflow = run_of(session_factory, run_id).workflow_id
    client = sign_in("operator")
    assert len(steps(client)) == 2
    assert [step["workflow_id"] for step in steps(client, workflow_id=workflow)] == [str(workflow)]
    days = overview(client, workflow_id=workflow)["days"]
    assert sum(day["succeeded"] for day in days) == 1

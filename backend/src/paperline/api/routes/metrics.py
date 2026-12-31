"""Numbers for the overview. `docs/metrics.md` defines each one; a test checks each definition."""

from datetime import date, datetime, time, timedelta
from typing import Annotated, Any
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import ColumnElement, Select, and_, func, literal, select, tuple_
from sqlalchemy.dialects.postgresql import ARRAY, TIMESTAMP
from sqlalchemy.orm import Session

from paperline.api.deps import CurrentUser, Db
from paperline.api.errors import ApiError
from paperline.domain.graph import Graph
from paperline.domain.planner import NodeStatus, RunStatus
from paperline.persistence.models import (
    ApprovalRequest,
    NodeAttempt,
    NodeRun,
    Run,
    Workflow,
    WorkflowVersion,
)

router = APIRouter(prefix="/metrics", tags=["metrics"])

Days = Annotated[int, Query(ge=1, le=90, description="Length of the period, today included")]
TimeZone = Annotated[str, Query(description="Where a day begins, for example `Europe/Rome`")]
OnlyWorkflow = Annotated[UUID | None, Query(description="Only runs of this workflow")]


class Durations(BaseModel):
    """Half of the values are below the median, 95 of 100 are below `p95_seconds`."""

    count: int
    median_seconds: float | None
    p95_seconds: float | None


class Now(BaseModel):
    """The state at this moment, whatever the period is."""

    running: int
    waiting: int


class Day(BaseModel):
    """Runs by the day on which they were started. `open` are those without a result yet."""

    day: date
    succeeded: int
    failed: int
    cancelled: int
    open: int


class Decisions(BaseModel):
    approved: int
    rejected: int


class Overview(BaseModel):
    now: Now
    days: list[Day]
    processing: Durations
    waiting: Durations
    decisions: Decisions


class StepNumbers(BaseModel):
    workflow_id: UUID
    workflow_name: str
    node_id: str
    name: str
    type: str
    finished: int
    failed: int
    retried: int
    most_common_error: str | None
    durations: Durations


def _day_starts(db: Session, days: int, zone_name: str) -> list[datetime]:
    """Midnight of each day in the time zone of the reader. A day can have 23 or 25 hours."""
    try:
        zone = ZoneInfo(zone_name)
    except (ZoneInfoNotFoundError, ValueError) as error:
        raise ApiError(422, "UNKNOWN_TIME_ZONE", "This time zone does not exist.") from error
    today = db.execute(select(func.now())).scalar_one().astimezone(zone).date()
    return [
        datetime.combine(today - timedelta(days=back), time(), zone)
        for back in range(days - 1, -1, -1)
    ]


def _started(since: datetime, workflow_id: UUID | None) -> ColumnElement[bool]:
    chosen = Run.created_at >= since
    return chosen if workflow_id is None else and_(chosen, Run.workflow_id == workflow_id)


def _seconds(start: Any, end: Any) -> ColumnElement[Any]:
    return func.extract("epoch", end - start)


def _durations(value: Any) -> list[ColumnElement[Any]]:
    return [
        func.count(value),
        func.percentile_cont(0.5).within_group(value),
        func.percentile_cont(0.95).within_group(value),
    ]


def _durations_out(row: Any) -> Durations:
    count, median, p95 = row
    return Durations(count=count, median_seconds=median, p95_seconds=p95)


@router.get("/overview")
def get_overview(
    db: Db,
    _: CurrentUser,
    days: Days = 30,
    time_zone: TimeZone = "UTC",
    workflow_id: OnlyWorkflow = None,
) -> Overview:
    """Runs that were started in the period.

    `processing` is the time that workers spent on a run, all attempts together. `waiting` is the
    time from asking a person until the decision. They are separate because one run can be
    processed in a second and wait for a weekend.
    """
    starts = _day_starts(db, days, time_zone)
    in_period = _started(starts[0], workflow_id)

    active = select(Run.status, func.count()).where(
        Run.status.in_([RunStatus.RUNNING, RunStatus.WAITING])
    )
    if workflow_id is not None:
        active = active.where(Run.workflow_id == workflow_id)
    now = {status: count for status, count in db.execute(active.group_by(Run.status))}

    # Finds the day of a run by comparing with every midnight.
    boundaries = literal(starts, ARRAY(TIMESTAMP(timezone=True)))
    day = func.width_bucket(Run.created_at, boundaries).label("day")
    counts: dict[tuple[int, str], int] = {
        (number, status): count
        for number, status, count in db.execute(
            select(day, Run.status, func.count()).where(in_period).group_by(day, Run.status)
        )
    }

    per_run: Select[Any] = (
        select(func.sum(_seconds(NodeAttempt.started_at, NodeAttempt.finished_at)).label("spent"))
        .join(NodeRun, NodeRun.id == NodeAttempt.node_run_id)
        .join(Run, Run.id == NodeRun.run_id)
        .where(in_period, Run.status == RunStatus.SUCCEEDED)
        .group_by(Run.id)
    )
    spent = per_run.subquery().c.spent

    decided = (
        select(ApprovalRequest.status, ApprovalRequest.created_at, ApprovalRequest.decided_at)
        .join(NodeRun, NodeRun.id == ApprovalRequest.node_run_id)
        .join(Run, Run.id == NodeRun.run_id)
        .where(in_period, ApprovalRequest.decided_at.is_not(None))
        .subquery()
    )
    waited = _seconds(decided.c.created_at, decided.c.decided_at)
    decisions = {
        status: count
        for status, count in db.execute(
            select(decided.c.status, func.count()).group_by(decided.c.status)
        )
    }

    def of_day(number: int, *states: str) -> int:
        return sum(counts.get((number, state), 0) for state in states)

    return Overview(
        now=Now(running=now.get("running", 0), waiting=now.get("waiting", 0)),
        days=[
            Day(
                day=start.date(),
                succeeded=of_day(number, "succeeded"),
                failed=of_day(number, "failed"),
                cancelled=of_day(number, "cancelled"),
                open=of_day(number, "running", "waiting"),
            )
            for number, start in enumerate(starts, start=1)
        ],
        processing=_durations_out(db.execute(select(*_durations(spent))).one()),
        waiting=_durations_out(db.execute(select(*_durations(waited))).one()),
        decisions=Decisions(
            approved=decisions.get("approved", 0), rejected=decisions.get("rejected", 0)
        ),
    )


@router.get("/steps")
def get_step_numbers(
    db: Db,
    _: CurrentUser,
    days: Days = 30,
    time_zone: TimeZone = "UTC",
    workflow_id: OnlyWorkflow = None,
) -> list[StepNumbers]:
    """The steps that workers finished, those that failed most often first.

    A step counts once per run. The durations are those of the successful attempts.
    """
    in_period = _started(_day_starts(db, days, time_zone)[0], workflow_id)
    has_failed = NodeRun.status == NodeStatus.FAILED
    # A step has at most one successful attempt, so this join never counts a step twice.
    success = and_(NodeAttempt.node_run_id == NodeRun.id, NodeAttempt.outcome == "succeeded")
    duration = _seconds(NodeAttempt.started_at, NodeAttempt.finished_at)
    failures = func.count().filter(has_failed)
    rows = db.execute(
        select(
            Run.workflow_id,
            Workflow.name,
            NodeRun.node_id,
            func.max(NodeRun.node_type),
            func.max(WorkflowVersion.version_number),
            func.count(),
            failures,
            func.count().filter(NodeRun.attempt_count > 1),
            func.mode().within_group(NodeRun.error_code).filter(has_failed),
            *_durations(duration),
        )
        .select_from(NodeRun)
        .join(Run, Run.id == NodeRun.run_id)
        .join(Workflow, Workflow.id == Run.workflow_id)
        .join(WorkflowVersion, WorkflowVersion.id == Run.workflow_version_id)
        .outerjoin(NodeAttempt, success)
        .where(
            in_period,
            NodeRun.attempt_count > 0,
            NodeRun.status.in_([NodeStatus.SUCCEEDED, NodeStatus.FAILED]),
            # Asking a person takes no time, and the answer is not the result of a worker.
            NodeRun.node_type != "approval",
        )
        .group_by(Run.workflow_id, Workflow.name, NodeRun.node_id)
        .order_by(failures.desc(), Workflow.name, NodeRun.node_id)
    ).all()
    names = _step_names(db, {(row[0], row[4]) for row in rows})
    return [
        StepNumbers(
            workflow_id=row[0],
            workflow_name=row[1],
            node_id=row[2],
            name=names.get((row[0], row[4], row[2]), row[2]),
            type=row[3],
            finished=row[5],
            failed=row[6],
            retried=row[7],
            most_common_error=row[8],
            durations=_durations_out(row[9:12]),
        )
        for row in rows
    ]


def _step_names(db: Session, versions: set[tuple[UUID, int]]) -> dict[tuple[UUID, int, str], str]:
    """The names as they are in the newest version that ran."""
    found = db.scalars(
        select(WorkflowVersion).where(
            tuple_(WorkflowVersion.workflow_id, WorkflowVersion.version_number).in_(versions)
        )
    )
    return {
        (version.workflow_id, version.version_number, node.id): node.name
        for version in found
        for node in Graph.model_validate(version.graph).nodes
    }

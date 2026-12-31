"""Finds earlier requests for the same case, so that nobody approves an invoice twice by mistake.

Two requests belong together if their documents have the same bytes, or if the values that the
workflow names in `unique_by` are the same, for example the supplier and the number of the invoice.

Doing something again can be right: the first run failed, or was rejected. So nothing is forbidden.
But if an earlier request was approved and had an effect, or still can have one, the approver has to
confirm exactly this earlier request and say why.
"""

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from paperline.domain.planner import NodeStatus, RunStatus
from paperline.persistence.models import ApprovalRequest, NodeAttempt, NodeRun, Run, StoredDocument

MOST_SHOWN = 20

# `may_be_sent`: it was tried and not confirmed, so the receiver can have it.
Effect = Literal["saved", "sent", "may_be_sent"]
# After these errors of a webhook, not one byte of the request has left. With every other error, or
# with none because the worker was lost, the receiver can have it.
NOTHING_SENT = (
    "NOT_APPROVED",
    "MISSING_VALUE",
    "DESTINATION_NOT_ACTIVE",
    "ADDRESS_REFUSED",
    "NOT_REACHED",
    "CERTIFICATE_INVALID",
    "SECRET_MISSING",
    "SECRET_INVALID",
)


@dataclass(frozen=True)
class Similar:
    approval: ApprovalRequest
    run: Run
    same_document: bool
    same_values: bool
    effects: tuple[Effect, ...]

    @property
    def needs_confirmation(self) -> bool:
        """Approved, and it had an effect or still can have one."""
        active = self.run.status in (RunStatus.RUNNING, RunStatus.WAITING)
        return self.approval.status == "approved" and bool(self.effects or active)


def lock_case(session: Session, approval: ApprovalRequest, run: Run) -> None:
    """Two people who approve the same case at the same moment have to pass here one by one.

    The locks belong to the case and not to a row, because the other request is another row. Always
    in the same order, and always after the lock of the own run, which nobody else wants.
    """
    keys = [approval.case_key, _document_hash(session, run)]
    numbers = sorted({_lock_number(key) for key in keys if key is not None})
    for number in numbers:
        session.execute(select(func.pg_advisory_xact_lock(number)))


def _lock_number(key: bytes) -> int:
    return int.from_bytes(hashlib.sha256(b"case" + key).digest()[:8], signed=True)


def _document_hash(session: Session, run: Run) -> bytes | None:
    if run.document_id is None:
        return None
    return session.scalar(select(StoredDocument.sha256).where(StoredDocument.id == run.document_id))


def find_similar(session: Session, approval: ApprovalRequest, run: Run) -> list[Similar]:
    """Requests in other runs, the approved ones first. Cancelled requests had no effect."""
    document = _document_hash(session, run)
    same: list[Any] = []
    if approval.case_key is not None:
        same.append(ApprovalRequest.case_key == approval.case_key)
    if document is not None:
        same.append(StoredDocument.sha256 == document)
    if not same:
        return []
    query = (
        select(ApprovalRequest, Run, StoredDocument.sha256)
        .join(NodeRun, NodeRun.id == ApprovalRequest.node_run_id)
        .join(Run, Run.id == NodeRun.run_id)
        .outerjoin(StoredDocument, StoredDocument.id == Run.document_id)
        .where(Run.id != run.id, ApprovalRequest.status != "cancelled", or_(*same))
        .order_by((ApprovalRequest.status == "approved").desc(), ApprovalRequest.id.desc())
    )
    rows = session.execute(query).all()
    effects = _effects(session, [found.id for _, found, _ in rows])
    return [
        Similar(
            approval=other,
            run=found,
            same_document=document is not None and sha256 == document,
            same_values=approval.case_key is not None and other.case_key == approval.case_key,
            effects=effects.get(found.id, ()),
        )
        for other, found, sha256 in rows
    ]


def _effects(session: Session, runs: Sequence[UUID]) -> dict[UUID, tuple[Effect, ...]]:
    result: dict[UUID, set[Effect]] = {}
    # One attempt that may have arrived is enough, also if a later one certainly did not.
    code = NodeAttempt.error_code
    may_be_sent = (
        select(NodeAttempt.id)
        .where(
            NodeAttempt.node_run_id == NodeRun.id, or_(code.is_(None), code.not_in(NOTHING_SENT))
        )
        .exists()
    )
    rows = session.execute(
        select(NodeRun.run_id, NodeRun.node_type, NodeRun.status, may_be_sent).where(
            NodeRun.run_id.in_(runs), NodeRun.node_type.in_(["record.save", "webhook.send"])
        )
    )
    for run_id, node_type, status, doubtful in rows:
        done = status == NodeStatus.SUCCEEDED
        if node_type == "webhook.send" and (done or doubtful):
            result.setdefault(run_id, set()).add("sent" if done else "may_be_sent")
        elif node_type == "record.save" and done:
            result.setdefault(run_id, set()).add("saved")
    return {run_id: tuple(sorted(found)) for run_id, found in result.items()}


def runs_with_document(
    session: Session, sha256: bytes, except_run: UUID | None = None
) -> Sequence[Run]:
    """The latest runs that used a file with the same bytes."""
    query = (
        select(Run)
        .join(StoredDocument, StoredDocument.id == Run.document_id)
        .where(StoredDocument.sha256 == sha256)
        .order_by(Run.id.desc())
        .limit(MOST_SHOWN)
    )
    if except_run is not None:
        query = query.where(Run.id != except_run)
    return session.scalars(query).all()

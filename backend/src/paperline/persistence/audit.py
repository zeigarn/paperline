"""Who did what. Written in the same transaction as the action itself."""

from uuid import UUID

from sqlalchemy import BigInteger, ForeignKey, Identity, Index
from sqlalchemy.orm import Mapped, Session, mapped_column

from paperline.logs import request_id
from paperline.persistence.base import Base, Json, WithCreatedAt


class AuditEvent(WithCreatedAt, Base):
    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    actor_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str]
    target_type: Mapped[str]
    target_id: Mapped[UUID | None]
    details: Mapped[Json]
    request_id: Mapped[str | None]

    __table_args__ = (Index("ix_audit_events_target_id_id", "target_id", "id"),)


def audit(
    session: Session,
    actor_id: UUID | None,
    action: str,
    target_type: str,
    target_id: UUID | None,
    **details: object,
) -> None:
    session.add(
        AuditEvent(
            actor_id=actor_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            details=details,
            request_id=request_id.get(),
        )
    )

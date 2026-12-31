"""Uploaded files and what the models answered about them."""

from uuid import UUID

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, LargeBinary
from sqlalchemy.orm import Mapped, mapped_column

from paperline.persistence.base import Base, WithCreatedAt, WithId


class StoredDocument(WithId, WithCreatedAt, Base):
    __tablename__ = "documents"

    uploaded_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    # Only for people. The file on the disk has a random name.
    filename: Mapped[str]
    storage_key: Mapped[str] = mapped_column(unique=True)
    media_type: Mapped[str]
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    # Not unique: the same file can be used again. The approver sees that it was.
    sha256: Mapped[bytes] = mapped_column(LargeBinary, index=True)


class AiCall(WithId, WithCreatedAt, Base):
    """One request to a model. The answer is untrusted text."""

    __tablename__ = "ai_calls"

    node_attempt_id: Mapped[UUID] = mapped_column(ForeignKey("node_attempts.id"), index=True)
    position: Mapped[int]
    provider: Mapped[str]
    model: Mapped[str]
    prompt_version: Mapped[str]
    status: Mapped[str]
    raw_response: Mapped[str | None]
    problem: Mapped[str | None]
    duration_ms: Mapped[int]
    input_tokens: Mapped[int | None]
    output_tokens: Mapped[int | None]

    __table_args__ = (
        CheckConstraint(
            "status IN ('valid', 'invalid', 'unavailable', 'timeout', 'too_large')",
            name="known_status",
        ),
    )

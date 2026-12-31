"""Where webhooks may be sent. An administrator registers every address."""

from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, text
from sqlalchemy.orm import Mapped, mapped_column

from paperline.persistence.base import Base, WithCreatedAt, WithId


class WebhookDestination(WithId, WithCreatedAt, Base):
    """The URL never changes (a trigger protects it). A workflow that was published for one address
    must not send to another one later. A new address is a new destination."""

    __tablename__ = "webhook_destinations"

    name: Mapped[str] = mapped_column(unique=True)
    url: Mapped[str]
    # Name of the environment variable with the signing key. The key itself is never stored.
    secret_name: Mapped[str | None]
    is_active: Mapped[bool] = mapped_column(server_default=text("true"))
    created_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))

    __table_args__ = (
        CheckConstraint("url ~ '^https?://'", name="web_address"),
        CheckConstraint("secret_name ~ '^WEBHOOK_SECRET_[A-Z0-9_]+$'", name="secret_prefix"),
    )

from datetime import datetime
from typing import Annotated
from uuid import UUID, uuid4

import httpx
from fastapi import APIRouter
from pydantic import BaseModel, StringConstraints
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from paperline.api.deps import AppSettings, Db, allow
from paperline.api.errors import ApiError, not_found
from paperline.api.schemas import Body, ShortText
from paperline.engine.results import Destination, NodeFailed
from paperline.nodes.webhook import WebhookSender, example_body
from paperline.persistence.audit import audit
from paperline.persistence.models import User, WebhookDestination
from paperline.security.outbound import AddressRefused, parse
from paperline.security.permissions import Permission

router = APIRouter(prefix="/destinations", tags=["destinations"])

TEST_SECONDS = 10
SecretName = Annotated[
    str, StringConstraints(pattern=r"^WEBHOOK_SECRET_[A-Z0-9_]+$", max_length=80)
]


class DestinationOut(BaseModel):
    id: UUID
    name: str
    # Without the path, because some systems put a secret there.
    origin: str
    secret_name: str | None
    is_active: bool
    created_at: datetime


class DestinationCreate(Body):
    name: ShortText
    url: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]
    secret_name: SecretName | None = None


class DestinationUpdate(Body):
    name: ShortText | None = None
    is_active: bool | None = None


class Delivery(BaseModel):
    delivered: bool
    message: str


def origin_of(url: str) -> str:
    parsed = httpx.URL(url)
    return f"{parsed.scheme}://{parsed.netloc.decode('ascii')}"


def _out(item: WebhookDestination) -> DestinationOut:
    return DestinationOut(
        id=item.id,
        name=item.name,
        origin=origin_of(item.url),
        secret_name=item.secret_name,
        is_active=item.is_active,
        created_at=item.created_at,
    )


def _save(db: Session) -> None:
    try:
        db.flush()
    except IntegrityError as error:
        raise ApiError(
            409, "NAME_IN_USE", "There is already a destination with this name."
        ) from error


def _get(db: Session, destination_id: UUID) -> WebhookDestination:
    item = db.get(WebhookDestination, destination_id)
    if item is None:
        raise not_found("This destination")
    return item


@router.get("")
def list_destinations(db: Db, _: User = allow(Permission.WORKFLOW_EDIT)) -> list[DestinationOut]:
    return [
        _out(item)
        for item in db.scalars(select(WebhookDestination).order_by(WebhookDestination.name))
    ]


@router.post("", status_code=201)
def create_destination(
    body: DestinationCreate,
    db: Db,
    settings: AppSettings,
    admin: User = allow(Permission.DESTINATION_MANAGE),
) -> DestinationOut:
    """The address cannot be changed later. A published workflow always sends to the same one."""
    try:
        parse(body.url, settings.webhook_allowed_private_hosts)
    except AddressRefused as error:
        raise ApiError(
            422, "ADDRESS_REFUSED", str(error), issues=[{"path": ["url"], "message": str(error)}]
        ) from error
    item = WebhookDestination(
        name=body.name, url=body.url, secret_name=body.secret_name, created_by=admin.id
    )
    db.add(item)
    _save(db)
    audit(
        db, admin.id, "destination.created", "destination", item.id,
        name=item.name, origin=origin_of(item.url),
    )  # fmt: skip
    db.refresh(item)
    return _out(item)


@router.patch("/{destination_id}")
def update_destination(
    destination_id: UUID,
    body: DestinationUpdate,
    db: Db,
    admin: User = allow(Permission.DESTINATION_MANAGE),
) -> DestinationOut:
    """A webhook step fails if its destination is not active at that moment."""
    item = _get(db, destination_id)
    changes = body.model_dump(exclude_none=True)
    for name, value in changes.items():
        setattr(item, name, value)
    _save(db)
    audit(db, admin.id, "destination.updated", "destination", item.id, **changes)
    return _out(item)


@router.post("/{destination_id}/test")
def send_test_message(
    destination_id: UUID,
    db: Db,
    settings: AppSettings,
    admin: User = allow(Permission.DESTINATION_MANAGE),
) -> Delivery:
    """Sends one signed test message with the same checks as a workflow."""
    item = _get(db, destination_id)
    audit(db, admin.id, "destination.tested", "destination", item.id)
    sender = WebhookSender(settings.webhook_allowed_private_hosts)
    destination = Destination(item.name, item.url, item.secret_name)
    try:
        status = sender.send(destination, str(uuid4()), example_body(), TEST_SECONDS)
    except NodeFailed as error:
        return Delivery(delivered=False, message=error.failure.message)
    return Delivery(delivered=True, message=f"{item.name} answered with status {status}.")

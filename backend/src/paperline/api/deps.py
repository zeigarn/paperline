"""What the routes need from the application."""

from collections.abc import Iterator
from typing import Annotated, cast

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from paperline.persistence.database import SessionFactory
from paperline.settings import Settings


def get_app_settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


def get_session(request: Request) -> Iterator[Session]:
    """One transaction per request. It is committed only if the route did not raise."""
    factory = cast(SessionFactory, request.app.state.session_factory)
    with factory() as session, session.begin():
        yield session


Db = Annotated[Session, Depends(get_session, scope="function")]
AppSettings = Annotated[Settings, Depends(get_app_settings)]

"""Shared parts of requests and responses."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import Query
from pydantic import BaseModel, ConfigDict, StringConstraints

Role = Literal["administrator", "operator", "approver"]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
LongText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]
Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_lower=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    ),
]


class Body(BaseModel):
    """A request body. Unknown fields are refused: they are usually a spelling mistake."""

    model_config = ConfigDict(extra="forbid")


class Page[Item](BaseModel):
    items: list[Item]
    next_cursor: str | None = None


class PersonOut(BaseModel):
    id: UUID
    display_name: str


Limit = Annotated[int, Query(ge=1, le=100)]
Cursor = Annotated[UUID | None, Query(description="`next_cursor` of the previous page")]
NumberCursor = Annotated[int | None, Query(description="`next_cursor` of the previous page")]


def page[Row, Item](rows: list[Row], limit: int, items: list[Item], key: str = "id") -> Page[Item]:
    """The query asks for one row more than the limit, which shows if there is a next page."""
    more = len(rows) > limit
    cursor = str(getattr(rows[limit - 1], key)) if more else None
    return Page(items=items[:limit], next_cursor=cursor)

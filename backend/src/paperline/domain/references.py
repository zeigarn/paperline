"""References to the output of earlier nodes: {"$ref": "nodes.<node>.output.<path>"}."""

import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Discriminator, Field, JsonValue, Tag

PATTERN = r"^nodes\.([a-z][a-z0-9_]{0,39})\.output\.([a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*){0,3})$"


class Ref(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ref: Annotated[str, Field(alias="$ref", pattern=PATTERN, max_length=200)]

    def _parts(self) -> tuple[str, str]:
        match = re.match(PATTERN, self.ref)
        assert match is not None
        return match[1], match[2]

    @property
    def node_id(self) -> str:
        return self._parts()[0]

    @property
    def path(self) -> str:
        return self._parts()[1]


type Scalar = str | int | float | bool | None
# The tag makes sure that a wrong reference gives one message, not one for each type of the union.
type Value = Annotated[
    Annotated[Ref, Tag("ref")] | Annotated[Scalar, Tag("fixed")],
    Discriminator(lambda value: "ref" if isinstance(value, dict | Ref) else "fixed"),
]


@dataclass(frozen=True)
class Resolved:
    """`available` is false if the node was skipped or did not produce the field."""

    value: JsonValue
    available: bool


type Outputs = Mapping[str, Mapping[str, JsonValue] | None]


def resolve(value: Value, outputs: Outputs) -> Resolved:
    if not isinstance(value, Ref):
        return Resolved(value, True)
    current: JsonValue = dict(outputs.get(value.node_id) or {})
    for part in value.path.split("."):
        if not isinstance(current, dict) or part not in current:
            return Resolved(None, False)
        current = current[part]
    return Resolved(current, True)


def find_refs(value: object) -> Iterator[Ref]:
    """All references inside a parsed node configuration."""
    if isinstance(value, Ref):
        yield value
    elif isinstance(value, BaseModel):
        for name in type(value).model_fields:
            yield from find_refs(getattr(value, name))
    elif isinstance(value, Mapping):
        for item in value.values():
            yield from find_refs(item)
    elif isinstance(value, list | tuple):
        for item in value:
            yield from find_refs(item)

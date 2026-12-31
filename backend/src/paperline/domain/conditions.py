"""Conditions of the branch node. They are data, so nothing is ever evaluated as code."""

from typing import Annotated, Literal

from pydantic import Field, JsonValue

from paperline.domain.graph import Slug, Strict
from paperline.domain.references import Outputs, Ref, Scalar, resolve
from paperline.domain.values import is_blank, normalise_text, parse_decimal

Operator = Literal[
    "equals", "not_equals", "greater_than", "less_than", "contains", "is_empty", "is_not_empty"
]


class Condition(Strict):
    field: Ref
    operator: Operator
    value: Scalar = None


class Case(Strict):
    name: Slug
    label: str = Field(min_length=1, max_length=60)
    match: Literal["all", "any"] = "all"
    conditions: Annotated[list[Condition], Field(min_length=1, max_length=10)]


def _equal(left: JsonValue, right: Scalar) -> bool:
    if isinstance(left, bool) or isinstance(right, bool):
        return left is right
    a, b = parse_decimal(left), parse_decimal(right)
    if a is not None and b is not None:
        return a == b
    if isinstance(left, str) and isinstance(right, str):
        return normalise_text(left) == normalise_text(right)
    return left == right


def holds(condition: Condition, outputs: Outputs) -> bool:
    """A missing value is empty. Every comparison with an empty value is false."""
    left = resolve(condition.field, outputs).value
    right = condition.value
    match condition.operator:
        case "is_empty":
            return is_blank(left)
        case "is_not_empty":
            return not is_blank(left)
    if is_blank(left):
        return False
    match condition.operator:
        case "equals":
            return _equal(left, right)
        case "not_equals":
            return not _equal(left, right)
        case "contains":
            if isinstance(left, list):
                return any(_equal(item, right) for item in left)
            return normalise_text(str(right)) in normalise_text(str(left))
        case "greater_than" | "less_than":
            a, b = parse_decimal(left), parse_decimal(right)
            if a is None or b is None:
                return False
            return a > b if condition.operator == "greater_than" else a < b
    raise AssertionError(condition.operator)


def choose_case(cases: list[Case], outputs: Outputs) -> str:
    """The first case that matches wins. Without a match it is `else`."""
    for case in cases:
        results = [holds(condition, outputs) for condition in case.conditions]
        if all(results) if case.match == "all" else any(results):
            return case.name
    return "else"

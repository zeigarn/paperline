"""Checks what a person enters to start a run."""

from collections.abc import Mapping

from pydantic import JsonValue

from paperline.domain.node_types import InputField, ManualTrigger
from paperline.domain.values import is_blank, parse_date, parse_decimal

LONGEST_TEXT = 20_000


class InvalidInput(Exception):
    def __init__(self, problems: list[dict[str, object]]) -> None:
        super().__init__("The input is not valid.")
        self.problems = problems


def _read(field: InputField, value: object) -> tuple[JsonValue, str | None]:
    if is_blank(value):
        return None, "This field is required." if field.required else None
    match field.type:
        case "text":
            if not isinstance(value, str):
                return None, "This must be text."
            if len(value) > LONGEST_TEXT:
                return None, f"This text is longer than {LONGEST_TEXT} characters."
            if "\x00" in value:
                return None, "This text contains a character that cannot be stored."
            return value, None
        case "decimal":
            number = parse_decimal(value)
            return (str(number), None) if number is not None else (None, "This is not a number.")
        case "date":
            day = parse_date(value)
            return (day.isoformat(), None) if day else (None, "Use a date like 2026-12-31.")
        case "boolean":
            return (value, None) if isinstance(value, bool) else (None, "This must be yes or no.")


def read_input(trigger: ManualTrigger, data: Mapping[str, object]) -> dict[str, JsonValue]:
    problems: list[dict[str, object]] = []
    result: dict[str, JsonValue] = {}
    known = {field.key for field in trigger.fields}
    for key in data:
        if key not in known:
            problems.append({"path": ["input", key], "message": "The workflow has no such field."})
    for field in trigger.fields:
        result[field.key], problem = _read(field, data.get(field.key))
        if problem:
            problems.append({"path": ["input", field.key], "message": problem})
    if problems:
        raise InvalidInput(problems)
    return result

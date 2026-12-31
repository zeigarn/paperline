"""Rules of the validate node: deterministic checks on extracted values."""

from collections.abc import Callable
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import Field, JsonValue, model_validator

from paperline.domain.graph import Strict
from paperline.domain.references import Outputs, Ref, resolve
from paperline.domain.values import is_blank, normalise_text, parse_date, parse_decimal


class Rule(Strict):
    message: str = Field(default="", max_length=200, description="Shown when the check fails")


class Required(Rule):
    kind: Literal["required"] = "required"
    field: Ref


class DecimalRange(Rule):
    kind: Literal["decimal_range"] = "decimal_range"
    field: Ref
    minimum: Decimal | None = None
    maximum: Decimal | None = None

    @model_validator(mode="after")
    def has_a_limit(self) -> "DecimalRange":
        if self.minimum is None and self.maximum is None:
            raise ValueError("Set a minimum, a maximum or both.")
        if self.minimum is not None and self.maximum is not None and self.minimum > self.maximum:
            raise ValueError("The minimum is larger than the maximum.")
        return self


class SumEquals(Rule):
    kind: Literal["sum_equals"] = "sum_equals"
    addends: Annotated[list[Ref], Field(min_length=1, max_length=10)]
    total: Ref
    tolerance: Decimal = Field(default=Decimal("0.01"), ge=0)


class ValidDate(Rule):
    kind: Literal["valid_date"] = "valid_date"
    field: Ref


class DateOrder(Rule):
    kind: Literal["date_order"] = "date_order"
    earlier: Ref
    later: Ref


class OneOf(Rule):
    kind: Literal["one_of"] = "one_of"
    field: Ref
    values: Annotated[list[str], Field(min_length=1, max_length=50)]


class AppearsInText(Rule):
    """The best cheap defence against invented values: a real one must be in the document."""

    kind: Literal["appears_in_text"] = "appears_in_text"
    field: Ref
    text: Ref


AnyRule = Annotated[
    Required | DecimalRange | SumEquals | ValidDate | DateOrder | OneOf | AppearsInText,
    Field(discriminator="kind"),
]


def _get(ref: Ref, outputs: Outputs) -> JsonValue:
    return resolve(ref, outputs).value


def _name(ref: Ref) -> str:
    return ref.path.rsplit(".", 1)[-1].replace("_", " ")


def _required(rule: Required, outputs: Outputs) -> str | None:
    return f"“{_name(rule.field)}” is missing." if is_blank(_get(rule.field, outputs)) else None


def _decimal_range(rule: DecimalRange, outputs: Outputs) -> str | None:
    number = parse_decimal(_get(rule.field, outputs))
    name = _name(rule.field)
    if number is None:
        return f"“{name}” is not a clear number."
    if rule.minimum is not None and number < rule.minimum:
        return f"“{name}” is {number}, below the minimum of {rule.minimum}."
    if rule.maximum is not None and number > rule.maximum:
        return f"“{name}” is {number}, above the maximum of {rule.maximum}."
    return None


def _sum_equals(rule: SumEquals, outputs: Outputs) -> str | None:
    numbers: list[Decimal] = []
    for ref in [*rule.addends, rule.total]:
        number = parse_decimal(_get(ref, outputs))
        if number is None:
            return f"“{_name(ref)}” is not a clear number, so the sum cannot be checked."
        numbers.append(number)
    *addends, total = numbers
    if abs(sum(addends, Decimal(0)) - total) <= rule.tolerance:
        return None
    names = " + ".join(f"“{_name(ref)}”" for ref in rule.addends)
    return f"{names} is {sum(addends, Decimal(0))}, but “{_name(rule.total)}” is {total}."


def _date(ref: Ref, outputs: Outputs) -> date | str:
    return parse_date(_get(ref, outputs)) or f"“{_name(ref)}” is not a date like 2026-12-31."


def _valid_date(rule: ValidDate, outputs: Outputs) -> str | None:
    result = _date(rule.field, outputs)
    return result if isinstance(result, str) else None


def _date_order(rule: DateOrder, outputs: Outputs) -> str | None:
    earlier, later = _date(rule.earlier, outputs), _date(rule.later, outputs)
    if isinstance(earlier, str):
        return earlier
    if isinstance(later, str):
        return later
    if earlier <= later:
        return None
    return f"“{_name(rule.earlier)}” ({earlier}) is after “{_name(rule.later)}” ({later})."


def _one_of(rule: OneOf, outputs: Outputs) -> str | None:
    value = _get(rule.field, outputs)
    allowed = {normalise_text(item) for item in rule.values}
    if isinstance(value, str) and normalise_text(value) in allowed:
        return None
    return f"“{_name(rule.field)}” is not one of: {', '.join(rule.values)}."


def _occurs(value: str, text: str) -> bool:
    """A long number can be written with and without spaces, for example a bank account."""
    joined = value.replace(" ", "")
    return value in text or (len(joined) >= 10 and joined in text.replace(" ", ""))


def _appears_in_text(rule: AppearsInText, outputs: Outputs) -> str | None:
    value, text = _get(rule.field, outputs), _get(rule.text, outputs)
    if is_blank(value):
        return f"“{_name(rule.field)}” is missing."
    if isinstance(text, str) and _occurs(normalise_text(str(value)), normalise_text(text)):
        return None
    return f"“{_name(rule.field)}” does not appear in the document."


_CHECKS: dict[type[Rule], Callable[..., str | None]] = {
    Required: _required,
    DecimalRange: _decimal_range,
    SumEquals: _sum_equals,
    ValidDate: _valid_date,
    DateOrder: _date_order,
    OneOf: _one_of,
    AppearsInText: _appears_in_text,
}


class Violation(Strict):
    rule: str
    message: str


def check_rules(rules: list[AnyRule], outputs: Outputs) -> list[Violation]:
    violations = []
    for rule in rules:
        problem = _CHECKS[type(rule)](rule, outputs)
        if problem is not None:
            violations.append(Violation(rule=rule.kind, message=rule.message or problem))
    return violations

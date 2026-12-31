import random
from decimal import Decimal
from typing import Any

import pytest
from pydantic import TypeAdapter

from paperline.domain.conditions import Case, choose_case
from paperline.domain.references import Ref, resolve
from paperline.domain.retry import Failure, retry_delay
from paperline.domain.rules import AnyRule, check_rules
from paperline.domain.values import parse_date, parse_decimal
from tests.graphs import ref


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1234.56", "1234.56"), ("1,234.56", "1234.56"), ("1.234,56", "1234.56"),
        ("1.234.567", "1234567"), ("1,234,567", "1234567"), ("12,5", "12.5"), ("-3", "-3"),
        ("1 234,56", "1234.56"), ("1.234", "1.234"), (7, "7"), (0.1, "0.1"),
        ("1,234", None), ("", None), ("12,34,5", None), ("€ 12", None), ("1e5", None),
        (True, None), (None, None), ("NaN", None), (float("inf"), None), ("1.234,5,6", None),
    ],
)  # fmt: skip
def test_amounts_are_read_or_refused_but_never_guessed(text: object, expected: str | None) -> None:
    assert parse_decimal(text) == (Decimal(expected) if expected is not None else None)


@pytest.mark.parametrize(
    ("text", "valid"),
    [("2026-02-28", True), ("2026-02-30", False), ("03/04/2026", False), ("20260228", False)],
)
def test_only_unambiguous_dates_are_accepted(text: str, valid: bool) -> None:
    assert (parse_date(text) is not None) is valid


OUTPUTS: dict[str, Any] = {
    "x": {
        "net": "100.00", "vat": "22,00", "total": "122.00", "wrong": "123.00", "empty": "  ",
        "issued": "2026-03-01", "due": "2026-03-31", "currency": "eur", "number": "INV-7",
        "invented": "INV-9", "text": "Invoice  inv-7\nTotal 122.00", "tags": ["urgent", "refund"],
        "flag": False, "ambiguous": "1,234",
    },
    "skipped": None,
}  # fmt: skip


def failures(**rule: object) -> int:
    rules = TypeAdapter(list[AnyRule]).validate_python([rule])
    return len(check_rules(rules, OUTPUTS))


@pytest.mark.parametrize(
    ("rule", "passes"),
    [
        ({"kind": "required", "field": ref("x.net")}, True),
        ({"kind": "required", "field": ref("x.empty")}, False),
        ({"kind": "required", "field": ref("x.nothing")}, False),
        ({"kind": "required", "field": ref("skipped.net")}, False),
        ({"kind": "required", "field": ref("x.flag")}, True),
        ({"kind": "decimal_range", "field": ref("x.net"), "minimum": 1, "maximum": 100}, True),
        ({"kind": "decimal_range", "field": ref("x.net"), "maximum": "99.99"}, False),
        ({"kind": "decimal_range", "field": ref("x.ambiguous"), "minimum": 0}, False),
        ({"kind": "sum_equals", "addends": [ref("x.net"), ref("x.vat")], "total": ref("x.total")},
         True),
        ({"kind": "sum_equals", "addends": [ref("x.net"), ref("x.vat")], "total": ref("x.wrong")},
         False),
        ({"kind": "sum_equals", "addends": [ref("x.net"), ref("x.empty")],
          "total": ref("x.net")}, False),
        ({"kind": "date_order", "earlier": ref("x.issued"), "later": ref("x.due")}, True),
        ({"kind": "date_order", "earlier": ref("x.due"), "later": ref("x.issued")}, False),
        ({"kind": "valid_date", "field": ref("x.net")}, False),
        ({"kind": "one_of", "field": ref("x.currency"), "values": ["EUR", "USD"]}, True),
        ({"kind": "one_of", "field": ref("x.currency"), "values": ["USD"]}, False),
        ({"kind": "appears_in_text", "field": ref("x.number"), "text": ref("x.text")}, True),
        ({"kind": "appears_in_text", "field": ref("x.invented"), "text": ref("x.text")}, False),
        ({"kind": "appears_in_text", "field": ref("x.empty"), "text": ref("x.text")}, False),
    ],
)  # fmt: skip
def test_rules(rule: dict[str, object], passes: bool) -> None:
    assert (failures(**rule) == 0) is passes


@pytest.mark.parametrize(
    ("field", "operator", "value", "expected"),
    [
        ("x.net", "greater_than", 99, True), ("x.net", "greater_than", "100", False),
        ("x.net", "less_than", 100.5, True), ("x.net", "equals", 100, True),
        ("x.currency", "equals", "EUR", True), ("x.currency", "not_equals", "EUR", False),
        ("x.tags", "contains", "refund", True), ("x.text", "contains", "total 122", True),
        ("x.flag", "equals", False, True), ("x.flag", "equals", 0, False),
        ("x.nothing", "not_equals", "EUR", False), ("x.nothing", "is_empty", None, True),
        ("x.number", "greater_than", 5, False), ("x.empty", "is_not_empty", None, False),
    ],
)  # fmt: skip
def test_conditions(field: str, operator: str, value: object, expected: bool) -> None:
    case = Case.model_validate(
        {
            "name": "yes",
            "label": "Yes",
            "conditions": [{"field": ref(field), "operator": operator, "value": value}],
        }
    )
    assert choose_case([case], OUTPUTS) == ("yes" if expected else "else")


def test_the_first_matching_case_wins() -> None:
    def case(name: str, match: str, *limits: int) -> Case:
        conditions = [
            {"field": ref("x.net"), "operator": "greater_than", "value": limit} for limit in limits
        ]
        return Case.model_validate(
            {"name": name, "label": name, "match": match, "conditions": conditions}
        )

    cases = [case("a", "all", 10, 500), case("b", "any", 10, 500), case("c", "all", 1)]
    assert choose_case(cases, OUTPUTS) == "b"


def test_a_reference_tells_missing_from_empty() -> None:
    def look(path: str) -> tuple[object, bool]:
        found = resolve(Ref.model_validate(ref(path)), {"n": {"a": None, "b": {"c": 1}}, "s": None})
        return found.value, found.available

    assert look("n.a") == (None, True)
    assert look("n.b.c") == (1, True)
    assert look("n.b.d") == (None, False)
    assert look("n.a.d") == (None, False)
    assert look("s.a") == (None, False)
    assert look("ghost.a") == (None, False)


class TestRetry:
    def delay(self, attempt: int, maximum: int = 10, **failure: Any) -> float | None:
        value = Failure("X", "x", **{"retryable": True, **failure})
        delay = retry_delay(value, attempt, maximum, random.Random(attempt))
        return None if delay is None else delay.total_seconds()

    def test_a_permanent_failure_is_not_repeated(self) -> None:
        assert self.delay(1, retryable=False) is None

    def test_the_last_attempt_is_not_repeated(self) -> None:
        assert self.delay(3, 3) is None
        assert self.delay(2, 3) is not None

    def test_the_delay_grows_up_to_a_limit(self) -> None:
        for attempt in range(1, 10):
            delay = self.delay(attempt)
            assert delay is not None
            assert 0 <= delay <= min(60, 2 * 2**attempt)

    def test_the_wish_of_the_server_is_respected_within_reason(self) -> None:
        assert self.delay(1, retry_after_seconds=120) == 120
        assert self.delay(1, retry_after_seconds=86_400) == 300

"""Reading amounts and dates that people and models wrote."""

import re
from datetime import date
from decimal import Decimal, InvalidOperation

_PLAIN = re.compile(r"^[+-]?\d+(\.\d+)?$")
_GROUPED_COMMA = re.compile(r"^[+-]?\d{1,3}(,\d{3})+(\.\d+)?$")
_GROUPED_POINT = re.compile(r"^[+-]?\d{1,3}(\.\d{3})+(,\d+)?$")
_DECIMAL_COMMA = re.compile(r"^[+-]?\d+,\d+$")


def parse_decimal(value: object) -> Decimal | None:
    """Reads 1234.56, 1,234.56 and 1.234,56. Returns None if the meaning is not certain.

    "1,234" can be a thousand in English or a bit more than one in Italian. A wrong guess moves the
    amount by a factor of 1000, so it is not guessed. "1.234" is read as a decimal point, because
    that is the format the platform asks for.
    """
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int | float | Decimal):
        number = Decimal(str(value))
        return number if number.is_finite() else None
    if not isinstance(value, str):
        return None
    text = value.strip().replace(" ", "").replace("\u00a0", "")
    if _PLAIN.match(text):
        pass
    elif re.fullmatch(r"[+-]?\d{1,3},\d{3}", text):
        return None
    elif _GROUPED_COMMA.match(text):
        text = text.replace(",", "")
    elif _GROUPED_POINT.match(text) or _DECIMAL_COMMA.match(text):
        text = text.replace(".", "").replace(",", ".")
    else:
        return None
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def parse_date(value: object) -> date | None:
    """Only ISO 8601 dates. 03/04/2026 has two meanings and is refused."""
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value.strip()):
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        return None


def normalise_text(value: str) -> str:
    """For comparisons: lower case, and every run of white space is one space."""
    return " ".join(value.split()).casefold()


def is_blank(value: object) -> bool:
    return value is None or (isinstance(value, str) and not value.strip()) or value == []

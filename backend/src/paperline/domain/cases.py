"""Recognises the same case again: the same invoice, although it comes in another file."""

import hashlib
import json
import re
import unicodedata
from collections.abc import Mapping, Sequence
from decimal import Decimal


def normalise(value: object) -> str:
    """Only letters and digits count, and no difference between "S.r.l." and "SRL". Numbers count by
    their value.

    Two different numbers such as 1/23 and 12/3 become equal. That is on purpose: the result is a
    question to a person, and a question too many is better than an invoice that is paid twice.
    """
    number = str(value).strip()
    if re.fullmatch(r"-?[0-9]+(\.[0-9]+)?", number):
        # A model writes 1250 once and 1250.00 another time.
        return format(Decimal(number).normalize(), "f")
    # Turkish has two letters "i". The one without a dot has the capital "I" of other languages.
    text = unicodedata.normalize("NFKD", str(value)).casefold().replace("\u0131", "i")
    return "".join(character for character in text if character.isalnum())


def case_key(values: Mapping[str, object], unique_by: Sequence[str]) -> bytes | None:
    """None if one of the values is missing: then nothing can be compared."""
    parts = {}
    for name in unique_by:
        found = values.get(name)
        text = "" if found is None else normalise(found)
        if not text:
            return None
        parts[name] = text
    if not parts:
        return None
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).digest()

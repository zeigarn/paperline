import pytest

from paperline.domain.cases import case_key

KEYS = ["supplier", "number"]


def key(supplier: object, number: object) -> bytes | None:
    return case_key({"supplier": supplier, "number": number, "total": "1"}, KEYS)


@pytest.mark.parametrize(
    ("supplier", "number"),
    [
        ("AURORA CARTA SRL", "2026/0147"),
        ("Aurora  Carta S.r.l.", "2026-0147"),
        ("Aurora Carta, S.R.L", " 2026 / 0147 "),
    ],
)
def test_another_way_to_write_it_is_the_same_case(supplier: str, number: str) -> None:
    assert key(supplier, number) == key("Aurora Carta S.r.l.", "2026/0147")


@pytest.mark.parametrize(
    ("supplier", "number"), [("Aurora Carta S.r.l.", "2026/0148"), ("Boreal Ltd", "2026/0147")]
)
def test_another_number_or_supplier_is_another_case(supplier: str, number: str) -> None:
    assert key(supplier, number) != key("Aurora Carta S.r.l.", "2026/0147")


@pytest.mark.parametrize("amount", ["1250", "1250.0", "1250.00", 1250, 1250.0])
def test_the_same_amount_is_the_same_case(amount: object) -> None:
    """A model writes the zeros once and leaves them out another time."""
    assert key("Aurora", amount) == key("Aurora", "1250.00")
    assert key("Aurora", amount) != key("Aurora", "125.00")


def test_letters_of_other_languages_count() -> None:
    small, capital = "Şimşek Kağıt A.Ş.", "ŞİMŞEK KAĞIT AŞ"  # noqa: RUF001
    assert key(small, "1") == key(capital, "1")
    assert key(small, "1") != key("Çelik Kağıt A.Ş.", "1")  # noqa: RUF001


@pytest.mark.parametrize("missing", [None, "", " - "])
def test_a_missing_value_cannot_be_compared(missing: object) -> None:
    assert key("Aurora", missing) is None
    assert case_key({"supplier": "Aurora"}, []) is None


def test_the_values_are_not_mixed_up() -> None:
    assert key("ab", "c") != key("a", "bc")

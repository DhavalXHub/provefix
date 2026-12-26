import pytest
from parcelkit.weight import parse_weight


@pytest.mark.parametrize(
    ("text", "grams"),
    [("500g", 500), ("500 g", 500), ("1.5kg", 1500), ("1.5 KG", 1500), (" 2kg ", 2000), ("0.5  kg", 500)],
)
def test_with_and_without_a_space(text, grams):
    assert parse_weight(text) == grams


def test_unknown_units_are_still_refused():
    for text in ("3 lb", "3lb"):
        with pytest.raises(ValueError):
            parse_weight(text)

import pytest
from parcelkit.tracking import Status, parse_status


@pytest.mark.parametrize("text", ["Delivered ", "  delivered", "\tDELIVERED\n", "delivered"])
def test_spaces_around_the_text(text):
    assert parse_status(text) is Status.DELIVERED


def test_spaces_inside_still_count():
    assert parse_status(" In Transit ") is Status.IN_TRANSIT
    with pytest.raises(ValueError, match="unknown status"):
        parse_status("deli vered")

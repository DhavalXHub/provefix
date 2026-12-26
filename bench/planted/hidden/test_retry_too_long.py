from parcelkit.retry import retry_delays


def test_no_wait_is_longer_than_the_maximum():
    assert retry_delays(7) == [1.0, 2.0, 4.0, 8.0, 16.0, 30.0, 30.0]
    assert retry_delays(3, first=50.0) == [30.0, 30.0, 30.0]
    assert retry_delays(4, first=8.0, longest=32.0) == [8.0, 16.0, 32.0, 32.0]
    assert retry_delays(0) == []

from datetime import date, timedelta

from parcelkit.dates import add_business_days


def test_every_start_day_gives_the_same_date_as_counting_day_by_day():
    for offset in range(14):
        start = date(2026, 11, 2) + timedelta(days=offset)
        for days in range(1, 23):
            expected, left = start, days
            while left:
                expected += timedelta(days=1)
                left -= expected.weekday() < 5
            assert add_business_days(start, days) == expected, (start, days)

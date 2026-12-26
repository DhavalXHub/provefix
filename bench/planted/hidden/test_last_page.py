from parcelkit.paging import page, page_count


def test_the_count_matches_the_pages_that_hold_something():
    for total in range(35):
        for size in range(1, 12):
            items = list(range(total))
            pages = 0
            while page(items, pages + 1, size):
                pages += 1
            assert page_count(total, size) == pages, (total, size)

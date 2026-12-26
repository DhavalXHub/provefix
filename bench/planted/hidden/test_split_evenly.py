from parcelkit.money import split_evenly


def test_every_cent_is_shared_and_the_first_shares_are_larger():
    for total in range(60):
        for parts in range(1, 9):
            shares = split_evenly(total, parts)
            assert len(shares) == parts and sum(shares) == total
            assert shares == sorted(shares, reverse=True) and max(shares) - min(shares) <= 1

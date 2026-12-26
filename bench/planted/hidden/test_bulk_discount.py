from parcelkit.pricing import order_price


def test_the_discount_starts_at_ten():
    assert order_price([500] * 9) == 5490
    assert order_price([500] * 10) == 5185
    assert order_price([500] * 11) == 5704
    assert order_price([]) == 0

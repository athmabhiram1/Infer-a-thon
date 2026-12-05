from cart import cart_total


def test_empty_cart_is_zero():
    assert cart_total([]) == 0


def test_sums_price_times_qty():
    assert cart_total([{"price": 250, "qty": 2}, {"price": 100, "qty": 1}]) == 600


def test_save10_coupon():
    assert cart_total([{"price": 1000, "qty": 1}], coupon="SAVE10") == 900

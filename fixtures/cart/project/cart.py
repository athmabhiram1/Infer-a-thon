"""Tiny shopping-cart module used as the BatonGate YELLOW demo target.

Real, importable Python (not a mock). The checked-in change.diff modifies
cart_total() WITHOUT adding a test, leaving the new branch uncovered.
"""


def cart_total(items, coupon=None):
    """Return the cart total in cents.

    items: iterable of {"price": int cents, "qty": int}.
    coupon: optional code; "SAVE10" takes 10% off.
    """
    total = 0
    for item in items:
        total += item["price"] * item["qty"]
    if coupon == "SAVE10":
        total = total * 90 // 100
    return total

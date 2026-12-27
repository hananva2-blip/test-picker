import pytest
from shop.shipping import delivery_days, shipping_cost


@pytest.mark.parametrize(("total", "cost"), [(199, 20), (200, 0)])
def test_cost(total, cost):
    assert shipping_cost(total) == cost


def test_express():
    assert shipping_cost(500, express=True) == 40


def test_days():
    assert (delivery_days(True), delivery_days(False)) == (1, 5)

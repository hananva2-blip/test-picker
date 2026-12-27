import pytest
from shop.discounts import bulk_percent, discount


def test_discount():
    assert discount(200, 25) == 150


def test_biggest_discount():
    assert discount(200, 50) == 100
    with pytest.raises(ValueError):
        discount(200, 51)


def test_bulk():
    assert (bulk_percent(9), bulk_percent(10)) == (0, 10)

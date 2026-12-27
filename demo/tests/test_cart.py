import pytest


def test_add(cart):
    cart.add("phone")
    cart.add("phone", 2)
    assert cart.items == {"phone": 3}


def test_add_nothing(cart):
    with pytest.raises(ValueError):
        cart.add("phone", 0)


def test_remove(cart):
    cart.add("cable")
    cart.remove("cable")
    assert cart.items == {}


@pytest.mark.parametrize(("count", "total"), [(1, 5), (9, 45), (10, 45)])
def test_total(cart, count, total):
    cart.add("cable", count)
    assert cart.total() == total

import pytest
from shop.cart import Cart
from shop.catalog import load_prices


@pytest.fixture(scope="session")
def prices():
    return load_prices()


@pytest.fixture
def cart(prices):
    return Cart(prices)

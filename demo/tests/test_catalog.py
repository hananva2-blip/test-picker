from shop.catalog import search


def test_search(prices):
    assert search(prices, "PH") == ["phone"]


def test_search_without_results(prices):
    assert search(prices, "car") == []


def test_prices_are_positive(prices):
    assert all(price > 0 for price in prices.values())

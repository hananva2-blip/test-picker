from shop.discounts import bulk_percent, discount


class Cart:
    def __init__(self, prices):
        self.prices = prices
        self.items = {}

    def add(self, name, count=1):
        if count < 1:
            raise ValueError("Add at least one")
        self.items[name] = self.items.get(name, 0) + count

    def remove(self, name):
        del self.items[name]

    def total(self):
        total = 0
        for name, count in self.items.items():
            total += discount(self.prices[name] * count, bulk_percent(count))
        return total

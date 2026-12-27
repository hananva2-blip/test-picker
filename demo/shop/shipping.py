FREE_FROM = 200


def shipping_cost(total, express=False):
    if express:
        return 40
    return 0 if total >= FREE_FROM else 20


def delivery_days(express):
    return 1 if express else 5

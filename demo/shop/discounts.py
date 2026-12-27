MAX_PERCENT = 50


def discount(price, percent):
    if percent > MAX_PERCENT:
        raise ValueError("The discount is too big")
    return price - price * percent / 100


def bulk_percent(count):
    return 10 if count >= 10 else 0

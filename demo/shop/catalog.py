import json
from pathlib import Path


def load_prices():
    return json.loads((Path(__file__).parent / "prices.json").read_text())


def search(prices, text):
    return [name for name in prices if text.lower() in name]

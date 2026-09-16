"""Лабораторна 1: Генерація великого денормалізованого датасету продажів.

Джерело: data/lab1/order_items.csv та data/lab1/products.csv (онлайн-магазин).
Результат: data/lab1/generated/big_sales.csv (~1.2M рядків) — для реалістичного
порівняння CSV vs Parquet. Згенеровані дані ігноруються Git.
"""

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent.parent
SRC = ROOT / "data" / "lab1"
OUT = ROOT / "data" / "lab1" / "generated"
OUT.mkdir(parents=True, exist_ok=True)

REPLICATE = 60
OUT_FILE = OUT / "big_sales.csv"


def main():
    order_items = pd.read_csv(SRC / "order_items.csv")
    orders = pd.read_csv(SRC / "orders.csv", parse_dates=["order_date"])
    products = pd.read_csv(SRC / "products.csv")

    df = order_items.merge(products, on="product_id", how="left")
    df = df.merge(orders[["order_id", "order_date", "customer_id"]],
                  on="order_id", how="left")
    df = df[["order_id", "order_item_id", "order_date", "customer_id",
             "category", "product_name", "quantity", "price_at_purchase"]]

    rng = np.random.default_rng(2024)
    factors = rng.uniform(0.97, 1.04, size=REPLICATE)

    frames = []
    for i in range(REPLICATE):
        part = df.copy()
        part["price_at_purchase"] = (part["price_at_purchase"] * factors[i]).round(2)
        frames.append(part)
    big = pd.concat(frames, ignore_index=True)

    big["amount"] = (big["quantity"] * big["price_at_purchase"]).round(2)
    big["order_date"] = pd.to_datetime(big["order_date"])

    big.sort_values(["order_date", "order_id"], inplace=True)
    big.reset_index(drop=True, inplace=True)

    big.to_csv(OUT_FILE, index=False)
    size_mb = OUT_FILE.stat().st_size / (1024 ** 2)
    print(f"Створено {OUT_FILE}")
    print(f"Рядків: {len(big):,}; колонок: {len(big.columns)}; розмір: {size_mb:.2f} МБ")
    print(big.dtypes.to_string())
    print(big.head(3).to_string())
    print(big.tail(3).to_string())


if __name__ == "__main__":
    main()
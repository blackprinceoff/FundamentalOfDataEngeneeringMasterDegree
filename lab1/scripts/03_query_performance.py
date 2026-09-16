"""Лабораторна 1, Крок 3: Продуктивність простих аналітичних запитів.

Порівняння CSV (рядковий формат) vs Parquet (стовпчастий формат) на великому
датасеті (1.2M рядків). Кожен запит повторюється N разів, вимірюється медіана
загального часу «читання + обчислення».
"""

import statistics
import time
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent.parent
SRC = ROOT / "data" / "lab1"
BIG_CSV = SRC / "generated" / "big_sales.csv"
BIG_PQ = ROOT / "lab1" / "parquet" / "big_sales.parquet"
ORDERS_CSV = SRC / "orders.csv"
ORDERS_PQ = ROOT / "lab1" / "parquet" / "orders.parquet"
SCREENSHOTS = ROOT / "lab1" / "screenshots"
SCREENSHOTS.mkdir(parents=True, exist_ok=True)

N = 5


def median_runs(fn, n=N):
    fn()
    times = []
    for _ in range(n):
        t0 = time.perf_counter()
        fn()
        times.append(time.perf_counter() - t0)
    return statistics.median(times)


def q1_csv():
    df = pd.read_csv(BIG_CSV, parse_dates=["order_date"])
    mask = (df["order_date"] >= "2024-01-01") & (df["order_date"] < "2024-07-01")
    return df.loc[mask, "amount"].sum()


def q1_pq():
    df = pd.read_parquet(BIG_PQ, columns=["order_date", "amount"])
    mask = (df["order_date"] >= "2024-01-01") & (df["order_date"] < "2024-07-01")
    return df.loc[mask, "amount"].sum()


def q2_csv():
    df = pd.read_csv(BIG_CSV)
    return df.groupby("category")["amount"].sum()


def q2_pq():
    df = pd.read_parquet(BIG_PQ, columns=["category", "amount"])
    return df.groupby("category")["amount"].sum()


def q3_csv():
    payments = pd.read_csv(SRC / "payment.csv")
    orders = pd.read_csv(ORDERS_CSV)
    merged = payments.merge(orders, on="order_id", how="inner")
    return merged.groupby("payment_method")["total_price"].sum()


def q3_pq():
    payments = pd.read_parquet(ORDERS_PQ.parent / "payment.parquet",
                               columns=["order_id", "payment_method"])
    orders = pd.read_parquet(ORDERS_PQ, columns=["order_id", "total_price"])
    merged = payments.merge(orders, on="order_id", how="inner")
    return merged.groupby("payment_method")["total_price"].sum()


def main():
    queries = [
        ("Q1: фільтр за датою", q1_csv, q1_pq),
        ("Q2: GROUP BY категорія", q2_csv, q2_pq),
        ("Q3: JOIN payment×orders", q3_csv, q3_pq),
    ]

    print(f"{'Запит':<26}{'CSV, с':>10}{'Parquet, с':>12}{'Прискорення':>12}")
    print("-" * 62)
    results = []
    for name, fcs, fpq in queries:
        t_csv = median_runs(fcs)
        t_pq = median_runs(fpq)
        speedup = t_csv / t_pq
        results.append((name, t_csv, t_pq, speedup))
        print(f"{name:<26}{t_csv:>10.3f}{t_pq:>12.3f}{speedup:>11.1f}x")

    fig, ax = plt.subplots(figsize=(9, 5))
    names = [r[0] for r in results]
    labels = ["CSV", "Parquet"]
    x = range(len(names))
    width = 0.38
    for j, lbl in enumerate(labels):
        vals = [r[1 + j] * 1000 for r in results]
        bars = ax.bar([xi + (j - 0.5) * width for xi in x], vals,
                      width, label=lbl, color=["#c0392b", "#2980b9"])
        for bar, v in zip(bars, vals):
            ax.text(bar.get_x() + bar.get_width() / 2, v, f"{v:.0f}",
                    ha="center", va="bottom", fontsize=8)

    ax.set_xticks(list(x))
    ax.set_xticklabels(names, fontsize=9)
    ax.set_ylabel("Медіана часу, мс (лог. шкала)")
    ax.set_yscale("log")
    ax.set_title("CSV vs Parquet: час виконання запитів (1.2M рядків)")
    ax.legend()

    for i, (name, tc, tp, su) in enumerate(results):
        ax.text(i, max(tc, tp) * 1000 * 1.3, f"{su:.1f}×",
                ha="center", fontsize=10, fontweight="bold")

    plt.tight_layout()
    fig_path = SCREENSHOTS / "03_query_performance.png"
    fig.savefig(fig_path, dpi=150)
    print(f"\nГрафік збережено: {fig_path}")


if __name__ == "__main__":
    main()
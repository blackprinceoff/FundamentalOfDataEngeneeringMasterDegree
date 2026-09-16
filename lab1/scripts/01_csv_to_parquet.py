"""Лабораторна 1, Крок 1: Конвертація CSV у Parquet (стовпчастий формат).

Перетворюємо 5 оригінальних CSV online-shop та згенерований великий датасет
у Parquet зі стисненням snappy. Показуємо економію розміру.
"""

from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parent.parent.parent
SRC = ROOT / "data" / "lab1"
BIG_CSV = SRC / "generated" / "big_sales.csv"
PARQUET_DIR = ROOT / "lab1" / "parquet"
PARQUET_DIR.mkdir(parents=True, exist_ok=True)

SOURCE_FILES = {
    "customers": SRC / "customers.csv",
    "orders": SRC / "orders.csv",
    "order_items": SRC / "order_items.csv",
    "payment": SRC / "payment.csv",
    "products": SRC / "products.csv",
}
COMPRESSION = "snappy"


def human(n_bytes: float) -> str:
    return f"{n_bytes / 1024 ** 2:.2f} МБ"


def convert(name: str, csv_path: Path) -> tuple[int, int]:
    df = pd.read_csv(csv_path)
    table = pa.Table.from_pandas(df, preserve_index=False)
    out = PARQUET_DIR / f"{name}.parquet"
    pq.write_table(table, out, compression=COMPRESSION)
    return csv_path.stat().st_size, out.stat().st_size


def main():
    print(f"Кодек стиснення: {COMPRESSION}\n")
    print(f"{'Таблиця':<14}{'CSV, МБ':>10}{'Parquet, МБ':>13}{'Економія':>10}")
    print("-" * 50)
    total_csv = total_pq = 0
    summary = {}
    for name, path in SOURCE_FILES.items():
        csv_size, pq_size = convert(name, path)
        ratio = 1 - pq_size / csv_size
        summary[name] = (csv_size, pq_size, ratio)
        total_csv += csv_size
        total_pq += pq_size
        print(f"{name:<14}{human(csv_size):>10}{human(pq_size):>13}"
              f"{ratio * 100:>8.1f}%")

    print("-" * 50)
    print(f"{'Разом (5 CSV)':<14}{human(total_csv):>10}{human(total_pq):>13}"
          f"{(1 - total_pq / total_csv) * 100:>8.1f}%")

    print(f"\nВеликий датасет: {BIG_CSV.name}")
    df = pd.read_csv(BIG_CSV)
    table = pa.Table.from_pandas(df, preserve_index=False)
    out = PARQUET_DIR / "big_sales.parquet"
    pq.write_table(table, out, compression=COMPRESSION)
    pq_size = out.stat().st_size
    csv_size = BIG_CSV.stat().st_size
    ratio = 1 - pq_size / csv_size
    print(f"  CSV:     {human(csv_size)} ({len(df):,} рядків)")
    print(f"  Parquet: {human(pq_size)}")
    print(f"  Економія: {ratio * 100:.1f}%")

    print(f"\nФайли збережено у {PARQUET_DIR}")


if __name__ == "__main__":
    main()
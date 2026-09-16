"""Лабораторна 1, Крок 2: Порівняння алгоритмів стиснення Parquet.

Кодеки: snappy, gzip, zstd, а також варіант без стиснення (NONE).
Метрики: розмір файлу та час запису. Рядковий CSV — базова лінія.
"""

import time
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parent.parent.parent
SRC = ROOT / "data" / "lab1"
BIG_CSV = SRC / "generated" / "big_sales.csv"
PARQUET_DIR = ROOT / "lab1" / "parquet"
SCREENSHOTS = ROOT / "lab1" / "screenshots"
SCREENSHOTS.mkdir(parents=True, exist_ok=True)

CODECS = ["snappy", "gzip", "zstd", "NONE"]


def human(n_bytes: float) -> str:
    return f"{n_bytes / 1024 ** 2:.2f}"


def main():
    df = pd.read_csv(BIG_CSV, parse_dates=["order_date"])
    table = pa.Table.from_pandas(df, preserve_index=False)
    csv_size = BIG_CSV.stat().st_size / (1024 ** 2)

    rows = []
    for codec in CODECS:
        out = PARQUET_DIR / f"big_{codec if codec != 'NONE' else 'none'}.parquet"
        t0 = time.perf_counter()
        pq.write_table(table, out, compression=None if codec == "NONE" else codec)
        write_s = time.perf_counter() - t0
        size_mb = out.stat().st_size / (1024 ** 2)
        compression = f"{codec}" if codec != "NONE" else "без стиснення"
        rows.append({"Кодек": compression, "Розмір, МБ": round(size_mb, 2),
                     "Час запису, с": round(write_s, 3)})
        print(f"{compression:<16}{size_mb:>9.2f} МБ{write_s:>10.3f} с")

    cmp = pd.DataFrame(rows)
    line_csv = pd.DataFrame([{"Кодек": "CSV (без стиснення)",
                              "Розмір, МБ": round(csv_size, 2), "Час запису, с": 0.0}])
    full = pd.concat([line_csv, cmp], ignore_index=True)

    print("\nПорівняльна таблиця:")
    print(full.to_string(index=False))

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    colors = ["#95a5a6"] + ["#2980b9", "#27ae60", "#e67e22", "#c0392b"]

    ax1.bar(full["Кодек"], full["Розмір, МБ"], color=colors)
    ax1.set_title("Розмір файлу, МБ")
    ax1.set_xlabel("Формат / кодек")
    ax1.set_ylabel("МБ")
    for i, v in enumerate(full["Розмір, МБ"]):
        ax1.text(i, v, f"{v:.1f}", ha="center", va="bottom", fontsize=9)

    ax2.bar(cmp["Кодек"], cmp["Час запису, с"], color=colors[1:])
    ax2.set_title("Час запису Parquet, с")
    ax2.set_xlabel("Кодек")
    ax2.set_ylabel("сек")
    for i, v in enumerate(cmp["Час запису, с"]):
        ax2.text(i, v, f"{v:.2f}", ha="center", va="bottom", fontsize=9)

    plt.tight_layout()
    fig_path = SCREENSHOTS / "02_compression_compare.png"
    fig.savefig(fig_path, dpi=150)
    print(f"\nГрафік збережено: {fig_path}")


if __name__ == "__main__":
    main()
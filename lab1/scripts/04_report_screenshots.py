"""Лабораторна 1: збір «скріншотів» для звіту.

Запускає реальні скрипти 01–03, перехоплює їхній вивід і рендерить PNG
(tools/console_png.py) -> lab1/screenshots/.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.console_png import render, table  # noqa: E402

LAB = ROOT / "lab1"
OUT = LAB / "screenshots"
PARQUET = LAB / "parquet"


def run(script: str) -> str:
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    print(f"  запуск {script} ...")
    proc = subprocess.run(
        [sys.executable, str(LAB / "scripts" / script)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=env, cwd=ROOT,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"{script} завершився з помилкою:\n{proc.stderr}")
    return proc.stdout.strip()


def parquet_info() -> str:
    rows = []
    for path in sorted(PARQUET.glob("*.parquet")):
        meta = pq.ParquetFile(path).metadata
        codec = meta.row_group(0).column(0).compression
        rows.append((
            path.name,
            f"{meta.num_rows:,}",
            meta.num_row_groups,
            f"{path.stat().st_size / 1024 ** 2:.2f}",
            codec,
        ))
    return table(["файл", "рядків", "row groups", "МБ", "кодек"], rows)


def main():
    OUT.mkdir(parents=True, exist_ok=True)

    print("Збір скріншотів лаби 1")
    render(
        parquet_info(),
        OUT / "00_parquet_files.png",
        title="Parquet-файли: метадані (рядки, row groups, кодек)",
        command="python -c \"pyarrow.parquet.ParquetFile(...)\"",
        max_chars=100,
    )

    convert = run("01_csv_to_parquet.py")
    render(convert, OUT / "01_csv_to_parquet.png",
           title="Крок 1 — CSV → Parquet",
           command="python lab1/scripts/01_csv_to_parquet.py")

    compression = run("02_compression_compare.py")
    render(compression, OUT / "02_compression.png",
           title="Крок 2 — порівняння кодеків стиснення",
           command="python lab1/scripts/02_compression_compare.py")

    queries = run("03_query_performance.py")
    render(queries, OUT / "03_queries.png",
           title="Крок 3 — CSV vs Parquet: час запитів",
           command="python lab1/scripts/03_query_performance.py")

    print(f"\nСкріншоти збережено у {OUT.relative_to(ROOT)}:")
    for p in sorted(OUT.glob("*.png")):
        print(f"  {p.name} ({p.stat().st_size / 1024:.0f} КБ)")


if __name__ == "__main__":
    main()

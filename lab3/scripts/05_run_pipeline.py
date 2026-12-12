"""Лабораторна 3, Крок 5: наскрізний запуск конвеєра.

Послідовно виконує:
  01_data_generator.py   (за потреби / з --generate)
  02_pipeline_ingestion.py
  04_pipeline_processing.py  (валідація + обробка помилок всередині)

Приклади:
  python lab3/scripts/05_run_pipeline.py --generate
  python lab3/scripts/05_run_pipeline.py
  python lab3/scripts/05_run_pipeline.py --force
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = Path(__file__).resolve().parent
INCOMING = ROOT / "data" / "lab3" / "incoming"


def run(step: str, *args: str) -> None:
    print(f"\n{'=' * 70}\n>>> {step} {' '.join(args)}\n{'=' * 70}")
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    subprocess.run(
        [sys.executable, str(SCRIPTS / step), *args],
        check=True, cwd=ROOT, env=env,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Наскрізний запуск конвеєра лаби 3")
    parser.add_argument("--generate", action="store_true",
                        help="перегенерувати потік (очистивши старі батчі)")
    parser.add_argument("--force", action="store_true",
                        help="повторно доставити всі батчі в ingestion")
    parser.add_argument("--reset", action="store_true",
                        help="очистити raw і чекпойнт перед запуском")
    args = parser.parse_args()

    has_batches = any(INCOMING.glob("batch_*.ndjson"))
    if args.generate or not has_batches:
        run("01_data_generator.py", "--clean")

    ingest_args = []
    if args.force:
        ingest_args.append("--force")
    if args.reset:
        ingest_args.append("--reset")
    run("02_pipeline_ingestion.py", *ingest_args)
    run("04_pipeline_processing.py")

    print(f"\n{'=' * 70}\nКонвеєр завершено успішно.\n{'=' * 70}")


if __name__ == "__main__":
    main()

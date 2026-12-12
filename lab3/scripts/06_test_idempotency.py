"""Лабораторна 3, Крок 5 (тест): перевірка ідемпотентності повторного запуску.

Сценарії:
  0. початковий стан (raw + curated);
  1. повторний прогін обробки без нових даних — curated не змінюється;
  2. повторна доставка всіх батчів (ingestion --force) — raw зростає, але
     curated після дедуплікації ідентичний;
  3. втрата чекпойнту (state видалено, батчі доставлено ще раз) — curated
     знову ідентичний.

Критерій успіху: однакові кількість рядків і fingerprint curated-зони.
"""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys

import pandas as pd

from pipeline_common import (
    CURATED, METRICS, RAW, STATE, fingerprint, write_json,
)

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = Path(__file__).resolve().parent


def run(step: str, *args: str) -> None:
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    subprocess.run(
        [sys.executable, str(SCRIPTS / step), *args],
        check=True, cwd=ROOT, env=env, capture_output=True, text=True,
        encoding="utf-8", errors="replace",
    )


def raw_rows() -> int:
    return len(pd.read_parquet(RAW)) if RAW.exists() else 0


def curated_state() -> tuple[int, str]:
    if not CURATED.exists():
        return 0, "missing"
    df = pd.read_parquet(CURATED)
    return len(df), fingerprint(df)


def main() -> None:
    rows0, fp0 = curated_state()
    if rows0 == 0:
        raise SystemExit("Curated-зона порожня — спочатку запустіть 05_run_pipeline.py")

    checks = [("Початковий стан", raw_rows(), rows0, fp0, "—")]

    # 1. Повторний прогін обробки
    run("04_pipeline_processing.py")
    rows1, fp1 = curated_state()
    checks.append(("Повторний прогін обробки", raw_rows(), rows1, fp1,
                   "OK" if (rows1, fp1) == (rows0, fp0) else "FAIL"))

    # 2. Повторна доставка всіх батчів
    run("02_pipeline_ingestion.py", "--force")
    raw_after_force = raw_rows()
    run("04_pipeline_processing.py")
    rows2, fp2 = curated_state()
    checks.append((f"Повторна доставка (raw={raw_after_force})",
                   raw_after_force, rows2, fp2,
                   "OK" if (rows2, fp2) == (rows0, fp0) else "FAIL"))

    # 3. Втрата чекпойнту
    STATE.unlink(missing_ok=True)
    run("02_pipeline_ingestion.py")
    raw_after_reset = raw_rows()
    run("04_pipeline_processing.py")
    rows3, fp3 = curated_state()
    checks.append((f"Втрата чекпойнту (raw={raw_after_reset})",
                   raw_after_reset, rows3, fp3,
                   "OK" if (rows3, fp3) == (rows0, fp0) else "FAIL"))

    print(f"{'сценарій':<42}{'raw':>7}{'curated':>9}  {'fingerprint':<16}результат")
    print("-" * 92)
    for name, raw, curated, fp, verdict in checks:
        print(f"{name:<42}{raw:>7}{curated:>9}  {fp[:16]:<16}{verdict}")

    passed = all(check[4] in ("OK", "—") for check in checks)
    print("-" * 92)
    print(f"Ідемпотентність: {'PASS' if passed else 'FAIL'} — "
          f"curated-зона не змінюється при повторних запусках і дубляжі доставки")

    write_json(METRICS / "idempotency.json", {
        "checks": [
            {"scenario": name, "raw_rows": raw, "curated_rows": curated,
             "curated_fingerprint": fp, "verdict": verdict}
            for name, raw, curated, fp, verdict in checks
        ],
        "passed": passed,
    })
    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

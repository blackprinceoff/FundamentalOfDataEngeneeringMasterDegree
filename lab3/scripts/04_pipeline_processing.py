"""Лабораторна 3, Крок 4: обробка помилок та ідемпотентне завантаження.

Логіка:
  1. читає raw-зону та валідує її (03_pipeline_validation);
  2. відхилені рядки пише у rejected/rejected.parquet із кодом і деталлю;
  3. валідні дедуплікує за бізнес-ключем (sensor_id, seq, event_ts);
  4. повністю перебудовує curated-зону (партиції по даті) — тому повторний
     запуск на тих самих даних дає ідентичний результат (idempotent);
  5. зберігає метрики прогону в metrics/latest.json.
"""

from __future__ import annotations

import shutil

import pandas as pd

from pipeline_common import (
    CODECS, CURATED, METRICS, REJECTED, ensure_dirs, fingerprint, utc_now_iso,
    write_json,
)
from importlib import import_module

validation = import_module("03_pipeline_validation")

BUSINESS_COLUMNS = [
    "sensor_id", "seq", "event_ts", "temperature", "humidity", "pressure", "date",
]


def main() -> None:
    ensure_dirs()
    raw, valid_df, rejected_df, counters = validation.load_and_validate()

    duplicates = 0
    curated = pd.DataFrame(columns=BUSINESS_COLUMNS)
    if not valid_df.empty:
        before = len(valid_df)
        deduped = (
            valid_df.drop_duplicates(subset=["sensor_id", "seq", "event_ts"], keep="first")
            .sort_values(["event_ts", "sensor_id", "seq"])
            .reset_index(drop=True)
        )
        duplicates = before - len(deduped)
        curated = deduped[BUSINESS_COLUMNS]

        if CURATED.exists():
            shutil.rmtree(CURATED)
        CURATED.mkdir(parents=True, exist_ok=True)
        curated.to_parquet(CURATED, partition_cols=["date"], index=False)

    REJECTED.parent.mkdir(parents=True, exist_ok=True)
    rejected_df.to_parquet(REJECTED, index=False)

    metrics = {
        "run_at": utc_now_iso(),
        "raw_rows": int(len(raw)),
        "valid_rows": int(len(valid_df)),
        "rejected_rows": int(len(rejected_df)),
        "duplicates_removed": int(duplicates),
        "curated_rows": int(len(curated)),
        "error_counts": {code: int(counters.get(code, 0)) for code in CODECS},
        "date_range": (
            [str(curated["event_ts"].min()), str(curated["event_ts"].max())]
            if not curated.empty else None
        ),
        "sensors": int(curated["sensor_id"].nunique()) if not curated.empty else 0,
        "curated_fingerprint": fingerprint(curated[BUSINESS_COLUMNS]),
    }
    write_json(METRICS / "latest.json", metrics)

    print("=" * 64)
    print("ОБРОБКА ПОТОКУ (raw -> curated / rejected)")
    print("=" * 64)
    print(f"  raw-рядків:            {metrics['raw_rows']:>6}")
    print(f"  валідних:              {metrics['valid_rows']:>6}")
    print(f"  відхилених:            {metrics['rejected_rows']:>6}")
    print(f"  дублікатів прибрано:   {metrics['duplicates_removed']:>6}")
    print(f"  curated (унікальних):  {metrics['curated_rows']:>6}")
    print(f"  сенсорів:              {metrics['sensors']:>6}")
    if metrics["date_range"]:
        print(f"  діапазон подій:        {metrics['date_range'][0][:19]} .. "
              f"{metrics['date_range'][1][:19]}")
    print(f"  fingerprint curated:   {metrics['curated_fingerprint'][:24]}...")
    print("\n  Журнал відмов (rejected):")
    if counters:
        for code, count in counters.most_common():
            print(f"    {code:<18}{CODECS.get(code, ''):<38}{count:>6}")
    else:
        print("    (порожньо)")
    print(f"\n  curated:  {CURATED} (партиції по даті)")
    print(f"  rejected: {REJECTED}")
    print(f"  метрики:  {METRICS / 'latest.json'}")


if __name__ == "__main__":
    main()

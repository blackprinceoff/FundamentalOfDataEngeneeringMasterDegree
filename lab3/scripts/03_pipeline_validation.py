"""Лабораторна 3, Крок 3: компонент перевірки даних (валідація).

Правила (схема + фізичні обмеження):
  * усі обов'язкові поля присутні та не порожні;
  * sensor_id належить відомому переліку;
  * seq — додатне ціле;
  * event_ts парситься як ISO-8601;
  * temperature/humidity/pressure — числа в допустимих діапазонах.

Модуль також надає функції validate_records()/load_and_validate() для
scripts/04_pipeline_processing.py.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import json
import math
import numbers
from pathlib import Path

import pandas as pd

from pipeline_common import (
    CODECS, NUMERIC_RANGES, RAW, REQUIRED_FIELDS, SENSORS, ensure_dirs,
)


def is_missing(value) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    if isinstance(value, str) and not value.strip():
        return True
    return False


def is_number(value) -> bool:
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def parse_timestamp(value) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def validate_row(record: dict) -> tuple[str, str] | None:
    """Повертає (код помилки, деталі) або None, якщо рядок валідний."""
    for field in REQUIRED_FIELDS:
        if field not in record or is_missing(record[field]):
            return "MISSING_FIELD", f"відсутнє поле '{field}'"

    sensor_id = str(record["sensor_id"]).strip()
    if sensor_id not in SENSORS:
        return "UNKNOWN_SENSOR", f"sensor_id='{sensor_id}'"

    seq = record["seq"]
    if not is_number(seq) or float(seq) != int(seq) or int(seq) <= 0:
        return "INVALID_SEQ", f"seq={seq!r}"

    if parse_timestamp(record["event_ts"]) is None:
        return "BAD_TIMESTAMP", f"event_ts={record['event_ts']!r}"

    for field, (low, high) in NUMERIC_RANGES.items():
        value = record[field]
        if not is_number(value):
            return "WRONG_TYPE", f"{field}={value!r} (очікується число)"
        if not (low <= float(value) <= high):
            return "OUT_OF_RANGE", f"{field}={value} поза [{low}, {high}]"

    return None


def validate_records(records: list[dict]) -> tuple[list[dict], list[dict]]:
    valid: list[dict] = []
    rejected: list[dict] = []

    for record in records:
        error = validate_row(record)
        if error is None:
            valid.append({
                "sensor_id": str(record["sensor_id"]).strip(),
                "seq": int(record["seq"]),
                "event_ts": parse_timestamp(record["event_ts"]),
                "temperature": float(record["temperature"]),
                "humidity": float(record["humidity"]),
                "pressure": float(record["pressure"]),
                "batch_id": record.get("_batch_id"),
                "line_no": int(record.get("_line_no") or 0),
            })
        else:
            code, detail = error
            flat = {k: ("" if is_missing(v) else str(v))
                    for k, v in record.items() if not k.startswith("_")}
            rejected.append({
                **flat,
                "batch_id": record.get("_batch_id"),
                "line_no": int(record.get("_line_no") or 0),
                "error_code": code,
                "error_detail": detail,
            })

    return valid, rejected


def load_and_validate():
    """Читає raw-зону і повертає (raw_df, valid_df, rejected_df, counters)."""
    if not RAW.exists():
        raise FileNotFoundError(
            f"Немає raw-зони {RAW} — спочатку запустіть 02_pipeline_ingestion.py"
        )
    raw = pd.read_parquet(RAW)

    records: list[dict] = []
    malformed: list[dict] = []
    for row in raw.to_dict("records"):
        try:
            record = json.loads(row["payload"])
            if not isinstance(record, dict):
                raise ValueError("payload не є JSON-об'єктом")
        except (json.JSONDecodeError, TypeError, ValueError) as exc:
            malformed.append({
                "batch_id": row.get("_batch_id"),
                "line_no": int(row.get("_line_no") or 0),
                "payload": str(row.get("payload"))[:200],
                "error_code": "MALFORMED_JSON",
                "error_detail": str(exc),
            })
            continue
        record["_batch_id"] = row.get("_batch_id")
        record["_line_no"] = row.get("_line_no")
        records.append(record)

    valid_records, rejected_records = validate_records(records)
    rejected_records = malformed + rejected_records

    valid_df = pd.DataFrame(valid_records)
    if not valid_df.empty:
        valid_df["event_ts"] = pd.to_datetime(valid_df["event_ts"], utc=True)
        valid_df["date"] = valid_df["event_ts"].dt.strftime("%Y-%m-%d")

    rejected_df = pd.DataFrame(rejected_records)
    counters = Counter(rejected_df["error_code"]) if not rejected_df.empty else Counter()
    return raw, valid_df, rejected_df, counters


def main() -> None:
    ensure_dirs()
    raw, valid_df, rejected_df, counters = load_and_validate()

    print(f"Перевірено рядків: {len(raw)}")
    print(f"Валідних:          {len(valid_df)}")
    print(f"Відхилених:        {len(rejected_df)}")
    print(f"\n{'код помилки':<18}{'опис':<38}{'рядків':>7}")
    print("-" * 66)
    for code, count in counters.most_common():
        print(f"{code:<18}{CODECS.get(code, ''):<38}{count:>7}")
    if not rejected_df.empty:
        print("\nПриклади відхилених рядків:")
        for _, row in rejected_df.head(5).iterrows():
            print(f"  {row['batch_id']}:{row['line_no']}  "
                  f"{row['error_code']:<15} {row['error_detail']}")


if __name__ == "__main__":
    main()

"""Спільні шляхи, константи та утиліти конвеєра лаби 3."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
LAB = ROOT / "lab3"
DATA = ROOT / "data" / "lab3"

INCOMING = DATA / "incoming"
RAW = DATA / "raw" / "events.parquet"
CURATED = DATA / "curated"
REJECTED = DATA / "rejected" / "rejected.parquet"
STATE = DATA / "state" / "ingested.json"
METRICS = DATA / "metrics"
SCREENSHOTS = LAB / "screenshots"

SENSORS = [f"S{i:03d}" for i in range(1, 41)]
REQUIRED_FIELDS = ["sensor_id", "seq", "event_ts", "temperature", "humidity", "pressure"]
NUMERIC_RANGES = {
    "temperature": (-40.0, 85.0),
    "humidity": (0.0, 100.0),
    "pressure": (900.0, 1100.0),
}
CODECS = {
    "MISSING_FIELD": "відсутнє обов'язкове поле",
    "UNKNOWN_SENSOR": "невідомий/битий sensor_id",
    "INVALID_SEQ": "некоректний seq",
    "BAD_TIMESTAMP": "непарсабельний event_ts",
    "WRONG_TYPE": "нечислове значення вимірювання",
    "OUT_OF_RANGE": "значення поза фізичним діапазоном",
    "DUPLICATE": "дублікат бізнес-ключа",
    "MALFORMED_JSON": "невалідний JSON у рядку потоку",
}


def ensure_dirs() -> None:
    for path in (INCOMING, RAW.parent, CURATED, REJECTED.parent, STATE.parent, METRICS):
        path.mkdir(parents=True, exist_ok=True)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def read_json(path: Path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fingerprint(df: pd.DataFrame) -> str:
    """Детермінований відбиток набору даних (для перевірки ідемпотентності)."""
    if df.empty:
        return "empty"
    ordered = df.sort_values(list(df.columns)).reset_index(drop=True)
    return hashlib.sha256(
        pd.util.hash_pandas_object(ordered, index=False).values.tobytes()
    ).hexdigest()


def hl(value) -> str:
    """Коротке текстове подання значення для журналу відмов."""
    if value is None:
        return "NULL"
    text = str(value)
    return text if len(text) <= 60 else text[:57] + "..."

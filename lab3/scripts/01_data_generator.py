"""Лабораторна 3, Крок 1: генератор ненадійного потоку даних сенсорів.

Кожен батч — NDJSON-файл у data/lab3/incoming/. Навмисно вносяться дефекти:
  * пропущені обов'язкові поля;
  * нечислові значення (рядки замість чисел);
  * значення поза фізичним діапазоном;
  * непрасable timestamps;
  * невідомі sensor_id та некоректні seq;
  * точні дублікати (в межах батчу та повторна доставка з попереднього).
"""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import json
import random
import shutil

from pipeline_common import (
    INCOMING, SENSORS, ensure_dirs, write_json,
)


def make_profiles(rnd: random.Random) -> dict[str, dict[str, float]]:
    return {
        sensor: {
            "temperature": rnd.uniform(18.0, 26.0),
            "humidity": rnd.uniform(35.0, 65.0),
            "pressure": rnd.uniform(990.0, 1030.0),
        }
        for sensor in SENSORS
    }


def corrupt(event: dict, rnd: random.Random, stats: Counter) -> None:
    """Вносить рівно один дефект у подію (in-place)."""
    roll = rnd.random()
    numeric_field = rnd.choice(["temperature", "humidity", "pressure"])
    if roll < 0.040:
        event.pop(rnd.choice(list(event.keys())))
        stats["missing_field"] += 1
    elif roll < 0.070:
        event[numeric_field] = rnd.choice(["n/a", "NaN", "error"])
        stats["wrong_type"] += 1
    elif roll < 0.100:
        event[numeric_field] = rnd.choice([-999.0, 5000.0, 150.0, -73.0])
        stats["out_of_range"] += 1
    elif roll < 0.125:
        event["event_ts"] = rnd.choice(["not-a-timestamp", "2026-13-45T99:99:99", ""])
        stats["bad_timestamp"] += 1
    elif roll < 0.140:
        event["sensor_id"] = rnd.choice(["S999", "sensor-x", ""])
        stats["unknown_sensor"] += 1
    elif roll < 0.155:
        event["seq"] = rnd.choice([0, -1, -7, "x"])
        stats["invalid_seq"] += 1


def main() -> None:
    parser = argparse.ArgumentParser(description="Генератор ненадійного потоку сенсорів")
    parser.add_argument("--batches", type=int, default=12)
    parser.add_argument("--rows", type=int, default=400)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--clean", action="store_true",
                        help="видалити попередні батчі перед генерацією")
    args = parser.parse_args()

    ensure_dirs()
    if args.clean:
        for path in INCOMING.glob("batch_*.ndjson"):
            path.unlink()

    rnd = random.Random(args.seed)
    profiles = make_profiles(rnd)
    seq = {sensor: 0 for sensor in SENSORS}
    stats: Counter = Counter()
    now = datetime.now(timezone.utc).replace(microsecond=0)

    previous_events: list[dict] = []
    manifest = []
    total_rows = 0

    for batch_no in range(1, args.batches + 1):
        events: list[dict] = []
        for i in range(args.rows):
            sensor = rnd.choice(SENSORS)
            seq[sensor] += 1
            base = profiles[sensor]
            ts = now - timedelta(minutes=(args.batches - batch_no) * args.rows
                                 + (args.rows - i))
            events.append({
                "sensor_id": sensor,
                "seq": seq[sensor],
                "event_ts": ts.isoformat().replace("+00:00", "Z"),
                "temperature": round(base["temperature"] + rnd.gauss(0, 0.8), 2),
                "humidity": round(base["humidity"] + rnd.gauss(0, 1.5), 2),
                "pressure": round(base["pressure"] + rnd.gauss(0, 1.2), 2),
            })

        # дефекти — лише в «оригінальних» подіях
        for event in events:
            if rnd.random() < 0.16:
                corrupt(event, rnd, stats)

        # точні дублікати в межах батчу
        within = int(args.rows * 0.02)
        for _ in range(within):
            events.append(dict(rnd.choice(events)))
            stats["duplicate_within_batch"] += 1

        # повторна доставка подій з попереднього батчу
        cross = int(args.rows * 0.02)
        if previous_events:
            for _ in range(cross):
                events.append(dict(rnd.choice(previous_events)))
                stats["duplicate_cross_batch"] += 1

        rnd.shuffle(events)
        path = INCOMING / f"batch_{batch_no:04d}.ndjson"
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            for event in events:
                f.write(json.dumps(event, ensure_ascii=False) + "\n")

        previous_events = events
        total_rows += len(events)
        manifest.append({"file": path.name, "rows": len(events)})

    write_json(INCOMING / "manifest.json", {
        "generated_at": now.isoformat(),
        "batches": args.batches,
        "rows_per_batch": args.rows,
        "total_rows": total_rows,
        "defects": dict(stats),
        "files": manifest,
    })

    print(f"Згенеровано {args.batches} батчів, {total_rows} подій -> {INCOMING}")
    print("\nВнесені дефекти:")
    for name, count in sorted(stats.items()):
        print(f"  {name:<28}{count:>6}")
    print(f"\nТочних дублікатів разом: "
          f"{stats['duplicate_within_batch'] + stats['duplicate_cross_batch']}")


if __name__ == "__main__":
    main()

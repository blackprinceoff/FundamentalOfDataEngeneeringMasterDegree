"""Лабораторна 4, Крок 1: генерація синтетичного логу сеансів.

Схема (як у методичці): user_id STRING, session_id STRING,
event_timestamp LONG (мілісекунди UTC).

Два набори:
  * data/lab4/events/       — звичайний розподіл користувачів;
  * data/lab4/events_skew/  — один користувач володіє ~90% сеансів
                              (для аналізу data skew).

Дані пишуться кількома Parquet-файлами (part-*.parquet), щоб імітувати
розподілене джерело; генерація локальна (pandas/numpy), Spark лише читає.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "lab4"

WINDOW_MS = 30 * 24 * 3600 * 1000        # 30 днів
HOT_USER = "user_00000"


def generate(
    out_dir: Path,
    *,
    sessions: int,
    users: int,
    parts: int = 4,
    skew_share: float = 0.0,
    seed: int = 42,
) -> dict:
    """Генерує сеанси й події; повертає маніфест із фактичними метриками."""
    rnd = np.random.default_rng(seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("part-*.parquet"):
        old.unlink()

    base_ms = 1_760_000_000_000            # довільна фіксована точка відліку
    user_ids = [f"user_{i:05d}" for i in range(users)]
    per_part = [sessions // parts] * parts
    for i in range(sessions % parts):
        per_part[i] += 1

    total_events = 0
    session_meta = []
    for part, n_sessions in enumerate(per_part):
        if n_sessions == 0:
            continue
        hot_count = int(round(n_sessions * skew_share))
        sess_users = rnd.choice(user_ids, size=n_sessions - hot_count, replace=True)
        if hot_count:
            sess_users = np.concatenate([np.array([HOT_USER] * hot_count), sess_users])

        sess_ids = np.array([f"s{part:02d}_{i:07d}" for i in range(n_sessions)])
        starts = base_ms + rnd.integers(0, WINDOW_MS, size=n_sessions)
        durations = rnd.integers(60_000, 3_600_000, size=n_sessions)
        event_counts = rnd.integers(5, 50, size=n_sessions)

        ts_chunks = []
        for i in range(n_sessions):
            offsets = np.sort(rnd.integers(0, durations[i], size=event_counts[i]))
            ts_chunks.append(starts[i] + offsets)
        timestamps = np.concatenate(ts_chunks)
        session_col = np.repeat(sess_ids, event_counts)
        user_col = np.repeat(sess_users, event_counts)

        frame = pd.DataFrame({
            "user_id": user_col,
            "session_id": session_col,
            "event_timestamp": timestamps.astype("int64"),
        }).sort_values(["session_id", "event_timestamp"], ignore_index=True)

        path = out_dir / f"part-{part:04d}.parquet"
        frame.to_parquet(path, index=False, compression="snappy")
        total_events += len(frame)
        session_meta.append({
            "part": path.name,
            "events": int(len(frame)),
            "sessions": int(n_sessions),
        })

    manifest = {
        "path": str(out_dir.relative_to(ROOT)),
        "sessions": int(sessions),
        "users": int(users),
        "events": int(total_events),
        "avg_events_per_session": round(total_events / sessions, 2),
        "skew_share": float(skew_share),
        "hot_user": HOT_USER if skew_share else None,
        "parts": session_meta,
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Генератор логу сеансів")
    parser.add_argument("--sessions", type=int, default=120_000)
    parser.add_argument("--users", type=int, default=50_000)
    parser.add_argument("--skew-sessions", type=int, default=200_000)
    parser.add_argument("--parts", type=int, default=4)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    normal = generate(DATA / "events", sessions=args.sessions,
                      users=args.users, parts=args.parts, seed=args.seed)
    print("Звичайний набір:")
    print(f"  {normal['events']:,} подій, {normal['sessions']:,} сеансів, "
          f"{normal['users']:,} користувачів -> {normal['path']}")

    skew = generate(DATA / "events_skew", sessions=args.skew_sessions,
                    users=args.users, parts=args.parts, skew_share=0.9,
                    seed=args.seed + 1)
    print("\nНабір із перекосом (90% сеансів — один користувач):")
    print(f"  {skew['events']:,} подій, {skew['sessions']:,} сеансів -> {skew['path']}")
    print(f"\nЧастини: {[p['part'] for p in normal['parts']]}")


if __name__ == "__main__":
    main()

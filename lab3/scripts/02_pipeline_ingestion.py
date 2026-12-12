"""Лабораторна 3, Крок 2: компонент отримання потоку (ingestion).

Читає нові NDJSON-батчі з data/lab3/incoming/, додає службові поля
(_batch_id, _line_no, _ingested_at) і пише їх у raw-зону
(data/lab3/raw/events.parquet). Чекпойнт (state/ingested.json) зберігає
sha256 оброблених файлів, тому повторний запуск не переобробляє їх.

Прапорці:
  --force  ігнорувати чекпойнт (імітація повторної доставки батчів);
  --reset  очистити raw-зону та чекпойнт.
"""

from __future__ import annotations

import argparse

import pandas as pd

from pipeline_common import (
    INCOMING, RAW, STATE, ensure_dirs, read_json, sha256_file, utc_now_iso, write_json,
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingestion: incoming -> raw")
    parser.add_argument("--force", action="store_true",
                        help="переобробити всі батчі, ігноруючи чекпойнт")
    parser.add_argument("--reset", action="store_true",
                        help="очистити raw і чекпойнт перед запуском")
    args = parser.parse_args()

    ensure_dirs()
    state = read_json(STATE, {"files": {}, "runs": 0})
    if args.reset:
        RAW.unlink(missing_ok=True)
        state = {"files": {}, "runs": 0}
        print("Стан ingestion скинуто (raw + чекпойнт)")

    files = sorted(INCOMING.glob("batch_*.ndjson"))
    if not files:
        print("Немає вхідних батчів — спочатку запустіть 01_data_generator.py")
        return

    new_rows: list[dict] = []
    summary: list[tuple[str, str, str]] = []
    skipped = 0

    for path in files:
        digest = sha256_file(path)
        known = state["files"].get(path.name, {}).get("sha256")
        if known == digest and not args.force:
            skipped += 1
            summary.append((path.name, "—", "skip (sha256 збігається)"))
            continue

        batch_rows: list[dict] = []
        for line_no, line in enumerate(
            path.read_text(encoding="utf-8").splitlines(), start=1
        ):
            if not line.strip():
                continue
            # raw-зона зберігає оригінальний JSON-рядок без змін: типи не
            # «злипаються» (як було б у typed-таблиці зі змішаними колонками),
            # а валідація далі працює з точно тим, що прийшло зі стріму.
            batch_rows.append({
                "_batch_id": path.name,
                "_line_no": line_no,
                "_ingested_at": utc_now_iso(),
                "payload": line.strip(),
            })

        new_rows.extend(batch_rows)
        state["files"][path.name] = {
            "sha256": digest,
            "rows": len(batch_rows),
            "processed_at": utc_now_iso(),
        }
        status = "forced re-ingest" if known else "new"
        summary.append((path.name, str(len(batch_rows)), status))

    if new_rows:
        fresh = pd.DataFrame(new_rows)
        if RAW.exists():
            previous = pd.read_parquet(RAW)
            combined = pd.concat([previous, fresh], ignore_index=True)
        else:
            combined = fresh
        combined.to_parquet(RAW, index=False)

    state["runs"] = int(state.get("runs", 0)) + 1
    write_json(STATE, state)

    print(f"{'батч':<22}{'рядків':>8}  статус")
    print("-" * 62)
    for name, rows, status in summary:
        print(f"{name:<22}{rows:>8}  {status}")

    raw_rows = len(pd.read_parquet(RAW)) if RAW.exists() else 0
    print("-" * 62)
    print(f"Нових/повторно доставлених рядків: {len(new_rows)}; "
          f"пропущено батчів: {skipped}")
    print(f"Raw-зона: {raw_rows} рядків -> {RAW}")
    print(f"Запусків ingestion: {state['runs']}")


if __name__ == "__main__":
    main()

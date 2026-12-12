"""Лабораторна 3, Крок 6: матеріали для звіту.

  * виконує наскрізний прогін конвеєра і тест ідемпотентності;
  * рендерить реальний вивід у PNG (screenshots/);
  * будує графіки: воронка обробки та розподіл помилок.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.console_png import render  # noqa: E402

from pipeline_common import (  # noqa: E402
    CODECS, INCOMING, METRICS, REJECTED, SCREENSHOTS, ensure_dirs,
)

SCRIPTS = Path(__file__).resolve().parent


def run(script: str, *args: str) -> str:
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    print(f"  запуск {script} {' '.join(args)} ...")
    proc = subprocess.run(
        [sys.executable, str(SCRIPTS / script), *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=env, cwd=ROOT,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"{script} failed:\n{proc.stdout}\n{proc.stderr}")
    return proc.stdout.strip()


def stream_sample() -> str:
    path = sorted(INCOMING.glob("batch_*.ndjson"))[0]
    lines = path.read_text(encoding="utf-8").splitlines()[:3]
    events = [json.loads(line) for line in lines]
    return (
        f"Джерело: {path.relative_to(ROOT)} (перші 3 події)\n"
        f"Формат: NDJSON, по одному JSON-об'єкту на рядок; дефекти внесені "
        f"генератором навмисно.\n\n"
        + "\n\n".join(json.dumps(e, ensure_ascii=False, indent=2) for e in events)
    )


def rejected_log() -> str:
    df = pd.read_parquet(REJECTED)
    cols = ["batch_id", "line_no", "sensor_id", "event_ts", "error_code", "error_detail"]
    cols = [c for c in cols if c in df.columns]
    lines = ["Журнал відмов (rejected/rejected.parquet)", ""]
    header = f"{'батч':<18}{'рядок':>6}  {'код':<16}{'деталі'}"
    lines.append(header)
    lines.append("-" * min(len(header) + 30, 150))
    for _, row in df[cols].head(18).iterrows():
        lines.append(
            f"{str(row['batch_id']):<18}{int(row['line_no']):>6}  "
            f"{str(row['error_code']):<16}{str(row['error_detail'])[:70]}"
        )
    lines.append("")
    lines.append(f"Усього відхилених: {len(df)}")
    lines.append("Розподіл за кодами:")
    for code, count in df["error_code"].value_counts().items():
        lines.append(f"  {code:<18}{CODECS.get(code, ''):<42}{count:>6}")
    return "\n".join(lines)


def charts(metrics: dict) -> None:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5.2))

    labels = ["raw\n(отримано)", "валідні", "відхилені", "curated\n(унікальні)"]
    values = [metrics["raw_rows"], metrics["valid_rows"],
              metrics["rejected_rows"], metrics["curated_rows"]]
    colors = ["#34495e", "#27ae60", "#c0392b", "#2980b9"]
    bars = ax1.bar(labels, values, color=colors)
    ax1.bar_label(bars, fmt="%d", fontsize=9)
    ax1.set_title("Воронка обробки потоку")
    ax1.set_ylabel("рядків")
    ax1.grid(axis="y", linestyle="--", alpha=0.35)
    ax1.text(0.99, 0.97,
             f"дублікатів прибрано: {metrics['duplicates_removed']}",
             transform=ax1.transAxes, ha="right", va="top", fontsize=9,
             bbox=dict(boxstyle="round", facecolor="#fdf2e9", edgecolor="#e67e22"))

    errors = {k: v for k, v in metrics["error_counts"].items() if v}
    if errors:
        codes = list(errors.keys())
        counts = [errors[c] for c in codes]
        y = range(len(codes))
        ax2.barh(list(y), counts, color="#c0392b")
        ax2.set_yticks(list(y))
        ax2.set_yticklabels([f"{c} — {CODECS.get(c, '')}" for c in codes], fontsize=8)
        ax2.invert_yaxis()
        ax2.set_xlabel("рядків")
        ax2.set_title("Розподіл помилок валідації")
        for yi, count in zip(y, counts):
            ax2.text(count, yi, f" {count}", va="center", fontsize=8)
        ax2.grid(axis="x", linestyle="--", alpha=0.35)

    plt.tight_layout()
    out = SCREENSHOTS / "03_validation_chart.png"
    fig.savefig(out, dpi=150)
    plt.close(fig)
    print(f"  графік: {out.relative_to(ROOT)}")


def main() -> None:
    ensure_dirs()
    SCREENSHOTS.mkdir(parents=True, exist_ok=True)

    render(stream_sample(), SCREENSHOTS / "00_stream_sample.png",
           title="Вхідний потік — NDJSON-батч із дефектами",
           command="head -n 3 data/lab3/incoming/batch_0001.ndjson",
           max_chars=110)

    pipeline_out = run("05_run_pipeline.py", "--generate", "--reset")
    render(pipeline_out, SCREENSHOTS / "01_pipeline_run.png",
           title="Наскрізний прогін конвеєра (05_run_pipeline.py)",
           command="python lab3/scripts/05_run_pipeline.py --generate --reset",
           max_chars=110)

    metrics = json.loads((METRICS / "latest.json").read_text(encoding="utf-8"))
    (METRICS / "clean_run.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    render(rejected_log(), SCREENSHOTS / "02_rejected_log.png",
           title="Журнал відмов (rejected rows)",
           command="SELECT * FROM rejected/rejected.parquet LIMIT 18",
           max_chars=115)

    charts(metrics)

    idempotency_out = run("06_test_idempotency.py")
    render(idempotency_out, SCREENSHOTS / "04_idempotency.png",
           title="Тест ідемпотентності (06_test_idempotency.py)",
           command="python lab3/scripts/06_test_idempotency.py",
           max_chars=110)

    # Після тесту дубляжу повертаємо чистий стан (raw = батчі без повторів)
    run("02_pipeline_ingestion.py", "--reset")
    run("04_pipeline_processing.py")

    print("\nМатеріали звіту:")
    for path in sorted(SCREENSHOTS.glob("*.png")):
        print(f"  {path.name} ({path.stat().st_size / 1024:.0f} КБ)")
    print(f"  metrics/latest.json: raw={metrics['raw_rows']}, "
          f"curated={metrics['curated_rows']}, rejected={metrics['rejected_rows']}")


if __name__ == "__main__":
    main()

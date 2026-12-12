"""Лабораторна 4, Крок 3: матеріали для звіту.

Читає data/lab4/metrics/analysis.json і будує:
  screenshots/01_data_profile.png   — профіль наборів і частка «гарячого» користувача
  screenshots/02_strategies.png     — час, байти перетасування, кількість задач
  screenshots/03_amdahl.png         — виміряне прискорення та криві Амдала
  screenshots/04_skew.png           — асиметрія задач і ефект пом'якшення
  screenshots/00_data_profile.png   — консольний профіль даних
  screenshots/05_console_metrics.png— консольні таблиці стратегій та Амдала
  screenshots/06_skew_tasks.png     — консольна таблиця skew-експерименту
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.console_png import render, table  # noqa: E402

LAB = ROOT / "lab4"
METRICS = ROOT / "data" / "lab4" / "metrics" / "analysis.json"
OUT = LAB / "screenshots"


def mb(value: float) -> float:
    return value / 1024 ** 2


def load() -> dict:
    return json.loads(METRICS.read_text(encoding="utf-8"))


def chart_profile(data: dict) -> None:
    normal = data["profiles"]["normal"]
    skew = data["profiles"]["skew"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.8))
    labels = ["звичайний", "перекос (90%)"]
    events = [normal["events"], skew["events"]]
    sessions = [normal["sessions"], skew["sessions"]]

    x = np.arange(2)
    width = 0.36
    b1 = ax1.bar(x - width / 2, events, width, label="події", color="#4C72B0")
    b2 = ax1.bar(x + width / 2, sessions, width, label="сеанси", color="#DD8452")
    ax1.set_yscale("log")
    ax1.bar_label(b1, fmt="%.0f", fontsize=8, padding=2)
    ax1.bar_label(b2, fmt="%.0f", fontsize=8, padding=2)
    ax1.set_xticks(x, labels)
    ax1.set_title("Обсяг наборів (лог. шкала)")
    ax1.set_ylabel("кількість")
    ax1.legend()
    ax1.grid(axis="y", linestyle="--", alpha=0.35)

    shares = [normal["top_user_share"] * 100, skew["top_user_share"] * 100]
    bars = ax2.bar(labels, shares, color=["#55A868", "#C44E52"], width=0.55)
    ax2.bar_label(bars, fmt="%.2f%%", fontsize=9)
    ax2.set_ylim(0, 105)
    ax2.set_title("Частка сеансів найактивнішого user_id")
    ax2.set_ylabel("% сеансів")
    ax2.grid(axis="y", linestyle="--", alpha=0.35)
    ax2.text(
        0.02, 0.95,
        f"користувачів: {normal['users']:,} / {skew['users']:,}\n"
        f"подій на сеанс: {normal['events_per_session']} / "
        f"{skew['events_per_session']}",
        transform=ax2.transAxes, va="top", fontsize=8,
        bbox=dict(boxstyle="round", facecolor="#f7f7f7", edgecolor="#cccccc"),
    )

    fig.suptitle("Лабораторна 4 — профіль синтетичного логу сеансів", fontweight="bold")
    fig.tight_layout()
    fig.savefig(OUT / "01_data_profile.png", dpi=150)
    plt.close(fig)


def chart_strategies(data: dict) -> None:
    strategies = data["strategies"]
    keys = ["baseline", "high_shuffle", "low_shuffle"]
    names = ["Baseline\n(200 розділів)", "A: високе\nперетасування", "B: низьке\nперетасування"]
    colors = ["#4C72B0", "#C44E52", "#55A868"]
    seconds = [strategies[key]["seconds_median"] for key in keys]
    shuffle = [mb(strategies[key]["shuffle_write_bytes"]) for key in keys]
    tasks = [strategies[key]["tasks"] for key in keys]

    fig, axes = plt.subplots(1, 3, figsize=(15, 4.6))
    panels = [
        (axes[0], seconds, "Час виконання, с", "сек", "{:.2f}"),
        (axes[1], shuffle, "Записано в shuffle, МБ", "МБ", "{:.1f}"),
        (axes[2], tasks, "Кількість задач", "задач", "{:.0f}"),
    ]
    for ax, values, title, ylabel, fmt in panels:
        bars = ax.bar(names, values, color=colors)
        ax.bar_label(bars, fmt=fmt, fontsize=9)
        ax.set_title(title)
        ax.set_ylabel(ylabel)
        ax.grid(axis="y", linestyle="--", alpha=0.35)
        if max(values) / max(min(values), 1) > 20:
            ax.set_yscale("log")

    fig.suptitle(
        "Порівняння стратегій розподілу (3.24 млн подій, 120 тис. сеансів, local[4])",
        fontweight="bold",
    )
    fig.tight_layout()
    fig.savefig(OUT / "02_strategies.png", dpi=150)
    plt.close(fig)


def chart_amdahl(data: dict) -> None:
    amdahl = data["amdahl"]
    fig, ax = plt.subplots(figsize=(9, 5.4))
    grid = np.linspace(1, 8, 200)

    styles = {
        "baseline": ("#4C72B0", "Baseline (типові налаштування)"),
        "low_shuffle": ("#55A868", "Стратегія B (низьке перетасування)"),
    }
    for key, (color, label) in styles.items():
        model = amdahl[key]
        points = model["points"]
        n = [p["parallelism"] for p in points]
        s = [p["speedup"] for p in points]
        ax.scatter(n, s, s=55, color=color, zorder=5, label=f"{label} — виміри")
        s_frac = model["serial_fraction"]
        curve = 1.0 / (s_frac + (1.0 - s_frac) / grid)
        ax.plot(grid, curve, color=color, linewidth=1.8,
                label=f"{label} — Амдал (s={s_frac:.3f})")
        ax.annotate(
            f"max ≈ {model['max_speedup']:.2f}×",
            xy=(8, 1.0 / (s_frac + (1.0 - s_frac) / 8)),
            xytext=(-4, 10), textcoords="offset points",
            color=color, fontsize=8, ha="right",
        )

    ax.plot(grid, grid, "k--", linewidth=1, alpha=0.5, label="ідеальне масштабування")
    ax.set_xlabel("Кількість ядер (local[N])")
    ax.set_ylabel("Прискорення, ×")
    ax.set_title("Закон Амдала: виміряне та модельне прискорення")
    ax.set_xticks([1, 2, 4, 8])
    ax.set_ylim(0.9, 8.4)
    ax.grid(linestyle="--", alpha=0.35)
    ax.legend(fontsize=8, loc="upper left")
    fig.tight_layout()
    fig.savefig(OUT / "03_amdahl.png", dpi=150)
    plt.close(fig)


def chart_skew(data: dict) -> None:
    skew = data["skew"]
    keys = ["naive", "salted", "session_key"]
    names = ["за user_id\n(наївно)", "user_id + salt\n(32 бакети)", "за session_id\n(унікальний)"]
    colors = ["#C44E52", "#DD8452", "#55A868"]

    max_ms = [skew[key]["reduce_stage"]["task_stats"]["max_ms"] for key in keys]
    med_ms = [skew[key]["reduce_stage"]["task_stats"]["median_ms"] for key in keys]
    ratio = [skew[key]["reduce_stage"]["records_stats"]["max_over_median"] for key in keys]
    share = [skew[key]["reduce_stage"]["records_stats"]["max_share"] * 100 for key in keys]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 4.8))
    x = np.arange(3)
    width = 0.36
    b1 = ax1.bar(x - width / 2, med_ms, width, label="медіана", color="#9ecae1")
    b2 = ax1.bar(x + width / 2, max_ms, width, label="максимум", color=colors)
    ax1.bar_label(b1, fmt="%.0f", fontsize=8, padding=2)
    ax1.bar_label(b2, fmt="%.0f", fontsize=8, padding=2)
    ax1.set_xticks(x, names, fontsize=8)
    ax1.set_ylabel("тривалість задачі, мс")
    ax1.set_title("Тривалість задач reduce-стадії")
    ax1.legend()
    ax1.grid(axis="y", linestyle="--", alpha=0.35)

    bars = ax2.bar(names, ratio, color=colors)
    ax2.bar_label(bars, fmt="×%.1f", fontsize=9)
    ax2.set_yscale("log")
    ax2.set_ylabel("max / медіана (разів)")
    ax2.set_title("Нерівномірність розподілу записів")
    ax2.grid(axis="y", linestyle="--", alpha=0.35)
    for i, value in enumerate(share):
        ax2.text(i, ratio[i] * 1.25, f"{value:.1f}% у найбільшій задачі",
                 ha="center", fontsize=7.5, color="#444444")

    fig.suptitle("Data skew: виявлення та пом'якшення (5.4 млн подій, 90% сеансів — 1 user)",
                 fontweight="bold")
    fig.tight_layout()
    fig.savefig(OUT / "04_skew.png", dpi=150)
    plt.close(fig)


def console_profile(data: dict) -> None:
    lines = ["Spark 4.0.1, master local[4], AQE disabled\n"]
    rows = []
    for key in ("normal", "skew"):
        profile = data["profiles"][key]
        rows.append((
            profile["label"],
            f"{profile['events']:,}",
            f"{profile['sessions']:,}",
            f"{profile['users']:,}",
            f"{profile['top_user_share'] * 100:.2f}%",
            f"{profile['bytes'] / 1024 ** 2:.1f} МБ",
        ))
    lines.append(table(
        ["набір", "подій", "сеансів", "user_id", "частка top", "розмір"],
        rows,
    ))
    lines.append("\nСхема: user_id STRING, session_id STRING, event_timestamp LONG (мс)")
    lines.append("Середня тривалість сеансу (нормальний набір): "
                 f"{data['profiles']['normal']['duration_ms']['avg'] / 1000:.1f} с")
    render(
        "\n".join(lines), OUT / "00_data_profile.png",
        title="PySpark — профіль даних (read.parquet + count/distinct/agg)",
        command="python lab4/scripts/02_run_analysis.py",
        max_chars=105,
    )


def console_metrics(data: dict) -> None:
    strategies = data["strategies"]
    rows = []
    for key, label in (("baseline", "Baseline"), ("high_shuffle", "A: repartition(200)"),
                       ("low_shuffle", "B: hash(4 ядра)")):
        item = strategies[key]
        rows.append((
            label,
            f"{item['seconds_median']:.2f}",
            f"{mb(item['shuffle_write_bytes']):.1f}",
            f"{item['shuffle_write_records']:,}",
            f"{item['tasks']}",
            f"{strategies['baseline']['seconds_median'] / item['seconds_median']:.2f}×",
        ))
    body = ["Стратегії (медіана 3 прогонів, джерело закешоване):\n",
            table(["стратегія", "час, с", "shuffle, МБ", "записів", "задач", "прискорення"],
                  rows)]

    amdahl_rows = []
    for key, label in (("baseline", "Baseline"), ("low_shuffle", "Стратегія B")):
        model = data["amdahl"][key]
        for point in model["points"]:
            amdahl_rows.append((
                label, point["parallelism"], f"{point['seconds']:.2f}",
                f"{point['speedup']:.2f}×", f"{point['amdahl_speedup']:.2f}×",
            ))
    body.append("\nЗакон Амдала (S(N) = 1 / (s + (1-s)/N), підбір s за вимірами):\n")
    body.append(table(["алгоритм", "N", "час, с", "вимір", "модель"], amdahl_rows))
    for key, label in (("baseline", "Baseline"), ("low_shuffle", "Стратегія B")):
        model = data["amdahl"][key]
        body.append(
            f"  {label}: s = {model['serial_fraction']:.3f}, "
            f"1-s = {model['parallel_fraction']:.3f}, "
            f"максимальне прискорення ≈ {model['max_speedup']:.2f}×, "
            f"RMSE = {model['rmse']:.3f}"
        )

    render("\n".join(body), OUT / "05_console_metrics.png",
           title="Spark — стратегії перетасування та масштабування",
           command="python lab4/scripts/02_run_analysis.py",
           max_chars=105)


def console_skew(data: dict) -> None:
    rows = []
    for key, label in (("naive", "user_id (наївно)"),
                       ("salted", "user_id + salt(32)"),
                       ("session_key", "session_id")):
        item = data["skew"][key]
        stats = item["reduce_stage"]["task_stats"]
        records = item["reduce_stage"]["records_stats"]
        rows.append((
            label,
            f"{item['seconds_median']:.2f}",
            f"{stats['median_ms']:.0f}",
            f"{stats['max_ms']:.0f}",
            f"{stats['max_over_median']:.1f}×",
            f"{records['max_over_median']:.1f}×",
            f"{records['max_share'] * 100:.1f}%",
        ))
    render(
        table(
            ["варіант", "час, с", "мед. задачі", "макс. задачі",
             "max/мед. часу", "max/мед. записів", "частка hot"],
            rows,
        ),
        OUT / "06_skew_tasks.png",
        title="Spark — data skew: виявлення та пом'якшення",
        command="python lab4/scripts/02_run_analysis.py",
        max_chars=112,
    )


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    data = load()
    chart_profile(data)
    chart_strategies(data)
    chart_amdahl(data)
    chart_skew(data)
    console_profile(data)
    console_metrics(data)
    console_skew(data)
    for path in sorted(OUT.glob("*.png")):
        print(f"  {path.name} ({path.stat().st_size / 1024:.0f} КБ)")


if __name__ == "__main__":
    main()

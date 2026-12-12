"""Лабораторна 2, Крок 3: стовпчаста діаграма медіан часу виконання.

Читає lab2/benchmark_results.json (продукує scripts/03_benchmark.py)
і будує групувату діаграму star vs snowflake -> lab2/screenshots/03_benchmark.png
"""

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "lab2" / "benchmark_results.json"
OUT = ROOT / "lab2" / "screenshots" / "03_benchmark.png"

data = json.loads(DATA.read_text(encoding="utf-8"))
res = data["results"]

queries = [r["query"] for r in res]
star_ms = [r["star"]["median_ms"] for r in res]
sn_ms = [r["snowflake"]["median_ms"] for r in res]

x = list(range(len(queries)))
w = 0.35

fig, ax = plt.subplots(figsize=(8, 5))
b1 = ax.bar([i - w / 2 for i in x], star_ms, w, label="Star schema", color="#4C72B0")
b2 = ax.bar([i + w / 2 for i in x], sn_ms, w, label="Snowflake schema", color="#DD8452")

ax.bar_label(b1, fmt="%.3f", fontsize=8, padding=2)
ax.bar_label(b2, fmt="%.3f", fontsize=8, padding=2)

ax.set_ylabel("Медіана Execution Time, мс")
ax.set_title("Продуктивність запитів: star vs snowflake (медіана з 5 запусків)")
ax.set_xticks(x)
ax.set_xticklabels(queries)
ax.legend()
ax.grid(axis="y", linestyle="--", alpha=0.4)

OUT.parent.mkdir(parents=True, exist_ok=True)
fig.tight_layout()
fig.savefig(OUT, dpi=150)
print(f"Діаграму збережено: {OUT.relative_to(ROOT)}")
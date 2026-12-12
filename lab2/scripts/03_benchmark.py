"""Лабораторна 2, Крок 3: бенчмарк ідентичних аналітичних запитів.

Джерело істини — sql/03_analytics_queries.sql: кожен запит виконується проти
схем star.* та snowflake.* (схема визначається з префікса в тексті запиту).
Методологія:
  1. EXPLAIN                  -> plan cost кореневого вузла;
  2. EXPLAIN (ANALYZE, TIMING) x5 -> медіана Execution Time.

Результат: друкується таблиця-порівняння + зберігається benchmark_results.json
(для побудови графіка scripts/04_chart.py).
"""

import json
import os
import re
import statistics
from pathlib import Path
import psycopg2

ROOT = Path(__file__).resolve().parents[2]
SQL = ROOT / "lab2" / "sql"
OUT = ROOT / "lab2" / "benchmark_results.json"
ENV = ROOT / ".env"

RUNS = 5

RE_COST = re.compile(r"cost=([0-9.]+)\.\.([0-9.]+)")
RE_TIME = re.compile(r"Execution Time:\s*([0-9.]+)\s*ms")


def load_env() -> dict:
    env = {}
    if ENV.exists():
        for line in ENV.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, _, value = line.partition("=")
                env[key.strip()] = value.strip()
    return env


def split_statements(sql_text: str) -> list[str]:
    stmts, current = [], []
    for line in sql_text.splitlines():
        if line.strip().startswith("--"):
            continue
        current.append(line)
        if ";" in line:
            code = "\n".join(current).strip()
            if code:
                stmts.append(code)
            current = []
    return stmts


def clean(stmt: str) -> str:
    return stmt.rstrip().rstrip(";").strip()


def schema_of(stmt: str) -> str:
    low = stmt.lower()
    if "snowflake." in low:
        return "snowflake"
    if "star." in low:
        return "star"
    return "unknown"


def plan_cost(cur, stmt: str) -> float:
    cur.execute(f"EXPLAIN {clean(stmt)}")
    first_line = cur.fetchone()[0]
    m = RE_COST.search(first_line)
    return float(m.group(2)) if m else float("nan")


def exec_time_median(cur, stmt: str) -> float:
    times = []
    for _ in range(RUNS):
        cur.execute(f"EXPLAIN (ANALYZE, TIMING) {clean(stmt)}")
        rows = cur.fetchall()
        text = "\n".join(row[0] for row in rows)
        m = RE_TIME.search(text)
        if m:
            times.append(float(m.group(1)))
    return statistics.median(times)


def fmt(v) -> str:
    if isinstance(v, float):
        if v != v:  # NaN
            return "—"
        return f"{v:.3f}"
    return str(v)


def main():
    env = load_env()
    conn = psycopg2.connect(
        host="localhost",
        port=5432,
        dbname=os.environ.get("POSTGRES_DB") or env.get("POSTGRES_DB", "de_course"),
        user=os.environ.get("POSTGRES_USER") or env.get("POSTGRES_USER", "postgres"),
        password=os.environ.get("POSTGRES_PASSWORD")
        or env.get("POSTGRES_PASSWORD", "postgres"),
    )
    conn.autocommit = True

    stmts = split_statements((SQL / "03_analytics_queries.sql").read_text(encoding="utf-8"))
    cur = conn.cursor()

    results = {}          # (qn, schema) -> {"median_ms":..., "cost":...}
    qn_by_schema = {"star": 0, "snowflake": 0}

    for stmt in stmts:
        schema = schema_of(stmt)
        if schema == "unknown":
            continue
        qn_by_schema[schema] += 1
        qn = qn_by_schema[schema]
        cost = plan_cost(cur, stmt)
        median = exec_time_median(cur, stmt)
        results[(qn, schema)] = {"median_ms": median, "cost": cost}

    print(f"Бенчмарк: {RUNS} запусків на запит, медіана Execution Time\n")
    header = f"{'Запит':<6}{'Схема':<11}{'Медіана, мс':<14}{'Plan cost':<12}"
    print(header)
    print("-" * len(header))
    for qn in sorted({k[0] for k in results}):
        for schema in ("star", "snowflake"):
            if (qn, schema) in results:
                r = results[(qn, schema)]
                print(f"Q{qn:<5}{schema:<11}{fmt(r['median_ms']):<14}{fmt(r['cost']):<12}")

    print("\nПрискорення star/snowflake (медіана):")
    for qn in sorted({k[0] for k in results}):
        if (qn, "star") in results and (qn, "snowflake") in results:
            s = results[(qn, "star")]["median_ms"]
            sn = results[(qn, "snowflake")]["median_ms"]
            ratio = s / sn
            who = "star швидша" if ratio < 1 else "сніжинка швидша" if ratio > 1 else "без різниці"
            print(f"  Q{qn}: star/snowflake = {ratio:.2f}х -> {who}")

    data = {
        "query": "ОІД лаба 2, крок 3",
        "runs": RUNS,
        "results": [
            {
                "query": f"Q{qn}",
                "star": results.get((qn, "star")),
                "snowflake": results.get((qn, "snowflake")),
            }
            for qn in sorted({k[0] for k in results})
        ],
    }
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nРезультат збережено у {OUT.relative_to(ROOT)}")

    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
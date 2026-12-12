"""Лабораторна 2, Крок 2: побудова схеми «сніжинка».

Кроки:
  1. виконує sql/00_staging.sql (створення staging-таблиць у схемі snowflake);
  2. завантажує сирі CSV з data/lab2/ клієнтським COPY;
  3. виконує sql/02_snowflake_schema.sql (dim_*, fact_sales, контрольні запити);
  4. скидає staging-таблиці.
"""

import os
from pathlib import Path
import psycopg2

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "lab2"
SQL = ROOT / "lab2" / "sql"
ENV = ROOT / ".env"

SCHEMA = "snowflake"
SQL_FILE = "02_snowflake_schema.sql"

CSV_TO_TABLE = [
    ("customers.csv",   "stg_customers"),
    ("orders.csv",      "stg_orders"),
    ("order_items.csv", "stg_order_items"),
    ("products.csv",    "stg_products"),
    ("payment.csv",     "stg_payment"),
]

DROP_STAGING = """
DROP TABLE IF EXISTS stg_customers CASCADE;
DROP TABLE IF EXISTS stg_orders CASCADE;
DROP TABLE IF EXISTS stg_order_items CASCADE;
DROP TABLE IF EXISTS stg_products CASCADE;
DROP TABLE IF EXISTS stg_payment CASCADE;
"""


def load_env() -> dict:
    env = {}
    if ENV.exists():
        for line in ENV.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, _, value = line.partition("=")
                env[key.strip()] = value.strip()
    return env


def print_table(cols, rows):
    rows = [[("NULL" if v is None else str(v)) for v in row] for row in rows]
    widths = [len(c) for c in cols]
    for row in rows:
        for i, v in enumerate(row):
            widths[i] = max(widths[i], len(v))
    header = " | ".join(c.ljust(widths[i]) for i, c in enumerate(cols))
    sep = "-+-".join("-" * w for w in widths)
    print(" " + header)
    print(" " + sep)
    for row in rows:
        print(" " + " | ".join(v.ljust(widths[i]) for i, v in enumerate(row)))
    print(f" ({len(rows)} рядків)\n")


def split_statements(sql_text: str) -> list[str]:
    """Розбиває SQL-текст на окремі речення за ';'.

    Рядки-коментарі (-- ...) пропускаються. Для наших SQL-файлів ';' у
    рядкових літералах не зустрічається, тому простий split безпечний.
    """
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


def run_script(cur, sql_file, label):
    print(f"== {label}: {sql_file.name}")
    for code in split_statements(sql_file.read_text(encoding="utf-8")):
        cur.execute(code)
        if cur.description is not None:
            cols = [d.name for d in cur.description]
            print_table(cols, cur.fetchall())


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

    with conn.cursor() as cur:
        cur.execute(f"SET search_path TO {SCHEMA}, public;")

        run_script(cur, SQL / "00_staging.sql", "Staging")

        for csv_name, table in CSV_TO_TABLE:
            with open(DATA / csv_name, "r", encoding="utf-8") as f:
                with conn.cursor() as cur2:
                    cur2.copy_expert(
                        f"COPY {table} FROM STDIN (FORMAT csv, HEADER true)", f
                    )
            print(f"  завантажено: {csv_name} -> {table}")

        run_script(cur, SQL / SQL_FILE, "Snowflake schema")

        cur.execute(DROP_STAGING)
        print("  staging-таблиці скинуто")

    conn.close()


if __name__ == "__main__":
    main()
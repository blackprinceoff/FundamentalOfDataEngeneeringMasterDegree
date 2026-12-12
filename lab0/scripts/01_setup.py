"""Лабораторна 0, Крок 1: Підключення до PostgreSQL та створення таблиць."""

import os
import psycopg2
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SQL_FILE = Path(__file__).resolve().parent.parent / "sql" / "01_setup.sql"
ENV = ROOT / ".env"


def load_env() -> dict:
    """Читає .env у корені репозиторію (секрети не зберігаються в коді)."""
    env = {}
    if ENV.exists():
        for line in ENV.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, _, value = line.partition("=")
                env[key.strip()] = value.strip()
    return env


def connect():
    env = load_env()
    return psycopg2.connect(
        host="localhost",
        port=5432,
        dbname=os.getenv("POSTGRES_DB") or env.get("POSTGRES_DB", "de_course"),
        user=os.getenv("POSTGRES_USER") or env.get("POSTGRES_USER", "postgres"),
        password=os.getenv("POSTGRES_PASSWORD") or env.get("POSTGRES_PASSWORD", "postgres"),
    )


def main():
    conn = connect()
    conn.autocommit = True
    cur = conn.cursor()

    sql = SQL_FILE.read_text(encoding="utf-8")
    cur.execute(sql)

    # перевірка
    cur.execute(
        "SELECT table_name FROM information_schema.tables "
        "WHERE table_schema = 'public' ORDER BY table_name;"
    )
    tables = [row[0] for row in cur.fetchall()]
    print("Створені таблиці:", tables)

    cur.close()
    conn.close()


if __name__ == "__main__":
    main()

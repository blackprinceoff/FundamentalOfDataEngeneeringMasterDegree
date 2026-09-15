"""Лабораторна 0, Крок 1: Підключення до PostgreSQL та створення таблиць."""

import os
import psycopg2
from pathlib import Path

SQL_FILE = Path(__file__).resolve().parent.parent / "sql" / "01_setup.sql"


def main():
    conn = psycopg2.connect(
        host="localhost",
        port=5432,
        dbname=os.getenv("POSTGRES_DB", "de_course"),
        user=os.getenv("POSTGRES_USER", "postgres"),
        password=os.getenv("POSTGRES_PASSWORD", "postgres"),
    )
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

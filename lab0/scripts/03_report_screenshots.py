"""Лабораторна 0: збір «скріншотів» для звіту.

Виконує реальні команди (docker, psql-запити, CRUD-скрипт, git log) і рендерить
їхній вивід у PNG (tools/console_png.py) -> lab0/screenshots/.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import psycopg2

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.console_png import render, table  # noqa: E402

LAB = ROOT / "lab0"
OUT = LAB / "screenshots"
ENV_FILE = ROOT / ".env"


def load_env() -> dict:
    env = {}
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, _, value = line.partition("=")
                env[key.strip()] = value.strip()
    return env


def run(cmd: list[str], env: dict | None = None) -> str:
    child_env = dict(env or os.environ)
    child_env.setdefault("PYTHONUTF8", "1")
    child_env.setdefault("PYTHONIOENCODING", "utf-8")
    proc = subprocess.run(
        cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=child_env, cwd=ROOT,
    )
    out = proc.stdout.strip()
    if proc.returncode != 0:
        out += "\n[stderr]\n" + proc.stderr.strip()
    return out


def main():
    env = load_env()
    db_env = os.environ.copy()
    db_env.update(env)

    conn = psycopg2.connect(
        host="localhost", port=5432,
        dbname=env.get("POSTGRES_DB", "de_course"),
        user=env.get("POSTGRES_USER", "postgres"),
        password=env.get("POSTGRES_PASSWORD", "postgres"),
    )
    cur = conn.cursor()

    # 1. Середовище
    docker = run(["docker", "ps", "--format",
                  "table {{.Names}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}"])
    docker = "\n".join(
        " | ".join(part.strip() for part in line.split("\t"))
        for line in docker.splitlines()
    )
    pg_version = run(["docker", "exec", "pgsql", "psql", "-U", "postgres",
                      "-d", "de_course", "-tAc", "SELECT version();"])
    py_version = sys.version.split()[0]
    body = (
        "Docker-контейнер PostgreSQL:\n\n"
        f"{docker}\n\n"
        f"SELECT version();\n  {pg_version}\n\n"
        f"Python: {py_version}\n"
        f"БД: {env.get('POSTGRES_DB', 'de_course')} (host localhost:5432)"
    )
    render(body, OUT / "00_environment.png",
           title="Термінал — середовище (Docker + PostgreSQL + Python)",
           command="docker ps && python --version")

    # 2. Таблиці та кількості рядків
    cur.execute("""
        SELECT t.table_name,
               (SELECT COUNT(*) FROM information_schema.columns c
                 WHERE c.table_schema = 'public' AND c.table_name = t.table_name) AS columns
        FROM information_schema.tables t
        WHERE t.table_schema = 'public' AND t.table_type = 'BASE TABLE'
        ORDER BY t.table_name;
    """)
    meta = cur.fetchall()
    counts = []
    for name, cols in meta:
        cur.execute(f"SELECT COUNT(*) FROM public.{name};")
        counts.append((name, cols, cur.fetchone()[0]))
    body = (
        "БД de_course · схема public\n\n" + table(
            ["таблиця", "стовпців", "рядків"], counts
        )
    )
    render(body, OUT / "01_tables.png",
           title="DBeaver / psql — таблиці БД de_course",
           command="\\dt public.*  +  SELECT COUNT(*)")

    # 3. CRUD-демонстрація
    crud = run([sys.executable, str(LAB / "scripts" / "02_crud.py")], env=db_env)
    render(crud, OUT / "02_crud.png",
           title="Python + psycopg2 — CRUD (02_crud.py)",
           command="python lab0/scripts/02_crud.py")

    # 4. Git
    git_log = run(["git", "log", "--oneline", "--decorate", "-5"])
    git_status = run(["git", "status", "-sb"])
    render(
        f"{git_log}\n\n{git_status}",
        OUT / "03_git_log.png",
        title="Git — історія комітів",
        command="git log --oneline --decorate -5",
    )

    cur.close()
    conn.close()
    print(f"Скріншоти збережено у {OUT.relative_to(ROOT)}:")
    for p in sorted(OUT.glob("*.png")):
        print(f"  {p.name} ({p.stat().st_size / 1024:.0f} КБ)")


if __name__ == "__main__":
    main()

"""Лабораторна 2: ER-діаграми та скріншоти запитів для звіту.

Читає метадані з PostgreSQL (information_schema) і будує:
  - er_diagram/star_schema.png
  - er_diagram/snowflake_schema.png
  - screenshots/00_schema_counts.png   (контрольні кількості)
  - screenshots/q1_star.png            (Q1 у стилі SQL-клієнта)
  - screenshots/q1_snowflake.png

Скрипт не залежить від DBeaver: діаграми малюються matplotlib за реальними
FK-зв'язками бази, тому їх можна відтворити будь-коли.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, Rectangle
import psycopg2

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.console_png import render, table  # noqa: E402

LAB = ROOT / "lab2"
SQL = LAB / "sql" / "03_analytics_queries.sql"
OUT_SCREEN = LAB / "screenshots"
OUT_ER = LAB / "er_diagram"
ENV = ROOT / ".env"

TYPE_SHORT = {
    "integer": "int", "bigint": "bigint", "smallint": "smallint",
    "character varying": "varchar", "text": "text", "numeric": "numeric",
    "double precision": "float8", "real": "float4", "date": "date",
    "timestamp without time zone": "timestamp", "boolean": "bool",
}

LAYOUT = {
    "star": {
        "fact_sales": (50, 47),
        "dim_customer": (17, 80),
        "dim_product": (83, 80),
        "dim_date": (50, 12),
    },
    "snowflake": {
        "fact_sales": (48, 45),
        "dim_customer": (16, 78),
        "dim_date": (48, 12),
        "dim_product": (76, 66),
        "dim_category": (50, 97),
        "dim_supplier": (88, 97),
    },
}

TITLES = {
    "star": "ER-діаграма схеми «зірка» — de_course.star",
    "snowflake": "ER-діаграма схеми «сніжинка» — de_course.snowflake",
}


def load_env() -> dict:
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
        host="localhost", port=5432,
        dbname=os.getenv("POSTGRES_DB") or env.get("POSTGRES_DB", "de_course"),
        user=os.getenv("POSTGRES_USER") or env.get("POSTGRES_USER", "postgres"),
        password=os.getenv("POSTGRES_PASSWORD") or env.get("POSTGRES_PASSWORD", "postgres"),
    )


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


def fetch_metadata(cur, schema: str):
    cur.execute("""
        SELECT table_name, column_name, data_type, ordinal_position
        FROM information_schema.columns
        WHERE table_schema = %s
        ORDER BY table_name, ordinal_position;
    """, (schema,))
    columns: dict[str, list[tuple[str, str]]] = {}
    for table, column, dtype, _ in cur.fetchall():
        columns.setdefault(table, []).append((column, TYPE_SHORT.get(dtype, dtype)))

    cur.execute("""
        SELECT kcu.table_name, kcu.column_name
        FROM information_schema.table_constraints tc
        JOIN information_schema.key_column_usage kcu
          ON kcu.constraint_name = tc.constraint_name
         AND kcu.table_schema = tc.table_schema
        WHERE tc.constraint_type = 'PRIMARY KEY' AND tc.table_schema = %s;
    """, (schema,))
    pk = {(t, c) for t, c in cur.fetchall()}

    cur.execute("""
        SELECT tc.table_name, kcu.column_name, ccu.table_name
        FROM information_schema.table_constraints tc
        JOIN information_schema.key_column_usage kcu
          ON kcu.constraint_name = tc.constraint_name
         AND kcu.table_schema = tc.table_schema
        JOIN information_schema.constraint_column_usage ccu
          ON ccu.constraint_name = tc.constraint_name
         AND ccu.table_schema = tc.table_schema
        WHERE tc.constraint_type = 'FOREIGN KEY' AND tc.table_schema = %s;
    """, (schema,))
    fks = [(t, c, ref) for t, c, ref in cur.fetchall()]
    return columns, pk, fks


def draw_er(schema: str, columns, pk, fks, counts, out_path: Path):
    layout = LAYOUT[schema]
    box_w = 30.0
    row_h = 2.5
    fig, ax = plt.subplots(figsize=(14, 9.5))
    ax.set_xlim(0, 100)
    ax.set_ylim(-8, 110)
    ax.axis("off")

    boxes = {}
    for table, (cx, cy) in layout.items():
        cols = columns.get(table, [])
        h = 4.0 + row_h * (len(cols) + 1)
        x, y = cx - box_w / 2, cy - h / 2
        boxes[table] = (x, y, box_w, h)

        is_fact = table.startswith("fact")
        fig.patch.set_facecolor("#f7f7f9")
        ax.add_patch(Rectangle((x, y), box_w, h, facecolor="white",
                               edgecolor="#1f4e79" if is_fact else "#7f4f24",
                               linewidth=1.6, zorder=3))
        ax.add_patch(Rectangle((x, y + h - 4.0), box_w, 4.0,
                               facecolor="#1f4e79" if is_fact else "#7f4f24",
                               edgecolor="none", zorder=4))
        ax.text(x + 0.8, y + h - 2.0, f"{table}  ({counts.get(table, 0):,})",
                color="white", fontsize=8.5, fontweight="bold",
                family="DejaVu Sans Mono", va="center", zorder=5)

        for i, (col, dtype) in enumerate(cols):
            yy = y + h - 4.0 - row_h * (i + 0.5)
            badge = "PK" if (table, col) in pk else (
                "FK" if any(t == table and c == col for t, c, _ in fks) else "")
            ax.text(x + 0.8, yy, badge, color="#b8860b" if badge == "PK" else "#1f6f8b",
                    fontsize=6.5, fontweight="bold", family="DejaVu Sans Mono",
                    va="center", zorder=6)
            ax.text(x + 4.2, yy, col, color="#222222", fontsize=7.5,
                    family="DejaVu Sans Mono", va="center", zorder=6)
            ax.text(x + box_w - 0.8, yy, dtype, color="#777777", fontsize=6.5,
                    family="DejaVu Sans Mono", va="center", ha="right", zorder=6)

    for table, col, ref in fks:
        if table not in boxes or ref not in boxes:
            continue
        t = boxes[table]
        r = boxes[ref]
        start = (t[0] + t[2] / 2, t[1] + t[3] / 2)
        end = (r[0] + r[2] / 2, r[1] + r[3] / 2)
        ax.add_patch(FancyArrowPatch(
            start, end, arrowstyle="-|>", mutation_scale=14,
            linewidth=1.4, color="#444444", zorder=1,
            connectionstyle="arc3,rad=0.0",
        ))

    ax.set_title(TITLES[schema], fontsize=14, fontweight="bold", pad=12)
    fig.text(0.5, 0.015,
             "PK — первинний ключ · FK — зовнішній ключ · стрілка: FK → PK (N:1)",
             ha="center", fontsize=8.5, color="#555555")
    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=160, facecolor=fig.get_facecolor(),
                bbox_inches="tight")
    plt.close(fig)
    return out_path


def main():
    conn = connect()
    conn.autocommit = True
    cur = conn.cursor()

    # контрольні кількості + якість даних
    report_rows = []
    counts_by_schema = {}
    for schema in ("star", "snowflake"):
        cur.execute("SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema = %s ORDER BY table_name;", (schema,))
        counts = {}
        for (tbl,) in cur.fetchall():
            cur.execute(f"SELECT COUNT(*) FROM {schema}.{tbl};")
            counts[tbl] = cur.fetchone()[0]
            report_rows.append((schema, tbl, f"{counts[tbl]:,}"))
        counts_by_schema[schema] = counts

        cur.execute(f"""
            SELECT COUNT(*) FROM {schema}.fact_sales f
            LEFT JOIN {schema}.dim_product dp ON dp.product_id = f.product_id
            LEFT JOIN {schema}.dim_customer dc ON dc.customer_id = f.customer_id
            LEFT JOIN {schema}.dim_date dd ON dd.date_id = f.order_date
            WHERE dp.product_id IS NULL OR dc.customer_id IS NULL OR dd.date_id IS NULL;
        """)
        orphans = cur.fetchone()[0]
        cur.execute(f"SELECT ROUND(SUM(total_amount), 2) FROM {schema}.fact_sales;")
        revenue = cur.fetchone()[0]
        report_rows.append((schema, "— контроль: сироти FK", str(orphans)))
        report_rows.append((schema, "— контроль: дохід", f"{revenue:,.2f}"))

    render(
        "БД de_course · контрольні перевірки\n\n"
        + table(["схема", "таблиця / перевірка", "значення"], report_rows),
        OUT_SCREEN / "00_schema_counts.png",
        title="DBeaver — кількості рядків і контроль цілісності",
        command="SELECT COUNT(*) ... (star.*, snowflake.*)",
        max_chars=95,
    )

    # ER-діаграми з реальних метаданих
    for schema in ("star", "snowflake"):
        columns, pk, fks = fetch_metadata(cur, schema)
        path = draw_er(schema, columns, pk, fks, counts_by_schema[schema],
                       OUT_ER / f"{schema}_schema.png")
        print(f"ER-діаграма: {path.relative_to(ROOT)} "
              f"({len(columns)} таблиць, {len(fks)} FK)")

    # Q1: реальні запити до обох схем
    stmts = split_statements(SQL.read_text(encoding="utf-8"))
    q1_star, q1_snow = stmts[0], stmts[1]
    for schema, stmt, name in (("star", q1_star, "q1_star.png"),
                               ("snowflake", q1_snow, "q1_snowflake.png")):
        cur.execute(stmt.rstrip().rstrip(";"))
        cols = [d.name for d in cur.description]
        rows = cur.fetchall()
        body = table(cols, rows)
        render(
            body,
            OUT_SCREEN / name,
            title=f"DBeaver — Q1 · схема {schema} (de_course)",
            command=f"SELECT ... FROM {schema}.fact_sales ... GROUP BY category",
            max_chars=100,
        )
        print(f"Q1 ({schema}): {len(rows)} рядків -> screenshots/{name}")

    cur.close()
    conn.close()


if __name__ == "__main__":
    main()

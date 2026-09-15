"""Лабораторна 0, Крок 3: CRUD-операції з даними через Python (psycopg2).

CREATE / READ / UPDATE / DELETE.
"""

import os

import psycopg2


def get_conn():
    return psycopg2.connect(
        host="localhost",
        port=5432,
        dbname=os.getenv("POSTGRES_DB", "de_course"),
        user=os.getenv("POSTGRES_USER", "postgres"),
        password=os.getenv("POSTGRES_PASSWORD", "postgres"),
    )


def create_example(conn):
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO customers (name, email, city) VALUES (%s, %s, %s) RETURNING customer_id",
        ("Тестовий Користувач", "test.user@example.com", "Львів"),
    )
    new_id = cur.fetchone()[0]
    conn.commit()
    print(f"[CREATE] Додано клієнта з id={new_id}")
    return new_id


def read_example(conn, customer_id):
    cur = conn.cursor()
    cur.execute(
        "SELECT o.order_id, p.name, o.quantity, (p.price * o.quantity) AS total, o.order_date "
        "FROM orders o JOIN products p USING (product_id) "
        "WHERE o.customer_id = %s ORDER BY o.order_date DESC",
        (customer_id,),
    )
    rows = cur.fetchall()
    print(f"[READ] Замовлення клієнта id={customer_id}: всього {len(rows)}")
    for r in rows[:5]:
        print(f"   order {r[0]}: {r[1]} x{r[2]} = {r[3]:.2f} грн ({r[4]})")
    return rows


def update_example(conn, customer_id):
    cur = conn.cursor()
    cur.execute(
        "UPDATE customers SET city = %s WHERE customer_id = %s RETURNING name, city",
        ("Київ", customer_id),
    )
    row = cur.fetchone()
    conn.commit()
    print(f"[UPDATE] {row[0]} тепер проживає у місті {row[1]}")
    return row


def delete_example(conn, customer_id):
    cur = conn.cursor()
    cur.execute(
        "DELETE FROM orders WHERE customer_id = %s RETURNING order_id;",
        (customer_id,),
    )
    deleted_orders = cur.fetchall()
    cur.execute(
        "DELETE FROM customers WHERE customer_id = %s RETURNING name;",
        (customer_id,),
    )
    deleted_customer = cur.fetchone()
    conn.commit()
    print(f"[DELETE] Видалено замовлень: {len(deleted_orders)}, клієнт: {deleted_customer}")


def main():
    conn = get_conn()
    read_example(conn, 2)
    new_id = create_example(conn)
    read_example(conn, new_id)
    update_example(conn, new_id)
    delete_example(conn, new_id)
    conn.close()


if __name__ == "__main__":
    main()
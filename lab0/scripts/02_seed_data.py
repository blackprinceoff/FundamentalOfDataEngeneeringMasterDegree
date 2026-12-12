"""Лабораторна 0, Крок 2: Генерація та заповнення таблиць тестовими даними."""

import os
import random
from datetime import date, timedelta
from pathlib import Path

import psycopg2

ROOT = Path(__file__).resolve().parents[2]
ENV = ROOT / ".env"

NAMES = ["Мирослав Москва", "Оксана Коваль", "Іван Мельник", "Соломія Шевчук",
         "Андрій Бондаренко", "Наталія Гончарук", "Тарас Кравчук", "Юлія Поліщук",
         "Олег Савчук", "Марія Ткаченко"]
CITIES = ["Львів", "Київ", "Харків", "Одеса", "Дніпро", "Вінниця", "Чернівці", "Івано-Франківськ"]
PRODUCTS = [
    ("Ноутбук Lenovo IdeaPad", "Електроніка", 25999.00),
    ("Мишка Logitech M185", "Електроніка", 499.00),
    ("Клавіатура HyperX", "Електроніка", 1999.00),
    ("Монітор Dell 27\"", "Електроніка", 10999.00),
    ("Стілець офісний", "Меблі", 5499.00),
    ("Стіл письмовий", "Меблі", 7899.00),
    ("Полиця настінна", "Меблі", 1299.00),
    ("Кавоварка Philips", "Побутова техніка", 8999.00),
    ("Холодильник Samsung", "Побутова техніка", 34999.00),
    ("Чайник Bosh", "Побутова техніка", 1799.00),
    ("Книга: SQL для початківців", "Книги", 650.00),
    ("Навушники Sony WH-1000XM5", "Електроніка", 15999.00),
]


def load_env() -> dict:
    env = {}
    if ENV.exists():
        for line in ENV.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, _, value = line.partition("=")
                env[key.strip()] = value.strip()
    return env


def main():
    env = load_env()
    conn = psycopg2.connect(
        host="localhost",
        port=5432,
        dbname=os.getenv("POSTGRES_DB") or env.get("POSTGRES_DB", "de_course"),
        user=os.getenv("POSTGRES_USER") or env.get("POSTGRES_USER", "postgres"),
        password=os.getenv("POSTGRES_PASSWORD") or env.get("POSTGRES_PASSWORD", "postgres"),
    )
    cur = conn.cursor()

    rnd = random.Random(42)

    customers = []
    used_emails = set()
    for i, name in enumerate(NAMES, start=1):
        email = f"user{i}@example.com"
        while email in used_emails:
            i += 1
            email = f"user{i}@example.com"
        used_emails.add(email)
        customers.append(
            (name, email, rnd.choice(CITIES),
             date.today() - timedelta(days=rnd.randint(30, 730)))
        )

    for name, email, city, created_dt in customers:
        cur.execute(
            "INSERT INTO customers (name, email, city, created_at) VALUES (%s, %s, %s, %s)",
            (name, email, city, created_dt),
        )

    for pname, cat, price in PRODUCTS:
        cur.execute(
            "INSERT INTO products (name, category, price, in_stock) VALUES (%s, %s, %s, %s)",
            (pname, cat, price, rnd.random() > 0.15),
        )

    for _ in range(80):
        cid = rnd.randint(1, len(customers))
        pid = rnd.randint(1, len(PRODUCTS))
        qty = rnd.randint(1, 5)
        odate = date.today() - timedelta(days=rnd.randint(0, 365))
        cur.execute(
            "INSERT INTO orders (customer_id, product_id, quantity, order_date)"
            " VALUES (%s, %s, %s, %s)",
            (cid, pid, qty, odate),
        )

    conn.commit()
    cur.execute("SELECT COUNT(*) FROM customers;")
    c_n = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM products;")
    p_n = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM orders;")
    o_n = cur.fetchone()[0]
    print(f"customers={c_n} products={p_n} orders={o_n}")
    print("Дані успішно додано")

    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
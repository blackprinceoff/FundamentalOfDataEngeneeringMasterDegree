-- Лабораторна 2, Крок 0. Стефінг: таблиці для імпорту сирих CSV (data/lab2/*.csv)
-- Цей скрипт створює staging-таблиці; дані завантажуються клієнтським COPY
-- скриптом scripts/01_build_star.py (та 02_build_snowflake.py).
-- Скрипт ідемпотентний.

DROP TABLE IF EXISTS stg_customers   CASCADE;
DROP TABLE IF EXISTS stg_orders      CASCADE;
DROP TABLE IF EXISTS stg_order_items CASCADE;
DROP TABLE IF EXISTS stg_products    CASCADE;
DROP TABLE IF EXISTS stg_payment     CASCADE;

CREATE TABLE stg_customers (
    customer_id  INTEGER PRIMARY KEY,
    first_name   TEXT,
    last_name    TEXT,
    address      TEXT,
    email        TEXT,
    phone_number TEXT
);

CREATE TABLE stg_orders (
    order_id    INTEGER PRIMARY KEY,
    order_date  DATE,
    customer_id INTEGER,
    total_price NUMERIC(10, 2)
);

CREATE TABLE stg_order_items (
    order_item_id    INTEGER PRIMARY KEY,
    order_id         INTEGER,
    product_id       INTEGER,
    quantity         INTEGER,
    price_at_purchase NUMERIC(10, 2)
);

CREATE TABLE stg_products (
    product_id   INTEGER PRIMARY KEY,
    product_name TEXT,
    category     TEXT,
    price        NUMERIC(10, 2),
    supplier_id  INTEGER
);

CREATE TABLE stg_payment (
    payment_id         INTEGER PRIMARY KEY,
    order_id           INTEGER,
    payment_method     TEXT,
    amount             NUMERIC(10, 2),
    transaction_status TEXT
);
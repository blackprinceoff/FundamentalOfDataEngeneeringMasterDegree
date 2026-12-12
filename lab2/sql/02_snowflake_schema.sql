-- Лабораторна 2, Крок 2. Схема «сніжинка»
-- Джерело: staging-таблиці (00_staging.sql + завантаження CSV scripts/02_build_snowflake.py)
--
-- Нормалізація вимірів:
--   dim_product містить лише назву та ціну; категорія й постачальник виносяться
--   в окремі таблиці dim_category та dim_supplier (другий рівень «сніжинки»).
--   У джерелі немає назв постачальників, тому для dim_supplier додано прозорий
--   синтетичний display-атрибут 'Supplier <supplier_id>' (інженерне рішення).
-- Грант факту = позиція замовлення (order_items):
--   total_amount = quantity * price_at_purchase  (ідентично зірці).
-- dim_customer / dim_date / fact_sales структурно однакові зі схемою «зірка» —
-- для чесного порівняння продуктивності у Кроці 3.
-- Модель живе в окремій PostgreSQL-схемі snowflake.
-- Скрипт ідемпотентний.

DROP SCHEMA IF EXISTS snowflake CASCADE;
CREATE SCHEMA snowflake;
SET search_path TO snowflake, public;

DROP TABLE IF EXISTS fact_sales   CASCADE;
DROP TABLE IF EXISTS dim_product  CASCADE;
DROP TABLE IF EXISTS dim_category CASCADE;
DROP TABLE IF EXISTS dim_supplier CASCADE;
DROP TABLE IF EXISTS dim_customer CASCADE;
DROP TABLE IF EXISTS dim_date     CASCADE;

-- ============================================================
-- 2.1 dim_date — календарна таблиця (як у зірці)
-- ============================================================
CREATE TABLE dim_date (
    date_id      DATE PRIMARY KEY,
    date         DATE NOT NULL,
    year         INTEGER NOT NULL,
    month        INTEGER NOT NULL,
    day          INTEGER NOT NULL,
    month_name   TEXT    NOT NULL,
    weekday_name TEXT    NOT NULL
);

INSERT INTO dim_date (date_id, date, year, month, day, month_name, weekday_name)
SELECT d::date, d::date,
       EXTRACT(YEAR  FROM d)::int,
       EXTRACT(MONTH FROM d)::int,
       EXTRACT(DAY   FROM d)::int,
       to_char(d, 'Month'),
       to_char(d, 'Day')
FROM generate_series(
        (SELECT MIN(order_date) FROM stg_orders)::date,
        (SELECT MAX(order_date) FROM stg_orders)::date,
        interval '1 day'
) AS d;

-- ============================================================
-- 2.2 dim_category — нормалізований рівень «категорія»
-- ============================================================
CREATE TABLE dim_category (
    category_id   SERIAL PRIMARY KEY,
    category_name TEXT NOT NULL UNIQUE
);

INSERT INTO dim_category (category_name)
SELECT DISTINCT category
FROM stg_products
WHERE category IS NOT NULL
ORDER BY category;

-- ============================================================
-- 2.3 dim_supplier — нормалізований рівень «постачальник»
-- Джерело дає лише supplier_id; supplier_name — синтетичний display-атрибут.
-- ============================================================
CREATE TABLE dim_supplier (
    supplier_id   INTEGER PRIMARY KEY,
    supplier_name TEXT NOT NULL
);

INSERT INTO dim_supplier (supplier_id, supplier_name)
SELECT DISTINCT supplier_id, 'Supplier ' || supplier_id
FROM stg_products
WHERE supplier_id IS NOT NULL
ORDER BY supplier_id;

-- ============================================================
-- 2.4 dim_customer — вимір клієнта (як у зірці)
-- ============================================================
CREATE TABLE dim_customer (
    customer_id  INTEGER PRIMARY KEY,
    first_name   TEXT    NOT NULL,
    last_name    TEXT    NOT NULL,
    address      TEXT,
    email        TEXT,
    phone_number TEXT
);

INSERT INTO dim_customer (customer_id, first_name, last_name, address, email, phone_number)
SELECT customer_id, first_name, last_name, address, email, phone_number
FROM stg_customers;

-- ============================================================
-- 2.5 dim_product — нормалізований вимір товару
-- ============================================================
CREATE TABLE dim_product (
    product_id   INTEGER PRIMARY KEY,
    product_name TEXT NOT NULL,
    price        NUMERIC(10, 2) NOT NULL,
    category_id  INTEGER NOT NULL REFERENCES dim_category (category_id),
    supplier_id  INTEGER NOT NULL REFERENCES dim_supplier (supplier_id)
);

INSERT INTO dim_product (product_id, product_name, price, category_id, supplier_id)
SELECT p.product_id, p.product_name, p.price, c.category_id, s.supplier_id
FROM stg_products p
JOIN dim_category c ON c.category_name = p.category
JOIN dim_supplier s ON s.supplier_id = p.supplier_id;

-- ============================================================
-- 2.6 fact_sales — фактова таблиця продажів (як у зірці)
-- ============================================================
CREATE TABLE fact_sales (
    order_item_id     INTEGER PRIMARY KEY,
    order_id          INTEGER        NOT NULL,
    product_id        INTEGER        NOT NULL REFERENCES dim_product  (product_id),
    customer_id       INTEGER        NOT NULL REFERENCES dim_customer (customer_id),
    order_date        DATE           NOT NULL REFERENCES dim_date     (date_id),
    quantity          INTEGER        NOT NULL,
    price_at_purchase NUMERIC(10, 2) NOT NULL,
    total_amount      NUMERIC(10, 2) NOT NULL CHECK (total_amount >= 0)
);

INSERT INTO fact_sales
    (order_item_id, order_id, product_id, customer_id, order_date,
     quantity, price_at_purchase, total_amount)
SELECT oi.order_item_id, oi.order_id, oi.product_id, o.customer_id, o.order_date,
       oi.quantity, oi.price_at_purchase,
       ROUND(oi.quantity * oi.price_at_purchase, 2)
FROM stg_order_items oi
JOIN stg_orders o ON o.order_id = oi.order_id;

-- Індекси на FK-колонки факту (для чесного порівняння зі «зіркою»)
CREATE INDEX ix_fact_sales_product_id  ON fact_sales (product_id);
CREATE INDEX ix_fact_sales_customer_id ON fact_sales (customer_id);
CREATE INDEX ix_fact_sales_order_date  ON fact_sales (order_date);

-- ============================================================
-- Контрольні запити
-- ============================================================

-- 1. Наповнення вимірів
SELECT 'dim_category' AS table_name, COUNT(*) AS rows_cnt FROM dim_category
UNION ALL SELECT 'dim_supplier', COUNT(*) FROM dim_supplier
UNION ALL SELECT 'dim_product',  COUNT(*) FROM dim_product
UNION ALL SELECT 'dim_customer', COUNT(*) FROM dim_customer
UNION ALL SELECT 'dim_date',     COUNT(*) FROM dim_date;

-- 2. Факти та загальний дохід
SELECT COUNT(*)                          AS facts_cnt,
       COUNT(DISTINCT order_id)          AS orders_distinct,
       COUNT(DISTINCT customer_id)       AS customers_distinct,
       ROUND(SUM(total_amount), 2)       AS total_revenue
FROM fact_sales;

-- 3. Звірка з джерелом (staging order_items)
SELECT ROUND(SUM(quantity * price_at_purchase), 2) AS source_revenue
FROM stg_order_items;

-- 4. Перевірка цілісності (має бути 0 сиріт по вимірах)
SELECT (SELECT COUNT(*) FROM fact_sales WHERE product_id  NOT IN (SELECT product_id  FROM dim_product))  AS orphan_product,
       (SELECT COUNT(*) FROM fact_sales WHERE customer_id NOT IN (SELECT customer_id FROM dim_customer)) AS orphan_customer,
       (SELECT COUNT(*) FROM fact_sales WHERE order_date  NOT IN (SELECT date_id     FROM dim_date))     AS orphan_date;

-- 5. Рівні нормалізації: приклади категорій і постачальників
SELECT category_id, category_name FROM dim_category ORDER BY category_id;
SELECT supplier_id, supplier_name FROM dim_supplier ORDER BY supplier_id LIMIT 5;

-- 6. Приклад рядків факту
SELECT order_item_id, order_id, product_id, customer_id, order_date,
       quantity, price_at_purchase, total_amount
FROM fact_sales
ORDER BY order_item_id
LIMIT 5;
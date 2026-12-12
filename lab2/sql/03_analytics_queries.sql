-- Лабораторна 2, Крок 3. Ідентичні аналітичні запити до обох схем
-- Схеми: star.* та snowflake.* — навмисно однакові назви таблиць у двох
-- PostgreSQL-схемах. Запити формуються кваліфікованими іменами.
-- Цей файл також є єдиним джерелом істини для бенчмарку scripts/03_benchmark.py.

-- ============================================================
-- Q1. Дохід по категоріях товарів
--     (сніжинка вимагає додатковий join до dim_category)
-- ============================================================

-- Q1 · зірка
SELECT dp.category                  AS category,
       COUNT(*)                     AS facts_cnt,
       ROUND(SUM(f.total_amount), 2) AS revenue,
       ROUND(AVG(f.total_amount), 2) AS avg_amount
FROM star.fact_sales f
JOIN star.dim_product dp ON dp.product_id = f.product_id
GROUP BY dp.category
ORDER BY revenue DESC;

-- Q1 · сніжинка
SELECT dc.category_name             AS category,
       COUNT(*)                     AS facts_cnt,
       ROUND(SUM(f.total_amount), 2) AS revenue,
       ROUND(AVG(f.total_amount), 2) AS avg_amount
FROM snowflake.fact_sales f
JOIN snowflake.dim_product  dp ON dp.product_id = f.product_id
JOIN snowflake.dim_category dc ON dc.category_id = dp.category_id
GROUP BY dc.category_name
ORDER BY revenue DESC;

-- ============================================================
-- Q2. Замовлення та дохід по місяцях
--     (структурно однаковий в обох схемах — 1 join)
-- ============================================================

-- Q2 · зірка
SELECT dd.year,
       dd.month,
       dd.month_name,
       COUNT(DISTINCT f.order_id)    AS orders_cnt,
       COUNT(*)                      AS items_cnt,
       ROUND(SUM(f.total_amount), 2) AS revenue
FROM star.fact_sales f
JOIN star.dim_date dd ON dd.date_id = f.order_date
GROUP BY dd.year, dd.month, dd.month_name
ORDER BY dd.year, dd.month;

-- Q2 · сніжинка
SELECT dd.year,
       dd.month,
       dd.month_name,
       COUNT(DISTINCT f.order_id)    AS orders_cnt,
       COUNT(*)                      AS items_cnt,
       ROUND(SUM(f.total_amount), 2) AS revenue
FROM snowflake.fact_sales f
JOIN snowflake.dim_date dd ON dd.date_id = f.order_date
GROUP BY dd.year, dd.month, dd.month_name
ORDER BY dd.year, dd.month;

-- ============================================================
-- Q3. Топ-10 клієнтів за сумою покупок
--     (структурно однаковий в обох схемах — 1 join)
-- ============================================================

-- Q3 · зірка
SELECT dc.customer_id,
       dc.first_name,
       dc.last_name,
       COUNT(DISTINCT f.order_id)    AS orders_cnt,
       ROUND(SUM(f.total_amount), 2) AS revenue
FROM star.fact_sales f
JOIN star.dim_customer dc ON dc.customer_id = f.customer_id
GROUP BY dc.customer_id, dc.first_name, dc.last_name
ORDER BY revenue DESC
LIMIT 10;

-- Q3 · сніжинка
SELECT dc.customer_id,
       dc.first_name,
       dc.last_name,
       COUNT(DISTINCT f.order_id)    AS orders_cnt,
       ROUND(SUM(f.total_amount), 2) AS revenue
FROM snowflake.fact_sales f
JOIN snowflake.dim_customer dc ON dc.customer_id = f.customer_id
GROUP BY dc.customer_id, dc.first_name, dc.last_name
ORDER BY revenue DESC
LIMIT 10;

-- ============================================================
-- Q4. Дохід категорія × місяць
--     (сніжинка вимагає додатковий join до dim_category)
-- ============================================================

-- Q4 · зірка
SELECT dd.year,
       dd.month,
       dp.category                   AS category,
       COUNT(*)                      AS facts_cnt,
       ROUND(SUM(f.total_amount), 2) AS revenue
FROM star.fact_sales f
JOIN star.dim_product dp ON dp.product_id = f.product_id
JOIN star.dim_date   dd ON dd.date_id = f.order_date
GROUP BY dd.year, dd.month, dp.category
ORDER BY dd.year, dd.month, revenue DESC;

-- Q4 · сніжинка
SELECT dd.year,
       dd.month,
       dc.category_name              AS category,
       COUNT(*)                      AS facts_cnt,
       ROUND(SUM(f.total_amount), 2) AS revenue
FROM snowflake.fact_sales f
JOIN snowflake.dim_product  dp ON dp.product_id = f.product_id
JOIN snowflake.dim_category dc ON dc.category_id = dp.category_id
JOIN snowflake.dim_date     dd ON dd.date_id = f.order_date
GROUP BY dd.year, dd.month, dc.category_name
ORDER BY dd.year, dd.month, revenue DESC;
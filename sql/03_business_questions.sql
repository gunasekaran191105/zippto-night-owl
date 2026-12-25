-- =====================================================================
-- 03_business_questions.sql  ·  The 12 business questions (DuckDB)
-- Needs 01_clean.sql and 02_unit_economics.sql.
-- Night = placed 00:00-03:59 IST; day = everything else.
-- Since launch = order placed on/after 2026-09-28 00:00 IST.
-- Base = cleaned, DELIVERED orders (order_economics) unless the question is about cleaning.
-- =====================================================================

-- Q1. How many delivered orders are there after cleaning (all 16 weeks)?
SELECT 'Q1' AS q, count(*) AS delivered_orders FROM order_economics;

-- Q2. Net GMV (GMV minus refunds) by city since launch, ranked.
SELECT 'Q2' AS q, rank() OVER (ORDER BY sum(gmv - refund_amount) DESC) AS rnk, city,
       round(sum(gmv - refund_amount), 0) AS net_gmv,
       round(sum(gmv - refund_amount) / 1e5, 2) AS net_gmv_lakh
FROM order_economics WHERE created_ist >= TIMESTAMP '2026-09-28'
GROUP BY city ORDER BY rnk;

-- Q3. Share of orders since launch that are night orders (%).
SELECT 'Q3' AS q, count(*) FILTER (WHERE is_night) AS night_orders, count(*) AS all_orders,
       round(100.0 * count(*) FILTER (WHERE is_night) / count(*), 2) AS night_share_pct
FROM order_economics WHERE created_ist >= TIMESTAMP '2026-09-28';

-- Q4. Average order value (GMV) of night and of day orders since launch.
SELECT 'Q4' AS q, CASE WHEN is_night THEN 'night' ELSE 'day' END AS period,
       count(*) AS orders, round(avg(gmv), 2) AS aov
FROM order_economics WHERE created_ist >= TIMESTAMP '2026-09-28' GROUP BY 2 ORDER BY 2 DESC;

-- Q5. On-time % (delivered within the promised minutes) for night and day orders since launch.
SELECT 'Q5' AS q, CASE WHEN is_night THEN 'night' ELSE 'day' END AS period,
       round(100.0 * avg((delivered_minutes <= promised_minutes)::INT), 2) AS on_time_pct
FROM order_economics WHERE created_ist >= TIMESTAMP '2026-09-28' GROUP BY 2 ORDER BY 2 DESC;

-- Q6. Contribution margin per order, night vs day, since launch. Store cost uses the TOTAL
--     night store cost (16 stores x 56 nights x Rs 2,300, incl. any store-night with no orders),
--     not just the cost allocated to orders.
WITH base AS (
  SELECT is_night,
         count(*) AS orders,
         sum(net_revenue - rider_cost - packaging_cost) AS cm_before_store
  FROM order_economics WHERE created_ist >= TIMESTAMP '2026-09-28' GROUP BY 1)
SELECT 'Q6' AS q, CASE WHEN is_night THEN 'night' ELSE 'day' END AS period, orders,
       round(cm_before_store / orders, 2) AS cm_before_store_per_order,
       CASE WHEN is_night THEN (SELECT sum(night_store_cost) FROM store_nights) ELSE 0 END AS store_cost_total,
       round((cm_before_store - CASE WHEN is_night THEN (SELECT sum(night_store_cost) FROM store_nights) ELSE 0 END)
             / orders, 2) AS cm_per_order
FROM base ORDER BY 2 DESC;

-- Q7. Which city has the most negative contribution margin per night order?
SELECT 'Q7' AS q, n.city, n.night_orders,
       round((n.cm_before_store - s.store_cost) / n.night_orders, 2) AS cm_per_night_order
FROM (SELECT city, count(*) AS night_orders, sum(net_revenue - rider_cost - packaging_cost) AS cm_before_store
      FROM order_economics WHERE is_night GROUP BY 1) n
JOIN (SELECT city, sum(night_store_cost) AS store_cost FROM store_nights GROUP BY 1) s USING (city)
ORDER BY cm_per_night_order;

-- Q8. Night repeat rate: of customers with a night order since launch, % with 2 or more.
SELECT 'Q8' AS q, count(*) AS night_customers, count(*) FILTER (WHERE n >= 2) AS repeaters,
       round(100.0 * count(*) FILTER (WHERE n >= 2) / count(*), 2) AS night_repeat_rate_pct
FROM (SELECT customer_id, count(*) AS n FROM order_economics
      WHERE is_night AND created_ist >= TIMESTAMP '2026-09-28' GROUP BY 1);

-- Q9. Refund rate (refunded GMV as % of GMV) for night and day orders since launch.
--     Refunds are attributed to the original order's time (see 01_clean.sql step 7).
SELECT 'Q9' AS q, CASE WHEN is_night THEN 'night' ELSE 'day' END AS period,
       round(sum(refund_amount), 0) AS refunded_gmv, round(sum(gmv), 0) AS gmv,
       round(100.0 * sum(refund_amount) / sum(gmv), 2) AS refund_rate_pct
FROM order_economics WHERE created_ist >= TIMESTAMP '2026-09-28' GROUP BY 2 ORDER BY 2 DESC;

-- Q10. How many duplicate order rows did you remove?
SELECT 'Q10' AS q,
       sum(rows_affected) FILTER (WHERE step IN (4, 5, 6)) AS duplicate_rows_removed_after_test_filter,
       (SELECT count(*) - count(DISTINCT order_id) FROM raw_orders) AS duplicate_rows_in_raw_file_incl_test
FROM dq_log;

-- Q11. How many raw rows have timestamps in UTC?
SELECT 'Q11' AS q, count(*) FILTER (WHERE created_at LIKE '%Z') AS raw_utc_rows,
       count(*) FILTER (WHERE created_at LIKE '%Z' AND source_system = 'legacy_pos') AS of_which_legacy_pos,
       count(*) AS raw_rows
FROM raw_orders;

-- Q12. Experiment: night orders per assigned user since launch, by group, and % lift.
WITH g AS (
  SELECT e.experiment_group, count(DISTINCT e.customer_id) AS assigned_users, count(o.order_id) AS night_orders
  FROM experiment e
  LEFT JOIN order_economics o ON o.customer_id = e.customer_id AND o.is_night
                              AND o.created_ist >= TIMESTAMP '2026-09-28'
  GROUP BY 1)
SELECT 'Q12' AS q, experiment_group, assigned_users, night_orders,
       round(night_orders / assigned_users, 4) AS night_orders_per_user,
       round(100.0 * ((night_orders / assigned_users) /
             max(night_orders / assigned_users) FILTER (WHERE experiment_group = 'control') OVER () - 1), 2) AS lift_vs_control_pct
FROM g ORDER BY 1;

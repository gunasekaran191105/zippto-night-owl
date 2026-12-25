-- =====================================================================
-- 02_unit_economics.sql  ·  Contribution margin per order (DuckDB)
-- Needs 01_clean.sql to have run first.
--
-- Cost sheet (data/raw/cost_sheet.json):
--   net revenue      = 22% x (GMV - discount - refund) + delivery fee
--   rider cost       = by IST order hour (Rs 58 at 00-04, 42 at 04-06 & 22-24, 34 otherwise)
--   packaging        = Rs 7 per order
--   night store cost = Rs 2,300 per night-enabled store per night (00:00-04:00 IST)
--                      since launch, spread over that store-night's delivered orders
--
-- Decisions (documented in the report):
--   * Only DELIVERED orders carry revenue and cost. Cancelled orders are assumed
--     to cost nothing (no rider trip, no packing).
--   * A refund reduces the GMV of the ORIGINAL order (refund_amount), so it lands
--     in the hour band and night the order was placed in.
--   * Launch = first night with orders = 2026-09-28. 16 stores x 56 nights.
-- =====================================================================

-- Night store cost: one row per night-enabled store per night since launch,
-- even nights with zero orders (the cost is paid anyway).
CREATE OR REPLACE TABLE store_nights AS
WITH launch AS (SELECT min(order_date) AS d0, max(order_date) AS d1 FROM delivered WHERE is_night),
nights AS (SELECT unnest(generate_series(d0, d1, INTERVAL 1 DAY))::DATE AS night_date FROM launch)
SELECT s.store_id, s.city, n.night_date, 2300.0 AS night_store_cost,
       count(d.order_id) AS night_orders
FROM stores s CROSS JOIN nights n
LEFT JOIN delivered d ON d.store_id = s.store_id AND d.order_date = n.night_date AND d.is_night
WHERE s.night_enabled
GROUP BY ALL;

CREATE OR REPLACE TABLE order_economics AS
SELECT
  d.*,
  d.gmv - d.discount - d.refund_amount                         AS net_gmv,
  0.22 * (d.gmv - d.discount - d.refund_amount)                AS goods_margin,
  0.22 * (d.gmv - d.discount - d.refund_amount) + d.delivery_fee AS net_revenue,
  rc.rider_cost_per_order                                      AS rider_cost,
  7.0                                                          AS packaging_cost,
  CASE WHEN d.is_night THEN sn.night_store_cost / sn.night_orders ELSE 0 END AS store_cost,
  0.22 * (d.gmv - d.discount - d.refund_amount) + d.delivery_fee
    - rc.rider_cost_per_order - 7.0
    - CASE WHEN d.is_night THEN sn.night_store_cost / sn.night_orders ELSE 0 END AS contribution_margin
FROM delivered d
JOIN rider_cost rc ON rc.hour = d.order_hour
LEFT JOIN store_nights sn ON sn.store_id = d.store_id AND sn.night_date = d.order_date;

-- Check: store cost allocated + store-nights with no orders = total store cost
SELECT sum(night_store_cost) AS total_store_cost,
       sum(night_store_cost) FILTER (WHERE night_orders = 0) AS unallocated_cost,
       (SELECT sum(store_cost) FROM order_economics) AS allocated_cost,
       count(*) AS store_nights
FROM store_nights;

-- M2a  Margin waterfall per order by hour band
CREATE OR REPLACE TABLE ue_by_band AS
SELECT hour_band,
       count(*)                     AS orders,
       round(avg(gmv), 1)           AS gmv_per_order,
       round(avg(discount), 1)      AS discount,
       round(avg(refund_amount), 1) AS refund,
       round(avg(goods_margin), 1)  AS goods_margin_22pct,
       round(avg(delivery_fee), 1)  AS delivery_fee,
       round(avg(net_revenue), 1)   AS net_revenue,
       round(avg(rider_cost), 1)    AS rider,
       round(avg(packaging_cost),1) AS packaging,
       round(avg(store_cost), 1)    AS night_store,
       round(avg(contribution_margin), 1) AS cm_per_order,
       round(sum(contribution_margin) / 1e5, 2) AS cm_total_lakh
FROM order_economics GROUP BY 1 ORDER BY 1;

-- M2b  Contribution margin per order by hour band x city
CREATE OR REPLACE TABLE ue_band_city AS
PIVOT (SELECT hour_band, city, contribution_margin FROM order_economics)
ON city USING round(avg(contribution_margin), 1) GROUP BY hour_band ORDER BY hour_band;

-- M2c  Night orders by experiment group (the fee waiver is the swing factor)
CREATE OR REPLACE TABLE ue_night_by_group AS
SELECT experiment_group, count(*) AS orders,
       round(avg(gmv), 1) AS aov, round(avg(delivery_fee), 1) AS fee,
       round(avg(net_revenue), 1) AS net_revenue, round(avg(store_cost), 1) AS night_store,
       round(avg(contribution_margin), 1) AS cm_per_order,
       round(sum(contribution_margin) / 1e5, 2) AS cm_total_lakh
FROM order_economics WHERE is_night GROUP BY 1 ORDER BY 1;

-- M2d  Night P&L by week since launch (is it getting better as volume grows?)
CREATE OR REPLACE TABLE ue_night_weekly AS
SELECT week_start, count(*) AS night_orders,
       round(avg(contribution_margin), 1) AS cm_per_order,
       round(sum(contribution_margin), 0) AS cm_total
FROM order_economics WHERE is_night GROUP BY 1 ORDER BY 1;

-- M2e  Night store-nights: what volume does a store need to cover Rs 2,300?
CREATE OR REPLACE TABLE ue_night_store AS
SELECT city, store_id, count(*) AS nights, round(avg(night_orders), 1) AS orders_per_night,
       round(2300.0 / nullif(avg(night_orders), 0), 1) AS store_cost_per_order
FROM store_nights GROUP BY ALL ORDER BY orders_per_night;

SELECT * FROM ue_by_band;
SELECT * FROM ue_band_city;
SELECT * FROM ue_night_by_group;

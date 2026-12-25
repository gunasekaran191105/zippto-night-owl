-- =====================================================================
-- 01_clean.sql  ·  Zippto Night Owl  ·  Data quality + cleaning (DuckDB)
-- Run from the repo root:  duckdb zippto.duckdb < sql/01_clean.sql
-- Every step logs its row count into dq_log so the report can show
-- "before / after" for each fix.
-- =====================================================================

CREATE OR REPLACE TABLE raw_orders AS
SELECT * FROM read_csv('data/raw/orders.csv', all_varchar = true);

CREATE OR REPLACE TABLE customers   AS SELECT * FROM read_csv('data/raw/customers.csv');
CREATE OR REPLACE TABLE stores      AS SELECT * FROM read_csv('data/raw/stores.csv');
CREATE OR REPLACE TABLE riders      AS SELECT * FROM read_csv('data/raw/riders.csv');
CREATE OR REPLACE TABLE experiment  AS SELECT * FROM read_csv('data/raw/experiment_assignment.csv');
CREATE OR REPLACE TABLE rider_cost  AS SELECT * FROM read_csv('data/raw/cost_rider_by_hour.csv');

CREATE OR REPLACE TABLE dq_log (step INT, issue VARCHAR, rows_affected BIGINT, rows_after BIGINT, fix VARCHAR);
INSERT INTO dq_log SELECT 0, 'Raw orders file', NULL, count(*), 'Loaded as text, nothing changed' FROM raw_orders;

-- ---------------------------------------------------------------------
-- 1. Test orders: is_test = True (all from customer C_TEST_QA, GMV = 1)
-- ---------------------------------------------------------------------
CREATE OR REPLACE TABLE s1 AS SELECT * FROM raw_orders WHERE is_test <> 'True';
INSERT INTO dq_log SELECT 1, 'Test orders (is_test=True, customer C_TEST_QA, GMV 1)',
  (SELECT count(*) FROM raw_orders) - count(*), count(*), 'Removed' FROM s1;

-- ---------------------------------------------------------------------
-- 2. City spellings: 13 variants -> 4 cities (Bombay, BLR, Gurgaon, Hyd,
--    lower case, trailing spaces)
-- ---------------------------------------------------------------------
CREATE OR REPLACE TABLE s2 AS
SELECT * REPLACE (
  CASE lower(trim(city))
    WHEN 'bombay' THEN 'Mumbai'    WHEN 'mumbai'    THEN 'Mumbai'
    WHEN 'bangalore' THEN 'Bengaluru' WHEN 'blr'    THEN 'Bengaluru' WHEN 'bengaluru' THEN 'Bengaluru'
    WHEN 'gurgaon' THEN 'Gurugram' WHEN 'gurugram'  THEN 'Gurugram'
    WHEN 'hyd' THEN 'Hyderabad'    WHEN 'hyderabad' THEN 'Hyderabad'
  END AS city) ,
  city AS city_raw
FROM s1;
INSERT INTO dq_log SELECT 2, 'Non-standard city spellings (Bombay, BLR, Bangalore, Gurgaon, Hyd, lower case, trailing space)',
  count(*) FILTER (WHERE city <> city_raw), count(*), 'Mapped to Bengaluru / Mumbai / Gurugram / Hyderabad (store city agrees on 100% of rows)' FROM s2;

-- ---------------------------------------------------------------------
-- 3. Mixed time zones: legacy_pos writes UTC ("...Z"), app writes IST.
--    A UTC row read as IST lands 5h30m early, so a 00:30 IST night order
--    shows as 19:00 the previous evening. Convert everything to IST.
-- ---------------------------------------------------------------------
CREATE OR REPLACE TABLE s3 AS
SELECT *,
  CASE WHEN created_at LIKE '%Z'
       THEN strptime(created_at, '%Y-%m-%dT%H:%M:%SZ') + INTERVAL 330 MINUTE
       ELSE strptime(created_at, '%Y-%m-%d %H:%M:%S') END AS created_ist
FROM s2;
INSERT INTO dq_log SELECT 3, 'Timestamps in UTC (source_system = legacy_pos, ISO "Z" format) mixed with IST (app)',
  count(*) FILTER (WHERE created_at LIKE '%Z'), count(*), 'Converted UTC to IST (+5:30); all hours below are IST' FROM s3;

-- ---------------------------------------------------------------------
-- 4. Duplicates
--   4a exact duplicate rows
--   4b same order_id + same content, differing only in city spelling (now identical after step 2)
--   4c same order logged by both app (IST) and legacy_pos (UTC): identical once
--      time zones are fixed -> keep the app copy
-- ---------------------------------------------------------------------
CREATE OR REPLACE TABLE s4a AS SELECT DISTINCT * FROM s3;
INSERT INTO dq_log SELECT 4, 'Exact duplicate rows', (SELECT count(*) FROM s3) - count(*), count(*), 'Dropped' FROM s4a;

CREATE OR REPLACE TABLE s4b AS
SELECT DISTINCT ON (order_id, source_system) * FROM s4a ORDER BY order_id, source_system, city_raw;
INSERT INTO dq_log SELECT 5, 'Same order, same system, only city spelling differs',
  (SELECT count(*) FROM s4a) - count(*), count(*), 'Kept one row per order per system' FROM s4b;

CREATE OR REPLACE TABLE s4c AS
SELECT * FROM s4b
QUALIFY row_number() OVER (PARTITION BY order_id ORDER BY (source_system = 'app') DESC) = 1;
INSERT INTO dq_log SELECT 6, 'Same order in both app and legacy_pos (timestamps match exactly after UTC->IST)',
  (SELECT count(*) FROM s4b) - count(*), count(*), 'Kept app copy, one row per order_id' FROM s4c;

-- ---------------------------------------------------------------------
-- 5. Refunds are separate negative rows (order_id "<orig>-R", status REFUNDED,
--    negative GMV, timestamp = refund time, not order time).
--    Move them onto the original order so revenue, hour band and night
--    window follow the ORDER, not the refund.
-- ---------------------------------------------------------------------
CREATE OR REPLACE TABLE refunds AS
SELECT replace(order_id, '-R', '') AS order_id, -gmv::DOUBLE AS refund_amount, created_ist AS refunded_at
FROM s4c WHERE order_id LIKE '%-R';

CREATE OR REPLACE TABLE orders_clean AS
SELECT
  o.order_id, o.customer_id, o.store_id, o.rider_id, o.city, o.source_system,
  o.created_ist,
  CAST(o.created_ist AS DATE)                  AS order_date,
  hour(o.created_ist)                          AS order_hour,
  CASE WHEN hour(o.created_ist) < 4  THEN '1 Night 00-04'
       WHEN hour(o.created_ist) < 8  THEN '2 Early 04-08'
       WHEN hour(o.created_ist) < 12 THEN '3 Morning 08-12'
       WHEN hour(o.created_ist) < 16 THEN '4 Afternoon 12-16'
       WHEN hour(o.created_ist) < 20 THEN '5 Evening 16-20'
       ELSE '6 Late 20-24' END                 AS hour_band,
  hour(o.created_ist) < 4                      AS is_night,
  date_trunc('week', o.created_ist)::DATE      AS week_start,   -- Monday
  o.status,
  o.gmv::DOUBLE                                AS gmv,
  o.discount::DOUBLE                           AS discount,
  o.delivery_fee::DOUBLE                       AS delivery_fee,
  o.promo_code,
  o.promised_minutes::INT                      AS promised_minutes,
  TRY_CAST(o.delivered_minutes AS DOUBLE)      AS delivered_minutes,
  coalesce(r.refund_amount, 0)                 AS refund_amount,
  r.refund_amount IS NOT NULL                  AS is_refunded,
  e.experiment_group,
  s.night_enabled
FROM s4c o
LEFT JOIN refunds r    USING (order_id)
LEFT JOIN experiment e USING (customer_id)
LEFT JOIN stores s     USING (store_id)
WHERE o.order_id NOT LIKE '%-R';

INSERT INTO dq_log SELECT 7, 'Refunds stored as separate negative-GMV rows dated at refund time',
  (SELECT count(*) FROM refunds), count(*), 'Joined back to the original order as refund_amount; refund rows removed' FROM orders_clean;
INSERT INTO dq_log SELECT 8, 'Cancelled orders (no delivery, no revenue)',
  count(*) FILTER (WHERE status = 'CANCELLED'), count(*) FILTER (WHERE status = 'DELIVERED'),
  'Kept in table for cancel-rate, excluded from GMV / margin / AOV' FROM orders_clean;

-- Delivered orders only: the base for every money metric
CREATE OR REPLACE VIEW delivered AS SELECT * FROM orders_clean WHERE status = 'DELIVERED';

SELECT * FROM dq_log ORDER BY step;

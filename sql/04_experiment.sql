-- =====================================================================
-- 04_experiment.sql  ·  Free-delivery experiment: user-level table (DuckDB)
-- Needs 01 and 02. Statistics (t-tests, CIs, delta method) are in
-- notebooks/analysis.ipynb, which reads exp_users.
--
-- Unit of randomisation = customer (42,000, all assigned 2026-09-28,
-- the night the service launched). The waiver only touches the NIGHT fee
-- (Rs 25 -> 0); daytime fee is Rs 15 in both groups.
-- Pre period  = 2026-08-03 .. 2026-09-27 (8 weeks, no night service)
-- Post period = 2026-09-28 .. 2026-11-22 (8 weeks)
-- variable_cm = contribution margin before the fixed night store cost,
--               because that Rs 2,300/store/night is paid whichever group
--               a customer is in (it is not caused by the treatment).
-- =====================================================================

CREATE OR REPLACE TABLE exp_users AS
WITH oe AS (
  SELECT *, contribution_margin + store_cost AS variable_cm,
         order_date >= DATE '2026-09-28' AS post
  FROM order_economics
)
SELECT
  e.customer_id, e.experiment_group, c.city, c.signup_date,
  -- pre-period (balance checks / CUPED covariate)
  count(*)        FILTER (WHERE NOT post)                     AS pre_orders,
  coalesce(sum(gmv) FILTER (WHERE NOT post), 0)               AS pre_gmv,
  -- post: night
  count(*)        FILTER (WHERE post AND is_night)            AS night_orders,
  coalesce(sum(gmv) FILTER (WHERE post AND is_night), 0)      AS night_gmv,
  coalesce(sum(variable_cm) FILTER (WHERE post AND is_night), 0)         AS night_var_cm,
  coalesce(sum(contribution_margin) FILTER (WHERE post AND is_night), 0) AS night_cm,
  -- post: day
  count(*)        FILTER (WHERE post AND NOT is_night)        AS day_orders,
  coalesce(sum(gmv) FILTER (WHERE post AND NOT is_night), 0)  AS day_gmv,
  coalesce(sum(variable_cm) FILTER (WHERE post AND NOT is_night), 0) AS day_var_cm,
  -- post: total
  count(*)        FILTER (WHERE post)                         AS post_orders,
  coalesce(sum(variable_cm) FILTER (WHERE post), 0)           AS post_var_cm
FROM experiment e
JOIN customers c USING (customer_id)
LEFT JOIN oe USING (customer_id)
GROUP BY ALL;

-- Weekly night orders per assigned user, for the novelty check
CREATE OR REPLACE TABLE exp_weekly AS
SELECT e.experiment_group, w.week_start,
       count(o.order_id) AS night_orders,
       count(DISTINCT o.customer_id) AS night_buyers,
       any_value(g.n_users) AS users,
       count(o.order_id) / any_value(g.n_users) AS night_orders_per_user
FROM experiment e
JOIN (SELECT experiment_group, count(*) AS n_users FROM experiment GROUP BY 1) g USING (experiment_group)
CROSS JOIN (SELECT DISTINCT week_start FROM order_economics WHERE week_start >= DATE '2026-09-28') w
LEFT JOIN order_economics o ON o.customer_id = e.customer_id AND o.week_start = w.week_start AND o.is_night
GROUP BY 1, 2 ORDER BY 2, 1;

-- Quick look
SELECT experiment_group, count(*) users,
       avg(pre_orders) pre_orders, avg((night_orders > 0)::INT) night_conv,
       avg(night_orders) night_freq, sum(night_gmv)/sum(night_orders) night_aov,
       avg(night_var_cm) night_var_cm_per_user, avg(day_orders) day_orders,
       avg(post_var_cm) total_var_cm_per_user
FROM exp_users GROUP BY 1;

-- R9: build hop.analytics.r9_mix_shift (delivered orders only)
-- month STRING yyyy-MM (2026-07 / 2026-08), delivery_class STRING (instant | standard | all),
-- delivered_orders BIGINT, avg_actual_minutes DOUBLE.
-- One row per month per class, plus one 'all' row per month.

CREATE OR REPLACE TABLE hop.analytics.r9_mix_shift (
  month STRING,
  delivery_class STRING,
  delivered_orders BIGINT,
  avg_actual_minutes DOUBLE
);

INSERT INTO hop.analytics.r9_mix_shift
WITH delivered AS (
  SELECT
    substring(cast(placed_date_key AS string), 1, 6) AS ym,
    delivery_class,
    actual_minutes
  FROM hop.analytics.fact_orders
  WHERE status = 'delivered'
),
per_class AS (
  SELECT
    concat(substring(ym, 1, 4), '-', substring(ym, 5, 2)) AS month,
    delivery_class,
    count(*) AS delivered_orders,
    round(avg(actual_minutes), 2) AS avg_actual_minutes,
    1 AS sort_all
  FROM delivered
  WHERE ym IN ('202607', '202608')
  GROUP BY ym, delivery_class
),
all_rows AS (
  SELECT
    concat(substring(ym, 1, 4), '-', substring(ym, 5, 2)) AS month,
    'all' AS delivery_class,
    count(*) AS delivered_orders,
    round(avg(actual_minutes), 2) AS avg_actual_minutes,
    0 AS sort_all
  FROM delivered
  WHERE ym IN ('202607', '202608')
  GROUP BY ym
)
SELECT month, delivery_class, cast(delivered_orders AS BIGINT), avg_actual_minutes
FROM (
  SELECT * FROM per_class
  UNION ALL
  SELECT * FROM all_rows
)
ORDER BY month, sort_all, delivery_class;

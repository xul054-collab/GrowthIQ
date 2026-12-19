-- GrowthIQ analysis 03 | Repeat purchase behaviour
-- Business question: how many buyers come back, how fast, and how much of revenue comes from repeat buyers?
-- Caveat (printed in the output): buyers who first ordered late in January had little time to repeat (right-censoring).
WITH buyers AS (
  SELECT user_key,
         COUNT(*)                         AS n_orders,
         MIN(order_ts)                    AS first_order_ts,
         SUM(revenue_usd)                 AS revenue
  FROM `growthiq-518204.growthiq_ga4.fct_orders`
  GROUP BY user_key
), second_orders AS (
  SELECT user_key, days_since_prev_order AS days_to_second
  FROM `growthiq-518204.growthiq_ga4.fct_orders`
  WHERE order_no = 2
)
SELECT 'orders_per_buyer' AS section,
       IF(n_orders >= 5, '5+', CAST(n_orders AS STRING)) AS bucket,
       COUNT(*) AS n,
       ROUND(SUM(revenue), 2) AS value
FROM buyers GROUP BY bucket
UNION ALL
SELECT 'days_to_second_order',
       CASE WHEN days_to_second < 1  THEN '0: same day'
            WHEN days_to_second <= 7  THEN '1: 1-7 days'
            WHEN days_to_second <= 30 THEN '2: 8-30 days'
            ELSE '3: 31+ days' END,
       COUNT(*),
       ROUND(APPROX_QUANTILES(days_to_second, 2)[OFFSET(1)], 2)          -- median days inside the bucket
FROM second_orders GROUP BY 2
UNION ALL
SELECT 'repeat_rate_by_first_order_month',
       FORMAT_TIMESTAMP('%Y-%m', first_order_ts),
       COUNT(*),
       ROUND(COUNTIF(n_orders >= 2) / COUNT(*), 4)
FROM buyers GROUP BY 2
UNION ALL
SELECT 'overall', 'repeat buyers / revenue share', COUNTIF(n_orders >= 2),
       ROUND(SUM(IF(n_orders >= 2, revenue, 0)) / SUM(revenue), 4)
FROM buyers
UNION ALL
SELECT 'overall', 'buyers / repeat rate', COUNT(*), ROUND(COUNTIF(n_orders >= 2) / COUNT(*), 4)
FROM buyers
ORDER BY section, bucket;

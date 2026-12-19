-- GrowthIQ analysis checks | invariants every analysis above must satisfy (0 = PASS)
WITH cohort0 AS (
  SELECT COUNT(DISTINCT u.user_key) AS n
  FROM `growthiq-518204.growthiq_ga4.dim_user` u
  JOIN `growthiq-518204.growthiq_ga4.fct_sessions` s
    ON s.user_key = u.user_key
   AND DATE_TRUNC(PARSE_DATE('%Y%m%d', CAST(s.date_key AS STRING)), WEEK(MONDAY)) = u.cohort_week
), checks AS (
  SELECT 'cohort: users active in their cohort week = all users' AS test,
         ABS((SELECT n FROM cohort0) - (SELECT COUNT(*) FROM `growthiq-518204.growthiq_ga4.dim_user`)) AS failures
  UNION ALL SELECT 'rfm: one row per buyer',
         ABS((SELECT COUNT(*) FROM `growthiq-518204.growthiq_ga4.mart_user_rfm`)
           - (SELECT COUNT(DISTINCT user_key) FROM `growthiq-518204.growthiq_ga4.fct_orders`))
  UNION ALL SELECT 'rfm: monetary sums to order revenue (cents)',
         CAST(ABS(ROUND((SELECT SUM(monetary) FROM `growthiq-518204.growthiq_ga4.mart_user_rfm`)
           - (SELECT SUM(revenue_usd) FROM `growthiq-518204.growthiq_ga4.fct_orders`), 2)) * 100 AS INT64)
  UNION ALL SELECT 'rfm: scores within range / segment not null',
         (SELECT COUNTIF(r_score NOT BETWEEN 1 AND 5 OR m_score NOT BETWEEN 1 AND 5 OR f_score NOT BETWEEN 1 AND 3 OR rfm_segment IS NULL)
          FROM `growthiq-518204.growthiq_ga4.mart_user_rfm`)
  UNION ALL SELECT 'funnel/channel: inner joins to dim_channel + dim_device keep every session',
         ABS((SELECT COUNT(*) FROM `growthiq-518204.growthiq_ga4.fct_sessions` f
              JOIN `growthiq-518204.growthiq_ga4.dim_channel` USING (channel_key)
              JOIN `growthiq-518204.growthiq_ga4.dim_device` USING (device_key))
           - (SELECT COUNT(*) FROM `growthiq-518204.growthiq_ga4.fct_sessions`))
  UNION ALL SELECT 'product: order_items revenue by product sums to order_items total (cents)',
         CAST(ABS(ROUND((SELECT SUM(r) FROM (SELECT SUM(item_revenue_usd) r FROM `growthiq-518204.growthiq_ga4.fct_order_items` GROUP BY product_key))
           - (SELECT SUM(item_revenue_usd) FROM `growthiq-518204.growthiq_ga4.fct_order_items`), 2)) * 100 AS INT64)
  UNION ALL SELECT 'info: item revenue vs order revenue gap (USD, obfuscation)',
         CAST(ROUND((SELECT SUM(revenue_usd) FROM `growthiq-518204.growthiq_ga4.fct_orders`)
           - (SELECT SUM(IFNULL(item_revenue_usd, 0)) FROM `growthiq-518204.growthiq_ga4.fct_order_items`)) AS INT64)
)
SELECT test, failures,
       CASE WHEN failures IS NULL THEN 'FAIL (null)' WHEN failures = 0 THEN 'PASS'
            WHEN STARTS_WITH(test, 'info') THEN 'INFO' ELSE 'FAIL' END AS status
FROM checks ORDER BY status, test;

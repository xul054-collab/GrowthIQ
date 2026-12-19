-- GrowthIQ data tests (BigQuery). One row per test: failures = number of offending rows; 0 = PASS.
-- Categories: uniqueness (PK), not-null, referential integrity (FK -> dim), reconciliation (model vs source), consistency.
WITH
src AS (SELECT COUNT(*) AS n_events,
               COUNTIF(event_name = 'purchase') AS n_purchase_events
        FROM `growthiq-518204.growthiq_ga4.stg_events`),
tests AS (
  -- ===== volume / non-empty (guards against silently empty tables) =====
  SELECT 'volume: stg_events rows = public source rows' AS test,
         ABS((SELECT COUNT(*) FROM `growthiq-518204.growthiq_ga4.stg_events`)
           - (SELECT COUNT(*) FROM `bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`
              WHERE _TABLE_SUFFIX BETWEEN '20201101' AND '20210131')) AS failures
  UNION ALL SELECT 'volume: fct_sessions not empty', IF((SELECT COUNT(*) FROM `growthiq-518204.growthiq_ga4.fct_sessions`) > 0, 0, 1)
  UNION ALL SELECT 'volume: fct_orders not empty', IF((SELECT COUNT(*) FROM `growthiq-518204.growthiq_ga4.fct_orders`) > 0, 0, 1)
  UNION ALL SELECT 'volume: fct_order_items not empty', IF((SELECT COUNT(*) FROM `growthiq-518204.growthiq_ga4.fct_order_items`) > 0, 0, 1)
  UNION ALL SELECT 'volume: dim_date has 92 days', ABS((SELECT COUNT(*) FROM `growthiq-518204.growthiq_ga4.dim_date`) - 92)
  -- ===== uniqueness =====
  UNION ALL SELECT 'unique: fct_sessions.session_key', COUNT(*) - COUNT(DISTINCT session_key) AS failures FROM `growthiq-518204.growthiq_ga4.fct_sessions`
  UNION ALL SELECT 'unique: fct_orders.order_key', COUNT(*) - COUNT(DISTINCT order_key) FROM `growthiq-518204.growthiq_ga4.fct_orders`
  UNION ALL SELECT 'unique: fct_order_items.order_item_key', COUNT(*) - COUNT(DISTINCT order_item_key) FROM `growthiq-518204.growthiq_ga4.fct_order_items`
  UNION ALL SELECT 'unique: fct_product_funnel_monthly (month,product,step)',
                   COUNT(*) - COUNT(DISTINCT CONCAT(CAST(month_date_key AS STRING), '|', product_key, '|', funnel_step)) FROM `growthiq-518204.growthiq_ga4.fct_product_funnel_monthly`
  UNION ALL SELECT 'unique: dim_user.user_key', COUNT(*) - COUNT(DISTINCT user_key) FROM `growthiq-518204.growthiq_ga4.dim_user`
  UNION ALL SELECT 'unique: dim_date.date_key', COUNT(*) - COUNT(DISTINCT date_key) FROM `growthiq-518204.growthiq_ga4.dim_date`
  UNION ALL SELECT 'unique: dim_channel.channel_key', COUNT(*) - COUNT(DISTINCT channel_key) FROM `growthiq-518204.growthiq_ga4.dim_channel`
  UNION ALL SELECT 'unique: dim_product.product_key', COUNT(*) - COUNT(DISTINCT product_key) FROM `growthiq-518204.growthiq_ga4.dim_product`
  UNION ALL SELECT 'unique: dim_device.device_key', COUNT(*) - COUNT(DISTINCT device_key) FROM `growthiq-518204.growthiq_ga4.dim_device`
  UNION ALL SELECT 'unique: dim_geo.geo_key', COUNT(*) - COUNT(DISTINCT geo_key) FROM `growthiq-518204.growthiq_ga4.dim_geo`
  -- ===== not null =====
  UNION ALL SELECT 'not_null: fct_sessions keys', COUNTIF(session_key IS NULL OR user_key IS NULL OR date_key IS NULL OR channel_key IS NULL OR device_key IS NULL OR geo_key IS NULL) FROM `growthiq-518204.growthiq_ga4.fct_sessions`
  UNION ALL SELECT 'not_null: fct_orders keys + revenue', COUNTIF(order_key IS NULL OR user_key IS NULL OR date_key IS NULL OR revenue_usd IS NULL) FROM `growthiq-518204.growthiq_ga4.fct_orders`
  -- ===== referential integrity (every FK exists in its dimension) =====
  UNION ALL SELECT 'fk: fct_sessions.user_key -> dim_user', COUNT(*) FROM `growthiq-518204.growthiq_ga4.fct_sessions` f LEFT JOIN `growthiq-518204.growthiq_ga4.dim_user` d USING (user_key) WHERE d.user_key IS NULL
  UNION ALL SELECT 'fk: fct_sessions.date_key -> dim_date', COUNT(*) FROM `growthiq-518204.growthiq_ga4.fct_sessions` f LEFT JOIN `growthiq-518204.growthiq_ga4.dim_date` d USING (date_key) WHERE d.date_key IS NULL
  UNION ALL SELECT 'fk: fct_sessions.channel_key -> dim_channel', COUNT(*) FROM `growthiq-518204.growthiq_ga4.fct_sessions` f LEFT JOIN `growthiq-518204.growthiq_ga4.dim_channel` d USING (channel_key) WHERE d.channel_key IS NULL
  UNION ALL SELECT 'fk: fct_orders.session_key -> fct_sessions', COUNT(*) FROM `growthiq-518204.growthiq_ga4.fct_orders` o LEFT JOIN `growthiq-518204.growthiq_ga4.fct_sessions` s USING (session_key) WHERE s.session_key IS NULL
  UNION ALL SELECT 'fk: fct_order_items.order_key -> fct_orders', COUNT(*) FROM `growthiq-518204.growthiq_ga4.fct_order_items` i LEFT JOIN `growthiq-518204.growthiq_ga4.fct_orders` o USING (order_key) WHERE o.order_key IS NULL
  UNION ALL SELECT 'fk: fct_order_items.product_key -> dim_product', COUNT(*) FROM `growthiq-518204.growthiq_ga4.fct_order_items` i LEFT JOIN `growthiq-518204.growthiq_ga4.dim_product` p USING (product_key) WHERE p.product_key IS NULL
  UNION ALL SELECT 'fk: fct_product_funnel_monthly.product_key -> dim_product', COUNT(*) FROM `growthiq-518204.growthiq_ga4.fct_product_funnel_monthly` f LEFT JOIN `growthiq-518204.growthiq_ga4.dim_product` p USING (product_key) WHERE p.product_key IS NULL
  UNION ALL SELECT 'fk: fct_product_funnel_monthly.month_date_key -> dim_date', COUNT(*) FROM `growthiq-518204.growthiq_ga4.fct_product_funnel_monthly` f LEFT JOIN `growthiq-518204.growthiq_ga4.dim_date` d ON d.date_key = f.month_date_key WHERE d.date_key IS NULL
  -- ===== reconciliation with the source =====
  UNION ALL SELECT 'reconcile: SUM(fct_sessions.n_events) = source events', ABS((SELECT SUM(n_events) FROM `growthiq-518204.growthiq_ga4.fct_sessions`) - (SELECT n_events FROM src))
  UNION ALL SELECT 'reconcile: SUM(fct_sessions.n_orders) = COUNT(fct_orders)', ABS((SELECT SUM(n_orders) FROM `growthiq-518204.growthiq_ga4.fct_sessions`) - (SELECT COUNT(*) FROM `growthiq-518204.growthiq_ga4.fct_orders`))
  UNION ALL SELECT 'reconcile: session revenue = order revenue (cents)', CAST(ABS(ROUND((SELECT SUM(revenue_usd) FROM `growthiq-518204.growthiq_ga4.fct_sessions`) - (SELECT SUM(revenue_usd) FROM `growthiq-518204.growthiq_ga4.fct_orders`), 2)) * 100 AS INT64)
  UNION ALL SELECT 'reconcile: dim_user rows = distinct users in source', ABS((SELECT COUNT(*) FROM `growthiq-518204.growthiq_ga4.dim_user`) - (SELECT COUNT(DISTINCT user_pseudo_id) FROM `growthiq-518204.growthiq_ga4.stg_events`))
  -- ===== consistency (informational: obfuscated data may legitimately fail; reported, not hidden) =====
  UNION ALL SELECT 'consistency: sessions with >1 device or country', COUNT(*) FROM (
      SELECT user_pseudo_id, ga_session_id FROM `growthiq-518204.growthiq_ga4.stg_events`
      GROUP BY 1, 2 HAVING COUNT(DISTINCT device_category) > 1 OR COUNT(DISTINCT country) > 1)
  UNION ALL SELECT 'consistency: sessions with >1 source or medium (model: first pair)', COUNT(*) FROM (
      SELECT user_pseudo_id, ga_session_id FROM `growthiq-518204.growthiq_ga4.stg_events`
      GROUP BY 1, 2 HAVING COUNT(DISTINCT event_source) > 1 OR COUNT(DISTINCT event_medium) > 1)
  UNION ALL SELECT 'consistency: users with >1 first-user source/medium (model: earliest)', COUNT(*) FROM (
      SELECT user_pseudo_id FROM `growthiq-518204.growthiq_ga4.stg_events`
      GROUP BY 1 HAVING COUNT(DISTINCT first_user_source) > 1 OR COUNT(DISTINCT first_user_medium) > 1)
  UNION ALL SELECT 'consistency: orders where item quantity != order total_item_quantity', COUNT(*) FROM (
      SELECT o.order_key FROM `growthiq-518204.growthiq_ga4.fct_orders` o
      JOIN `growthiq-518204.growthiq_ga4.fct_order_items` i USING (order_key)
      GROUP BY o.order_key, o.total_item_quantity HAVING SUM(i.quantity) != ANY_VALUE(o.total_item_quantity))
  UNION ALL SELECT 'consistency: orders where item revenue != order revenue (>$1, obfuscation)', COUNT(*) FROM (
      SELECT o.order_key FROM `growthiq-518204.growthiq_ga4.fct_orders` o
      JOIN `growthiq-518204.growthiq_ga4.fct_order_items` i USING (order_key)
      GROUP BY o.order_key, o.revenue_usd HAVING ABS(SUM(IFNULL(i.item_revenue_usd, 0)) - ANY_VALUE(o.revenue_usd)) > 1)
  UNION ALL SELECT 'consistency: orders with no item rows', COUNT(*) FROM `growthiq-518204.growthiq_ga4.fct_orders` o
      LEFT JOIN `growthiq-518204.growthiq_ga4.fct_order_items` i USING (order_key) WHERE i.order_key IS NULL
)
SELECT test, failures,
       CASE WHEN failures IS NULL THEN 'FAIL (null)'
            WHEN failures = 0 THEN 'PASS'
            WHEN STARTS_WITH(test, 'consistency') THEN 'WARN (documented)'
            ELSE 'FAIL' END AS status
FROM tests
ORDER BY CASE WHEN STARTS_WITH(status, 'FAIL') THEN 0 WHEN STARTS_WITH(status, 'WARN') THEN 1 ELSE 2 END, test;

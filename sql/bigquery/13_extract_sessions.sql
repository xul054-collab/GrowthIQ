-- GrowthIQ console extract: one row per session. Split into chunks by {k} (0..{N}-1) to stay under the 10 MB local-download limit.
WITH ev AS (
  SELECT
    user_pseudo_id,
    (SELECT value.int_value FROM UNNEST(event_params) WHERE key = 'ga_session_id') AS sid,
    (SELECT value.int_value FROM UNNEST(event_params) WHERE key = 'ga_session_number') AS sn,
    (SELECT value.string_value FROM UNNEST(event_params) WHERE key = 'source') AS esrc,
    (SELECT value.string_value FROM UNNEST(event_params) WHERE key = 'medium') AS emed,
    event_name, event_timestamp, event_date,
    traffic_source.source AS fsrc, traffic_source.medium AS fmed,
    device.category AS dev, geo.country AS country,
    ecommerce.purchase_revenue_in_usd AS rev, ecommerce.transaction_id AS txn
  FROM `bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`
  WHERE _TABLE_SUFFIX BETWEEN '20201101' AND '20210131'
    AND MOD(ABS(FARM_FINGERPRINT(user_pseudo_id)), {N}) = {k}
), ev2 AS (
  SELECT *,
    event_name = 'purchase' AND txn IS NOT NULL AND txn != '(not set)' AS valid_txn,
    ROW_NUMBER() OVER (PARTITION BY user_pseudo_id, txn, event_name ORDER BY event_timestamp) AS rn
  FROM ev
)
SELECT
  user_pseudo_id, sid AS ga_session_id, MAX(sn) AS ga_session_number,
  MIN(event_date) AS session_date, MIN(event_timestamp) AS start_us, MAX(event_timestamp) AS end_us,
  COUNT(*) AS n_events, COUNTIF(event_name = 'page_view') AS n_page_view,
  MAX(IF(event_name = 'view_item', 1, 0)) AS has_view_item,
  MAX(IF(event_name = 'add_to_cart', 1, 0)) AS has_add_to_cart,
  MAX(IF(event_name = 'begin_checkout', 1, 0)) AS has_begin_checkout,
  MAX(IF(event_name = 'add_payment_info', 1, 0)) AS has_add_payment_info,
  MAX(IF(event_name = 'purchase', 1, 0)) AS has_purchase,
  COUNTIF(valid_txn AND rn = 1) AS n_orders,
  ROUND(SUM(IF(valid_txn AND rn = 1, rev, 0)), 2) AS revenue_usd,
  ANY_VALUE(fsrc) AS first_user_source, ANY_VALUE(fmed) AS first_user_medium,
  MAX(esrc) AS session_source, MAX(emed) AS session_medium,
  ANY_VALUE(dev) AS device_category, ANY_VALUE(country) AS country
FROM ev2
GROUP BY user_pseudo_id, sid

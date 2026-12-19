-- GrowthIQ console extract: purchase events (one row per purchase event; dedup done in Python)
SELECT
  user_pseudo_id,
  (SELECT value.int_value FROM UNNEST(event_params) WHERE key = 'ga_session_id') AS ga_session_id,
  event_timestamp AS event_ts_us,
  event_date,
  ecommerce.transaction_id AS transaction_id,
  ecommerce.purchase_revenue_in_usd AS purchase_revenue_usd,
  ecommerce.total_item_quantity AS total_item_quantity,
  ecommerce.unique_items AS unique_items,
  traffic_source.source AS first_user_source,
  traffic_source.medium AS first_user_medium,
  device.category AS device_category,
  geo.country AS country
FROM `bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`
WHERE _TABLE_SUFFIX BETWEEN '20201101' AND '20210131'
  AND event_name = 'purchase'
ORDER BY event_ts_us

-- GrowthIQ console extract: items inside purchase events
SELECT
  user_pseudo_id,
  event_timestamp AS event_ts_us,
  ecommerce.transaction_id AS transaction_id,
  it.item_id, it.item_name, it.item_brand, it.item_category,
  it.price_in_usd, it.quantity, it.item_revenue_in_usd
FROM `bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`, UNNEST(items) AS it
WHERE _TABLE_SUFFIX BETWEEN '20201101' AND '20210131'
  AND event_name = 'purchase'
ORDER BY event_ts_us

-- GrowthIQ console extract: item x month x ecommerce step aggregate
SELECT
  FORMAT_DATE('%Y-%m', PARSE_DATE('%Y%m%d', event_date)) AS month,
  it.item_id, ANY_VALUE(it.item_name) AS item_name, ANY_VALUE(it.item_category) AS item_category,
  ANY_VALUE(it.item_brand) AS item_brand,
  event_name,
  COUNT(*) AS n_event_items,
  COUNT(DISTINCT user_pseudo_id) AS n_users,
  SUM(it.quantity) AS quantity,
  SUM(it.item_revenue_in_usd) AS item_revenue_usd
FROM `bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`, UNNEST(items) AS it
WHERE _TABLE_SUFFIX BETWEEN '20201101' AND '20210131'
  AND event_name IN ('view_item', 'add_to_cart', 'begin_checkout', 'purchase')
GROUP BY month, it.item_id, event_name

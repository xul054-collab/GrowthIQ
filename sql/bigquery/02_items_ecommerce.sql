-- GrowthIQ | item-level ecommerce events (view_item / add_to_cart / begin_checkout / purchase)
-- One row per (event x item). Revenue fields are as reported by GA4; obfuscation may limit consistency.

SELECT
  user_pseudo_id,
  PARSE_DATE('%Y%m%d', event_date)  AS event_date,
  TIMESTAMP_MICROS(event_timestamp) AS event_ts,
  event_name,
  (SELECT value.int_value FROM UNNEST(event_params) WHERE key = 'ga_session_id') AS ga_session_id,
  ecommerce.transaction_id          AS transaction_id,
  it.item_id,
  it.item_name,
  it.item_brand,
  it.item_category,
  it.item_variant,
  it.price_in_usd,
  it.quantity,
  it.item_revenue_in_usd,
  it.coupon,
  it.promotion_name
FROM `bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`,
     UNNEST(items) AS it
WHERE _TABLE_SUFFIX BETWEEN '20201101' AND '20210131'
  AND event_name IN ('view_item', 'add_to_cart', 'begin_checkout', 'add_payment_info', 'purchase');

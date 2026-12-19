-- GrowthIQ star schema | 10 staging: flatten the GA4 export once, so every downstream model reads a small typed table
-- Grain: stg_events = 1 row per raw event; stg_purchase_items = 1 row per item inside a purchase event.

-- NOTE: no PARTITION BY on purpose. BigQuery Sandbox applies a 60-day partition expiration, so date partitions from 2020
-- would be deleted immediately (found by the row-count test below). Clustering gives most of the pruning benefit here.
DROP TABLE IF EXISTS `growthiq-518204.growthiq_ga4.stg_events`;  -- a table cannot be replaced with a different partitioning spec
CREATE OR REPLACE TABLE `growthiq-518204.growthiq_ga4.stg_events`
CLUSTER BY user_pseudo_id, event_name
AS
SELECT
  PARSE_DATE('%Y%m%d', event_date)  AS event_date,
  TIMESTAMP_MICROS(event_timestamp) AS event_ts,
  event_name,
  user_pseudo_id,
  (SELECT value.int_value    FROM UNNEST(event_params) WHERE key = 'ga_session_id')     AS ga_session_id,
  (SELECT value.int_value    FROM UNNEST(event_params) WHERE key = 'ga_session_number') AS ga_session_number,
  (SELECT value.string_value FROM UNNEST(event_params) WHERE key = 'source')            AS event_source,
  (SELECT value.string_value FROM UNNEST(event_params) WHERE key = 'medium')            AS event_medium,
  traffic_source.source             AS first_user_source,
  traffic_source.medium             AS first_user_medium,
  device.category                   AS device_category,
  geo.country                       AS country,
  ecommerce.transaction_id          AS transaction_id,
  ecommerce.purchase_revenue_in_usd AS purchase_revenue_usd,
  ecommerce.total_item_quantity     AS total_item_quantity,
  ecommerce.unique_items            AS unique_items
FROM `bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`
WHERE _TABLE_SUFFIX BETWEEN '20201101' AND '20210131';

CREATE OR REPLACE TABLE `growthiq-518204.growthiq_ga4.stg_event_items` AS
SELECT
  PARSE_DATE('%Y%m%d', event_date)  AS event_date,
  TIMESTAMP_MICROS(event_timestamp) AS event_ts,
  event_name,
  user_pseudo_id,
  ecommerce.transaction_id AS transaction_id,
  it.item_id, it.item_name, it.item_brand, it.item_category,
  it.price_in_usd, it.quantity, it.item_revenue_in_usd
FROM `bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`, UNNEST(items) AS it
WHERE _TABLE_SUFFIX BETWEEN '20201101' AND '20210131'
  AND event_name IN ('view_item', 'add_to_cart', 'begin_checkout', 'purchase');

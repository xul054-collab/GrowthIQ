-- GrowthIQ | cheap profiling query: real row counts, users, sessions, event mix, placeholder rates.
-- Run this first (small scan) to see the true size before pulling full tables.

WITH ev AS (
  SELECT
    user_pseudo_id,
    event_name,
    (SELECT value.int_value FROM UNNEST(event_params) WHERE key = 'ga_session_id') AS ga_session_id,
    traffic_source.source AS src,
    device.category       AS device_category,
    geo.country           AS country,
    ecommerce.transaction_id AS transaction_id
  FROM `bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`
  WHERE _TABLE_SUFFIX BETWEEN '20201101' AND '20210131'
)
SELECT
  COUNT(*)                                                   AS n_events,
  COUNT(DISTINCT user_pseudo_id)                             AS n_users,
  COUNT(DISTINCT CONCAT(user_pseudo_id, '-', CAST(ga_session_id AS STRING))) AS n_sessions,
  COUNTIF(event_name = 'view_item')                          AS n_view_item,
  COUNTIF(event_name = 'add_to_cart')                        AS n_add_to_cart,
  COUNTIF(event_name = 'begin_checkout')                     AS n_begin_checkout,
  COUNTIF(event_name = 'purchase')                           AS n_purchase,
  COUNT(DISTINCT IF(event_name = 'purchase', transaction_id, NULL)) AS n_distinct_transactions,
  SAFE_DIVIDE(COUNTIF(ga_session_id IS NULL), COUNT(*))      AS pct_missing_session_id,
  SAFE_DIVIDE(COUNTIF(src IN ('<Other>', '(data deleted)') OR src IS NULL OR src = ''), COUNT(*)) AS pct_placeholder_source,
  SAFE_DIVIDE(COUNTIF(country IS NULL OR country = '' OR country = '(not set)'), COUNT(*))        AS pct_missing_country,
  SAFE_DIVIDE(COUNTIF(event_name = 'purchase' AND (transaction_id IS NULL OR transaction_id = '(not set)')),
              NULLIF(COUNTIF(event_name = 'purchase'), 0))  AS pct_purchase_without_txn_id
FROM ev;

-- GrowthIQ | GA4 obfuscated sample ecommerce -> event-level flat table
-- Source: bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*  (2020-11-01 .. 2021-01-31)
-- Run a DRY RUN first; scripts/03_fetch_ga4_bigquery.py does this automatically and caps billed bytes.
-- Placeholder values (<Other>, NULL, '') are KEPT here and handled in Python cleaning, not silently dropped.

WITH base AS (
  SELECT
    user_pseudo_id,
    PARSE_DATE('%Y%m%d', event_date)                               AS event_date,
    TIMESTAMP_MICROS(event_timestamp)                              AS event_ts,
    event_name,
    (SELECT value.int_value    FROM UNNEST(event_params) WHERE key = 'ga_session_id')     AS ga_session_id,
    (SELECT value.int_value    FROM UNNEST(event_params) WHERE key = 'ga_session_number') AS ga_session_number,
    (SELECT value.string_value FROM UNNEST(event_params) WHERE key = 'page_location')     AS page_location,
    -- user-level first-touch acquisition (GA4 traffic_source = first user source)
    traffic_source.source   AS first_user_source,
    traffic_source.medium   AS first_user_medium,
    traffic_source.name     AS first_user_campaign,
    -- event-scoped source/medium (present on some events)
    (SELECT value.string_value FROM UNNEST(event_params) WHERE key = 'source') AS event_source,
    (SELECT value.string_value FROM UNNEST(event_params) WHERE key = 'medium') AS event_medium,
    device.category              AS device_category,
    device.operating_system      AS device_os,
    device.web_info.browser      AS browser,
    geo.country                  AS country,
    geo.region                   AS region,
    geo.city                     AS city,
    ecommerce.transaction_id     AS transaction_id,
    ecommerce.purchase_revenue_in_usd AS purchase_revenue_usd,
    ecommerce.total_item_quantity     AS total_item_quantity,
    ARRAY_LENGTH(items)               AS n_items
  FROM `bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`
  WHERE _TABLE_SUFFIX BETWEEN '20201101' AND '20210131'
)
SELECT
  *,
  -- unique session key: GA4 session ids are only unique per user
  CONCAT(user_pseudo_id, '-', CAST(ga_session_id AS STRING)) AS session_key,
  -- event order inside session (window function)
  ROW_NUMBER() OVER (PARTITION BY user_pseudo_id, ga_session_id ORDER BY event_ts) AS event_seq_in_session
FROM base;

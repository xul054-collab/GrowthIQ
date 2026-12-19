-- GrowthIQ star schema | 30 dimensions (built from the facts so every key used by a fact exists in its dimension)

-- ---------- dim_date: 1 row per calendar day ----------
CREATE OR REPLACE TABLE `growthiq-518204.growthiq_ga4.dim_date` AS
SELECT
  CAST(FORMAT_DATE('%Y%m%d', d) AS INT64)        AS date_key,
  d                                              AS date,
  EXTRACT(YEAR FROM d)                           AS year,
  EXTRACT(MONTH FROM d)                          AS month_num,
  FORMAT_DATE('%Y-%m', d)                        AS year_month,
  FORMAT_DATE('%b %Y', d)                        AS month_name,
  DATE_TRUNC(d, WEEK(MONDAY))                    AS week_start,
  EXTRACT(ISOWEEK FROM d)                        AS iso_week,
  EXTRACT(DAYOFWEEK FROM d)                      AS day_of_week,      -- 1 = Sunday
  FORMAT_DATE('%a', d)                           AS day_name,
  IF(EXTRACT(DAYOFWEEK FROM d) IN (1, 7), 1, 0)  AS is_weekend,
  CASE d
    WHEN DATE '2020-11-26' THEN 'Thanksgiving'
    WHEN DATE '2020-11-27' THEN 'Black Friday'
    WHEN DATE '2020-11-30' THEN 'Cyber Monday'
    WHEN DATE '2020-12-24' THEN 'Christmas Eve'
    WHEN DATE '2020-12-25' THEN 'Christmas Day'
    WHEN DATE '2020-12-31' THEN "New Year's Eve"
    WHEN DATE '2021-01-01' THEN "New Year's Day"
  END                                            AS retail_event
FROM UNNEST(GENERATE_DATE_ARRAY('2020-11-01', '2021-01-31')) AS d;

-- ---------- dim_channel: 1 row per raw (source / medium) pair seen in sessions ----------
CREATE OR REPLACE TABLE `growthiq-518204.growthiq_ga4.dim_channel` AS
WITH k AS (
  SELECT DISTINCT channel_key,
         SPLIT(channel_key, ' / ')[OFFSET(0)] AS source_raw,
         SPLIT(channel_key, ' / ')[OFFSET(1)] AS medium_raw
  FROM `growthiq-518204.growthiq_ga4.fct_sessions`
)
SELECT
  channel_key,
  source_raw,
  medium_raw,
  `growthiq-518204.growthiq_ga4.clean_label`(NULLIF(source_raw, '(not recorded)')) AS source,
  `growthiq-518204.growthiq_ga4.clean_label`(NULLIF(medium_raw, '(not recorded)')) AS medium,
  `growthiq-518204.growthiq_ga4.channel_group`(NULLIF(source_raw, '(not recorded)'),
                                               NULLIF(medium_raw, '(not recorded)')) AS channel_group,
  source_raw IN ('<Other>', '(data deleted)') OR medium_raw IN ('<Other>', '(data deleted)') AS is_obfuscated
FROM k;

-- ---------- dim_device / dim_geo ----------
CREATE OR REPLACE TABLE `growthiq-518204.growthiq_ga4.dim_device` AS
SELECT DISTINCT device_key, INITCAP(device_key) AS device_category FROM `growthiq-518204.growthiq_ga4.fct_sessions`;

CREATE OR REPLACE TABLE `growthiq-518204.growthiq_ga4.dim_geo` AS
SELECT DISTINCT geo_key, geo_key AS country FROM `growthiq-518204.growthiq_ga4.fct_sessions`;

-- ---------- dim_product: 1 row per item_id (most frequent name / category / brand) ----------
CREATE OR REPLACE TABLE `growthiq-518204.growthiq_ga4.dim_product` AS
WITH i AS (
  SELECT `growthiq-518204.growthiq_ga4.clean_label`(item_id) AS product_key,
         item_name, item_category, item_brand, price_in_usd
  FROM `growthiq-518204.growthiq_ga4.stg_event_items`
), named AS (
  SELECT product_key,
         APPROX_TOP_COUNT(item_name, 1)[SAFE_OFFSET(0)].value     AS item_name,
         APPROX_TOP_COUNT(item_category, 1)[SAFE_OFFSET(0)].value AS item_category,
         APPROX_TOP_COUNT(item_brand, 1)[SAFE_OFFSET(0)].value    AS item_brand,
         ROUND(AVG(price_in_usd), 2)                              AS avg_price_usd
  FROM i GROUP BY product_key
)
SELECT
  product_key,
  `growthiq-518204.growthiq_ga4.clean_label`(item_name)     AS item_name,
  `growthiq-518204.growthiq_ga4.clean_label`(item_category) AS item_category,
  `growthiq-518204.growthiq_ga4.clean_label`(item_brand)    AS item_brand,
  avg_price_usd
FROM named;

-- ---------- dim_user: 1 row per user_pseudo_id ----------
CREATE OR REPLACE TABLE `growthiq-518204.growthiq_ga4.dim_user` AS
WITH first_touch AS (
  -- traffic_source should be constant per user, but the obfuscated sample has ~42k users with several values:
  -- take the value on the user's EARLIEST event (deterministic, matches 'first user' semantics).
  SELECT user_pseudo_id,
         ARRAY_AGG(STRUCT(first_user_source AS src, first_user_medium AS med) ORDER BY event_ts LIMIT 1)[OFFSET(0)].src AS first_user_source,
         ARRAY_AGG(STRUCT(first_user_source AS src, first_user_medium AS med) ORDER BY event_ts LIMIT 1)[OFFSET(0)].med AS first_user_medium
  FROM `growthiq-518204.growthiq_ga4.stg_events`
  GROUP BY user_pseudo_id
), ranked AS (
  SELECT *,
         ROW_NUMBER() OVER (PARTITION BY user_key ORDER BY session_start, session_key) AS rn,
         COUNT(*)     OVER (PARTITION BY user_key)                                    AS n_sessions
  FROM `growthiq-518204.growthiq_ga4.fct_sessions`
), buyer AS (
  SELECT user_key, COUNT(*) AS n_orders, SUM(revenue_usd) AS lifetime_revenue_usd,
         MIN(date_key) AS first_order_date_key, MAX(date_key) AS last_order_date_key
  FROM `growthiq-518204.growthiq_ga4.fct_orders` GROUP BY user_key
)
SELECT
  r.user_key,
  r.date_key                                                       AS first_seen_date_key,
  DATE_TRUNC(PARSE_DATE('%Y%m%d', CAST(r.date_key AS STRING)), WEEK(MONDAY)) AS cohort_week,
  DATE_TRUNC(PARSE_DATE('%Y%m%d', CAST(r.date_key AS STRING)), MONTH)        AS cohort_month,
  r.device_key                                                     AS first_device,
  r.geo_key                                                        AS first_country,
  `growthiq-518204.growthiq_ga4.clean_label`(f.first_user_source)  AS first_user_source,
  `growthiq-518204.growthiq_ga4.clean_label`(f.first_user_medium)  AS first_user_medium,
  `growthiq-518204.growthiq_ga4.channel_group`(f.first_user_source, f.first_user_medium) AS first_user_channel_group,
  r.n_sessions,
  IFNULL(b.n_orders, 0)                                            AS n_orders,
  IFNULL(b.lifetime_revenue_usd, 0)                                AS lifetime_revenue_usd,
  b.first_order_date_key,
  b.last_order_date_key,
  IF(b.user_key IS NULL, 0, 1)                                     AS is_buyer
FROM ranked r
JOIN first_touch f ON f.user_pseudo_id = r.user_key
LEFT JOIN buyer b  ON b.user_key = r.user_key
WHERE r.rn = 1;

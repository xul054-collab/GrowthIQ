-- GrowthIQ star schema | 20 facts
-- fct_sessions          grain: 1 row per session            PK session_key = user_pseudo_id || '-' || ga_session_id
-- fct_orders            grain: 1 row per valid order        PK order_key   = user_pseudo_id || '-' || transaction_id
-- fct_order_items       grain: 1 row per order x product    PK order_item_key
-- fct_product_funnel_monthly grain: month x product x funnel step  PK (month_date_key, product_key, funnel_step)
-- Natural keys (readable, portable to Power BI); BigQuery is the single source of truth for every mart.

-- ---------- fct_sessions ----------
CREATE OR REPLACE TABLE `growthiq-518204.growthiq_ga4.fct_sessions`
CLUSTER BY user_key
AS
WITH ev AS (
  SELECT
    *,
    event_name = 'purchase' AND transaction_id IS NOT NULL AND transaction_id NOT IN ('(not set)', '') AS valid_txn,
    ROW_NUMBER() OVER (PARTITION BY user_pseudo_id, transaction_id, event_name ORDER BY event_ts) AS txn_rn
  FROM `growthiq-518204.growthiq_ga4.stg_events`
), s AS (
  SELECT
    user_pseudo_id,
    ga_session_id,
    MAX(ga_session_number)                              AS ga_session_number,
    MIN(event_date)                                     AS session_date,
    MIN(event_ts)                                       AS session_start,
    MAX(event_ts)                                       AS session_end,
    COUNT(*)                                            AS n_events,
    COUNTIF(event_name = 'page_view')                   AS n_page_views,
    MAX(IF(event_name = 'view_item', 1, 0))             AS has_view_item,
    MAX(IF(event_name = 'add_to_cart', 1, 0))           AS has_add_to_cart,
    MAX(IF(event_name = 'begin_checkout', 1, 0))        AS has_begin_checkout,
    MAX(IF(event_name = 'add_payment_info', 1, 0))      AS has_add_payment_info,
    MAX(IF(event_name = 'purchase', 1, 0))              AS has_purchase,
    COUNTIF(valid_txn AND txn_rn = 1)                   AS n_orders,
    ROUND(SUM(IF(valid_txn AND txn_rn = 1, purchase_revenue_usd, 0)), 2) AS revenue_usd,
    -- Session channel = FIRST recorded (source, medium) pair in time (GA4 convention).
    -- MAX(source)/MAX(medium) would mix pairs and pick 'shop.googlemerchandisestore.com' over 'google' alphabetically,
    -- mis-attributing ~65k sessions whose payment step re-tags them as a self-referral (see tests: consistency).
    ARRAY_AGG(IF(COALESCE(event_source, event_medium) IS NULL, NULL,
                 STRUCT(event_source AS src, event_medium AS med))
              IGNORE NULLS ORDER BY event_ts LIMIT 1)[SAFE_OFFSET(0)] AS first_touch,
    ANY_VALUE(device_category)                          AS device_category,
    ANY_VALUE(country)                                  AS country
  FROM ev
  GROUP BY user_pseudo_id, ga_session_id
)
SELECT
  CONCAT(user_pseudo_id, '-', CAST(ga_session_id AS STRING))           AS session_key,
  user_pseudo_id                                                       AS user_key,
  CAST(FORMAT_DATE('%Y%m%d', session_date) AS INT64)                   AS date_key,
  CONCAT(IFNULL(NULLIF(first_touch.src, ''), '(not recorded)'), ' / ',
         IFNULL(NULLIF(first_touch.med, ''), '(not recorded)'))        AS channel_key,
  `growthiq-518204.growthiq_ga4.clean_label`(device_category)          AS device_key,
  `growthiq-518204.growthiq_ga4.clean_label`(country)                  AS geo_key,
  ga_session_id,
  ga_session_number,
  IF(ga_session_number = 1, 1, 0)                                      AS is_first_session,
  session_start,
  session_end,
  TIMESTAMP_DIFF(session_end, session_start, MICROSECOND) / 1e6        AS duration_sec,
  n_events, n_page_views,
  has_view_item, has_add_to_cart, has_begin_checkout, has_add_payment_info, has_purchase,
  n_orders, revenue_usd
FROM s;

-- ---------- fct_orders ----------
CREATE OR REPLACE TABLE `growthiq-518204.growthiq_ga4.fct_orders` AS
WITH p AS (
  SELECT *,
         ROW_NUMBER() OVER (PARTITION BY user_pseudo_id, transaction_id ORDER BY event_ts) AS rn
  FROM `growthiq-518204.growthiq_ga4.stg_events`
  WHERE event_name = 'purchase'
    AND transaction_id IS NOT NULL AND transaction_id NOT IN ('(not set)', '')
), o AS (
  SELECT * FROM p WHERE rn = 1          -- drop duplicate reports of the same order
)
SELECT
  CONCAT(o.user_pseudo_id, '-', o.transaction_id)                       AS order_key,
  o.transaction_id,
  o.user_pseudo_id                                                      AS user_key,
  CONCAT(o.user_pseudo_id, '-', CAST(o.ga_session_id AS STRING))        AS session_key,
  CAST(FORMAT_DATE('%Y%m%d', o.event_date) AS INT64)                    AS date_key,
  s.channel_key, s.device_key, s.geo_key,                               -- inherited from the session (conformed dims)
  o.event_ts                                                            AS order_ts,
  o.purchase_revenue_usd                                                AS revenue_usd,
  o.total_item_quantity,
  o.unique_items,
  ROW_NUMBER() OVER (PARTITION BY o.user_pseudo_id ORDER BY o.event_ts) AS order_no,
  TIMESTAMP_DIFF(o.event_ts,
    LAG(o.event_ts) OVER (PARTITION BY o.user_pseudo_id ORDER BY o.event_ts), SECOND) / 86400 AS days_since_prev_order
FROM o
LEFT JOIN `growthiq-518204.growthiq_ga4.fct_sessions` s
  ON s.session_key = CONCAT(o.user_pseudo_id, '-', CAST(o.ga_session_id AS STRING));

-- ---------- fct_order_items ----------
-- Items are taken only from the purchase event that was kept as the order (same user, txn and timestamp).
CREATE OR REPLACE TABLE `growthiq-518204.growthiq_ga4.fct_order_items` AS
SELECT
  CONCAT(o.order_key, '|', `growthiq-518204.growthiq_ga4.clean_label`(i.item_id)) AS order_item_key,
  o.order_key,
  `growthiq-518204.growthiq_ga4.clean_label`(i.item_id)                  AS product_key,
  o.user_key,
  o.date_key,
  o.channel_key, o.device_key, o.geo_key,
  COUNT(*)                                                              AS n_lines,
  SUM(i.quantity)                                                       AS quantity,
  SUM(i.item_revenue_in_usd)                                            AS item_revenue_usd
FROM `growthiq-518204.growthiq_ga4.stg_event_items` i
JOIN `growthiq-518204.growthiq_ga4.fct_orders` o
  ON  i.user_pseudo_id = o.user_key
  AND i.transaction_id = o.transaction_id
  AND i.event_ts       = o.order_ts
WHERE i.event_name = 'purchase'
GROUP BY order_item_key, o.order_key, product_key, o.user_key, o.date_key, o.channel_key, o.device_key, o.geo_key;

-- ---------- fct_product_funnel_monthly ----------
CREATE OR REPLACE TABLE `growthiq-518204.growthiq_ga4.fct_product_funnel_monthly` AS
SELECT
  CAST(FORMAT_DATE('%Y%m%d', DATE_TRUNC(event_date, MONTH)) AS INT64)  AS month_date_key,
  `growthiq-518204.growthiq_ga4.clean_label`(item_id)                  AS product_key,
  event_name                                                           AS funnel_step,
  CASE event_name WHEN 'view_item' THEN 1 WHEN 'add_to_cart' THEN 2
                  WHEN 'begin_checkout' THEN 3 WHEN 'purchase' THEN 4 END AS funnel_step_order,
  COUNT(*)                                                             AS n_event_items,
  COUNT(DISTINCT user_pseudo_id)                                       AS n_users,
  SUM(quantity)                                                        AS quantity,
  SUM(item_revenue_in_usd)                                             AS item_revenue_usd
FROM `growthiq-518204.growthiq_ga4.stg_event_items`
GROUP BY month_date_key, product_key, funnel_step, funnel_step_order;

-- GrowthIQ | analysis queries (CTE + JOIN + window functions) on BigQuery directly.
-- Each block is independent; run one at a time.

-- ===== A. Session-level funnel by device =====
WITH ev AS (
  SELECT user_pseudo_id,
         (SELECT value.int_value FROM UNNEST(event_params) WHERE key='ga_session_id') AS sid,
         event_name, device.category AS device_category
  FROM `bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`
  WHERE _TABLE_SUFFIX BETWEEN '20201101' AND '20210131'
), s AS (
  SELECT user_pseudo_id, sid, ANY_VALUE(device_category) AS device_category,
         MAX(CAST(event_name='session_start'  AS INT64)) AS s_start,
         MAX(CAST(event_name='view_item'      AS INT64)) AS s_view,
         MAX(CAST(event_name='add_to_cart'    AS INT64)) AS s_cart,
         MAX(CAST(event_name='begin_checkout' AS INT64)) AS s_checkout,
         MAX(CAST(event_name='purchase'       AS INT64)) AS s_purchase
  FROM ev WHERE sid IS NOT NULL GROUP BY 1,2
)
SELECT device_category, COUNT(*) AS sessions,
       SUM(s_view) AS view_item, SUM(s_cart) AS add_to_cart,
       SUM(s_checkout) AS begin_checkout, SUM(s_purchase) AS purchase,
       SAFE_DIVIDE(SUM(s_purchase), COUNT(*)) AS session_cvr
FROM s GROUP BY 1 ORDER BY sessions DESC;

-- ===== B. Monthly acquisition cohorts, retention by month offset =====
WITH u AS (
  SELECT user_pseudo_id, PARSE_DATE('%Y%m%d', event_date) AS d
  FROM `bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`
  WHERE _TABLE_SUFFIX BETWEEN '20201101' AND '20210131'
  GROUP BY 1,2
), first_seen AS (
  SELECT user_pseudo_id, DATE_TRUNC(MIN(d), MONTH) AS cohort_month FROM u GROUP BY 1
), activity AS (
  SELECT DISTINCT u.user_pseudo_id, f.cohort_month,
         DATE_DIFF(DATE_TRUNC(u.d, MONTH), f.cohort_month, MONTH) AS month_offset
  FROM u JOIN first_seen f USING (user_pseudo_id)
)
SELECT cohort_month, month_offset, COUNT(*) AS active_users,
       SAFE_DIVIDE(COUNT(*), FIRST_VALUE(COUNT(*)) OVER (PARTITION BY cohort_month ORDER BY month_offset)) AS retention
FROM activity GROUP BY 1,2 ORDER BY 1,2;

-- ===== C. Repeat purchasers: order sequence per user (window) =====
WITH p AS (
  SELECT user_pseudo_id, ecommerce.transaction_id AS txn, TIMESTAMP_MICROS(event_timestamp) AS ts,
         ecommerce.purchase_revenue_in_usd AS rev
  FROM `bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`
  WHERE _TABLE_SUFFIX BETWEEN '20201101' AND '20210131' AND event_name = 'purchase'
), o AS (
  SELECT *, ROW_NUMBER() OVER (PARTITION BY user_pseudo_id ORDER BY ts) AS order_no,
         TIMESTAMP_DIFF(ts, LAG(ts) OVER (PARTITION BY user_pseudo_id ORDER BY ts), DAY) AS days_since_prev
  FROM p
)
SELECT order_no, COUNT(*) AS orders, AVG(days_since_prev) AS avg_days_since_prev, AVG(rev) AS avg_revenue
FROM o GROUP BY 1 ORDER BY 1;

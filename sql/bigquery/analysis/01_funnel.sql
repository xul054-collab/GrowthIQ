-- GrowthIQ analysis 01 | Session conversion funnel, overall / by device / by channel group
-- Business question: where in the purchase journey do sessions drop off, and does it differ by device or channel?
-- Two definitions:  "reached"  = session fired the event at least once (GA4 standard funnel, open)
--                   "strict"   = session fired this step AND every previous step (closed funnel)
-- step_conversion uses LAG() over the ordered steps of the strict funnel.
WITH s AS (
  SELECT f.*, c.channel_group, d.device_category
  FROM `growthiq-518204.growthiq_ga4.fct_sessions` f
  JOIN `growthiq-518204.growthiq_ga4.dim_channel` c USING (channel_key)
  JOIN `growthiq-518204.growthiq_ga4.dim_device`  d USING (device_key)
), seg AS (
  SELECT 'overall' AS segment_type, 'All sessions' AS segment, * FROM s
  UNION ALL SELECT 'device', device_category, * FROM s
  UNION ALL SELECT 'channel_group', channel_group, * FROM s
), agg AS (
  SELECT
    segment_type, segment,
    COUNT(*)                                   AS sessions,
    COUNTIF(has_view_item = 1)                 AS view_item,
    COUNTIF(has_add_to_cart = 1)               AS add_to_cart,
    COUNTIF(has_begin_checkout = 1)            AS begin_checkout,
    COUNTIF(has_add_payment_info = 1)          AS add_payment_info,
    COUNTIF(has_purchase = 1)                  AS purchase,
    COUNTIF(has_view_item = 1 AND has_add_to_cart = 1)                                                    AS s_cart,
    COUNTIF(has_view_item = 1 AND has_add_to_cart = 1 AND has_begin_checkout = 1)                         AS s_checkout,
    COUNTIF(has_view_item = 1 AND has_add_to_cart = 1 AND has_begin_checkout = 1 AND has_add_payment_info = 1) AS s_payment,
    COUNTIF(has_view_item = 1 AND has_add_to_cart = 1 AND has_begin_checkout = 1 AND has_add_payment_info = 1 AND has_purchase = 1) AS s_purchase
  FROM seg
  GROUP BY segment_type, segment
), long AS (
  SELECT a.segment_type, a.segment, a.sessions, st.*
  FROM agg a,
  UNNEST([
    STRUCT(0 AS step_order, 'session'          AS step, a.sessions         AS reached, a.sessions   AS strict_n),
    STRUCT(1, 'view_item',        a.view_item,        a.view_item),
    STRUCT(2, 'add_to_cart',      a.add_to_cart,      a.s_cart),
    STRUCT(3, 'begin_checkout',   a.begin_checkout,   a.s_checkout),
    STRUCT(4, 'add_payment_info', a.add_payment_info, a.s_payment),
    STRUCT(5, 'purchase',         a.purchase,         a.s_purchase)
  ]) AS st
)
SELECT
  segment_type, segment, step_order, step,
  reached,
  ROUND(reached / sessions, 4)                                                                  AS reached_pct_of_sessions,
  strict_n,
  ROUND(SAFE_DIVIDE(strict_n, LAG(strict_n) OVER (PARTITION BY segment_type, segment ORDER BY step_order)), 4) AS strict_step_conversion,
  ROUND(1 - SAFE_DIVIDE(strict_n, LAG(strict_n) OVER (PARTITION BY segment_type, segment ORDER BY step_order)), 4) AS strict_step_dropoff
FROM long
ORDER BY segment_type, segment, step_order;

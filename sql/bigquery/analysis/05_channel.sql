-- GrowthIQ analysis 05 | Channel performance (session-level, first-touch session channel)
-- Business question: which acquisition channels bring sessions that convert and generate revenue?
-- Session CVR is reported with a 95% Wilson score interval (robust for small n / rare events, e.g. Email n=197).
WITH s AS (
  SELECT f.*, c.channel_group
  FROM `growthiq-518204.growthiq_ga4.fct_sessions` f
  JOIN `growthiq-518204.growthiq_ga4.dim_channel` c USING (channel_key)
), agg AS (
  SELECT channel_group,
         COUNT(*)                     AS sessions,
         COUNT(DISTINCT user_key)     AS users,
         AVG(is_first_session)        AS first_session_share,
         AVG(has_view_item)           AS view_item_rate,
         AVG(has_add_to_cart)         AS add_to_cart_rate,
         COUNTIF(has_purchase = 1)    AS purchasing_sessions,
         SUM(n_orders)                AS orders,
         SUM(revenue_usd)             AS revenue
  FROM s GROUP BY channel_group
), w AS (
  SELECT *, purchasing_sessions / sessions AS p, 1.96 AS z FROM agg
)
SELECT
  channel_group, sessions, users,
  ROUND(first_session_share, 4)                                         AS first_session_share,
  ROUND(view_item_rate, 4)                                              AS view_item_rate,
  ROUND(add_to_cart_rate, 4)                                            AS add_to_cart_rate,
  purchasing_sessions,
  ROUND(p, 4)                                                           AS session_cvr,
  ROUND((p + z*z/(2*sessions) - z*SQRT(p*(1-p)/sessions + z*z/(4*sessions*sessions))) / (1 + z*z/sessions), 4) AS cvr_ci95_low,
  ROUND((p + z*z/(2*sessions) + z*SQRT(p*(1-p)/sessions + z*z/(4*sessions*sessions))) / (1 + z*z/sessions), 4) AS cvr_ci95_high,
  orders,
  ROUND(revenue, 0)                                                     AS revenue,
  ROUND(SAFE_DIVIDE(revenue, orders), 2)                                AS avg_order_value,
  ROUND(revenue / sessions, 3)                                          AS revenue_per_session,
  ROUND(revenue / SUM(revenue) OVER (), 4)                              AS revenue_share,
  RANK() OVER (ORDER BY revenue DESC)                                   AS revenue_rank
FROM w
ORDER BY revenue DESC;

-- GrowthIQ analysis 01b | Strict funnel ordered by event time, at session level and at user level
-- Why: 01_funnel.sql counts steps by flags. Even its "strict" version only asks whether a session fired
-- every earlier step at some point, not whether they happened in order. Here a step counts only if it
-- happened at or after the time of the previous step:
--   t_view  = first view_item
--   t_cart  = first add_to_cart        at or after t_view
--   t_check = first begin_checkout     at or after t_cart
--   t_pay   = first add_payment_info   at or after t_check
--   t_buy   = first purchase           at or after t_pay
-- Session level: all steps inside one session (u, ga_session_id).
-- User level: the same chain across all of a user's sessions in Nov 2020 - Jan 2021, which captures
-- "add to cart today, buy another day" (46% of checkouts happen in a later session than the cart).
WITH e AS (
  SELECT user_pseudo_id AS u, ga_session_id AS s, event_name AS n, event_ts AS t
  FROM `growthiq-518204.growthiq_ga4.stg_events`
  WHERE event_name IN ('view_item', 'add_to_cart', 'begin_checkout', 'add_payment_info', 'purchase')
), chain AS (
  -- level = 'session' keys on (u, s); level = 'user' keys on u only (s set to 0)
  SELECT 'session' AS level, u, s AS k, n, t FROM e
  UNION ALL
  SELECT 'user', u, 0, n, t FROM e
), v AS (
  SELECT level, u, k, MIN(t) AS t1 FROM chain WHERE n = 'view_item' GROUP BY 1, 2, 3
), c AS (
  SELECT v.level, v.u, v.k, MIN(x.t) AS t2
  FROM v JOIN chain x USING (level, u, k)
  WHERE x.n = 'add_to_cart' AND x.t >= v.t1 GROUP BY 1, 2, 3
), b AS (
  SELECT c.level, c.u, c.k, MIN(x.t) AS t3
  FROM c JOIN chain x USING (level, u, k)
  WHERE x.n = 'begin_checkout' AND x.t >= c.t2 GROUP BY 1, 2, 3
), p AS (
  SELECT b.level, b.u, b.k, MIN(x.t) AS t4
  FROM b JOIN chain x USING (level, u, k)
  WHERE x.n = 'add_payment_info' AND x.t >= b.t3 GROUP BY 1, 2, 3
), o AS (
  SELECT p.level, p.u, p.k, MIN(x.t) AS t5
  FROM p JOIN chain x USING (level, u, k)
  WHERE x.n = 'purchase' AND x.t >= p.t4 GROUP BY 1, 2, 3
), base AS (
  SELECT 'session' AS level, COUNT(*) AS n FROM `growthiq-518204.growthiq_ga4.fct_sessions`
  UNION ALL
  SELECT 'user', COUNT(*) FROM `growthiq-518204.growthiq_ga4.dim_user`
), steps AS (
  SELECT level, 0 AS step_order, 'start' AS step, n FROM base
  UNION ALL SELECT level, 1, 'view_item',        COUNT(*) FROM v GROUP BY level
  UNION ALL SELECT level, 2, 'add_to_cart',      COUNT(*) FROM c GROUP BY level
  UNION ALL SELECT level, 3, 'begin_checkout',   COUNT(*) FROM b GROUP BY level
  UNION ALL SELECT level, 4, 'add_payment_info', COUNT(*) FROM p GROUP BY level
  UNION ALL SELECT level, 5, 'purchase',         COUNT(*) FROM o GROUP BY level
)
SELECT level, step_order, step, n,
       ROUND(n / FIRST_VALUE(n) OVER (PARTITION BY level ORDER BY step_order), 4) AS share_of_start,
       ROUND(n / LAG(n) OVER (PARTITION BY level ORDER BY step_order), 4)         AS step_conversion
FROM steps
ORDER BY level, step_order;

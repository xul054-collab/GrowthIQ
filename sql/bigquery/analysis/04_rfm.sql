-- GrowthIQ analysis 04 | RFM segment summary (reads mart_user_rfm built in models/40_marts.sql)
-- Business question: which buyer groups deserve which action (win-back, upsell, loyalty)?
SELECT
  rfm_segment,
  COUNT(*)                                                    AS buyers,
  ROUND(COUNT(*) / SUM(COUNT(*)) OVER (), 4)                  AS buyer_share,
  ROUND(AVG(recency_days), 1)                                 AS avg_recency_days,
  ROUND(AVG(frequency), 2)                                    AS avg_orders,
  ROUND(AVG(monetary), 2)                                     AS avg_revenue,
  ROUND(SUM(monetary), 0)                                     AS revenue,
  ROUND(SUM(monetary) / SUM(SUM(monetary)) OVER (), 4)        AS revenue_share
FROM `growthiq-518204.growthiq_ga4.mart_user_rfm`
GROUP BY rfm_segment
ORDER BY revenue DESC;

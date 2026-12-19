-- GrowthIQ diagnostic 06b | do item_ids in view_item / add_to_cart events overlap with purchased item_ids?
-- Result (2026-12-18): 427 viewed products, 789 sold, only 4 both -> 0.83% of revenue; carted & sold: 249 -> 43.3% of revenue.
WITH steps AS (
  SELECT product_key,
         SUM(IF(funnel_step = 'view_item', n_event_items, 0))   AS views,
         SUM(IF(funnel_step = 'add_to_cart', n_event_items, 0)) AS carts
  FROM `growthiq-518204.growthiq_ga4.fct_product_funnel_monthly` GROUP BY product_key
), sales AS (
  SELECT product_key, SUM(item_revenue_usd) AS revenue FROM `growthiq-518204.growthiq_ga4.fct_order_items` GROUP BY product_key
)
SELECT
  COUNTIF(st.views > 0)                                   AS products_viewed,
  COUNTIF(sa.revenue > 0)                                 AS products_sold,
  COUNTIF(st.views > 0 AND sa.revenue > 0)                AS products_viewed_and_sold,
  COUNTIF(st.carts > 0 AND sa.revenue > 0)                AS products_carted_and_sold,
  ROUND(SUM(IF(st.views > 0, sa.revenue, 0)) / SUM(sa.revenue), 4) AS revenue_share_of_viewed_products,
  ROUND(SUM(IF(st.carts > 0, sa.revenue, 0)) / SUM(sa.revenue), 4) AS revenue_share_of_carted_products
FROM `growthiq-518204.growthiq_ga4.dim_product` d
LEFT JOIN steps st USING (product_key)
LEFT JOIN sales sa USING (product_key);

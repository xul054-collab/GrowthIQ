-- GrowthIQ analysis 06 | Product & category performance + revenue concentration (Pareto)
-- Business question: which products and categories drive revenue, and where do shoppers drop between view and cart?
-- Sources: views / carts from fct_product_funnel_monthly (event-item counts);
--          orders / units / revenue from fct_order_items (deduplicated orders only).
-- FINDING (06b): item_ids in view_item events almost never match purchased item_ids in this obfuscated sample
-- (4 of 789 sold products have any view). Product-level view->purchase conversion is therefore NOT reported;
-- product analysis = sales ranking, category mix and revenue concentration only.
WITH sales AS (
  SELECT product_key, COUNT(DISTINCT order_key) AS orders, SUM(quantity) AS units, SUM(item_revenue_usd) AS revenue
  FROM `growthiq-518204.growthiq_ga4.fct_order_items` GROUP BY product_key
), funnel AS (
  SELECT product_key,
         SUM(IF(funnel_step = 'view_item',   n_event_items, 0)) AS views,
         SUM(IF(funnel_step = 'add_to_cart', n_event_items, 0)) AS carts
  FROM `growthiq-518204.growthiq_ga4.fct_product_funnel_monthly` GROUP BY product_key
), p AS (
  SELECT d.product_key, d.item_name, d.item_category,
         IFNULL(f.views, 0) AS views, IFNULL(f.carts, 0) AS carts,
         IFNULL(s.orders, 0) AS orders, IFNULL(s.units, 0) AS units, IFNULL(s.revenue, 0) AS revenue
  FROM `growthiq-518204.growthiq_ga4.dim_product` d
  LEFT JOIN funnel f USING (product_key)
  LEFT JOIN sales  s USING (product_key)
), r AS (
  SELECT *,
         RANK() OVER (ORDER BY revenue DESC) AS revenue_rank,
         SUM(revenue) OVER (ORDER BY revenue DESC, product_key ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
           / SUM(revenue) OVER ()            AS cum_revenue_share
  FROM p
)
SELECT 'top_product' AS section, CAST(revenue_rank AS STRING) AS k, item_name AS name, item_category AS category,
       views, carts, orders, units, ROUND(revenue, 0) AS revenue, ROUND(cum_revenue_share, 4) AS share,
       ROUND(SAFE_DIVIDE(carts, views), 4) AS view_to_cart, ROUND(SAFE_DIVIDE(orders, carts), 4) AS orders_per_cart
FROM r WHERE revenue_rank <= 15
UNION ALL
SELECT 'category', NULL, item_category, NULL,
       SUM(views), SUM(carts), SUM(orders), SUM(units), ROUND(SUM(revenue), 0),
       ROUND(SUM(revenue) / (SELECT SUM(revenue) FROM p), 4),
       ROUND(SAFE_DIVIDE(SUM(carts), SUM(views)), 4), ROUND(SAFE_DIVIDE(SUM(orders), SUM(carts)), 4)
FROM r GROUP BY item_category
UNION ALL
SELECT 'pareto', NULL, 'products needed for 80% of revenue', NULL,
       COUNTIF(cum_revenue_share < 0.8) + 1, COUNTIF(revenue > 0), COUNT(*), NULL, NULL, NULL, NULL, NULL
FROM r
ORDER BY section, revenue DESC;

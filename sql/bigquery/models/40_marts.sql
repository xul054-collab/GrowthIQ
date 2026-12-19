-- GrowthIQ | 40 marts: analysis-ready tables built on the star schema (also exported to Power BI in stage 4)

-- ---------- mart_user_rfm: 1 row per buyer (user with >= 1 valid order) ----------
-- Reference date = 2021-02-01 (day after the observation window). Only 3 months of data: F is bucketed (1 / 2 / 3+)
-- instead of quintiles because ~88% of buyers have exactly one order (quintiles would be meaningless ties).
CREATE OR REPLACE TABLE `growthiq-518204.growthiq_ga4.mart_user_rfm` AS
WITH b AS (
  SELECT
    user_key,
    COUNT(*)                                                         AS frequency,
    ROUND(SUM(revenue_usd), 2)                                       AS monetary,
    DATE_DIFF(DATE '2021-02-01', PARSE_DATE('%Y%m%d', CAST(MAX(date_key) AS STRING)), DAY) AS recency_days,
    MIN(date_key)                                                    AS first_order_date_key,
    MAX(date_key)                                                    AS last_order_date_key
  FROM `growthiq-518204.growthiq_ga4.fct_orders`
  GROUP BY user_key
), scored AS (
  SELECT
    *,
    NTILE(5) OVER (ORDER BY recency_days DESC, user_key) AS r_score,     -- 5 = most recent
    CASE WHEN frequency >= 3 THEN 3 WHEN frequency = 2 THEN 2 ELSE 1 END AS f_score,
    NTILE(5) OVER (ORDER BY monetary, user_key)          AS m_score      -- 5 = highest spend
  FROM b
)
SELECT
  *,
  CASE
    WHEN f_score >= 2 AND r_score >= 4 THEN 'Champions'               -- repeat buyer, bought recently
    WHEN f_score >= 2                  THEN 'Loyal, lapsing'          -- repeat buyer, not recent
    WHEN r_score >= 4 AND m_score >= 4 THEN 'New, high value'         -- one order, recent, big basket
    WHEN r_score >= 4                  THEN 'New, low value'
    WHEN m_score >= 4                  THEN 'At risk, high value'     -- one order, old, big basket
    ELSE                                    'Hibernating'
  END AS rfm_segment
FROM scored;

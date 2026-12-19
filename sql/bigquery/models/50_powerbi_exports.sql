-- GrowthIQ | 50 Power BI export tables (pbi_*): only the columns the report needs, flat types, one file each.
-- Relationships in Power BI (all many-to-one, single direction, dimension -> fact):
--   pbi_dim_date[date_key]       -> pbi_fct_sessions[date_key], pbi_fct_orders[date_key], pbi_fct_order_items[date_key],
--                                   pbi_fct_product_funnel[month_date_key]
--   pbi_dim_channel[channel_key] -> sessions / orders / order_items
--   pbi_dim_device[device_key]   -> sessions / orders / order_items
--   pbi_dim_geo[geo_key]         -> sessions / orders / order_items
--   pbi_dim_user[user_key]       -> sessions / orders / order_items
--   pbi_dim_product[product_key] -> order_items / product_funnel
--   pbi_dim_user[first_seen_date_key] -> pbi_dim_date[date_key]   INACTIVE (used only via USERELATIONSHIP for "new users")

CREATE OR REPLACE TABLE `growthiq-518204.growthiq_ga4.pbi_fct_sessions` AS
SELECT session_key, user_key, date_key, channel_key, device_key, geo_key,
       ga_session_number, is_first_session, ROUND(duration_sec, 1) AS duration_sec, n_events, n_page_views,
       has_view_item, has_add_to_cart, has_begin_checkout, has_add_payment_info, has_purchase,
       n_orders, revenue_usd
FROM `growthiq-518204.growthiq_ga4.fct_sessions`;

CREATE OR REPLACE TABLE `growthiq-518204.growthiq_ga4.pbi_fct_orders` AS
SELECT order_key, user_key, session_key, date_key, channel_key, device_key, geo_key,
       revenue_usd, total_item_quantity, order_no, ROUND(days_since_prev_order, 3) AS days_since_prev_order
FROM `growthiq-518204.growthiq_ga4.fct_orders`;

CREATE OR REPLACE TABLE `growthiq-518204.growthiq_ga4.pbi_fct_order_items` AS
SELECT order_item_key, order_key, product_key, user_key, date_key, channel_key, device_key, geo_key,
       quantity, item_revenue_usd
FROM `growthiq-518204.growthiq_ga4.fct_order_items`;

CREATE OR REPLACE TABLE `growthiq-518204.growthiq_ga4.pbi_fct_product_funnel` AS
SELECT month_date_key, product_key, funnel_step, funnel_step_order, n_event_items, n_users, quantity, item_revenue_usd
FROM `growthiq-518204.growthiq_ga4.fct_product_funnel_monthly`;

-- dim_user enriched with RFM (NULL for non-buyers) so the model needs no 1:1 relationship
CREATE OR REPLACE TABLE `growthiq-518204.growthiq_ga4.pbi_dim_user` AS
SELECT u.user_key, u.first_seen_date_key, u.cohort_week, u.cohort_month, u.first_device, u.first_country,
       u.first_user_channel_group, u.n_sessions, u.n_orders, u.lifetime_revenue_usd, u.is_buyer,
       r.recency_days, r.r_score, r.f_score, r.m_score, IFNULL(r.rfm_segment, 'Non-buyer') AS rfm_segment
FROM `growthiq-518204.growthiq_ga4.dim_user` u
LEFT JOIN `growthiq-518204.growthiq_ga4.mart_user_rfm` r USING (user_key);

CREATE OR REPLACE TABLE `growthiq-518204.growthiq_ga4.pbi_dim_date`    AS SELECT * FROM `growthiq-518204.growthiq_ga4.dim_date`;
CREATE OR REPLACE TABLE `growthiq-518204.growthiq_ga4.pbi_dim_channel` AS SELECT * FROM `growthiq-518204.growthiq_ga4.dim_channel`;
CREATE OR REPLACE TABLE `growthiq-518204.growthiq_ga4.pbi_dim_product` AS SELECT * FROM `growthiq-518204.growthiq_ga4.dim_product`;
CREATE OR REPLACE TABLE `growthiq-518204.growthiq_ga4.pbi_dim_device`  AS SELECT * FROM `growthiq-518204.growthiq_ga4.dim_device`;
CREATE OR REPLACE TABLE `growthiq-518204.growthiq_ga4.pbi_dim_geo`     AS SELECT * FROM `growthiq-518204.growthiq_ga4.dim_geo`;

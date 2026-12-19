# GrowthIQ Power BI 数据模型

```mermaid
erDiagram
  pbi_dim_date    ||--o{ pbi_fct_sessions : date_key
  pbi_dim_date    ||--o{ pbi_fct_orders : date_key
  pbi_dim_date    ||--o{ pbi_fct_order_items : date_key
  pbi_dim_date    ||--o{ pbi_fct_product_funnel : month_date_key
  pbi_dim_date    |o..o{ pbi_dim_user : "first_seen_date_key (非活动)"
  pbi_dim_user    ||--o{ pbi_fct_sessions : user_key
  pbi_dim_user    ||--o{ pbi_fct_orders : user_key
  pbi_dim_user    ||--o{ pbi_fct_order_items : user_key
  pbi_dim_channel ||--o{ pbi_fct_sessions : channel_key
  pbi_dim_channel ||--o{ pbi_fct_orders : channel_key
  pbi_dim_channel ||--o{ pbi_fct_order_items : channel_key
  pbi_dim_device  ||--o{ pbi_fct_sessions : device_key
  pbi_dim_device  ||--o{ pbi_fct_orders : device_key
  pbi_dim_device  ||--o{ pbi_fct_order_items : device_key
  pbi_dim_geo     ||--o{ pbi_fct_sessions : geo_key
  pbi_dim_geo     ||--o{ pbi_fct_orders : geo_key
  pbi_dim_geo     ||--o{ pbi_fct_order_items : geo_key
  pbi_dim_product ||--o{ pbi_fct_order_items : product_key
  pbi_dim_product ||--o{ pbi_fct_product_funnel : product_key
```

全部关系都是多对一、单向筛选（维度 → 事实）。`funnel_steps` 和 `agg_cohort_retention` 是不建关系的独立表。

## 导出数据验收（pandas，基于 Drive 导出的 CSV）
- 10 张表的行数和 BigQuery 完全一致；9 个主键全部唯一，且没有空值。
- 外键（共 19 条）的缺失数全部为 0，所以在 Power BI 里建关系时不会出现空白行。

## 字段类型
| 表 | 主键 | 文本 | 整数 | 小数 / 货币 | 日期 / 布尔 |
|---|---|---|---|---|---|
| pbi_fct_sessions | session_key（文本） | user_key, channel_key, device_key, geo_key | date_key, ga_session_number, is_first_session, n_events, n_page_views, has_*, n_orders | duration_sec；revenue_usd（货币） | |
| pbi_fct_orders | order_key（文本） | user_key, session_key, channel_key, device_key, geo_key | date_key, total_item_quantity, order_no | days_since_prev_order；revenue_usd（货币） | |
| pbi_fct_order_items | order_item_key（文本） | order_key, product_key, user_key, channel_key, device_key, geo_key | date_key, quantity | item_revenue_usd（货币） | |
| pbi_fct_product_funnel | (month_date_key, product_key, funnel_step) | product_key, funnel_step | month_date_key, funnel_step_order, n_event_items, n_users, quantity | item_revenue_usd（货币） | |
| pbi_dim_user | user_key（**文本**） | first_device, first_country, first_user_channel_group, rfm_segment | first_seen_date_key, n_sessions, n_orders, r/f/m_score | lifetime_revenue_usd, recency_days | cohort_week, cohort_month（日期） |
| pbi_dim_date | date_key（整数） | year_month, month_name, day_name, retail_event | year, month_num, iso_week, day_of_week | | date, week_start（日期）；is_weekend |
| pbi_dim_channel | channel_key（文本） | source_raw, medium_raw, source, medium, channel_group | | | is_obfuscated（布尔） |
| pbi_dim_product | product_key（文本） | item_name, item_category, item_brand | | avg_price_usd | |
| pbi_dim_device / pbi_dim_geo | device_key / geo_key（文本） | device_category / country | | | |

> ⚠️ `user_key` 的值形如 `2938153.7754851678`，看起来像小数。如果被识别成数字，精度会丢失，不同用户会被合并，关系也会失败。请在 Power Query 里**把所有 *_key 列都设成文本**，三个日期键（date_key、month_date_key、first_seen_date_key）除外，它们设成整数。

# 数据字典

两个数据集**相互独立**：它们来自不同平台，没有共同的用户 ID，也不能关联。GrowthIQ 把它们放在两个独立模块（DuckDB 的 `criteo` 和 `ga4` 两个 schema）。

## 1. Criteo：`criteo.experiment_users`（`data/processed/criteo_10pct.parquet`）

一行代表一个匿名用户，这些用户参与了一次随机广告实验。

| 字段 | 类型 | 含义 | 备注 |
|---|---|---|---|
| row_id | int64 | GrowthIQ 加的行号 | 不是用户 ID |
| f0 – f11 | float32 | 12 个用户特征 | 官方做过随机投影和匿名化，**没有业务含义**，不能解释为“年龄”“消费”等 |
| treatment | int8 | 1 = 分到实验组（可能被投放广告），0 = 对照组 | 随机分配，占比 85 / 15 |
| exposure | int8 | 1 = 实际看到了广告 | 只有 treatment=1 的用户才可能为 1；是事后结果，**不是**随机分配的 |
| visit | int8 | 1 = 访问了广告主网站 | 标签 |
| conversion | int8 | 1 = 发生转化 | 标签；conversion=1 时 visit 一定为 1 |

**没有的字段**：广告成本、出价、订单金额、时间、渠道、商品。凡是营销 ROI 模拟，都必须由用户自己输入**假设**的单次触达成本和单次转化价值，并在界面上标明“假设”。

## 2. GA4：`ga4.*`（数据来自 BigQuery 控制台导出的汇总表，见 `sql/bigquery/10-13`）

占位值 `<Other>`、`(data deleted)`、`(not set)`、`(none)`、空字符串和 NULL 统一记为 `unknown`。它们会保留并计数，不会删除。

### ga4.sessions：一行一个会话（360,129 行）
| 字段 | 含义 |
|---|---|
| user_pseudo_id | 匿名设备/浏览器 ID（作为“用户”ID，**以字符串保存**） |
| ga_session_id / session_key | 会话 ID（只在同一用户内唯一）/ 全局唯一键 `user-会话ID` |
| ga_session_number / is_new_user_session | 该用户的第几次会话 / 是否为首次会话 |
| session_date / session_start / session_end / duration_sec | 日期、开始和结束时间（UTC）、时长 |
| n_events / n_page_view | 事件数 / 页面浏览数 |
| has_view_item / has_add_to_cart / has_begin_checkout / has_add_payment_info / has_purchase | 漏斗步骤标记（0/1） |
| n_orders / revenue_usd | 本会话的**有效订单**数和收入（按用户+订单号去重，排除无订单号的事件） |
| first_user_source / first_user_medium | 用户**首次**获客渠道（用户级） |
| session_source / session_medium | 会话内事件上报的渠道（会话级） |
| device_category / country | 设备类型 / 国家 |

### ga4.orders：一行一笔有效订单（4,466 行）
字段：user_pseudo_id、ga_session_id、transaction_id、event_ts、event_date、purchase_revenue_usd、total_item_quantity、unique_items、首次渠道、设备、国家，以及 order_no（该用户的第几单）和 days_since_prev_order（距上一单的天数）。
### ga4.purchase_events_no_txn：906 条没有订单号的购买事件（单独保留，不计入订单）
### ga4.purchase_items：一行一个“购买事件 × 商品”（16,003 行）
字段：item_id、item_name、item_brand、item_category、price_in_usd、quantity、item_revenue_in_usd、transaction_id、event_ts。
### ga4.item_funnel：一行一个“月 × 商品 × 漏斗步骤”（7,041 行）
字段：n_event_items、n_users、quantity、item_revenue_usd（步骤为 view_item / add_to_cart / begin_checkout / purchase）。
### ga4.dim_users：一行一个用户（270,154 行）
字段：首次出现时间、cohort_month / cohort_week（Cohort 分析用）、首次渠道、首次设备、首次国家、总会话数。

> `scripts/03_fetch_ga4_bigquery.py` 和 `04_clean_ga4.py` 是备用路径：用 Python 直接拉取事件级明细，需要先完成 gcloud 登录。

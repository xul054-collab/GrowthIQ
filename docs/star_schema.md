# 第 2 阶段：GA4 星型数据模型（BigQuery SQL）

所有表都建在你的 BigQuery Sandbox 里：项目 `growthiq-518204`，数据集 `growthiq_ga4`，免费，Sandbox 中的表 60 天后会过期，重新跑一遍脚本即可重建。
代码在 `sql/bigquery/models/`（按 00 → 10 → 20 → 30 的顺序执行），测试在 `sql/bigquery/tests/data_tests.sql`。

## 1. 分层结构

```
bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*   原始层：嵌套的事件数据，430 万行
        │  10_staging.sql：用 UNNEST 展开嵌套字段，统一字段类型，只读一次原始表
        ▼
stg_events（4,295,584 行）    stg_event_items（3,509,655 行）       清洗层
        │  20_facts.sql / 30_dimensions.sql：聚合到业务粒度、去重、生成键
        ▼
事实表 fct_* + 维度表 dim_*                                          分析层（星型模型）
```

## 2. 表清单：粒度、主键、外键

| 表 | 粒度（一行代表什么） | 主键 | 外键 → 维度 | 行数 |
|---|---|---|---|---|
| **fct_sessions** | 一次会话 | session_key | user_key, date_key, channel_key, device_key, geo_key | 360,129 |
| **fct_orders** | 一笔有效订单（去重后） | order_key | session_key, user_key, date_key, channel_key, device_key, geo_key | 4,466 |
| **fct_order_items** | 一笔订单 × 一个商品 | order_item_key | order_key, product_key, user_key, date_key, channel/device/geo | 13,228 |
| **fct_product_funnel_monthly** | 月 × 商品 × 漏斗步骤（聚合事实表） | (month_date_key, product_key, funnel_step) | month_date_key → dim_date, product_key | 7,041 |
| dim_user | 一个用户（设备） | user_key | — | 270,154 |
| dim_date | 一天（2020-11-01 ~ 2021-01-31） | date_key (YYYYMMDD) | — | 92 |
| dim_channel | 一个原始的“来源 / 媒介”组合 | channel_key | — | 246 |
| dim_product | 一个商品 | product_key | — | 1,393 |
| dim_geo | 一个国家 | geo_key | — | 109 |
| dim_device | 一种设备 | device_key | — | 3 |

```mermaid
erDiagram
  dim_date    ||--o{ fct_sessions : date_key
  dim_user    ||--o{ fct_sessions : user_key
  dim_channel ||--o{ fct_sessions : channel_key
  dim_device  ||--o{ fct_sessions : device_key
  dim_geo     ||--o{ fct_sessions : geo_key
  fct_sessions ||--o{ fct_orders : session_key
  dim_date    ||--o{ fct_orders : date_key
  dim_user    ||--o{ fct_orders : user_key
  dim_channel ||--o{ fct_orders : channel_key
  fct_orders  ||--o{ fct_order_items : order_key
  dim_product ||--o{ fct_order_items : product_key
  dim_product ||--o{ fct_product_funnel_monthly : product_key
  dim_date    ||--o{ fct_product_funnel_monthly : month_date_key
```

## 3. 关键设计决策（面试高频）

| 决策 | 原因 |
|---|---|
| **使用自然键**（如 `user_pseudo_id-ga_session_id`），而不是整数代理键 | 键可读、可追溯，导入 Power BI 时不需要再查映射表；当前数据量下性能没问题。如果数据量到上亿行，会改用 `FARM_FINGERPRINT` 生成整数键。 |
| 只读一次原始表，生成 staging 表 | 原始表是嵌套结构，每次查询都要扫描约 1 GB。展开一次之后，下游所有模型都读这张小表，省钱也省时间。 |
| **不做日期分区**，只做聚类（CLUSTER BY） | Sandbox 会自动删除 60 天前的分区，见第 5 节事故 1 |
| **会话渠道 = 会话中第一条有记录的“来源/媒介”组合** | 这是 GA4 的标准口径。如果分别取最大值，会把来源和媒介拼错，见第 5 节事故 2 |
| 把商店自身域名的 referral 单独归为 “Self-referral”（自引荐） | 这类会话是结账、支付页面跳转产生的，不是外部推荐，混进 Referral 会虚高外部渠道的效果 |
| 把 `(direct)/(none)` 当作真实的 “Direct” 渠道 | 它表示用户直接访问，不是缺失值 |
| 订单 = 按（用户 + 订单号）去重后的第一条购买事件；没有订单号的购买事件不计入订单 | 原始数据里有 320 条重复上报、906 条购买事件没有订单号 |
| 订单表的渠道、设备、国家**继承自它所在的会话** | 保证会话和订单用的是同一套维度口径（一致性维度） |
| dim_user 只保存“首次渠道”的文字标签，**不连到 dim_channel** | 否则在 Power BI 里，fct_sessions 到 dim_channel 会同时有两条路径（直连和经过 dim_user），产生模糊关系 |
| 商品漏斗用**按月聚合**的事实表 | 商品级的浏览、加购事件有 350 万行，按月聚合后 7 千行就够做商品分析，也方便导入 Power BI |

## 4. 数据测试（35 项：32 通过，3 项警告并已记录，0 失败）

| 类别 | 测试内容 |
|---|---|
| 行数 / 非空 | stg_events 的行数和公开源表完全一致；各事实表都不为空；日期维度正好 92 天 |
| 唯一性 | 10 张表的主键都没有重复 |
| 非空 | 事实表的所有键都不为空 |
| 引用完整性 | 每个外键都能在对应的维度表里找到（9 项） |
| 对账 | 会话的事件数合计 = 原始事件数；会话里的订单数合计 = 订单表行数；会话收入 = 订单收入（精确到分）；用户数 = 原始数据的去重用户数 |
| 一致性（警告） | 65,446 个会话有多个来源（模型取第一个）；42,260 个用户有多个首次来源（模型取最早的）；79 笔订单的商品金额合计和订单金额相差超过 $1（数据混淆造成，保留原样） |

结果保存在 `reports/bq_data_tests.json`，每个表的行数和渠道分布保存在 `reports/bq_model_profile.json`。

## 5. 事故记录（真实发生过，适合在面试中讲）

1. **测试显示“全部通过”，但表其实是空的。** 第一次建模时，stg_events 按日期做了分区，而 Sandbox 会把 60 天前的分区自动过期，2020 年的数据写进去后立刻被删除了。唯一性、外键这类测试在空表上照样“通过”，只有对账测试返回了 NULL。
   - 修复：去掉分区；新增“行数必须等于源表”和“表不能为空”两类测试；NULL 结果一律算失败。
   - 教训：数据测试必须包含**数据量**和**对账**两类，否则空表也能通过。
2. **渠道归因错误。** 一开始用 `MAX(source)`、`MAX(medium)` 分别取会话来源和媒介，两个字段可能来自不同的事件，被拼错。另外，由于字母排序 “shop…” 排在 “google” 后面，取最大值时商店自己的域名会盖过 Google 等真实来源。
   - 后果：大量 Google 自然搜索、直接访问、付费广告的会话，在支付环节被重新标记为 `shop.googlemerchandisestore.com / referral`，最终被错算成 referral。
   - 修复：用 `ARRAY_AGG(... ORDER BY event_ts LIMIT 1)` 取会话中第一条有记录的来源/媒介组合。
   - 影响：第 1 阶段报告里“referral 转化率 2.8%”这个结论是错的，已作废（见第 6 节）。

## 6. 修正后的真实结果（会话首次触达口径）

| 渠道组 | 会话数 | 下单会话 | 会话转化率 | 收入 |
|---|---|---|---|---|
| Organic Search（自然搜索） | 103,039 | 1,662 | 1.61% | $98,377 |
| Not recorded（未记录来源） | 94,553 | 1 | 0.00% | $12 |
| Self-referral（自引荐） | 56,491 | 1,428 | 2.53% | $99,005 |
| Direct（直接访问） | 37,786 | 306 | 0.81% | $20,440 |
| Obfuscated（被混淆） | 31,772 | 318 | 1.00% | $18,886 |
| Referral（外部推荐） | 27,290 | 1,061 | 3.89% | $67,324 |
| Paid Search（付费搜索） | 7,672 | 47 | 0.61% | $2,960 |
| Affiliates（联盟推广） | 1,329 | 2 | 0.15% | $167 |
| Email（邮件） | 197 | 23 | 11.68% | $1,659 |
| **合计** | **360,129** | | | **$308,830**（和订单表一致） |

读数注意：
- “Not recorded” 有 9.5 万个会话，但几乎没有成交，说明这些会话里没有任何事件带来源信息，很可能是极短的会话，后续分析时要单独处理。
- Email 只有 197 个会话，样本太小，不能下结论。
- “Self-referral” 仍有 5.6 万个会话的第一个来源就是商店自身域名，它们真正的外部来源已经无法还原。

## 7. 面试前你需要能讲清楚的 SQL 知识点

| 知识点 | 在哪里用到 | 一句话解释 |
|---|---|---|
| `UNNEST` + 相关子查询 | 10_staging | GA4 把参数存成数组，`(SELECT value.int_value FROM UNNEST(event_params) WHERE key='ga_session_id')` 从数组里取出某个参数 |
| CTE（`WITH`） | 所有模型 | 把复杂逻辑拆成多个有名字的步骤，比层层嵌套的子查询好读 |
| `ROW_NUMBER() OVER (PARTITION BY 用户, 订单号 ORDER BY 时间)` | fct_orders | 给同一笔订单的重复上报编号，只保留第 1 条，实现去重 |
| `LAG()` 窗口函数 | fct_orders.days_since_prev_order | 取同一个用户上一笔订单的时间，计算复购间隔 |
| `COUNT(*) OVER (PARTITION BY user)` | dim_user | 不用 GROUP BY 就能在每一行上附带“该用户的总会话数” |
| `ARRAY_AGG(... ORDER BY ... LIMIT 1)` | 会话渠道、首次触达 | 按时间取“第一条”记录的 BigQuery 写法 |
| `LEFT JOIN` 与 `INNER JOIN` | 订单关联会话 / 商品关联订单 | LEFT 保留左表全部行；INNER 只保留两边都能匹配的行 |
| 用户自定义函数（UDF） | clean_label、channel_group | 把清洗和渠道分组规则写一次，所有表复用，避免口径不一致 |
| `CLUSTER BY` 与分区 | stg_events | 聚类让按用户、事件名过滤时扫描更少数据；分区在 Sandbox 里会被过期删除 |
| 用 LEFT JOIN 找“孤儿”行 | 外键测试 | `LEFT JOIN 维度表 ... WHERE 维度表.key IS NULL`，查出没有匹配的外键 |

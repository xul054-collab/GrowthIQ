# GrowthIQ Power BI 搭建指南（零基础版，约 2–3 小时）

数据来自 BigQuery 星型模型（`sql/bigquery/models/50_powerbi_exports.sql`）。全部 DAX 度量值在 `dax_measures.dax`，每个度量值在全量数据上的正确数值在 `expected_values.md`。每做完一步就对照一次，数字对上了，说明这一步做对了。

---

## 第 0 步：准备文件
把 `data` 文件夹放在一个固定位置，例如 `C:\Users\你的用户名\GrowthIQ\powerbi\data`。之后不要再移动，否则 Power BI 会找不到文件。

| 文件 | 在 Power BI 中的表名 | 类型 | 行数 | 粒度（一行代表什么） |
|---|---|---|---|---|
| pbi_fct_sessions.csv | pbi_fct_sessions | 事实表 | 360,129 | 一次会话 |
| pbi_fct_orders.csv | pbi_fct_orders | 事实表 | 4,466 | 一笔有效订单 |
| pbi_fct_order_items.csv | pbi_fct_order_items | 事实表 | 13,228 | 一笔订单 × 一个商品 |
| pbi_fct_product_funnel.csv | pbi_fct_product_funnel | 事实表（聚合） | 7,041 | 一个月 × 一个商品 × 一个漏斗步骤 |
| pbi_dim_user.csv | pbi_dim_user | 维度表（含 RFM 分层） | 270,154 | 一个用户 |
| pbi_dim_date.csv | pbi_dim_date | 日期维度 | 92 | 一天 |
| pbi_dim_channel.csv | pbi_dim_channel | 维度表 | 246 | 一个“来源 / 媒介”组合 |
| pbi_dim_product.csv | pbi_dim_product | 维度表 | 1,393 | 一个商品 |
| pbi_dim_device.csv | pbi_dim_device | 维度表 | 3 | 一种设备 |
| pbi_dim_geo.csv | pbi_dim_geo | 维度表 | 109 | 一个国家 |
| funnel_steps.csv | funnel_steps | 辅助表（不建关系） | 6 | 一个漏斗步骤 |
| agg_cohort_retention.csv | agg_cohort_retention | 聚合表（不建关系） | 105 | 一个周 Cohort × 第几周 |

## 第 1 步：导入数据（Power Query）
1. 打开 Power BI Desktop，依次点 **主页 → 获取数据 → 文本/CSV**，选择 `pbi_fct_sessions.csv`。
2. 在弹出的预览窗口里点 **转换数据**（不要直接点“加载”）。
3. 在 Power Query 里，**左上角新建源 → 文本/CSV**，把其余 11 个 CSV 也依次导入。
4. 确认每张表的名字和上表“在 Power BI 中的表名”一致：在左侧列表里双击表名即可重命名。

## 第 2 步：设置字段类型（最容易出错的一步）
在 Power Query 中，点列标题左边的类型图标就可以修改类型。

> ⚠️ **最重要的一条：所有 `user_key`、`session_key`、`order_key`、`order_item_key`、`product_key`、`channel_key` 都必须设成“文本”。**
> `user_key` 的值形如 `10671448.5183465714`，看起来像小数，Power BI 会自动识别成小数类型，导致精度丢失、不同用户被合并、关系也建不上。

| 列 | 类型 |
|---|---|
| 所有 `*_key` 列（`date_key`、`month_date_key`、`first_seen_date_key` 除外） | **文本** |
| `date_key`、`month_date_key`、`first_seen_date_key`、`*_date_key` | 整数 |
| `pbi_dim_date[date]`、`week_start`；`pbi_dim_user[cohort_week]`、`cohort_month`；`agg_cohort_retention[cohort_week]`、`activity_week` | 日期 |
| `has_*`、`is_*`、`n_*`、`order_no`、`ga_session_number`、`quantity`、`*_score`、`frequency`、`week_offset` | 整数 |
| `revenue_usd`、`item_revenue_usd`、`lifetime_revenue_usd`、`avg_price_usd` | 定点小数（货币） |
| `duration_sec`、`days_since_prev_order`、`recency_days`、`retention` | 小数 |
| `pbi_dim_channel[is_obfuscated]`、`agg_cohort_retention[is_partial_cohort]` | True/False |
| 其余文字列 | 文本 |

改完后点 **关闭并应用**。

## 第 3 步：建立关系（模型视图）
点左侧 **模型视图** 图标。所有关系都是 **多对一（*:1）、单向筛选**，方向是维度表 → 事实表。

```
                      pbi_dim_date (date_key)
                   ┌──────────┼───────────┬───────────────────┐
                   ▼          ▼           ▼                   ▼ (month_date_key)
 pbi_dim_user ─► pbi_fct_sessions  pbi_fct_orders  pbi_fct_order_items  pbi_fct_product_funnel
 pbi_dim_channel ─┤    ▲    ▲              ▲  ▲  ▲          ▲                ▲
 pbi_dim_device  ─┤ (同样连到 orders 和 order_items)          │                │
 pbi_dim_geo     ─┘                                    pbi_dim_product ───────┘
```

| 从（一端） | 到（多端） | 状态 |
|---|---|---|
| pbi_dim_date[date_key] | pbi_fct_sessions[date_key]、pbi_fct_orders[date_key]、pbi_fct_order_items[date_key] | 活动 |
| pbi_dim_date[date_key] | pbi_fct_product_funnel[month_date_key] | 活动 |
| pbi_dim_user[user_key] | pbi_fct_sessions / pbi_fct_orders / pbi_fct_order_items 的 [user_key] | 活动 |
| pbi_dim_channel[channel_key] | 三张事实表的 [channel_key] | 活动 |
| pbi_dim_device[device_key] | 三张事实表的 [device_key] | 活动 |
| pbi_dim_geo[geo_key] | 三张事实表的 [geo_key] | 活动 |
| pbi_dim_product[product_key] | pbi_fct_order_items[product_key]、pbi_fct_product_funnel[product_key] | 活动 |
| pbi_dim_date[date_key] | pbi_dim_user[first_seen_date_key] | **非活动**（虚线，只在“New Users”度量值里通过 `USERELATIONSHIP` 启用） |

- `funnel_steps` 和 `agg_cohort_retention` **不建任何关系**。
- **不要**在 pbi_fct_orders 和 pbi_fct_sessions 之间建关系。事实表之间直接相连会造成歧义；`session_key` 只作为普通字段保留。
- 如果 Power BI 自动建了你不需要的关系，选中后按 Delete 删除。

最后选中 `pbi_dim_date` 表 → 右键 → **标记为日期表** → 选择 `date` 列。时间智能函数必须有这一步才能正常工作。

## 第 4 步：写 DAX 度量值
1. 依次点 **主页 → 输入数据**，表名填 `_Measures`，点 **加载**。
2. 选中 `_Measures` 表，点 **新建度量值**，从 `dax_measures.dax` 复制一个度量值进去，回车。重复这个操作，直到全部加完（约 50 个）。
3. 设置格式：所有比率类度量值（Rate、%、Share、CVR、CI）设成 **百分比**、2 位小数；Revenue、AOV 设成 **货币**。
4. 先做一个“验收页”：放几张卡片图，分别显示 Sessions、Users、Orders、Revenue、Buyers、Session Conversion Rate、AOV，和 `expected_values.md` 第 1 部分逐项对照。

---

## 第 5 步：四页报表

### 第 1 页：增长总览（Growth Overview）
**回答的问题**：这三个月的流量和收入走势如何？节日对业务有什么影响？
- 切片器：`pbi_dim_date[date]`（日期范围）、`pbi_dim_device[device_category]`、`pbi_dim_channel[channel_group]`
- KPI 卡片：Sessions、Users、New Users、Orders、Revenue、Session Conversion Rate、AOV
- 折线图：X 轴 `pbi_dim_date[date]`，Y 轴 Sessions，次要 Y 轴 Revenue。把 `retail_event` 拖进 **工具提示**，鼠标悬停时可以看到黑五、圣诞等节日。
- 簇状柱形图：X 轴 `pbi_dim_date[year_month]`，值 Revenue；工具提示放 Revenue MoM %
- 卡片：Revenue WoW %、Revenue Rolling 7D
- 注意：数据只覆盖 2020-11 到 2021-01，**没有同比**，所以只做周环比、月环比和滚动 7 天。

### 第 2 页：转化漏斗（Conversion Funnel）
**回答的问题**：用户在哪一步流失最多？不同设备、不同渠道有没有差异？
- 漏斗图：类别 `funnel_steps[step_label]`，值 **Funnel Sessions**；在“排序”里按 step_label 升序
- 表格：行 `pbi_dim_device[device_category]`，列 View Rate、View to Cart、Cart to Checkout、Checkout to Purchase、Session Conversion Rate
- 条形图：轴 `pbi_dim_channel[channel_group]`，值 Session Conversion Rate
- 文本框说明：
  1. 本页用的是**开放漏斗**口径，即会话里只要发生过某一步就算到达。
  2. 46% 的结账发生在用户后来的会话里（见 SQL 分析第 1 节），因此会话级漏斗会低估加购的作用。

### 第 3 页：留存与客户价值（Retention & Customers）
**回答的问题**：新用户还会回来吗？哪些客户最值得维护？
- 矩阵：行 `agg_cohort_retention[cohort_week]`，列 `week_offset`，值 **Retention %**
  - 筛选器：`is_partial_cohort` = False（10-26 那周只有一天数据，排除掉）
  - 设置条件格式：选中值 → **单元格元素 → 背景色 → 渐变**，做成热力图
- 折线图：X 轴 `week_offset`，值 Retention %。得到的是各 Cohort 按人数加权的平均留存曲线。
- 条形图：轴 `pbi_dim_user[rfm_segment]`（筛选器排除 “Non-buyer”），值 RFM Buyers 和 RFM Revenue Share
- 卡片：Repeat Rate（11.85%）、Next-day Repeat Rate（5.04%），旁边用文本框说明两个复购口径的区别
- ⚠️ RFM 是截至 2021-02-01 的快照，**不应该随日期切片器变化**。选中日期切片器 → 格式 → **编辑交互**，把它对 RFM 相关图表的交互设为“无”。

### 第 4 页：渠道与商品（Channel & Product）
**回答的问题**：哪个渠道带来的流量质量最好？哪些商品、品类贡献了收入？
- 表格：行 `pbi_dim_channel[channel_group]`，列 Sessions、Session Conversion Rate、CVR CI Low、CVR CI High、Revenue、Revenue per Session、Revenue Share
- 条形图：轴 `pbi_dim_product[item_name]`，值 Product Revenue；筛选器选 **前 N 个 = 15，按 Product Revenue**
- 树状图：组 `pbi_dim_product[item_category]`，值 Product Revenue
- 帕累托图（折线和簇状柱形图）：X 轴 `pbi_dim_product[product_key]`，按 Product Revenue 降序排列；柱 = Product Revenue，线 = Cumulative Revenue Share；在 80% 处加一条常量线
- 文本框说明：
  1. 浏览事件里的商品 ID 和购买事件里的商品 ID 基本对不上，所以不展示商品级“浏览→购买”转化率。
  2. 没有广告成本数据，所以不计算 ROI。

### （加分项）下钻页：渠道详情（Channel Detail）
1. 新建一页，在 **可视化 → 钻取** 区域，把 `pbi_dim_channel[channel_group]` 拖进“钻取”框。
2. 页面内容：按日的 Sessions 和 Revenue 折线图、设备拆分的饼图、Top 10 商品。
3. 回到第 4 页，在渠道表格的某一行上 **右键 → 钻取 → 渠道详情**，就会跳到这个渠道的明细页。
4. 页面右上角会自动出现返回按钮。

---

## 第 6 步：常见问题排查
| 现象 | 原因 | 解决 |
|---|---|---|
| Users 明显少于 270,154 | user_key 被识别成小数，精度丢失 | 在 Power Query 里把它改成**文本** |
| 关系建不上，提示“两列都不唯一” | 维度表的 key 有重复，通常也是类型问题导致的 | 同上 |
| WoW / MoM 显示空白 | 日期表没有标记 | 第 3 步最后的“标记为日期表” |
| New Users 等于 0 | 非活动关系没有建立 | 补建 dim_date → dim_user[first_seen_date_key]，并设为非活动 |
| Product Revenue 比 Revenue 少 $79 | 正常：数据混淆导致商品金额合计和订单金额不一致 | 在报表注释里说明 |

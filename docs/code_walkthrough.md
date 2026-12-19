# 代码讲解：面试时能逐行说清楚的关键 SQL 和 Python

按“这段代码解决什么问题 → 怎么写的 → 为什么这样写 → 可能被追问什么”来组织。

---

## A. BigQuery SQL

### A1. 展开嵌套的事件参数（`models/10_staging.sql`）
GA4 的 `event_params` 是一个数组，每个元素是 `STRUCT<key, value STRUCT<string_value, int_value, ...>>`。取某个参数用相关子查询：
```sql
(SELECT value.int_value FROM UNNEST(event_params) WHERE key = 'ga_session_id') AS ga_session_id
```
- **为什么不直接 `CROSS JOIN UNNEST`**：那样一个事件会按参数个数被拆成很多行，后面还得再聚合回来。用子查询，一个事件始终只占一行。
- **为什么只读一次原始表**：原始表约 1.1 GB。每读一次都计入免费额度，所以先落一张 `stg_events`，后面所有表都从它读。
- **追问：为什么不分区？** BigQuery Sandbox 会让分区 60 天后自动过期，2020 年的数据分区建好后会被立刻删除。我们实际踩过这个坑：表被清空，测试却“全部通过”。后来改成只聚簇（`CLUSTER BY user_pseudo_id, event_name`），并新增了“行数必须与源表一致”的测试，空结果一律判为 FAIL。

### A2. 会话渠道：取第一个有来源的组合（`models/20_facts.sql`）
```sql
ARRAY_AGG(IF(COALESCE(event_source, event_medium) IS NULL, NULL,
             STRUCT(event_source AS src, event_medium AS med))
          IGNORE NULLS ORDER BY event_ts LIMIT 1)[SAFE_OFFSET(0)] AS first_touch
```
- 原来写的是 `MAX(source), MAX(medium)`。这两个 MAX 是**各自独立**取最大值的，可能把 A 事件的 source 和 B 事件的 medium 拼在一起。65,446 个会话包含多个来源，结果有一部分被错归到“自引荐”。
- `ARRAY_AGG(STRUCT … ORDER BY … LIMIT 1)` 把 source 和 medium 当作一个整体，取最早的那一对。`SAFE_OFFSET(0)` 保证没有来源时返回 NULL，而不是报错。
- **追问：怎么发现这个错误的？** 第 1 阶段得出的“referral 转化率 2.8%”和建模后的结果对不上。逐层排查后，在数据测试里找到了多来源会话的数量。

### A3. 订单去重和复购间隔（`models/20_facts.sql`）
```sql
ROW_NUMBER() OVER (PARTITION BY user_pseudo_id, transaction_id ORDER BY event_ts) AS rn   -- 只保留 rn = 1
ROW_NUMBER() OVER (PARTITION BY o.user_pseudo_id ORDER BY o.event_ts)                  AS order_no
TIMESTAMP_DIFF(o.event_ts, LAG(o.event_ts) OVER (PARTITION BY o.user_pseudo_id ORDER BY o.event_ts), SECOND) / 86400
                                                                                       AS days_since_prev_order
```
- 同一个 transaction_id 可能被重复上报，所以用窗口函数去重，而不是 `DISTINCT`：`DISTINCT` 遇到时间戳不同的重复行就去不掉。
- 第几单（`order_no`）和距上一单的天数（`LAG`）在建模时就算好，后面的复购分析和 Power BI 都直接复用，保证口径一致。
- **追问：transaction_id 为空的购买事件怎么处理？** 一共 906 条，没有订单号就无法去重，所以排除在订单表外，并记录在数据质量报告里。

### A4. Cohort 留存中的右删失（`analysis/02_cohort_retention.sql`）
```sql
UNNEST(GENERATE_ARRAY(0, DATE_DIFF(DATE '2021-01-25', cw.cohort_week, WEEK(MONDAY)))) AS off
...
MAX(IF(g.week_offset = 0, c.active_users, NULL)) OVER (PARTITION BY g.cohort_week) AS cohort_size
```
- `GENERATE_ARRAY` 为每个 Cohort 只生成**能观察到的**周。这样没人回访的周显示为 0；还没到来的周（右删失）不输出，避免被误读成“0% 留存”。
- 分母用窗口函数从第 0 周的行里取，不用再 JOIN 一次。

### A5. Wilson 置信区间（`analysis/05_channel.sql`）
```sql
(p + z*z/(2*n) ± z*SQRT(p*(1-p)/n + z*z/(4*n*n))) / (1 + z*z/n)
```
- 普通的 Wald 区间（p ± 1.96√(p(1−p)/n)）在 p 接近 0 或 n 很小时会失真，甚至出现负数下限。Affiliates 渠道只有 2 次转化，Email 渠道只有 197 个会话，正是这种情况。
- Power BI 里用 DAX 写了同一个公式（`CVR CI Low/High`），两边口径一致。

### A6. 帕累托累计占比（`analysis/06_product.sql`）
```sql
SUM(revenue) OVER (ORDER BY revenue DESC ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) / SUM(revenue) OVER ()
```
- 必须写 `ROWS` 而不是默认的 `RANGE`。默认情况下，收入相同的商品会被一起累加，曲线就会出现台阶。

### A7. 数据测试（`tests/data_tests.sql`）
35 条测试，每条输出 `test_name, status, detail`：
- 行数检查；
- 主键唯一、关键字段非空；
- 外键检查：`LEFT JOIN 维度 WHERE 维度.key IS NULL`，结果必须为 0；
- 对账：会话事件数合计等于源表事件数；会话收入合计等于订单收入合计（精确到分）；用户表行数等于源表去重后的用户数；
- 一致性：例如“商品金额合计与订单金额相差超过 $1 的订单”，共 79 笔，由数据混淆造成，标为 WARN。

结果是 32 条 PASS、3 条 WARN（原因都已记录）、0 条 FAIL。

---

## B. Power BI / DAX（`powerbi/dax_measures.dax`）
```DAX
New Users = CALCULATE([Users], USERELATIONSHIP(pbi_dim_date[date_key], pbi_dim_user[first_seen_date_key]))
Funnel Sessions = SWITCH(SELECTEDVALUE(funnel_steps[step_order]), 0, [Sessions], 1, [Sessions with View], ...)
Product Revenue Rank = RANKX(ALLSELECTED(pbi_dim_product[product_key]), [Product Revenue])
```
- **非活动关系 + `USERELATIONSHIP`**：日期表通过会话表已经能筛选到用户表。如果再加一条“日期 → 首访日期”的活动关系，就会出现两条筛选路径，产生歧义。所以这条关系设为非活动，只在需要时临时启用。
- **漏斗用一张辅助表配合 `SWITCH`**：漏斗的 6 个步骤来自同一张事实表的 6 个字段，要先变成“行”，才能放进漏斗图。
- **`ALLSELECTED` 和 `ALL` 的区别**：`ALLSELECTED` 保留切片器的筛选，排名只在当前选择的范围里计算。

---

## C. Python：实验分析（`scripts/20_criteo_ab_test.py`）

### C1. ITT 和置信区间
```python
diff = p1 - p0
se_unpooled = sqrt(p1(1-p1)/n1 + p0(1-p0)/n0)        # 用于置信区间
se_pooled   = sqrt(p(1-p)(1/n1 + 1/n0))              # 用于 z 检验：原假设下两组的比例相同
```
**追问：为什么置信区间和检验用的标准误不一样？** 检验是在原假设“两组相等”的前提下进行的，所以合并两组估计比例；置信区间不假设两组相等，所以分别估计。

### C2. MDE
```python
mde = (z_{1-α/2} + z_{1-β}) * sqrt(p0(1-p0) * (1/n1 + 1/n0))
```
- 1/n1 + 1/n0 主要由较小的那组决定：对照组只占 15%，限制了精度。
- 用 statsmodels 的 `NormalIndPower` 独立复算，结果一致（0.12719%）。

### C3. CACE（工具变量）
- CACE = ITT(结果) ÷ ITT(曝光)。对照组的曝光率是 0，所以分母等于处理组的曝光率 3.6%。
- 置信区间用 bootstrap 估计：按组别 × 曝光 × 结果的格子做多项分布重抽样，速度很快，而且对二元数据是精确的。

### C4. AIPW（双重稳健）
```python
psi = m1 - m0 + T*(Y - m1)/e - (1-T)*(Y - m0)/(1-e)
ATE = psi.mean();  SE = psi.std() / sqrt(n)
```
- `m1`、`m0` 是两组的结果模型，`e` 是倾向得分，都用 5 折交叉拟合：每个样本的预测都来自**没见过它**的模型，避免过拟合造成偏差。
- 倾向得分裁剪到 [0.01, 0.99]，防止极端权重。
- **追问：什么情况下 AIPW 会出错？** 两个模型都设定错误；或者存在没有观测到的混杂变量。在本数据里，这个变量就是“实验编号”，它没有提供。

## D. Python：Uplift（`scripts/21_criteo_uplift.py`）
- **S-learner**：一个模型，把 treatment 当作特征；uplift = f(x, T=1) − f(x, T=0)。
- **T-learner**：两组各训练一个模型；uplift = f1(x) − f0(x)。
- **Class Transformation**：构造 z = T·Y + (1−T)(1−Y)。在 50/50 分组下，uplift = 2P(z=1|x) − 1。分组是 85/15，所以要用样本权重把两组平衡到 50/50。
- **评估**：Qini 曲线以随机投放为基线；按预测十分位看**实际**的处理组 − 对照组差值；再用 IPW 修正后的结果做复核。
- **追问：为什么在验证集上选模型、测试集只评估一次？** 如果在测试集上挑模型，测试分数就会被“选中”，变成乐观偏差。

## E. Python：会话购买预测（`scripts/30_ga4_conversion_model.py`）
```python
tp = s.groupby(["user_key", "date_key", "ga_session_number"])[cols].sum()   # 时间点
tp[f"prior_{c}"] = tp.groupby("user_key")[c].cumsum() - tp[c]               # 不包含当前时间点的累计和
```
- **不包含当前时间点的累计和**，是防止泄漏的核心：每个会话只能看到同一用户在**更早时间点**的行为。
- 并列（同一天、同一会话序号）的会话合成一个时间点，彼此看不到对方的结果。
- 有 3 个单元测试锁定这个行为。其中一个是：把当前会话的结果改掉，检查它自己的特征是否保持不变。
- **追问：为什么要专门训练一个“泄漏模型”？** 用它把泄漏的后果量化出来（ROC 0.998 对 0.839）。这样面试时能说明：0.99 的 AUC 往往意味着出了问题，而不是模型很好。

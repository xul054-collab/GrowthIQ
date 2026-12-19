# 简历条目与面试准备

> 下面每个数字都能在 `reports/` 中找到出处。简历上不要写成“提升了收入 X%”：这是公开数据上的分析，没有真实上线，也没有成本数据。合适的写法是“识别出…”“量化了…”“发现并修正了…”。

## 1. 简历条目（英文，按岗位挑 3–4 条）
**GrowthIQ — User Growth & Marketing Experiment Analytics** | BigQuery SQL · Power BI · Python | [GitHub 链接] · [演示页链接]

- Built a **BigQuery star schema** (4 fact tables, 6 dimensions, RFM mart) from 4.3M raw GA4 e-commerce events using CTEs, window functions and `ARRAY_AGG`/`UNNEST`; enforced quality with **35 automated data tests** (PK, FK, source reconciliation), catching a channel mis-attribution bug that affected 65K sessions.
- Wrote **SQL funnel, cohort-retention, repeat-purchase, RFM, channel and Pareto analyses**; found that 79% of sessions never reach a product page and that "at-risk high-value" customers (19% of buyers) generate **33% of revenue**, prioritizing a win-back segment.
- Designed a **Power BI semantic model** (~50 DAX measures incl. Wilson confidence intervals, `USERELATIONSHIP` cohorts and time intelligence), with every measure reconciled to SQL results.
- Analyzed a **1.4M-user randomized ad experiment** (Criteo): SRM and balance checks, CIs, MDE/power, and IV (CACE) estimates; detected pooled-test confounding with a propensity model and used **doubly robust AIPW**, finding the unadjusted estimate about 43% above the adjusted one (visits +0.72 pp, 95% CI 0.63–0.80).
- Built **uplift models** (S/T-learner, LightGBM) evaluated on a held-out test set (Qini 0.090 vs 0.015 random); targeting the top 10% of users captured ~84% of incremental visits.
- Developed a **leakage-safe purchase-propensity model** with an out-of-time split and unit-tested history features; PR-AUC 0.067 vs 0.030 baseline, with the top 10% of sessions capturing 55% of purchases (5.5× lift).

## 2. 简历条目（中文版）
- 基于 430 万条 GA4 原始事件，用 BigQuery SQL（CTE、窗口函数、ARRAY_AGG/UNNEST）搭建**星型数据模型**（4 张事实表、6 张维度表、RFM 主题表），编写 **35 项自动化数据测试**，发现并修复了影响 6.5 万个会话的渠道归因错误。
- 用 SQL 完成漏斗、Cohort 留存、复购、RFM、渠道和帕累托分析：79% 的会话没有进入商品页；“高价值、即将流失”的客户只占买家的 19%，却贡献了 **33% 的收入**，据此确定了召回的优先人群。
- 搭建 **Power BI 语义模型**（约 50 个 DAX 度量值，包含 Wilson 置信区间、USERELATIONSHIP 和时间智能），所有度量值都和 SQL 结果逐项核对一致。
- 分析 **140 万用户的随机广告实验**（Criteo）：完成 SRM 和平衡检验、置信区间、MDE、工具变量（CACE）分析；用倾向得分模型发现多个实验拼接带来的混杂，用**双重稳健 AIPW** 修正后，访问提升为 +0.72 个百分点 [0.63, 0.80]；未调整的估计比它高约 43%，提示需要考虑样本构成与潜在混杂。
- 构建 **Uplift 模型**（S/T-learner + LightGBM），在独立测试集上 Qini 达到 0.090（随机投放为 0.015）；只投放前 10% 的用户，就能拿到约 84% 的增量访问。
- 构建**严格防止泄漏的会话购买预测模型**：按时间切分，历史特征有单元测试保护；PR-AUC 0.067（基线 0.030），前 10% 的会话覆盖 55% 的购买（Lift 5.5 倍）。

## 3. 30 秒项目介绍（电梯演讲）
> “GrowthIQ 是我用两份真实公开数据做的增长分析项目。GA4 这条线：我在 BigQuery 里把 430 万条事件建成星型模型，写了 35 个数据测试，做了漏斗、留存、RFM 和渠道分析，在 Power BI 里搭了报表，还做了一个在会话开始时预测购买的模型，重点是防止数据泄漏。Criteo 这条线：我把 140 万用户的广告实验当作 A/B 测试来分析，发现数据是多个实验拼接的，未调整的估计比 AIPW 调整后的结果高约 43%，说明要考虑样本构成和潜在混杂，所以我以 AIPW 结果为主，再用 Uplift 模型找出最值得投放的 10% 用户。”

## 4. 面试问题和回答要点

### SQL 与数据建模
1. **事实表的粒度怎么定？** 先问业务要在什么层级上计数。会话、订单、订单 × 商品是三种不同的粒度，混在一张表里会重复计数。
2. **为什么用星型模型，而不是一张大宽表？** 维度只存一份，便于复用和保持一致；BI 工具的筛选沿着“一对多”关系传递，行为可以预测。
3. **怎么保证模型的数据是对的？** 35 项测试：唯一、非空、外键、和源表对账。还要强调一个教训：空表会“通过”所有测试，所以必须有行数测试，结果为 NULL 时判为 FAIL。
4. **ROW_NUMBER、RANK、DENSE_RANK 有什么区别？** 订单去重用 ROW_NUMBER，因为它必须唯一；收入排名用 RANK，因为并列时应该同名次。
5. **怎么处理 GA4 的嵌套字段？** 用相关子查询从 `UNNEST(event_params)` 里取值，保持一个事件一行；商品明细（items）才真正需要展开成多行。
6. **为什么复购率有两个口径？** 58% 的“第二单”发生在同一天，更像拆单或补单。所以报告了 11.9%（全部）和 5.0%（隔天及以后）两个数，并说明各自的用途。
7. **什么是右删失？** 数据结束后还没发生的事件，不能当作 0。Cohort 矩阵里这些格子不输出。

### Power BI
8. **为什么不能有双向筛选？** 会造成歧义路径和性能问题。用 USERELATIONSHIP 或 CROSSFILTER 按需启用即可。
9. **CALCULATE 做了什么？** 修改筛选上下文；如果在行上下文中，还会先把它转换成筛选上下文。
10. **为什么 user_key 要设成文本？** 它看起来像小数，被识别成数字会丢失精度、把不同用户合并，导致关系失败。

### 实验与统计
11. **拿到一个 A/B 测试结果，先检查什么？** 样本比例失衡（SRM）、协变量平衡、实验期是否完整、有没有新奇效应、指标定义是否一致。
12. **p 值怎么解释？** 在“没有效果”的前提下，看到这么极端或更极端结果的概率。它不是“结论为真”的概率。
13. **MDE 是什么？怎么降低？** 在给定功效下能稳定检测出的最小效应。可以增加样本量、让分组更均衡、用 CUPED 或协变量调整降低方差，或者换一个更敏感的指标。
14. **为什么要做协变量调整？随机实验不是不需要吗？** 理论上不需要。但这里倾向得分 AUC 为 0.509，说明分组和特征有关（多个实验拼接），调整后效应从 1.03 降到 0.72 个百分点。这说明“检查假设”比“套公式”更重要。
15. **ITT 和 CACE 的区别？** ITT 是“分到广告组”的平均效果，是业务真正能决定的；CACE 是“真正看到广告”的效果 = ITT ÷ 曝光率，需要排他性假设。
16. **为什么不能直接比较看到广告和没看到的人？** 曝光由竞价决定，本身就挑出了活跃用户（41.5% 对 3.5%），属于选择偏差。
17. **双重稳健是什么意思？** 倾向得分模型和结果模型，只要有一个正确，估计就是一致的；交叉拟合可以避免过拟合偏差。
18. **多重比较怎么办？** 本项目只设了两个预先确定的主要指标（访问、转化）。如果有很多指标或很多分组，就用 Bonferroni 或 BH 校正，或者事先确定一个主要指标。

### 建模
19. **Uplift 模型和普通响应模型有什么不同？** 响应模型预测“谁会买”；Uplift 模型预测“谁会**因为干预**而买”。前者会把预算浪费在本来就会买的人身上。
20. **Qini 曲线怎么读？** 按预测的 uplift 从高到低投放，纵轴是累计增量；曲线和随机投放直线之间的面积越大越好。
21. **怎么避免目标泄漏？** 只用决策时点已知的特征（白名单），历史特征只来自更早的会话，按时间切分，预处理只在训练集上拟合，并写单元测试。用“泄漏模型 ROC 0.998”来说明危害。
22. **类别不平衡时用什么指标？** PR-AUC、Lift@k、Recall@k，不用准确率。也不急着过采样，因为排序指标不受它影响，概率可以单独做校准。
23. **为什么做 Platt 校准？** 训练期是节日季，购买率比测试期高，预测概率整体偏高；校准只修正概率的绝对水平，不改变排序。
24. **S-learner 和 T-learner 怎么选？** 在验证集上比较。S-learner 对微小的 uplift 更稳定；T-learner 更灵活，但对照组样本少时方差大。

### 业务与沟通
25. **如果只能给管理层一条建议？** 把广告预算集中在预测 uplift 最高的 10% 用户上（可获得约 84% 的增量访问），同时用小比例的随机对照组持续验证。
26. **付费搜索转化率低，是不是应该砍掉？** 不能直接下结论：没有成本数据，也不知道它对其他渠道有没有助攻作用。应该先拿到成本，再做地理或时间维度的增量实验。
27. **你在项目里犯过什么错？怎么发现的？** 渠道字段用 MAX 导致来源和媒介错配；Sandbox 分区过期导致表被清空。两次都是靠“结果和上一阶段对不上”加上数据测试发现的，之后补了行数和配对测试。
28. **这个项目的局限？** 没有成本数据；Criteo 特征是匿名的；GA4 浏览和购买事件的商品 ID 对不上；分析结论没有经过真实上线验证。
29. **如果有更多时间或数据，下一步做什么？** 用 Criteo 全量数据并按实验编号分层；在 GA4 里只用首个事件定义渠道；做跨会话的用户级漏斗；接入成本数据做 ROI 分析。
30. **这个项目和你另一个项目有什么区别？** GrowthIQ 只做分析和统计推断，不做 Web 应用、AI Agent 或自动化报告系统，重点是 SQL 建模、BI、实验设计和因果推断。

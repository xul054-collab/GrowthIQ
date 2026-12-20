# GrowthIQ：互联网用户增长与营销实验分析

[English](README.md) · **中文**

> 本项目是基于官方公开数据集的独立研究项目（Google 发布的 Google Merchandise Store GA4 样本；Criteo AI Lab 发布的 Criteo Uplift Prediction Dataset），与 Google、Criteo 不存在雇佣或商业合作关系，也未获得其认可。

基于两份真实公开数据的端到端分析作品集，面向**商业分析师 / 数据分析师 / 增长分析师**岗位：在 BigQuery 中用 SQL 搭建数据模型，搭建 Power BI 语义模型，对 140 万用户的广告实验做因果推断，并建立防止数据泄漏的购买预测模型。

> 以下所有数字都由本仓库的代码从公开原始数据计算得出。两份数据都没有成本和毛利字段，所以全文不给出任何 ROI 或利润数字；盈亏平衡只给公式，示例成本一律标注为假设。两份数据来自不同平台，**从未关联**。

**在线演示页：** https://xul054-collab.github.io/GrowthIQ/ （中文，[English](https://xul054-collab.github.io/GrowthIQ/en.html)）· **管理层报告：** [`docs/final_report.md`](docs/final_report.md)

| 模块 | 数据 | 业务问题 |
|---|---|---|
| **GA4 电商** | Google Merchandise Store 的 GA4 混淆样本（BigQuery 公共数据集）· 430 万事件 · 36 万会话 · 27 万用户 · 2020-11 至 2021-01 | 用户在哪里流失？哪些渠道和客户贡献收入？能否在会话开始时识别买家？ |
| **Criteo 广告实验** | Criteo Uplift v2（AdKDD @ KDD 2018），10% 样本 · 140 万用户 · 85/15 随机分组 | 广告是否真的带来增量访问和转化？应该投给谁？ |

## 主要发现
**GA4（SQL + Power BI + 机器学习）**
- **漏斗**：78.6% 的会话从未打开商品页，看过商品的会话中 80% 没有加购，所以提升漏斗前端比优化结账更重要。按事件时间排序的严格漏斗验证了流失位置（会话级：浏览 21.4% → 加购 19.7% → 结账 35.7% → 支付 70.7% → 购买 74.0%）。开放口径的 11,106 个结账会话中，只有 5,416 个在同一会话内按顺序先浏览、再加购，说明很多结账依赖更早的会话（也可能受数据混淆影响）。
- **留存**：12 月（节日季）新用户的第 1 周留存为 2.5–3.3%，11 月为 5.1–6.7%，节日季拉来的更像一次性礼品购买。
- **复购**：整体复购率 11.9%，但 58% 的“第二单”与首单在同一天；隔天及以后的真实复购率为 **5.0%**。
- **RFM**：“高价值、即将流失”的买家占 18.7%，却贡献 **32.6% 的收入**（平均 62 天未下单），应优先召回。
- **渠道**（Wilson 95% 置信区间）：外部推荐 3.89% [3.66, 4.12]，自然搜索 1.61% [1.54, 1.69]，付费搜索 0.61% [0.46, 0.81]。32% 的收入记在商店自身域名（自引荐）名下，需要修复引荐排除设置。
- **会话开始时的购买预测**（在 2021 年 1 月数据上按时间外推测试）：LightGBM 的 PR-AUC 为 **0.067 [0.059, 0.078]**，逻辑回归为 0.030，购买率基线为 0.0097；得分前 10% 的会话包含 **55% 的购买（Lift 5.5 倍）**。另有一个故意泄漏的模型，ROC 达到 0.998，只用于演示泄漏的危害。

**Criteo（因果推断）**
- 随机化有效（无样本比例失衡，p = 0.998），但交叉拟合的倾向得分模型（AUC 0.509）显示这份数据拼接了多个实验，直接相减会有偏差。
- 双重稳健 **AIPW** 估计：访问率 **+0.72 pp [0.63, 0.80]**（+19%），转化率 **+0.10 pp [0.08, 0.12]**（+52%）。未经调整的估计（+1.03 pp）比 AIPW 调整后的结果（+0.72 pp）高约 43%，提示需要考虑样本构成与潜在混杂因素；这并不能证明真实偏差恰好是 43%。Criteo 官方说明公开数据经过匿名化和非均匀抽样，无法从中推算原始广告的真实增量水平，因此这里的效应只代表公开样本内的结果。
- 真正看到广告的效应（工具变量 / CACE）：访问率 +20.3 pp；处理组中只有 3.6% 的人实际看到广告。
- **Uplift 建模**（60/20/20 切分，测试集只评估一次）：S-learner 的 Qini 为 0.090 [0.072, 0.109]，随机为 0.015。只投预测 uplift 最高的 10% 用户，就能拿到约 **84% 的增量访问**（IPW 修正），盈亏平衡门槛约降到全量投放的 1/8。

## Power BI 报表
在 Power BI Desktop 中基于 GA4 星型模型完成的四页报表（10 张表，59 个 DAX 度量值）。所有卡片数字都与 BigQuery SQL 的结果一致，见 [`powerbi/expected_values.md`](powerbi/expected_values.md)。

| | |
|---|---|
| ![增长总览](reports/powerbi/01_growth_overview.png) | ![转化漏斗](reports/powerbi/02_conversion_funnel.png) |
| ![留存与用户分层](reports/powerbi/03_retention_customers.png) | ![渠道与商品](reports/powerbi/04_channel_product.png) |

项目文件在 [`powerbi/pbip/`](powerbi/pbip)（PBIP 格式：TMDL 语义模型 + PBIR 报表定义），由 [`powerbi/build_pbip.py`](powerbi/build_pbip.py) 生成。打开方法：把 `pbi_*` 表导出到 `powerbi/data/`，运行 `python powerbi/build_pbip.py <输出文件夹> "<输出文件夹>\data\"`（会生成报表和压缩后的数据），在 Power BI Desktop 中打开 `GrowthIQ.pbip`，点“刷新”。数据文件和 `.pbix` 不放进仓库。

## 架构
详见 [`docs/architecture.md`](docs/architecture.md)。
```
GA4 公共数据 ─► BigQuery 清洗层 ─► 星型模型（4 张事实表、6 张维度表、RFM 主题表）─► 35 项数据测试
                                ├─► 6 类分析 SQL ─► reports/analysis
                                └─► pbi_* 导出表 ─► Power BI（59 个 DAX 度量值，4 页报表）
                                                 └─► Python 会话购买预测模型
Criteo 公共数据 ─► Python A/B 分析（SRM、平衡检验、ITT、MDE、CACE、AIPW）─► Uplift 模型
```

## 目录
```
sql/bigquery/models/     00 初始化（UDF）· 10 清洗层 · 20 事实表 · 30 维度表 · 40 RFM · 50 Power BI 导出
sql/bigquery/tests/      35 项数据测试（行数、唯一、非空、外键、对账）
sql/bigquery/analysis/   漏斗 · Cohort 留存 · 复购 · RFM · 渠道（Wilson 区间）· 商品（帕累托）· 检查
powerbi/                 PBIP 项目（pbip/）及生成脚本 · DAX 度量值 · 模型关系 · 搭建指南 · 验收数值
scripts/20-21            Criteo 实验分析与 Uplift 建模
scripts/30               GA4 会话购买预测（按时间切分，防泄漏测试）
tests/                   pytest：实验统计 + 防泄漏（8 个测试）
docs/                    数据来源与许可证 · 数据字典 · 数据质量 · 星型模型 · 各阶段说明 · 管理层报告 · 代码讲解 · 简历与面试准备
reports/                 结果文件（CSV / JSON / PNG）
```

## 技术栈
BigQuery SQL（CTE、窗口函数、`ARRAY_AGG`/`UNNEST`、UDF）· Power BI / DAX · Python（pandas、NumPy、SciPy、statsmodels、scikit-learn、LightGBM、scikit-uplift、matplotlib）· pytest

## 复现
```bash
pip install -r requirements.txt
python scripts/01_fetch_criteo.py && python scripts/02_clean_profile_criteo.py
python scripts/20_criteo_ab_test.py      # 双核约 5 分钟
python scripts/21_criteo_uplift.py       # 约 4 分钟
python -m pytest tests/
```
GA4：创建免费的 BigQuery Sandbox 项目，按顺序运行 `sql/bigquery/models/00…50`，再运行 `sql/bigquery/tests/data_tests.sql` 和 `sql/bigquery/analysis/*.sql`。把 10 张 `pbi_*` 表导出到 `powerbi/data/`，然后运行 `python scripts/30_ga4_conversion_model.py`。详细步骤见 `docs/ga4_bigquery_setup.md` 和 `powerbi/powerbi_guide.md`。

## 数据与许可证
- **Criteo Uplift Prediction Dataset**：CC BY-NC-SA 4.0（署名，仅限非商业使用）。Diemert E., Betlei A., Renaudin C., Amini M.-R. *A Large Scale Benchmark for Uplift Modeling.* AdKDD & TargetAd @ KDD 2018。
- **GA4 电商混淆样本**：Google BigQuery 公共数据集（`bigquery-public-data.ga4_obfuscated_sample_ecommerce`），含占位值，本项目只展示聚合结果。
- 原始数据文件不在仓库中重新分发（见 `.gitignore`），详见 [`docs/data_sources.md`](docs/data_sources.md)。

## 局限
没有成本和毛利数据（不计算 ROI）；Criteo 特征已匿名化（只能给出打分，无法描述用户画像）；GA4 浏览和购买事件中的商品 ID 几乎对不上，因此不报告商品级浏览→购买转化率；会话渠道可能部分依赖会话内的事件（敏感性分析见 `docs/ga4_conversion_model.md`）。

---
作者：Xuanyu Liu · 加州大学圣地亚哥分校

## 独立研究：AI 订阅商业化
[`research/ai_monetization/`](research/ai_monetization) 是一项独立的单位经济与实验设计研究（参数均为假设，不是任何公司的数据），与本项目的 GA4、Criteo 数据无关。

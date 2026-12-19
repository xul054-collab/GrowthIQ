# GrowthIQ 技术架构

```mermaid
flowchart LR
  subgraph S1["数据源（公开数据，两条线互不关联）"]
    GA["GA4 混淆电商样本<br/>BigQuery 公共数据集<br/>4.30M 事件 · 2020-11 至 2021-01"]
    CR["Criteo Uplift v2<br/>10% 样本 · 1.40M 用户<br/>scikit-uplift"]
  end

  subgraph S2["GA4 线：BigQuery SQL（Sandbox，零费用）"]
    STG["staging<br/>stg_events · stg_event_items<br/>扁平化 event_params / UNNEST items"]
    FCT["facts<br/>fct_sessions · fct_orders<br/>fct_order_items · fct_product_funnel"]
    DIM["dimensions<br/>dim_date · dim_user · dim_channel<br/>dim_device · dim_geo · dim_product"]
    MART["marts<br/>mart_user_rfm"]
    TST["35 项数据测试<br/>行数 · 唯一 · 非空 · 外键 · 对账"]
    ANA["6 类分析 SQL<br/>漏斗 · Cohort · 复购 · RFM · 渠道 · 商品"]
    PBX["pbi_* 导出视图（10 张）"]
  end

  subgraph S3["展示与建模"]
    PBI["Power BI 星型模型<br/>~50 个 DAX 度量值 · 4 页报表"]
    ML["Python：会话购买预测<br/>按时间切分 · 防泄漏 · LightGBM"]
  end

  subgraph S4["Criteo 线：Python 因果推断"]
    AB["实验分析<br/>SRM · 平衡 · ITT · MDE · CACE<br/>OLS / 分层 / AIPW"]
    UP["Uplift 建模<br/>S / T-learner · Class Transformation<br/>Qini · 定向投放测算"]
  end

  GA --> STG --> FCT --> DIM --> MART
  FCT --> TST
  DIM --> TST
  FCT --> ANA
  DIM --> ANA
  MART --> PBX
  FCT --> PBX
  DIM --> PBX
  PBX -->|"CSV（已用 pandas 核验）"| PBI
  PBX --> ML
  CR --> AB --> UP

  ANA --> RPT["管理层报告 · 演示页 · README"]
  PBI --> RPT
  ML --> RPT
  UP --> RPT
```

## 分层职责
| 层 | 工具 | 产出 | 质量保证 |
|---|---|---|---|
| 采集 | BigQuery 控制台（Sandbox）、scikit-uplift | 原始事件表、Criteo 10% 样本 | 和公共表 COUNT 对账；许可证核查（`docs/data_sources.md`） |
| 建模 | BigQuery SQL：CTE、窗口函数、UDF、ARRAY_AGG | 星型模型：4 张事实表、6 张维度表、1 张 mart | 35 项测试，32 项 PASS、3 项 WARN（已记录）、0 FAIL |
| 分析 | BigQuery SQL | `reports/analysis/*.csv` | 7 项分析检查 |
| BI | Power BI Desktop、DAX | 4 页报表和 1 个下钻页（由用户搭建） | `expected_values.md` 逐项核对 |
| 实验 | Python：scipy、statsmodels、LightGBM、scikit-uplift | `reports/criteo/*` | 用 statsmodels 独立复算；4 个单元测试 |
| 预测 | Python：LightGBM、scikit-learn | `reports/ga4_model/*` | 按时间切分；3 个防泄漏单元测试 |

## 关键设计决策
1. **不分区，只聚簇**：BigQuery Sandbox 会让分区 60 天后过期，2020 年的分区建好后会被立即删除。
2. **会话渠道取第一个有来源的 (source, medium) 组合**：用 `MAX(source)` 会把不同事件的来源和媒介拼错，65,446 个多来源会话会被归错渠道。
3. **两个数据集永不关联**：两者没有共同 ID，不同平台的用户也无法匹配。
4. **没有成本数据就不算 ROI**：只给出盈亏平衡的公式，所有示例成本都标注为假设。
5. **不做 Web 应用、AI Agent 或账号系统**：刻意和另一个项目 HuajuIQ 区分开。展示方式是静态只读报告页加 GitHub 仓库。

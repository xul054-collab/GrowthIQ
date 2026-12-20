# AI 订阅产品商业化研究（独立研究 · 模拟分析）

刘轩宇（Xuanyu Liu）为“AI 终端商业化策略”求职作品集第 9–11 页所做的独立研究代码。

> **声明**：本目录中的套餐、价格、付费率、流失率、token 用量、成本系数、CAC、流量等全部为**假设参数**，
> 不代表阶跃星辰或任何公司的真实经营数据或计划。推理成本以阶跃星辰开放平台公开 API 标价为参照
> （step-3.5-flash、step-5，查询日期 2026-12-19）；**公开标价是对外售价，不是内部真实推理成本**，
> 模型用“自有推理成本系数”作假设。本目录与 GrowthIQ 的 GA4 / Criteo 分析相互独立，不使用其数据。

## 文件
| 文件 | 内容 | 输出 |
|---|---|---|
| `unit_economics.py` | 三档假设套餐 × 保守 / 基准 / 乐观三情景的单位经济模型：ARPU、ARPPU、毛利率、付费用户口径与全平台口径的 LTV、LTV/CAC、回收期；价格 × token 毛利热力图；±30% 敏感性；付费意愿模拟（仅演示方法） | `outputs/scenarios.csv`、`tornado.csv`、`wtp_sim.csv`、`params.json`，`img/u_*.png` |
| `experiment_design.py` | 试用时长 A/B 实验的样本量与入组周期 | `outputs/experiment.json` |

## 运行
```
pip install -r requirements.txt
python unit_economics.py
python experiment_design.py
```
所有假设集中在 `unit_economics.py` 开头的 `TIERS`（套餐）和 `SCEN`（情景）中，修改后重新运行即可。
图表使用 Noto Sans CJK 字体显示中文；如果电脑上没有该字体，数字结果不受影响，只是图中中文可能显示为方框。

## 两种口径
- 付费用户口径：每付费用户月贡献 = ARPPU × (1 − 渠道分成) − 付费用户推理成本（含年付折扣）
- 全平台口径：每付费用户月贡献 = 每 MAU 毛利 ÷ 付费率（分摊免费用户推理成本）
- LTV = 月贡献 ÷ 月流失率；LTV/CAC = LTV ÷ CAC；回收期 = CAC ÷ 月贡献

## 基准情景结果（运行后应得到）
付费率 3.5%，ARPU ¥1.88，ARPPU ¥53.6，整体毛利率 44%；付费用户口径 LTV ¥383、LTV/CAC 3.2；全平台口径 LTV ¥296、LTV/CAC 2.5。
试用实验：对照组转化率假设 4.0%，检测相对提升 15% 每组需 17,923 人。

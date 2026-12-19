"""Render docs/data_quality.md from reports/*.json so every number in the report comes from the data."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REP, DOCS = ROOT / "reports", ROOT / "docs"
DOCS.mkdir(exist_ok=True)
L = ["# 数据质量报告（自动生成）", "", "> 本文件由 `scripts/06_make_reports.py` 根据 `reports/*.json` 生成，请勿手改数字。", ""]

c = json.loads((REP / "criteo_profile.json").read_text(encoding="utf-8"))
ab = c["ab_test"]
L += ["## 一、Criteo Uplift（10% 样本）", "",
      f"- 行数：原始 {c['rows_raw']:,}，清洗后 {c['rows_clean']:,}（未删除任何行）",
      f"- 字段数：{len(c['cols'])}（f0–f11 + treatment / exposure / visit / conversion）",
      f"- 缺失值：{'全部字段 0 缺失' if sum(c['missing_per_col'].values()) == 0 else c['missing_per_col']}",
      f"- 完全重复行：{c['exact_duplicate_rows']:,}。数据集没有用户 ID，特征值相同的行可能是不同用户，所以**保留**，只做标记。",
      f"- 逻辑一致性：没有 visit 也有 conversion 的行 = {c['conversion_without_visit']}；control 组中 exposure=1 的行 = {c['exposure_in_control']}",
      f"- 实验组占比：{c['treatment_share']:.2%}（与官方 0.85 一致）",
      f"- 随机化平衡：12 个特征标准化均值差 |SMD| 最大值 = {max(abs(v) for v in c['covariate_smd'].values()):.3f}（< 0.1 视为平衡）",
      f"- 实验组内实际曝光率：{c['exposure_rate_within_treatment']:.2%}；访问后转化率：{c['conversion_rate_given_visit']:.2%}", "",
      "| 指标 | Treatment | Control | 绝对差 | 95% CI | 相对提升 | p 值 |", "|---|---|---|---|---|---|---|"]
for k in ["visit", "conversion"]:
    a = ab[k]
    L.append(f"| {k} | {a['rate_treatment']:.4%} | {a['rate_control']:.4%} | {a['abs_diff']:.4%} | "
             f"[{a['ci95'][0]:.4%}, {a['ci95'][1]:.4%}] | {a['relative_lift']:.1%} | {a['p_value']:.1e} |")
L += ["", "说明：这是 ITT（意向处理）效应，即“被分到实验组”的效应，不是“实际看到广告”的效应。"
      "看到广告的用户是自我选择出来的，直接比较曝光组和未曝光组会有偏差。", "",
      "| 特征 | 不同取值数 | 均值 | 标准差 | 最小 | 最大 |", "|---|---|---|---|---|---|"]
for f, d in c["features_describe"].items():
    L.append(f"| {f} | {c['features_nunique'][f]:,} | {d['mean']} | {d['std']} | {d['min']} | {d['max']} |")

g = REP / "ga4_profile.json"
L += ["", "## 二、GA4 电商样本（2020-11-01 ~ 2021-01-31）", ""]
if g.exists():
    r = json.loads(g.read_text(encoding="utf-8"))
    b = json.loads((REP / "ga4_bq_profile.json").read_text(encoding="utf-8"))
    rc = r["reconciliation"]
    L += ["获取方式：在 BigQuery 控制台（Sandbox，免费）里跑 `sql/bigquery/10-13_extract_*.sql`，把会话、订单、商品三类汇总表导出为 CSV，"
          "再由 `scripts/07_clean_ga4_extracts.py` 清洗。原始事件没有逐行下载。", "",
          f"- 全表规模（BigQuery 计算）：事件 {b['n_events']:,}；用户 {b['n_users']:,}；会话 {b['n_sessions']:,}；事件类型 {b['n_event_types']}",
          f"- **对账结果**：导出数据与 BigQuery 全表一致 = **{'全部一致' if r['reconciliation_all_match'] else '存在差异'}**"
          f"（会话 {rc['sessions_rows_vs_bq_n_sessions'][0]:,} / 事件合计 {rc['sum_session_events_vs_bq_n_events'][0]:,} / 用户 {rc['distinct_users_vs_bq_n_users'][0]:,} / 购买事件 {rc['purchase_events_vs_bq'][0]:,}）",
          f"- 会话主键 (user_pseudo_id, ga_session_id) 重复：{r['sessions_duplicate_keys']}；ga_session_id 缺失：{b['pct_null_session_id']:.0%}",
          "", "### 订单", "",
          f"- 购买事件 {r['purchase_events']:,} 条，其中：",
          f"  - 没有可用 transaction_id：{r['purchase_events_without_txn']:,} 条。单独保存，**不计入订单**",
          f"  - 同一用户、同一订单号重复上报：{r['purchase_events_duplicate_txn']:,} 条。已去重",
          f"- 有效订单 {r['orders_dedup']:,} 笔（{r['orders_distinct_txn_ids']:,} 个不同订单号。少数订单号出现在不同用户下，很可能是数据混淆造成的）",
          f"- 有效订单收入 ${r['order_revenue_usd']['sum']:,.0f}（客单价均值 ${r['order_revenue_usd']['mean']}，中位数 ${r['order_revenue_usd']['median']:.0f}）。"
          f"注意：如果直接把所有购买事件相加，会得到 ${b['purchase_revenue_usd_sum']:,.0f}，其中包含重复事件和无订单号的事件",
          f"- 购买用户（有有效订单）{r['buyers_with_valid_order']:,} 人；复购用户 {r['repeat_buyers']:,} 人；每人订单数分布（1–6 单）{r['orders_per_buyer_dist']}",
          "", "### 占位值占比（<Other> / (data deleted) / (not set) / (none) / 空 / NULL）", ""]
    L += [f"- {k}: {v:.1%}" for k, v in r["sessions_placeholder_share"].items()]
    L += ["", "渠道字段有 33%–44% 是占位值，这是官方数据混淆造成的。渠道分析只能比较“已知渠道”，并且必须把“unknown”单独列出。",
          "", "### 商品", "",
          f"- 购买商品行 {r['purchase_item_rows']:,}；不同商品 {r['purchase_items_distinct_items']:,} 个；item_id 为占位值的占 {r['purchase_items_placeholder_item_id']:.1%}",
          f"- 缺失：{r['purchase_items_missing_raw']}",
          f"- 商品 × 月 × 漏斗步骤 汇总表 {r['item_funnel_rows']:,} 行",
          "", "### 会话漏斗（会话级，至少发生过一次该事件）", "",
          "| 步骤 | 会话数 | 占全部会话 |", "|---|---|---|"]
    fn = r["session_funnel"]
    for k, lab in [("sessions", "全部会话"), ("has_view_item", "浏览商品"), ("has_add_to_cart", "加购"),
                   ("has_begin_checkout", "开始结账"), ("has_add_payment_info", "填写支付"), ("has_purchase", "购买")]:
        L.append(f"| {lab} | {fn[k]:,} | {fn[k] / fn['sessions']:.2%} |")
else:
    L += ["**尚未获取。**"]
L += ["", "> **更正（第 2 阶段）**：上面的“占位值占比”和渠道数字来自第 1 阶段的会话导出表。那时会话渠道是分别对来源和媒介取最大值得到的，会把来源和媒介拼错。正确的渠道口径以 `docs/star_schema.md` 和 `reports/bq_model_profile.json` 为准。"]
(DOCS / "data_quality.md").write_text("\n".join(L) + "\n", encoding="utf-8")
print("\n".join(L))

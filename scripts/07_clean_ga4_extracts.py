"""
Clean the GA4 console extracts (sql/bigquery/10-13) -> processed Parquet + reports/ga4_profile.json.

Inputs (data/raw/ga4/):
  ga4_sessions_raw.csv        13_extract_sessions.sql      1 row / session
  ga4_orders_raw.csv          10_extract_orders.sql        1 row / purchase event
  ga4_purchase_items_raw.csv  11_extract_purchase_items.sql
  ga4_item_funnel_raw.csv     12_extract_item_funnel.sql
Rules: placeholders -> 'unknown' (counted, kept); user_pseudo_id read as STRING; no imputation.
Reconciles totals against reports/ga4_bq_profile.json (numbers computed in BigQuery on the full table).
"""
import json
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW, PROC, REP = ROOT / "data/raw/ga4", ROOT / "data/processed", ROOT / "reports"
PROC.mkdir(parents=True, exist_ok=True)
PLACEHOLDERS = {"<Other>", "(data deleted)", "(not set)", "", "(none)"}


def ph_share(s):
    return round(float((s.isna() | s.astype("string").isin(PLACEHOLDERS)).mean()), 4)


def norm(s):
    s = s.astype("string")
    return s.where(~(s.isna() | s.isin(PLACEHOLDERS)), "unknown")


def ts(us):
    return pd.to_datetime(us, unit="us", utc=True).dt.tz_convert(None)


rep, bq = {}, json.loads((REP / "ga4_bq_profile.json").read_text(encoding="utf-8"))

# ---------- sessions ----------
s = pd.read_csv(RAW / "ga4_sessions_raw.csv", dtype={"user_pseudo_id": str, "session_source": str, "session_medium": str})
rep["sessions_raw_rows"] = len(s)
rep["sessions_missing_raw"] = {k: int(v) for k, v in s.isna().sum().items() if v}
rep["sessions_duplicate_keys"] = int(s.duplicated(["user_pseudo_id", "ga_session_id"]).sum())
cat = ["first_user_source", "first_user_medium", "session_source", "session_medium", "device_category", "country"]
rep["sessions_placeholder_share"] = {c: ph_share(s[c]) for c in cat}
for c in cat:
    s[c] = norm(s[c]).astype("category")
s["session_key"] = s.user_pseudo_id + "-" + s.ga_session_id.astype(str)
s["session_start"], s["session_end"] = ts(s.start_us), ts(s.end_us)
s["session_date"] = pd.to_datetime(s.session_date.astype(str), format="%Y%m%d")
s["duration_sec"] = (s.end_us - s.start_us) / 1e6
s = s.drop(columns=["start_us", "end_us"])
s["is_new_user_session"] = (s.ga_session_number == 1).astype("int8")
rep["sessions_ga_session_number_missing"] = int(s.ga_session_number.isna().sum())
s.to_parquet(PROC / "ga4_sessions.parquet", index=False)

# ---------- orders ----------
o = pd.read_csv(RAW / "ga4_orders_raw.csv", dtype={"user_pseudo_id": str, "transaction_id": str})
rep["purchase_events"] = len(o)
o["has_txn"] = ~(o.transaction_id.isna() | o.transaction_id.isin(PLACEHOLDERS))
rep["purchase_events_without_txn"] = int((~o.has_txn).sum())
o["event_ts"] = ts(o.event_ts_us)
o["event_date"] = pd.to_datetime(o.event_date.astype(str), format="%Y%m%d")
o = o.sort_values("event_ts")
dup = o.has_txn & o.duplicated(["user_pseudo_id", "transaction_id"])
rep["purchase_events_duplicate_txn"] = int(dup.sum())
orders = o[o.has_txn & ~dup].copy()
for c in ["first_user_source", "first_user_medium", "device_category", "country"]:
    orders[c] = norm(orders[c]).astype("category")
orders["order_no"] = orders.groupby("user_pseudo_id").cumcount() + 1
orders["days_since_prev_order"] = orders.groupby("user_pseudo_id").event_ts.diff().dt.total_seconds() / 86400
orders = orders.drop(columns=["event_ts_us", "has_txn"])
rep["orders_dedup"] = len(orders)
rep["orders_distinct_txn_ids"] = int(orders.transaction_id.nunique())
rep["buyers_with_valid_order"] = int(orders.user_pseudo_id.nunique())
per_user = orders.groupby("user_pseudo_id").size()
rep["repeat_buyers"] = int((per_user > 1).sum())
rep["orders_per_buyer_dist"] = per_user.value_counts().sort_index().head(6).rename(index=str).astype(int).to_dict()
rep["order_revenue_usd"] = {"sum": round(float(orders.purchase_revenue_usd.sum()), 2),
                            "mean": round(float(orders.purchase_revenue_usd.mean()), 2),
                            "median": float(orders.purchase_revenue_usd.median()),
                            "zero_revenue_orders": int((orders.purchase_revenue_usd == 0).sum())}
orders.to_parquet(PROC / "ga4_orders.parquet", index=False)
# keep purchase events without txn separately (not counted as orders, kept for transparency)
o[~o.has_txn].drop(columns=["event_ts_us"]).to_parquet(PROC / "ga4_purchase_events_no_txn.parquet", index=False)

# ---------- purchase items ----------
pi = pd.read_csv(RAW / "ga4_purchase_items_raw.csv", dtype={"user_pseudo_id": str, "transaction_id": str, "item_id": str})
rep["purchase_item_rows"] = len(pi)
rep["purchase_items_missing_raw"] = {k: int(v) for k, v in pi.isna().sum().items() if v}
rep["purchase_items_placeholder_item_id"] = ph_share(pi.item_id)
rep["purchase_items_distinct_items"] = int(pi.item_id.nunique())
pi["event_ts"] = ts(pi.event_ts_us)
pi = pi.drop(columns=["event_ts_us"])
pi.to_parquet(PROC / "ga4_purchase_items.parquet", index=False)

# ---------- item funnel ----------
f = pd.read_csv(RAW / "ga4_item_funnel_raw.csv", dtype={"item_id": str})
rep["item_funnel_rows"] = len(f)
rep["item_funnel_placeholder_item_share_of_rows"] = ph_share(f.item_id)
f.to_parquet(PROC / "ga4_item_funnel.parquet", index=False)

# ---------- reconciliation vs BigQuery full-table profile ----------
rep["reconciliation"] = {
    "sessions_rows_vs_bq_n_sessions": [len(s), bq["n_sessions"]],
    "sum_session_events_vs_bq_n_events": [int(s.n_events.sum()), bq["n_events"]],
    "distinct_users_vs_bq_n_users": [int(s.user_pseudo_id.nunique()), bq["n_users"]],
    "purchase_events_vs_bq": [rep["purchase_events"], bq["n_purchase"]],
    "purchase_events_no_txn_vs_bq": [rep["purchase_events_without_txn"], bq["n_purchase_no_txn"]],
    "session_orders_sum_vs_orders_table": [int(s.n_orders.sum()), len(orders)],
    "session_revenue_sum_vs_orders_revenue": [round(float(s.revenue_usd.sum()), 2), rep["order_revenue_usd"]["sum"]],
}
rep["reconciliation_all_match"] = all(a == b for a, b in rep["reconciliation"].values())

# ---------- analysis feasibility facts (descriptive, computed) ----------
n = len(s)
rep["session_funnel"] = {k: int(s[k].sum()) for k in
                         ["has_view_item", "has_add_to_cart", "has_begin_checkout", "has_add_payment_info", "has_purchase"]}
rep["session_funnel"]["sessions"] = n
rep["session_conversion_rate"] = round(float(s.has_purchase.mean()), 5)
rep["sessions_by_device"] = s.device_category.value_counts().astype(int).to_dict()
rep["sessions_top_session_medium"] = s.session_medium.value_counts().head(8).astype(int).to_dict()
first = s.groupby("user_pseudo_id").session_date.min()
rep["users_by_first_month"] = first.dt.to_period("M").astype(str).value_counts().sort_index().astype(int).to_dict()
sess_per_user = s.groupby("user_pseudo_id").size()
rep["users_with_2plus_sessions"] = int((sess_per_user >= 2).sum())
rep["date_range"] = [str(s.session_date.min().date()), str(s.session_date.max().date())]

(REP / "ga4_profile.json").write_text(json.dumps(rep, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
print(json.dumps(rep, indent=1, ensure_ascii=False, default=str))

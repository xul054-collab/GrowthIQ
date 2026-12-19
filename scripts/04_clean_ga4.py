"""
Clean GA4 raw parquet (from 03_fetch_ga4_bigquery.py) and write processed tables + quality report.

Rules (documented in docs/data_quality.md):
  * Placeholder strings '<Other>', '(data deleted)', '(not set)', '' -> kept as category 'unknown' (counted, not dropped)
  * Rows with NULL ga_session_id are kept in events but excluded from session-level tables (counted)
  * Exact duplicate events are dropped (counted)
  * Purchases: deduplicated by (user_pseudo_id, transaction_id); purchases without a usable transaction_id are flagged
  * No values are imputed or invented.
"""
import json
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW, PROC, REP = ROOT / "data/raw/ga4", ROOT / "data/processed", ROOT / "reports"
PLACEHOLDERS = {"<Other>", "(data deleted)", "(not set)", "", "(none)"}
CAT_COLS = ["first_user_source", "first_user_medium", "first_user_campaign", "event_source", "event_medium",
            "device_category", "device_os", "browser", "country", "region", "city"]


def norm_cat(s: pd.Series) -> pd.Series:
    s = s.astype("string")
    return s.where(~(s.isna() | s.isin(PLACEHOLDERS)), "unknown")


def clean_events(ev: pd.DataFrame, rep: dict) -> pd.DataFrame:
    rep["events_raw_rows"] = len(ev)
    rep["events_missing_raw"] = ev.isna().sum().astype(int).to_dict()
    rep["events_placeholder_share"] = {
        c: round(float((ev[c].isna() | ev[c].astype("string").isin(PLACEHOLDERS)).mean()), 4)
        for c in CAT_COLS if c in ev}
    n0 = len(ev)
    ev = ev.drop_duplicates()
    rep["events_exact_duplicates_dropped"] = n0 - len(ev)
    for c in CAT_COLS:
        if c in ev:
            ev[c] = norm_cat(ev[c]).astype("category")
    ev["event_date"] = pd.to_datetime(ev["event_date"])
    ev["event_name"] = ev["event_name"].astype("category")
    rep["events_null_session_id"] = int(ev["ga_session_id"].isna().sum())
    rep["events_clean_rows"] = len(ev)
    rep["date_min"], rep["date_max"] = str(ev.event_date.min().date()), str(ev.event_date.max().date())
    rep["n_users"] = int(ev.user_pseudo_id.nunique())
    rep["n_sessions"] = int(ev.dropna(subset=["ga_session_id"]).session_key.nunique())
    rep["event_name_counts"] = ev.event_name.value_counts().astype(int).to_dict()
    return ev


def build_sessions(ev: pd.DataFrame) -> pd.DataFrame:
    e = ev.dropna(subset=["ga_session_id"])
    flags = {f"has_{n}": (e.event_name == n) for n in
             ["view_item", "add_to_cart", "begin_checkout", "add_payment_info", "purchase"]}
    e = e.assign(**{k: v.astype("int8") for k, v in flags.items()})
    g = e.groupby("session_key", observed=True)
    s = g.agg(user_pseudo_id=("user_pseudo_id", "first"), session_start=("event_ts", "min"),
              session_end=("event_ts", "max"), n_events=("event_name", "size"),
              session_date=("event_date", "min"), ga_session_number=("ga_session_number", "max"),
              first_user_source=("first_user_source", "first"), first_user_medium=("first_user_medium", "first"),
              device_category=("device_category", "first"), country=("country", "first"),
              revenue_usd=("purchase_revenue_usd", "sum"),
              **{k: (k, "max") for k in flags}).reset_index()
    s["duration_sec"] = (s.session_end - s.session_start).dt.total_seconds()
    return s


def build_orders(ev: pd.DataFrame, rep: dict) -> pd.DataFrame:
    p = ev[ev.event_name == "purchase"].copy()
    bad = p.transaction_id.isna() | p.transaction_id.astype("string").isin(PLACEHOLDERS)
    rep["purchase_events"] = len(p)
    rep["purchase_without_txn_id"] = int(bad.sum())
    o = p[~bad].sort_values("event_ts").drop_duplicates(["user_pseudo_id", "transaction_id"])
    rep["orders_dedup"] = len(o)
    o["order_no"] = o.groupby("user_pseudo_id").cumcount() + 1
    o["days_since_prev_order"] = o.groupby("user_pseudo_id").event_ts.diff().dt.total_seconds() / 86400
    rep["repeat_buyers"] = int((o.groupby("user_pseudo_id").size() > 1).sum())
    rep["buyers"] = int(o.user_pseudo_id.nunique())
    rep["revenue_null_in_orders"] = int(o.purchase_revenue_usd.isna().sum())
    return o[["user_pseudo_id", "session_key", "transaction_id", "event_ts", "event_date", "purchase_revenue_usd",
              "total_item_quantity", "order_no", "days_since_prev_order", "first_user_source",
              "first_user_medium", "device_category", "country"]]


def main():
    rep = {}
    ev = clean_events(pd.read_parquet(RAW / "ga4_events_flat.parquet"), rep)
    PROC.mkdir(parents=True, exist_ok=True)
    ev.to_parquet(PROC / "ga4_events.parquet", index=False)
    build_sessions(ev).to_parquet(PROC / "ga4_sessions.parquet", index=False)
    build_orders(ev, rep).to_parquet(PROC / "ga4_orders.parquet", index=False)
    if (RAW / "ga4_items.parquet").exists():
        it = pd.read_parquet(RAW / "ga4_items.parquet")
        rep["items_raw_rows"] = len(it)
        rep["items_missing_raw"] = it.isna().sum().astype(int).to_dict()
        rep["items_distinct_item_id"] = int(it.item_id.nunique())
        it.drop_duplicates().to_parquet(PROC / "ga4_items.parquet", index=False)
    (REP / "ga4_profile.json").write_text(json.dumps(rep, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    print(json.dumps(rep, indent=1, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()

"""Unit test for GA4 cleaning logic. Uses a TINY HAND-MADE FIXTURE (not real data) only to exercise code paths."""
import importlib.util, pandas as pd
from pathlib import Path
spec = importlib.util.spec_from_file_location("c", Path(__file__).parents[1] / "scripts/04_clean_ga4.py")
c = importlib.util.module_from_spec(spec); spec.loader.exec_module(c)

def fixture():
    ts = pd.to_datetime(["2020-11-01 10:00","2020-11-01 10:01","2020-11-01 10:02","2020-11-01 10:02",
                         "2020-12-05 09:00","2020-12-05 09:05", "2020-11-02 08:00"])
    return pd.DataFrame({
        "user_pseudo_id": ["u1","u1","u1","u1","u1","u1","u2"],
        "event_date": ts.normalize(), "event_ts": ts,
        "event_name": ["session_start","view_item","purchase","purchase","session_start","purchase","page_view"],
        "ga_session_id": [1,1,1,1,2,2,None], "ga_session_number": [1,1,1,1,2,2,None],
        "page_location": None, "first_user_source": ["google","google","google","google","google","google","<Other>"],
        "first_user_medium": "organic", "first_user_campaign": "(data deleted)", "event_source": None, "event_medium": None,
        "device_category": "desktop", "device_os": "Windows", "browser": "Chrome", "country": ["US"]*6+[""],
        "region": "CA", "city": "x", "transaction_id": [None,None,"T1","T1",None,"(not set)",None],
        "purchase_revenue_usd": [None,None,50.0,50.0,None,20.0,None], "total_item_quantity": [None,None,2,2,None,1,None],
        "n_items": 0, "session_key": ["u1-1"]*4+["u1-2"]*2+[None], "event_seq_in_session": [1,2,3,3,1,2,None]})

def test_clean():
    rep = {}
    ev = c.clean_events(fixture(), rep)
    assert rep["events_exact_duplicates_dropped"] == 1
    assert rep["events_null_session_id"] == 1
    assert (ev.first_user_source == "unknown").sum() == 1 and (ev.country == "unknown").sum() == 1
    s = c.build_sessions(ev); assert len(s) == 2 and s.has_purchase.sum() == 2
    o = c.build_orders(ev, rep)
    assert rep["purchase_without_txn_id"] == 1 and len(o) == 1 and rep["repeat_buyers"] == 0

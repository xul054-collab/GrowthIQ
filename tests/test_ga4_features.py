"""Leakage tests for the start-of-session features in scripts/30_ga4_conversion_model.py."""
import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd

spec = importlib.util.spec_from_file_location("m", Path(__file__).resolve().parents[1] / "scripts" / "30_ga4_conversion_model.py")
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)


def _toy():
    rows = [  # user, date, ga_session_number, outcomes
        ("u1", 20201101, 1, 1, 0, 0), ("u1", 20201103, 2, 1, 1, 1), ("u1", 20201103, 3, 0, 0, 0),
        ("u2", 20201102, 5, 1, 1, 0), ("u2", 20201102, 5, 1, 1, 1),            # a tie: same time point
        ("u2", 20201110, 6, 0, 0, 0)]
    s = pd.DataFrame(rows, columns=["user_key", "date_key", "ga_session_number", "has_view_item", "has_add_to_cart", "has_purchase"])
    s["session_key"] = [f"s{i}" for i in range(len(s))]
    s["has_begin_checkout"] = s.has_purchase; s["n_page_views"] = 3
    s["date"] = pd.to_datetime(s.date_key.astype(str)); s["geo_key"] = "US"; s["retail_event"] = np.nan
    return s


def test_history_uses_only_earlier_sessions():
    f = m.build_features(_toy()).set_index("session_key")
    assert f.loc["s0", "prior_sessions_observed"] == 0
    assert f.loc["s2", "prior_purchase_sessions"] == 1          # sees s1's purchase, which happened earlier
    assert f.loc["s1", "prior_purchase_sessions"] == 0          # never its own purchase


def test_ties_do_not_see_each_other():
    f = m.build_features(_toy()).set_index("session_key")
    assert f.loc["s3", "prior_purchase_sessions"] == 0 and f.loc["s4", "prior_purchase_sessions"] == 0
    assert f.loc["s5", "prior_purchase_sessions"] == 1 and f.loc["s5", "days_since_prev_session"] == 8


def test_changing_current_outcome_does_not_change_its_features():
    a = _toy(); b = _toy(); b.loc[2, ["has_view_item", "has_add_to_cart", "has_purchase", "has_begin_checkout"]] = 1
    cols = [c for c in m.NUM if c.startswith("prior_") or c in ("days_since_prev_session", "has_prior_observed")]
    fa = m.build_features(a).set_index("session_key").loc["s2", cols]
    fb = m.build_features(b).set_index("session_key").loc["s2", cols]
    pd.testing.assert_series_equal(fa, fb)

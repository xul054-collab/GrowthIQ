"""Unit tests for the experiment statistics in scripts/20_criteo_ab_test.py, on synthetic data
with a known answer (run: python -m pytest tests/)."""
import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd

spec = importlib.util.spec_from_file_location("ab", Path(__file__).resolve().parents[1] / "scripts" / "20_criteo_ab_test.py")
ab = importlib.util.module_from_spec(spec); spec.loader.exec_module(ab)


def _df(n=400_000, p0=0.04, lift=0.01, seed=0):
    r = np.random.default_rng(seed)
    t = (r.random(n) < 0.85).astype(int)
    return pd.DataFrame({"treatment": t, "visit": (r.random(n) < p0 + lift * t).astype(int)})


def test_itt_recovers_true_effect():
    res = ab.itt(_df(), "visit")
    lo, hi = res["abs_diff_ci95"]
    assert lo < 0.01 < hi and res["p_value_two_sided"] < 1e-6


def test_itt_null_effect_not_significant():
    assert ab.itt(_df(lift=0.0, seed=3), "visit")["p_value_two_sided"] > 0.01


def test_mde_shrinks_with_sample_size():
    assert ab.mde(0.04, 4_000_000, 800_000) < ab.mde(0.04, 400_000, 80_000)


def test_sample_size_matches_textbook_order():
    # 4% baseline, +10% relative lift -> about 39-42k per arm at alpha .05 / power .8
    assert 38_000 < ab.sample_size_per_arm_equal(0.04, 0.10) < 43_000

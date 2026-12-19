"""GrowthIQ stage 5a: Criteo incrementality test analysed as a randomized A/B experiment.

Steps (each prints and is saved to reports/criteo/ab_test.json):
  1. Sample ratio mismatch (SRM) test against the documented 85% treatment ratio.
  2. Covariate balance: standardized mean difference (SMD) per feature, plus a
     "can a model tell treatment from control?" AUC check.
  3. Intent-to-treat (ITT) effect on visit and conversion: absolute difference with
     a 95% Wald CI, pooled two-proportion z-test, relative lift with a delta-method CI.
  4. Minimum detectable effect (MDE) and achieved power at the actual sample sizes.
  5. Effect of actually being exposed (CACE / LATE): ITT divided by the exposure
     rate (one-sided non-compliance), bootstrap CI.
  6. Robustness: the same ITT with exact duplicate rows removed.
  7. Covariate-adjusted ITT. The public file pools several incrementality tests; if
     tests differ in treatment ratio and baseline visit rate, the pooled difference in
     means is confounded by "which test". Features carry that information, so we report
     (a) OLS adjustment with robust SEs, (b) propensity-decile stratification, and
     (c) the primary estimate: cross-fitted doubly robust AIPW (LightGBM nuisance models).
Only the real columns are used: treatment, exposure, visit, conversion, f0-f11.
No cost or revenue column exists in this dataset, so none is invented here.
"""
import json
from pathlib import Path

import numpy as np
import lightgbm as lgb
import pandas as pd
import statsmodels.api as sm
from scipy import stats
from sklearn.model_selection import StratifiedKFold
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import cross_val_predict

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "criteo"
OUT.mkdir(parents=True, exist_ok=True)
FEATURES = [f"f{i}" for i in range(12)]
DESIGN_TREATMENT_RATIO = 0.85   # documented by Criteo / scikit-uplift for the 13.9M-row v2 dataset
ALPHA, POWER = 0.05, 0.80
Z_A, Z_B = stats.norm.ppf(1 - ALPHA / 2), stats.norm.ppf(POWER)
rng = np.random.default_rng(42)


def itt(df, y):
    t, c = df[df.treatment == 1][y], df[df.treatment == 0][y]
    n1, n0, p1, p0 = len(t), len(c), t.mean(), c.mean()
    diff = p1 - p0
    se_unpooled = np.sqrt(p1 * (1 - p1) / n1 + p0 * (1 - p0) / n0)
    p_pool = (t.sum() + c.sum()) / (n1 + n0)
    se_pooled = np.sqrt(p_pool * (1 - p_pool) * (1 / n1 + 1 / n0))
    z = diff / se_pooled
    # relative lift p1/p0 - 1, delta method on log ratio
    se_log = np.sqrt((1 - p1) / (n1 * p1) + (1 - p0) / (n0 * p0))
    rr = p1 / p0
    chi2, p_chi, _, _ = stats.chi2_contingency(pd.crosstab(df.treatment, df[y]), correction=False)
    return {
        "n_treatment": int(n1), "n_control": int(n0),
        "rate_treatment": p1, "rate_control": p0,
        "abs_diff": diff, "abs_diff_ci95": [diff - Z_A * se_unpooled, diff + Z_A * se_unpooled],
        "z_stat": z, "p_value_two_sided": 2 * stats.norm.sf(abs(z)), "chi2_p_value": p_chi,
        "relative_lift": rr - 1,
        "relative_lift_ci95": [np.exp(np.log(rr) - Z_A * se_log) - 1, np.exp(np.log(rr) + Z_A * se_log) - 1],
    }


def mde(p0, n1, n0):
    """Smallest absolute difference detectable with 80% power at alpha=0.05 (two-sided)."""
    return (Z_A + Z_B) * np.sqrt(p0 * (1 - p0) * (1 / n1 + 1 / n0))


def achieved_power(diff, p0, p1, n1, n0):
    se = np.sqrt(p1 * (1 - p1) / n1 + p0 * (1 - p0) / n0)
    return stats.norm.sf(Z_A - abs(diff) / se) + stats.norm.cdf(-Z_A - abs(diff) / se)


def sample_size_per_arm_equal(p0, rel_lift):
    """Users per arm (50/50 split) to detect a given relative lift, for planning a new test."""
    p1 = p0 * (1 + rel_lift)
    pbar = (p0 + p1) / 2
    num = (Z_A * np.sqrt(2 * pbar * (1 - pbar)) + Z_B * np.sqrt(p0 * (1 - p0) + p1 * (1 - p1))) ** 2
    return int(np.ceil(num / (p1 - p0) ** 2))


def cace(df, y, n_boot=500):
    """Wald / IV estimator: effect of exposure on the exposed (compliers)."""
    def est(d):
        itt_y = d.loc[d.treatment == 1, y].mean() - d.loc[d.treatment == 0, y].mean()
        itt_e = d.loc[d.treatment == 1, "exposure"].mean() - d.loc[d.treatment == 0, "exposure"].mean()
        return itt_y / itt_e
    point = est(df)
    # bootstrap within arm using aggregated counts (fast and exact for binary data)
    g = df.groupby(["treatment", "exposure", y]).size()
    boots = []
    for _ in range(n_boot):
        res = {}
        for arm in (0, 1):
            cells = g.loc[arm]
            draw = rng.multinomial(cells.sum(), cells.values / cells.sum())
            s = pd.Series(draw, index=cells.index)
            n = s.sum()
            res[arm] = (s.xs(1, level=y).sum() / n, s.xs(1, level="exposure").sum() / n if 1 in s.index.get_level_values("exposure") else 0.0)
        boots.append((res[1][0] - res[0][0]) / (res[1][1] - res[0][1]))
    lo, hi = np.percentile(boots, [2.5, 97.5])
    return {"cace": point, "ci95_bootstrap": [lo, hi], "n_boot": n_boot}


LGB = dict(n_estimators=300, learning_rate=0.05, num_leaves=63, min_child_samples=200, verbose=-1, random_state=42)


def aipw(df, outcomes, k=5):
    """Cross-fitted AIPW: for each fold, fit propensity e(x) and outcome models m1(x), m0(x)
    on the other folds, then average the efficient influence function psi_i.
    ATE = mean(psi), SE = sd(psi)/sqrt(n). Doubly robust: consistent if either the
    propensity or the outcome models are right."""
    X, T = df[FEATURES], df.treatment.values
    e = np.zeros(len(df)); m = {y: {0: np.zeros(len(df)), 1: np.zeros(len(df))} for y in outcomes}
    strata = df.treatment.astype(str) + df.visit.astype(str)
    for tr, te in StratifiedKFold(k, shuffle=True, random_state=42).split(df, strata):
        e[te] = lgb.LGBMClassifier(**LGB).fit(X.iloc[tr], T[tr]).predict_proba(X.iloc[te])[:, 1]
        for y in outcomes:
            for arm in (0, 1):
                idx = tr[T[tr] == arm]
                m[y][arm][te] = lgb.LGBMClassifier(**LGB).fit(X.iloc[idx], df[y].values[idx]).predict_proba(X.iloc[te])[:, 1]
    e = np.clip(e, 0.01, 0.99)
    out = {"propensity_auc_crossfit": roc_auc_score(T, e), "propensity_range": [float(e.min()), float(e.max())]}
    psis = {}
    for y in outcomes:
        Y = df[y].values
        psi = m[y][1] - m[y][0] + T * (Y - m[y][1]) / e - (1 - T) * (Y - m[y][0]) / (1 - e)
        psis[y] = psi
        ate, se = psi.mean(), psi.std(ddof=1) / np.sqrt(len(psi))
        p0 = Y[T == 0].mean()
        out[y] = {"ate": ate, "ci95": [ate - Z_A * se, ate + Z_A * se], "se": se, "p_value": 2 * stats.norm.sf(abs(ate / se)),
                  "relative_to_control_rate": ate / p0}
    deciles = pd.qcut(pd.Series(e).rank(method="first"), 10, labels=False).values
    return out, psis, e, deciles


def main():
    df = pd.read_parquet(ROOT / "data" / "processed" / "criteo_10pct.parquet")
    R = {"rows": len(df)}

    # 1. SRM
    n1 = int(df.treatment.sum()); n = len(df)
    chi2, p_srm = stats.chisquare([n1, n - n1], [n * DESIGN_TREATMENT_RATIO, n * (1 - DESIGN_TREATMENT_RATIO)])
    R["srm"] = {"observed_treatment_share": n1 / n, "design_ratio": DESIGN_TREATMENT_RATIO, "chi2": chi2, "p_value": p_srm,
                "verdict": "no SRM" if p_srm > 0.001 else "SRM detected"}

    # 2. Balance
    smd = {}
    for f in FEATURES:
        a, b = df.loc[df.treatment == 1, f], df.loc[df.treatment == 0, f]
        smd[f] = float((a.mean() - b.mean()) / np.sqrt((a.var() + b.var()) / 2))
    sub = df.sample(300_000, random_state=42)
    prop = cross_val_predict(LogisticRegression(max_iter=500), (sub[FEATURES] - sub[FEATURES].mean()) / sub[FEATURES].std(),
                             sub.treatment, cv=5, method="predict_proba")[:, 1]
    R["balance"] = {"smd": smd, "max_abs_smd": max(abs(v) for v in smd.values()),
                    "propensity_auc_5fold_300k": roc_auc_score(sub.treatment, prop),
                    "rule": "|SMD| < 0.1 is the usual balance threshold; AUC near 0.5 means features do not predict assignment"}

    # 3-4. ITT, MDE, power
    R["itt"], R["power"] = {}, {}
    for y in ["visit", "conversion"]:
        r = itt(df, y); R["itt"][y] = r
        m = mde(r["rate_control"], r["n_treatment"], r["n_control"])
        R["power"][y] = {
            "mde_abs": m, "mde_relative": m / r["rate_control"],
            "observed_abs_diff": r["abs_diff"],
            "achieved_power_for_observed_effect": achieved_power(r["abs_diff"], r["rate_control"], r["rate_treatment"], r["n_treatment"], r["n_control"]),
            "planning_users_per_arm_50_50_for_5pct_rel_lift": sample_size_per_arm_equal(r["rate_control"], 0.05),
            "planning_users_per_arm_50_50_for_10pct_rel_lift": sample_size_per_arm_equal(r["rate_control"], 0.10),
        }
    # conversion among visitors (descriptive only: conditioning on a post-treatment variable is not causal)
    vis = df[df.visit == 1]
    R["descriptive_conversion_given_visit"] = {"treatment": vis.loc[vis.treatment == 1, "conversion"].mean(),
                                               "control": vis.loc[vis.treatment == 0, "conversion"].mean(),
                                               "note": "not a causal effect: visit is itself affected by treatment"}

    # 5. Exposure / CACE
    R["exposure"] = {"exposure_rate_treatment": df.loc[df.treatment == 1, "exposure"].mean(),
                     "exposure_rate_control": df.loc[df.treatment == 0, "exposure"].mean(),
                     "naive_exposed_vs_unexposed_visit_in_treatment": {
                         "exposed": df.loc[(df.treatment == 1) & (df.exposure == 1), "visit"].mean(),
                         "unexposed": df.loc[(df.treatment == 1) & (df.exposure == 0), "visit"].mean(),
                         "note": "biased: who gets exposed is not random (ad auctions select users)"}}
    for y in ["visit", "conversion"]:
        R["exposure"][f"cace_{y}"] = cace(df, y)

    # 6. Robustness without exact duplicate rows
    dd = df.drop(columns="row_id").drop_duplicates()
    R["robustness_dedup"] = {"rows": len(dd), **{y: {k: itt(dd, y)[k] for k in ["abs_diff", "abs_diff_ci95", "relative_lift"]} for y in ["visit", "conversion"]}}

    # 7. Covariate adjustment
    Xc = df[FEATURES] - df[FEATURES].mean()
    Xo = sm.add_constant(pd.concat([df.treatment, Xc], axis=1).astype(float))
    R["adjusted"] = {"ols_hc1": {}}
    for y in ["visit", "conversion"]:
        fit = sm.OLS(df[y].astype(float), Xo).fit(cov_type="HC1")
        b, se = fit.params["treatment"], fit.bse["treatment"]
        R["adjusted"]["ols_hc1"][y] = {"ate": b, "ci95": [b - Z_A * se, b + Z_A * se]}
    aip, psis, e, dec = aipw(df, ["visit", "conversion", "exposure"])
    R["adjusted"]["aipw_crossfit"] = aip
    strat = {}
    for y in ["visit", "conversion"]:
        d = pd.DataFrame({"q": dec, "t": df.treatment.values, "y": df[y].values})
        per = d.groupby("q").apply(lambda g: g[g.t == 1].y.mean() - g[g.t == 0].y.mean())
        strat[y] = float((per * d.q.value_counts().sort_index()).sum() / len(d))
    R["adjusted"]["propensity_decile_stratified"] = strat
    tshare = pd.DataFrame({"q": dec, "t": df.treatment.values, "v": df.visit.values}).groupby("q").agg(treat_share=("t", "mean"), visit_rate=("v", "mean"))
    R["adjusted"]["treat_share_by_propensity_decile"] = tshare.round(4).to_dict(orient="index")
    # adjusted CACE = AIPW effect on outcome / AIPW effect on exposure (ratio of influence-function means)
    for y in ["visit", "conversion"]:
        num, den = psis[y], psis["exposure"]
        ratio = num.mean() / den.mean()
        infl = (num - ratio * den) / den.mean()
        se = infl.std(ddof=1) / np.sqrt(len(infl))
        R["exposure"][f"cace_{y}_aipw"] = {"cace": ratio, "ci95": [ratio - Z_A * se, ratio + Z_A * se]}
    pd.DataFrame({"propensity": e, "propensity_decile": dec}).to_parquet(OUT / "propensity_crossfit.parquet")

    json.dump(R, open(OUT / "ab_test.json", "w"), indent=2, default=float)
    print(json.dumps(R, indent=2, default=float))


if __name__ == "__main__":
    main()

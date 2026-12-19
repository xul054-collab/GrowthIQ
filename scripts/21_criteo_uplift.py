"""GrowthIQ stage 5b: uplift modeling on Criteo (who should we show ads to?).

Question: the A/B test says ads raise visits on average. Is the effect concentrated in
some users, so that targeting a fraction of users captures most of the incremental visits?

Design
  * Split 60/20/20 into train / validation / test, stratified by treatment x visit.
    Models are fit on train, chosen on validation, and reported ONCE on test.
  * Features: f0-f11 only. `exposure` is excluded on purpose: it is decided after
    treatment assignment (target leakage for a pre-campaign targeting model).
  * Models (all LightGBM, same hyper-parameters, no tuning on test):
      random   - baseline, random scores
      S-learner - one model with treatment as a feature; uplift = p(x,T=1) - p(x,T=0)
      T-learner - one model per arm; uplift = p1(x) - p0(x)
      Class transformation - z = 1 if (T=1,Y=1) or (T=0,Y=0); uplift = 2*p(z|x) - 1
        (assumes 50/50 split, so we reweight to balance arms, Athey & Imbens 2015)
  * Metrics on test: Qini coefficient and uplift AUC (scikit-uplift), uplift@30%,
    observed uplift by predicted decile with 95% CI, and bootstrap CI for the Qini.
Outputs: reports/criteo/uplift_*.csv|json|png
"""
import json
from pathlib import Path

import lightgbm as lgb
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split
from sklift.metrics import qini_auc_score, qini_curve, uplift_at_k, uplift_auc_score

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "criteo"
OUT.mkdir(parents=True, exist_ok=True)
F = [f"f{i}" for i in range(12)]
LGB = dict(n_estimators=400, learning_rate=0.05, num_leaves=63, min_child_samples=500,
           subsample=0.8, subsample_freq=1, colsample_bytree=0.8, verbose=-1, random_state=42)
rng = np.random.default_rng(42)


def fit_models(tr, y):
    X, T, Y = tr[F], tr.treatment.values, tr[y].values
    s = lgb.LGBMClassifier(**LGB).fit(X.assign(treatment=T), Y)
    t1 = lgb.LGBMClassifier(**LGB).fit(X[T == 1], Y[T == 1])
    t0 = lgb.LGBMClassifier(**LGB).fit(X[T == 0], Y[T == 0])
    z = ((T == 1) & (Y == 1)) | ((T == 0) & (Y == 0))
    w = np.where(T == 1, 0.5 / T.mean(), 0.5 / (1 - T.mean()))        # balance arms to 50/50
    ct = lgb.LGBMClassifier(**LGB).fit(X, z.astype(int), sample_weight=w)
    return {"S-learner": s, "T-learner": (t1, t0), "Class transformation": ct}


def predict(models, d):
    X = d[F]
    s = models["S-learner"]
    t1, t0 = models["T-learner"]
    return {
        "Random": rng.random(len(d)),
        "S-learner": s.predict_proba(X.assign(treatment=1))[:, 1] - s.predict_proba(X.assign(treatment=0))[:, 1],
        "T-learner": t1.predict_proba(X)[:, 1] - t0.predict_proba(X)[:, 1],
        "Class transformation": 2 * models["Class transformation"].predict_proba(X)[:, 1] - 1,
    }


def scores(d, y, preds):
    rows = []
    for name, u in preds.items():
        rows.append({"model": name,
                     "qini_coef": qini_auc_score(d[y], u, d.treatment),
                     "uplift_auc": uplift_auc_score(d[y], u, d.treatment),
                     "uplift_at_30pct": uplift_at_k(d[y], u, d.treatment, strategy="overall", k=0.3)})
    return pd.DataFrame(rows)


def ipw_uplift(g, y):
    """Hajek IPW difference using the cross-fitted propensity from 20_criteo_ab_test.py.
    Corrects for treatment share varying with features (pooled tests)."""
    T, Y, e = g.treatment.values, g[y].values, g.propensity.values
    w1, w0 = T / e, (1 - T) / (1 - e)
    return (w1 * Y).sum() / w1.sum() - (w0 * Y).sum() / w0.sum()


def deciles(d, y, u):
    """Observed (not predicted) uplift by predicted-uplift decile, 1 = highest predicted."""
    q = pd.qcut(pd.Series(u).rank(method="first", ascending=False), 10, labels=range(1, 11)).values
    out = []
    for k in range(1, 11):
        g = d[q == k]
        a, b = g[g.treatment == 1][y], g[g.treatment == 0][y]
        diff = a.mean() - b.mean()
        se = np.sqrt(a.var() / len(a) + b.var() / len(b))
        out.append({"decile": k, "n": len(g), "rate_treatment": a.mean(), "rate_control": b.mean(),
                    "observed_uplift": diff, "ci_low": diff - 1.96 * se, "ci_high": diff + 1.96 * se,
                    "ipw_adjusted_uplift": ipw_uplift(g, y),
                    "mean_predicted_uplift": float(np.mean(u[q == k]))})
    return pd.DataFrame(out)


def targeting(d, y, u, shares=(0.1, 0.2, 0.3, 0.5, 1.0)):
    """Incremental outcomes captured if we treat only the top-k% users by predicted uplift,
    estimated on test as (rate_T - rate_C) within the targeted group x group size.
    Scaled per 100,000 users in the population."""
    order = np.argsort(-u)
    total = (d[d.treatment == 1][y].mean() - d[d.treatment == 0][y].mean()) * len(d)
    total_ipw = ipw_uplift(d, y) * len(d)
    rows = []
    for s in shares:
        g = d.iloc[order[: int(len(d) * s)]]
        inc = (g[g.treatment == 1][y].mean() - g[g.treatment == 0][y].mean()) * len(g)
        rows.append({"target_share": s, "uplift_in_target": inc / len(g),
                     "incremental_per_100k_users": inc / len(d) * 1e5,
                     "share_of_all_incremental": inc / total,
                     "ipw_incremental_per_100k_users": ipw_uplift(g, y) * len(g) / len(d) * 1e5,
                     "ipw_share_of_all_incremental": ipw_uplift(g, y) * len(g) / total_ipw,
                     "random_targeting_share_of_incremental": s})
    return pd.DataFrame(rows)


def boot_qini(d, y, u, n=200):
    vals = []
    for _ in range(n):
        i = rng.integers(0, len(d), len(d))
        vals.append(qini_auc_score(d[y].values[i], u[i], d.treatment.values[i]))
    return np.percentile(vals, [2.5, 97.5]).tolist()


def main():
    df = pd.read_parquet(ROOT / "data" / "processed" / "criteo_10pct.parquet")
    df["propensity"] = pd.read_parquet(OUT / "propensity_crossfit.parquet")["propensity"].values  # used only for evaluation, never as a feature
    strata = df.treatment.astype(str) + df.visit.astype(str)
    tr, rest = train_test_split(df, test_size=0.4, stratify=strata, random_state=42)
    va, te = train_test_split(rest, test_size=0.5, stratify=strata.loc[rest.index], random_state=42)
    R = {"split_rows": {"train": len(tr), "valid": len(va), "test": len(te)}}

    for y in ["visit", "conversion"]:
        models = fit_models(tr, y)
        val = scores(va, y, predict(models, va)).assign(split="valid")
        best = val[val.model != "Random"].sort_values("qini_coef", ascending=False).iloc[0].model
        pt = predict(models, te)
        tst = scores(te, y, pt).assign(split="test")
        tst["qini_ci95_bootstrap"] = [boot_qini(te, y, pt[m]) for m in tst.model]
        res = pd.concat([val, tst])
        res.to_csv(OUT / f"uplift_{y}_model_scores.csv", index=False)
        dec = deciles(te, y, pt[best]); dec.to_csv(OUT / f"uplift_{y}_deciles_test.csv", index=False)
        tgt = targeting(te, y, pt[best]); tgt.to_csv(OUT / f"uplift_{y}_targeting_test.csv", index=False)
        R[y] = {"chosen_on_validation": best, "scores": res.to_dict(orient="records"),
                "deciles_test": dec.to_dict(orient="records"), "targeting_test": tgt.to_dict(orient="records")}

        # plots
        fig, ax = plt.subplots(1, 2, figsize=(12, 4.5))
        for m, u in pt.items():
            x, q = qini_curve(te[y], u, te.treatment)
            ax[0].plot(x / len(te), q, label=m, lw=2 if m == best else 1.2, ls="--" if m == "Random" else "-")
        ax[0].set(title=f"Qini curve on test set ({y})", xlabel="Share of users targeted", ylabel="Incremental outcomes (Qini)")
        ax[0].legend(frameon=False)
        ax[1].bar(dec.decile, dec.observed_uplift * 100, color="#3b6ea5")
        ax[1].errorbar(dec.decile, dec.observed_uplift * 100, yerr=[(dec.observed_uplift - dec.ci_low) * 100, (dec.ci_high - dec.observed_uplift) * 100], fmt="none", ecolor="#333", capsize=3)
        ax[1].axhline(0, color="#999", lw=0.8)
        ax[1].set(title=f"Observed uplift by predicted decile ({best}, test)", xlabel="Decile (1 = highest predicted uplift)", ylabel="Treatment - control rate (pp)")
        ax[1].set_xticks(range(1, 11))
        for a in ax: a.spines[["top", "right"]].set_visible(False)
        fig.tight_layout(); fig.savefig(OUT / f"uplift_{y}_test.png", dpi=130); plt.close(fig)
        print(y, "best on valid:", best); print(res.round(4).to_string()); print(dec.round(4).to_string()); print(tgt.round(4).to_string())

    json.dump(R, open(OUT / "uplift.json", "w"), indent=2, default=float)


if __name__ == "__main__":
    main()

"""GrowthIQ stage 6: predict, at the START of a GA4 session, whether the session will purchase.

Business use: decide in real time whom to show a promotion / live-chat / retargeting bid to.

Leakage rules (the point of this stage)
  * Allowed: what is known when the session begins
      - session context: channel group, device, country, date (day of week, retail event,
        days to Christmas), GA's own session counter (ga_session_number), is_first_session
      - user history from STRICTLY EARLIER sessions only (same user, earlier date, or same
        date with a smaller ga_session_number): counts of prior sessions / product views /
        add-to-carts / checkouts / purchases, days since last session, prior page views.
  * Forbidden: anything measured during or after the session - has_view_item, has_add_to_cart,
    has_begin_checkout, has_add_payment_info, n_events, n_page_views, duration_sec, n_orders,
    revenue_usd - and user-level totals that include the future (dim_user n_orders, lifetime
    revenue, RFM segment).
  * Time-based split (no random shuffling): train 2020-11-01..12-20, validation 12-21..01-03,
    test 2021-01-04..01-31. Hyper-parameters and the early-stopping round are chosen on
    validation; test is scored once.
  * A deliberately leaky model (adds in-session funnel flags) is trained only to show how
    leakage inflates metrics. It is never a candidate.
Data: powerbi/data/pbi_fct_sessions.csv and dimension CSVs exported from the BigQuery star schema.
Outputs: reports/ga4_model/*
"""
import json
from pathlib import Path

import lightgbm as lgb
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, log_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "powerbi" / "data"
OUT = ROOT / "reports" / "ga4_model"
OUT.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(42)
TRAIN_END, VALID_END = 20201220, 20210103
LEAKY = ["has_view_item", "has_add_to_cart", "has_begin_checkout", "n_page_views", "duration_sec", "n_events"]


def load():
    keys = {c: str for c in ["user_key", "session_key", "channel_key", "geo_key", "device_key"]}
    s = pd.read_csv(DATA / "pbi_fct_sessions.csv", dtype=keys)
    ch = pd.read_csv(DATA / "pbi_dim_channel.csv", dtype=keys)[["channel_key", "channel_group"]]
    dt = pd.read_csv(DATA / "pbi_dim_date.csv", parse_dates=["date"])[["date_key", "date", "day_of_week", "is_weekend", "retail_event"]]
    s = s.merge(ch, on="channel_key", how="left").merge(dt, on="date_key", how="left")
    assert s.channel_group.notna().all() and s.date.notna().all()
    return s


def build_features(s):
    """History features use only strictly earlier time points of the same user.
    A time point is (date_key, ga_session_number); 242 sessions share one with another
    session of the same user, so they are aggregated together and neither sees the other."""
    s = s.copy()
    s["one"] = 1
    src = {"has_view_item": "prior_view_item_sessions", "has_add_to_cart": "prior_cart_sessions",
           "has_begin_checkout": "prior_checkout_sessions", "has_purchase": "prior_purchase_sessions",
           "n_page_views": "prior_page_views", "one": "prior_sessions_observed"}
    tp = (s.groupby(["user_key", "date_key", "ga_session_number"], sort=True)[list(src)].sum()
            .join(s.groupby(["user_key", "date_key", "ga_session_number"])["date"].first()).reset_index())
    g = tp.groupby("user_key", sort=False)
    for a, b in src.items():
        tp[b] = g[a].cumsum() - tp[a]                       # exclusive cumulative sum = strictly earlier
    tp["days_since_prev_session"] = (tp.date - g.date.shift(1)).dt.days
    s = s.merge(tp[["user_key", "date_key", "ga_session_number", "days_since_prev_session", *src.values()]],
                on=["user_key", "date_key", "ga_session_number"], how="left", validate="many_to_one")
    s["has_prior_observed"] = (s.prior_sessions_observed > 0).astype(int)
    s["log_ga_session_number"] = np.log1p(s.ga_session_number)
    s["days_to_christmas"] = (pd.Timestamp("2020-12-25") - s.date).dt.days
    s["is_retail_event"] = s.retail_event.notna().astype(int)
    top_geo = s[s.date_key <= TRAIN_END].geo_key.value_counts().head(20).index    # chosen on train only
    s["country"] = np.where(s.geo_key.isin(top_geo), s.geo_key, "Other")
    s["split"] = np.select([s.date_key <= TRAIN_END, s.date_key <= VALID_END], ["train", "valid"], "test")
    return s.drop(columns="one")


CAT = ["channel_group", "device_key", "country"]
NUM = ["is_first_session", "log_ga_session_number", "day_of_week", "is_weekend", "is_retail_event", "days_to_christmas",
       "prior_sessions_observed", "prior_view_item_sessions", "prior_cart_sessions", "prior_checkout_sessions",
       "prior_purchase_sessions", "prior_page_views", "days_since_prev_session", "has_prior_observed"]


def to_lgb(df, cols):
    X = df[cols].copy()
    for c in CAT:
        if c in X:
            X[c] = pd.Categorical(X[c], categories=sorted(FULL[c].unique()))
    return X


def evaluate(y, p, name, n_boot=500):
    order = np.argsort(-p)
    def lift_at(k):
        top = order[: int(len(p) * k)]
        return y[top].mean() / y.mean(), y[top].sum() / y.sum()
    boot_ap, boot_auc = [], []
    for _ in range(n_boot):
        i = rng.integers(0, len(y), len(y))
        if y[i].sum() == 0:
            continue
        boot_ap.append(average_precision_score(y[i], p[i])); boot_auc.append(roc_auc_score(y[i], p[i]))
    l5, r5 = lift_at(0.05); l10, r10 = lift_at(0.10)
    return {"model": name, "roc_auc": roc_auc_score(y, p), "roc_auc_ci95": np.percentile(boot_auc, [2.5, 97.5]).tolist(),
            "pr_auc": average_precision_score(y, p), "pr_auc_ci95": np.percentile(boot_ap, [2.5, 97.5]).tolist(),
            "brier": brier_score_loss(y, p), "log_loss": log_loss(y, np.clip(p, 1e-6, 1 - 1e-6)),
            "lift_top5pct": l5, "recall_top5pct": r5, "lift_top10pct": l10, "recall_top10pct": r10,
            "precision_top10pct": y[order[: int(len(p) * 0.1)]].mean()}


def paired_boot_diff(y, p_a, p_b, n=500):
    d = []
    for _ in range(n):
        i = rng.integers(0, len(y), len(y))
        d.append(average_precision_score(y[i], p_a[i]) - average_precision_score(y[i], p_b[i]))
    return {"pr_auc_diff": float(np.mean(d)), "ci95": np.percentile(d, [2.5, 97.5]).tolist(), "share_boot_le_0": float(np.mean(np.array(d) <= 0))}


def fit_lgb(tr, va, cols, params):
    m = lgb.LGBMClassifier(n_estimators=2000, learning_rate=0.03, verbose=-1, random_state=42, **params)
    m.fit(to_lgb(tr, cols), tr.has_purchase, eval_set=[(to_lgb(va, cols), va.has_purchase)], eval_metric="average_precision",
          callbacks=[lgb.early_stopping(100, verbose=False)])
    return m


def main():
    global FULL
    s = build_features(load()); FULL = s
    tr, va, te = (s[s.split == k] for k in ["train", "valid", "test"])
    R = {"rows": {k: int((s.split == k).sum()) for k in ["train", "valid", "test"]},
         "purchase_rate": {k: float(s.loc[s.split == k, "has_purchase"].mean()) for k in ["train", "valid", "test"]}}
    yv, yt = va.has_purchase.values, te.has_purchase.values

    # Baseline 0: constant = training purchase rate.  Baseline 1: logistic regression on 3 simple fields.
    base_cols = ["channel_group", "device_key", "is_first_session"]
    lr = make_pipeline(ColumnTransformer([("oh", OneHotEncoder(handle_unknown="ignore"), base_cols[:2])], remainder="passthrough"),
                       LogisticRegression(max_iter=1000))
    lr.fit(tr[base_cols], tr.has_purchase)

    # Improved: LightGBM on all start-of-session features; small grid chosen on validation PR-AUC.
    grid = [dict(num_leaves=15, min_child_samples=200, reg_lambda=1.0, subsample=0.8, subsample_freq=1, colsample_bytree=0.8),
            dict(num_leaves=31, min_child_samples=200, reg_lambda=1.0, subsample=0.8, subsample_freq=1, colsample_bytree=0.8),
            dict(num_leaves=63, min_child_samples=500, reg_lambda=5.0, subsample=0.8, subsample_freq=1, colsample_bytree=0.8)]
    feats = CAT + NUM
    cands = []
    for prm in grid:
        m = fit_lgb(tr, va, feats, prm)
        cands.append((average_precision_score(yv, m.predict_proba(to_lgb(va, feats))[:, 1]), prm, m))
    best_ap, best_prm, gbm = max(cands, key=lambda c: c[0])
    R["grid_valid_pr_auc"] = [{"params": c[1], "valid_pr_auc": c[0], "best_iteration": c[2].best_iteration_} for c in cands]

    # Leakage demo: same model + in-session funnel flags (NOT deployable at session start)
    leaky = fit_lgb(tr, va, feats + LEAKY, best_prm)

    preds = {
        "Baseline 0: constant rate": np.full(len(te), tr.has_purchase.mean()),
        "Baseline 1: logistic (channel, device, first session)": lr.predict_proba(te[base_cols])[:, 1],
        "Improved: LightGBM (start-of-session + history)": gbm.predict_proba(to_lgb(te, feats))[:, 1],
        "LEAKY demo: + in-session funnel flags": leaky.predict_proba(to_lgb(te, feats + LEAKY))[:, 1],
    }
    res = pd.DataFrame([evaluate(yt, p, n) for n, p in preds.items()])
    res.to_csv(OUT / "model_comparison_test.csv", index=False)
    R["test_metrics"] = res.to_dict(orient="records")
    R["improved_vs_logistic_pr_auc"] = paired_boot_diff(yt, preds["Improved: LightGBM (start-of-session + history)"],
                                                        preds["Baseline 1: logistic (channel, device, first session)"])

    # Sensitivity for the channel caveat ("Not recorded" sessions almost never purchase)
    p_imp = preds["Improved: LightGBM (start-of-session + history)"]
    rec = (te.channel_group != "Not recorded").values
    nochan_cols = [c for c in feats if c != "channel_group"]
    m_nochan = fit_lgb(tr, va, nochan_cols, best_prm)
    p_nochan = m_nochan.predict_proba(to_lgb(te, nochan_cols))[:, 1]
    R["sensitivity"] = {
        "test_excluding_not_recorded_sessions": evaluate(yt[rec], p_imp[rec], "Improved, recorded-channel sessions only", 300),
        "model_without_channel_feature": evaluate(yt, p_nochan, "Improved without channel_group", 300),
    }

    # Recalibration: train period includes the holiday peak (purchase rate 1.6%) while Jan is ~1.0%,
    # so raw probabilities run high. Platt scaling fitted on VALIDATION predictions only.
    p_val = gbm.predict_proba(to_lgb(va, feats))[:, 1]
    logit = lambda p: np.log(np.clip(p, 1e-6, 1 - 1e-6) / (1 - np.clip(p, 1e-6, 1 - 1e-6)))
    platt = LogisticRegression().fit(logit(p_val).reshape(-1, 1), yv)
    p_cal = platt.predict_proba(logit(p_imp).reshape(-1, 1))[:, 1]
    R["recalibration"] = {"brier_raw": brier_score_loss(yt, p_imp), "brier_platt": brier_score_loss(yt, p_cal),
                          "mean_pred_raw": float(p_imp.mean()), "mean_pred_platt": float(p_cal.mean()), "observed_rate": float(yt.mean()),
                          "roc_auc_unchanged": roc_auc_score(yt, p_cal)}

    # Calibration (deciles of predicted probability) and drivers (mean |SHAP| via LightGBM pred_contrib)
    cal = pd.DataFrame({"p": p_imp, "p_platt": p_cal, "y": yt})
    cal["bin"] = pd.qcut(cal.p.rank(method="first"), 10, labels=range(1, 11))
    cal = cal.groupby("bin", observed=True).agg(mean_pred=("p", "mean"), mean_pred_platt=("p_platt", "mean"), observed_rate=("y", "mean"), n=("y", "size"))
    cal.to_csv(OUT / "calibration_test.csv")
    contrib = gbm.booster_.predict(to_lgb(te, feats), pred_contrib=True)[:, :-1]
    shap_imp = pd.Series(np.abs(contrib).mean(0), index=feats).sort_values(ascending=False)
    shap_imp.to_csv(OUT / "feature_importance_shap_test.csv", header=["mean_abs_shap_logodds"])
    R["feature_importance_top"] = shap_imp.head(10).to_dict()
    R["chosen_params"] = best_prm; R["best_iteration"] = gbm.best_iteration_
    # Segment lift for the business story: purchase rate of top-decile vs rest on test
    R["top_decile_purchase_rate"] = float(yt[np.argsort(-p_imp)[: len(yt) // 10]].mean())

    # Charts
    fig, ax = plt.subplots(1, 3, figsize=(16, 4.6))
    from sklearn.metrics import precision_recall_curve
    for n, p in preds.items():
        if n.startswith("Baseline 0"):
            continue
        pr, rc, _ = precision_recall_curve(yt, p)
        ax[0].plot(rc, pr, label=n.split(":")[0] + (" (leaky)" if "LEAKY" in n else ""), ls=":" if "LEAKY" in n else "-")
    ax[0].axhline(yt.mean(), color="#999", ls="--", lw=0.8, label="Prevalence")
    ax[0].set(title="Precision-recall on test (Jan 2021)", xlabel="Recall", ylabel="Precision", ylim=(0, 1)); ax[0].legend(frameon=False, fontsize=8)
    ax[1].plot([0, cal.mean_pred.max()], [0, cal.mean_pred.max()], color="#999", ls="--", lw=0.8)
    ax[1].plot(cal.mean_pred, cal.observed_rate, marker="o", label="raw")
    ax[1].plot(cal.mean_pred_platt, cal.observed_rate, marker="s", label="Platt (fit on valid)"); ax[1].legend(frameon=False)
    ax[1].set(title="Calibration (improved model, test)", xlabel="Mean predicted probability", ylabel="Observed purchase rate")
    shap_imp.head(10)[::-1].plot.barh(ax=ax[2], color="#3b6ea5")
    ax[2].set(title="Top drivers (mean |SHAP|, test)", xlabel="Mean |contribution| (log-odds)")
    for a in ax: a.spines[["top", "right"]].set_visible(False)
    fig.tight_layout(); fig.savefig(OUT / "conversion_model_test.png", dpi=130); plt.close(fig)

    json.dump(R, open(OUT / "results.json", "w"), indent=2, default=float)
    print(res.round(4).to_string()); print(json.dumps({k: R[k] for k in ["rows", "purchase_rate", "improved_vs_logistic_pr_auc", "chosen_params", "best_iteration", "top_decile_purchase_rate"]}, indent=1, default=float))
    print(json.dumps(R["sensitivity"], indent=1, default=float)); print(shap_imp.round(4).to_string()); print(cal.round(4)); print(R["recalibration"])


if __name__ == "__main__":
    main()

"""Clean + profile Criteo 10% sample. All numbers printed here come from the data; nothing is hard-coded."""
import json, numpy as np, pandas as pd
from pathlib import Path
from scipy import stats
root = Path(__file__).resolve().parents[1]
df = pd.read_parquet(root / "data/interim/criteo_10pct_raw.parquet")
r = {"rows_raw": len(df), "cols": list(df.columns)}
# --- quality
r["missing_per_col"] = df.isna().sum().astype(int).to_dict()
r["exact_duplicate_rows"] = int(df.duplicated().sum())
for c in ["treatment","exposure","visit","conversion"]:
    r[f"{c}_values"] = df[c].value_counts(dropna=False).sort_index().astype(int).rename(index=str).to_dict()
r["features_describe"] = df[[f"f{i}" for i in range(12)]].describe().T.round(4).to_dict(orient="index")
r["features_nunique"] = df[[f"f{i}" for i in range(12)]].nunique().astype(int).to_dict()
# --- logical consistency
r["conversion_without_visit"] = int(((df.conversion==1)&(df.visit==0)).sum())
r["exposure_in_control"] = int(((df.exposure==1)&(df.treatment==0)).sum())
# --- clean: cast types (no rows dropped unless rule violated)
clean = df.copy()
for c in ["treatment","exposure","visit","conversion"]:
    clean[c] = clean[c].astype("int8")
clean[[f"f{i}" for i in range(12)]] = clean[[f"f{i}" for i in range(12)]].astype("float32")
clean.insert(0, "row_id", np.arange(len(clean), dtype="int64"))
r["rows_clean"] = len(clean)
(root / "data/processed").mkdir(parents=True, exist_ok=True); (root / "reports").mkdir(exist_ok=True)
clean.to_parquet(root / "data/processed/criteo_10pct.parquet", index=False)
# --- experiment sanity: treatment share & covariate balance (standardized mean diff)
t = clean.treatment==1
r["treatment_share"] = round(float(t.mean()), 4)
smd = {}
for f in [f"f{i}" for i in range(12)]:
    a, b = clean.loc[t, f], clean.loc[~t, f]
    smd[f] = round(float((a.mean()-b.mean())/np.sqrt((a.var()+b.var())/2)), 4)
r["covariate_smd"] = smd
# --- A/B: difference in proportions, 95% CI (Wald, unpooled) + two-proportion z test
ab = {}
for y in ["visit","conversion","exposure"]:
    p1, p0 = clean.loc[t,y].mean(), clean.loc[~t,y].mean()
    n1, n0 = t.sum(), (~t).sum()
    se = np.sqrt(p1*(1-p1)/n1 + p0*(1-p0)/n0)
    pp = clean[y].mean(); se0 = np.sqrt(pp*(1-pp)*(1/n1+1/n0))
    z = (p1-p0)/se0 if se0>0 else np.nan
    ab[y] = {"rate_treatment": round(p1,6), "rate_control": round(p0,6), "abs_diff": round(p1-p0,6),
             "ci95": [round(p1-p0-1.96*se,6), round(p1-p0+1.96*se,6)],
             "relative_lift": round((p1-p0)/p0,4) if p0>0 else None,
             "z": round(float(z),2), "p_value": float(2*stats.norm.sf(abs(z)))}
r["ab_test"] = ab
r["exposure_rate_within_treatment"] = round(float(clean.loc[t,"exposure"].mean()),4)
r["conversion_rate_given_visit"] = round(float(clean.loc[clean.visit==1,"conversion"].mean()),4)
(root/"reports/criteo_profile.json").write_text(json.dumps(r, indent=2, ensure_ascii=False, default=str))
print(json.dumps({k:v for k,v in r.items() if k not in ("features_describe",)}, indent=1, default=str))

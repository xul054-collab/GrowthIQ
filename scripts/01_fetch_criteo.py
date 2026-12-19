"""Fetch Criteo Uplift (10% sample) via scikit-uplift; fallbacks documented in docs/data_sources.md."""
import time, pandas as pd
from pathlib import Path
from sklift.datasets import fetch_criteo
out = Path(__file__).resolve().parents[1] / "data"
t = time.time()
ds = fetch_criteo(target_col="all", treatment_col="all", percent10=True,
                  data_home=str(out / "raw" / "criteo"))
df = pd.concat([ds.data, ds.target, ds.treatment], axis=1)
print("source: sklift.fetch_criteo(percent10=True)", df.shape, f"{time.time()-t:.0f}s")
print(df.dtypes)
(out / "interim").mkdir(parents=True, exist_ok=True)
df.to_parquet(out / "interim" / "criteo_10pct_raw.parquet", index=False)

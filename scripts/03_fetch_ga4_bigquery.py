"""
Fetch GA4 obfuscated ecommerce sample from BigQuery -> Parquet.

Cost safety:
  * Every query is DRY-RUN first; the script prints bytes to be scanned and stops if above MAX_GB.
  * maximum_bytes_billed is set on the real query, so BigQuery itself refuses anything larger.
  * Works in the BigQuery Sandbox (no billing account / no credit card).

Usage (Windows PowerShell, inside the GrowthIQ folder):
  python scripts/03_fetch_ga4_bigquery.py --project YOUR_PROJECT_ID
  python scripts/03_fetch_ga4_bigquery.py --project YOUR_PROJECT_ID --only profile   # just the cheap count query
"""
import argparse, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SQL = ROOT / "sql" / "bigquery"
OUT = ROOT / "data" / "raw" / "ga4"
MAX_GB = 20  # hard ceiling per query; the full sample is far smaller, dry-run shows the real figure

JOBS = {
    "profile": ("03_profile_counts.sql", None),
    "events":  ("01_events_flat.sql", "ga4_events_flat.parquet"),
    "items":   ("02_items_ecommerce.sql", "ga4_items.parquet"),
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", required=True, help="Your Google Cloud project id (Sandbox is fine)")
    ap.add_argument("--only", choices=list(JOBS), nargs="*")
    a = ap.parse_args()

    try:
        from google.cloud import bigquery
    except ImportError:
        sys.exit("Run first:  pip install google-cloud-bigquery db-dtypes pyarrow pandas")

    client = bigquery.Client(project=a.project)
    OUT.mkdir(parents=True, exist_ok=True)

    for name in (a.only or list(JOBS)):
        sql_file, out_name = JOBS[name]
        sql = (SQL / sql_file).read_text(encoding="utf-8")

        dry = client.query(sql, job_config=bigquery.QueryJobConfig(dry_run=True, use_query_cache=False))
        gb = dry.total_bytes_processed / 1e9
        print(f"[{name}] dry-run: will scan {gb:.3f} GB")
        if gb > MAX_GB:
            sys.exit(f"[{name}] stopped: above {MAX_GB} GB safety limit, nothing was run.")

        cfg = bigquery.QueryJobConfig(maximum_bytes_billed=int(MAX_GB * 1e9))
        t = time.time()
        # create_bqstorage_client=False -> plain REST download (no Storage Read API charges)
        df = client.query(sql, job_config=cfg).to_dataframe(create_bqstorage_client=False, progress_bar_type="tqdm")
        print(f"[{name}] {len(df):,} rows x {df.shape[1]} cols in {time.time()-t:.0f}s")
        if out_name:
            df.to_parquet(OUT / out_name, index=False)
            print(f"[{name}] saved -> {OUT / out_name}")
        else:
            print(df.T.to_string())


if __name__ == "__main__":
    main()

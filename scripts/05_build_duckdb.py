"""Build data/growthiq.duckdb from processed Parquet. Safe to re-run; GA4 tables are added once GA4 data exists."""
from pathlib import Path
import duckdb

ROOT = Path(__file__).resolve().parents[1]
PROC = (ROOT / "data/processed").as_posix()
(ROOT / "data").mkdir(exist_ok=True)
con = duckdb.connect(str(ROOT / "data/growthiq.duckdb"))
con.execute((ROOT / "sql/duckdb/schema.sql").read_text(encoding="utf-8").replace("{processed}", PROC))

ga4 = {"events": "ga4_events", "sessions": "ga4_sessions", "orders": "ga4_orders", "items": "ga4_items",
       "purchase_items": "ga4_purchase_items", "item_funnel": "ga4_item_funnel",
       "purchase_events_no_txn": "ga4_purchase_events_no_txn"}
present = {t: f for t, f in ga4.items() if (ROOT / f"data/processed/{f}.parquet").exists()}
for t, f in present.items():
    con.execute(f"CREATE OR REPLACE TABLE ga4.{t} AS SELECT * FROM read_parquet('{PROC}/{f}.parquet')")
if "events" in present and "sessions" not in present:
    con.execute("""
    CREATE OR REPLACE TABLE ga4.dim_users AS
    WITH firsts AS (
      SELECT user_pseudo_id, event_ts, first_user_source, first_user_medium, device_category, country,
             ROW_NUMBER() OVER (PARTITION BY user_pseudo_id ORDER BY event_ts) AS rn
      FROM ga4.events)
    SELECT user_pseudo_id, event_ts AS first_seen_ts, CAST(event_ts AS DATE) AS first_seen_date,
           DATE_TRUNC('month', event_ts) AS cohort_month,
           first_user_source, first_user_medium, device_category, country
    FROM firsts WHERE rn = 1""")
if "sessions" in present:
    con.execute("""
    CREATE OR REPLACE TABLE ga4.dim_users AS
    WITH firsts AS (
      SELECT user_pseudo_id, session_start, session_date, first_user_source, first_user_medium, device_category, country,
             ROW_NUMBER() OVER (PARTITION BY user_pseudo_id ORDER BY session_start) AS rn,
             COUNT(*) OVER (PARTITION BY user_pseudo_id) AS n_sessions
      FROM ga4.sessions)
    SELECT user_pseudo_id, session_start AS first_seen_ts, session_date AS first_seen_date,
           DATE_TRUNC('month', session_date) AS cohort_month, DATE_TRUNC('week', session_date) AS cohort_week,
           first_user_source, first_user_medium, device_category AS first_device, country AS first_country, n_sessions
    FROM firsts WHERE rn = 1""")
print("tables:", con.execute("SELECT schema_name, table_name, estimated_size FROM duckdb_tables() ORDER BY 1,2").fetchall())
print("GA4 tables built:" , list(present) or "none yet (run scripts 03 and 04 first)")
con.close()

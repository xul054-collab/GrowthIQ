-- GrowthIQ analytical database (DuckDB). Two INDEPENDENT schemas: no cross-dataset keys exist or are invented.

CREATE SCHEMA IF NOT EXISTS criteo;
CREATE SCHEMA IF NOT EXISTS ga4;

-- ========== criteo: one row per (anonymous) user in a randomized ad experiment ==========
CREATE OR REPLACE TABLE criteo.experiment_users AS
SELECT * FROM read_parquet('{processed}/criteo_10pct.parquet');

CREATE OR REPLACE VIEW criteo.v_ab_summary AS
SELECT treatment,
       COUNT(*)                 AS users,
       AVG(exposure)            AS exposure_rate,
       AVG(visit)               AS visit_rate,
       AVG(conversion)          AS conversion_rate,
       SUM(conversion)          AS conversions
FROM criteo.experiment_users GROUP BY treatment;

-- ========== ga4: created only when GA4 parquet exists (see scripts/05_build_duckdb.py) ==========
-- ga4.events    : 1 row per event                        (PK ~ user_pseudo_id, event_ts, event_name, seq)
-- ga4.sessions  : 1 row per session_key                  (PK session_key; FK user_pseudo_id)
-- ga4.orders    : 1 row per (user_pseudo_id, transaction_id)
-- ga4.items     : 1 row per ecommerce event x item       (FK user_pseudo_id, ga_session_id, transaction_id)
-- ga4.dim_users : 1 row per user_pseudo_id (first seen, acquisition source, device, country)

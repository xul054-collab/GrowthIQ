# GrowthIQ — User Growth & Marketing Experiment Analytics

**English** · [中文](README.zh-CN.md)

> Independent research project built on official public datasets (Google Merchandise Store GA4 sample published by Google; Criteo Uplift Prediction Dataset by Criteo AI Lab). No employment, commercial or partnership relationship with Google or Criteo, and not endorsed by either.

An end-to-end analytics portfolio project on two real public datasets, built for **Business / Data / Growth Analyst** roles.
SQL data modeling in BigQuery, a Power BI semantic model, causal inference on a 1.4M-user ad experiment, and a leakage-safe conversion model.

> All numbers below are computed by the code in this repository from the raw public data. Neither dataset contains cost or margin, so no ROI or profit figure is claimed anywhere; break-even maths is given as formulas and any example cost is labelled as an assumption. The two datasets come from different platforms and are **never joined**.

| Track | Data | Business question |
|---|---|---|
| **GA4 e-commerce** | Google Analytics 4 obfuscated sample (Google Merchandise Store), BigQuery public dataset · 4.30M events · 360K sessions · 270K users · Nov 2020 – Jan 2021 | Where do shoppers drop off? Which channels and customers drive revenue? Can we spot buyers when a session starts? |
| **Criteo ad experiment** | Criteo Uplift v2 (AdKDD @ KDD 2018), 10% sample · 1.40M users · 85/15 randomized holdout | Do ads cause incremental visits and conversions? Whom should we target? |

**Live one-page report:** https://xul054-collab.github.io/GrowthIQ/en.html (English) · https://xul054-collab.github.io/GrowthIQ/ (Chinese) — GitHub Pages, source `docs/en.html`, `docs/index.html` · **Management report (Chinese):** `docs/final_report.md`

## Key findings
**GA4 (SQL + Power BI + ML)**
- **Funnel**: 78.6% of sessions never open a product page and 80% of product viewers never add to cart → the upper funnel is the bigger lever than checkout. A strict funnel ordered by event time confirms the drop-off points (session level: view 21.4% → cart 19.7% → checkout 35.7% → payment 70.7% → purchase 74.0%). Only 5,416 of the 11,106 open-funnel checkout sessions viewed and carted earlier in the same session, so many checkouts rely on earlier sessions (or on obfuscated events).
- **Retention**: week-1 retention of December (holiday) cohorts is 2.5–3.3% vs 5.1–6.7% for November cohorts — holiday acquisition looks like one-off gift buying.
- **Repeat purchase**: headline repeat rate 11.9%, but 58% of "second orders" are placed the same day; next-day-or-later repeat rate is **5.0%**.
- **RFM**: "At-risk, high-value" buyers are 18.7% of buyers but **32.6% of revenue** (62 days since last order) → first win-back target.
- **Channels** (Wilson 95% CIs): Referral converts at 3.89% [3.66, 4.12], Organic 1.61% [1.54, 1.69], Paid Search 0.61% [0.46, 0.81]. 32% of revenue is attributed to the store's own domain (self-referral) → a concrete tracking fix (referral exclusion).
- **Purchase prediction at session start** (out-of-time test on Jan 2021): LightGBM PR-AUC **0.067 [0.059, 0.078]** vs 0.030 for logistic regression and 0.0097 prevalence; the top 10% of scored sessions hold **55% of purchases (5.5× lift)**. A deliberately leaky model scores ROC 0.998 — shown only to demonstrate leakage.

**Criteo (causal inference)**
- Valid randomization (no sample-ratio mismatch, p = 0.998), but a cross-fitted propensity model (AUC 0.509) reveals the file pools several tests, so the naive difference in means is biased.
- Doubly robust **AIPW** effect: visits **+0.72 pp [0.63, 0.80]** (+19%), conversions **+0.10 pp [0.08, 0.12]** (+52%). The unadjusted estimate (+1.03 pp) is about 43% higher than the AIPW-adjusted one (+0.72 pp), which points to sample composition and possible confounding; it does not prove the true bias is exactly 43%. Criteo states that the public file is anonymized and non-uniformly sub-sampled so that the original incrementality level cannot be deduced; these effects describe the public sample only.
- Effect of actually being exposed (IV / CACE): +20.3 pp on visits — exposure is only 3.6% of the treated group.
- **Uplift modeling** (60/20/20 split, test scored once): S-learner Qini 0.090 [0.072, 0.109] vs 0.015 random. Targeting the top 10% by predicted uplift captures **~84% of incremental visits** (IPW-adjusted), lowering the break-even value per visit roughly 8×.

## Power BI report
Four pages built in Power BI Desktop on the GA4 star schema (10 tables, 59 DAX measures). Every card matches the BigQuery SQL results; see [`powerbi/expected_values.md`](powerbi/expected_values.md).

| | |
|---|---|
| ![Growth overview](reports/powerbi/01_growth_overview.png) | ![Conversion funnel](reports/powerbi/02_conversion_funnel.png) |
| ![Retention & customers](reports/powerbi/03_retention_customers.png) | ![Channel & product](reports/powerbi/04_channel_product.png) |

Project files: [`powerbi/pbip/`](powerbi/pbip) (PBIP format: TMDL semantic model + PBIR report definition), generated by [`powerbi/build_pbip.py`](powerbi/build_pbip.py). To open it: export the `pbi_*` tables to `powerbi/data/`, run `python powerbi/build_pbip.py <output folder> "<output folder>\data\"` (this writes the report and gzipped data), open `GrowthIQ.pbip` in Power BI Desktop and click Refresh. Data files and the `.pbix` are not committed.

## Architecture
See [`docs/architecture.md`](docs/architecture.md) (Mermaid diagram).
```
GA4 public data ─► BigQuery staging ─► star schema (4 facts, 6 dims, RFM mart) ─► 35 data tests
                                     ├─► 6 analysis SQL scripts ─► reports/analysis
                                     └─► pbi_* exports ─► Power BI (59 DAX measures, 4 pages)
                                                        └─► Python purchase-propensity model
Criteo public data ─► Python A/B analysis (SRM, balance, ITT, MDE, CACE, AIPW) ─► uplift models
```

## Repository
```
sql/bigquery/models/     00 setup (UDFs) · 10 staging · 20 facts · 30 dimensions · 40 RFM mart · 50 Power BI exports
sql/bigquery/tests/      35 data tests (volume, uniqueness, not-null, FK, reconciliation)
sql/bigquery/analysis/   funnel · cohort retention · repeat purchase · RFM · channel (Wilson CI) · product (Pareto) · checks
powerbi/                 PBIP project (pbip/) + generator · DAX measures · relationships · build guide · expected values
scripts/20-21            Criteo experiment analysis and uplift modeling
scripts/30               GA4 start-of-session purchase model (time split, leakage tests)
tests/                   pytest: experiment statistics + leakage guards (8 tests)
docs/                    data sources & licenses · data dictionary · data quality · star schema · per-stage write-ups
                         final business report · code walkthrough · resume bullets & interview prep
reports/                 machine-readable results (CSV / JSON / PNG)
```

## Tech stack
BigQuery SQL (CTEs, window functions, `ARRAY_AGG`/`UNNEST`, UDFs) · Power BI / DAX · Python (pandas, NumPy, SciPy, statsmodels, scikit-learn, LightGBM, scikit-uplift, matplotlib) · pytest

## Reproduce
```bash
pip install -r requirements.txt
python scripts/01_fetch_criteo.py && python scripts/02_clean_profile_criteo.py
python scripts/20_criteo_ab_test.py      # ~5 min on 2 cores
python scripts/21_criteo_uplift.py       # ~4 min
python -m pytest tests/
```
GA4: create a free BigQuery Sandbox project, run `sql/bigquery/models/00…50` in order, then `sql/bigquery/tests/data_tests.sql` and `sql/bigquery/analysis/*.sql`. Export the ten `pbi_*` tables to `powerbi/data/`, then run `python scripts/30_ga4_conversion_model.py`. Step-by-step notes: `docs/ga4_bigquery_setup.md`, `powerbi/powerbi_guide.md`.

## Data & licenses
- **Criteo Uplift Prediction Dataset** — CC BY-NC-SA 4.0 (non-commercial use with attribution). Diemert E., Betlei A., Renaudin C., Amini M.-R. *A Large Scale Benchmark for Uplift Modeling.* AdKDD & TargetAd @ KDD 2018.
- **GA4 obfuscated sample ecommerce** — Google BigQuery Public Datasets (`bigquery-public-data.ga4_obfuscated_sample_ecommerce`). Obfuscated data with placeholder values; only aggregated results are shown.
- Raw data files are not redistributed (`.gitignore`). Details: [`docs/data_sources.md`](docs/data_sources.md).

## Limitations
No cost / margin data (no ROI); Criteo features are anonymized (scores, not personas); GA4 item IDs in view and purchase events barely overlap, so product-level view→purchase conversion is not reported; the session channel may partly depend on in-session events (sensitivity analysis in `docs/ga4_conversion_model.md`).

---
Author: Xuanyu Liu · UC San Diego

## Separate study: AI subscription monetization
[`research/ai_monetization/`](research/ai_monetization) holds an independent, assumption-based unit-economics and experiment-design study (simulated parameters, not company data). It does not use the GA4 or Criteo data.

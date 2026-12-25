# Zippto Night Owl — Late-Night Delivery Analysis

End-to-end analytics pipeline evaluating Zippto's **Night Owl (00:00–03:59 IST)** launch across 16 weeks (3 Aug – 22 Nov 2026), built with **PostgreSQL 19, Python, SQL, Streamlit, and Power BI**.

## Live Links & Deliverables

| Deliverable | Link |
| :--- | :--- |
| **Live Interactive Dashboard (Streamlit)** | https://zippto-night-owl-shivom.streamlit.app |
| **Full Analysis Report PDF** *(incl. 1-Page CFO Memo on Page 2)* | [report/Zippto_Night_Owl_Report.pdf](report/Zippto_Night_Owl_Report.pdf) |
| **Standalone 1-Page CFO Decision Memo** | [report/Zippto_Night_Owl_CFO_Memo_1Page.pdf](report/Zippto_Night_Owl_CFO_Memo_1Page.pdf) |
| **Official Q1–Q12 Answer Table & SQL** | [report/answer_table.md](report/answer_table.md) · [sql/01_clean_m1.sql](sql/01_clean_m1.sql) · [sql/02_metrics_m2.sql](sql/02_metrics_m2.sql) |
| **AI Judgment Log (M7)** | [report/ai_judgment.md](report/ai_judgment.md) |
| **Reconciliation Check Script (23 Assertions)** | [scripts/verify_submission.py](scripts/verify_submission.py) |

![Zippto Night Owl Live Dashboard](dashboard/screenshots/01_overview.png)

## Executive Verdict: **FIX** *(Do Not Scale As-Is, Do Not Kill)*

- **Data Quality (M1):** Cleaned **340,249** raw rows into **316,981** delivered orders (`102,224` UTC→IST fixes, `3,702` duplicate IDs removed, `102,359` city spelling fixes, `900` unique test orders excluded, `10,005` refunds attributed to parent orders).
- **Unit Economics (M2):** Night orders lose **−₹21.52/order** (**−₹6.32L** over 8 weeks) vs Day **+₹97.17/order**. Under Control-rate demand at the ₹25 fee, **Bengaluru** is profitable (`+₹75,430`), **Mumbai** is near breakeven (`−₹6,086`), and **Gurugram / Hyderabad** drive 100%+ of the loss.
- **Experiment & Novelty Decay (M4, n = 42,000):** Free delivery raised 8-week order frequency by **+14.85%** (`p = 1.66e-10`) with zero effect on conversion (`p = 0.38`) or AOV (`p = 0.71`), cutting var. CM by **−₹12.48/user**. Weekly lift decayed from **+36.57% (W9)** to **−0.03% (W16, p = 0.994)** while margin burn nearly tripled.
- **Turnaround Plan:** Restore ₹25 night fee everywhere and pilot 4→2 hub stores in HYD & GUR (pause if retention <87%). 8-week Night CM swings from **S0 −₹6,31,513** → **S1 −₹3,68,029** → **S2 +₹69,344** (pause HYD/GUR floor) → **S3 +₹1,47,171** (upper bound, 100% hub retention).
- **Bonus 1–3:** No daytime spillover (**DiD −0.0530, p = 0.0889**); W17–W20 forecast **14,152** orders (Seasonal Naive, **MAPE 3.91%**); **Ask the Data** chat deployed in Dashboard Tab 6 (zero-API deterministic engine over verified CSVs).
- **Cloud Architecture Note:** Live Streamlit dashboard runs on zero-PII PostgreSQL-exported aggregated CSVs in `dashboard/data/` (~115 KB total), requiring no database credentials or login.

> **Verdict: FIX — Do Not Scale As-Is, Do Not Kill.**  
> Night Owl created purely incremental demand (+21.1% weekly order jump at launch, 85.7% repeat rate), but lost **₹6.32L over 8 weeks (−₹21.52/order)**. Restoring the ₹25 night fee and right-sizing Gurugram & Hyderabad turns Night Owl profitable.

---

## Key Headline Findings

| Metric | Value | Takeaway |
|---|---|---|
| Delivered Orders (W1–W16, cleaned) | **316,981** | From 340,249 raw rows (`3,702` dup IDs & `900` unique test orders removed) |
| Post-Launch Net GMV (W9–W16) | **₹9.51 Cr** | #1 Bengaluru (₹3.21 Cr), #2 Mumbai (₹2.92 Cr), #3 Gurugram (₹1.70 Cr), #4 Hyderabad (₹1.68 Cr) |
| Night Order Share | **16.89%** | `29,343 / 173,726` orders; day volume flat (`+0.8%`), zero cannibalization |
| Contribution Margin / Order | **−₹21.52** vs **+₹97.17** | Night fixed store overhead (`896` store-nights × ₹2,300 = ₹20.61L) drives loss |
| Worst City (Unit Economics) | **Hyderabad (−₹52.14)** | Gurugram (−₹50.65, worst *total* loss); Mumbai (−₹9.41); Bengaluru (−₹1.77) |
| On-Time % / Refund Rate (GMV) | **80.31%** / **2.72%** | Night uses a 15-min SLA vs Day's 10-min (avg `12.51` vs `9.12` min); refunds unrelated to lateness |
| Night Repeat Rate | **85.72%** | `7,687 / 8,968` night buyers placed 2+ night orders in 8 weeks |
| A/B Test: Free Delivery (n = 42,000) | **+14.85% lift** | `0.7467` vs `0.6501` ord/user (`p = 1.66e-10`), but conversion flat (`p = 0.38`) & var CM/user **−₹12.48** (`p = 5.5e-48`) |

Full answers with exact SQL queries: [`report/answer_table.md`](report/answer_table.md)  
1-page leadership memo: [`report/executive_memo.md`](report/executive_memo.md) · 1-page CFO memo PDF: [`report/Zippto_Night_Owl_CFO_Memo_1Page.pdf`](report/Zippto_Night_Owl_CFO_Memo_1Page.pdf)

---

## Visual Highlights

| Launch Inflection (W1–W16) | Unit Economics (Night vs Day) |
|---|---|
| ![Weekly Orders](report/charts/01_weekly_orders_launch_inflection.png) | ![Unit Economics](report/charts/02_night_unit_economics_per_order.png) |

| City Breakeven Matrix | A/B Test: Volume vs Margin |
|---|---|
| ![City Breakeven](report/charts/03_city_breakeven_matrix.png) | ![A/B Experiment](report/charts/04_experiment_volume_vs_margin.png) |

| Hourly Demand & Refunds | Strategic Turnaround Scenarios |
|---|---|
| ![Hourly Profile](report/charts/05_hourly_demand_and_refund_rate.png) | ![Scenarios](report/charts/06_profit_turnaround_scenarios.png) |

| Hour-Band Unit Economics | Experiment Weekly Novelty Decay |
|---|---|
| ![Hour-Band Economics](report/charts/07_hour_band_unit_economics.png) | ![Novelty Decay](report/charts/08_experiment_novelty_weekly.png) |

| Bonus 1: Day-Spillover DiD | Bonus 2: W17–W20 Demand Forecast |
|---|---|
| ![Day Spillover DiD](report/charts/09_bonus_day_spillover_did.png) | ![Demand Forecast](report/charts/10_bonus_demand_forecast.png) |

---

## Live Dashboard Tours (6 Tabs)

| Tab 2: Unit Economics & Simulator | Tab 3: Operations & Refunds |
|---|---|
| ![Unit Economics & Simulator](dashboard/screenshots/02_unit_economics.png) | ![Ops & Refunds](dashboard/screenshots/03_ops_refunds.png) |

| Tab 4: A/B Test & Novelty Decay | Tab 5: Bonus Spillover & Forecast |
|---|---|
| ![A/B Test Audit](dashboard/screenshots/04_ab_test_audit.png) | ![Bonus Spillover & Forecast](dashboard/screenshots/05_bonus_spillover_forecast.png) |

| Tab 6: Ask the Data (Zero-API Deterministic Chat) |
|---|
| ![Ask the Data](dashboard/screenshots/06_ask_the_data.png) |

---

## Data Quality Traps Resolved

- **Mixed UTC & IST timestamps:** `102,224` raw `legacy_pos` rows carried UTC (`Z`) timestamps; converted cleanly to `Asia/Kolkata` (+05:30).
- **Cross-system & spelling duplicates:** Removed `3,702` duplicate `order_id` rows deterministically (`1,133` exact full-row duplicates + `2,569` cross-system/city-variant duplicates missed by naive `drop_duplicates()`).
- **City spelling variants:** Standardized `102,359` rows across 13 raw strings into 4 canonical cities (`Bengaluru`, `Mumbai`, `Gurugram`, `Hyderabad`).
- **Refund attribution:** Linked all `10,005` clean `-R` refund rows to parent delivered orders via `base_order_id` (avoids `4,303` night/day timestamp flips and excludes Nov 23 late refund-processing spillover from the 56-night store grid).
- **Test orders:** Excluded `900` unique `C_TEST_QA` / `is_test = TRUE` rows (`917` raw before deduplication).

---

## Verify Numbers

Run the automated reconciliation script against the dashboard CSVs, bonus forecast, and required deliverables (23 assertions covering Q1–Q12 counts, KPIs, store-night fixed costs, CM/order, A/B counts, forecast totals, and file existence):

```powershell
python scripts/verify_submission.py
```

---

## Repository Structure

```text
zippto-night-owl-analysis/
├── dashboard/
│   ├── app.py                        # 6-tab cloud-ready Streamlit dashboard (zero-PII CSVs)
│   ├── requirements.txt              # Cloud dependencies (streamlit>=1.52.0)
│   ├── data/                         # 6 PostgreSQL-exported aggregated CSVs (~115 KB, zero PII)
│   └── screenshots/                  # 6 live dashboard captures (01_overview – 06_ask_the_data)
├── report/
│   ├── Zippto_Night_Owl_Report.pdf           # Full analysis report (incl. 1-page CFO memo on P2)
│   ├── Zippto_Night_Owl_CFO_Memo_1Page.pdf   # Standalone 1-page CFO decision memo
│   ├── answer_table.md                       # Official Q1–Q12 answers & SQL queries
│   ├── executive_memo.md                     # Leadership recommendation & 30-60-90 day plan
│   ├── ai_judgment.md                        # M7 AI judgment log
│   ├── charts/                               # 10 high-res PNG charts (01–10)
│   └── *.csv / *.txt                         # DQ audit, unit economics, M4 novelty, Bonus 1–2 & stats
├── scripts/
│   ├── load_raw_to_pg.py             # Raw CSV/JSON ingestion into PostgreSQL `raw` schema
│   ├── profile_raw.py                # Schema & dirty-data profiling
│   ├── run_m1_cleaning.py            # Runs M1 cleaning SQL & verifies DQ reconciliation
│   ├── check_edge_cases_m2.py        # Spillover, store-night grid & promo checks
│   ├── run_m2_analysis.py            # Runs M2 views, Q1–Q12, sensitivity & A/B stats
│   ├── run_m3_charts_and_deepdive.py # SLA/refund deep-dives, turnaround scenarios & charts
│   ├── run_rubric_updates.py         # M4 novelty decay, hour-band economics & Bonus 1–2 runs
│   ├── export_powerbi_csvs.py        # Star-schema CSV exports for Power BI Desktop
│   ├── export_dashboard_data.py      # Exports zero-PII aggregated CSVs for Streamlit Cloud
│   ├── build_report_pdfs.py          # Generates full report & 1-page CFO memo PDFs
│   └── verify_submission.py          # 23 automated reconciliation & deliverable assertions
├── sql/
│   ├── 01_clean_m1.sql               # Typing, UTC→IST, city fix, dedup, clean tables & audit
│   └── 02_metrics_m2.sql             # Analytical views (`v_orders_enriched`, `v_store_nights`, etc.)
├── .gitignore                        # Excludes data/raw/, data/cleaned/, .env, .venv/
└── requirements.txt
```

---

## How to Reproduce

### Option A: Launch Live Dashboard Only *(no PostgreSQL required)*
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r dashboard/requirements.txt
python scripts/verify_submission.py
streamlit run dashboard/app.py
```

### Option B: Full PostgreSQL Pipeline End-to-End
1. **Setup environment & database:**
   ```powershell
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
   Create a local `.env` file (`DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`, `DB_NAME=zippto_db`) and place the raw dataset inside `data/raw/` (gitignored).

2. **Run pipeline end-to-end:**
   ```powershell
   python scripts/load_raw_to_pg.py
   python scripts/run_m1_cleaning.py
   python scripts/run_m2_analysis.py
   python scripts/run_m3_charts_and_deepdive.py
   python scripts/run_rubric_updates.py
   python scripts/export_powerbi_csvs.py
   python scripts/export_dashboard_data.py
   python scripts/build_report_pdfs.py
   python scripts/verify_submission.py
   ```
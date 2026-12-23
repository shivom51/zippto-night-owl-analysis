# M7: AI Judgment — Where AI Helped, How I Verified It, and Where It Was Wrong

Round 2 allows any AI tool, provided the analyst understands every line shipped and verifies every result against the data. Below is a candid log of how AI was used across this project.

## 1. Where AI Helped Most
- **SQL & Schema Architecture:** Speeding up repetitive boilerplate in `sql/01_clean_m1.sql` and `sql/02_metrics_m2.sql` (canonical city regex/CASE mapping, deterministic `ROW_NUMBER()` deduplication, UTC-to-IST conversion, and the zero-order `store_nights` cross-join grid).
- **Statistical & Visualization Code:** Drafting reusable helper functions for Welch t-tests, delta-method user-clustered ratio estimators (for AOV and CM/order), expanding prediction intervals, and consistent 300-DPI Matplotlib styling across 10 charts.
- **Executive Framing & Structuring:** Turning raw PostgreSQL outputs into a concise 1-page CFO decision memo (`Fix — do not scale as-is, do not kill`), turnaround scenarios (`S0–S3`), and structured report/dashboard layouts.

## 2. How I Verified Every AI-Generated Output
1. **Row-Count & Financial Reconciliation:** Checked exact arithmetic at every stage (`340,249 raw − 3,702 dup IDs − 900 unique test = 335,647 clean`; `29,343 + 129,727 + 14,656 = 173,726` post-launch orders; hour-band CM sum matches total Day+Night CM to the paisa).
2. **Trap Cross-Checks & Sensitivities:** Verified planted traps independently — naive `drop_duplicates()` vs `order_id` dedup (`1,133` vs `3,702` rows), refund-timestamp vs parent-order attribution (`4,303` flipped refunds), `896` (56-night) vs `912` (57-night spillover) store-night grids (`−₹21.52` vs `−₹22.78`), and ITT vs active-buyer metrics.
3. **Output-by-Output Manual Inspection:** Read every stdout table, p-value, confidence interval, and traceback instead of trusting a `"SUCCESS"` message. Also compared user-clustered AOV against naive order-level Welch tests (`p = 0.7081` vs `p = 0.7072`).
4. **Live Tooling Tests:** Verified PostgreSQL exports row-by-row, launched the Streamlit app locally across all tabs, and checked rendered PDF page counts and `₹` glyph rendering.

## 3. Where AI Was Wrong (Real Errors Caught & Fixed)

### Error #1 (Analytical / Business Impact — Biggest Catch): Overstated Mumbai S1 Profit
- **What AI got wrong:** When estimating Scenario S1 (removing Free Delivery and charging ₹25 everywhere), an initial quick estimate multiplied the **Control-arm variable CM (~₹61.99/order)** by **blended post-launch demand (`40.06 orders/store-night` in Mumbai)**, concluding that Mumbai would immediately flip **profitable (~+₹183/store-night)** once the fee returned.
- **How I caught it:** In `run_m3_charts_and_deepdive.py` (Deep Dive 4), I replaced blended volume with the **actual Control-arm order rate** (`0.6501` orders/user, or `36.70 orders/store-night` in Mumbai = `8,220` orders).
- **Corrected finding:** At the 8-week Control demand rate, **Mumbai stays slightly negative at −₹6,085.75 (−₹27.17/store-night)** — `₹0.74/order` below breakeven — meaning Mumbai needs a small fee/MOV tweak rather than being treated as automatically profitable like Bengaluru (`+₹75,430.20`). *(Later, the W16 novelty-decay check added nuance: because lift faded to `−0.03%` by Week 16, steady-state demand retention could beat the 8-week average — so presenting both as a range is more honest than a single point estimate.)*

### Error #2 (Forecasting Logic Bug): Wrong Model Refit After Backtest
- **What AI got wrong:** In `run_rubric_updates.py` v1 (Bonus 2), the backtest correctly selected **`Seasonal Naive (Last Week Same DOW)`** (`MAE 19.36`, `MAPE 3.91%`), **yet** the forecast block checked `use_trend = "Trend" in best_model_name`, evaluated to `False`, and silently refit **`Mean + Day-of-Week`** (`3,668/week` = 8-week average, `14,672` total) instead of repeating Week 16 (`3,538/week`, `14,152` total).
- **How I caught it:** I cross-checked the printed forecast (`3,668`) against the known Week 16 order total (`3,538`) and noticed `3,668 = 29,343 / 8` exactly.
- **Fix:** Rewrote Bonus 2 with explicit branching so `Seasonal Naive` genuinely repeats Week 16 with an expanding multi-step 95% prediction interval (`t · σ_wk · √h`), while plotting `OLS Linear Trend + DOW` separately as a sensitivity curve.

### Error #3 (Runtime & Version Bugs): Pandas 4 API & Layout Overflow
- AI generated `hist_wk["dt"]` subtraction with `.days` instead of `.dt.days` (crashed Chart 10 with `AttributeError`), used deprecated `.dayofweek` (Pandas 4 warning), and initially overflowed the 1-page CFO Memo layout before height-budget measurement caught it. All three were fixed and re-verified before saving outputs.
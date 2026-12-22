# Executive Memo: Zippto Night Owl — Scale, Fix, or Stop?

**To:** CEO & Leadership Team  
**From:** Data Analytics Team  
**Date:** December 23, 2026  
**Subject:** Night Owl 8-Week Launch Review & Profitability Turnaround Plan

---

## Recommendation: **FIX — Do Not Scale As-Is, Do Not Kill**

Night Owl unlocked real, incremental demand: total weekly orders jumped **+21.1%** at launch (W8: `18,132` → W9: `21,954`), day orders stayed flat (`+0.8%`), and **85.7%** of night buyers returned for 2+ orders over 8 weeks. However, the current setup lost **₹6.32L** in 8 weeks (**−₹21.52/order**, roughly **−₹41.0L annualized**), driven by three fixable issues: (1) free-delivery margin burn, (2) sub-scale store density in Gurugram and Hyderabad, and (3) elevated non-delivery refunds.

**Decision:** Immediately **end blanket free delivery** (restore the ₹25 night fee), **protect Bengaluru** (already profitable at ₹25), **apply a minor fee/MOV tweak in Mumbai** to clear breakeven, and **pause or consolidate Gurugram and Hyderabad** from 4 stores to 2 hub stores per city (only if ≥85–89% of demand is retained).

---

## 1. Key Findings Backed by Data

- **Incremental Demand, Slight Post-Launch Drift:** Since Sept 28, Night Owl delivered **29,343 orders** (**16.89%** of total volume, **~₹1.39 Cr** gross GMV, **₹9.06 Cr** annualized). Night orders drifted **−10.3%** from W9 (`3,946`) to W16 (`3,538`), signaling early-promo fatigue rather than accelerating organic growth.
- **Unit Economics Gap (Night −₹21.52 vs Day +₹97.17):** Lower AOV (**₹475.08** vs **₹575.30**), higher rider cost (**₹58** vs **₹34.81**), and fixed store overhead (**₹70.23/order** spread across `896` store-nights × ₹2,300 = **₹20.61L**) turn Night contribution margin negative.
- **Free Delivery Failed on Profit (A/B Test, n = 42,000 ITT):**
  - Test integrity passed: SRM `p = 0.34`, city balance `p = 0.49`, pre-launch A/A `p = 0.83`, no day cannibalization (`+0.95%, p = 0.28`).
  - Free delivery raised night orders/user by **+14.85%** (`0.7467` vs `0.6501`, `p = 1.66e-10`, 95% CI `[+10.2%, +19.9%]`).
  - **Crucial catch:** Buyer conversion barely moved (`21.53%` vs `21.18%`, **`p = 0.38`, not significant**). It subsidized *frequency* among existing buyers while cutting variable CM by **₹24.73/order** (`₹37.26` vs `₹61.99`) and **₹12.48/assigned user** (`p = 5.5e-48`). At 42,000 users, blanket free delivery burns **~₹5.24L** extra per 8 weeks.
- **Store Density Drives City Losses:** At the ₹25 control fee (var CM ~₹62/order), breakeven requires **~37.1 orders/store-night** (vs **47.2** blended and **61.7** under free delivery). Under control-rate demand across 4 stores/city:
  - **Bengaluru:** `42.6 ord/sn` → **+₹75,430** (profitable)
  - **Mumbai:** `36.7 ord/sn` → **−₹6,086** (needs just **+₹0.74/order** to break even)
  - **Hyderabad:** `21.5 ord/sn` → **−₹210,871** (**−₹52.14/order** actual, worst unit loss)
  - **Gurugram:** `21.1 ord/sn` → **−₹226,502** (largest total loss)
- **Two Operational Myths Dispelled:**
  1. **The SLA Illusion:** Night on-time rate (`80.31%` vs Day `66.58%`) reflects a **15-min SLA** vs Day's **10-min SLA** (+50% buffer). Actual night delivery averages **12.51 min** vs **9.12 min** (+37.2% slower).
  2. **Refunds Are Not Caused by Lateness:** Night refund rate is **1.5× higher** than Day (**2.72%** vs **1.81%** of GMV; **4.62%** vs **2.99%** of orders), but on-time (`4.68%`) and late (`4.40%`) night orders refund at the same rate with ~59–60% partial-refund severity. Rider speed will not fix refunds; investigate night-shift picking accuracy, missing/damaged stock, and refund-abuse patterns.

---

## 2. 8-Week Profit Turnaround Scenarios

| Scenario (56 Nights, Post-Launch Demand Basis) | Night Stores | Est. Orders | Total Night CM (8 wks) | Annualized Run-Rate | Swing vs S0 |
|---|---:|---:|---:|---:|---:|
| **S0: Actual Status Quo** (50% Free Del.) | 16 | 29,343 | **−₹6.32L** | −₹41.0L | — |
| **S1: End Free Delivery** (₹25 fee, Control rate) | 16 | 27,308 | **−₹3.68L** | −₹23.9L | +₹2.63L |
| **S2: ₹25 Fee + Pause HYD & GUR** | 8 | 17,772 | **+₹0.69L** | +₹4.5L | **+₹7.01L** |
| **S3: ₹25 Fee + Consolidate HYD/GUR 4→2*** | 12 | 27,308 | **+₹1.47L*** | +₹9.6L* | **+₹7.79L*** |

*\*S3 is an upper-bound estimate assuming 100% demand shifts to 2 hub stores/city with no SLA erosion. Breakeven for 2 hub stores requires **≥84.6%** retention in Hyderabad and **≥89.2%** in Gurugram (**≥86.9%** combined before turning negative).*

---

## 3. Recommended 30-60-90 Day Action Plan

1. **Days 1–14 (Immediate Margin Stop):** Replace blanket free delivery with the **₹25 night fee** (+₹2.63L / 8 wks saved immediately). Test a **MOV ≥ ₹599** waiver (instead of ₹0 unconditional) to push AOV up from ₹475 and test capping `NIGHT15` (currently ~18% of night orders, `₹3.18L` total discount / `₹70k` gross-margin cost).
2. **Days 15–45 (Footprint Right-Sizing):** Run a **30-day hub pilot** in Gurugram and Hyderabad (2 central stores/city instead of 4). Monitor delivery time and retention weekly — if combined retention drops below **87%**, shift to **S2** (pause overnight hours in HYD/GUR and redeploy ₹10.3L/8 wks of fixed overhead). In **Mumbai**, add a modest **₹5 night fee bump** or MOV threshold to clear its ₹6k 8-week deficit.
3. **Days 30–90 (Fix Quality & Refunds):** Add mandatory **refund reason codes**, photo-verified packing checks for night orders, and fresh-inventory cutoffs. Bringing Night refunds down from **2.72%** toward Day's **1.81%** recovers meaningful GMV leakage and protects the **85.7%** repeat base.

---

## 4. Data Quality & Analytical Limitations

- **Data Traps Resolved:** Deterministic deduplication removed **3,702** duplicate rows (incl. `2,569` cross-system/spelling dups missed by `drop_duplicates()`), **102,224** `legacy_pos` UTC timestamps were converted to IST, **102,359** city-spelling rows were standardized to 4 cities, and **900** unique test orders (`C_TEST_QA`) were excluded. Refunds (`10,005` rows) were linked to parent orders (preventing `4,303` timestamp flips), and Nov 23's 36 late refund-processing rows were excluded from the 56-night grid (`896` store-nights vs `912` sensitivity: −₹22.78/order).
- **What Is Missing from the Data:** No refund reason codes or SKU/category mix (needed to pinpoint why Night refunds 1.5× more), no long-term LTV/retention curves beyond Week 16, no rider utilization/shift constraints during hub consolidation, and no competitor night-pricing benchmark.
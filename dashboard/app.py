import math
import re
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd
import streamlit as st
from scipy import stats

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "dashboard" / "data"
REPORT_DIR = ROOT_DIR / "report"

st.set_page_config(
    page_title="Zippto Night Owl — Analytics Dashboard",
    page_icon="🦉",
    layout="wide",
    initial_sidebar_state="expanded",
)

NAVY = "#1B365D"
TEAL = "#008080"
CORAL = "#D9534F"
AMBER = "#E69F00"
SLATE = "#6C757D"
GREEN = "#2E8B57"
LIGHT_BLUE = "#5B9BD5"

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 9.3,
    "axes.titlesize": 11.2,
    "axes.titleweight": "bold",
    "axes.edgecolor": "#CBD5E1",
    "axes.grid": True,
    "grid.alpha": 0.25,
    "grid.linestyle": "--",
    "figure.facecolor": "white",
    "axes.facecolor": "white",
})


# ------------------------------------------------------------------
# HELPERS
# ------------------------------------------------------------------
def to_bool(series: pd.Series) -> pd.Series:
    return series.astype(str).str.strip().str.lower().isin(["true", "t", "1", "yes"])


def fmt_inr(val: float, decimals: int = 2) -> str:
    sign = "−" if val < 0 else ""
    return f"{sign}₹{abs(val):,.{decimals}f}"


def fmt_lakhs(val: float) -> str:
    sign = "−" if val < 0 else ""
    return f"{sign}₹{abs(val) / 1e5:.2f}L"


def fmt_p(p: float) -> str:
    if p == 0.0:
        return "<1e-300"
    if p < 0.0001:
        return f"{p:.2e}"
    return f"{p:.4f}"


def welch_from_suff(n1, s1, sq1, n2, s2, sq2):
    if n1 < 2 or n2 < 2:
        return 0.0, 0.0, 0.0, 0.0, 0.0, 1.0
    m1 = s1 / n1
    m2 = s2 / n2
    v1 = max(0.0, (sq1 - (s1 * s1) / n1) / (n1 - 1))
    v2 = max(0.0, (sq2 - (s2 * s2) / n2) / (n2 - 1))
    se = math.sqrt(v1 / n1 + v2 / n2)
    diff = m1 - m2
    if se == 0:
        return m1, m2, diff, diff, diff, 1.0
    t_stat = diff / se
    num = (v1 / n1 + v2 / n2) ** 2
    den = ((v1 / n1) ** 2) / (n1 - 1) + ((v2 / n2) ** 2) / (n2 - 1)
    df = num / den if den > 0 else (n1 + n2 - 2)
    p_val = float(2.0 * stats.t.sf(abs(t_stat), df))
    t_crit = float(stats.t.ppf(0.975, df))
    return m1, m2, diff, diff - t_crit * se, diff + t_crit * se, p_val


def two_prop_z(k1, n1, k2, n2):
    if n1 < 1 or n2 < 1:
        return 0.0, 0.0, 0.0, 0.0, 0.0, 1.0
    p1 = k1 / n1
    p2 = k2 / n2
    diff = p1 - p2
    p_pool = (k1 + k2) / (n1 + n2)
    se_pool = math.sqrt(max(0.0, p_pool * (1.0 - p_pool) * (1.0 / n1 + 1.0 / n2)))
    z = diff / se_pool if se_pool > 0 else 0.0
    p_val = float(2.0 * stats.norm.sf(abs(z)))
    se_unp = math.sqrt(max(0.0, p1 * (1.0 - p1) / n1 + p2 * (1.0 - p2) / n2))
    return (
        p1 * 100.0,
        p2 * 100.0,
        diff * 100.0,
        (diff - 1.959964 * se_unp) * 100.0,
        (diff + 1.959964 * se_unp) * 100.0,
        p_val,
    )


def safe_read_csv(path: Path) -> pd.DataFrame:
    return pd.read_csv(path) if path.exists() else pd.DataFrame()


@st.cache_data
def load_data():
    wc = pd.read_csv(DATA_DIR / "weekly_city_band.csv")
    wc["is_night"] = to_bool(wc["is_night"])
    wc["is_since_launch"] = to_bool(wc["is_since_launch"])

    sn = pd.read_csv(DATA_DIR / "store_nights.csv")
    hourly = pd.read_csv(DATA_DIR / "hourly_city.csv")
    hourly["is_night"] = to_bool(hourly["is_night"])

    sla = pd.read_csv(DATA_DIR / "sla_city.csv")
    sla["is_night"] = to_bool(sla["is_night"])
    sla["is_on_time"] = to_bool(sla["is_on_time"])

    exp_city = pd.read_csv(DATA_DIR / "exp_city_summary.csv")
    exp_city["exp_key"] = exp_city["experiment_group"].astype(str).str.strip().str.lower()

    exp_wk = pd.read_csv(DATA_DIR / "exp_weekly_city.csv")
    exp_wk["exp_key"] = exp_wk["experiment_group"].astype(str).str.strip().str.lower()

    ai_md_path = REPORT_DIR / "ai_judgment.md"
    ai_judgment_md = ai_md_path.read_text(encoding="utf-8") if ai_md_path.exists() else ""

    return {
        "wc": wc,
        "sn": sn,
        "hourly": hourly,
        "sla": sla,
        "exp_city": exp_city,
        "exp_wk": exp_wk,
        "dq": safe_read_csv(REPORT_DIR / "m1_cleaning_audit.csv"),
        "answers": safe_read_csv(REPORT_DIR / "m2_answers_q1_q12.csv"),
        "hb_ref": safe_read_csv(REPORT_DIR / "m2_hour_band_unit_economics.csv"),
        "city_night": safe_read_csv(REPORT_DIR / "m2_city_night_economics.csv"),
        "store_perf": safe_read_csv(REPORT_DIR / "m2_store_night_performance.csv"),
        "scenarios": safe_read_csv(REPORT_DIR / "m3_scenario_matrix.csv"),
        "scorecard": safe_read_csv(REPORT_DIR / "m4_experiment_scorecard.csv"),
        "novelty_ref": safe_read_csv(REPORT_DIR / "m4_weekly_novelty.csv"),
        "b1": safe_read_csv(REPORT_DIR / "bonus1_day_spillover_did.csv"),
        "b2_bt": safe_read_csv(REPORT_DIR / "bonus2_forecast_backtest.csv"),
        "b2_fc": safe_read_csv(REPORT_DIR / "bonus2_forecast_w17_w20.csv"),
        "ai_judgment_md": ai_judgment_md,
    }


def answer_question(query: str, d: dict) -> str:
    """Deterministic, zero-hallucination analyst chat engine over verified CSVs."""
    q = query.strip().lower()
    if not q:
        return "Ask a specific question about Zippto Night Owl (e.g., 'What is Q6?', 'Compare Mumbai vs Hyderabad', 'Did free delivery lift decay by W16?', or '4-week forecast for W17-W20')."

    ans_df = d["answers"]
    cn_df = d["city_night"]
    sp_df = d["store_perf"]
    hb_df = d["hb_ref"]
    sc_df = d["scenarios"]
    nv_df = d["novelty_ref"]
    b1_df = d["b1"]
    b2_fc = d["b2_fc"]
    b2_bt = d["b2_bt"]

    # 1. Exact Q1-Q12 lookup (regex prevents Q1 matching Q10/Q11/Q12)
    m_q = re.search(r"\b(?:q|question\s*)(1[0-2]|[1-9])\b", q)
    if m_q and not ans_df.empty:
        qid = f"q{m_q.group(1)}"
        row = ans_df[ans_df["question_id"].str.lower() == qid]
        if not row.empty:
            r = row.iloc[0]
            return (
                f"**{r['question_id']} — {r['question']}**\n\n"
                f"- **Answer:** `{r['answer']}`\n"
                f"- **SQL Basis:** `{r['sql_summary']}`"
            )

    # 2. Final recommendation / verdict
    if any(k in q for k in ["recommend", "verdict", "kill", "scale", "decision", "should we", "what to do", "action plan", "cfo"]):
        return (
            "**Headline Verdict: FIX — Do Not Scale As-Is, Do Not Kill.**\n\n"
            "1. **End blanket Free Delivery** immediately (restore ₹25 night fee) — lift decayed from `+36.57%` (W9) to **`−0.03%` (W16, p = 0.994)** while margin burn grew nearly 3×.\n"
            "2. **Keep Bengaluru open** (profitable at ₹25: `+₹75,430` / 8 wks, `42.6 ord/sn`).\n"
            "3. **Nudge Mumbai** (`−₹6,086`, just `₹0.74/order` short of breakeven) via minor fee/MOV tweak.\n"
            "4. **Pilot 4 → 2 hub stores in Gurugram & Hyderabad** (pause if retention drops below **87%**; pausing both gives conservative floor **S2 = +₹69,344 / 8 wks**, swing **`+₹7.01L`** vs S0)."
        )

    # 3. Forecast / Bonus 2
    if any(k in q for k in ["forecast", "predict", "w17", "w18", "w19", "w20", "next month", "next 4", "bonus 2", "mape"]):
        if not b2_fc.empty and not b2_bt.empty:
            tot = int(b2_fc["forecast_orders"].sum())
            best = b2_bt.sort_values("test_MAPE_pct").iloc[0]
            lines = [
                "**4-Week Night Demand Forecast (W17–W20: 23 Nov – 20 Dec 2026)**",
                f"- **Selected Model:** `{best['model']}` (Backtest MAE: `{best['test_MAE_ord_per_day']}`, MAPE: **`{best['test_MAPE_pct']}%`**)",
                f"- **Total Projected Orders:** **`{tot:,}`** (fixed cost across 16 stores: `₹10,30,400`)",
                "",
            ]
            for _, r in b2_fc.iterrows():
                lines.append(
                    f"- **W{int(r['week_num'])}** ({str(r['week_start'])[:10]} to {str(r['week_end'])[:10]}): "
                    f"**`{int(r['forecast_orders']):,}`** orders | 95% PI: `[{int(r['pi_95_low_wk']):,}, {int(r['pi_95_high_wk']):,}]` | OLS trend sens.: `{int(r['ols_trend_orders']):,}`"
                )
            lines.append("\n- **Projected 4-wk Night CM:** S0 blended `−₹3,41,061` | S1 conservative (93.1% vol) `−₹2,14,098` | S1 steady-state (100% vol) `−₹1,53,184`.")
            return "\n".join(lines)

    # 4. Novelty decay / weekly lift (checked before spillover)
    if any(k in q for k in ["novelty", "decay", "fade", "week 16", "w16", "w9", "weekly lift", "week by week"]):
        if not nv_df.empty:
            first = nv_df.iloc[0]
            last = nv_df.iloc[-1]
            lines = [
                "**M4 Novelty Effect — Free Delivery Lift Completely Faded by W16.**",
                f"- **W{int(first['week_num'])}:** `{first['rel_lift_pct']:+.2f}%` lift (`p = {fmt_p(first['p_value'])}`) | CM Δ/user: `{fmt_inr(first['cm_diff_per_user'])}`",
                f"- **W{int(last['week_num'])}:** **`{last['rel_lift_pct']:+.2f}%` lift** (`p = {fmt_p(last['p_value'])}`, N.S.) | CM Δ/user: **`{fmt_inr(last['cm_diff_per_user'])}`** (nearly 3× W9 burn)",
                "- **Linear Decay Slope:** `−4.26 pp/week` (`R² = 0.814`, `p = 0.0022`).",
                "",
                "**All Weeks:** " + " · ".join(
                    f"W{int(r['week_num'])}: `{r['rel_lift_pct']:+.1f}%`" for _, r in nv_df.iterrows()
                ),
            ]
            return "\n".join(lines)

    # 5. Bonus 1 / Day spillover DiD (avoids matching English word "did" without "day")
    if (
        any(k in q for k in ["spillover", "bonus 1", "day order", "more during the day", "difference-in-difference", "cross-subsid"])
        or (re.search(r"\bdid\b", q) and "day" in q)
    ):
        if not b1_df.empty:
            lines = [
                "**Bonus 1 — Do Night Users Order More During the Day? Answer: NO.**",
                "- Naive post-launch day orders: `3.4391` (night buyers) vs `3.4373` (non-night), `p = 0.9602`.",
                "- **DiD (adjusting for W1–W8 baseline):** **`−0.0530`** `[-0.1141, +0.0081]`, `p = 0.0889` (not significant).",
                "- **Randomized causal check (FD vs CTRL day-order Δ):** `+0.0392`, `p = 0.1252` (not significant).",
                "",
                "**By Night Frequency Bucket:**",
            ]
            for _, r in b1_df.iterrows():
                lines.append(
                    f"- `{r['night_bucket']}` (n={int(r['users']):,}): pre `{r['pre_day_avg']:.4f}` → post `{r['post_day_avg']:.4f}` (`Δ {r['day_change_avg']:+.4f}`)"
                )
            return "\n".join(lines)

    # 6. A/B Test / Free Delivery overall
    if any(k in q for k in ["a/b", "experiment", "free delivery", "conversion", "aov", "srm", "balance", "lift", "control"]):
        sc = d["scorecard"]
        lines = [
            "**M4 Free Delivery A/B Experiment (n = 42,000 ITT | SRM p = 0.3389 | Pre-launch A/A p = 0.8257):**",
        ]
        if not sc.empty:
            for _, r in sc.iterrows():
                sig = "✅ Sig" if str(r["significant_5pct"]).lower() == "true" else "⚪ N.S."
                lines.append(
                    f"- **{r['metric']}:** FD `{r['free_delivery']:,.2f}` vs CTRL `{r['control']:,.2f}` | Δ `{r['abs_diff']:+,.2f}` (`{r['rel_lift_pct']:+.2f}%`, `p = {fmt_p(r['p_value'])}`, {sig})"
                )
        lines.append("\n- *Signup-date balance note:* FD signed up `+2.95 days` later (`p = 0.0088`; **not significant** after Bonferroni `α = 0.0071` across 7 checks).")
        return "\n".join(lines)

    # 7. Scenarios S0-S3 / breakeven
    if any(k in q for k in ["scenario", "s0", "s1", "s2", "s3", "turnaround", "breakeven", "break-even", "break even", "hub", "pause"]):
        s1_tot = sc_df["s1_all_ctrl_fee25_cm"].sum() if not sc_df.empty else -368029
        s0_tot = sc_df["s0_actual_cm"].sum() if not sc_df.empty else -631513
        s2_row = sc_df[sc_df["city"].isin(["Bengaluru", "Mumbai"])]["s1_all_ctrl_fee25_cm"].sum() if not sc_df.empty else 69344
        return (
            "**Breakeven & 8-Week Turnaround Scenarios (56 Nights):**\n"
            "- **Breakeven orders/store-night:** `37.1` at ₹25 fee | `47.2` blended | `61.7` at ₹0 Free Delivery.\n"
            f"- **S0 (Status Quo, 16 stores, 50% FD):** `{fmt_inr(s0_tot, 0)}` (`−₹41.0L/yr`)\n"
            f"- **S1 (₹25 Fee Everywhere, 16 stores, 0.6501 rate):** `{fmt_inr(s1_tot, 0)}` (`+{fmt_lakhs(s1_tot - s0_tot)}` vs S0)\n"
            f"- **S2 (₹25 Fee + Pause HYD & GUR, 8 stores):** **`{fmt_inr(s2_row, 0)}`** (`+{fmt_lakhs(s2_row - s0_tot)}` swing — profitable floor)\n"
            "- **S3 (₹25 Fee + HYD/GUR 4→2 Hubs, 12 stores):** **`+₹1,47,171`** upper bound (needs `≥84.6%` HYD / `≥89.2%` GUR retention; `≥86.9%` combined)."
        )

    # 8. Store drill-down
    if any(k in q for k in ["store", "worst store", "best store", "shyd", "sblr", "smum", "sgur"]):
        if not sp_df.empty:
            sp_s = sp_df.sort_values("total_store_night_cm")
            worst = sp_s.head(3)
            best = sp_s.tail(3).iloc[::-1]
            lines = ["**Bottom 3 Night Stores (8-Wk Total CM):**"]
            for _, r in worst.iterrows():
                lines.append(f"- `{r['store_id']}` ({r['city']}): `{int(r['night_orders']):,}` ord (`{r['avg_orders_per_night']:.1f}/night`) | CM **`{fmt_inr(r['total_store_night_cm'], 0)}`** (`{fmt_inr(r['cm_per_night_order'])}/ord`)")
            lines.append("\n**Top 3 Night Stores (8-Wk Total CM):**")
            for _, r in best.iterrows():
                lines.append(f"- `{r['store_id']}` ({r['city']}): `{int(r['night_orders']):,}` ord (`{r['avg_orders_per_night']:.1f}/night`) | CM **`{fmt_inr(r['total_store_night_cm'], 0)}`** (`{fmt_inr(r['cm_per_night_order'])}/ord`)")
            return "\n".join(lines)

    # 9. City comparison
    matched_cities = [c for c in ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"] if c.lower() in q]
    if matched_cities or "city" in q or "cities" in q:
        targets = matched_cities if matched_cities else ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]
        lines = ["**City Night Owl Summary (Post-Launch W9–W16, 4 stores/city):**"]
        for c in targets:
            row = cn_df[cn_df["city"] == c]
            srow = sc_df[sc_df["city"] == c]
            if not row.empty:
                r = row.iloc[0]
                s1_txt = f" | S1 @ ₹25 fee: **`{fmt_inr(srow.iloc[0]['s1_all_ctrl_fee25_cm'], 0)}`**" if not srow.empty else ""
                lines.append(
                    f"- **{c}:** `{int(r['night_orders']):,}` night ord (`{r['orders_per_store_night']:.2f}/sn`) | AOV `₹{r['aov_gmv']:.2f}` | "
                    f"Actual CM **`{fmt_inr(r['cm_per_order'])}/ord`** (`{fmt_inr(r['total_night_cm'], 0)}`){s1_txt} | Refund `{r['refund_rate_pct']:.2f}%`"
                )
        return "\n".join(lines)

    # 10. Hour bands
    if any(k in q for k in ["hour", "band", "late evening", "22-24", "06-22", "04-06", "rider"]):
        if not hb_df.empty:
            lines = ["**M2 Unit Economics by Hour Band (Post-Launch W9–W16):**"]
            for _, r in hb_df.iterrows():
                lines.append(
                    f"- **{r['hour_band']}:** `{int(r['orders']):,}` ord (`{r['order_share_pct']:.1f}%`) | AOV `₹{r['avg_gmv']:.1f}` | Rider `₹{r['avg_rider_cost']:.0f}` | "
                    f"Store `₹{r['avg_night_store_cost']:.1f}` | CM/ord **`{fmt_inr(r['cm_per_order'])}`** | Total `{fmt_inr(r['total_cm'], 0)}`"
                )
            lines.append("\n*(Note: `04-06 Early Morning` had 0 delivered orders.)*")
            return "\n".join(lines)

    # 11. Refunds / SLA
    if any(k in q for k in ["refund", "sla", "late", "on-time", "on time", "delivery time"]):
        return (
            "**Operations, SLA & Refund Diagnostic (Post-Launch W9–W16):**\n"
            "- **On-Time %:** Night **`80.31%`** vs Day **`66.58%`** — **misleadingly better** because Night has a looser **15-min SLA** vs Day's **10-min SLA** (actual avg delivery: `12.51 min` vs `9.12 min`).\n"
            "- **Refund GMV %:** Night **`2.72%`** vs Day **`1.81%`** (`1.5×` higher).\n"
            "- **Late vs On-Time Refunds (Night):** On-time `4.68%` order refund rate vs Late `4.40%` — proving **refunds are NOT driven by delivery lateness** (likely packing/picking/fresh-item QA; reason codes missing in source data)."
        )

    # 12. Data cleaning / traps
    if any(k in q for k in ["clean", "duplicate", "utc", "ist", "test order", "trap", "dq", "audit", "raw"]):
        return (
            "**M1 Data Quality & Planted Traps Resolved (`sql/01_clean_m1.sql`):**\n"
            "- Raw orders: **`340,249`** → Deduped non-test: **`335,647`** → Clean delivered: **`316,981`** (plus `10,005` refunds, `8,661` cancelled).\n"
            "- **Duplicates removed (Q10):** **`3,702`** rows (`1,133` exact full-row + `2,569` cross-system variants missed by naive `drop_duplicates()`).\n"
            "- **UTC→IST fixed (Q11):** **`102,224`** `legacy_pos` rows with trailing `'Z'` UTC timestamps.\n"
            "- **City variants standardized:** **`102,359`** rows (13 raw spellings → 4 canonical cities).\n"
            "- **Refund attribution:** Parent-order linkage via `base_order_id` prevented **`4,303`** night/day flips.\n"
            "- **Test orders excluded:** **`900`** unique (`917` raw pre-dedup)."
        )

    # 13. Repeat rate
    if any(k in q for k in ["repeat", "retention", "sticky", "loyal", "buyer"]):
        return (
            "**Night Repeat Rate (Q8):** **`85.72%`** (`7,687 / 8,968` night buyers placed `≥2` night orders in W9–W16).\n"
            "- Total unique night buyers: `8,968` (`1,281` ordered once, `5,716` ordered 2–4×, `1,971` ordered 5+×)."
        )

    total_ord = int(d["wc"]["orders"].sum())
    return (
        f"I didn't match a specific topic for *\"{query.strip()}\"*. I answer strictly from the verified **Zippto Night Owl dataset ({total_ord:,} clean delivered orders)**.\n\n"
        "Try asking about:\n"
        "- Official questions: **`Q1`–`Q12`** (e.g., *What is Q6?*, *What is Q11?*)\n"
        "- Cities or stores: *Compare Mumbai vs Hyderabad*, *Worst stores*\n"
        "- Economics & scenarios: *Hour band margins*, *Turnaround scenarios S0–S3*, *Breakeven*\n"
        "- Experiment & Bonus: *A/B test results*, *Novelty decay W9–W16*, *Day spillover DiD*, *Forecast W17–W20*\n"
        "- Ops & DQ: *Why are night refunds higher?*, *Data cleaning traps*"
    )


# ------------------------------------------------------------------
# LOAD DATA
# ------------------------------------------------------------------
data = load_data()
wc = data["wc"]
sn = data["sn"]
hourly_all = data["hourly"]
sla_all = data["sla"]
exp_city_all = data["exp_city"]
exp_wk_all = data["exp_wk"]

# ------------------------------------------------------------------
# SIDEBAR FILTERS
# ------------------------------------------------------------------
st.sidebar.title("🦉 Night Owl Controls")
st.sidebar.caption("Cloud-ready aggregated CSVs · Zero PII")

all_cities = sorted(wc["city"].unique().tolist())
sel_cities = st.sidebar.multiselect("Cities", options=all_cities, default=all_cities)
if not sel_cities:
    st.warning("Please select at least one city in the sidebar.")
    st.stop()

period_mode = st.sidebar.radio(
    "Period (KPIs & Economics)",
    options=["Since Launch (W9–W16)", "All 16 Weeks (W1–W16)", "Custom Weeks"],
    index=0,
)
if period_mode == "Since Launch (W9–W16)":
    wk_range = (9, 16)
elif period_mode == "All 16 Weeks (W1–W16)":
    wk_range = (1, 16)
else:
    wk_range = st.sidebar.slider("Week Range", min_value=1, max_value=16, value=(9, 16))

all_bands = sorted(wc["hour_band"].unique().tolist())
sel_bands = st.sidebar.multiselect("Hour Bands (Tabs 1–2)", options=all_bands, default=all_bands)
if not sel_bands:
    st.warning("Please select at least one hour band in the sidebar.")
    st.stop()

exp_focus = st.sidebar.radio(
    "Experiment Group Highlight (Tab 4)",
    options=["Both Arms (FD vs CTRL)", "Free Delivery Only", "Control Only"],
    index=0,
)

st.sidebar.divider()
st.sidebar.markdown(
    "**Definitions**\n"
    "- **Night:** 00:00–03:59 IST\n"
    "- **Launch:** 28 Sep 2026 (W9)\n"
    "- **Fixed Cost:** ₹2,300 / store / night\n"
    "- **Refunds:** Parent-order attributed\n\n"
    "**Links**\n"
    "- [GitHub Repo & PDFs](https://github.com/shivom51/zippto-night-owl-analysis)"
)

# Filtered slices
wc_f = wc[
    (wc["city"].isin(sel_cities))
    & (wc["week_num"].between(wk_range[0], wk_range[1]))
    & (wc["hour_band"].isin(sel_bands))
]
wc_city_band_all_wk = wc[(wc["city"].isin(sel_cities)) & (wc["hour_band"].isin(sel_bands))]
sn_f = sn[(sn["city"].isin(sel_cities)) & (sn["week_num"].between(wk_range[0], wk_range[1]))]
hourly_f = hourly_all[hourly_all["city"].isin(sel_cities)]
sla_f = sla_all[sla_all["city"].isin(sel_cities)]
exp_c_f = exp_city_all[exp_city_all["city"].isin(sel_cities)]
exp_w_f = exp_wk_all[exp_wk_all["city"].isin(sel_cities)]

# Core KPI computations
total_ord = int(wc_f["orders"].sum())
n_df = wc_f[wc_f["is_night"]]
d_df = wc_f[~wc_f["is_night"]]
n_ord = int(n_df["orders"].sum())
d_ord = int(d_df["orders"].sum())
night_share = (100.0 * n_ord / total_ord) if total_ord > 0 else 0.0
net_gmv = float(wc_f["net_gmv"].sum())
n_fixed = float(sn_f["fixed_night_store_cost"].sum()) if "00-04 Night" in sel_bands else 0.0

n_net_rev = float(n_df["net_revenue"].sum())
n_rider = float(n_df["rider_cost"].sum())
n_pack = float(n_df["packaging_cost"].sum())
n_cm_tot = n_net_rev - n_rider - n_pack - n_fixed
n_cm_ord = (n_cm_tot / n_ord) if n_ord > 0 else 0.0

d_net_rev = float(d_df["net_revenue"].sum())
d_rider = float(d_df["rider_cost"].sum())
d_pack = float(d_df["packaging_cost"].sum())
d_cm_tot = d_net_rev - d_rider - d_pack
d_cm_ord = (d_cm_tot / d_ord) if d_ord > 0 else 0.0

n_ontime = (100.0 * n_df["on_time_orders"].sum() / n_ord) if n_ord > 0 else 0.0
d_ontime = (100.0 * d_df["on_time_orders"].sum() / d_ord) if d_ord > 0 else 0.0
n_ref_gmv = (100.0 * n_df["refund_gmv"].sum() / n_df["gross_gmv"].sum()) if n_df["gross_gmv"].sum() > 0 else 0.0
d_ref_gmv = (100.0 * d_df["refund_gmv"].sum() / d_df["gross_gmv"].sum()) if d_df["gross_gmv"].sum() > 0 else 0.0
n_aov = (n_df["gross_gmv"].sum() / n_ord) if n_ord > 0 else 0.0
d_aov = (d_df["gross_gmv"].sum() / d_ord) if d_ord > 0 else 0.0

# ------------------------------------------------------------------
# HEADER & EXECUTIVE VERDICT
# ------------------------------------------------------------------
st.title("Zippto Night Owl — Performance & Turnaround Dashboard")
st.info(
    "**Recommendation: FIX (Do Not Scale As-Is, Do Not Kill)** — Night Owl drives purely incremental demand "
    "(+21.1% weekly order jump at launch, 85.72% repeat rate), but lost **₹6.32L** over 8 weeks (**−₹21.52/order**). "
    "Free delivery lift faded to **−0.03% by Week 16** (p = 0.994). Ending it and right-sizing Gurugram & Hyderabad flips Night Owl profitable."
)

tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
    "1. Executive Overview",
    "2. Unit Economics & Simulator",
    "3. Operations & Refunds",
    "4. A/B Test & Novelty Decay",
    "5. Bonus: Spillover & Forecast",
    "6. Ask the Data, Q1–Q12 & DQ",
])

# ==================================================================
# TAB 1: EXECUTIVE OVERVIEW
# ==================================================================
with tab1:
    is_full_launch = (
        (len(sel_cities) == len(all_cities))
        and (wk_range == (9, 16))
        and ("00-04 Night" in sel_bands)
    )
    c1, c2, c3, c4, c5, c6 = st.columns(6)
    c1.metric("Delivered Orders", f"{total_ord:,}", f"W{wk_range[0]}–W{wk_range[1]}", delta_color="off", delta_arrow="off")
    c2.metric("Net GMV", f"₹{net_gmv / 1e7:.2f} Cr", f"{len(sel_cities)} cities", delta_color="off", delta_arrow="off")
    c3.metric("Night Share", f"{night_share:.2f}%", f"{n_ord:,} night ord.", delta_color="off", delta_arrow="off")
    c4.metric(
        "Repeat Rate",
        "85.72%" if is_full_launch else "85.72%*",
        "7,687 / 8,968 (2+)" if is_full_launch else "All-city W9–W16 (Q8)",
        delta_color="off", delta_arrow="off",
        help="Q8 overall post-launch repeat rate: 7,687 of 8,968 unique night buyers placed 2+ night orders (W9–W16, all 4 cities).",
    )
    c5.metric(
        "Night CM / Ord",
        fmt_inr(n_cm_ord) if n_ord else "N/A",
        f"Total: {fmt_lakhs(n_cm_tot)}" if n_ord else "No night orders",
        delta_color="off", delta_arrow="off",
    )
    c6.metric(
        "Day CM / Ord",
        fmt_inr(d_cm_ord) if d_ord else "N/A",
        f"Total: {fmt_lakhs(d_cm_tot)}" if d_ord else "No day orders",
        delta_color="off", delta_arrow="off",
    )

    st.caption(
        f"Filtered view — Night AOV: **{fmt_inr(n_aov) if n_ord else 'N/A'}** vs Day: **{fmt_inr(d_aov) if d_ord else 'N/A'}** | "
        f"On-Time: Night **{n_ontime:.2f}%** (15m SLA) vs Day **{d_ontime:.2f}%** (10m SLA) | "
        f"Refund GMV %: Night **{n_ref_gmv:.2f}%** vs Day **{d_ref_gmv:.2f}%**"
    )

    col_left, col_right = st.columns([1.45, 1])
    with col_left:
        wk_agg = (
            wc_city_band_all_wk.groupby(["week_num", "is_night"], as_index=False)["orders"]
            .sum()
            .pivot(index="week_num", columns="is_night", values="orders")
            .fillna(0)
        )
        day_s = wk_agg[False] if False in wk_agg.columns else pd.Series(0, index=wk_agg.index)
        night_s = wk_agg[True] if True in wk_agg.columns else pd.Series(0, index=wk_agg.index)

        fig, ax = plt.subplots(figsize=(8.2, 4.1))
        ax.bar(wk_agg.index, day_s, color=LIGHT_BLUE, width=0.72, label="Day (04–24 IST)")
        ax.bar(wk_agg.index, night_s, bottom=day_s, color=NAVY, width=0.72, label="Night (00–04 IST)")
        ax.axvline(8.5, color=CORAL, linestyle="--", linewidth=1.8, label="Launch (W9)")
        ax.set_title("Weekly Delivered Orders (W1–W16, Filtered Cities & Bands)")
        ax.set_xlabel("Week Number")
        ax.set_ylabel("Delivered Orders")
        ax.set_xticks(range(1, 17))
        ax.yaxis.set_major_formatter(mticker.StrMethodFormatter("{x:,.0f}"))
        ax.legend(loc="lower right", fontsize=8.3)
        plt.tight_layout()
        st.pyplot(fig)
        plt.close(fig)

    with col_right:
        city_gmv = (
            wc_f.groupby("city", as_index=False)
            .agg(
                delivered_orders=("orders", "sum"),
                gross_gmv=("gross_gmv", "sum"),
                refunded_gmv=("refund_gmv", "sum"),
                net_gmv=("net_gmv", "sum"),
            )
            .sort_values("net_gmv", ascending=True)
        )
        fig, ax = plt.subplots(figsize=(5.6, 4.1))
        bars = ax.barh(city_gmv["city"], city_gmv["net_gmv"] / 1e7, color=TEAL, height=0.55)
        for b, v in zip(bars, city_gmv["net_gmv"] / 1e7):
            ax.text(
                b.get_width() + 0.03,
                b.get_y() + b.get_height() / 2,
                f"₹{v:.2f} Cr",
                va="center",
                fontsize=8.5,
                fontweight="bold",
            )
        ax.set_title(f"Net GMV by City (W{wk_range[0]}–W{wk_range[1]})")
        ax.set_xlabel("Net GMV (₹ Crores)")
        ax.set_xlim(0, max(0.3, (city_gmv["net_gmv"].max() / 1e7) * 1.28))
        plt.tight_layout()
        st.pyplot(fig)
        plt.close(fig)

    city_tbl = city_gmv.sort_values("net_gmv", ascending=False).copy()
    city_tbl["Rank"] = range(1, len(city_tbl) + 1)
    city_tbl["Gross GMV (₹)"] = city_tbl["gross_gmv"].map(lambda x: f"₹{x:,.2f}")
    city_tbl["Refunded GMV (₹)"] = city_tbl["refunded_gmv"].map(lambda x: f"₹{x:,.2f}")
    city_tbl["Net GMV (₹)"] = city_tbl["net_gmv"].map(lambda x: f"₹{x:,.2f}")
    st.dataframe(
        city_tbl[["Rank", "city", "delivered_orders", "Gross GMV (₹)", "Refunded GMV (₹)", "Net GMV (₹)"]].rename(
            columns={"city": "City", "delivered_orders": "Delivered Orders"}
        ),
        hide_index=True,
    )

# ==================================================================
# TAB 2: UNIT ECONOMICS, HOUR BANDS & SCENARIO SIMULATOR
# ==================================================================
with tab2:
    st.subheader("Unit Economics by Hour Band (Rider Tiers: ₹58 / ₹42 / ₹34)")
    hb_live = (
        wc_f.groupby("hour_band", as_index=False)
        .agg(
            orders=("orders", "sum"),
            gross_gmv=("gross_gmv", "sum"),
            discount=("discount", "sum"),
            delivery_fee=("delivery_fee", "sum"),
            net_rev=("net_revenue", "sum"),
            rider=("rider_cost", "sum"),
            pack=("packaging_cost", "sum"),
            on_time=("on_time_orders", "sum"),
            refund_gmv=("refund_gmv", "sum"),
        )
        .sort_values("hour_band")
    )
    hb_live["store_cost"] = np.where(hb_live["hour_band"] == "00-04 Night", n_fixed, 0.0)
    hb_live["total_cm"] = hb_live["net_rev"] - hb_live["rider"] - hb_live["pack"] - hb_live["store_cost"]
    hb_live["AOV (₹)"] = (hb_live["gross_gmv"] / hb_live["orders"]).round(2)
    hb_live["Net Rev/Ord (₹)"] = (hb_live["net_rev"] / hb_live["orders"]).round(2)
    hb_live["Rider/Ord (₹)"] = (hb_live["rider"] / hb_live["orders"]).round(2)
    hb_live["Store/Ord (₹)"] = (hb_live["store_cost"] / hb_live["orders"]).round(2)
    hb_live["CM / Order (₹)"] = (hb_live["total_cm"] / hb_live["orders"]).round(2)
    hb_live["Total CM (₹)"] = hb_live["total_cm"].round(0)
    hb_live["On-Time %"] = (100.0 * hb_live["on_time"] / hb_live["orders"]).round(2)
    hb_live["Refund %"] = (100.0 * hb_live["refund_gmv"] / hb_live["gross_gmv"]).round(2)
    st.dataframe(
        hb_live[["hour_band", "orders", "AOV (₹)", "Net Rev/Ord (₹)", "Rider/Ord (₹)", "Store/Ord (₹)", "CM / Order (₹)", "Total CM (₹)", "On-Time %", "Refund %"]].rename(
            columns={"hour_band": "Hour Band", "orders": "Orders"}
        ),
        hide_index=True,
    )

    if n_ord == 0:
        st.info("Select `00-04 Night` and include W9+ in the sidebar to see Night vs Day waterfall and City Breakeven charts.")
    else:
        col1, col2 = st.columns(2)
        with col1:
            if d_ord > 0:
                labels = ["Net Revenue", "Rider Cost", "Packaging", "Night Store\n(Fixed)", "CM / Order"]
                n_vals = [n_net_rev / n_ord, -n_rider / n_ord, -n_pack / n_ord, -n_fixed / n_ord, n_cm_ord]
                d_vals = [d_net_rev / d_ord, -d_rider / d_ord, -d_pack / d_ord, 0.0, d_cm_ord]
                x = np.arange(len(labels))
                w = 0.36
                fig, ax = plt.subplots(figsize=(6.8, 4.2))
                b1 = ax.bar(x - w / 2, n_vals, w, color=[TEAL, CORAL, CORAL, CORAL, CORAL], label="Night (00–04)")
                b2 = ax.bar(x + w / 2, d_vals, w, color=[LIGHT_BLUE, "#E89A97", "#E89A97", "#CCCCCC", GREEN], label="Day (selected)")
                ax.axhline(0, color="#333333", linewidth=1)
                for bars in (b1, b2):
                    for bar in bars:
                        val = bar.get_height()
                        ax.text(
                            bar.get_x() + bar.get_width() / 2,
                            val + (2.5 if val >= 0 else -2.5),
                            f"₹{val:.1f}",
                            ha="center",
                            va="bottom" if val >= 0 else "top",
                            fontsize=7.6,
                            fontweight="bold",
                        )
                ax.set_xticks(x)
                ax.set_xticklabels(labels)
                ax.set_ylabel("INR / Delivered Order")
                ax.set_ylim(min(-95, min(n_vals) - 22), max(165, max(d_vals) + 25))
                ax.set_title("Per-Order Unit Economics: Night vs Day")
                ax.legend(fontsize=8.3)
                plt.tight_layout()
                st.pyplot(fig)
                plt.close(fig)
            else:
                st.info("Add a Day hour band to compare Night vs Day side-by-side.")

        with col2:
            ord_c = n_df.groupby("city", as_index=False).agg(
                night_orders=("orders", "sum"),
                net_rev=("net_revenue", "sum"),
                rider=("rider_cost", "sum"),
                pack=("packaging_cost", "sum"),
            )
            sn_c = sn_f.groupby("city", as_index=False).agg(
                store_nights=("store_id", "count"),
                fixed_cost=("fixed_night_store_cost", "sum"),
            )
            ce = ord_c.merge(sn_c, on="city", how="inner")
            ce["ord_per_sn"] = ce["night_orders"] / ce["store_nights"]
            ce["total_cm"] = ce["net_rev"] - ce["rider"] - ce["pack"] - ce["fixed_cost"]
            ce["cm_per_order"] = ce["total_cm"] / ce["night_orders"]
            ce = ce.sort_values("ord_per_sn", ascending=True)

            fig, ax = plt.subplots(figsize=(6.8, 4.2))
            c_colors = [CORAL if v < 37.1 else (AMBER if v < 47.2 else GREEN) for v in ce["ord_per_sn"]]
            bars = ax.barh(ce["city"], ce["ord_per_sn"], color=c_colors, height=0.52)
            ax.axvline(37.10, color=GREEN, linestyle="--", linewidth=1.6, label="BE @ ₹25 fee (37.1)")
            ax.axvline(47.22, color=NAVY, linestyle="-.", linewidth=1.6, label="BE @ Blended (47.2)")
            ax.axvline(61.73, color=CORAL, linestyle=":", linewidth=1.6, label="BE @ ₹0 Free Del (61.7)")
            for bar, (_, r) in zip(bars, ce.iterrows()):
                ax.text(
                    bar.get_width() + 0.8,
                    bar.get_y() + bar.get_height() / 2,
                    f"{r['ord_per_sn']:.1f} ({fmt_inr(r['cm_per_order'])})",
                    va="center",
                    fontsize=8.3,
                    fontweight="bold",
                    bbox=dict(boxstyle="round,pad=0.18", facecolor="white", edgecolor="none", alpha=0.85),
                )
            ax.set_xlim(0, 76)
            ax.set_xlabel("Orders / Store-Night")
            ax.set_title("City Density vs Profitability Breakeven")
            ax.legend(loc="lower right", fontsize=7.9)
            plt.tight_layout()
            st.pyplot(fig)
            plt.close(fig)

        st.subheader("Store-Level Night Performance (Drill-Down)")
        st_tbl = (
            sn_f.groupby(["store_id", "city"], as_index=False)
            .agg(
                store_nights=("night_date", "count"),
                night_orders=("delivered_orders", "sum"),
                total_cm=("store_night_cm", "sum"),
            )
            .sort_values("total_cm", ascending=True)
        )
        st_tbl["Avg Ord / Night"] = (st_tbl["night_orders"] / st_tbl["store_nights"]).round(2)
        st_tbl["CM / Order (₹)"] = (st_tbl["total_cm"] / st_tbl["night_orders"].replace(0, np.nan)).round(2)
        st_tbl["Total Night CM (₹)"] = st_tbl["total_cm"].round(2)
        st.dataframe(
            st_tbl[["store_id", "city", "store_nights", "night_orders", "Avg Ord / Night", "CM / Order (₹)", "Total Night CM (₹)"]].rename(
                columns={"store_id": "Store", "city": "City", "store_nights": "Store-Nights", "night_orders": "Night Orders"}
            ),
            hide_index=True,
        )

    # Interactive Turnaround Scenario Simulator
    st.divider()
    st.subheader("Interactive 8-Week Profit Turnaround Simulator (56 Nights)")
    sc_df = data["scenarios"]
    if not sc_df.empty:
        sim_c1, sim_c2, sim_c3, sim_c4 = st.columns(4)
        demand_basis = sim_c1.selectbox(
            "Demand Basis",
            ["Conservative (8-wk CTRL rate)", "W16 Steady-State (100% vol)"],
            index=0,
        )
        fee_delta = sim_c2.slider("Fee Adjustment vs ₹25 (₹)", min_value=-25, max_value=15, value=0, step=5)
        hyd_gur_stores = sim_c3.selectbox("HYD & GUR Stores / City", [4, 2, 0], index=1)
        hub_retention = sim_c4.slider(
            "HYD/GUR Demand Retained (%)",
            min_value=50,
            max_value=100,
            value=100 if hyd_gur_stores == 4 else (90 if hyd_gur_stores == 2 else 50),
            step=1,
            disabled=(hyd_gur_stores == 0),
        )

        sim_rows = []
        for _, r in sc_df.iterrows():
            city = r["city"]
            base_ord = r["est_all_ctrl_orders"] if "Conservative" in demand_basis else r["actual_orders"]
            if city in ("Bengaluru", "Mumbai"):
                stores = 4
                ord_sim = base_ord
            else:
                stores = hyd_gur_stores
                ord_sim = 0.0 if stores == 0 else base_ord * (hub_retention / 100.0)
            var_cm = r["ctrl_var_cm_per_ord"] + fee_delta
            fixed = stores * 56 * 2300
            cm_sim = ord_sim * var_cm - fixed
            sim_rows.append({
                "City": city,
                "Stores": stores,
                "Est. Orders": int(round(ord_sim)),
                "Var CM/Ord (₹)": round(var_cm, 2),
                "Fixed Cost (₹)": fixed,
                "Sim. 8-Wk CM (₹)": round(cm_sim, 0),
                "S0 Actual CM (₹)": round(r["s0_actual_cm"], 0),
            })
        sim_df = pd.DataFrame(sim_rows)
        sim_tot = sim_df["Sim. 8-Wk CM (₹)"].sum()
        s0_tot = sim_df["S0 Actual CM (₹)"].sum()
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Simulated 8-Wk Night CM", fmt_inr(sim_tot, 0), f"{fmt_lakhs(sim_tot - s0_tot)} vs S0", delta_color="off", delta_arrow="off")
        m2.metric("Annualized Run-Rate", f"{fmt_lakhs(sim_tot * 52 / 8)}/yr", "vs −₹41.0L/yr S0", delta_color="off", delta_arrow="off")
        m3.metric("Active Night Stores", int(sim_df["Stores"].sum()), f"Fixed: {fmt_lakhs(sim_df['Fixed Cost (₹)'].sum())}", delta_color="off", delta_arrow="off")
        m4.metric("Est. Night Orders", f"{int(sim_df['Est. Orders'].sum()):,}", "56 nights", delta_color="off", delta_arrow="off")
        st.dataframe(sim_df, hide_index=True)

        st.caption(
            "Baseline Reference — **S0:** −₹6,31,513 (16 stores, 50% FD) · **S1:** −₹3,68,029 (16 stores, ₹25 fee) · "
            "**S2:** +₹69,344 (pause HYD & GUR) · **S3:** +₹1,47,171 upper bound (100% hub retention; needs ≥84.6% HYD / ≥89.2% GUR)."
        )

# ==================================================================
# TAB 3: OPERATIONS & REFUNDS
# ==================================================================
with tab3:
    st.caption("Post-launch operational profile (W9–W16, filtered by selected cities).")
    h_agg = (
        hourly_f.groupby(["order_hour_ist", "is_night"], as_index=False)
        .agg(
            orders=("orders", "sum"),
            gross_gmv=("gross_gmv", "sum"),
            refund_gmv=("refund_gmv", "sum"),
            on_time_orders=("on_time_orders", "sum"),
            deliv_min_sum=("deliv_min_sum", "sum"),
        )
        .sort_values("order_hour_ist")
    )
    h_agg["refund_pct"] = 100.0 * h_agg["refund_gmv"] / h_agg["gross_gmv"]
    h_agg["on_time_pct"] = 100.0 * h_agg["on_time_orders"] / h_agg["orders"]
    h_agg["avg_min"] = h_agg["deliv_min_sum"] / h_agg["orders"]

    col1, col2 = st.columns([1.4, 1])
    with col1:
        fig, ax1 = plt.subplots(figsize=(8.0, 4.1))
        bar_cols = [NAVY if n else LIGHT_BLUE for n in h_agg["is_night"]]
        ax1.bar(h_agg["order_hour_ist"], h_agg["orders"], color=bar_cols, alpha=0.9, label="Orders")
        ax1.set_xticks(range(24))
        ax1.set_xlabel("Hour of Day (IST)")
        ax1.set_ylabel("Delivered Orders", color=NAVY)
        ax1.yaxis.set_major_formatter(mticker.StrMethodFormatter("{x:,.0f}"))
        ax2 = ax1.twinx()
        ax2.plot(h_agg["order_hour_ist"], h_agg["refund_pct"], color=CORAL, marker="o", linewidth=1.8, markersize=4, label="Refund Rate (%)")
        ax2.set_ylabel("Refund Rate (% GMV)", color=CORAL)
        ax2.set_ylim(0, max(3.9, h_agg["refund_pct"].max() * 1.25))
        ax2.grid(False)
        ax1.axvspan(-0.5, 3.5, color=NAVY, alpha=0.07)
        ax1.set_title("Hourly Demand & Refund Rate (IST, Since Launch)")
        l1, lb1 = ax1.get_legend_handles_labels()
        l2, lb2 = ax2.get_legend_handles_labels()
        ax1.legend(l1 + l2, lb1 + lb2, loc="upper right", fontsize=8.3)
        plt.tight_layout()
        st.pyplot(fig)
        plt.close(fig)

    with col2:
        sla_seg = (
            sla_f.groupby(["is_night", "is_on_time"], as_index=False)
            .agg(
                orders=("orders", "sum"),
                gross_gmv=("gross_gmv", "sum"),
                refund_gmv=("refund_gmv", "sum"),
                refund_orders=("refund_orders", "sum"),
            )
        )
        sla_seg["Label"] = sla_seg.apply(
            lambda r: f"{'Night' if r['is_night'] else 'Day'}\n{'On-Time' if r['is_on_time'] else 'Late'}", axis=1
        )
        sla_seg["Refund Order %"] = 100.0 * sla_seg["refund_orders"] / sla_seg["orders"]
        sla_seg["Refund GMV %"] = 100.0 * sla_seg["refund_gmv"] / sla_seg["gross_gmv"]

        fig, ax = plt.subplots(figsize=(5.5, 4.1))
        x = np.arange(len(sla_seg))
        ax.bar(x - 0.18, sla_seg["Refund Order %"], 0.36, color=CORAL, label="Refund Order %")
        ax.bar(x + 0.18, sla_seg["Refund GMV %"], 0.36, color=AMBER, label="Refund GMV %")
        for i, (_, r) in enumerate(sla_seg.iterrows()):
            ax.text(i - 0.18, r["Refund Order %"] + 0.1, f"{r['Refund Order %']:.2f}%", ha="center", fontsize=7.5, fontweight="bold")
            ax.text(i + 0.18, r["Refund GMV %"] + 0.1, f"{r['Refund GMV %']:.2f}%", ha="center", fontsize=7.5, fontweight="bold")
        ax.set_xticks(x)
        ax.set_xticklabels(sla_seg["Label"])
        ax.set_ylim(0, max(5.8, sla_seg["Refund Order %"].max() * 1.3))
        ax.set_ylabel("Refund %")
        ax.set_title("Refunds: On-Time vs Late Orders")
        ax.legend(fontsize=8.1)
        plt.tight_layout()
        st.pyplot(fig)
        plt.close(fig)

    sla_summary = (
        sla_f.groupby(["is_night", "promised_minutes"], as_index=False)
        .agg(
            orders=("orders", "sum"),
            deliv_min_sum=("deliv_min_sum", "sum"),
            gross_gmv=("gross_gmv", "sum"),
            refund_gmv=("refund_gmv", "sum"),
            refund_orders=("refund_orders", "sum"),
        )
    )
    sla_on = sla_f[sla_f["is_on_time"]].groupby("is_night")["orders"].sum()
    sla_summary["Segment"] = sla_summary["is_night"].map({True: "Night (00–04 IST)", False: "Day (04–24 IST)"})
    sla_summary["Avg Delivered (min)"] = (sla_summary["deliv_min_sum"] / sla_summary["orders"]).round(2)
    sla_summary["On-Time %"] = sla_summary.apply(lambda r: round(100.0 * sla_on.get(r["is_night"], 0) / r["orders"], 2), axis=1)
    sla_summary["Refund GMV %"] = (100.0 * sla_summary["refund_gmv"] / sla_summary["gross_gmv"]).round(2)
    sla_summary["Refund Order %"] = (100.0 * sla_summary["refund_orders"] / sla_summary["orders"]).round(2)
    st.dataframe(
        sla_summary[["Segment", "promised_minutes", "orders", "Avg Delivered (min)", "On-Time %", "Refund GMV %", "Refund Order %"]].rename(
            columns={"promised_minutes": "Promised SLA (min)", "orders": "Delivered Orders"}
        ),
        hide_index=True,
    )
    st.warning(
        "**Key Operational Insight:** Night's higher On-Time % (`80.31%` vs `66.58%`) is caused by a looser **15-min SLA** vs Day's **10-min SLA** — "
        "actual deliveries are slower (`12.51` vs `9.12 min`). And Night refund rates are **identical** for on-time and late orders, proving root cause is "
        "picking/packing/quality rather than delivery speed."
    )

# ==================================================================
# TAB 4: A/B TEST & NOVELTY DECAY (M4)
# ==================================================================
with tab4:
    st.caption(
        f"Live City-filtered Intent-to-Treat (ITT) statistics across selected cities ({len(sel_cities)}/4 cities). "
        f"Sidebar highlight: **{exp_focus}**."
    )
    fd_agg = exp_c_f[exp_c_f["exp_key"].str.contains("free")].sum(numeric_only=True)
    ct_agg = exp_c_f[exp_c_f["exp_key"].str.contains("control")].sum(numeric_only=True)

    n_fd, n_ct = int(fd_agg["users"]), int(ct_agg["users"])
    conv_fd, conv_ct, conv_diff, conv_lo, conv_hi, conv_p = two_prop_z(fd_agg["night_buyers"], n_fd, ct_agg["night_buyers"], n_ct)
    ord_fd, ord_ct, ord_diff, ord_lo, ord_hi, ord_p = welch_from_suff(n_fd, fd_agg["sum_n_ord"], fd_agg["sumsq_n_ord"], n_ct, ct_agg["sum_n_ord"], ct_agg["sumsq_n_ord"])
    cm_fd, cm_ct, cm_diff, cm_lo, cm_hi, cm_p = welch_from_suff(n_fd, fd_agg["sum_n_cm_var"], fd_agg["sumsq_n_cm_var"], n_ct, ct_agg["sum_n_cm_var"], ct_agg["sumsq_n_cm_var"])

    _, p_srm = stats.chisquare([n_fd, n_ct]) if (n_fd + n_ct) > 0 else (0.0, 1.0)
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Users (FD / CTRL)", f"{n_fd:,} / {n_ct:,}", f"SRM p = {p_srm:.3f}", delta_color="off", delta_arrow="off")
    k2.metric("Orders / User Lift", f"{(100.0 * ord_diff / ord_ct) if ord_ct else 0:+.2f}%", f"p = {fmt_p(ord_p)}", delta_color="off", delta_arrow="off")
    k3.metric("Buyer Conversion Δ", f"{conv_diff:+.2f} pp", f"p = {fmt_p(conv_p)} (N.S.)" if conv_p >= 0.05 else f"p = {fmt_p(conv_p)}", delta_color="off", delta_arrow="off")
    k4.metric("Var. CM / User Δ", fmt_inr(cm_diff), f"p = {fmt_p(cm_p)}", delta_color="off", delta_arrow="off")

    fig, axes = plt.subplots(1, 3, figsize=(11.2, 3.6))
    a_fd = 1.0 if "Control Only" not in exp_focus else 0.25
    a_ct = 1.0 if "Free Delivery Only" not in exp_focus else 0.25
    panels = [
        ("Night Orders / User (ITT)", [ord_ct, ord_fd], f"Lift: {(100.0 * ord_diff / ord_ct) if ord_ct else 0:+.2f}% (p={fmt_p(ord_p)})", ""),
        ("Buyer Conversion % (ITT)", [conv_ct, conv_fd], f"Δ: {conv_diff:+.2f} pp (p={fmt_p(conv_p)})", "%"),
        ("Variable CM / User (ITT)", [cm_ct, cm_fd], f"Δ: {fmt_inr(cm_diff)} (p={fmt_p(cm_p)})", "₹"),
    ]
    for ax, (title, vals, sub, unit) in zip(axes, panels):
        bars = ax.bar(["Control\n(₹25 fee)", "Free Del.\n(₹0 fee)"], vals, color=[SLATE, TEAL if "CM" not in title else CORAL], width=0.55)
        bars[0].set_alpha(a_ct)
        bars[1].set_alpha(a_fd)
        y_top = max(vals) if max(vals) > 0 else 1.0
        for b, v in zip(bars, vals):
            lbl = f"{v:.2f}%" if unit == "%" else (f"₹{v:.2f}" if unit == "₹" else f"{v:.4f}")
            ax.text(b.get_x() + b.get_width() / 2, v + (y_top * 0.03), lbl, ha="center", fontsize=8.5, fontweight="bold")
        ax.set_ylim(0, y_top * 1.24)
        ax.set_title(f"{title}\n{sub}", fontsize=9.8)
    plt.tight_layout()
    st.pyplot(fig)
    plt.close(fig)

    st.subheader("Novelty Effect Check: Weekly Lift Decay (W9 → W16)")
    wk_rows = []
    for wk_i in sorted(exp_w_f["week_num"].unique()):
        sub_fd = exp_w_f[(exp_w_f["week_num"] == wk_i) & (exp_w_f["exp_key"].str.contains("free"))].sum(numeric_only=True)
        sub_ct = exp_w_f[(exp_w_f["week_num"] == wk_i) & (exp_w_f["exp_key"].str.contains("control"))].sum(numeric_only=True)
        m1, m2, diff, lo, hi, pv = welch_from_suff(int(sub_fd["users"]), sub_fd["sum_n_ord"], sub_fd["sumsq_n_ord"], int(sub_ct["users"]), sub_ct["sum_n_ord"], sub_ct["sumsq_n_ord"])
        _, _, cmd, _, _, cmp = welch_from_suff(int(sub_fd["users"]), sub_fd["sum_n_cm_var"], sub_fd["sumsq_n_cm_var"], int(sub_ct["users"]), sub_ct["sum_n_cm_var"], sub_ct["sumsq_n_cm_var"])
        lift = (100.0 * diff / m2) if m2 > 0 else 0.0
        lo_p = (100.0 * lo / m2) if m2 > 0 else 0.0
        hi_p = (100.0 * hi / m2) if m2 > 0 else 0.0
        wk_rows.append({
            "week_num": int(wk_i), "FD Ord/U": m1, "CTRL Ord/U": m2,
            "Lift %": lift, "lo_p": lo_p, "hi_p": hi_p, "p_val": pv,
            "CM Δ/U (₹)": cmd, "CM p": cmp,
        })
    wk_df = pd.DataFrame(wk_rows)
    lr = stats.linregress(wk_df["week_num"], wk_df["Lift %"])

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 3.8))
    ax1.plot(wk_df["week_num"], wk_df["FD Ord/U"], marker="o", color=TEAL, linewidth=2.1, label="Free Delivery (₹0 fee)", alpha=a_fd)
    ax1.plot(wk_df["week_num"], wk_df["CTRL Ord/U"], marker="s", color=SLATE, linewidth=2.1, label="Control (₹25 fee)", alpha=a_ct)
    ax1.set_title("Weekly Night Orders / Assigned User")
    ax1.set_xlabel("Post-Launch Week")
    ax1.set_xticks(range(9, 17))
    ax1.set_ylim(0, max(wk_df["FD Ord/U"].max(), wk_df["CTRL Ord/U"].max()) * 1.25)
    ax1.legend(fontsize=8.2)

    yerr = np.vstack([wk_df["Lift %"] - wk_df["lo_p"], wk_df["hi_p"] - wk_df["Lift %"]])
    ax2.errorbar(wk_df["week_num"], wk_df["Lift %"], yerr=yerr, fmt="o-", color=NAVY, capsize=4, linewidth=2, label="Weekly Lift % (95% CI)")
    ax2.axhline(0, color=CORAL, linestyle="--", linewidth=1.3)
    ax2.set_title(f"Weekly Relative Lift % (Slope: {lr.slope:+.2f} pp/wk, p={fmt_p(lr.pvalue)})")
    ax2.set_xlabel("Post-Launch Week")
    ax2.set_ylabel("Lift vs Control (%)")
    ax2.set_xticks(range(9, 17))
    ax2.legend(fontsize=8.2)
    plt.tight_layout()
    st.pyplot(fig)
    plt.close(fig)

    wk_disp = wk_df.copy()
    wk_disp["Week"] = wk_disp["week_num"].map(lambda w: f"W{w}")
    wk_disp["95% CI (Lift %)"] = wk_disp.apply(lambda r: f"[{r['lo_p']:+.1f}%, {r['hi_p']:+.1f}%]", axis=1)
    wk_disp["p-value"] = wk_disp["p_val"].map(fmt_p)
    wk_disp["CM p"] = wk_disp["CM p"].map(fmt_p)
    st.dataframe(
        wk_disp[["Week", "FD Ord/U", "CTRL Ord/U", "Lift %", "95% CI (Lift %)", "p-value", "CM Δ/U (₹)", "CM p"]].round(4),
        hide_index=True,
    )

    with st.expander("View Full Official M4 Scorecard (All 42,000 Users, incl. Cluster-Robust AOV & CM/Order)"):
        if not data["scorecard"].empty:
            st.dataframe(data["scorecard"], hide_index=True)
        st.caption(
            "Balance Checks: SRM p = 0.3389 · City χ² p = 0.4925 · Pre-launch Orders/U p = 0.8257 · Pre GMV/U p = 0.5337 · "
            "Pre AOV p = 0.1379 · Pre Refund % p = 0.5186 · Signup Date +2.95 d (p = 0.0088; NOT sig. after Bonferroni α = 0.0071 across 7 checks)."
        )

# ==================================================================
# TAB 5: BONUS 1 (SPILLOVER DiD) & BONUS 2 (4-WEEK FORECAST)
# ==================================================================
with tab5:
    st.subheader("Bonus 1: Do Night Users Order More During the Day? — Answer: NO")
    b1 = data["b1"]
    if not b1.empty:
        bc1, bc2, bc3 = st.columns(3)
        bc1.metric("Naive Post-Launch Day Diff", "+0.0018", "3.4391 vs 3.4373 (p = 0.9602)", delta_color="off", delta_arrow="off")
        bc2.metric("DiD (Adj. for W1–W8 Pre)", "−0.0530", "95% CI [−0.114, +0.008] (p = 0.0889 N.S.)", delta_color="off", delta_arrow="off")
        bc3.metric("RCT Day-Order Δ (FD vs CTRL)", "+0.0392", "p = 0.1252 (N.S.)", delta_color="off", delta_arrow="off")

        fig, ax = plt.subplots(figsize=(8.6, 3.6))
        x = np.arange(len(b1))
        ax.bar(x - 0.18, b1["pre_day_avg"], 0.36, color=LIGHT_BLUE, label="Pre-Launch Day Avg (W1–W8)")
        ax.bar(x + 0.18, b1["post_day_avg"], 0.36, color=NAVY, label="Post-Launch Day Avg (W9–W16)")
        for i, r in b1.iterrows():
            ax.text(
                i, max(r["pre_day_avg"], r["post_day_avg"]) + 0.14,
                f"Δ {r['day_change_avg']:+.2f}", ha="center", fontsize=8.3, fontweight="bold",
                color=TEAL if r["day_change_avg"] >= 0 else CORAL,
            )
        ax.set_xticks(x)
        ax.set_xticklabels([f"{r['night_bucket']}\n(n={int(r['users']):,})" for _, r in b1.iterrows()])
        ax.set_ylim(0, 4.35)
        ax.set_ylabel("Avg Day Orders / User (8 Weeks)")
        ax.set_title("Pre vs Post Day Orders by Night-Order Frequency Bucket")
        ax.legend(loc="lower right", fontsize=8.2)
        plt.tight_layout()
        st.pyplot(fig)
        plt.close(fig)
        st.dataframe(b1, hide_index=True)

    st.divider()
    st.subheader("Bonus 2: 4-Week Night Demand Forecast (W17–W20: 23 Nov – 20 Dec 2026)")
    b2_bt = data["b2_bt"]
    b2_fc = data["b2_fc"]
    if not b2_fc.empty and not b2_bt.empty:
        hist_n = wc[wc["is_night"] & (wc["week_num"] >= 9)].groupby("week_num", as_index=False)["orders"].sum().sort_values("week_num")
        fig, ax = plt.subplots(figsize=(9.5, 3.8))
        ax.plot(hist_n["week_num"], hist_n["orders"], marker="o", color=NAVY, linewidth=2.2, label="Actual Night Orders (W9–W16)")
        ax.axvline(16.5, color=CORAL, linestyle=":", linewidth=1.6)
        ax.plot(b2_fc["week_num"], b2_fc["forecast_orders"], marker="s", linestyle="--", color=TEAL, linewidth=2.2, label="Seasonal Naive Forecast (W16 Repeat)")
        ax.plot(b2_fc["week_num"], b2_fc["ols_trend_orders"], marker="^", linestyle=":", color=AMBER, linewidth=1.9, label="OLS Trend + DOW Sensitivity (−1.05/day)")
        ax.fill_between(b2_fc["week_num"], b2_fc["pi_95_low_wk"], b2_fc["pi_95_high_wk"], color=TEAL, alpha=0.16, label="95% Prediction Interval (Expanding)")
        for _, r in b2_fc.iterrows():
            ax.text(r["week_num"], r["forecast_orders"] + 120, f"{int(r['forecast_orders']):,}", ha="center", fontsize=8.2, fontweight="bold", color=TEAL)
        ax.set_xticks(range(9, 21))
        ax.set_ylim(2750, 4350)
        ax.set_xlabel("Week Number (W17 = Nov 23, W20 = Dec 14–20, 2026)")
        ax.set_ylabel("Weekly Night Delivered Orders")
        ax.set_title("Night Demand Forecast (W17–W20) — Backtest Winner: Seasonal Naive (MAPE 3.91%)")
        ax.yaxis.set_major_formatter(mticker.StrMethodFormatter("{x:,.0f}"))
        ax.legend(loc="lower left", fontsize=8.0)
        plt.tight_layout()
        st.pyplot(fig)
        plt.close(fig)

        f1, f2 = st.columns(2)
        with f1:
            st.markdown("**Model Backtest (Train W9–W14, Test W15–W16)**")
            st.dataframe(b2_bt, hide_index=True)
        with f2:
            st.markdown("**4-Week Forecast & Expanding 95% PI**")
            st.dataframe(b2_fc, hide_index=True)
        st.info(
            "**4-Week Financial Projection (14,152 total orders | ₹10,30,400 fixed cost across 16 stores):**  "
            "S0 blended: **−₹3,41,061** · S1 conservative (93.1% vol): **−₹2,14,098** · S1 W16 steady-state (100% vol): **−₹1,53,184**."
        )

# ==================================================================
# TAB 6: BONUS 3 ("ASK THE DATA" CHAT) + Q1-Q12 + DQ + M7
# ==================================================================
with tab6:
    st.subheader("Bonus 3: Ask the Data (Verified Natural-Language Assistant)")
    st.caption("Queries the cleaned PostgreSQL-exported CSVs directly with deterministic logic — zero API key required, zero hallucinations.")

    if "chat_history" not in st.session_state:
        st.session_state.chat_history = [
            ("assistant", "Ask me anything about **Zippto Night Owl** — `Q1`–`Q12`, city margins, worst stores, A/B lift, novelty decay, DiD spillover, W17–W20 forecast, DQ traps, or turnaround scenarios!")
        ]

    qp_cols = st.columns(4)
    quick_qs = [
        ("What is the final CFO verdict?", "CFO verdict"),
        ("Did free delivery lift decay by W16?", "Novelty decay"),
        ("Compare Mumbai vs Hyderabad", "MUM vs HYD"),
        ("4-week forecast for W17-W20", "W17–W20 forecast"),
    ]
    for col, (prompt_txt, btn_lbl) in zip(qp_cols, quick_qs):
        if col.button(btn_lbl, key=f"qb_{btn_lbl}"):
            st.session_state.chat_history.append(("user", prompt_txt))
            st.session_state.chat_history.append(("assistant", answer_question(prompt_txt, data)))

    with st.form("ask_the_data_form", clear_on_submit=True):
        user_q = st.text_input("Type a question:", placeholder="e.g., What is Q6? / Worst stores / Did night buyers order more in the day? / What are S0-S3?")
        fc1, fc2 = st.columns([1, 5])
        submitted = fc1.form_submit_button("Ask")
        cleared = fc2.form_submit_button("Clear Chat")

    if cleared:
        st.session_state.chat_history = [
            ("assistant", "Chat cleared. Ask any question about Zippto Night Owl!")
        ]
    elif submitted and user_q.strip():
        st.session_state.chat_history.append(("user", user_q.strip()))
        st.session_state.chat_history.append(("assistant", answer_question(user_q.strip(), data)))

    # Display newest Q&A pairs at top, with User directly above Assistant
    pairs = []
    hist = st.session_state.chat_history
    i = 0
    while i < len(hist):
        role, msg = hist[i]
        if role == "user" and i + 1 < len(hist) and hist[i + 1][0] == "assistant":
            pairs.append((msg, hist[i + 1][1]))
            i += 2
        else:
            pairs.append((None, msg))
            i += 1
    for u_msg, a_msg in reversed(pairs[-6:]):
        if u_msg:
            st.markdown(f"> **You:** {u_msg}")
        st.markdown(a_msg)
        st.markdown("---")

    with st.expander("Official M3 Answer Table (Q1–Q12 with Exact SQL)"):
        if not data["answers"].empty:
            st.dataframe(data["answers"], hide_index=True)

    with st.expander("M1 Data Quality & Reconciliation Audit (23 Checks)"):
        if not data["dq"].empty:
            st.dataframe(data["dq"], hide_index=True)

    with st.expander("M7: AI Judgment — Help, Verification & Errors Caught"):
        if data["ai_judgment_md"]:
            st.markdown(data["ai_judgment_md"])
        else:
            st.caption("See `report/ai_judgment.md` in the repository.")
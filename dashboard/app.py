import os
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from scipy import stats
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

# Load .env from project root regardless of working directory
ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")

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
    "font.size": 9.5,
    "axes.titlesize": 11.5,
    "axes.titleweight": "bold",
    "axes.edgecolor": "#CCCCCC",
    "axes.grid": True,
    "grid.alpha": 0.25,
    "grid.linestyle": "--",
    "figure.facecolor": "white",
    "axes.facecolor": "white",
})


@st.cache_resource
def get_engine():
    db_url = URL.create(
        drivername="postgresql+psycopg2",
        username=os.getenv("DB_USER", "postgres"),
        password=os.getenv("DB_PASSWORD"),
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "5432")),
        database=os.getenv("DB_NAME", "zippto_db"),
    )
    return create_engine(db_url)


def qdf(conn, sql_str, numeric_cols=()):
    res = conn.execute(text(sql_str))
    df = pd.DataFrame(res.fetchall(), columns=list(res.keys()))
    for col in numeric_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


@st.cache_data(ttl=300)
def load_data():
    engine = get_engine()
    with engine.connect() as conn:
        weekly_city = qdf(
            conn,
            """
            SELECT
                week_num,
                city,
                is_night,
                is_since_launch,
                COUNT(*)::int AS orders,
                SUM(gmv) AS gross_gmv,
                SUM(discount) AS discount,
                SUM(delivery_fee) AS delivery_fee,
                SUM(refund_gmv_abs) AS refund_gmv,
                SUM(net_gmv) AS net_gmv,
                SUM(net_revenue) AS net_revenue,
                SUM(rider_cost) AS rider_cost,
                SUM(packaging_cost) AS packaging_cost,
                COUNT(*) FILTER (WHERE is_on_time)::int AS on_time_orders,
                COUNT(*) FILTER (WHERE has_refund)::int AS refund_orders,
                SUM(delivered_minutes) AS deliv_min_sum
            FROM clean.v_orders_enriched
            GROUP BY week_num, city, is_night, is_since_launch
            ORDER BY week_num, city, is_night;
            """,
            [
                "week_num", "orders", "gross_gmv", "discount", "delivery_fee",
                "refund_gmv", "net_gmv", "net_revenue", "rider_cost",
                "packaging_cost", "on_time_orders", "refund_orders", "deliv_min_sum",
            ],
        )

        store_nights = qdf(
            conn,
            """
            SELECT
                store_id,
                city,
                night_date,
                (((night_date - DATE '2026-08-03') / 7) + 1)::int AS week_num,
                delivered_orders,
                gross_gmv,
                refunded_gmv,
                net_gmv,
                net_revenue,
                rider_cost,
                packaging_cost,
                fixed_night_store_cost,
                store_night_cm
            FROM clean.v_store_nights
            ORDER BY night_date, store_id;
            """,
            [
                "week_num", "delivered_orders", "gross_gmv", "refunded_gmv",
                "net_gmv", "net_revenue", "rider_cost", "packaging_cost",
                "fixed_night_store_cost", "store_night_cm",
            ],
        )

        hourly = qdf(
            conn,
            """
            SELECT
                city,
                order_hour_ist,
                is_night,
                COUNT(*)::int AS orders,
                SUM(gmv) AS gross_gmv,
                SUM(refund_gmv_abs) AS refund_gmv,
                SUM(rider_cost) AS rider_cost,
                COUNT(*) FILTER (WHERE is_on_time)::int AS on_time_orders,
                SUM(delivered_minutes) AS deliv_min_sum
            FROM clean.v_orders_enriched
            WHERE is_since_launch
            GROUP BY city, order_hour_ist, is_night
            ORDER BY order_hour_ist, city;
            """,
            ["order_hour_ist", "orders", "gross_gmv", "refund_gmv", "rider_cost", "on_time_orders", "deliv_min_sum"],
        )

        sla_diag = qdf(
            conn,
            """
            SELECT
                city,
                is_night,
                promised_minutes,
                is_on_time,
                COUNT(*)::int AS orders,
                SUM(gmv) AS gross_gmv,
                SUM(refund_gmv_abs) AS refund_gmv,
                COUNT(*) FILTER (WHERE has_refund)::int AS refund_orders,
                SUM(delivered_minutes) AS deliv_min_sum
            FROM clean.v_orders_enriched
            WHERE is_since_launch
            GROUP BY city, is_night, promised_minutes, is_on_time;
            """,
            ["promised_minutes", "orders", "gross_gmv", "refund_gmv", "refund_orders", "deliv_min_sum"],
        )

        exp_users = qdf(
            conn,
            """
            WITH np AS (
                SELECT
                    customer_id,
                    COUNT(*)::int AS night_orders_post,
                    SUM(gmv) AS night_gmv_post,
                    SUM(net_revenue - rider_cost - packaging_cost) AS night_cm_var_post
                FROM clean.v_orders_enriched
                WHERE is_since_launch AND is_night
                GROUP BY customer_id
            ),
            dp AS (
                SELECT customer_id, COUNT(*)::int AS day_orders_post
                FROM clean.v_orders_enriched
                WHERE is_since_launch AND NOT is_night
                GROUP BY customer_id
            ),
            dpr AS (
                SELECT customer_id, COUNT(*)::int AS day_orders_pre
                FROM clean.v_orders_enriched
                WHERE NOT is_since_launch
                GROUP BY customer_id
            )
            SELECT
                e.customer_id,
                e.experiment_group,
                c.city,
                COALESCE(np.night_orders_post, 0)::int AS night_orders_post,
                COALESCE(np.night_gmv_post, 0) AS night_gmv_post,
                COALESCE(np.night_cm_var_post, 0) AS night_cm_var_post,
                COALESCE(dp.day_orders_post, 0)::int AS day_orders_post,
                COALESCE(dpr.day_orders_pre, 0)::int AS day_orders_pre
            FROM clean.experiment_assignment e
            JOIN clean.customers c ON e.customer_id = c.customer_id
            LEFT JOIN np ON e.customer_id = np.customer_id
            LEFT JOIN dp ON e.customer_id = dp.customer_id
            LEFT JOIN dpr ON e.customer_id = dpr.customer_id;
            """,
            ["night_orders_post", "night_gmv_post", "night_cm_var_post", "day_orders_post", "day_orders_pre"],
        )

        dq_audit = qdf(
            conn,
            "SELECT step_order, metric, value, notes FROM clean.dq_audit ORDER BY step_order;",
            ["step_order", "value"],
        )

    ans_path = ROOT_DIR / "report" / "m2_answers_q1_q12.csv"
    answers = pd.read_csv(ans_path) if ans_path.exists() else pd.DataFrame()
    return {
        "weekly_city": weekly_city,
        "store_nights": store_nights,
        "hourly": hourly,
        "sla_diag": sla_diag,
        "exp_users": exp_users,
        "dq_audit": dq_audit,
        "answers": answers,
    }


def fmt_inr(val, decimals=2):
    sign = "-" if val < 0 else ""
    return f"{sign}₹{abs(val):,.{decimals}f}"


def fmt_lakhs(val):
    sign = "-" if val < 0 else ""
    return f"{sign}₹{abs(val) / 1e5:.2f}L"


# ------------------------------------------------------------------
# LOAD DATA
# ------------------------------------------------------------------
try:
    data = load_data()
except Exception as exc:
    st.error(f"Database connection error: {exc}\nCheck that PostgreSQL 19 is running and .env is configured.")
    st.stop()

wc = data["weekly_city"]
sn = data["store_nights"]
hourly_all = data["hourly"]
sla_all = data["sla_diag"]
exp_all = data["exp_users"]
dq_audit = data["dq_audit"]
answers_df = data["answers"]

# ------------------------------------------------------------------
# SIDEBAR FILTERS
# ------------------------------------------------------------------
st.sidebar.title("🦉 Night Owl Controls")
st.sidebar.caption("Live connection to PostgreSQL `clean` schema")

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

st.sidebar.divider()
st.sidebar.markdown(
    "**Definitions**\n"
    "- **Night:** 00:00–03:59 IST\n"
    "- **Launch:** 28 Sep 2026 (W9)\n"
    "- **Fixed Cost:** ₹2,300 / night-enabled store / night\n"
    "- **Refunds:** Parent-order attributed"
)

# Filtered slices
wc_f = wc[(wc["city"].isin(sel_cities)) & (wc["week_num"].between(wk_range[0], wk_range[1]))]
wc_city_all_wk = wc[wc["city"].isin(sel_cities)]
sn_f = sn[(sn["city"].isin(sel_cities)) & (sn["week_num"].between(wk_range[0], wk_range[1]))]
hourly_f = hourly_all[hourly_all["city"].isin(sel_cities)]
sla_f = sla_all[sla_all["city"].isin(sel_cities)]
exp_f = exp_all[exp_all["city"].isin(sel_cities)]

# Core headline numbers
total_ord = int(wc_f["orders"].sum())
n_df = wc_f[wc_f["is_night"]]
d_df = wc_f[~wc_f["is_night"]]
n_ord = int(n_df["orders"].sum())
d_ord = int(d_df["orders"].sum())
night_share = (100.0 * n_ord / total_ord) if total_ord > 0 else 0.0
net_gmv = float(wc_f["net_gmv"].sum())
n_fixed = float(sn_f["fixed_night_store_cost"].sum())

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
    "(+21.1% weekly order jump at launch, 85.7% repeat rate), but loses **₹6.32L** over 8 weeks (−₹21.52/order). "
    "Restoring the ₹25 night fee and right-sizing Gurugram/Hyderabad flips Night Owl profitable."
)

tab1, tab2, tab3, tab4 = st.tabs([
    "1. Executive Overview",
    "2. Unit Economics & Cities",
    "3. Operations & Refunds",
    "4. A/B Test, Q1–Q12 & DQ Audit",
])

# ==================================================================
# TAB 1: EXECUTIVE OVERVIEW
# ==================================================================
with tab1:
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Delivered Orders", f"{total_ord:,}", f"W{wk_range[0]}–W{wk_range[1]}")
    c2.metric("Net GMV", f"₹{net_gmv / 1e7:.2f} Cr", f"{len(sel_cities)} cities")
    c3.metric("Night Share", f"{night_share:.2f}%", f"{n_ord:,} night orders")
    c4.metric("Night CM / Order", fmt_inr(n_cm_ord) if n_ord else "N/A", f"Total: {fmt_lakhs(n_cm_tot)}" if n_ord else "Pre-launch")
    c5.metric("Day CM / Order", fmt_inr(d_cm_ord), f"Total: {fmt_lakhs(d_cm_tot)}")

    st.caption(
        f"Filtered window — Night AOV: **{fmt_inr(n_aov)}** vs Day: **{fmt_inr(d_aov)}** | "
        f"On-Time: Night **{n_ontime:.2f}%** (15m SLA) vs Day **{d_ontime:.2f}%** (10m SLA) | "
        f"Refund GMV %: Night **{n_ref_gmv:.2f}%** vs Day **{d_ref_gmv:.2f}%**"
    )

    col_left, col_right = st.columns([1.45, 1])
    with col_left:
        wk_agg = (
            wc_city_all_wk.groupby(["week_num", "is_night"], as_index=False)["orders"]
            .sum()
            .pivot(index="week_num", columns="is_night", values="orders")
            .fillna(0)
        )
        day_s = wk_agg[False] if False in wk_agg.columns else pd.Series(0, index=wk_agg.index)
        night_s = wk_agg[True] if True in wk_agg.columns else pd.Series(0, index=wk_agg.index)

        fig, ax = plt.subplots(figsize=(8.2, 4.2))
        ax.bar(wk_agg.index, day_s, color=LIGHT_BLUE, width=0.72, label="Day (04–24 IST)")
        ax.bar(wk_agg.index, night_s, bottom=day_s, color=NAVY, width=0.72, label="Night (00–04 IST)")
        ax.axvline(8.5, color=CORAL, linestyle="--", linewidth=1.8, label="Launch (W9)")
        ax.set_title("Weekly Delivered Orders (W1–W16, Selected Cities)")
        ax.set_xlabel("Week Number")
        ax.set_ylabel("Delivered Orders")
        ax.set_xticks(range(1, 17))
        ax.yaxis.set_major_formatter(mticker.StrMethodFormatter("{x:,.0f}"))
        ax.legend(loc="lower right", fontsize=8.5)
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
        fig, ax = plt.subplots(figsize=(5.6, 4.2))
        bars = ax.barh(city_gmv["city"], city_gmv["net_gmv"] / 1e7, color=TEAL, height=0.55)
        for b, v in zip(bars, city_gmv["net_gmv"] / 1e7):
            ax.text(b.get_width() + 0.04, b.get_y() + b.get_height() / 2, f"₹{v:.2f} Cr", va="center", fontsize=8.5, fontweight="bold")
        ax.set_title(f"Net GMV by City (W{wk_range[0]}–W{wk_range[1]})")
        ax.set_xlabel("Net GMV (₹ Crores)")
        ax.set_xlim(0, max(0.5, (city_gmv["net_gmv"].max() / 1e7) * 1.25))
        plt.tight_layout()
        st.pyplot(fig)
        plt.close(fig)

    city_tbl = city_gmv.sort_values("net_gmv", ascending=False).copy()
    city_tbl["Rank"] = range(1, len(city_tbl) + 1)
    city_tbl["Net GMV (₹)"] = city_tbl["net_gmv"].map(lambda x: f"₹{x:,.2f}")
    city_tbl["Gross GMV (₹)"] = city_tbl["gross_gmv"].map(lambda x: f"₹{x:,.2f}")
    city_tbl["Refunded GMV (₹)"] = city_tbl["refunded_gmv"].map(lambda x: f"₹{x:,.2f}")
    st.dataframe(
        city_tbl[["Rank", "city", "delivered_orders", "Gross GMV (₹)", "Refunded GMV (₹)", "Net GMV (₹)"]].rename(
            columns={"city": "City", "delivered_orders": "Delivered Orders"}
        ),
        hide_index=True,
    )

# ==================================================================
# TAB 2: UNIT ECONOMICS & CITIES
# ==================================================================
with tab2:
    if n_ord == 0:
        st.warning("No night orders in the selected week range. Switch to Since Launch (W9–W16) or include W9+.")
    else:
        col1, col2 = st.columns(2)
        with col1:
            labels = ["Net Revenue", "Rider Cost", "Packaging", "Night Store\n(Fixed)", "CM / Order"]
            n_vals = [
                n_net_rev / n_ord, -n_rider / n_ord, -n_pack / n_ord, -n_fixed / n_ord, n_cm_ord,
            ]
            d_vals = [
                d_net_rev / d_ord, -d_rider / d_ord, -d_pack / d_ord, 0.0, d_cm_ord,
            ]
            x = np.arange(len(labels))
            w = 0.36
            fig, ax = plt.subplots(figsize=(6.8, 4.3))
            b1 = ax.bar(x - w / 2, n_vals, w, color=[TEAL, CORAL, CORAL, CORAL, CORAL], label="Night (00–04)")
            b2 = ax.bar(x + w / 2, d_vals, w, color=[LIGHT_BLUE, "#E89A97", "#E89A97", "#CCCCCC", GREEN], label="Day (04–24)")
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
                        fontsize=7.8,
                        fontweight="bold",
                    )
            ax.set_xticks(x)
            ax.set_xticklabels(labels)
            ax.set_ylabel("INR / Delivered Order")
            ax.set_ylim(min(-95, min(n_vals) - 20), max(165, max(d_vals) + 25))
            ax.set_title("Per-Order Unit Economics: Night vs Day")
            ax.legend(fontsize=8.5)
            plt.tight_layout()
            st.pyplot(fig)
            plt.close(fig)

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

            fig, ax = plt.subplots(figsize=(6.8, 4.3))
            c_colors = [CORAL if v < 37.1 else (AMBER if v < 47.2 else GREEN) for v in ce["ord_per_sn"]]
            bars = ax.barh(ce["city"], ce["ord_per_sn"], color=c_colors, height=0.52)
            ax.axvline(37.10, color=GREEN, linestyle="--", linewidth=1.6, label="BE @ ₹25 fee (37.1)")
            ax.axvline(47.22, color=NAVY, linestyle="-.", linewidth=1.6, label="BE @ Blended (47.2)")
            ax.axvline(61.73, color=CORAL, linestyle=":", linewidth=1.6, label="BE @ ₹0 Free Del (61.7)")
            for bar, (_, r) in zip(bars, ce.iterrows()):
                ax.text(
                    bar.get_width() + 0.8, bar.get_y() + bar.get_height() / 2,
                    f"{r['ord_per_sn']:.1f} ({fmt_inr(r['cm_per_order'])})",
                    va="center", fontsize=8.5, fontweight="bold",
                )
            ax.set_xlim(0, 74)
            ax.set_xlabel("Orders / Store-Night")
            ax.set_title("City Density vs Profitability Breakeven")
            ax.legend(loc="lower right", fontsize=8)
            plt.tight_layout()
            st.pyplot(fig)
            plt.close(fig)

        st.subheader("Store-Level Night Performance")
        st_tbl = (
            sn_f.groupby(["store_id", "city"], as_index=False)
            .agg(
                store_nights=("night_date", "count"),
                night_orders=("delivered_orders", "sum"),
                total_cm=("store_night_cm", "sum"),
                fixed_cost=("fixed_night_store_cost", "sum"),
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

        # Turnaround Scenario Simulator (interactive!)
        st.divider()
        st.subheader("Interactive Scenario Note (Full 8-Week Launch Basis)")
        s_cols = st.columns(4)
        s_cols[0].metric("S0: Actual Status Quo", "−₹6.32L", "16 stores, 50% Free Del")
        s_cols[1].metric("S1: End Free Delivery", "−₹3.68L", "+₹2.63L saved (₹25 fee)")
        s_cols[2].metric("S2: ₹25 Fee + Pause HYD/GUR", "+₹0.69L", "+₹7.01L swing (8 stores)")
        s_cols[3].metric("S3: ₹25 Fee + HYD/GUR 4→2*", "+₹1.47L*", "+₹7.79L* (upper bound)")
        st.caption(
            "*S3 assumes 100% of HYD/GUR demand retained at 2 hub stores/city. Breakeven requires "
            "≥84.6% retention in Hyderabad and ≥89.2% in Gurugram (≥86.9% combined)."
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
        fig, ax1 = plt.subplots(figsize=(8.0, 4.2))
        bar_cols = [NAVY if n else LIGHT_BLUE for n in h_agg["is_night"]]
        ax1.bar(h_agg["order_hour_ist"], h_agg["orders"], color=bar_cols, alpha=0.9, label="Orders")
        ax1.set_xticks(range(24))
        ax1.set_xlabel("Hour of Day (IST)")
        ax1.set_ylabel("Delivered Orders", color=NAVY)
        ax1.yaxis.set_major_formatter(mticker.StrMethodFormatter("{x:,.0f}"))
        ax2 = ax1.twinx()
        ax2.plot(h_agg["order_hour_ist"], h_agg["refund_pct"], color=CORAL, marker="o", linewidth=1.8, markersize=4, label="Refund Rate (%)")
        ax2.set_ylabel("Refund Rate (% GMV)", color=CORAL)
        ax2.set_ylim(0, max(3.8, h_agg["refund_pct"].max() * 1.25))
        ax2.grid(False)
        ax1.axvspan(-0.5, 3.5, color=NAVY, alpha=0.07)
        ax1.set_title("Hourly Demand & Refund Rate (IST, Since Launch)")
        l1, lb1 = ax1.get_legend_handles_labels()
        l2, lb2 = ax2.get_legend_handles_labels()
        ax1.legend(l1 + l2, lb1 + lb2, loc="upper right", fontsize=8.5)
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

        fig, ax = plt.subplots(figsize=(5.5, 4.2))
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
        ax.legend(fontsize=8.2)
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
    sla_summary["Segment"] = sla_summary["is_night"].map({True: "Night (00–04 IST)", False: "Day (04–24 IST)"})
    sla_summary["Avg Delivered (min)"] = (sla_summary["deliv_min_sum"] / sla_summary["orders"]).round(2)
    sla_summary["Refund Order %"] = (100.0 * sla_summary["refund_orders"] / sla_summary["orders"]).round(2)
    sla_summary["Refund GMV %"] = (100.0 * sla_summary["refund_gmv"] / sla_summary["gross_gmv"]).round(2)
    st.dataframe(
        sla_summary[["Segment", "promised_minutes", "orders", "Avg Delivered (min)", "Refund Order %", "Refund GMV %"]].rename(
            columns={"promised_minutes": "Promised SLA (min)", "orders": "Orders"}
        ),
        hide_index=True,
    )
    st.markdown(
        "> **Key Ops Insight:** Night appears more punctual only because of a **15-min SLA vs Day's 10-min SLA** (+50% buffer); "
        "actual delivery is **37% slower**. Meanwhile, refunds are equally high on **on-time** and **late** night orders — "
        "pointing to picking/item/inventory issues rather than rider delays."
    )

# ==================================================================
# TAB 4: A/B TEST, Q1-Q12 & DQ AUDIT
# ==================================================================
with tab4:
    st.subheader("Free Delivery A/B Experiment (ITT, Post-Launch W9–W16)")
    st.caption(f"Filtered to selected cities: **{', '.join(sel_cities)}** (n = {len(exp_f):,} assigned customers)")

    fd = exp_f[exp_f["experiment_group"] == "free_delivery"]
    ct = exp_f[exp_f["experiment_group"] == "control"]
    y_fd, y_ct = fd["night_orders_post"].values, ct["night_orders_post"].values
    mean_fd, mean_ct = y_fd.mean(), y_ct.mean()
    lift_pct = 100.0 * (mean_fd - mean_ct) / mean_ct if mean_ct > 0 else 0.0
    _, t_p = stats.ttest_ind(y_fd, y_ct, equal_var=False)

    conv_fd = (y_fd >= 1).mean()
    conv_ct = (y_ct >= 1).mean()
    x_fd, x_ct = int((y_fd >= 1).sum()), int((y_ct >= 1).sum())
    p_pool = (x_fd + x_ct) / (len(y_fd) + len(y_ct))
    z_val = (conv_fd - conv_ct) / np.sqrt(p_pool * (1 - p_pool) * (1 / len(y_fd) + 1 / len(y_ct)))
    z_p = 2 * stats.norm.sf(abs(z_val))

    cm_fd = fd["night_cm_var_post"].mean()
    cm_ct = ct["night_cm_var_post"].mean()
    _, cm_p = stats.ttest_ind(fd["night_cm_var_post"].values, ct["night_cm_var_post"].values, equal_var=False)

    # Night repeat rate (filtered cities)
    night_custs = int((exp_f["night_orders_post"] >= 1).sum())
    repeat_custs = int((exp_f["night_orders_post"] >= 2).sum())
    repeat_rate = (100.0 * repeat_custs / night_custs) if night_custs > 0 else 0.0

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Orders / User Lift", f"+{lift_pct:.2f}%", f"FD {mean_fd:.4f} vs CTRL {mean_ct:.4f} (p={t_p:.2e})")
    k2.metric("Buyer Conversion %", f"{100 * conv_fd:.2f}% vs {100 * conv_ct:.2f}%", f"p={z_p:.3f} ({'Sig' if z_p < 0.05 else 'N.S.'})")
    k3.metric("Var. CM / Assigned User", fmt_inr(cm_fd), f"vs CTRL {fmt_inr(cm_ct)} (p={cm_p:.2e})")
    k4.metric("Night Repeat Rate (Q8)", f"{repeat_rate:.2f}%", f"{repeat_custs:,} / {night_custs:,} buyers")

    fig, axes = plt.subplots(1, 3, figsize=(11.2, 3.6))
    axes[0].bar(["Control", "Free Del."], [mean_ct, mean_fd], color=[SLATE, TEAL], width=0.52)
    axes[0].set_title(f"Night Orders / User\n(+{lift_pct:.2f}%, p={t_p:.1e})", fontsize=10.5)
    axes[0].set_ylim(0, max(mean_fd, mean_ct) * 1.25)
    for i, v in enumerate([mean_ct, mean_fd]):
        axes[0].text(i, v + 0.015, f"{v:.4f}", ha="center", fontweight="bold", fontsize=9)

    axes[1].bar(["Control", "Free Del."], [100 * conv_ct, 100 * conv_fd], color=[SLATE, AMBER], width=0.52)
    axes[1].set_title(f"Buyer Conversion %\n(p={z_p:.3f})", fontsize=10.5)
    axes[1].set_ylim(0, max(100 * conv_fd, 100 * conv_ct) * 1.28)
    for i, v in enumerate([100 * conv_ct, 100 * conv_fd]):
        axes[1].text(i, v + 0.5, f"{v:.2f}%", ha="center", fontweight="bold", fontsize=9)

    axes[2].bar(["Control", "Free Del."], [cm_ct, cm_fd], color=[GREEN, CORAL], width=0.52)
    axes[2].set_title(f"Var. CM / Assigned User\n(p={cm_p:.1e})", fontsize=10.5)
    axes[2].set_ylim(0, max(cm_ct, cm_fd) * 1.28)
    for i, v in enumerate([cm_ct, cm_fd]):
        axes[2].text(i, v + 1.0, f"₹{v:.2f}", ha="center", fontweight="bold", fontsize=9)

    plt.tight_layout()
    st.pyplot(fig)
    plt.close(fig)

    if not answers_df.empty:
        st.divider()
        st.subheader("Official Answer Table (Q1–Q12, Full Dataset)")
        st.dataframe(answers_df[["question_id", "question", "answer", "sql_summary"]], hide_index=True)

    st.divider()
    st.subheader("Data Quality Audit (`clean.dq_audit`)")
    st.dataframe(dq_audit, hide_index=True)
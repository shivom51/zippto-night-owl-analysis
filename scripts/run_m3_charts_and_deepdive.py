import os
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

load_dotenv()

pd.set_option("display.max_columns", None)
pd.set_option("display.width", 240)

db_url = URL.create(
    drivername="postgresql+psycopg2",
    username=os.getenv("DB_USER", "postgres"),
    password=os.getenv("DB_PASSWORD"),
    host=os.getenv("DB_HOST", "localhost"),
    port=int(os.getenv("DB_PORT", "5432")),
    database=os.getenv("DB_NAME", "zippto_db"),
)
engine = create_engine(db_url)

charts_dir = Path("report/charts")
charts_dir.mkdir(parents=True, exist_ok=True)

# Clean visual palette
plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 10,
    "axes.titlesize": 13,
    "axes.titleweight": "bold",
    "axes.edgecolor": "#CCCCCC",
    "axes.grid": True,
    "grid.alpha": 0.25,
    "grid.linestyle": "--",
    "figure.facecolor": "white",
    "axes.facecolor": "white",
})

NAVY = "#1B365D"
TEAL = "#008080"
CORAL = "#D9534F"
AMBER = "#E69F00"
SLATE = "#6C757D"
GREEN = "#2E8B57"
LIGHT_BLUE = "#5B9BD5"


def qdf(conn, sql_str):
    res = conn.execute(text(sql_str))
    df = pd.DataFrame(res.fetchall(), columns=list(res.keys()))
    for col in df.columns:
        # Convert Decimal columns cleanly to float for plotting
        if df[col].dtype == "object" and len(df) > 0:
            try:
                sample = df[col].dropna().iloc[0]
                if sample.__class__.__name__ == "Decimal":
                    df[col] = df[col].astype(float)
            except Exception:
                pass
    return df


with engine.connect() as conn:
    # ------------------------------------------------------------------
    # PART A: DEEP-DIVE DIAGNOSTICS (for Executive Memo & Root Cause)
    # ------------------------------------------------------------------
    sla_diag = qdf(conn, """
        SELECT
            CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS segment,
            promised_minutes,
            COUNT(*) AS orders,
            ROUND(AVG(delivered_minutes), 2) AS avg_deliv_min,
            ROUND(100.0 * COUNT(*) FILTER (WHERE is_on_time) / COUNT(*), 2) AS on_time_pct,
            ROUND(100.0 * SUM(refund_gmv_abs) / SUM(gmv), 2) AS refund_gmv_pct,
            ROUND(100.0 * COUNT(*) FILTER (WHERE has_refund) / COUNT(*), 2) AS refund_order_pct,
            ROUND(AVG(gmv), 2) AS aov_gmv
        FROM clean.v_orders_enriched
        WHERE is_since_launch
        GROUP BY 1, 2
        ORDER BY 1, 2;
    """)
    print("\n=== DEEP DIVE 1: Promised Minutes vs On-Time & Refund Rate (Since Launch) ===")
    print(sla_diag.to_string(index=False))

    ref_by_late = qdf(conn, """
        SELECT
            CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS segment,
            is_on_time,
            COUNT(*) AS orders,
            ROUND(100.0 * COUNT(*) FILTER (WHERE has_refund) / COUNT(*), 2) AS refund_order_pct,
            ROUND(100.0 * SUM(refund_gmv_abs) / SUM(gmv), 2) AS refund_gmv_pct,
            ROUND(AVG(CASE WHEN has_refund THEN refund_gmv_abs / gmv ELSE NULL END) * 100, 1) AS avg_refund_severity_pct
        FROM clean.v_orders_enriched
        WHERE is_since_launch
        GROUP BY 1, 2
        ORDER BY 1, 2;
    """)
    print("\n=== DEEP DIVE 2: On-Time vs Late Refund Rate & Severity ===")
    print(ref_by_late.to_string(index=False))

    ref_by_exp = qdf(conn, """
        SELECT
            experiment_group,
            CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS segment,
            COALESCE(promo_code, 'NONE') AS promo_code,
            COUNT(*) AS orders,
            ROUND(AVG(gmv), 2) AS aov_gmv,
            ROUND(AVG(discount), 2) AS avg_disc,
            ROUND(AVG(delivery_fee), 2) AS avg_fee,
            ROUND(100.0 * SUM(refund_gmv_abs) / SUM(gmv), 2) AS refund_gmv_pct,
            ROUND(100.0 * COUNT(*) FILTER (WHERE is_on_time) / COUNT(*), 2) AS on_time_pct
        FROM clean.v_orders_enriched
        WHERE is_since_launch
        GROUP BY 1, 2, 3
        ORDER BY 2, 1, 3;
    """)
    print("\n=== DEEP DIVE 3: Experiment Group x Promo Code ===")
    print(ref_by_exp.to_string(index=False))

    # Scenario Table (using exact empirical CTRL var CM & store-night counts)
    city_scen = qdf(conn, """
        WITH city_arm AS (
            SELECT
                city,
                experiment_group,
                COUNT(*)::int AS orders,
                SUM(net_revenue - rider_cost - packaging_cost) AS var_cm
            FROM clean.v_orders_enriched
            WHERE is_since_launch AND is_night
            GROUP BY 1, 2
        ),
        city_all AS (
            SELECT
                city,
                SUM(orders)::int AS actual_orders,
                SUM(var_cm) AS actual_var_cm
            FROM city_arm
            GROUP BY 1
        ),
        city_ctrl AS (
            SELECT
                city,
                (var_cm / orders) AS ctrl_var_cm_per_ord,
                orders AS ctrl_orders
            FROM city_arm
            WHERE experiment_group = 'control'
        ),
        users_city AS (
            SELECT city, COUNT(*)::int AS total_users
            FROM clean.customers
            GROUP BY 1
        ),
        ctrl_users AS (
            SELECT c.city, COUNT(*)::int AS ctrl_users
            FROM clean.experiment_assignment e
            JOIN clean.customers c ON e.customer_id = c.customer_id
            WHERE e.experiment_group = 'control'
            GROUP BY 1
        )
        SELECT
            ca.city,
            ca.actual_orders,
            224 AS store_nights_4stores,
            ROUND(ca.actual_var_cm - 224 * 2300.0, 2) AS s0_actual_cm,
            ROUND(cc.ctrl_var_cm_per_ord, 2) AS ctrl_var_cm_per_ord,
            ROUND((cc.ctrl_orders::numeric / cu.ctrl_users) * uc.total_users, 0)::int AS est_all_ctrl_orders,
            ROUND(((cc.ctrl_orders::numeric / cu.ctrl_users) * uc.total_users) * cc.ctrl_var_cm_per_ord - 224 * 2300.0, 2) AS s1_all_ctrl_fee25_cm,
            ROUND(((cc.ctrl_orders::numeric / cu.ctrl_users) * uc.total_users) * cc.ctrl_var_cm_per_ord - 112 * 2300.0, 2) AS s2_fee25_2stores_if_retained
        FROM city_all ca
        JOIN city_ctrl cc ON ca.city = cc.city
        JOIN users_city uc ON ca.city = uc.city
        JOIN ctrl_users cu ON ca.city = cu.city
        ORDER BY s0_actual_cm ASC;
    """)
    print("\n=== DEEP DIVE 4: Strategic Turnaround Scenarios (8-Week Post-Launch Basis) ===")
    print(city_scen.to_string(index=False))

    tot_s0 = city_scen["s0_actual_cm"].sum()
    tot_s1 = city_scen["s1_all_ctrl_fee25_cm"].sum()
    tot_s2_blr_mum_only = city_scen[city_scen["city"].isin(["Bengaluru", "Mumbai"])]["s1_all_ctrl_fee25_cm"].sum()
    tot_s3_hub = (
        city_scen[city_scen["city"].isin(["Bengaluru", "Mumbai"])]["s1_all_ctrl_fee25_cm"].sum()
        + city_scen[city_scen["city"].isin(["Gurugram", "Hyderabad"])]["s2_fee25_2stores_if_retained"].sum()
    )
    print(f"\nScenario Totals (8 weeks):")
    print(f"  S0 Actual blended (50/50 FD/CTRL, 16 stores)       : Rs {tot_s0:,.2f}")
    print(f"  S1 Remove Free Delivery (Rs 25 fee, 16 stores)     : Rs {tot_s1:,.2f}")
    print(f"  S2 Rs 25 fee + pause HYD & GUR (8 stores)          : Rs {tot_s2_blr_mum_only:,.2f}")
    print(f"  S3 Rs 25 fee + consolidate HYD/GUR 4->2* (12 st.)  : Rs {tot_s3_hub:,.2f}")
    print("  (*Upper bound assuming 100% demand retained across 2 hub stores/city)")

    city_scen.to_csv("report/m3_scenario_matrix.csv", index=False)
    sla_diag.to_csv("report/m3_sla_refund_diag.csv", index=False)
    ref_by_late.to_csv("report/m3_refund_ontime_diag.csv", index=False)

    # Load M2 CSVs for charts
    weekly = qdf(conn, """
        SELECT week_num, total_orders, night_orders, day_orders, night_share_pct, net_gmv
        FROM (
            SELECT week_num,
                   COUNT(*)::int AS total_orders,
                   COUNT(*) FILTER (WHERE is_night)::int AS night_orders,
                   COUNT(*) FILTER (WHERE NOT is_night)::int AS day_orders,
                   ROUND(100.0 * COUNT(*) FILTER (WHERE is_night) / COUNT(*), 2) AS night_share_pct,
                   ROUND(SUM(net_gmv), 2) AS net_gmv
            FROM clean.v_orders_enriched
            GROUP BY week_num
        ) t ORDER BY week_num;
    """)
    hourly = qdf(conn, """
        SELECT order_hour_ist, is_night,
               COUNT(*)::int AS orders,
               ROUND(AVG(rider_cost), 2) AS rider_cost,
               ROUND(100.0 * COUNT(*) FILTER (WHERE is_on_time) / COUNT(*), 2) AS on_time_pct,
               ROUND(100.0 * SUM(refund_gmv_abs) / SUM(gmv), 2) AS refund_rate_pct
        FROM clean.v_orders_enriched
        WHERE is_since_launch
        GROUP BY order_hour_ist, is_night
        ORDER BY order_hour_ist;
    """)
    city_econ = qdf(conn, "SELECT * FROM clean.v_city_night_economics ORDER BY orders_per_store_night ASC;")
    q6 = pd.read_csv("report/m2_q6_unit_economics.csv")

# ------------------------------------------------------------------
# CHART 1: Weekly Orders — Launch Inflection (W1-W16)
# ------------------------------------------------------------------
fig, ax = plt.subplots(figsize=(10.5, 5.2))
w = weekly["week_num"]
ax.bar(w, weekly["day_orders"], color=LIGHT_BLUE, label="Day Orders (04:00-23:59 IST)", width=0.72)
ax.bar(w, weekly["night_orders"], bottom=weekly["day_orders"], color=NAVY, label="Night Orders (00:00-03:59 IST)", width=0.72)
ax.axvline(8.5, color=CORAL, linestyle="--", linewidth=2, label="Night Owl Launch (W9, Sep 28)")

for _, r in weekly[weekly["week_num"] >= 9].iterrows():
    ax.text(r["week_num"], r["total_orders"] + 350, f"{r['night_share_pct']:.1f}%", ha="center", fontsize=8, color=NAVY, fontweight="bold")

ax.annotate("+21.1% jump\n(Day flat +0.8%)", xy=(9, 21954), xytext=(5.6, 23200),
            arrowprops=dict(arrowstyle="->", color=CORAL, lw=1.4),
            fontsize=9.5, fontweight="bold", color=CORAL,
            bbox=dict(boxstyle="round,pad=0.3", fc="#FFF5F5", ec=CORAL, lw=0.8))

ax.set_title("Weekly Delivered Orders (W1-W16): Purely Incremental Night Launch")
ax.set_xlabel("Week Number (W1 = Aug 3, 2026 | W16 = Nov 16-22, 2026)")
ax.set_ylabel("Delivered Orders")
ax.set_xticks(w)
ax.set_ylim(0, 26500)
ax.yaxis.set_major_formatter(mticker.StrMethodFormatter("{x:,.0f}"))
ax.legend(loc="lower right", frameon=True)
fig.text(0.01, 0.01, "Labels above W9-W16 bars show night share (%). Night orders drifted -10.3% from W9 (3,946) to W16 (3,538).", fontsize=8, color=SLATE)
plt.tight_layout(rect=[0, 0.03, 1, 1])
fig.savefig(charts_dir / "01_weekly_orders_launch_inflection.png", dpi=300)
plt.close(fig)

# ------------------------------------------------------------------
# CHART 2: Unit Economics Comparison — Night vs Day (Per Order)
# ------------------------------------------------------------------
fig, ax = plt.subplots(figsize=(10, 5.2))
rn = q6[q6["is_night"] == True].iloc[0]
rd = q6[q6["is_night"] == False].iloc[0]

labels = ["Net Revenue", "Rider Cost", "Packaging", "Night Store\nCost (Fixed)", "Contribution\nMargin / Order"]
night_vals = [rn["avg_net_revenue"], -rn["avg_rider_cost"], -rn["avg_packaging_cost"], -rn["avg_night_store_cost"], rn["cm_per_order"]]
day_vals = [rd["avg_net_revenue"], -rd["avg_rider_cost"], -rd["avg_packaging_cost"], 0.0, rd["cm_per_order"]]

x = np.arange(len(labels))
width = 0.36
b1 = ax.bar(x - width/2, night_vals, width, color=[TEAL, CORAL, CORAL, CORAL, CORAL], label="Night (00-04 IST)")
b2 = ax.bar(x + width/2, day_vals, width, color=[LIGHT_BLUE, "#E89A97", "#E89A97", "#CCCCCC", GREEN], label="Day (04-24 IST)")
ax.axhline(0, color="#333333", linewidth=1)

for bars in (b1, b2):
    for bar in bars:
        val = bar.get_height()
        va = "bottom" if val >= 0 else "top"
        offset = 3 if val >= 0 else -3
        ax.text(bar.get_x() + bar.get_width()/2, val + offset, f"Rs {val:.1f}", ha="center", va=va, fontsize=8.3, fontweight="bold")

ax.set_title("Per-Order Unit Economics Since Launch: Night (-Rs 21.52) vs Day (+Rs 97.17)")
ax.set_xticks(x)
ax.set_xticklabels(labels)
ax.set_ylabel("INR per Delivered Order")
ax.set_ylim(-95, 165)
ax.legend(loc="upper right", frameon=True)
fig.text(0.01, 0.01, "Night fixed store cost spreads Rs 2,300/store-night across 896 store-nights (16 night-enabled stores x 56 nights). Total Night CM: -Rs 6.32L.", fontsize=8, color=SLATE)
plt.tight_layout(rect=[0, 0.03, 1, 1])
fig.savefig(charts_dir / "02_night_unit_economics_per_order.png", dpi=300)
plt.close(fig)

# ------------------------------------------------------------------
# CHART 3: City Density vs Breakeven Orders / Store-Night
# ------------------------------------------------------------------
fig, ax = plt.subplots(figsize=(9.8, 5.2))
colors_c = [CORAL if v < 37.1 else (AMBER if v < 47.2 else GREEN) for v in city_econ["orders_per_store_night"]]
bars = ax.barh(city_econ["city"], city_econ["orders_per_store_night"], color=colors_c, height=0.55)

ax.axvline(37.10, color=GREEN, linestyle="--", linewidth=2, label="Breakeven @ Rs 25 fee (37.1 ord/sn)")
ax.axvline(47.22, color=NAVY, linestyle="-.", linewidth=2, label="Breakeven @ Blended fee (47.2 ord/sn)")
ax.axvline(61.73, color=CORAL, linestyle=":", linewidth=2, label="Breakeven @ Rs 0 Free Del. (61.7 ord/sn)")

for bar, (_, r) in zip(bars, city_econ.iterrows()):
    ax.text(bar.get_width() + 0.8, bar.get_y() + bar.get_height()/2,
            f"{r['orders_per_store_night']:.1f} ord/sn  (CM: Rs {r['cm_per_order']:.2f})",
            va="center", fontsize=9, fontweight="bold", color="#222222")

ax.set_title("City Orders per Store-Night vs Profitability Breakeven Thresholds")
ax.set_xlabel("Delivered Night Orders per Store-Night (4 night-enabled stores per city)")
ax.set_xlim(0, 74)
ax.legend(loc="lower right", frameon=True, fontsize=8.8)
fig.text(0.01, 0.01, "At Rs 25 delivery fee (Control), Bengaluru & Mumbai cross breakeven; Gurugram & Hyderabad remain well below 37.1 ord/store-night.", fontsize=8, color=SLATE)
plt.tight_layout(rect=[0, 0.03, 1, 1])
fig.savefig(charts_dir / "03_city_breakeven_matrix.png", dpi=300)
plt.close(fig)

# ------------------------------------------------------------------
# CHART 4: Q12 Experiment — Volume Lift vs Margin Destruction
# ------------------------------------------------------------------
fig, axes = plt.subplots(1, 3, figsize=(12.2, 4.6))

# Panel 1: Orders / user
axes[0].bar(["Control\n(Rs 25 fee)", "Free Delivery\n(Rs 0 fee)"], [0.6501, 0.7467], color=[SLATE, TEAL], width=0.55)
axes[0].set_title("Night Orders / User\n(+14.85%, p = 1.7e-10)", fontsize=11)
axes[0].set_ylim(0, 0.92)
for i, v in enumerate([0.6501, 0.7467]):
    axes[0].text(i, v + 0.02, f"{v:.4f}", ha="center", fontweight="bold")

# Panel 2: Conversion >= 1 night order
axes[1].bar(["Control\n(Rs 25 fee)", "Free Delivery\n(Rs 0 fee)"], [21.18, 21.53], color=[SLATE, AMBER], width=0.55)
axes[1].set_title("Buyer Conversion %\n(+0.35 pp, p = 0.38 N.S.)", fontsize=11)
axes[1].set_ylim(0, 27)
for i, v in enumerate([21.18, 21.53]):
    axes[1].text(i, v + 0.6, f"{v:.2f}%", ha="center", fontweight="bold")

# Panel 3: Variable CM per assigned user
axes[2].bar(["Control\n(Rs 25 fee)", "Free Delivery\n(Rs 0 fee)"], [40.30, 27.82], color=[GREEN, CORAL], width=0.55)
axes[2].set_title("Variable CM / User (INR)\n(-Rs 12.48, p = 5.5e-48)", fontsize=11)
axes[2].set_ylim(0, 50)
for i, v in enumerate([40.30, 27.82]):
    axes[2].text(i, v + 1.1, f"Rs {v:.2f}", ha="center", fontweight="bold")

fig.suptitle("Free Delivery A/B Test (n = 42,000, ITT): Frequency Up, Conversion Flat, Profit Down", fontsize=13, fontweight="bold", y=1.01)
fig.text(0.01, -0.02, "SRM check passed (p=0.34). Variable CM = Net Revenue - Rider Cost - Packaging (before Rs 2,300/store-night fixed cost). N.S. = not statistically significant.", fontsize=8, color=SLATE)
plt.tight_layout()
fig.savefig(charts_dir / "04_experiment_volume_vs_margin.png", dpi=300, bbox_inches="tight")
plt.close(fig)

# ------------------------------------------------------------------
# CHART 5: 24-Hour IST Profile — Demand, Rider Cost & Refund Rate
# ------------------------------------------------------------------
fig, ax1 = plt.subplots(figsize=(10.5, 5.0))
hr = hourly["order_hour_ist"]
bar_cols = [NAVY if n else LIGHT_BLUE for n in hourly["is_night"]]
ax1.bar(hr, hourly["orders"], color=bar_cols, alpha=0.88, label="Delivered Orders (post-launch)")
ax1.set_xlabel("Hour of Day (IST)")
ax1.set_ylabel("Delivered Orders", color=NAVY)
ax1.set_xticks(range(0, 24))
ax1.yaxis.set_major_formatter(mticker.StrMethodFormatter("{x:,.0f}"))

ax2 = ax1.twinx()
ax2.plot(hr, hourly["refund_rate_pct"], color=CORAL, marker="o", linewidth=2, markersize=4.5, label="Refund Rate (% of GMV)")
ax2.set_ylabel("Refund Rate (% of GMV)", color=CORAL)
ax2.set_ylim(0, 4.2)
ax2.grid(False)

ax1.axvspan(-0.5, 3.5, color=NAVY, alpha=0.07)
ax1.text(1.5, ax1.get_ylim()[1] * 0.92, "NIGHT\nRs 58 rider", ha="center", fontsize=8.5, fontweight="bold", color=NAVY)

lines1, labels1 = ax1.get_legend_handles_labels()
lines2, labels2 = ax2.get_legend_handles_labels()
ax1.legend(lines1 + lines2, labels1 + labels2, loc="upper right", frameon=True)
ax1.set_title("Hourly Demand & Refund Rate Profile (IST, Since Launch)")
plt.tight_layout()
fig.savefig(charts_dir / "05_hourly_demand_and_refund_rate.png", dpi=300)
plt.close(fig)

# ------------------------------------------------------------------
# CHART 6: 8-Week Profit Turnaround Scenarios (Total Night CM in INR Lakhs)
# ------------------------------------------------------------------
fig, ax = plt.subplots(figsize=(10.2, 5.0))
scen_names = [
    "S0: Actual\n(50% Free Del,\n16 stores)",
    "S1: Keep Rs 25\nFee Everywhere\n(16 stores)",
    "S2: Rs 25 Fee +\nPause HYD/GUR\n(8 stores)",
    "S3: Rs 25 Fee +\nHYD/GUR 4->2*\n(12 stores)"
]
scen_vals = [tot_s0 / 1e5, tot_s1 / 1e5, tot_s2_blr_mum_only / 1e5, tot_s3_hub / 1e5]
s_cols = [CORAL if v < 0 else GREEN for v in scen_vals]

bars = ax.bar(scen_names, scen_vals, color=s_cols, width=0.55)
ax.axhline(0, color="#333333", linewidth=1)

for bar, v in zip(bars, scen_vals):
    va = "bottom" if v >= 0 else "top"
    off = 0.2 if v >= 0 else -0.2
    ax.text(bar.get_x() + bar.get_width()/2, v + off, f"Rs {v:+.2f}L", ha="center", va=va, fontsize=10, fontweight="bold")

ax.set_title("8-Week Night Owl Contribution Margin: Strategic Turnaround Options")
ax.set_ylabel("Total Night CM (INR Lakhs, 56 nights)")
ax.set_ylim(min(scen_vals) - 1.5, max(scen_vals) + 1.5)
fig.text(0.01, 0.01, "*S3 is an upper-bound estimate assuming 100% of HYD/GUR demand shifts to 2 consolidated hub stores/city with no SLA drop.", fontsize=8, color=SLATE)
plt.tight_layout(rect=[0, 0.03, 1, 1])
fig.savefig(charts_dir / "06_profit_turnaround_scenarios.png", dpi=300)
plt.close(fig)

print("\nSUCCESS: Saved 6 high-res charts to report/charts/")
for p in sorted(charts_dir.glob("*.png")):
    print(f"  - {p.name} ({p.stat().st_size // 1024} KB)")
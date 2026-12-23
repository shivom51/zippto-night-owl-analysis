import os
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd
from dotenv import load_dotenv
from scipy import stats
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

load_dotenv()

pd.set_option("display.max_columns", None)
pd.set_option("display.width", 240)
pd.set_option("display.max_colwidth", 100)

db_url = URL.create(
    drivername="postgresql+psycopg2",
    username=os.getenv("DB_USER", "postgres"),
    password=os.getenv("DB_PASSWORD"),
    host=os.getenv("DB_HOST", "localhost"),
    port=int(os.getenv("DB_PORT", "5432")),
    database=os.getenv("DB_NAME", "zippto_db"),
)
engine = create_engine(db_url)

report_dir = Path("report")
charts_dir = report_dir / "charts"
charts_dir.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 9.8,
    "axes.titlesize": 12.5,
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
        if df[col].dtype == "object" and len(df) > 0:
            non_null = df[col].dropna()
            if len(non_null) > 0 and non_null.iloc[0].__class__.__name__ == "Decimal":
                df[col] = df[col].astype(float)
    return df


def fmt_p(p):
    return f"{p:.4e}" if p < 0.0001 else f"{p:.4f}"


def welch_summary(a, b):
    """Return mean_a, mean_b, diff, ci_lo, ci_hi, rel_pct, t_stat, p_val."""
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    ma, mb = a.mean(), b.mean()
    diff = ma - mb
    se = np.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
    ci_lo, ci_hi = diff - 1.96 * se, diff + 1.96 * se
    rel = (100.0 * diff / mb) if mb != 0 else np.nan
    t_stat, p_val = stats.ttest_ind(a, b, equal_var=False)
    return ma, mb, diff, ci_lo, ci_hi, rel, t_stat, p_val


def ratio_diff_user_clustered(y_a, n_a, y_b, n_b):
    """Delta-method cluster-robust comparison of ratio = sum(y)/sum(n) at user level."""
    ya, na = np.asarray(y_a, dtype=float), np.asarray(n_a, dtype=float)
    yb, nb = np.asarray(y_b, dtype=float), np.asarray(n_b, dtype=float)
    ra = ya.sum() / na.sum()
    rb = yb.sum() / nb.sum()
    mean_na, mean_nb = na.mean(), nb.mean()
    var_ra = np.sum((ya - ra * na) ** 2) / (len(ya) * (len(ya) - 1) * (mean_na ** 2))
    var_rb = np.sum((yb - rb * nb) ** 2) / (len(yb) * (len(yb) - 1) * (mean_nb ** 2))
    diff = ra - rb
    se = np.sqrt(var_ra + var_rb)
    z = diff / se if se > 0 else 0.0
    p = 2 * stats.norm.sf(abs(z))
    rel = (100.0 * diff / rb) if rb != 0 else np.nan
    return ra, rb, diff, diff - 1.96 * se, diff + 1.96 * se, rel, z, p


def save_print(lines, msg=""):
    print(msg)
    lines.append(str(msg))


summary_lines = []

with engine.connect() as conn:
    # =========================================================================
    # 1. M2 UPDATE: FULL UNIT ECONOMICS BY HOUR BAND & BY CITY x HOUR BAND
    # =========================================================================
    hb_df = qdf(conn, """
        WITH ord AS (
            SELECT
                CASE
                    WHEN order_hour_ist BETWEEN 0 AND 3   THEN '00-04 Night'
                    WHEN order_hour_ist BETWEEN 4 AND 5   THEN '04-06 Early Morning'
                    WHEN order_hour_ist BETWEEN 6 AND 21  THEN '06-22 Day Core'
                    ELSE '22-24 Late Evening'
                END AS hour_band,
                CASE
                    WHEN order_hour_ist BETWEEN 0 AND 3   THEN 1
                    WHEN order_hour_ist BETWEEN 4 AND 5   THEN 2
                    WHEN order_hour_ist BETWEEN 6 AND 21  THEN 3
                    ELSE 4
                END AS band_order,
                COUNT(*)::int AS orders,
                SUM(gmv) AS gross_gmv,
                SUM(discount) AS total_discount,
                SUM(delivery_fee) AS total_del_fee,
                SUM(refund_gmv_abs) AS total_refund_gmv,
                SUM(net_gmv) AS total_net_gmv,
                SUM(net_revenue) AS total_net_rev,
                SUM(rider_cost) AS total_rider_cost,
                SUM(packaging_cost) AS total_pack_cost,
                COUNT(*) FILTER (WHERE is_on_time)::int AS on_time_orders
            FROM clean.v_orders_enriched
            WHERE is_since_launch
            GROUP BY 1, 2
        ),
        sn AS (
            SELECT SUM(fixed_night_store_cost) AS fixed_cost
            FROM clean.v_store_nights
        )
        SELECT
            o.band_order,
            o.hour_band,
            o.orders,
            ROUND(100.0 * o.orders / SUM(o.orders) OVER (), 2) AS order_share_pct,
            ROUND(o.gross_gmv / o.orders, 2) AS avg_gmv,
            ROUND(o.total_discount / o.orders, 2) AS avg_discount,
            ROUND((o.gross_gmv - o.total_discount) * 0.22 / o.orders, 2) AS avg_goods_margin_22pct,
            ROUND(o.total_del_fee / o.orders, 2) AS avg_delivery_fee,
            ROUND(o.total_net_rev / o.orders, 2) AS avg_net_revenue,
            ROUND(o.total_rider_cost / o.orders, 2) AS avg_rider_cost,
            ROUND(o.total_pack_cost / o.orders, 2) AS avg_packaging_cost,
            ROUND(CASE WHEN o.band_order = 1 THEN sn.fixed_cost / o.orders ELSE 0 END, 2) AS avg_night_store_cost,
            ROUND((o.total_net_rev - o.total_rider_cost - o.total_pack_cost
                - CASE WHEN o.band_order = 1 THEN sn.fixed_cost ELSE 0 END) / o.orders, 2) AS cm_per_order,
            ROUND(o.total_net_rev - o.total_rider_cost - o.total_pack_cost
                - CASE WHEN o.band_order = 1 THEN sn.fixed_cost ELSE 0 END, 2) AS total_cm,
            ROUND(100.0 * o.on_time_orders / o.orders, 2) AS on_time_pct,
            ROUND(100.0 * o.total_refund_gmv / o.gross_gmv, 2) AS refund_gmv_pct
        FROM ord o
        CROSS JOIN sn
        ORDER BY o.band_order;
    """)
    hb_df.to_csv(report_dir / "m2_hour_band_unit_economics.csv", index=False)

    city_hb_df = qdf(conn, """
        WITH ord AS (
            SELECT
                city,
                CASE
                    WHEN order_hour_ist BETWEEN 0 AND 3   THEN '00-04 Night'
                    WHEN order_hour_ist BETWEEN 4 AND 5   THEN '04-06 Early Morning'
                    WHEN order_hour_ist BETWEEN 6 AND 21  THEN '06-22 Day Core'
                    ELSE '22-24 Late Evening'
                END AS hour_band,
                CASE
                    WHEN order_hour_ist BETWEEN 0 AND 3   THEN 1
                    WHEN order_hour_ist BETWEEN 4 AND 5   THEN 2
                    WHEN order_hour_ist BETWEEN 6 AND 21  THEN 3
                    ELSE 4
                END AS band_order,
                COUNT(*)::int AS orders,
                SUM(gmv) AS gross_gmv,
                SUM(discount) AS total_discount,
                SUM(delivery_fee) AS total_del_fee,
                SUM(net_revenue) AS total_net_rev,
                SUM(rider_cost) AS total_rider_cost,
                SUM(packaging_cost) AS total_pack_cost,
                SUM(refund_gmv_abs) AS total_refund_gmv,
                COUNT(*) FILTER (WHERE is_on_time)::int AS on_time_orders
            FROM clean.v_orders_enriched
            WHERE is_since_launch
            GROUP BY 1, 2, 3
        ),
        sn_city AS (
            SELECT city, SUM(fixed_night_store_cost) AS fixed_cost
            FROM clean.v_store_nights
            GROUP BY city
        )
        SELECT
            o.city,
            o.band_order,
            o.hour_band,
            o.orders,
            ROUND(o.gross_gmv / o.orders, 2) AS avg_gmv,
            ROUND(o.total_discount / o.orders, 2) AS avg_discount,
            ROUND(o.total_del_fee / o.orders, 2) AS avg_delivery_fee,
            ROUND(o.total_net_rev / o.orders, 2) AS avg_net_revenue,
            ROUND(o.total_rider_cost / o.orders, 2) AS avg_rider_cost,
            ROUND(o.total_pack_cost / o.orders, 2) AS avg_packaging_cost,
            ROUND(CASE WHEN o.band_order = 1 THEN sn.fixed_cost / o.orders ELSE 0 END, 2) AS avg_night_store_cost,
            ROUND((o.total_net_rev - o.total_rider_cost - o.total_pack_cost
                - CASE WHEN o.band_order = 1 THEN sn.fixed_cost ELSE 0 END) / o.orders, 2) AS cm_per_order,
            ROUND(100.0 * o.on_time_orders / o.orders, 2) AS on_time_pct,
            ROUND(100.0 * o.total_refund_gmv / o.gross_gmv, 2) AS refund_gmv_pct
        FROM ord o
        JOIN sn_city sn ON o.city = sn.city
        ORDER BY o.city, o.band_order;
    """)
    city_hb_df.to_csv(report_dir / "m2_city_hour_band_unit_economics.csv", index=False)

    save_print(summary_lines, "=" * 78)
    save_print(summary_lines, "1. M2 UNIT ECONOMICS BY HOUR BAND (SINCE LAUNCH, W9-W16)")
    save_print(summary_lines, "=" * 78)
    save_print(summary_lines, hb_df.to_string(index=False))
    save_print(summary_lines, "\nCity x Hour Band CM per Order (INR):")
    piv_cm = city_hb_df.pivot(index="city", columns="hour_band", values="cm_per_order")
    save_print(summary_lines, piv_cm.to_string())

    # =========================================================================
    # 2. M4 UPDATE: FULL RANDOMIZATION, AOV, CONVERSION, MARGIN CIs & NOVELTY
    # =========================================================================
    users_df = qdf(conn, """
        WITH pre AS (
            SELECT
                customer_id,
                COUNT(*)::int AS pre_orders,
                SUM(gmv) AS pre_gmv,
                COUNT(*) FILTER (WHERE has_refund)::int AS pre_refund_orders
            FROM clean.v_orders_enriched
            WHERE NOT is_since_launch
            GROUP BY customer_id
        ),
        post_day AS (
            SELECT
                customer_id,
                COUNT(*)::int AS post_day_orders,
                SUM(gmv) AS post_day_gmv
            FROM clean.v_orders_enriched
            WHERE is_since_launch AND NOT is_night
            GROUP BY customer_id
        ),
        post_night AS (
            SELECT
                customer_id,
                COUNT(*)::int AS post_night_orders,
                SUM(gmv) AS post_night_gmv,
                SUM(discount) AS post_night_discount,
                SUM(delivery_fee) AS post_night_fee,
                SUM(net_revenue) AS post_night_net_rev,
                SUM(net_revenue - rider_cost - packaging_cost) AS post_night_var_cm
            FROM clean.v_orders_enriched
            WHERE is_since_launch AND is_night
            GROUP BY customer_id
        )
        SELECT
            e.customer_id,
            e.experiment_group,
            c.city,
            c.signup_date,
            COALESCE(p.pre_orders, 0)::int AS pre_orders,
            COALESCE(p.pre_gmv, 0.0) AS pre_gmv,
            COALESCE(p.pre_refund_orders, 0)::int AS pre_refund_orders,
            COALESCE(pd.post_day_orders, 0)::int AS post_day_orders,
            COALESCE(pd.post_day_gmv, 0.0) AS post_day_gmv,
            COALESCE(pn.post_night_orders, 0)::int AS post_night_orders,
            COALESCE(pn.post_night_gmv, 0.0) AS post_night_gmv,
            COALESCE(pn.post_night_discount, 0.0) AS post_night_discount,
            COALESCE(pn.post_night_fee, 0.0) AS post_night_fee,
            COALESCE(pn.post_night_net_rev, 0.0) AS post_night_net_rev,
            COALESCE(pn.post_night_var_cm, 0.0) AS post_night_var_cm
        FROM clean.experiment_assignment e
        JOIN clean.customers c ON e.customer_id = c.customer_id
        LEFT JOIN pre p ON e.customer_id = p.customer_id
        LEFT JOIN post_day pd ON e.customer_id = pd.customer_id
        LEFT JOIN post_night pn ON e.customer_id = pn.customer_id;
    """)
    users_df["signup_days"] = (
        pd.to_datetime(users_df["signup_date"]) - pd.to_datetime(users_df["signup_date"]).min()
    ).dt.days
    users_df["day_order_change"] = users_df["post_day_orders"] - users_df["pre_orders"]

    # Order-level post-launch night orders (for naive AOV check & empirical varCM)
    ord_night_df = qdf(conn, """
        SELECT customer_id, experiment_group, week_num, gmv, discount, delivery_fee,
               (net_revenue - rider_cost - packaging_cost) AS var_cm
        FROM clean.v_orders_enriched
        WHERE is_since_launch AND is_night;
    """)

    # User x Week post-launch night orders (for W9-W16 novelty test)
    uw_df = qdf(conn, """
        SELECT
            customer_id,
            week_num,
            COUNT(*)::int AS orders,
            SUM(net_revenue - rider_cost - packaging_cost) AS var_cm
        FROM clean.v_orders_enriched
        WHERE is_since_launch AND is_night
        GROUP BY customer_id, week_num;
    """)

    fd = users_df[users_df["experiment_group"] == "free_delivery"]
    ct = users_df[users_df["experiment_group"] == "control"]
    n_fd, n_ct = len(fd), len(ct)

    save_print(summary_lines, "\n" + "=" * 78)
    save_print(summary_lines, "2A. M4 FULL RANDOMISATION & BALANCE CHECKS (n = 42,000)")
    save_print(summary_lines, "=" * 78)
    srm_stat, srm_p = stats.chisquare([n_fd, n_ct], f_exp=[(n_fd + n_ct) / 2, (n_fd + n_ct) / 2])
    city_chi, city_p, _, _ = stats.chi2_contingency(pd.crosstab(users_df["experiment_group"], users_df["city"]))
    save_print(summary_lines, f"SRM (50/50)           : FD={n_fd:,} vs CTRL={n_ct:,} | chi2={srm_stat:.4f}, p={fmt_p(srm_p)}")
    save_print(summary_lines, f"City balance          : chi2={city_chi:.4f}, p={fmt_p(city_p)}")

    for label, col in [
        ("Signup date (days)", "signup_days"),
        ("Pre-launch orders/user", "pre_orders"),
        ("Pre-launch GMV/user", "pre_gmv"),
    ]:
        ma, mb, diff, lo, hi, rel, ts, pv = welch_summary(fd[col], ct[col])
        save_print(summary_lines, f"{label:22s}: FD={ma:.4f} vs CTRL={mb:.4f} | diff={diff:+.4f} [{lo:+.4f}, {hi:+.4f}] | p={fmt_p(pv)}")

    ra, rb, diff, lo, hi, rel, z, pv = ratio_diff_user_clustered(fd["pre_gmv"], fd["pre_orders"], ct["pre_gmv"], ct["pre_orders"])
    save_print(summary_lines, f"{'Pre-launch AOV (Rs)':22s}: FD={ra:.2f} vs CTRL={rb:.2f} | diff={diff:+.2f} [{lo:+.2f}, {hi:+.2f}] | p={fmt_p(pv)}")
    ra, rb, diff, lo, hi, rel, z, pv = ratio_diff_user_clustered(
        fd["pre_refund_orders"], fd["pre_orders"], ct["pre_refund_orders"], ct["pre_orders"]
    )
    save_print(summary_lines, f"{'Pre-launch Ref Ord %':22s}: FD={100*ra:.2f}% vs CTRL={100*rb:.2f}% | diff={100*diff:+.2f} pp | p={fmt_p(pv)}")

    save_print(summary_lines, "\n" + "=" * 78)
    save_print(summary_lines, "2B. M4 COMPLETE EXPERIMENT SCORECARD (WITH 95% CIs & SIGNIFICANCE)")
    save_print(summary_lines, "=" * 78)

    scorecard_rows = []

    # 1. Conversion (>=1 night order)
    x_fd, x_ct = int((fd["post_night_orders"] >= 1).sum()), int((ct["post_night_orders"] >= 1).sum())
    p_fd, p_ct = x_fd / n_fd, x_ct / n_ct
    conv_diff = p_fd - p_ct
    conv_se_unp = np.sqrt(p_fd * (1 - p_fd) / n_fd + p_ct * (1 - p_ct) / n_ct)
    conv_lo, conv_hi = conv_diff - 1.96 * conv_se_unp, conv_diff + 1.96 * conv_se_unp
    p_pool = (x_fd + x_ct) / (n_fd + n_ct)
    conv_z = conv_diff / np.sqrt(p_pool * (1 - p_pool) * (1 / n_fd + 1 / n_ct))
    conv_p = 2 * stats.norm.sf(abs(conv_z))
    scorecard_rows.append({
        "metric": "Buyer Conversion (>=1 night order, ITT)",
        "unit": "% of assigned users",
        "free_delivery": round(100 * p_fd, 4),
        "control": round(100 * p_ct, 4),
        "abs_diff": round(100 * conv_diff, 4),
        "ci_95_low": round(100 * conv_lo, 4),
        "ci_95_high": round(100 * conv_hi, 4),
        "rel_lift_pct": round(100 * conv_diff / p_ct, 2),
        "p_value": conv_p,
        "significant_5pct": conv_p < 0.05,
        "method": "Two-proportion z-test (unpooled CI)",
    })

    # 2. Frequency (ITT orders/assigned user)
    ma, mb, diff, lo, hi, rel, ts, pv = welch_summary(fd["post_night_orders"], ct["post_night_orders"])
    overall_lift_pct = float(rel)
    scorecard_rows.append({
        "metric": "Frequency: Night Orders / Assigned User (ITT)",
        "unit": "orders / user",
        "free_delivery": round(ma, 4),
        "control": round(mb, 4),
        "abs_diff": round(diff, 4),
        "ci_95_low": round(lo, 4),
        "ci_95_high": round(hi, 4),
        "rel_lift_pct": round(rel, 2),
        "p_value": pv,
        "significant_5pct": pv < 0.05,
        "method": "Welch t-test",
    })

    # 3. Frequency among buyers (mechanism check — conditional on buying, non-causal)
    fb = fd[fd["post_night_orders"] >= 1]["post_night_orders"]
    cb = ct[ct["post_night_orders"] >= 1]["post_night_orders"]
    ma, mb, diff, lo, hi, rel, ts, pv = welch_summary(fb, cb)
    scorecard_rows.append({
        "metric": "Orders / Active Night Buyer (secondary*)",
        "unit": "orders / buyer",
        "free_delivery": round(ma, 4),
        "control": round(mb, 4),
        "abs_diff": round(diff, 4),
        "ci_95_low": round(lo, 4),
        "ci_95_high": round(hi, 4),
        "rel_lift_pct": round(rel, 2),
        "p_value": pv,
        "significant_5pct": pv < 0.05,
        "method": "Welch t-test (*conditional on buying)",
    })

    # 4. AOV — User-clustered ratio estimator (preferred)
    ra, rb, diff, lo, hi, rel, z, pv = ratio_diff_user_clustered(
        fd["post_night_gmv"], fd["post_night_orders"], ct["post_night_gmv"], ct["post_night_orders"]
    )
    scorecard_rows.append({
        "metric": "Night AOV (Cluster-Robust by User)",
        "unit": "INR / night order",
        "free_delivery": round(ra, 2),
        "control": round(rb, 2),
        "abs_diff": round(diff, 2),
        "ci_95_low": round(lo, 2),
        "ci_95_high": round(hi, 2),
        "rel_lift_pct": round(rel, 2),
        "p_value": pv,
        "significant_5pct": pv < 0.05,
        "method": "Delta-method user-clustered ratio",
    })

    # 4b. AOV — Naive order-level Welch check
    on_fd = ord_night_df[ord_night_df["experiment_group"] == "free_delivery"]["gmv"]
    on_ct = ord_night_df[ord_night_df["experiment_group"] == "control"]["gmv"]
    ma, mb, diff, lo, hi, rel, ts, pv = welch_summary(on_fd, on_ct)
    scorecard_rows.append({
        "metric": "Night AOV (Naive Order-Level Check)",
        "unit": "INR / night order",
        "free_delivery": round(ma, 2),
        "control": round(mb, 2),
        "abs_diff": round(diff, 2),
        "ci_95_low": round(lo, 2),
        "ci_95_high": round(hi, 2),
        "rel_lift_pct": round(rel, 2),
        "p_value": pv,
        "significant_5pct": pv < 0.05,
        "method": "Welch t-test (ignores clustering)",
    })

    # 5. Night GMV per assigned user (ITT)
    ma, mb, diff, lo, hi, rel, ts, pv = welch_summary(fd["post_night_gmv"], ct["post_night_gmv"])
    scorecard_rows.append({
        "metric": "Night GMV / Assigned User (ITT)",
        "unit": "INR / user",
        "free_delivery": round(ma, 2),
        "control": round(mb, 2),
        "abs_diff": round(diff, 2),
        "ci_95_low": round(lo, 2),
        "ci_95_high": round(hi, 2),
        "rel_lift_pct": round(rel, 2),
        "p_value": pv,
        "significant_5pct": pv < 0.05,
        "method": "Welch t-test",
    })

    # 6. Variable CM per assigned user (ITT)
    ma, mb, diff, lo, hi, rel, ts, pv = welch_summary(fd["post_night_var_cm"], ct["post_night_var_cm"])
    scorecard_rows.append({
        "metric": "Variable CM / Assigned User (ITT)",
        "unit": "INR / user",
        "free_delivery": round(ma, 2),
        "control": round(mb, 2),
        "abs_diff": round(diff, 2),
        "ci_95_low": round(lo, 2),
        "ci_95_high": round(hi, 2),
        "rel_lift_pct": round(rel, 2),
        "p_value": pv,
        "significant_5pct": pv < 0.05,
        "method": "Welch t-test",
    })

    # 7. Variable CM per night order (User-clustered ratio)
    ra, rb, diff, lo, hi, rel, z, pv = ratio_diff_user_clustered(
        fd["post_night_var_cm"], fd["post_night_orders"], ct["post_night_var_cm"], ct["post_night_orders"]
    )
    scorecard_rows.append({
        "metric": "Variable CM / Night Order (Cluster-Robust)",
        "unit": "INR / night order",
        "free_delivery": round(ra, 2),
        "control": round(rb, 2),
        "abs_diff": round(diff, 2),
        "ci_95_low": round(lo, 2),
        "ci_95_high": round(hi, 2),
        "rel_lift_pct": round(rel, 2),
        "p_value": pv,
        "significant_5pct": pv < 0.05,
        "method": "Delta-method user-clustered ratio",
    })

    # 8. Post-launch Day Orders / assigned user (cannibalization / spillover check)
    ma, mb, diff, lo, hi, rel, ts, pv = welch_summary(fd["post_day_orders"], ct["post_day_orders"])
    scorecard_rows.append({
        "metric": "Post-Launch Day Orders / User (ITT)",
        "unit": "orders / user",
        "free_delivery": round(ma, 4),
        "control": round(mb, 4),
        "abs_diff": round(diff, 4),
        "ci_95_low": round(lo, 4),
        "ci_95_high": round(hi, 4),
        "rel_lift_pct": round(rel, 2),
        "p_value": pv,
        "significant_5pct": pv < 0.05,
        "method": "Welch t-test",
    })

    scorecard = pd.DataFrame(scorecard_rows)
    scorecard.to_csv(report_dir / "m4_experiment_scorecard.csv", index=False)
    save_print(summary_lines, scorecard.to_string(index=False))

    # --- 2C. Week-by-Week Novelty Effect (W9-W16) ---
    base_users = users_df[["customer_id", "experiment_group"]]
    weekly_exp_rows = []
    user_wk_arrays = {}

    for wk in range(9, 17):
        w_sub = uw_df[uw_df["week_num"] == wk][["customer_id", "orders", "var_cm"]]
        m = base_users.merge(w_sub, on="customer_id", how="left")
        m["orders"] = m["orders"].fillna(0).astype(int)
        m["var_cm"] = m["var_cm"].fillna(0.0)
        w_fd = m[m["experiment_group"] == "free_delivery"]
        w_ct = m[m["experiment_group"] == "control"]
        user_wk_arrays[wk] = (w_fd["orders"].values, w_ct["orders"].values)

        ma, mb, diff, lo, hi, rel, ts, pv = welch_summary(w_fd["orders"], w_ct["orders"])
        cm_a, cm_b, cm_diff, _, _, _, _, cm_p = welch_summary(w_fd["var_cm"], w_ct["var_cm"])
        rel_lo, rel_hi = 100.0 * lo / mb, 100.0 * hi / mb
        weekly_exp_rows.append({
            "week_num": wk,
            "fd_orders_per_user": round(ma, 4),
            "ctrl_orders_per_user": round(mb, 4),
            "abs_diff": round(diff, 4),
            "ci_95_low": round(lo, 4),
            "ci_95_high": round(hi, 4),
            "rel_lift_pct": round(rel, 2),
            "rel_lift_ci_lo": round(rel_lo, 2),
            "rel_lift_ci_hi": round(rel_hi, 2),
            "p_value": pv,
            "fd_var_cm_per_user": round(cm_a, 2),
            "ctrl_var_cm_per_user": round(cm_b, 2),
            "cm_diff_per_user": round(cm_diff, 2),
            "cm_p_value": cm_p,
        })

    wk_exp = pd.DataFrame(weekly_exp_rows)
    wk_exp.to_csv(report_dir / "m4_weekly_novelty.csv", index=False)

    slope_res = stats.linregress(wk_exp["week_num"], wk_exp["rel_lift_pct"])
    early_fd = user_wk_arrays[9][0] + user_wk_arrays[10][0]
    early_ct = user_wk_arrays[9][1] + user_wk_arrays[10][1]
    late_fd = user_wk_arrays[15][0] + user_wk_arrays[16][0]
    late_ct = user_wk_arrays[15][1] + user_wk_arrays[16][1]
    _, _, d_early, _, _, r_early, _, _ = welch_summary(early_fd, early_ct)
    _, _, d_late, _, _, r_late, _, _ = welch_summary(late_fd, late_ct)
    _, _, dd_val, dd_lo, dd_hi, _, dd_t, dd_p = welch_summary(late_fd - early_fd, late_ct - early_ct)

    save_print(summary_lines, "\n" + "=" * 78)
    save_print(summary_lines, "2C. M4 NOVELTY EFFECT CHECK (WEEK-BY-WEEK W9-W16, ITT)")
    save_print(summary_lines, "=" * 78)
    save_print(summary_lines, wk_exp.to_string(index=False))
    save_print(summary_lines, f"\nLinear trend in % lift (W9->W16): slope={slope_res.slope:+.2f} pp/week, R2={slope_res.rvalue**2:.3f}, p={fmt_p(slope_res.pvalue)}")
    save_print(summary_lines, f"Early (W9-W10) abs diff: {d_early:+.4f} ({r_early:+.2f}%) | Late (W15-W16) abs diff: {d_late:+.4f} ({r_late:+.2f}%)")
    save_print(summary_lines, f"Late - Early DiD (user-level): {dd_val:+.4f} orders/user [95% CI: {dd_lo:+.4f}, {dd_hi:+.4f}], t={dd_t:.4f}, p={fmt_p(dd_p)}")

    # =========================================================================
    # 3. BONUS 1: DO NIGHT USERS ORDER MORE DURING THE DAY TOO? (DiD + CAUSAL)
    # =========================================================================
    users_df["is_night_buyer"] = users_df["post_night_orders"] >= 1
    nb = users_df[users_df["is_night_buyer"]]
    non_nb = users_df[~users_df["is_night_buyer"]]

    save_print(summary_lines, "\n" + "=" * 78)
    save_print(summary_lines, "3. BONUS 1: DO NIGHT USERS ORDER MORE DURING THE DAY TOO?")
    save_print(summary_lines, "=" * 78)
    ma, mb, diff, lo, hi, rel, ts, pv = welch_summary(nb["post_day_orders"], non_nb["post_day_orders"])
    save_print(summary_lines, f"Naive Post-Launch Day Orders : NightBuyers={ma:.4f} vs Non={mb:.4f} | diff={diff:+.4f} ({rel:+.2f}%), p={fmt_p(pv)}")
    ma, mb, diff, lo, hi, rel, ts, pv = welch_summary(nb["pre_orders"], non_nb["pre_orders"])
    save_print(summary_lines, f"Pre-Launch Day Orders (base) : NightBuyers={ma:.4f} vs Non={mb:.4f} | diff={diff:+.4f} ({rel:+.2f}%), p={fmt_p(pv)}")
    ma, mb, diff, lo, hi, rel, ts, pv = welch_summary(nb["day_order_change"], non_nb["day_order_change"])
    save_print(summary_lines, f"DiD Change (Post - Pre Day)  : NightBuyers={ma:+.4f} vs Non={mb:+.4f} | DiD={diff:+.4f} [{lo:+.4f}, {hi:+.4f}], p={fmt_p(pv)}")
    ma, mb, diff, lo, hi, rel, ts, pv = welch_summary(fd["day_order_change"], ct["day_order_change"])
    save_print(summary_lines, f"Experimental Causal Check    : FD day chg={ma:+.4f} vs CTRL={mb:+.4f} | DiD={diff:+.4f} [{lo:+.4f}, {hi:+.4f}], p={fmt_p(pv)}")

    def bucket_night(n):
        if n == 0:
            return "0 (Non-night)"
        if n == 1:
            return "1 night order"
        if n <= 4:
            return "2-4 night orders"
        return "5+ night orders"

    users_df["night_bucket"] = users_df["post_night_orders"].map(bucket_night)
    b_order = ["0 (Non-night)", "1 night order", "2-4 night orders", "5+ night orders"]
    did_tbl = (
        users_df.groupby("night_bucket", as_index=False)
        .agg(
            users=("customer_id", "count"),
            pre_day_avg=("pre_orders", "mean"),
            post_day_avg=("post_day_orders", "mean"),
            day_change_avg=("day_order_change", "mean"),
        )
    )
    did_tbl["sort_idx"] = did_tbl["night_bucket"].map({k: i for i, k in enumerate(b_order)})
    did_tbl = did_tbl.sort_values("sort_idx").drop(columns=["sort_idx"]).reset_index(drop=True)
    for c in ["pre_day_avg", "post_day_avg", "day_change_avg"]:
        did_tbl[c] = did_tbl[c].round(4)
    did_tbl.to_csv(report_dir / "bonus1_day_spillover_did.csv", index=False)
    save_print(summary_lines, "\nDose-response by Night Order Frequency:")
    save_print(summary_lines, did_tbl.to_string(index=False))

    # =========================================================================
    # 4. BONUS 2: 4-WEEK NIGHT DEMAND FORECAST (W17-W20: 23 NOV - 20 DEC 2026)
    # =========================================================================
    daily_n = qdf(conn, """
        SELECT order_date_ist::date AS dt, COUNT(*)::int AS orders
        FROM clean.v_orders_enriched
        WHERE is_since_launch AND is_night
        GROUP BY 1
        ORDER BY 1;
    """)
    daily_n["dt"] = pd.to_datetime(daily_n["dt"])
    full_idx = pd.date_range("2026-09-28", "2026-11-22", freq="D")
    daily_n = (
        daily_n.set_index("dt")
        .reindex(full_idx, fill_value=0)
        .reset_index()
        .rename(columns={"index": "dt"})
    )
    daily_n["t"] = np.arange(len(daily_n))
    daily_n["dow"] = daily_n["dt"].dt.day_of_week  # 0=Mon..6=Sun

    assert len(daily_n) == 56 and int(daily_n["orders"].sum()) == 29343, "Unexpected daily night series!"

    def make_design(t_arr, dow_arr, include_trend=True):
        dow_oh = np.eye(7)[dow_arr][:, 1:]  # drop Monday as baseline
        if include_trend:
            return np.column_stack([np.ones(len(t_arr)), t_arr, dow_oh])
        return np.column_stack([np.ones(len(t_arr)), dow_oh])

    def eval_err(y_true, y_pred):
        err = y_true - y_pred
        mae = float(np.mean(np.abs(err)))
        rmse = float(np.sqrt(np.mean(err ** 2)))
        nz = y_true != 0
        mape = float(np.mean(np.abs(err[nz] / y_true[nz])) * 100.0)
        return mae, rmse, mape

    train = daily_n.iloc[:42].copy()  # W9-W14 (42 days)
    test = daily_n.iloc[42:].copy()   # W15-W16 (14 days)

    # Model A: Seasonal Naive (repeat last 7 days same day-of-week)
    train_last7_map = dict(zip(train.iloc[-7:]["dow"], train.iloc[-7:]["orders"]))
    pred_a = test["dow"].map(train_last7_map).values.astype(float)

    # Model B: Mean + DOW Seasonality (flat level)
    Xb_tr = make_design(train["t"].values, train["dow"].values, include_trend=False)
    Xb_te = make_design(test["t"].values, test["dow"].values, include_trend=False)
    beta_b, *_ = np.linalg.lstsq(Xb_tr, train["orders"].values, rcond=None)
    pred_b = Xb_te @ beta_b

    # Model C: Linear Trend + DOW Seasonality
    Xc_tr = make_design(train["t"].values, train["dow"].values, include_trend=True)
    Xc_te = make_design(test["t"].values, test["dow"].values, include_trend=True)
    beta_c, *_ = np.linalg.lstsq(Xc_tr, train["orders"].values, rcond=None)
    pred_c = Xc_te @ beta_c

    bt_rows = []
    for name, pr in [
        ("Seasonal Naive (Last Week Same DOW)", pred_a),
        ("Mean + Day-of-Week Seasonality", pred_b),
        ("OLS Linear Trend + Day-of-Week", pred_c),
    ]:
        mae, rmse, mape = eval_err(test["orders"].values, pr)
        bt_rows.append({
            "model": name,
            "test_MAE_ord_per_day": round(mae, 2),
            "test_RMSE": round(rmse, 2),
            "test_MAPE_pct": round(mape, 2),
        })
    bt_df = pd.DataFrame(bt_rows).sort_values("test_MAPE_pct").reset_index(drop=True)
    best_model_name = bt_df.iloc[0]["model"]

    # Forecast horizon: W17-W20 (Mon 23 Nov – Sun 20 Dec 2026)
    fut_dates = pd.date_range("2026-11-23", "2026-12-20", freq="D")
    fut_t = np.arange(56, 56 + 28)
    fut_dow = fut_dates.day_of_week.values
    fut_weeks = ((fut_dates - pd.Timestamp("2026-08-03")).days // 7) + 1
    y_all = daily_n["orders"].values.astype(float)

    # OLS Linear Trend + DOW sensitivity curve (always computed for comparison)
    X_all_tr = make_design(daily_n["t"].values, daily_n["dow"].values, include_trend=True)
    beta_tr, *_ = np.linalg.lstsq(X_all_tr, y_all, rcond=None)
    daily_trend_slope = float(beta_tr[1])
    ols_fut_mean = make_design(fut_t, fut_dow, include_trend=True) @ beta_tr

    # Seasonal Naive forecast (genuinely repeat W16 = last 7 days by day-of-week)
    last7_map = dict(zip(daily_n.iloc[-7:]["dow"], daily_n.iloc[-7:]["orders"]))
    sn_fut_mean = np.array([float(last7_map[d]) for d in fut_dow])
    wk_totals_hist = daily_n["orders"].values.reshape(8, 7).sum(axis=1)
    sn_sigma_wk = float(np.std(wk_totals_hist[1:] - wk_totals_hist[:-1], ddof=1))
    t_sn = float(stats.t.ppf(0.975, df=len(wk_totals_hist) - 2))

    if "Seasonal Naive" in best_model_name:
        fc_daily = pd.DataFrame({
            "dt": fut_dates,
            "week_num": fut_weeks,
            "forecast_orders": np.round(sn_fut_mean, 1),
            "ols_trend_orders": np.round(ols_fut_mean, 1),
        })
        fc_weekly = fc_daily.groupby("week_num", as_index=False).agg(
            week_start=("dt", "min"),
            week_end=("dt", "max"),
            forecast_orders=("forecast_orders", "sum"),
            ols_trend_orders=("ols_trend_orders", "sum"),
        )
        h_arr = np.arange(1, len(fc_weekly) + 1)
        fc_weekly["pi_95_low_wk"] = np.maximum(
            0.0, np.round(fc_weekly["forecast_orders"] - t_sn * sn_sigma_wk * np.sqrt(h_arr), 0)
        )
        fc_weekly["pi_95_high_wk"] = np.round(
            fc_weekly["forecast_orders"] + t_sn * sn_sigma_wk * np.sqrt(h_arr), 0
        )
        pi_note = f"W16 repeat; weekly diff std = {sn_sigma_wk:.1f}, OLS slope = {daily_trend_slope:+.2f} ord/day"
    else:
        use_trend = "Trend" in best_model_name
        X_all = make_design(daily_n["t"].values, daily_n["dow"].values, include_trend=use_trend)
        beta_all, *_ = np.linalg.lstsq(X_all, y_all, rcond=None)
        resid = y_all - X_all @ beta_all
        dof = len(y_all) - X_all.shape[1]
        s2 = float(np.sum(resid ** 2) / dof)
        xtx_inv = np.linalg.inv(X_all.T @ X_all)
        X_fut = make_design(fut_t, fut_dow, include_trend=use_trend)
        fut_mean = X_fut @ beta_all
        t_crit = float(stats.t.ppf(0.975, df=dof))

        fc_daily = pd.DataFrame({
            "dt": fut_dates,
            "week_num": fut_weeks,
            "forecast_orders": np.round(fut_mean, 1),
            "ols_trend_orders": np.round(ols_fut_mean, 1),
        })
        wk_rows = []
        for wk_id, grp in fc_daily.groupby("week_num"):
            idx = grp.index.values
            x_sum = X_fut[idx].sum(axis=0)
            wk_var = s2 * (len(idx) + float(x_sum @ xtx_inv @ x_sum))
            wk_se = float(np.sqrt(wk_var))
            wk_fc = float(grp["forecast_orders"].sum())
            wk_rows.append({
                "week_num": int(wk_id),
                "week_start": grp["dt"].min(),
                "week_end": grp["dt"].max(),
                "forecast_orders": wk_fc,
                "ols_trend_orders": float(grp["ols_trend_orders"].sum()),
                "pi_95_low_wk": max(0.0, round(wk_fc - t_crit * wk_se, 0)),
                "pi_95_high_wk": round(wk_fc + t_crit * wk_se, 0),
            })
        fc_weekly = pd.DataFrame(wk_rows)
        pi_note = f"Exact OLS weekly PI (df={dof}), OLS slope = {daily_trend_slope:+.2f} ord/day"

    fc_weekly["forecast_orders"] = np.round(fc_weekly["forecast_orders"], 0)
    fc_weekly["ols_trend_orders"] = np.round(fc_weekly["ols_trend_orders"], 0)
    fc_weekly[
        ["week_num", "week_start", "week_end", "forecast_orders", "pi_95_low_wk", "pi_95_high_wk", "ols_trend_orders"]
    ].to_csv(report_dir / "bonus2_forecast_w17_w20.csv", index=False)
    bt_df.to_csv(report_dir / "bonus2_forecast_backtest.csv", index=False)

    # Dynamic empirical variable CM values from DB (no magic numbers)
    emp_var_cm_blended = float(ord_night_df["var_cm"].mean())
    emp_var_cm_ctrl = float(ord_night_df[ord_night_df["experiment_group"] == "control"]["var_cm"].mean())
    est_all_ctrl_orders = len(users_df) * float(ct["post_night_orders"].mean())
    ctrl_ratio = est_all_ctrl_orders / len(ord_night_df)

    tot_fc_4wk = float(fc_weekly["forecast_orders"].sum())
    fixed_4wk = 16 * 28 * 2300.0  # 16 night-enabled stores x 28 nights x Rs 2,300
    proj_cm_s0 = tot_fc_4wk * emp_var_cm_blended - fixed_4wk
    proj_cm_s1_cons = (tot_fc_4wk * ctrl_ratio) * emp_var_cm_ctrl - fixed_4wk
    proj_cm_s1_steady = tot_fc_4wk * emp_var_cm_ctrl - fixed_4wk

    save_print(summary_lines, "\n" + "=" * 78)
    save_print(summary_lines, "4. BONUS 2: 4-WEEK NIGHT DEMAND FORECAST (W17-W20: 23 NOV - 20 DEC 2026)")
    save_print(summary_lines, "=" * 78)
    save_print(summary_lines, "Backtest (Train W9-W14 = 42d, Test W15-W16 = 14d):")
    save_print(summary_lines, bt_df.to_string(index=False))
    save_print(summary_lines, f"\nSelected Forecast Model: {best_model_name} ({pi_note})")
    save_print(summary_lines, "\nWeekly Forecast (W17-W20):")
    save_print(
        summary_lines,
        fc_weekly[["week_num", "week_start", "week_end", "forecast_orders", "pi_95_low_wk", "pi_95_high_wk", "ols_trend_orders"]].to_string(index=False),
    )
    save_print(summary_lines, f"\n4-Week Total Forecast: {tot_fc_4wk:,.0f} night orders (fixed store cost = Rs {fixed_4wk:,.0f})")
    save_print(summary_lines, f"Projected 4-wk Night CM (S0 blended @ Rs {emp_var_cm_blended:.2f} varCM)           : Rs {proj_cm_s0:,.0f}")
    save_print(summary_lines, f"Projected 4-wk Night CM (S1 conservative, {100*ctrl_ratio:.1f}% vol @ Rs {emp_var_cm_ctrl:.2f}) : Rs {proj_cm_s1_cons:,.0f}")
    save_print(summary_lines, f"Projected 4-wk Night CM (S1 W16 steady-state, 100% vol @ Rs {emp_var_cm_ctrl:.2f}): Rs {proj_cm_s1_steady:,.0f}")

# =============================================================================
# 5. GENERATE 4 NEW HIGH-RES CHARTS (07..10)
# =============================================================================

# Chart 7: Hour-Band Unit Economics
fig, ax = plt.subplots(figsize=(10.2, 4.9))
x = np.arange(len(hb_df))
w = 0.25
ax.bar(x - w, hb_df["avg_net_revenue"], w, color=TEAL, label="Avg Net Revenue")
ax.bar(
    x,
    -(hb_df["avg_rider_cost"] + hb_df["avg_packaging_cost"] + hb_df["avg_night_store_cost"]),
    w,
    color=CORAL,
    label="Avg Total Cost (Rider+Pack+Store)",
)
ax.bar(
    x + w,
    hb_df["cm_per_order"],
    w,
    color=[CORAL if v < 0 else GREEN for v in hb_df["cm_per_order"]],
    label="Contribution Margin / Order",
)
ax.axhline(0, color="#333333", linewidth=1)
for i, r in hb_df.iterrows():
    ax.text(i - w, r["avg_net_revenue"] + 2.5, f"Rs {r['avg_net_revenue']:.0f}", ha="center", fontsize=8, fontweight="bold")
    tot_c = r["avg_rider_cost"] + r["avg_packaging_cost"] + r["avg_night_store_cost"]
    ax.text(i, -tot_c - 3.5, f"-Rs {tot_c:.0f}", ha="center", va="top", fontsize=8, fontweight="bold")
    cm = r["cm_per_order"]
    ax.text(
        i + w,
        cm + (3 if cm >= 0 else -4),
        f"Rs {cm:+.1f}",
        ha="center",
        va=("bottom" if cm >= 0 else "top"),
        fontsize=8.5,
        fontweight="bold",
    )
ax.set_xticks(x)
ax.set_xticklabels([f"{r['hour_band']}\n({int(r['orders']):,} ord, {r['order_share_pct']:.1f}%)" for _, r in hb_df.iterrows()])
ax.set_ylabel("INR per Delivered Order")
ax.set_ylim(-170, 175)
ax.set_title("M2 Unit Economics by Hour Band (Rider Tiers: Rs 58 / Rs 42 / Rs 34 / Rs 42)")
ax.legend(loc="upper right", fontsize=8.5)
plt.tight_layout()
fig.savefig(charts_dir / "07_hour_band_unit_economics.png", dpi=300)
plt.close(fig)

# Chart 8: Weekly Novelty Effect (W9-W16)
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.6, 4.6))
wks = wk_exp["week_num"]
ax1.plot(wks, wk_exp["fd_orders_per_user"], marker="o", color=TEAL, linewidth=2.2, label="Free Delivery (Rs 0 fee)")
ax1.plot(wks, wk_exp["ctrl_orders_per_user"], marker="s", color=SLATE, linewidth=2.2, label="Control (Rs 25 fee)")
ax1.set_title("Weekly Night Orders / Assigned User (ITT)")
ax1.set_xlabel("Post-Launch Week (W9 = Sep 28)")
ax1.set_ylabel("Night Orders / Assigned User")
ax1.set_xticks(wks)
ax1.set_ylim(0, max(wk_exp["fd_orders_per_user"]) * 1.25)
ax1.legend(fontsize=8.5)

err_lo = wk_exp["rel_lift_pct"] - wk_exp["rel_lift_ci_lo"]
err_hi = wk_exp["rel_lift_ci_hi"] - wk_exp["rel_lift_pct"]
ax2.errorbar(wks, wk_exp["rel_lift_pct"], yerr=[err_lo, err_hi], fmt="o-", color=NAVY, capsize=4, linewidth=2, label="Weekly % Lift (95% CI)")
ax2.axhline(0, color=CORAL, linestyle="--", linewidth=1.2)
ax2.axhline(overall_lift_pct, color=AMBER, linestyle=":", linewidth=1.5, label=f"Overall 8-wk lift (+{overall_lift_pct:.2f}%)")
ax2.set_title(f"Weekly Relative Lift % (Trend p = {fmt_p(slope_res.pvalue)})")
ax2.set_xlabel("Post-Launch Week")
ax2.set_ylabel("Relative Lift vs Control (%)")
ax2.set_xticks(wks)
ax2.legend(fontsize=8.5, loc="lower left")
fig.suptitle("M4 Novelty Effect Check: Free Delivery Lift Week-by-Week (W9-W16)", fontsize=13, fontweight="bold")
plt.tight_layout()
fig.savefig(charts_dir / "08_experiment_novelty_weekly.png", dpi=300)
plt.close(fig)

# Chart 9: Bonus 1 — Day Order Spillover DiD
fig, ax = plt.subplots(figsize=(9.2, 4.6))
xp = np.arange(len(did_tbl))
w = 0.34
ax.bar(xp - w / 2, did_tbl["pre_day_avg"], w, color=LIGHT_BLUE, label="Pre-Launch Day Orders (W1-W8)")
ax.bar(xp + w / 2, did_tbl["post_day_avg"], w, color=NAVY, label="Post-Launch Day Orders (W9-W16)")
for i, r in did_tbl.iterrows():
    ax.text(
        i,
        max(r["pre_day_avg"], r["post_day_avg"]) + 0.14,
        f"Delta: {r['day_change_avg']:+.2f}",
        ha="center",
        fontsize=8.8,
        fontweight="bold",
        color=TEAL if r["day_change_avg"] >= 0 else CORAL,
    )
ax.set_xticks(xp)
ax.set_xticklabels([f"{r['night_bucket']}\n(n={int(r['users']):,})" for _, r in did_tbl.iterrows()])
ax.set_ylabel("Avg Day Orders per User (8 weeks)")
ax.set_ylim(0, max(did_tbl["post_day_avg"].max(), did_tbl["pre_day_avg"].max()) * 1.25)
ax.set_title("Bonus 1: Pre vs Post Day Orders by Night Frequency (Selection vs DiD)")
ax.legend(loc="upper left", fontsize=8.5)
plt.tight_layout()
fig.savefig(charts_dir / "09_bonus_day_spillover_did.png", dpi=300)
plt.close(fig)

# Chart 10: Bonus 2 — 4-Week Night Demand Forecast
hist_wk = daily_n.copy()
hist_wk["week_num"] = ((hist_wk["dt"] - pd.Timestamp("2026-08-03")).dt.days // 7) + 1
hist_w = hist_wk.groupby("week_num", as_index=False)["orders"].sum()

fig, ax = plt.subplots(figsize=(10.2, 4.7))
ax.plot(hist_w["week_num"], hist_w["orders"], marker="o", color=NAVY, linewidth=2.2, label="Actual Night Orders (W9-W16)")
fc_label = "Seasonal Naive Forecast (W16 Repeat)" if "Seasonal Naive" in best_model_name else f"Forecast ({best_model_name})"
ax.plot(fc_weekly["week_num"], fc_weekly["forecast_orders"], marker="s", color=TEAL, linestyle="--", linewidth=2.2, label=fc_label)
ax.plot(fc_weekly["week_num"], fc_weekly["ols_trend_orders"], marker="^", color=AMBER, linestyle=":", linewidth=1.8, label=f"OLS Trend + DOW Sensitivity ({daily_trend_slope:+.2f}/day)")
ax.fill_between(fc_weekly["week_num"], fc_weekly["pi_95_low_wk"], fc_weekly["pi_95_high_wk"], color=TEAL, alpha=0.16, label="95% Prediction Interval (Expanding)")
ax.axvline(16.5, color=CORAL, linestyle=":", linewidth=1.6)
for _, r in fc_weekly.iterrows():
    ax.text(r["week_num"], r["forecast_orders"] + 120, f"{int(r['forecast_orders']):,}", ha="center", fontsize=8.5, fontweight="bold", color=TEAL)
ax.set_xticks(range(9, 21))
ax.set_ylabel("Weekly Night Delivered Orders")
ax.set_xlabel("Week Number (W17 = Nov 23, W20 = Dec 14-20, 2026)")
ax.yaxis.set_major_formatter(mticker.StrMethodFormatter("{x:,.0f}"))
y_min = min(hist_w["orders"].min(), fc_weekly["pi_95_low_wk"].min(), fc_weekly["ols_trend_orders"].min()) - 250
y_max = max(hist_w["orders"].max(), fc_weekly["pi_95_high_wk"].max(), fc_weekly["ols_trend_orders"].max()) + 300
ax.set_ylim(max(0, y_min), y_max)
ax.set_title("Bonus 2: 4-Week Night Demand Forecast (W17-W20) with 95% Prediction Interval")
ax.legend(loc="lower left", fontsize=8.2)
plt.tight_layout()
fig.savefig(charts_dir / "10_bonus_demand_forecast.png", dpi=300)
plt.close(fig)

(report_dir / "m2_m4_bonus_summary.txt").write_text("\n".join(summary_lines), encoding="utf-8")
print("\nSUCCESS: Saved all M2, M4, Bonus CSVs + 4 new charts (07-10) in report/!")
import os
from pathlib import Path

import numpy as np
import pandas as pd
from dotenv import load_dotenv
from scipy import stats
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

load_dotenv()

pd.set_option("display.max_columns", None)
pd.set_option("display.width", 240)
pd.set_option("display.max_colwidth", 120)

db_url = URL.create(
    drivername="postgresql+psycopg2",
    username=os.getenv("DB_USER", "postgres"),
    password=os.getenv("DB_PASSWORD"),
    host=os.getenv("DB_HOST", "localhost"),
    port=int(os.getenv("DB_PORT", "5432")),
    database=os.getenv("DB_NAME", "zippto_db"),
)

engine = create_engine(db_url)
Path("report").mkdir(exist_ok=True)

# 1. Execute sql/02_metrics_m2.sql via raw psycopg2 cursor
sql_text = Path("sql/02_metrics_m2.sql").read_text(encoding="utf-8")
raw_conn = engine.raw_connection()
try:
    with raw_conn.cursor() as cur:
        cur.execute(sql_text)
    raw_conn.commit()
    print("SUCCESS: sql/02_metrics_m2.sql views created.\n")
except Exception:
    raw_conn.rollback()
    raise
finally:
    raw_conn.close()


def qdf(conn, sql_str):
    res = conn.execute(text(sql_str))
    return pd.DataFrame(res.fetchall(), columns=list(res.keys()))


def to_float(df, cols):
    for c in cols:
        if c in df.columns:
            df[c] = df[c].astype(float)
    return df


answers = []
exp_lines = []


def add_ans(qid, question, answer, sql_ref):
    answers.append({"question_id": qid, "question": question, "answer": answer, "sql_summary": sql_ref})


def log_exp(msg=""):
    print(msg)
    exp_lines.append(str(msg))


with engine.connect() as conn:
    # --- Q1 ---
    q1 = qdf(conn, "SELECT COUNT(*) AS delivered_orders FROM clean.orders_delivered;")
    q1_val = int(q1.iloc[0, 0])
    add_ans("Q1", "Delivered orders after cleaning (all 16 weeks)", f"{q1_val:,}",
            "SELECT COUNT(*) FROM clean.orders_delivered;")

    # --- Q2 ---
    q2 = qdf(conn, """
        SELECT
            city,
            COUNT(*) AS delivered_orders,
            ROUND(SUM(gmv), 2) AS gross_gmv,
            ROUND(SUM(refund_gmv_abs), 2) AS refunded_gmv,
            ROUND(SUM(net_gmv), 2) AS net_gmv,
            RANK() OVER (ORDER BY SUM(net_gmv) DESC) AS city_rank
        FROM clean.v_orders_enriched
        WHERE is_since_launch
        GROUP BY city
        ORDER BY city_rank;
    """)
    q2 = to_float(q2, ["gross_gmv", "refunded_gmv", "net_gmv"])
    q2.to_csv("report/m2_q2_city_net_gmv.csv", index=False)
    q2_str = " | ".join(
        f"#{int(r.city_rank)} {r.city}: Rs {r.net_gmv:,.2f}" for _, r in q2.iterrows()
    )
    add_ans("Q2", "Net GMV (GMV minus refunds) by city since launch & rank", q2_str,
            "SUM(net_gmv) FROM clean.v_orders_enriched WHERE is_since_launch GROUP BY city")

    # --- Q3, Q4, Q5, Q9 ---
    day_night = qdf(conn, """
        SELECT
            CASE WHEN is_night THEN 'Night (00-04 IST)' ELSE 'Day (04-24 IST)' END AS segment,
            is_night,
            COUNT(*) AS orders,
            ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS order_share_pct,
            ROUND(SUM(gmv), 2) AS gross_gmv,
            ROUND(SUM(refund_gmv_abs), 2) AS refunded_gmv,
            ROUND(SUM(net_gmv), 2) AS net_gmv,
            ROUND(AVG(gmv), 2) AS aov_gmv,
            ROUND(AVG(net_gmv), 2) AS aov_net_gmv,
            ROUND(AVG(discount), 2) AS avg_discount,
            ROUND(AVG(delivery_fee), 2) AS avg_delivery_fee,
            ROUND(AVG(promised_minutes), 2) AS avg_promised_min,
            ROUND(AVG(delivered_minutes), 2) AS avg_delivered_min,
            PERCENTILE_CONT(0.90) WITHIN GROUP (ORDER BY delivered_minutes) AS p90_delivered_min,
            ROUND(100.0 * COUNT(*) FILTER (WHERE is_on_time) / COUNT(*), 2) AS on_time_pct,
            ROUND(100.0 * SUM(refund_gmv_abs) / SUM(gmv), 2) AS refund_rate_gmv_pct,
            ROUND(100.0 * COUNT(*) FILTER (WHERE has_refund) / COUNT(*), 2) AS refund_rate_order_pct
        FROM clean.v_orders_enriched
        WHERE is_since_launch
        GROUP BY is_night
        ORDER BY is_night DESC;
    """)
    day_night = to_float(day_night, [
        "order_share_pct", "gross_gmv", "refunded_gmv", "net_gmv", "aov_gmv",
        "aov_net_gmv", "avg_discount", "avg_delivery_fee", "avg_promised_min",
        "avg_delivered_min", "p90_delivered_min", "on_time_pct",
        "refund_rate_gmv_pct", "refund_rate_order_pct",
    ])
    day_night.to_csv("report/m2_day_vs_night_kpis.csv", index=False)
    rn = day_night[day_night["is_night"]].iloc[0]
    rd = day_night[~day_night["is_night"]].iloc[0]

    add_ans("Q3", "Share of orders since launch that are night orders (%)",
            f"{rn.order_share_pct:.2f}% ({int(rn.orders):,} / {int(rn.orders + rd.orders):,})",
            "100.0 * COUNT(*) FILTER (WHERE is_night) / COUNT(*) on clean.v_orders_enriched WHERE is_since_launch")
    add_ans("Q4", "Average order value (GMV) of night and day orders since launch",
            f"Night: Rs {rn.aov_gmv:,.2f} | Day: Rs {rd.aov_gmv:,.2f}",
            "AVG(gmv) GROUP BY is_night on clean.v_orders_enriched WHERE is_since_launch")
    add_ans("Q5", "On-time % (delivered <= promised min) for night & day since launch",
            f"Night: {rn.on_time_pct:.2f}% | Day: {rd.on_time_pct:.2f}%",
            "100.0 * COUNT(*) FILTER (WHERE is_on_time) / COUNT(*) GROUP BY is_night WHERE is_since_launch")
    add_ans("Q9", "Refund rate (refunded GMV % of GMV) for night & day since launch",
            f"Night: {rn.refund_rate_gmv_pct:.2f}% | Day: {rd.refund_rate_gmv_pct:.2f}%",
            "100.0 * SUM(refund_gmv_abs) / SUM(gmv) GROUP BY is_night (parent-order attributed)")

    # --- Q6 (Unit Economics + Fixed Store-Nights) ---
    q6 = qdf(conn, """
        WITH ord AS (
            SELECT
                is_night,
                COUNT(*)::int AS orders,
                SUM(net_revenue) AS total_net_revenue,
                SUM(net_revenue_refund_adj) AS total_net_revenue_refund_adj,
                SUM(refund_gmv_abs) AS total_refund_gmv,
                SUM(rider_cost) AS total_rider_cost,
                SUM(packaging_cost) AS total_packaging_cost
            FROM clean.v_orders_enriched
            WHERE is_since_launch
            GROUP BY is_night
        ),
        sn AS (
            SELECT
                COUNT(*)::int AS total_store_nights,
                COUNT(*) FILTER (WHERE delivered_orders = 0)::int AS zero_order_store_nights,
                SUM(fixed_night_store_cost) AS total_night_store_cost
            FROM clean.v_store_nights
        )
        SELECT
            CASE WHEN o.is_night THEN 'Night' ELSE 'Day' END AS segment,
            o.is_night,
            o.orders,
            ROUND(o.total_net_revenue / o.orders, 2) AS avg_net_revenue,
            ROUND(o.total_rider_cost / o.orders, 2) AS avg_rider_cost,
            ROUND(o.total_packaging_cost / o.orders, 2) AS avg_packaging_cost,
            ROUND(CASE WHEN o.is_night THEN sn.total_night_store_cost / o.orders ELSE 0 END, 2) AS avg_night_store_cost,
            ROUND((o.total_net_revenue - o.total_rider_cost - o.total_packaging_cost
                - CASE WHEN o.is_night THEN sn.total_night_store_cost ELSE 0 END) / o.orders, 2) AS cm_per_order,
            ROUND((o.total_net_revenue_refund_adj - o.total_rider_cost - o.total_packaging_cost
                - CASE WHEN o.is_night THEN sn.total_night_store_cost ELSE 0 END) / o.orders, 2) AS cm_refund_margin_adj,
            ROUND((o.total_net_revenue - o.total_rider_cost - o.total_packaging_cost - o.total_refund_gmv
                - CASE WHEN o.is_night THEN sn.total_night_store_cost ELSE 0 END) / o.orders, 2) AS cm_full_refund_loss,
            ROUND(o.total_net_revenue - o.total_rider_cost - o.total_packaging_cost
                - CASE WHEN o.is_night THEN sn.total_night_store_cost ELSE 0 END, 2) AS total_cm,
            CASE WHEN o.is_night THEN sn.total_store_nights ELSE 0 END AS store_nights,
            CASE WHEN o.is_night THEN sn.zero_order_store_nights ELSE 0 END AS zero_order_store_nights,
            ROUND(CASE WHEN o.is_night THEN sn.total_night_store_cost ELSE 0 END, 2) AS total_night_store_cost
        FROM ord o
        CROSS JOIN sn
        ORDER BY o.is_night DESC;
    """)
    q6 = to_float(q6, [
        "avg_net_revenue", "avg_rider_cost", "avg_packaging_cost",
        "avg_night_store_cost", "cm_per_order", "cm_refund_margin_adj",
        "cm_full_refund_loss", "total_cm", "total_night_store_cost",
    ])
    q6.to_csv("report/m2_q6_unit_economics.csv", index=False)
    cn = q6[q6["is_night"]].iloc[0]
    cd = q6[~q6["is_night"]].iloc[0]
    add_ans("Q6", "Contribution margin per order (night vs day, since launch)",
            f"Night: Rs {cn.cm_per_order:,.2f} | Day: Rs {cd.cm_per_order:,.2f}",
            "Net rev (0.22*(GMV-disc)+del_fee) - rider - Rs 7 pack - store-nights*Rs 2300 / orders (896 store-nights)")

    # --- Q7 ---
    q7 = qdf(conn, "SELECT * FROM clean.v_city_night_economics ORDER BY cm_per_order ASC;")
    q7 = to_float(q7, [
        "orders_per_store_night", "aov_gmv", "avg_discount", "avg_delivery_fee",
        "avg_net_revenue", "avg_rider_cost", "avg_packaging_cost",
        "avg_night_store_cost", "cm_per_order", "cm_per_order_refund_margin_adj",
        "cm_per_order_full_refund_loss", "total_night_cm", "on_time_pct", "refund_rate_pct",
    ])
    q7.to_csv("report/m2_city_night_economics.csv", index=False)
    worst = q7.iloc[0]
    add_ans("Q7", "City with most negative contribution margin per night order",
            f"{worst.city} (Rs {worst.cm_per_order:,.2f} / night order)",
            "SELECT * FROM clean.v_city_night_economics ORDER BY cm_per_order ASC LIMIT 1;")

    # --- Q8 ---
    q8 = qdf(conn, """
        WITH cust_n AS (
            SELECT customer_id, COUNT(*) AS n_orders
            FROM clean.v_orders_enriched
            WHERE is_since_launch AND is_night
            GROUP BY customer_id
        )
        SELECT
            COUNT(*) AS customers_with_1plus_night,
            COUNT(*) FILTER (WHERE n_orders >= 2) AS customers_with_2plus_night,
            ROUND(100.0 * COUNT(*) FILTER (WHERE n_orders >= 2) / COUNT(*), 2) AS night_repeat_rate_pct,
            ROUND(AVG(n_orders), 2) AS avg_night_orders_per_night_cust
        FROM cust_n;
    """)
    q8 = to_float(q8, ["night_repeat_rate_pct", "avg_night_orders_per_night_cust"])
    add_ans("Q8", "Night repeat rate (% of night customers with >=2 night orders)",
            f"{q8.iloc[0].night_repeat_rate_pct:.2f}% ({int(q8.iloc[0].customers_with_2plus_night):,} / {int(q8.iloc[0].customers_with_1plus_night):,})",
            "COUNT(*) FILTER (WHERE n_orders >= 2) / COUNT(*) over clean.v_orders_enriched WHERE is_since_launch AND is_night")

    # --- Q10 & Q11 ---
    audit = qdf(conn, "SELECT metric, value FROM clean.dq_audit;")
    am = dict(zip(audit["metric"], audit["value"]))
    add_ans("Q10", "Duplicate order rows removed",
            f"{int(am['raw_duplicate_order_id_rows_removed_Q10']):,} (incl. 17 test overlaps; 3,685 non-test only)",
            "clean.dq_audit metric = 'raw_duplicate_order_id_rows_removed_Q10'")
    add_ans("Q11", "Raw rows with timestamps stamped in UTC",
            f"{int(am['raw_utc_stamped_rows_Q11']):,} (legacy_pos; 101,970 non-test)",
            "clean.dq_audit metric = 'raw_utc_stamped_rows_Q11'")

    # --- Q12: Experiment Dataset (ALL 42,000 assigned users, ITT) ---
    exp_df = qdf(conn, """
        WITH night_post AS (
            SELECT
                customer_id,
                COUNT(*)::int AS night_orders_post,
                SUM(gmv)::numeric(14, 2) AS night_gmv_post,
                SUM(net_revenue - rider_cost - packaging_cost)::numeric(14, 2) AS night_cm_var_post
            FROM clean.v_orders_enriched
            WHERE is_since_launch AND is_night
            GROUP BY customer_id
        ),
        day_post AS (
            SELECT customer_id, COUNT(*)::int AS day_orders_post
            FROM clean.v_orders_enriched
            WHERE is_since_launch AND NOT is_night
            GROUP BY customer_id
        ),
        day_pre AS (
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
            COALESCE(np.night_gmv_post, 0)::numeric(14, 2) AS night_gmv_post,
            COALESCE(np.night_cm_var_post, 0)::numeric(14, 2) AS night_cm_var_post,
            COALESCE(dp.day_orders_post, 0)::int AS day_orders_post,
            COALESCE(dpr.day_orders_pre, 0)::int AS day_orders_pre
        FROM clean.experiment_assignment e
        JOIN clean.customers c ON e.customer_id = c.customer_id
        LEFT JOIN night_post np ON e.customer_id = np.customer_id
        LEFT JOIN day_post dp ON e.customer_id = dp.customer_id
        LEFT JOIN day_pre dpr ON e.customer_id = dpr.customer_id;
    """)
    exp_df = to_float(exp_df, ["night_gmv_post", "night_cm_var_post"])

    fd = exp_df[exp_df["experiment_group"] == "free_delivery"]
    ct = exp_df[exp_df["experiment_group"] == "control"]

    n_fd, n_ct = len(fd), len(ct)
    mean_fd = fd["night_orders_post"].mean()
    mean_ct = ct["night_orders_post"].mean()
    abs_lift = mean_fd - mean_ct
    pct_lift = 100.0 * abs_lift / mean_ct

    add_ans("Q12", "Night orders/assigned user (free_delivery vs control) & % lift",
            f"free_delivery: {mean_fd:.4f} | control: {mean_ct:.4f} | Lift: +{pct_lift:.2f}%",
            "ITT across all 42,000 rows of clean.experiment_assignment LEFT JOIN post-launch night orders")

    # --- Extra Cuts for M3/M4 (Weekly, Hourly, Store-level) ---
    weekly = qdf(conn, """
        SELECT
            week_num,
            MIN(order_date_ist) AS week_start,
            MAX(order_date_ist) AS week_end,
            COUNT(*) AS total_orders,
            COUNT(*) FILTER (WHERE is_night) AS night_orders,
            COUNT(*) FILTER (WHERE NOT is_night) AS day_orders,
            ROUND(100.0 * COUNT(*) FILTER (WHERE is_night) / COUNT(*), 2) AS night_share_pct,
            ROUND(SUM(net_gmv), 2) AS net_gmv,
            ROUND(100.0 * COUNT(*) FILTER (WHERE is_on_time) / COUNT(*), 2) AS on_time_pct,
            ROUND(100.0 * COUNT(*) FILTER (WHERE is_night AND is_on_time)
                / NULLIF(COUNT(*) FILTER (WHERE is_night), 0), 2) AS night_on_time_pct,
            ROUND(100.0 * SUM(refund_gmv_abs) / SUM(gmv), 2) AS refund_rate_pct
        FROM clean.v_orders_enriched
        GROUP BY week_num
        ORDER BY week_num;
    """)
    weekly.to_csv("report/m2_weekly_trend.csv", index=False)

    hourly = qdf(conn, """
        SELECT
            order_hour_ist,
            is_night,
            COUNT(*) AS orders,
            ROUND(AVG(gmv), 2) AS aov_gmv,
            ROUND(AVG(rider_cost), 2) AS rider_cost,
            ROUND(AVG(delivered_minutes), 2) AS avg_deliv_min,
            ROUND(100.0 * COUNT(*) FILTER (WHERE is_on_time) / COUNT(*), 2) AS on_time_pct,
            ROUND(100.0 * SUM(refund_gmv_abs) / SUM(gmv), 2) AS refund_rate_pct
        FROM clean.v_orders_enriched
        WHERE is_since_launch
        GROUP BY order_hour_ist, is_night
        ORDER BY order_hour_ist;
    """)
    hourly.to_csv("report/m2_hourly_profile.csv", index=False)

    stores_perf = qdf(conn, """
        SELECT
            sn.store_id,
            sn.city,
            COUNT(*) AS store_nights,
            SUM(sn.delivered_orders) AS night_orders,
            ROUND(AVG(sn.delivered_orders), 2) AS avg_orders_per_night,
            ROUND(SUM(sn.net_revenue), 2) AS total_net_revenue,
            ROUND(SUM(sn.rider_cost + sn.packaging_cost), 2) AS total_var_cost,
            ROUND(SUM(sn.fixed_night_store_cost), 2) AS total_fixed_store_cost,
            ROUND(SUM(sn.store_night_cm), 2) AS total_store_night_cm,
            ROUND(SUM(sn.store_night_cm) / NULLIF(SUM(sn.delivered_orders), 0), 2) AS cm_per_night_order
        FROM clean.v_store_nights sn
        GROUP BY sn.store_id, sn.city
        ORDER BY cm_per_night_order ASC;
    """)
    stores_perf.to_csv("report/m2_store_night_performance.csv", index=False)

    # --- Sensitivity Checks (Q6 57-night grid, Q9 refund-ts attribution, Q6 breakeven orders/night) ---
    sens = qdf(conn, """
        WITH night_56 AS (
            SELECT
                COUNT(*)::numeric AS orders,
                SUM(net_revenue) AS net_rev,
                SUM(rider_cost) AS rider,
                SUM(packaging_cost) AS pack,
                SUM(refund_gmv_abs) AS ref_gmv
            FROM clean.v_orders_enriched
            WHERE is_since_launch AND is_night
        ),
        ref_by_ref_ts AS (
            SELECT
                r.is_night,
                SUM(ABS(r.gmv)) AS ref_gmv_by_ref_ts
            FROM clean.refunds r
            WHERE r.is_since_launch
            GROUP BY r.is_night
        ),
        gmv_by_night AS (
            SELECT is_night, SUM(gmv) AS gross_gmv
            FROM clean.v_orders_enriched
            WHERE is_since_launch
            GROUP BY is_night
        )
        SELECT 'Q6_Night_CM_Primary_56nights_896SN' AS check_name,
               ROUND((net_rev - rider - pack - 896*2300.0) / orders, 2) AS value,
               'Exact 16-week window (Sep 28-Nov 22), 0 zero-order store-nights' AS notes FROM night_56
        UNION ALL
        SELECT 'Q6_Night_CM_Sens_57nights_912SN',
               ROUND((net_rev - rider - pack - 912*2300.0) / orders, 2),
               'Includes 16 fake zero-order store-nights on Nov 23 (+Rs 36,800)' FROM night_56
        UNION ALL
        SELECT 'Q6_Night_CM_Sens_RefundMarginAdj',
               ROUND((net_rev - 0.22*ref_gmv - rider - pack - 896*2300.0) / orders, 2),
               'Reverses 22% goods margin on refunded GMV' FROM night_56
        UNION ALL
        SELECT 'Q6_Night_CM_Sens_FullRefundLoss',
               ROUND((net_rev - ref_gmv - rider - pack - 896*2300.0) / orders, 2),
               'Worst case: Zippto absorbs 100% of refunded GMV' FROM night_56
        UNION ALL
        SELECT 'Q9_RefundRate_Night_WrongRefundTS',
               ROUND(100.0 * rt.ref_gmv_by_ref_ts / g.gross_gmv, 2),
               'TRAP comparison using refund created_at instead of parent order'
               FROM ref_by_ref_ts rt JOIN gmv_by_night g USING (is_night) WHERE rt.is_night
        UNION ALL
        SELECT 'Q9_RefundRate_Day_WrongRefundTS',
               ROUND(100.0 * rt.ref_gmv_by_ref_ts / g.gross_gmv, 2),
               'TRAP comparison using refund created_at instead of parent order'
               FROM ref_by_ref_ts rt JOIN gmv_by_night g USING (is_night) WHERE NOT rt.is_night;
    """)
    sens.to_csv("report/m2_sensitivity_checks.csv", index=False)

    # --- Save Q1-Q12 Master Table ---
    ans_df = pd.DataFrame(answers)
    ans_df.to_csv("report/m2_answers_q1_q12.csv", index=False)

    # --- Experiment Diagnostics & Rigorous Statistical Testing ---
    print("=" * 75)
    print("OFFICIAL M2 ANSWER TABLE (Q1 - Q12)")
    print("=" * 75)
    for _, r in ans_df.iterrows():
        print(f"{r.question_id}: {r.question}\n     -> {r.answer}")

    print("\n" + "=" * 75)
    print("CITY NIGHT ECONOMICS (clean.v_city_night_economics)")
    print("=" * 75)
    print(q7.to_string(index=False))

    print("\n" + "=" * 75)
    print("Q6 UNIT ECONOMICS (NIGHT VS DAY, SINCE LAUNCH)")
    print("=" * 75)
    print(q6.to_string(index=False))

    print("\n" + "=" * 75)
    print("SENSITIVITY CHECKS (Q6 & Q9 TRAPS)")
    print("=" * 75)
    print(sens.to_string(index=False))

    print("\n" + "=" * 75)
    print("WEEK 8->10 LAUNCH INFLECTION & FULL WEEKLY TREND")
    print("=" * 75)
    print(weekly.to_string(index=False))

    print("\n" + "=" * 75)
    log_exp("Q12 EXPERIMENT STATISTICAL & ECONOMIC ANALYSIS")
    log_exp("=" * 75)

    # 1. SRM test (50/50 split)
    srm_stat, srm_p = stats.chisquare([n_fd, n_ct], f_exp=[(n_fd + n_ct) / 2, (n_fd + n_ct) / 2])
    log_exp(f"Sample sizes      : free_delivery={n_fd:,} ({100*n_fd/(n_fd+n_ct):.2f}%), control={n_ct:,} ({100*n_ct/(n_fd+n_ct):.2f}%)")
    log_exp(f"SRM (50/50 chi2)  : chi2={srm_stat:.4f}, p={srm_p:.4f} ({'PASS - No SRM' if srm_p >= 0.01 else 'WARNING - SRM detected'})")

    # 2. City balance check
    ct_city = pd.crosstab(exp_df["experiment_group"], exp_df["city"])
    c_stat, c_p, _, _ = stats.chi2_contingency(ct_city)
    log_exp(f"City balance chi2 : chi2={c_stat:.4f}, p={c_p:.4f} ({'PASS' if c_p >= 0.05 else 'CHECK'})")

    # 3. Pre-launch A/A check (day orders pre-launch)
    aa_fd, aa_ct = fd["day_orders_pre"].values, ct["day_orders_pre"].values
    aa_t, aa_p = stats.ttest_ind(aa_fd, aa_ct, equal_var=False)
    log_exp(f"Pre-launch A/A    : FD={aa_fd.mean():.4f} vs CTRL={aa_ct.mean():.4f} | Welch t={aa_t:.4f}, p={aa_p:.4f}")

    # 4. Post-launch Day cannibalization check
    dp_fd, dp_ct = fd["day_orders_post"].values, ct["day_orders_post"].values
    dp_t, dp_p = stats.ttest_ind(dp_fd, dp_ct, equal_var=False)
    dp_lift = 100.0 * (dp_fd.mean() - dp_ct.mean()) / dp_ct.mean()
    log_exp(f"Post-launch Day   : FD={dp_fd.mean():.4f} vs CTRL={dp_ct.mean():.4f} ({dp_lift:+.2f}%) | Welch t={dp_t:.4f}, p={dp_p:.4f}")

    # 5. Primary Outcome: Night orders per assigned user (ITT)
    y_fd = fd["night_orders_post"].values
    y_ct = ct["night_orders_post"].values
    t_stat, t_p = stats.ttest_ind(y_fd, y_ct, equal_var=False)
    se_diff = np.sqrt(y_fd.var(ddof=1) / n_fd + y_ct.var(ddof=1) / n_ct)
    ci_lo, ci_hi = abs_lift - 1.96 * se_diff, abs_lift + 1.96 * se_diff
    u_stat, u_p = stats.mannwhitneyu(y_fd, y_ct, alternative="two-sided")

    # Vectorized exact multinomial bootstrap (5,000 draws, <1 MB RAM)
    rng = np.random.default_rng(42)
    B = 5000
    v_fd, c_fd = np.unique(y_fd, return_counts=True)
    v_ct, c_ct = np.unique(y_ct, return_counts=True)
    boot_fd = (rng.multinomial(n_fd, c_fd / n_fd, size=B) @ v_fd) / n_fd
    boot_ct = (rng.multinomial(n_ct, c_ct / n_ct, size=B) @ v_ct) / n_ct
    boot_lift_pct = 100.0 * (boot_fd - boot_ct) / boot_ct
    bl_lo, bl_hi = np.percentile(boot_lift_pct, [2.5, 97.5])

    log_exp(f"\nPRIMARY OUTCOME — Post-launch Night Orders / Assigned User (ITT):")
    log_exp(f"  free_delivery   : {mean_fd:.4f} (total={int(y_fd.sum()):,}, sd={y_fd.std(ddof=1):.4f})")
    log_exp(f"  control         : {mean_ct:.4f} (total={int(y_ct.sum()):,}, sd={y_ct.std(ddof=1):.4f})")
    log_exp(f"  Abs difference  : {abs_lift:+.4f} orders/user (95% CI: [{ci_lo:+.4f}, {ci_hi:+.4f}])")
    log_exp(f"  Relative % lift : {pct_lift:+.2f}% (5000x Bootstrap 95% CI: [{bl_lo:+.2f}%, {bl_hi:+.2f}%])")
    log_exp(f"  Welch t-test    : t={t_stat:.4f}, p={t_p:.4e}")
    log_exp(f"  Mann-Whitney U  : U={u_stat:.1f}, p={u_p:.4e}")

    # 6. Night conversion rate (% users with >=1 night order) + two-proportion z-test
    x_fd = int((y_fd >= 1).sum())
    x_ct = int((y_ct >= 1).sum())
    p_fd, p_ct = x_fd / n_fd, x_ct / n_ct
    p_pool = (x_fd + x_ct) / (n_fd + n_ct)
    z_stat = (p_fd - p_ct) / np.sqrt(p_pool * (1 - p_pool) * (1 / n_fd + 1 / n_ct))
    z_p = 2 * stats.norm.sf(abs(z_stat))
    log_exp(f"\nCONVERSION (% users placing >=1 night order):")
    log_exp(f"  free_delivery   : {100*p_fd:.2f}% ({x_fd:,} / {n_fd:,})")
    log_exp(f"  control         : {100*p_ct:.2f}% ({x_ct:,} / {n_ct:,})")
    log_exp(f"  Abs diff / lift : {100*(p_fd-p_ct):+.2f} pp ({100*(p_fd-p_ct)/p_ct:+.2f}% rel) | z={z_stat:.4f}, p={z_p:.4e}")

    # 7. Economic impact of free delivery (variable CM before fixed store cost!)
    cm_fd = fd["night_cm_var_post"].values
    cm_ct = ct["night_cm_var_post"].values
    cm_t, cm_p = stats.ttest_ind(cm_fd, cm_ct, equal_var=False)
    tot_cm_fd = cm_fd.sum()
    tot_cm_ct = cm_ct.sum()
    ord_cm_fd = tot_cm_fd / y_fd.sum()
    ord_cm_ct = tot_cm_ct / y_ct.sum()
    log_exp(f"\nUNIT ECONOMICS OF FREE DELIVERY (variable CM = net rev - rider - pack):")
    log_exp(f"  free_delivery   : Rs {ord_cm_fd:.2f}/order | Rs {cm_fd.mean():.2f}/assigned user | total Rs {tot_cm_fd:,.2f}")
    log_exp(f"  control         : Rs {ord_cm_ct:.2f}/order | Rs {cm_ct.mean():.2f}/assigned user | total Rs {tot_cm_ct:,.2f}")
    log_exp(f"  Diff / user     : Rs {cm_fd.mean()-cm_ct.mean():+.2f} | Welch t={cm_t:.4f}, p={cm_p:.4e}")

    # 8. City-level experiment lift
    log_exp("\nCITY-LEVEL NIGHT ORDERS / USER LIFT:")
    for city, g in exp_df.groupby("city"):
        gf = g[g["experiment_group"] == "free_delivery"]["night_orders_post"]
        gc = g[g["experiment_group"] == "control"]["night_orders_post"]
        lift = 100.0 * (gf.mean() - gc.mean()) / gc.mean()
        _, cp = stats.ttest_ind(gf, gc, equal_var=False)
        log_exp(f"  {city:10s} : FD={gf.mean():.4f} | CTRL={gc.mean():.4f} | lift={lift:+.2f}% | p={cp:.4e}")

Path("report/m2_experiment_stats.txt").write_text("\n".join(exp_lines), encoding="utf-8")
print("\nSaved all M2 outputs inside report/ folder.")
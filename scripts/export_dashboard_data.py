import os
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")

OUT_DIR = ROOT_DIR / "dashboard" / "data"
OUT_DIR.mkdir(parents=True, exist_ok=True)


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


def dump_query(conn, filename, sql_str):
    res = conn.execute(text(sql_str))
    df = pd.DataFrame(res.fetchall(), columns=list(res.keys()))
    out_path = OUT_DIR / filename
    df.to_csv(out_path, index=False, encoding="utf-8")
    kb = out_path.stat().st_size / 1024
    print(f"Saved {filename:28s} | {len(df):4d} rows | {kb:6.1f} KB")
    return df


def main():
    engine = get_engine()
    with engine.connect() as conn:
        # 1. Weekly x City x Hour Band (for Overview + Unit Economics + Period/City filters)
        wc = dump_query(
            conn,
            "weekly_city_band.csv",
            """
            SELECT
                week_num::int AS week_num,
                city,
                is_night,
                is_since_launch,
                CASE
                    WHEN order_hour_ist < 4 THEN '00-04 Night'
                    WHEN order_hour_ist < 6 THEN '04-06 Early Morning'
                    WHEN order_hour_ist < 22 THEN '06-22 Day Core'
                    ELSE '22-24 Late Evening'
                END AS hour_band,
                COUNT(*)::int AS orders,
                SUM(gmv)::float8 AS gross_gmv,
                SUM(discount)::float8 AS discount,
                SUM(delivery_fee)::float8 AS delivery_fee,
                SUM(refund_gmv_abs)::float8 AS refund_gmv,
                SUM(net_gmv)::float8 AS net_gmv,
                SUM(net_revenue)::float8 AS net_revenue,
                SUM(rider_cost)::float8 AS rider_cost,
                SUM(packaging_cost)::float8 AS packaging_cost,
                COUNT(*) FILTER (WHERE is_on_time)::int AS on_time_orders,
                COUNT(*) FILTER (WHERE has_refund)::int AS refund_orders,
                SUM(delivered_minutes)::float8 AS deliv_min_sum
            FROM clean.v_orders_enriched
            GROUP BY 1, 2, 3, 4, 5
            ORDER BY 1, 2, 5;
            """,
        )

        # 2. Store-Nights daily grid (896 rows)
        sn = dump_query(
            conn,
            "store_nights.csv",
            """
            SELECT
                store_id,
                city,
                night_date,
                (((night_date - DATE '2026-08-03') / 7) + 1)::int AS week_num,
                delivered_orders::int AS delivered_orders,
                gross_gmv::float8 AS gross_gmv,
                refunded_gmv::float8 AS refunded_gmv,
                net_gmv::float8 AS net_gmv,
                net_revenue::float8 AS net_revenue,
                rider_cost::float8 AS rider_cost,
                packaging_cost::float8 AS packaging_cost,
                fixed_night_store_cost::float8 AS fixed_night_store_cost,
                store_night_cm::float8 AS store_night_cm
            FROM clean.v_store_nights
            ORDER BY night_date, store_id;
            """,
        )

        # 3. Hourly x City (post-launch)
        dump_query(
            conn,
            "hourly_city.csv",
            """
            SELECT
                city,
                order_hour_ist::int AS order_hour_ist,
                is_night,
                COUNT(*)::int AS orders,
                SUM(gmv)::float8 AS gross_gmv,
                SUM(refund_gmv_abs)::float8 AS refund_gmv,
                SUM(rider_cost)::float8 AS rider_cost,
                COUNT(*) FILTER (WHERE is_on_time)::int AS on_time_orders,
                SUM(delivered_minutes)::float8 AS deliv_min_sum
            FROM clean.v_orders_enriched
            WHERE is_since_launch
            GROUP BY 1, 2, 3
            ORDER BY 2, 1;
            """,
        )

        # 4. SLA & Refund diagnostic x City (post-launch)
        dump_query(
            conn,
            "sla_city.csv",
            """
            SELECT
                city,
                is_night,
                promised_minutes::int AS promised_minutes,
                is_on_time,
                COUNT(*)::int AS orders,
                SUM(gmv)::float8 AS gross_gmv,
                SUM(refund_gmv_abs)::float8 AS refund_gmv,
                COUNT(*) FILTER (WHERE has_refund)::int AS refund_orders,
                SUM(delivered_minutes)::float8 AS deliv_min_sum
            FROM clean.v_orders_enriched
            WHERE is_since_launch
            GROUP BY 1, 2, 3, 4
            ORDER BY 1, 2, 4;
            """,
        )

        # 5. Experiment City x Group sufficient statistics (ZERO PII, exact Welch t-test & CI)
        exp_city = dump_query(
            conn,
            "exp_city_summary.csv",
            """
            WITH np AS (
                SELECT
                    customer_id,
                    COUNT(*)::float8 AS n_ord,
                    SUM(gmv)::float8 AS n_gmv,
                    SUM(net_revenue - rider_cost - packaging_cost)::float8 AS n_cm_var
                FROM clean.v_orders_enriched
                WHERE is_since_launch AND is_night
                GROUP BY customer_id
            ),
            dp AS (
                SELECT customer_id, COUNT(*)::float8 AS d_ord_post
                FROM clean.v_orders_enriched
                WHERE is_since_launch AND NOT is_night
                GROUP BY customer_id
            ),
            dpr AS (
                SELECT customer_id, COUNT(*)::float8 AS d_ord_pre
                FROM clean.v_orders_enriched
                WHERE NOT is_since_launch
                GROUP BY customer_id
            ),
            u AS (
                SELECT
                    c.city,
                    e.experiment_group,
                    COALESCE(np.n_ord, 0.0) AS n_ord,
                    COALESCE(np.n_gmv, 0.0) AS n_gmv,
                    COALESCE(np.n_cm_var, 0.0) AS n_cm_var,
                    COALESCE(dp.d_ord_post, 0.0) AS d_ord_post,
                    COALESCE(dpr.d_ord_pre, 0.0) AS d_ord_pre
                FROM clean.experiment_assignment e
                JOIN clean.customers c ON e.customer_id = c.customer_id
                LEFT JOIN np ON e.customer_id = np.customer_id
                LEFT JOIN dp ON e.customer_id = dp.customer_id
                LEFT JOIN dpr ON e.customer_id = dpr.customer_id
            )
            SELECT
                city,
                experiment_group,
                COUNT(*)::int AS users,
                COUNT(*) FILTER (WHERE n_ord > 0)::int AS night_buyers,
                SUM(n_ord)::float8 AS sum_n_ord,
                SUM(n_ord * n_ord)::float8 AS sumsq_n_ord,
                SUM(n_gmv)::float8 AS sum_n_gmv,
                SUM(n_gmv * n_gmv)::float8 AS sumsq_n_gmv,
                SUM(n_cm_var)::float8 AS sum_n_cm_var,
                SUM(n_cm_var * n_cm_var)::float8 AS sumsq_n_cm_var,
                SUM(d_ord_post)::float8 AS sum_d_post,
                SUM(d_ord_post * d_ord_post)::float8 AS sumsq_d_post,
                SUM(d_ord_pre)::float8 AS sum_d_pre,
                SUM(d_ord_pre * d_ord_pre)::float8 AS sumsq_d_pre
            FROM u
            GROUP BY 1, 2
            ORDER BY 1, 2;
            """,
        )

        # 6. Experiment Weekly x City x Group (for live City-filtered Novelty Decay chart)
        dump_query(
            conn,
            "exp_weekly_city.csv",
            """
            WITH wk AS (
                SELECT generate_series(9, 16)::int AS week_num
            ),
            uw AS (
                SELECT
                    customer_id,
                    week_num::int AS week_num,
                    COUNT(*)::float8 AS n_ord,
                    SUM(net_revenue - rider_cost - packaging_cost)::float8 AS n_cm_var
                FROM clean.v_orders_enriched
                WHERE is_since_launch AND is_night
                GROUP BY customer_id, week_num
            ),
            grid AS (
                SELECT
                    wk.week_num,
                    c.city,
                    e.experiment_group,
                    COALESCE(uw.n_ord, 0.0) AS n_ord,
                    COALESCE(uw.n_cm_var, 0.0) AS n_cm_var
                FROM clean.experiment_assignment e
                JOIN clean.customers c ON e.customer_id = c.customer_id
                CROSS JOIN wk
                LEFT JOIN uw
                  ON uw.customer_id = e.customer_id
                 AND uw.week_num = wk.week_num
            )
            SELECT
                week_num,
                city,
                experiment_group,
                COUNT(*)::int AS users,
                SUM(n_ord)::float8 AS sum_n_ord,
                SUM(n_ord * n_ord)::float8 AS sumsq_n_ord,
                SUM(n_cm_var)::float8 AS sum_n_cm_var,
                SUM(n_cm_var * n_cm_var)::float8 AS sumsq_n_cm_var
            FROM grid
            GROUP BY 1, 2, 3
            ORDER BY 1, 2, 3;
            """,
        )

    # Sanity checks
    print("\n--- SANITY CHECKS ---")
    post_n = wc[(wc["is_since_launch"]) & (wc["is_night"])]["orders"].sum()
    print(f"Total delivered orders (W1-W16): {wc['orders'].sum():,} (expected 316,981)")
    print(f"Post-launch night orders:        {post_n:,} (expected 29,343)")
    print(f"Store-nights rows:               {len(sn):,} (expected 896)")
    print(f"Experiment users total:          {exp_city['users'].sum():,} (expected 42,000)")
    print(f"Night buyers total:              {exp_city['night_buyers'].sum():,} (expected 8,968)")


if __name__ == "__main__":
    main()
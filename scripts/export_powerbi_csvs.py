import os
import shutil
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

load_dotenv()

out_dir = Path("data/cleaned")
out_dir.mkdir(parents=True, exist_ok=True)

db_url = URL.create(
    drivername="postgresql+psycopg2",
    username=os.getenv("DB_USER", "postgres"),
    password=os.getenv("DB_PASSWORD"),
    host=os.getenv("DB_HOST", "localhost"),
    port=int(os.getenv("DB_PORT", "5432")),
    database=os.getenv("DB_NAME", "zippto_db"),
)
engine = create_engine(db_url)

queries = {
    "dim_cities.csv": """
        SELECT DISTINCT city
        FROM clean.stores
        ORDER BY city;
    """,
    "dim_stores.csv": """
        SELECT store_id, city, night_enabled
        FROM clean.stores
        ORDER BY store_id;
    """,
    "dim_date.csv": """
        SELECT
            dt::date AS date,
            (((dt::date - DATE '2026-08-03') / 7) + 1)::int AS week_num,
            (dt::date >= DATE '2026-09-28') AS is_since_launch,
            TRIM(TO_CHAR(dt::date, 'Day')) AS day_name,
            EXTRACT(ISODOW FROM dt::date)::int IN (6, 7) AS is_weekend
        FROM generate_series(DATE '2026-08-03', DATE '2026-11-22', INTERVAL '1 day') dt
        ORDER BY date;
    """,
    "dim_experiment_users.csv": """
        WITH np AS (
            SELECT
                customer_id,
                COUNT(*)::int AS night_orders_post,
                ROUND(SUM(gmv), 2) AS night_gmv_post,
                ROUND(SUM(net_revenue - rider_cost - packaging_cost), 2) AS night_cm_var_post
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
            COALESCE(np.night_gmv_post, 0.00) AS night_gmv_post,
            COALESCE(np.night_cm_var_post, 0.00) AS night_cm_var_post,
            COALESCE(dp.day_orders_post, 0)::int AS day_orders_post,
            COALESCE(dpr.day_orders_pre, 0)::int AS day_orders_pre,
            (COALESCE(np.night_orders_post, 0) >= 1) AS is_night_buyer,
            (COALESCE(np.night_orders_post, 0) >= 2) AS is_night_repeater
        FROM clean.experiment_assignment e
        JOIN clean.customers c ON e.customer_id = c.customer_id
        LEFT JOIN np ON e.customer_id = np.customer_id
        LEFT JOIN dp ON e.customer_id = dp.customer_id
        LEFT JOIN dpr ON e.customer_id = dpr.customer_id
        ORDER BY e.customer_id;
    """,
    "fact_store_nights.csv": """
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
    "fact_orders_delivered.csv": """
        SELECT
            order_id,
            customer_id,
            store_id,
            city,
            order_date_ist,
            order_hour_ist,
            week_num,
            is_night,
            is_since_launch,
            gmv,
            discount,
            delivery_fee,
            COALESCE(promo_code, 'NONE') AS promo_code,
            promised_minutes,
            delivered_minutes,
            is_on_time,
            has_refund,
            refund_gmv_abs,
            net_gmv,
            ROUND(net_revenue, 2) AS net_revenue,
            rider_cost,
            packaging_cost
        FROM clean.v_orders_enriched
        ORDER BY order_date_ist, order_id;
    """,
    "dq_audit.csv": """
        SELECT step_order, metric, value, notes
        FROM clean.dq_audit
        ORDER BY step_order;
    """,
}

with engine.connect() as conn:
    for fname, sql_str in queries.items():
        res = conn.execute(text(sql_str))
        df = pd.DataFrame(res.fetchall(), columns=list(res.keys()))
        path = out_dir / fname
        df.to_csv(path, index=False)
        size_mb = path.stat().st_size / (1024 * 1024)
        print(f"Exported {path} | {len(df):,} rows | {size_mb:.2f} MB")

ans_src = Path("report/m2_answers_q1_q12.csv")
if ans_src.exists():
    shutil.copy2(ans_src, out_dir / "answers_q1_q12.csv")
    print(f"Copied   {out_dir / 'answers_q1_q12.csv'}")

print("\nPOWER BI EXPORT COMPLETE.")
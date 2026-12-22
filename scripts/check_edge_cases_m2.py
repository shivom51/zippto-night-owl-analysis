import os

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

load_dotenv()

pd.set_option("display.max_columns", None)
pd.set_option("display.width", 220)

db_url = URL.create(
    drivername="postgresql+psycopg2",
    username=os.getenv("DB_USER", "postgres"),
    password=os.getenv("DB_PASSWORD"),
    host=os.getenv("DB_HOST", "localhost"),
    port=int(os.getenv("DB_PORT", "5432")),
    database=os.getenv("DB_NAME", "zippto_db"),
)
engine = create_engine(db_url)


def show(conn, title, sql_str):
    print(f"\n=== {title} ===")
    res = conn.execute(text(sql_str))
    df = pd.DataFrame(res.fetchall(), columns=list(res.keys()))
    print(df.to_string(index=False))


with engine.connect() as conn:
    show(conn, "1. Date/status spillover on 2026-11-21..23", """
        SELECT order_date_ist, status,
               COUNT(*) AS rows_cnt,
               COUNT(*) FILTER (WHERE is_night) AS night_rows,
               MIN(created_at_ist) AS min_ts,
               MAX(created_at_ist) AS max_ts
        FROM clean.orders_all
        WHERE order_date_ist >= DATE '2026-11-21'
        GROUP BY 1, 2
        ORDER BY 1, 2;
    """)

    show(conn, "2. Night orders on 2026-11-23 by hour & store", """
        SELECT order_hour_ist, status, COUNT(*) AS rows_cnt, COUNT(DISTINCT store_id) AS stores
        FROM clean.orders_all
        WHERE order_date_ist = DATE '2026-11-23'
        GROUP BY 1, 2
        ORDER BY 1, 2;
    """)

    show(conn, "3. Pre-launch vs post-launch night orders (delivered)", """
        SELECT is_since_launch, is_night, COUNT(*) AS delivered_orders,
               MIN(created_at_ist) AS min_ts, MAX(created_at_ist) AS max_ts
        FROM clean.orders_delivered
        GROUP BY 1, 2
        ORDER BY 1, 2;
    """)

    show(conn, "4. Night orders vs store.night_enabled (delivered, since launch)", """
        SELECT s.night_enabled, d.is_night, COUNT(*) AS delivered_orders,
               COUNT(DISTINCT s.store_id) AS stores
        FROM clean.orders_delivered d
        JOIN clean.stores s ON d.store_id = s.store_id
        WHERE d.is_since_launch
        GROUP BY 1, 2
        ORDER BY 1, 2;
    """)

    show(conn, "5. Store-nights grid: 56 days (to Nov 22) vs 57 days (to Nov 23)", """
        WITH grid56 AS (
            SELECT s.store_id, dt::date AS night_date
            FROM clean.stores s
            CROSS JOIN generate_series(DATE '2026-09-28', DATE '2026-11-22', INTERVAL '1 day') dt
            WHERE s.night_enabled
        ),
        grid57 AS (
            SELECT s.store_id, dt::date AS night_date
            FROM clean.stores s
            CROSS JOIN generate_series(DATE '2026-09-28', DATE '2026-11-23', INTERVAL '1 day') dt
            WHERE s.night_enabled
        ),
        actual AS (
            SELECT store_id, order_date_ist AS night_date, COUNT(*) AS cnt
            FROM clean.orders_delivered
            WHERE is_since_launch AND is_night
            GROUP BY 1, 2
        )
        SELECT '56_nights_to_Nov22' AS grid_type,
               COUNT(*) AS total_store_nights,
               COUNT(a.cnt) AS active_store_nights,
               COUNT(*) FILTER (WHERE a.cnt IS NULL) AS zero_order_store_nights
        FROM grid56 g LEFT JOIN actual a USING (store_id, night_date)
        UNION ALL
        SELECT '57_nights_to_Nov23',
               COUNT(*),
               COUNT(a.cnt),
               COUNT(*) FILTER (WHERE a.cnt IS NULL)
        FROM grid57 g LEFT JOIN actual a USING (store_id, night_date);
    """)

    show(conn, "6. Zero-order store-nights detail (to Nov 23)", """
        WITH grid57 AS (
            SELECT s.store_id, s.city, dt::date AS night_date
            FROM clean.stores s
            CROSS JOIN generate_series(DATE '2026-09-28', DATE '2026-11-23', INTERVAL '1 day') dt
            WHERE s.night_enabled
        ),
        actual AS (
            SELECT store_id, order_date_ist AS night_date, COUNT(*) AS cnt
            FROM clean.orders_delivered
            WHERE is_since_launch AND is_night
            GROUP BY 1, 2
        )
        SELECT g.city, COUNT(*) AS zero_order_store_nights,
               MIN(g.night_date) AS first_zero_date,
               MAX(g.night_date) AS last_zero_date
        FROM grid57 g LEFT JOIN actual a USING (store_id, night_date)
        WHERE a.cnt IS NULL
        GROUP BY 1
        ORDER BY 2 DESC;
    """)

    show(conn, "7. Delivery fee & promo_code by experiment_group x is_night (since launch, delivered)", """
        SELECT e.experiment_group, d.is_night, d.delivery_fee,
               COALESCE(d.promo_code, '<NONE>') AS promo_code,
               COUNT(*) AS orders
        FROM clean.orders_delivered d
        JOIN clean.experiment_assignment e ON d.customer_id = e.customer_id
        WHERE d.is_since_launch
        GROUP BY 1, 2, 3, 4
        ORDER BY 1, 2, 3, 4;
    """)

    show(conn, "8. Raw test orders & UTC rows breakdown by status", """
        SELECT (LOWER(TRIM(is_test)) = 'true') AS is_test,
               UPPER(TRIM(status)) AS status,
               COUNT(*) AS raw_rows,
               COUNT(DISTINCT TRIM(order_id)) AS unique_ids,
               COUNT(*) FILTER (WHERE LOWER(TRIM(source_system)) = 'legacy_pos') AS utc_rows
        FROM raw.orders
        GROUP BY 1, 2
        ORDER BY 1, 2;
    """)
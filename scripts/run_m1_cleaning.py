import os
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

load_dotenv()

pd.set_option("display.max_columns", None)
pd.set_option("display.width", 220)
pd.set_option("display.max_colwidth", 80)

db_url = URL.create(
    drivername="postgresql+psycopg2",
    username=os.getenv("DB_USER", "postgres"),
    password=os.getenv("DB_PASSWORD"),
    host=os.getenv("DB_HOST", "localhost"),
    port=int(os.getenv("DB_PORT", "5432")),
    database=os.getenv("DB_NAME", "zippto_db"),
)

engine = create_engine(db_url)
sql_path = Path("sql/01_clean_m1.sql")
sql_text = sql_path.read_text(encoding="utf-8")

# Execute pure multi-statement SQL via raw psycopg2 cursor (avoids :param parsing)
raw_conn = engine.raw_connection()
try:
    with raw_conn.cursor() as cur:
        cur.execute(sql_text)
    raw_conn.commit()
    print("SUCCESS: sql/01_clean_m1.sql executed and committed.\n")
except Exception:
    raw_conn.rollback()
    raise
finally:
    raw_conn.close()


def qdf(conn, sql_str):
    res = conn.execute(text(sql_str))
    return pd.DataFrame(res.fetchall(), columns=list(res.keys()))


with engine.connect() as conn:
    print("=== M1 DATA QUALITY AUDIT (clean.dq_audit) ===")
    audit = qdf(conn, "SELECT * FROM clean.dq_audit ORDER BY step_order;")
    print(audit.to_string(index=False))

    Path("report").mkdir(exist_ok=True)
    audit.to_csv("report/m1_cleaning_audit.csv", index=False)
    print("\nSaved: report/m1_cleaning_audit.csv")

    print("\n=== DEEP SANITY & CONFLICT CHECKS ===")

    # 1. Reconcile exact row accounting: raw - dups - unique_test = clean_all
    a_map = dict(zip(audit["metric"], audit["value"]))
    lhs = (
        a_map["raw_total_rows"]
        - a_map["raw_duplicate_order_id_rows_removed_Q10"]
        - a_map["deduped_test_order_rows_removed"]
    )
    rhs = a_map["clean_all_rows"]
    assert lhs == rhs, f"Row reconciliation failed: {lhs} != {rhs}"
    assert a_map["clean_delivered_null_delivered_min"] == 0
    assert a_map["clean_unmapped_cities"] == 0
    assert a_map["clean_distinct_cities"] == 4
    assert a_map["clean_order_store_city_mismatches"] == 0
    print(f"[PASS] Row accounting: {a_map['raw_total_rows']:,} - {a_map['raw_duplicate_order_id_rows_removed_Q10']:,} dups - {a_map['deduped_test_order_rows_removed']:,} test = {rhs:,}")

    # 2. Check if duplicate order_ids ever have conflicting business values
    dup_conflicts = qdf(conn, """
        WITH norm AS (
            SELECT
                TRIM(order_id) AS order_id,
                TRIM(customer_id) AS customer_id,
                TRIM(store_id) AS store_id,
                TRIM(rider_id) AS rider_id,
                CASE LOWER(TRIM(city))
                    WHEN 'bengaluru' THEN 'Bengaluru' WHEN 'bangalore' THEN 'Bengaluru' WHEN 'blr' THEN 'Bengaluru'
                    WHEN 'mumbai' THEN 'Mumbai' WHEN 'bombay' THEN 'Mumbai'
                    WHEN 'gurugram' THEN 'Gurugram' WHEN 'gurgaon' THEN 'Gurugram'
                    WHEN 'hyderabad' THEN 'Hyderabad' WHEN 'hyd' THEN 'Hyderabad'
                    ELSE NULL
                END AS city_clean,
                CASE
                    WHEN LOWER(TRIM(source_system)) = 'legacy_pos' OR RIGHT(TRIM(created_at), 1) = 'Z'
                        THEN (TRIM(created_at)::timestamptz AT TIME ZONE 'Asia/Kolkata')
                    ELSE TRIM(created_at)::timestamp
                END AS created_at_ist,
                UPPER(TRIM(status)) AS status,
                NULLIF(TRIM(gmv), '')::numeric(12,2) AS gmv,
                NULLIF(TRIM(discount), '')::numeric(10,2) AS discount,
                NULLIF(TRIM(delivery_fee), '')::numeric(10,2) AS delivery_fee,
                NULLIF(TRIM(promised_minutes), '')::numeric::int AS promised_minutes,
                NULLIF(TRIM(delivered_minutes), '')::numeric::int AS delivered_minutes,
                (LOWER(TRIM(is_test)) = 'true') AS is_test
            FROM raw.orders
        )
        SELECT COUNT(*) AS conflicting_dup_ids
        FROM (
            SELECT order_id
            FROM norm
            GROUP BY order_id
            HAVING COUNT(*) > 1
               AND (
                   COUNT(DISTINCT customer_id) > 1
                   OR COUNT(DISTINCT store_id) > 1
                   OR COUNT(DISTINCT rider_id) > 1
                   OR COUNT(DISTINCT city_clean) > 1
                   OR COUNT(DISTINCT created_at_ist) > 1
                   OR COUNT(DISTINCT status) > 1
                   OR COUNT(DISTINCT gmv) > 1
                   OR COUNT(DISTINCT discount) > 1
                   OR COUNT(DISTINCT delivery_fee) > 1
                   OR COUNT(DISTINCT promised_minutes) > 1
                   OR COUNT(DISTINCT COALESCE(delivered_minutes, -1)) > 1
                   OR COUNT(DISTINCT is_test) > 1
               )
        ) t;
    """)
    print(f"[INFO] Conflicting duplicate order_ids after UTC->IST & city fix: {int(dup_conflicts.iloc[0, 0]):,}")

    # 3. Check refund-to-delivered linkage & timestamp/amount alignment
    ref_check = qdf(conn, """
        SELECT
            COUNT(*) AS total_clean_refunds,
            COUNT(d.order_id) AS matched_delivered,
            COUNT(*) FILTER (WHERE ABS(r.gmv) = d.gmv) AS exact_full_gmv_refunds,
            COUNT(*) FILTER (WHERE ABS(r.gmv) <> d.gmv) AS partial_gmv_refunds,
            COUNT(*) FILTER (WHERE r.is_night <> d.is_night) AS refund_diff_night_flag,
            COUNT(*) FILTER (WHERE r.is_since_launch <> d.is_since_launch) AS refund_diff_launch_flag,
            COUNT(*) FILTER (WHERE r.created_at_ist <> d.created_at_ist) AS refund_diff_timestamp
        FROM clean.refunds r
        LEFT JOIN clean.orders_delivered d ON r.base_order_id = d.order_id;
    """)
    print("\nRefund-to-Delivered linkage check:")
    print(ref_check.to_string(index=False))

    # 4. Date range, weeks, city distribution & timezone conversion sanity check
    rng = qdf(conn, """
        SELECT
            MIN(created_at_ist) AS min_ist,
            MAX(created_at_ist) AS max_ist,
            MIN(week_num) AS min_week,
            MAX(week_num) AS max_week,
            COUNT(DISTINCT order_date_ist) AS distinct_dates_all,
            COUNT(DISTINCT order_date_ist) FILTER (WHERE is_since_launch) AS distinct_dates_since_launch
        FROM clean.orders_all;
    """)
    print("\nDate range & week check (clean.orders_all):")
    print(rng.to_string(index=False))

    # 5. Quick UTC conversion verification on known sample O0043043
    tz_check = qdf(conn, """
        SELECT order_id, source_system, created_at AS raw_ts,
               CASE
                   WHEN LOWER(TRIM(source_system)) = 'legacy_pos' OR RIGHT(TRIM(created_at), 1) = 'Z'
                       THEN (TRIM(created_at)::timestamptz AT TIME ZONE 'Asia/Kolkata')
                   ELSE TRIM(created_at)::timestamp
               END AS ist_ts
        FROM raw.orders
        WHERE TRIM(order_id) = 'O0043043';
    """)
    print("\nTimezone conversion spot-check (O0043043):")
    print(tz_check.to_string(index=False))

    # 6. Check test flag vs C_TEST_QA alignment & canonical city breakdown
    city_brk = qdf(conn, """
        SELECT city,
               COUNT(*) FILTER (WHERE status = 'DELIVERED') AS delivered,
               COUNT(*) FILTER (WHERE status = 'REFUNDED')  AS refunded,
               COUNT(*) FILTER (WHERE status = 'CANCELLED') AS cancelled
        FROM clean.orders_all
        GROUP BY city
        ORDER BY delivered DESC;
    """)
    print("\nClean orders by city & status:")
    print(city_brk.to_string(index=False))

    # 7. Check missing customers/stores/riders/experiment keys & fractional delivered_minutes
    fk_check = qdf(conn, """
        SELECT
            (SELECT COUNT(*) FROM clean.orders_all o LEFT JOIN clean.customers c ON o.customer_id = c.customer_id WHERE c.customer_id IS NULL) AS missing_cust,
            (SELECT COUNT(*) FROM clean.orders_all o LEFT JOIN clean.experiment_assignment e ON o.customer_id = e.customer_id WHERE e.customer_id IS NULL) AS missing_exp,
            (SELECT COUNT(*) FROM clean.orders_all o LEFT JOIN clean.stores s ON o.store_id = s.store_id WHERE s.store_id IS NULL) AS missing_store,
            (SELECT COUNT(*) FROM clean.orders_all o LEFT JOIN clean.riders r ON o.rider_id = r.rider_id WHERE r.rider_id IS NULL) AS missing_rider,
            (SELECT COUNT(*) FROM raw.orders WHERE delivered_minutes IS NOT NULL AND delivered_minutes::numeric <> TRUNC(delivered_minutes::numeric)) AS frac_deliv_min;
    """)
    print("\nForeign-key & numeric integrity check:")
    print(fk_check.to_string(index=False))

    print("\nALL M1 CHECKS COMPLETED.")
-- ============================================================================
-- Zippto Night Owl — M1: Data Quality Audit & Cleaning Pipeline (PostgreSQL)
-- Source schema : raw (7 tables loaded as-is from data/raw/)
-- Target schema : clean (typed, deduplicated, IST-normalized, test-free)
-- ============================================================================

CREATE SCHEMA IF NOT EXISTS clean;

DROP TABLE IF EXISTS
    clean.orders_delivered,
    clean.refunds,
    clean.orders_cancelled,
    clean.orders_all,
    clean.dq_audit,
    clean.customers,
    clean.stores,
    clean.riders,
    clean.experiment_assignment,
    clean.cost_rider_by_hour,
    clean.cost_sheet;

-- ----------------------------------------------------------------------------
-- 1. Clean Dimension & Cost Reference Tables (proper PostgreSQL data types)
-- ----------------------------------------------------------------------------
CREATE TABLE clean.customers AS
SELECT
    TRIM(customer_id)::text AS customer_id,
    TRIM(city)::text        AS city,
    signup_date::date       AS signup_date
FROM raw.customers;
ALTER TABLE clean.customers ADD PRIMARY KEY (customer_id);

CREATE TABLE clean.stores AS
SELECT
    TRIM(store_id)::text    AS store_id,
    TRIM(city)::text        AS city,
    night_enabled::boolean  AS night_enabled
FROM raw.stores;
ALTER TABLE clean.stores ADD PRIMARY KEY (store_id);

CREATE TABLE clean.riders AS
SELECT
    TRIM(rider_id)::text    AS rider_id,
    TRIM(city)::text        AS city
FROM raw.riders;
ALTER TABLE clean.riders ADD PRIMARY KEY (rider_id);

CREATE TABLE clean.experiment_assignment AS
SELECT
    TRIM(customer_id)::text      AS customer_id,
    TRIM(experiment_group)::text AS experiment_group,
    assigned_at::date            AS assigned_at
FROM raw.experiment_assignment;
ALTER TABLE clean.experiment_assignment ADD PRIMARY KEY (customer_id);

CREATE TABLE clean.cost_rider_by_hour AS
SELECT
    hour::int                             AS hour,
    rider_cost_per_order::numeric(10, 2)  AS rider_cost_per_order
FROM raw.cost_rider_by_hour;
ALTER TABLE clean.cost_rider_by_hour ADD PRIMARY KEY (hour);

CREATE TABLE clean.cost_sheet AS
SELECT
    gross_margin_on_goods::numeric(6, 4)                     AS gross_margin_on_goods,
    packaging_cost_per_order::numeric(10, 2)                 AS packaging_cost_per_order,
    night_store_cost_per_store_per_night_inr::numeric(10, 2) AS night_store_cost_per_store_per_night_inr,
    notes::text                                              AS notes
FROM raw.cost_sheet;

-- ----------------------------------------------------------------------------
-- 2. Clean Orders Table (ALL statuses, deduplicated, test orders removed)
--    - Standardizes 13 city variants -> 4 canonical cities
--    - Converts legacy_pos UTC (...Z) -> IST (Asia/Kolkata); keeps app as IST
--    - Deduplicates by order_id (prefers 'app' over 'legacy_pos' deterministically)
--    - Excludes test orders (is_test = TRUE or customer_id = 'C_TEST_QA')
--    - Keeps REFUNDED (-R) and CANCELLED rows in clean.orders_all for full audit
-- ----------------------------------------------------------------------------
CREATE TABLE clean.orders_all AS
WITH standardized AS (
    SELECT
        ctid                                                     AS raw_ctid,
        TRIM(order_id)::text                                     AS order_id,
        REGEXP_REPLACE(TRIM(order_id), '-R$', '')::text          AS base_order_id,
        TRIM(customer_id)::text                                  AS customer_id,
        TRIM(store_id)::text                                     AS store_id,
        TRIM(rider_id)::text                                     AS rider_id,
        TRIM(city)::text                                         AS city_raw,
        CASE LOWER(TRIM(city))
            WHEN 'bengaluru' THEN 'Bengaluru'
            WHEN 'bangalore' THEN 'Bengaluru'
            WHEN 'blr'       THEN 'Bengaluru'
            WHEN 'mumbai'    THEN 'Mumbai'
            WHEN 'bombay'    THEN 'Mumbai'
            WHEN 'gurugram'  THEN 'Gurugram'
            WHEN 'gurgaon'   THEN 'Gurugram'
            WHEN 'hyderabad' THEN 'Hyderabad'
            WHEN 'hyd'       THEN 'Hyderabad'
            ELSE NULL
        END::text                                                AS city,
        LOWER(TRIM(source_system))::text                         AS source_system,
        (LOWER(TRIM(source_system)) = 'legacy_pos'
            OR RIGHT(TRIM(created_at), 1) = 'Z')                 AS is_utc_raw,
        TRIM(created_at)::text                                   AS created_at_raw,
        CASE
            WHEN LOWER(TRIM(source_system)) = 'legacy_pos'
                 OR RIGHT(TRIM(created_at), 1) = 'Z'
                THEN (TRIM(created_at)::timestamptz AT TIME ZONE 'Asia/Kolkata')
            ELSE TRIM(created_at)::timestamp
        END                                                      AS created_at_ist,
        CASE
            WHEN LOWER(TRIM(source_system)) = 'legacy_pos'
                 OR RIGHT(TRIM(created_at), 1) = 'Z'
                THEN TRIM(created_at)::timestamptz
            ELSE (TRIM(created_at)::timestamp AT TIME ZONE 'Asia/Kolkata')
        END                                                      AS created_at_utc,
        UPPER(TRIM(status))::text                                AS status,
        NULLIF(TRIM(gmv), '')::numeric(12, 2)                    AS gmv,
        NULLIF(TRIM(discount), '')::numeric(10, 2)               AS discount,
        NULLIF(TRIM(delivery_fee), '')::numeric(10, 2)           AS delivery_fee,
        NULLIF(TRIM(promo_code), '')::text                       AS promo_code,
        NULLIF(TRIM(promised_minutes), '')::numeric::int         AS promised_minutes,
        NULLIF(TRIM(delivered_minutes), '')::numeric::int        AS delivered_minutes,
        (LOWER(TRIM(is_test)) = 'true'
            OR UPPER(TRIM(customer_id)) = 'C_TEST_QA')           AS is_test
    FROM raw.orders
),
deduped AS (
    SELECT
        *,
        ROW_NUMBER() OVER (
            PARTITION BY order_id
            ORDER BY
                CASE WHEN source_system = 'app' THEN 0 ELSE 1 END,
                created_at_ist ASC,
                raw_ctid ASC
        ) AS rn
    FROM standardized
)
SELECT
    order_id,
    base_order_id,
    customer_id,
    store_id,
    rider_id,
    city_raw,
    city,
    source_system,
    is_utc_raw,
    created_at_raw,
    created_at_ist,
    created_at_utc,
    created_at_ist::date                                            AS order_date_ist,
    EXTRACT(HOUR FROM created_at_ist)::int                          AS order_hour_ist,
    (EXTRACT(HOUR FROM created_at_ist)::int BETWEEN 0 AND 3)        AS is_night,
    (created_at_ist >= TIMESTAMP '2026-09-28 00:00:00')             AS is_since_launch,
    (((created_at_ist::date - DATE '2026-08-03') / 7) + 1)::int     AS week_num,
    status,
    gmv,
    discount,
    delivery_fee,
    promo_code,
    promised_minutes,
    delivered_minutes,
    is_test,
    CASE
        WHEN status = 'DELIVERED' THEN (delivered_minutes <= promised_minutes)
        ELSE NULL
    END                                                             AS is_on_time
FROM deduped
WHERE rn = 1
  AND NOT is_test;

ALTER TABLE clean.orders_all ADD PRIMARY KEY (order_id);
CREATE INDEX idx_orders_all_base_id ON clean.orders_all (base_order_id);
CREATE INDEX idx_orders_all_status  ON clean.orders_all (status);
CREATE INDEX idx_orders_all_cust    ON clean.orders_all (customer_id);
CREATE INDEX idx_orders_all_store   ON clean.orders_all (store_id);
CREATE INDEX idx_orders_all_date    ON clean.orders_all (order_date_ist);

-- ----------------------------------------------------------------------------
-- 3. Split Operational Subsets (keeps Delivered, Refunds, Cancelled separated)
-- ----------------------------------------------------------------------------
CREATE TABLE clean.orders_delivered AS
SELECT *
FROM clean.orders_all
WHERE status = 'DELIVERED';
ALTER TABLE clean.orders_delivered ADD PRIMARY KEY (order_id);
CREATE INDEX idx_ord_deliv_cust   ON clean.orders_delivered (customer_id);
CREATE INDEX idx_ord_deliv_store  ON clean.orders_delivered (store_id);
CREATE INDEX idx_ord_deliv_launch ON clean.orders_delivered (is_since_launch, is_night);

CREATE TABLE clean.refunds AS
SELECT *
FROM clean.orders_all
WHERE status = 'REFUNDED';
ALTER TABLE clean.refunds ADD PRIMARY KEY (order_id);
CREATE INDEX idx_refunds_base_id ON clean.refunds (base_order_id);

CREATE TABLE clean.orders_cancelled AS
SELECT *
FROM clean.orders_all
WHERE status = 'CANCELLED';
ALTER TABLE clean.orders_cancelled ADD PRIMARY KEY (order_id);

-- ----------------------------------------------------------------------------
-- 4. Automated Data Quality Audit Table (feeds report & Q10/Q11)
-- ----------------------------------------------------------------------------
CREATE TABLE clean.dq_audit AS
WITH raw_flags AS (
    SELECT
        TRIM(order_id) AS order_id,
        UPPER(TRIM(status)) AS status,
        TRIM(city) AS city_raw,
        CASE LOWER(TRIM(city))
            WHEN 'bengaluru' THEN 'Bengaluru'
            WHEN 'bangalore' THEN 'Bengaluru'
            WHEN 'blr'       THEN 'Bengaluru'
            WHEN 'mumbai'    THEN 'Mumbai'
            WHEN 'bombay'    THEN 'Mumbai'
            WHEN 'gurugram'  THEN 'Gurugram'
            WHEN 'gurgaon'   THEN 'Gurugram'
            WHEN 'hyderabad' THEN 'Hyderabad'
            WHEN 'hyd'       THEN 'Hyderabad'
            ELSE NULL
        END AS city_clean,
        (LOWER(TRIM(source_system)) = 'legacy_pos'
            OR RIGHT(TRIM(created_at), 1) = 'Z') AS is_utc_raw,
        (LOWER(TRIM(is_test)) = 'true'
            OR UPPER(TRIM(customer_id)) = 'C_TEST_QA') AS is_test,
        ROW_NUMBER() OVER (
            PARTITION BY TRIM(order_id)
            ORDER BY CASE WHEN LOWER(TRIM(source_system)) = 'app' THEN 0 ELSE 1 END, ctid
        ) AS rn_all,
        ROW_NUMBER() OVER (
            PARTITION BY TRIM(order_id)
            ORDER BY CASE WHEN LOWER(TRIM(source_system)) = 'app' THEN 0 ELSE 1 END, ctid
        ) AS rn_tmp
    FROM raw.orders
),
non_test_dedup AS (
    SELECT
        COUNT(*) - COUNT(DISTINCT order_id) AS dup_removed_non_test
    FROM raw_flags
    WHERE NOT is_test
)
SELECT 1 AS step_order, 'raw_total_rows'::text AS metric, COUNT(*)::bigint AS value,
       'Total rows ingested from orders.csv'::text AS notes FROM raw.orders
UNION ALL
SELECT 2, 'raw_exact_full_row_duplicates',
       COALESCE((
           SELECT SUM(cnt - 1)::bigint
           FROM (
               SELECT COUNT(*) AS cnt
               FROM raw.orders
               GROUP BY order_id, customer_id, store_id, rider_id, city, created_at,
                        source_system, status, gmv, discount, delivery_fee, promo_code,
                        promised_minutes, delivered_minutes, is_test
               HAVING COUNT(*) > 1
           ) x
       ), 0),
       'Rows identical across all 15 raw columns (subset of order_id dups)'
UNION ALL
SELECT 3, 'raw_utc_stamped_rows_Q11', COUNT(*)::bigint,
       'Raw rows with legacy_pos / trailing Z UTC timestamps (Q11)' FROM raw_flags WHERE is_utc_raw
UNION ALL
SELECT 4, 'raw_ist_stamped_rows', COUNT(*)::bigint,
       'Raw rows with app IST timestamps' FROM raw_flags WHERE NOT is_utc_raw
UNION ALL
SELECT 5, 'raw_city_variants_fixed', COUNT(*)::bigint,
       'Raw rows whose city spelling differed from canonical name' FROM raw_flags WHERE city_raw <> city_clean
UNION ALL
SELECT 6, 'raw_duplicate_order_id_rows_removed_Q10', COUNT(*)::bigint,
       'Total duplicate order_id rows removed across all raw rows (Q10)' FROM raw_flags WHERE rn_all > 1
UNION ALL
SELECT 7, 'dup_removed_delivered', COUNT(*)::bigint,
       'Duplicate rows removed with status = DELIVERED' FROM raw_flags WHERE rn_all > 1 AND status = 'DELIVERED'
UNION ALL
SELECT 8, 'dup_removed_refunded', COUNT(*)::bigint,
       'Duplicate rows removed with status = REFUNDED (-R)' FROM raw_flags WHERE rn_all > 1 AND status = 'REFUNDED'
UNION ALL
SELECT 9, 'dup_removed_cancelled', COUNT(*)::bigint,
       'Duplicate rows removed with status = CANCELLED' FROM raw_flags WHERE rn_all > 1 AND status = 'CANCELLED'
UNION ALL
SELECT 10, 'dup_removed_test_orders', COUNT(*)::bigint,
       'Duplicate rows overlapping with is_test = TRUE' FROM raw_flags WHERE rn_all > 1 AND is_test
UNION ALL
SELECT 11, 'dup_removed_non_test_only', dup_removed_non_test::bigint,
       'Duplicate order_id rows among non-test orders only' FROM non_test_dedup
UNION ALL
SELECT 12, 'raw_test_order_rows', COUNT(*)::bigint,
       'Raw rows flagged is_test = TRUE / C_TEST_QA' FROM raw_flags WHERE is_test
UNION ALL
SELECT 13, 'deduped_test_order_rows_removed', COUNT(*)::bigint,
       'Unique test order rows excluded after dedup' FROM raw_flags WHERE rn_all = 1 AND is_test
UNION ALL
SELECT 14, 'clean_all_rows', COUNT(*)::bigint,
       'clean.orders_all (deduped, non-test, all 3 statuses)' FROM clean.orders_all
UNION ALL
SELECT 15, 'clean_delivered_orders_Q1', COUNT(*)::bigint,
       'clean.orders_delivered (all 16 weeks, Q1)' FROM clean.orders_delivered
UNION ALL
SELECT 16, 'clean_refund_rows', COUNT(*)::bigint,
       'clean.refunds (-R negative rows kept for net GMV / refund rate)' FROM clean.refunds
UNION ALL
SELECT 17, 'clean_cancelled_rows', COUNT(*)::bigint,
       'clean.orders_cancelled (kept out of delivered KPIs)' FROM clean.orders_cancelled
UNION ALL
SELECT 18, 'clean_delivered_null_delivered_min', COUNT(*)::bigint,
       'Expected 0' FROM clean.orders_delivered WHERE delivered_minutes IS NULL
UNION ALL
SELECT 19, 'clean_refund_null_delivered_min', COUNT(*)::bigint,
       'All refund rows naturally have NULL delivered_minutes' FROM clean.refunds WHERE delivered_minutes IS NULL
UNION ALL
SELECT 20, 'clean_cancelled_null_delivered_min', COUNT(*)::bigint,
       'All cancelled rows naturally have NULL delivered_minutes' FROM clean.orders_cancelled WHERE delivered_minutes IS NULL
UNION ALL
SELECT 21, 'clean_unmapped_cities', COUNT(*)::bigint,
       'Expected 0' FROM clean.orders_all WHERE city IS NULL
UNION ALL
SELECT 22, 'clean_distinct_cities', COUNT(DISTINCT city)::bigint,
       'Expected 4 (Bengaluru, Mumbai, Gurugram, Hyderabad)' FROM clean.orders_all
UNION ALL
SELECT 23, 'clean_order_store_city_mismatches', COUNT(*)::bigint,
       'Expected 0 (orders.city vs stores.city)'
       FROM clean.orders_all o JOIN clean.stores s ON o.store_id = s.store_id WHERE o.city <> s.city
ORDER BY step_order;
-- ============================================================================
-- Zippto Night Owl — M2: Analytical Views & Business Metrics (PostgreSQL)
-- Definitions (from questions.md & cost_sheet.json):
--   - Night         : 00:00-03:59 IST (order_hour_ist BETWEEN 0 AND 3)
--   - Since launch  : >= 2026-09-28 00:00:00 IST through 2026-11-22 (56 days)
--   - Net Revenue   : 22% * (GMV - discount) + delivery_fee
--   - Refunds       : attributed to parent DELIVERED order via base_order_id
--   - Night store   : Rs 2,300 / night-enabled store / night (16 stores x 56 nights)
-- ============================================================================

DROP VIEW IF EXISTS
    clean.v_city_night_economics,
    clean.v_store_nights,
    clean.v_orders_enriched;

-- ----------------------------------------------------------------------------
-- 1. Order-level Enriched View (delivered orders joined with refunds & costs)
-- ----------------------------------------------------------------------------
CREATE VIEW clean.v_orders_enriched AS
WITH refunds_agg AS (
    SELECT
        base_order_id             AS order_id,
        SUM(gmv)::numeric(12, 2)  AS refund_gmv_neg,
        SUM(ABS(gmv))::numeric(12, 2) AS refund_gmv_abs,
        COUNT(*)::int             AS refund_count
    FROM clean.refunds
    GROUP BY base_order_id
),
store_night_orders AS (
    SELECT
        store_id,
        order_date_ist,
        COUNT(*)::int AS store_night_order_cnt
    FROM clean.orders_delivered
    WHERE is_since_launch AND is_night
    GROUP BY store_id, order_date_ist
)
SELECT
    d.order_id,
    d.customer_id,
    d.store_id,
    d.rider_id,
    d.city,
    s.night_enabled,
    e.experiment_group,
    d.created_at_ist,
    d.order_date_ist,
    d.order_hour_ist,
    d.week_num,
    d.is_night,
    d.is_since_launch,
    d.gmv,
    d.discount,
    d.delivery_fee,
    d.promo_code,
    d.promised_minutes,
    d.delivered_minutes,
    d.is_on_time,
    COALESCE(r.refund_count, 0) > 0                              AS has_refund,
    COALESCE(r.refund_gmv_neg, 0.00)::numeric(12, 2)             AS refund_gmv_neg,
    COALESCE(r.refund_gmv_abs, 0.00)::numeric(12, 2)             AS refund_gmv_abs,
    (d.gmv + COALESCE(r.refund_gmv_neg, 0.00))::numeric(12, 2)   AS net_gmv,
    -- Unit economics per cost_sheet.json
    (cs.gross_margin_on_goods * (d.gmv - d.discount)
        + d.delivery_fee)::numeric(12, 4)                        AS net_revenue,
    (cs.gross_margin_on_goods * (d.gmv + COALESCE(r.refund_gmv_neg, 0.00) - d.discount)
        + d.delivery_fee)::numeric(12, 4)                        AS net_revenue_refund_adj,
    cr.rider_cost_per_order::numeric(10, 2)                      AS rider_cost,
    cs.packaging_cost_per_order::numeric(10, 2)                  AS packaging_cost,
    CASE
        WHEN d.is_since_launch AND d.is_night AND s.night_enabled
            THEN (cs.night_store_cost_per_store_per_night_inr / sno.store_night_order_cnt)::numeric(12, 4)
        ELSE 0.0000
    END                                                          AS night_store_cost_alloc,
    (
        (cs.gross_margin_on_goods * (d.gmv - d.discount) + d.delivery_fee)
        - cr.rider_cost_per_order
        - cs.packaging_cost_per_order
        - CASE
              WHEN d.is_since_launch AND d.is_night AND s.night_enabled
                  THEN (cs.night_store_cost_per_store_per_night_inr / sno.store_night_order_cnt)
              ELSE 0.00
          END
    )::numeric(12, 4)                                            AS cm_total_per_order,
    (
        (cs.gross_margin_on_goods * (d.gmv + COALESCE(r.refund_gmv_neg, 0.00) - d.discount) + d.delivery_fee)
        - cr.rider_cost_per_order
        - cs.packaging_cost_per_order
        - CASE
              WHEN d.is_since_launch AND d.is_night AND s.night_enabled
                  THEN (cs.night_store_cost_per_store_per_night_inr / sno.store_night_order_cnt)
              ELSE 0.00
          END
    )::numeric(12, 4)                                            AS cm_refund_margin_adj,
    (
        (cs.gross_margin_on_goods * (d.gmv - d.discount) + d.delivery_fee)
        - cr.rider_cost_per_order
        - cs.packaging_cost_per_order
        - COALESCE(r.refund_gmv_abs, 0.00)
        - CASE
              WHEN d.is_since_launch AND d.is_night AND s.night_enabled
                  THEN (cs.night_store_cost_per_store_per_night_inr / sno.store_night_order_cnt)
              ELSE 0.00
          END
    )::numeric(12, 4)                                            AS cm_full_refund_loss
FROM clean.orders_delivered d
JOIN clean.stores s
    ON d.store_id = s.store_id
JOIN clean.experiment_assignment e
    ON d.customer_id = e.customer_id
JOIN clean.cost_rider_by_hour cr
    ON d.order_hour_ist = cr.hour
CROSS JOIN clean.cost_sheet cs
LEFT JOIN refunds_agg r
    ON d.order_id = r.order_id
LEFT JOIN store_night_orders sno
    ON d.store_id = sno.store_id
   AND d.order_date_ist = sno.order_date_ist;

-- ----------------------------------------------------------------------------
-- 2. Complete Store-Night Grid View (includes zero-order store-nights if any)
--    16 night-enabled stores x 56 nights (2026-09-28 .. 2026-11-22) = 896 rows
-- ----------------------------------------------------------------------------
CREATE VIEW clean.v_store_nights AS
WITH grid AS (
    SELECT
        s.store_id,
        s.city,
        dt::date AS night_date,
        cs.night_store_cost_per_store_per_night_inr AS fixed_night_store_cost
    FROM clean.stores s
    CROSS JOIN generate_series(DATE '2026-09-28', DATE '2026-11-22', INTERVAL '1 day') dt
    CROSS JOIN clean.cost_sheet cs
    WHERE s.night_enabled
),
ord_agg AS (
    SELECT
        store_id,
        order_date_ist AS night_date,
        COUNT(*)::int AS delivered_orders,
        SUM(gmv)::numeric(14, 2) AS gross_gmv,
        SUM(refund_gmv_abs)::numeric(14, 2) AS refunded_gmv,
        SUM(net_gmv)::numeric(14, 2) AS net_gmv,
        SUM(net_revenue)::numeric(14, 2) AS net_revenue,
        SUM(rider_cost)::numeric(14, 2) AS rider_cost,
        SUM(packaging_cost)::numeric(14, 2) AS packaging_cost
    FROM clean.v_orders_enriched
    WHERE is_since_launch AND is_night
    GROUP BY store_id, order_date_ist
)
SELECT
    g.store_id,
    g.city,
    g.night_date,
    COALESCE(o.delivered_orders, 0) AS delivered_orders,
    COALESCE(o.gross_gmv, 0.00) AS gross_gmv,
    COALESCE(o.refunded_gmv, 0.00) AS refunded_gmv,
    COALESCE(o.net_gmv, 0.00) AS net_gmv,
    COALESCE(o.net_revenue, 0.00) AS net_revenue,
    COALESCE(o.rider_cost, 0.00) AS rider_cost,
    COALESCE(o.packaging_cost, 0.00) AS packaging_cost,
    g.fixed_night_store_cost,
    (COALESCE(o.net_revenue, 0.00)
        - COALESCE(o.rider_cost, 0.00)
        - COALESCE(o.packaging_cost, 0.00)
        - g.fixed_night_store_cost)::numeric(14, 2) AS store_night_cm
FROM grid g
LEFT JOIN ord_agg o
    ON g.store_id = o.store_id
   AND g.night_date = o.night_date;

-- ----------------------------------------------------------------------------
-- 3. City-Level Night Economics Summary View (feeds Q7 & Power BI)
-- ----------------------------------------------------------------------------
CREATE VIEW clean.v_city_night_economics AS
WITH ord_city AS (
    SELECT
        city,
        COUNT(*)::int AS night_orders,
        COUNT(DISTINCT customer_id)::int AS unique_night_customers,
        ROUND(AVG(gmv), 2) AS aov_gmv,
        ROUND(AVG(discount), 2) AS avg_discount,
        ROUND(AVG(delivery_fee), 2) AS avg_delivery_fee,
        ROUND(AVG(net_revenue), 2) AS avg_net_revenue,
        ROUND(AVG(rider_cost), 2) AS avg_rider_cost,
        ROUND(AVG(packaging_cost), 2) AS avg_packaging_cost,
        ROUND(100.0 * COUNT(*) FILTER (WHERE is_on_time) / COUNT(*), 2) AS on_time_pct,
        ROUND(100.0 * SUM(refund_gmv_abs) / SUM(gmv), 2) AS refund_rate_pct,
        SUM(net_revenue)::numeric(14, 2) AS total_net_revenue,
        SUM(rider_cost)::numeric(14, 2) AS total_rider_cost,
        SUM(packaging_cost)::numeric(14, 2) AS total_packaging_cost,
        SUM(refund_gmv_abs)::numeric(14, 2) AS total_refund_gmv,
        SUM(net_revenue_refund_adj)::numeric(14, 2) AS total_net_revenue_refund_adj
    FROM clean.v_orders_enriched
    WHERE is_since_launch AND is_night
    GROUP BY city
),
sn_city AS (
    SELECT
        city,
        COUNT(*)::int AS store_nights,
        COUNT(*) FILTER (WHERE delivered_orders = 0)::int AS zero_order_store_nights,
        SUM(fixed_night_store_cost)::numeric(14, 2) AS total_night_store_cost
    FROM clean.v_store_nights
    GROUP BY city
)
SELECT
    o.city,
    o.night_orders,
    o.unique_night_customers,
    sn.store_nights,
    sn.zero_order_store_nights,
    ROUND(o.night_orders::numeric / sn.store_nights, 2) AS orders_per_store_night,
    o.aov_gmv,
    o.avg_discount,
    o.avg_delivery_fee,
    o.avg_net_revenue,
    o.avg_rider_cost,
    o.avg_packaging_cost,
    ROUND(sn.total_night_store_cost / o.night_orders, 2) AS avg_night_store_cost,
    ROUND((o.total_net_revenue - o.total_rider_cost - o.total_packaging_cost - sn.total_night_store_cost) / o.night_orders, 2) AS cm_per_order,
    ROUND((o.total_net_revenue_refund_adj - o.total_rider_cost - o.total_packaging_cost - sn.total_night_store_cost) / o.night_orders, 2) AS cm_per_order_refund_margin_adj,
    ROUND((o.total_net_revenue - o.total_rider_cost - o.total_packaging_cost - o.total_refund_gmv - sn.total_night_store_cost) / o.night_orders, 2) AS cm_per_order_full_refund_loss,
    ROUND(o.total_net_revenue - o.total_rider_cost - o.total_packaging_cost - sn.total_night_store_cost, 2) AS total_night_cm,
    o.on_time_pct,
    o.refund_rate_pct
FROM ord_city o
JOIN sn_city sn ON o.city = sn.city
ORDER BY cm_per_order ASC;
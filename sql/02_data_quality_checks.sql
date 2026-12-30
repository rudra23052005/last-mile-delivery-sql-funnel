-- =============================================================================
-- 02_data_quality_checks.sql
-- Pre-analysis data integrity, deduplication & reconciliation checks
-- =============================================================================

-- Q2.1: Table row counts & date coverage
SELECT 'channels'  AS table_name, COUNT(*) AS row_count, NULL AS min_date, NULL AS max_date FROM channels
UNION ALL
SELECT 'cities',    COUNT(*), NULL, NULL FROM cities
UNION ALL
SELECT 'customers', COUNT(*), MIN(signup_date), MAX(signup_date) FROM customers
UNION ALL
SELECT 'events_raw',COUNT(*), MIN(event_timestamp), MAX(event_timestamp) FROM events
UNION ALL
SELECT 'events_clean_view', COUNT(*), MIN(event_timestamp), MAX(event_timestamp) FROM v_clean_funnel_events
UNION ALL
SELECT 'orders',    COUNT(*), MIN(order_timestamp), MAX(order_timestamp) FROM orders;

-- Q2.2: Duplicate retry events detected per funnel stage
WITH stage_counts AS (
    SELECT
        event_name,
        COUNT(*) AS raw_events,
        COUNT(DISTINCT session_id) AS unique_sessions
    FROM events
    GROUP BY event_name
)
SELECT
    event_name,
    raw_events,
    unique_sessions,
    raw_events - unique_sessions AS duplicate_retries_removed,
    ROUND(100.0 * (raw_events - unique_sessions) / raw_events, 2) AS duplicate_pct
FROM stage_counts
ORDER BY CASE event_name
    WHEN 'enquiry_submitted'      THEN 1
    WHEN 'serviceability_checked' THEN 2
    WHEN 'quote_generated'        THEN 3
    WHEN 'pickup_scheduled'       THEN 4
    WHEN 'payment_initiated'      THEN 5
    WHEN 'purchase_completed'     THEN 6
END;

-- Q2.3: Referential integrity, price reconciliation & timestamp monotonicity audit
WITH orphan_events AS (
    SELECT COUNT(*) AS cnt
    FROM events e
    LEFT JOIN customers c ON c.customer_id = e.customer_id
    WHERE c.customer_id IS NULL
),
orphan_orders AS (
    SELECT COUNT(*) AS cnt
    FROM orders o
    LEFT JOIN events e
        ON e.session_id = o.session_id
       AND e.event_name = 'purchase_completed'
    WHERE e.event_id IS NULL
),
price_mismatches AS (
    SELECT COUNT(*) AS cnt
    FROM orders o
    JOIN v_clean_funnel_events e
        ON e.session_id = o.session_id
       AND e.event_name = 'quote_generated'
    WHERE ABS(o.order_value_inr - e.quoted_price_inr) > 0.01
),
revenue_math_errors AS (
    SELECT COUNT(*) AS cnt
    FROM orders
    WHERE ABS((order_value_inr - discount_inr) - net_revenue_inr) > 0.01
),
out_of_order_transitions AS (
    SELECT COUNT(*) AS cnt
    FROM (
        SELECT
            session_id,
            event_timestamp,
            LAG(event_timestamp) OVER (PARTITION BY session_id ORDER BY stage_order) AS prev_ts
        FROM v_clean_funnel_events
    ) t
    WHERE prev_ts IS NOT NULL AND event_timestamp < prev_ts
)
SELECT 'orphan_event_customers'   AS check_name, cnt AS issue_count, CASE WHEN cnt = 0 THEN 'PASS' ELSE 'FAIL' END AS status FROM orphan_events
UNION ALL
SELECT 'orders_without_purchase_event', cnt, CASE WHEN cnt = 0 THEN 'PASS' ELSE 'FAIL' END FROM orphan_orders
UNION ALL
SELECT 'quote_vs_order_price_mismatch', cnt, CASE WHEN cnt = 0 THEN 'PASS' ELSE 'FAIL' END FROM price_mismatches
UNION ALL
SELECT 'net_revenue_math_error',        cnt, CASE WHEN cnt = 0 THEN 'PASS' ELSE 'FAIL' END FROM revenue_math_errors
UNION ALL
SELECT 'out_of_order_stage_timestamps', cnt, CASE WHEN cnt = 0 THEN 'PASS' ELSE 'FAIL' END FROM out_of_order_transitions;

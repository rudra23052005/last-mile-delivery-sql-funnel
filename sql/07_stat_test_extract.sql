-- =============================================================================
-- 07_stat_test_extract.sql
-- Summary counts extracted directly from SQLite for hypothesis testing
-- =============================================================================

-- Q7.1: Fast Quote (<= 5 min) vs Slow Quote (> 15 min) — quote_generated -> pickup_scheduled
WITH quoted AS (
    SELECT
        session_id,
        MAX(CASE WHEN event_name = 'quote_generated'  THEN quote_response_mins END) AS quote_mins,
        MAX(CASE WHEN event_name = 'pickup_scheduled' THEN 1 ELSE 0 END) AS converted
    FROM v_clean_funnel_events
    GROUP BY session_id
    HAVING quote_mins IS NOT NULL
)
SELECT
    CASE
        WHEN quote_mins <= 5  THEN 'fast_le_5m'
        WHEN quote_mins > 15  THEN 'slow_gt_15m'
        ELSE 'mid_5_to_15m'
    END AS quote_group,
    COUNT(*) AS n_total,
    SUM(converted) AS n_converted
FROM quoted
GROUP BY quote_group
ORDER BY quote_group;

-- Q7.2: Tier 1 vs Tier 2 — End-to-End Session Conversion
WITH sessions AS (
    SELECT
        e.session_id,
        ci.city_tier,
        MAX(CASE WHEN e.event_name = 'purchase_completed' THEN 1 ELSE 0 END) AS converted
    FROM v_clean_funnel_events e
    JOIN customers c ON c.customer_id = e.customer_id
    JOIN cities ci   ON ci.city_id = c.city_id
    GROUP BY e.session_id, ci.city_tier
)
SELECT
    city_tier,
    COUNT(*) AS n_total,
    SUM(converted) AS n_converted
FROM sessions
GROUP BY city_tier
ORDER BY city_tier;

-- Q7.3: Customer Segment Contingency Table — End-to-End Conversion
WITH sessions AS (
    SELECT
        e.session_id,
        c.customer_segment,
        MAX(CASE WHEN e.event_name = 'purchase_completed' THEN 1 ELSE 0 END) AS converted
    FROM v_clean_funnel_events e
    JOIN customers c ON c.customer_id = e.customer_id
    GROUP BY e.session_id, c.customer_segment
)
SELECT
    customer_segment,
    COUNT(*) AS n_total,
    SUM(converted) AS n_converted
FROM sessions
GROUP BY customer_segment
ORDER BY customer_segment;

-- Q7.4: Device Type — Payment Initiated -> Purchase Completed
WITH sessions AS (
    SELECT
        session_id,
        MAX(CASE WHEN event_name = 'enquiry_submitted' THEN device_type END) AS device_type,
        MAX(CASE WHEN event_name = 'payment_initiated'  THEN 1 ELSE 0 END) AS reached_pay,
        MAX(CASE WHEN event_name = 'purchase_completed' THEN 1 ELSE 0 END) AS converted
    FROM v_clean_funnel_events
    GROUP BY session_id
    HAVING reached_pay = 1
)
SELECT
    device_type,
    COUNT(*) AS n_total,
    SUM(converted) AS n_converted
FROM sessions
GROUP BY device_type
ORDER BY device_type;

-- Q7.5: Acquisition Channel Contingency Table — End-to-End Conversion
WITH sessions AS (
    SELECT
        e.session_id,
        ch.channel_name,
        MAX(CASE WHEN e.event_name = 'purchase_completed' THEN 1 ELSE 0 END) AS converted
    FROM v_clean_funnel_events e
    JOIN channels ch ON ch.channel_id = e.channel_id
    GROUP BY e.session_id, ch.channel_name
)
SELECT
    channel_name,
    COUNT(*) AS n_total,
    SUM(converted) AS n_converted
FROM sessions
GROUP BY channel_name
ORDER BY channel_name;

-- Q7.6: COD vs Prepaid RTO (Return-to-Origin) Rate on Shipped Orders
SELECT
    CASE WHEN payment_method = 'COD' THEN 'COD' ELSE 'Prepaid_or_Credit' END AS pay_group,
    COUNT(*) AS n_total,
    SUM(CASE WHEN delivery_status = 'RTO' THEN 1 ELSE 0 END) AS n_rto
FROM orders
GROUP BY pay_group
ORDER BY pay_group;

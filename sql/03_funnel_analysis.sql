-- =============================================================================
-- 03_funnel_analysis.sql
-- Core Enquiry-to-Purchase Conversion Funnel & Drop-Off Analysis
-- Techniques: CTEs, window functions (LAG, FIRST_VALUE, SUM OVER), JOINs
-- =============================================================================

-- Q3.1: Overall 6-Stage Session Conversion Funnel with Step Drop-Offs
WITH stage_counts AS (
    SELECT
        stage_order,
        event_name,
        COUNT(DISTINCT session_id) AS sessions_reached
    FROM v_clean_funnel_events
    GROUP BY stage_order, event_name
),
funnel_metrics AS (
    SELECT
        stage_order,
        event_name,
        sessions_reached,
        LAG(sessions_reached) OVER (ORDER BY stage_order) AS prev_stage_sessions,
        FIRST_VALUE(sessions_reached) OVER (ORDER BY stage_order) AS top_of_funnel_sessions
    FROM stage_counts
)
SELECT
    stage_order,
    event_name AS funnel_stage,
    sessions_reached,
    COALESCE(prev_stage_sessions - sessions_reached, 0) AS dropped_from_prev,
    ROUND(
        100.0 * sessions_reached / NULLIF(prev_stage_sessions, 0), 2
    ) AS step_conversion_pct,
    ROUND(
        100.0 * (prev_stage_sessions - sessions_reached) / NULLIF(prev_stage_sessions, 0), 2
    ) AS step_drop_off_pct,
    ROUND(
        100.0 * sessions_reached / top_of_funnel_sessions, 2
    ) AS cumulative_conversion_pct,
    ROUND(
        100.0 * (prev_stage_sessions - sessions_reached)
        / NULLIF(top_of_funnel_sessions - (SELECT MIN(sessions_reached) FROM stage_counts), 0), 2
    ) AS share_of_total_dropoffs_pct
FROM funnel_metrics
ORDER BY stage_order;

-- Q3.2: Unique Customer-Level Funnel (deduplicated across repeat sessions)
WITH customer_stages AS (
    SELECT
        stage_order,
        event_name,
        COUNT(DISTINCT customer_id) AS unique_customers
    FROM v_clean_funnel_events
    GROUP BY stage_order, event_name
),
customer_funnel AS (
    SELECT
        stage_order,
        event_name,
        unique_customers,
        LAG(unique_customers) OVER (ORDER BY stage_order) AS prev_customers,
        FIRST_VALUE(unique_customers) OVER (ORDER BY stage_order) AS start_customers
    FROM customer_stages
)
SELECT
    stage_order,
    event_name AS funnel_stage,
    unique_customers,
    COALESCE(prev_customers - unique_customers, 0) AS customers_dropped,
    ROUND(100.0 * unique_customers / NULLIF(prev_customers, 0), 2) AS step_conversion_pct,
    ROUND(100.0 * unique_customers / start_customers, 2) AS cumulative_conversion_pct
FROM customer_funnel
ORDER BY stage_order;

-- Q3.3: Monthly Funnel Performance & Month-over-Month Conversion Delta
WITH session_summary AS (
    SELECT
        session_id,
        strftime('%Y-%m', MIN(event_timestamp)) AS enquiry_month,
        MAX(CASE WHEN event_name = 'serviceability_checked' THEN 1 ELSE 0 END) AS reached_serviceability,
        MAX(CASE WHEN event_name = 'quote_generated'        THEN 1 ELSE 0 END) AS reached_quote,
        MAX(CASE WHEN event_name = 'pickup_scheduled'       THEN 1 ELSE 0 END) AS reached_pickup,
        MAX(CASE WHEN event_name = 'payment_initiated'      THEN 1 ELSE 0 END) AS reached_payment,
        MAX(CASE WHEN event_name = 'purchase_completed'     THEN 1 ELSE 0 END) AS reached_purchase
    FROM v_clean_funnel_events
    GROUP BY session_id
),
monthly_agg AS (
    SELECT
        s.enquiry_month,
        COUNT(*) AS enquiries,
        SUM(s.reached_serviceability) AS serviceability_ok,
        SUM(s.reached_quote) AS quotes_sent,
        SUM(s.reached_pickup) AS pickups_scheduled,
        SUM(s.reached_payment) AS payments_initiated,
        SUM(s.reached_purchase) AS purchases,
        ROUND(100.0 * SUM(s.reached_purchase) / COUNT(*), 2) AS e2e_conv_pct,
        ROUND(100.0 * SUM(s.reached_pickup) / NULLIF(SUM(s.reached_quote), 0), 2) AS quote_to_pickup_pct,
        ROUND(COALESCE(SUM(o.net_revenue_inr), 0), 2) AS net_revenue_inr
    FROM session_summary s
    LEFT JOIN orders o ON o.session_id = s.session_id
    GROUP BY s.enquiry_month
)
SELECT
    m.enquiry_month,
    m.enquiries,
    m.quotes_sent,
    m.pickups_scheduled,
    m.purchases,
    m.quote_to_pickup_pct,
    m.e2e_conv_pct,
    ROUND(m.e2e_conv_pct - LAG(m.e2e_conv_pct) OVER (ORDER BY m.enquiry_month), 2) AS mom_conv_delta_pp,
    m.net_revenue_inr
FROM monthly_agg m
ORDER BY m.enquiry_month;

-- Q3.4: Exact Raw vs Clean Funnel Comparison (Impact of Deduplicating Retry Events)
WITH raw_counts AS (
    SELECT
        event_name,
        COUNT(*) AS raw_event_rows
    FROM events
    GROUP BY event_name
),
clean_counts AS (
    SELECT
        event_name,
        COUNT(*) AS clean_session_events
    FROM v_clean_funnel_events
    GROUP BY event_name
)
SELECT
    r.event_name,
    r.raw_event_rows,
    c.clean_session_events,
    r.raw_event_rows - c.clean_session_events AS inflated_rows_removed,
    ROUND(100.0 * (r.raw_event_rows - c.clean_session_events) / c.clean_session_events, 2) AS inflation_pct
FROM raw_counts r
JOIN clean_counts c ON c.event_name = r.event_name
ORDER BY CASE r.event_name
    WHEN 'enquiry_submitted'      THEN 1
    WHEN 'serviceability_checked' THEN 2
    WHEN 'quote_generated'        THEN 3
    WHEN 'pickup_scheduled'       THEN 4
    WHEN 'payment_initiated'      THEN 5
    WHEN 'purchase_completed'     THEN 6
END;

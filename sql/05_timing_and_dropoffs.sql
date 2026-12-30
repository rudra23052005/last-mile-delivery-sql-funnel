-- =============================================================================
-- 05_timing_and_dropoffs.sql
-- Drop-Off Reason Diagnostics, Quote SLA Impact, Velocity & Peak Hours
-- Techniques: Window functions (SUM OVER, LEAD, PERCENT_RANK), date/time math
-- =============================================================================

-- Q5.1: Top Drop-Off Reasons by Exit Funnel Stage
WITH dropouts AS (
    SELECT
        stage_order,
        event_name AS last_stage_reached,
        CASE stage_order
            WHEN 1 THEN 'enquiry -> serviceability'
            WHEN 2 THEN 'serviceability -> quote'
            WHEN 3 THEN 'quote -> pickup_scheduled'
            WHEN 4 THEN 'pickup -> payment_initiated'
            WHEN 5 THEN 'payment -> purchase'
        END AS transition_failed,
        drop_off_reason,
        COUNT(*) AS dropped_sessions
    FROM v_clean_funnel_events
    WHERE drop_off_reason IS NOT NULL
      AND stage_order < 6
    GROUP BY stage_order, event_name, drop_off_reason
)
SELECT
    stage_order,
    transition_failed,
    drop_off_reason,
    dropped_sessions,
    ROUND(100.0 * dropped_sessions / SUM(dropped_sessions) OVER (PARTITION BY stage_order), 1) AS share_of_stage_pct,
    ROUND(100.0 * dropped_sessions / SUM(dropped_sessions) OVER (), 1) AS share_of_all_dropoffs_pct
FROM dropouts
ORDER BY stage_order, dropped_sessions DESC;

-- Q5.2: Quote Response SLA Buckets vs. Quote-to-Pickup Conversion Rate
WITH quoted_sessions AS (
    SELECT
        e.session_id,
        MAX(CASE WHEN e.event_name = 'quote_generated'  THEN e.quote_response_mins END) AS quote_mins,
        MAX(CASE WHEN e.event_name = 'pickup_scheduled' THEN 1 ELSE 0 END) AS scheduled,
        MAX(CASE WHEN e.event_name = 'purchase_completed' THEN 1 ELSE 0 END) AS purchased
    FROM v_clean_funnel_events e
    GROUP BY e.session_id
    HAVING quote_mins IS NOT NULL
),
bucketed AS (
    SELECT
        CASE
            WHEN quote_mins <= 5  THEN '1. <= 5 mins (Instant)'
            WHEN quote_mins <= 15 THEN '2. 5-15 mins (Fast)'
            WHEN quote_mins <= 30 THEN '3. 15-30 mins (Slow)'
            ELSE                       '4. > 30 mins (Delayed)'
        END AS quote_sla_bucket,
        quote_mins,
        scheduled,
        purchased
    FROM quoted_sessions
)
SELECT
    quote_sla_bucket,
    COUNT(*) AS quoted_sessions,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS share_of_quotes_pct,
    ROUND(AVG(quote_mins), 1) AS avg_response_mins,
    SUM(scheduled) AS pickups_scheduled,
    ROUND(100.0 * SUM(scheduled) / COUNT(*), 2) AS quote_to_pickup_pct,
    SUM(purchased) AS purchases,
    ROUND(100.0 * SUM(purchased) / COUNT(*), 2) AS quote_to_purchase_pct
FROM bucketed
GROUP BY quote_sla_bucket
ORDER BY quote_sla_bucket;

-- Q5.3: Stage-to-Stage Transition Time (Median & P90 via Window Functions)
WITH transitions AS (
    SELECT
        session_id,
        stage_order,
        event_name AS from_stage,
        LEAD(event_name) OVER (PARTITION BY session_id ORDER BY stage_order) AS to_stage,
        ROUND(
            (julianday(LEAD(event_timestamp) OVER (PARTITION BY session_id ORDER BY stage_order))
           - julianday(event_timestamp)) * 1440.0,
            2
        ) AS mins_to_next
    FROM v_clean_funnel_events
),
ranked AS (
    SELECT
        stage_order,
        from_stage || ' -> ' || to_stage AS transition,
        mins_to_next,
        PERCENT_RANK() OVER (PARTITION BY stage_order ORDER BY mins_to_next) AS pr
    FROM transitions
    WHERE to_stage IS NOT NULL
)
SELECT
    stage_order,
    transition,
    COUNT(*) AS transitions_count,
    ROUND(AVG(mins_to_next), 2) AS avg_mins,
    ROUND(MIN(CASE WHEN pr >= 0.50 THEN mins_to_next END), 2) AS median_mins,
    ROUND(MIN(CASE WHEN pr >= 0.90 THEN mins_to_next END), 2) AS p90_mins
FROM ranked
GROUP BY stage_order, transition
ORDER BY stage_order;

-- Q5.4: Enquiry Hour-of-Day Pattern (Volume, Quote Speed & Conversion)
WITH hourly AS (
    SELECT
        e.session_id,
        CAST(strftime('%H', MIN(CASE WHEN e.event_name = 'enquiry_submitted' THEN e.event_timestamp END)) AS INTEGER) AS enquiry_hour,
        MAX(e.quote_response_mins) AS quote_mins,
        MAX(CASE WHEN e.event_name = 'purchase_completed' THEN 1 ELSE 0 END) AS purchased
    FROM v_clean_funnel_events e
    GROUP BY e.session_id
)
SELECT
    printf('%02d:00', enquiry_hour) AS hour_bucket,
    COUNT(*) AS enquiries,
    ROUND(AVG(quote_mins), 1) AS avg_quote_mins,
    SUM(purchased) AS orders,
    ROUND(100.0 * SUM(purchased) / COUNT(*), 2) AS e2e_conv_pct,
    CASE
        WHEN enquiry_hour BETWEEN 17 AND 20 THEN 'Evening Peak'
        WHEN enquiry_hour BETWEEN 9  AND 16 THEN 'Business Hours'
        ELSE 'Off-Peak'
    END AS time_window
FROM hourly
GROUP BY enquiry_hour
ORDER BY enquiry_hour;

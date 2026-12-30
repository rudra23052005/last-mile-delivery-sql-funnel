-- =============================================================================
-- 04_segment_comparison.sql
-- Multi-Dimensional Segment Comparisons: Customer Type, City/Tier, Channel, Device
-- Techniques: Multi-table JOINs, CTEs, DENSE_RANK(), SUM() OVER
-- =============================================================================

-- Q4.1: Conversion Funnel & Revenue by Customer Segment
WITH session_facts AS (
    SELECT
        e.session_id,
        e.customer_id,
        c.customer_segment,
        MAX(CASE WHEN e.event_name = 'serviceability_checked' THEN 1 ELSE 0 END) AS s_serv,
        MAX(CASE WHEN e.event_name = 'quote_generated'        THEN 1 ELSE 0 END) AS s_quote,
        MAX(CASE WHEN e.event_name = 'pickup_scheduled'       THEN 1 ELSE 0 END) AS s_pickup,
        MAX(CASE WHEN e.event_name = 'payment_initiated'      THEN 1 ELSE 0 END) AS s_pay,
        MAX(CASE WHEN e.event_name = 'purchase_completed'     THEN 1 ELSE 0 END) AS s_purch,
        MAX(e.quote_response_mins) AS quote_mins
    FROM v_clean_funnel_events e
    JOIN customers c ON c.customer_id = e.customer_id
    GROUP BY e.session_id, e.customer_id, c.customer_segment
)
SELECT
    sf.customer_segment,
    COUNT(*) AS enquiries,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS share_of_enquiries_pct,
    ROUND(100.0 * SUM(sf.s_serv)   / COUNT(*), 2) AS enq_to_serv_pct,
    ROUND(100.0 * SUM(sf.s_quote)  / NULLIF(SUM(sf.s_serv), 0), 2) AS serv_to_quote_pct,
    ROUND(100.0 * SUM(sf.s_pickup) / NULLIF(SUM(sf.s_quote), 0), 2) AS quote_to_pickup_pct,
    ROUND(100.0 * SUM(sf.s_purch)  / NULLIF(SUM(sf.s_pay), 0), 2) AS pay_to_purch_pct,
    SUM(sf.s_purch) AS orders,
    ROUND(100.0 * SUM(sf.s_purch)  / COUNT(*), 2) AS e2e_conv_pct,
    ROUND(AVG(sf.quote_mins), 1) AS avg_quote_mins,
    ROUND(AVG(o.net_revenue_inr), 0) AS aov_inr,
    ROUND(COALESCE(SUM(o.net_revenue_inr), 0), 0) AS total_net_revenue_inr,
    ROUND(100.0 * COALESCE(SUM(o.net_revenue_inr), 0) / SUM(COALESCE(SUM(o.net_revenue_inr), 0)) OVER (), 1) AS share_of_revenue_pct,
    ROUND(COALESCE(SUM(o.net_revenue_inr), 0) / COUNT(*), 0) AS revenue_per_enquiry_inr
FROM session_facts sf
LEFT JOIN orders o ON o.session_id = sf.session_id
GROUP BY sf.customer_segment
ORDER BY e2e_conv_pct DESC;

-- Q4.2: Conversion Funnel by City Tier
WITH session_facts AS (
    SELECT
        e.session_id,
        ci.city_tier,
        MAX(CASE WHEN e.event_name = 'serviceability_checked' THEN 1 ELSE 0 END) AS s_serv,
        MAX(CASE WHEN e.event_name = 'quote_generated'        THEN 1 ELSE 0 END) AS s_quote,
        MAX(CASE WHEN e.event_name = 'pickup_scheduled'       THEN 1 ELSE 0 END) AS s_pickup,
        MAX(CASE WHEN e.event_name = 'payment_initiated'      THEN 1 ELSE 0 END) AS s_pay,
        MAX(CASE WHEN e.event_name = 'purchase_completed'     THEN 1 ELSE 0 END) AS s_purch,
        MAX(e.quote_response_mins) AS quote_mins
    FROM v_clean_funnel_events e
    JOIN customers c ON c.customer_id = e.customer_id
    JOIN cities ci   ON ci.city_id = c.city_id
    GROUP BY e.session_id, ci.city_tier
)
SELECT
    sf.city_tier,
    COUNT(*) AS enquiries,
    ROUND(100.0 * SUM(sf.s_serv)   / COUNT(*), 2) AS enq_to_serv_pct,
    ROUND(100.0 * SUM(sf.s_quote)  / NULLIF(SUM(sf.s_serv), 0), 2) AS serv_to_quote_pct,
    ROUND(100.0 * SUM(sf.s_pickup) / NULLIF(SUM(sf.s_quote), 0), 2) AS quote_to_pickup_pct,
    ROUND(100.0 * SUM(sf.s_purch)  / NULLIF(SUM(sf.s_pay), 0), 2) AS pay_to_purch_pct,
    SUM(sf.s_purch) AS orders,
    ROUND(100.0 * SUM(sf.s_purch)  / COUNT(*), 2) AS e2e_conv_pct,
    ROUND(AVG(sf.quote_mins), 1) AS avg_quote_mins,
    ROUND(AVG(o.net_revenue_inr), 0) AS aov_inr,
    ROUND(COALESCE(SUM(o.net_revenue_inr), 0), 0) AS total_net_revenue_inr
FROM session_facts sf
LEFT JOIN orders o ON o.session_id = sf.session_id
GROUP BY sf.city_tier
ORDER BY sf.city_tier;

-- Q4.3: City-Level Funnel & Hub Density Ranking
WITH session_facts AS (
    SELECT
        e.session_id,
        ci.city_name,
        ci.region,
        ci.city_tier,
        ci.hub_count,
        MAX(CASE WHEN e.event_name = 'serviceability_checked' THEN 1 ELSE 0 END) AS s_serv,
        MAX(CASE WHEN e.event_name = 'quote_generated'        THEN 1 ELSE 0 END) AS s_quote,
        MAX(CASE WHEN e.event_name = 'pickup_scheduled'       THEN 1 ELSE 0 END) AS s_pickup,
        MAX(CASE WHEN e.event_name = 'purchase_completed'     THEN 1 ELSE 0 END) AS s_purch,
        MAX(e.quote_response_mins) AS quote_mins
    FROM v_clean_funnel_events e
    JOIN customers c ON c.customer_id = e.customer_id
    JOIN cities ci   ON ci.city_id = c.city_id
    GROUP BY e.session_id, ci.city_name, ci.region, ci.city_tier, ci.hub_count
)
SELECT
    DENSE_RANK() OVER (ORDER BY 1.0 * SUM(sf.s_purch) / COUNT(*) DESC) AS conv_rank,
    sf.city_name,
    sf.city_tier,
    sf.hub_count,
    COUNT(*) AS enquiries,
    ROUND(100.0 * SUM(sf.s_serv)   / COUNT(*), 2) AS serviceability_pct,
    ROUND(100.0 * SUM(sf.s_pickup) / NULLIF(SUM(sf.s_quote), 0), 2) AS quote_to_pickup_pct,
    SUM(sf.s_purch) AS orders,
    ROUND(100.0 * SUM(sf.s_purch) / COUNT(*), 2) AS e2e_conv_pct,
    ROUND(AVG(sf.quote_mins), 1) AS avg_quote_mins,
    ROUND(COALESCE(SUM(o.net_revenue_inr), 0), 0) AS net_revenue_inr
FROM session_facts sf
LEFT JOIN orders o ON o.session_id = sf.session_id
GROUP BY sf.city_name, sf.city_tier, sf.hub_count
ORDER BY conv_rank;

-- Q4.4: Acquisition Channel Efficiency & Estimated Acquisition Cost per Order
WITH session_facts AS (
    SELECT
        e.session_id,
        e.customer_id,
        ch.channel_name,
        ch.channel_group,
        ch.cac_estimate_inr,
        MAX(CASE WHEN e.event_name = 'quote_generated'    THEN 1 ELSE 0 END) AS s_quote,
        MAX(CASE WHEN e.event_name = 'pickup_scheduled'   THEN 1 ELSE 0 END) AS s_pickup,
        MAX(CASE WHEN e.event_name = 'purchase_completed' THEN 1 ELSE 0 END) AS s_purch
    FROM v_clean_funnel_events e
    JOIN channels ch ON ch.channel_id = e.channel_id
    GROUP BY e.session_id, e.customer_id, ch.channel_name, ch.channel_group, ch.cac_estimate_inr
)
SELECT
    DENSE_RANK() OVER (ORDER BY 1.0 * SUM(sf.s_purch) / COUNT(*) DESC) AS conv_rank,
    sf.channel_name,
    sf.channel_group,
    COUNT(*) AS enquiries,
    SUM(sf.s_purch) AS orders,
    ROUND(100.0 * SUM(sf.s_pickup) / NULLIF(SUM(sf.s_quote), 0), 2) AS quote_to_pickup_pct,
    ROUND(100.0 * SUM(sf.s_purch) / COUNT(*), 2) AS e2e_conv_pct,
    sf.cac_estimate_inr AS est_cac_per_lead_inr,
    ROUND((COUNT(DISTINCT sf.customer_id) * sf.cac_estimate_inr) / NULLIF(SUM(sf.s_purch), 0), 0) AS est_cost_per_order_inr,
    ROUND(COALESCE(SUM(o.net_revenue_inr), 0), 0) AS net_revenue_inr,
    ROUND(COALESCE(SUM(o.net_revenue_inr), 0) / NULLIF(COUNT(DISTINCT sf.customer_id) * sf.cac_estimate_inr, 0), 2) AS rev_to_cac_ratio
FROM session_facts sf
LEFT JOIN orders o ON o.session_id = sf.session_id
GROUP BY sf.channel_name, sf.channel_group, sf.cac_estimate_inr
ORDER BY conv_rank;

-- Q4.5: Device Type Conversion & Payment Stage Friction
WITH session_facts AS (
    SELECT
        e.session_id,
        MAX(CASE WHEN e.event_name = 'enquiry_submitted' THEN e.device_type END) AS device_type,
        MAX(CASE WHEN e.event_name = 'quote_generated'    THEN 1 ELSE 0 END) AS s_quote,
        MAX(CASE WHEN e.event_name = 'pickup_scheduled'   THEN 1 ELSE 0 END) AS s_pickup,
        MAX(CASE WHEN e.event_name = 'payment_initiated'  THEN 1 ELSE 0 END) AS s_pay,
        MAX(CASE WHEN e.event_name = 'purchase_completed' THEN 1 ELSE 0 END) AS s_purch
    FROM v_clean_funnel_events e
    GROUP BY e.session_id
)
SELECT
    sf.device_type,
    COUNT(*) AS enquiries,
    ROUND(100.0 * SUM(sf.s_pickup) / NULLIF(SUM(sf.s_quote), 0), 2) AS quote_to_pickup_pct,
    ROUND(100.0 * SUM(sf.s_pay)    / NULLIF(SUM(sf.s_pickup), 0), 2) AS pickup_to_pay_pct,
    ROUND(100.0 * SUM(sf.s_purch)  / NULLIF(SUM(sf.s_pay), 0), 2) AS pay_to_purch_pct,
    ROUND(100.0 * (SUM(sf.s_pay) - SUM(sf.s_purch)) / NULLIF(SUM(sf.s_pay), 0), 2) AS payment_dropoff_pct,
    SUM(sf.s_purch) AS orders,
    ROUND(100.0 * SUM(sf.s_purch) / COUNT(*), 2) AS e2e_conv_pct,
    ROUND(AVG(o.net_revenue_inr), 0) AS aov_inr
FROM session_facts sf
LEFT JOIN orders o ON o.session_id = sf.session_id
GROUP BY sf.device_type
ORDER BY e2e_conv_pct DESC;

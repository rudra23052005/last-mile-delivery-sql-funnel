-- =============================================================================
-- 06_cohort_and_revenue.sql
-- Repeat Behavior, Cohort Analysis, Pareto Concentration & Order Fulfillment
-- Techniques: CTEs, NTILE(), SUM() OVER cumulative windows, multi-table JOINs
-- =============================================================================

-- Q6.1: Customer Repeat Enquiry & Order Rate by Segment
WITH customer_enquiries AS (
    SELECT
        c.customer_id,
        c.customer_segment,
        COUNT(DISTINCT e.session_id) AS enquiry_sessions
    FROM customers c
    JOIN v_clean_funnel_events e ON e.customer_id = c.customer_id
    GROUP BY c.customer_id, c.customer_segment
),
customer_orders AS (
    SELECT
        customer_id,
        COUNT(order_id) AS completed_orders,
        SUM(net_revenue_inr) AS lifetime_net_rev_inr
    FROM orders
    GROUP BY customer_id
),
customer_activity AS (
    SELECT
        ce.customer_id,
        ce.customer_segment,
        ce.enquiry_sessions,
        COALESCE(co.completed_orders, 0) AS completed_orders,
        COALESCE(co.lifetime_net_rev_inr, 0) AS lifetime_net_rev_inr
    FROM customer_enquiries ce
    LEFT JOIN customer_orders co ON co.customer_id = ce.customer_id
)
SELECT
    customer_segment,
    COUNT(*) AS customers,
    ROUND(AVG(enquiry_sessions), 2) AS avg_enquiries_per_customer,
    ROUND(100.0 * SUM(CASE WHEN enquiry_sessions >= 2 THEN 1 ELSE 0 END) / COUNT(*), 1) AS repeat_enquirer_pct,
    SUM(CASE WHEN completed_orders >= 1 THEN 1 ELSE 0 END) AS buying_customers,
    ROUND(100.0 * SUM(CASE WHEN completed_orders >= 2 THEN 1 ELSE 0 END)
          / NULLIF(SUM(CASE WHEN completed_orders >= 1 THEN 1 ELSE 0 END), 0), 1) AS repeat_buyer_pct,
    ROUND(AVG(CASE WHEN completed_orders >= 1 THEN lifetime_net_rev_inr END), 0) AS avg_rev_per_buyer_inr
FROM customer_activity
GROUP BY customer_segment
ORDER BY avg_rev_per_buyer_inr DESC;

-- Q6.2: Revenue Concentration (Decile Pareto Analysis across Buying Customers)
WITH buyer_rev AS (
    SELECT
        customer_id,
        SUM(net_revenue_inr) AS cust_rev,
        COUNT(*) AS cust_orders
    FROM orders
    GROUP BY customer_id
),
deciled AS (
    SELECT
        customer_id,
        cust_rev,
        cust_orders,
        NTILE(10) OVER (ORDER BY cust_rev DESC) AS rev_decile
    FROM buyer_rev
),
agg AS (
    SELECT
        rev_decile,
        COUNT(*) AS buyers,
        SUM(cust_orders) AS orders,
        ROUND(SUM(cust_rev), 0) AS decile_revenue_inr,
        ROUND(AVG(cust_rev), 0) AS avg_buyer_rev_inr
    FROM deciled
    GROUP BY rev_decile
)
SELECT
    rev_decile,
    buyers,
    orders,
    decile_revenue_inr,
    ROUND(100.0 * decile_revenue_inr / SUM(decile_revenue_inr) OVER (), 1) AS revenue_share_pct,
    ROUND(100.0 * SUM(decile_revenue_inr) OVER (ORDER BY rev_decile ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
          / SUM(decile_revenue_inr) OVER (), 1) AS cumulative_revenue_share_pct,
    avg_buyer_rev_inr
FROM agg
ORDER BY rev_decile;

-- Q6.3: Payment Method & Delivery Fulfillment Risk (RTO / Cancellation Rates)
SELECT
    payment_method,
    COUNT(*) AS orders,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS order_share_pct,
    ROUND(AVG(net_revenue_inr), 0) AS aov_inr,
    ROUND(SUM(net_revenue_inr), 0) AS net_revenue_inr,
    ROUND(100.0 * SUM(CASE WHEN delivery_status = 'Delivered' THEN 1 ELSE 0 END) / COUNT(*), 1) AS delivered_pct,
    ROUND(100.0 * SUM(CASE WHEN delivery_status = 'Cancelled' THEN 1 ELSE 0 END) / COUNT(*), 1) AS cancelled_pct,
    ROUND(100.0 * SUM(CASE WHEN delivery_status = 'RTO'       THEN 1 ELSE 0 END) / COUNT(*), 1) AS rto_pct
FROM orders
GROUP BY payment_method
ORDER BY net_revenue_inr DESC;

-- Q6.4: Service Type Mix & Revenue Performance
SELECT
    service_type,
    COUNT(*) AS orders,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS order_share_pct,
    ROUND(AVG(distance_km), 1) AS avg_distance_km,
    ROUND(AVG(weight_kg), 1) AS avg_weight_kg,
    ROUND(AVG(net_revenue_inr), 0) AS aov_inr,
    ROUND(SUM(net_revenue_inr), 0) AS net_revenue_inr,
    ROUND(100.0 * SUM(net_revenue_inr) / SUM(SUM(net_revenue_inr)) OVER (), 1) AS revenue_share_pct
FROM orders
GROUP BY service_type
ORDER BY net_revenue_inr DESC;

-- Q6.5: Monthly Cohort Conversion & 30-Day Repeat Purchase Rate
WITH first_touch AS (
    SELECT
        c.customer_id,
        strftime('%Y-%m', c.signup_date) AS cohort_month,
        MIN(e.event_timestamp) AS first_enquiry_ts
    FROM customers c
    JOIN v_clean_funnel_events e ON e.customer_id = c.customer_id
    GROUP BY c.customer_id, strftime('%Y-%m', c.signup_date)
),
order_flags AS (
    SELECT
        ft.customer_id,
        ft.cohort_month,
        COUNT(DISTINCT o.order_id) AS total_orders,
        MAX(CASE WHEN (julianday(o.order_timestamp) - julianday(ft.first_enquiry_ts)) <= 30 THEN 1 ELSE 0 END) AS bought_within_30d,
        COALESCE(SUM(o.net_revenue_inr), 0) AS cohort_net_rev
    FROM first_touch ft
    LEFT JOIN orders o ON o.customer_id = ft.customer_id
    GROUP BY ft.customer_id, ft.cohort_month
)
SELECT
    cohort_month,
    COUNT(*) AS cohort_customers,
    SUM(bought_within_30d) AS buyers_within_30d,
    ROUND(100.0 * SUM(bought_within_30d) / COUNT(*), 2) AS conv_30d_pct,
    SUM(CASE WHEN total_orders >= 2 THEN 1 ELSE 0 END) AS repeat_buyers,
    ROUND(100.0 * SUM(CASE WHEN total_orders >= 2 THEN 1 ELSE 0 END)
          / NULLIF(SUM(CASE WHEN total_orders >= 1 THEN 1 ELSE 0 END), 0), 1) AS repeat_rate_of_buyers_pct,
    ROUND(SUM(cohort_net_rev), 0) AS total_net_revenue_inr
FROM order_flags
GROUP BY cohort_month
ORDER BY cohort_month;

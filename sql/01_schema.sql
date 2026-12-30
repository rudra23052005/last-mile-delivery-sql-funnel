-- =============================================================================
-- 01_schema.sql
-- Normalized 3NF Relational Schema for Last-Mile Delivery Conversion Funnel
-- Engine: SQLite 3.45+ (ANSI-compatible SQL; easily portable to PostgreSQL)
-- =============================================================================

PRAGMA foreign_keys = ON;

DROP VIEW IF EXISTS v_clean_funnel_events;
DROP TABLE IF EXISTS orders;
DROP TABLE IF EXISTS events;
DROP TABLE IF EXISTS customers;
DROP TABLE IF EXISTS cities;
DROP TABLE IF EXISTS channels;

-- -----------------------------------------------------------------------------
-- Dimension: Acquisition Channels
-- -----------------------------------------------------------------------------
CREATE TABLE channels (
    channel_id        INTEGER PRIMARY KEY,
    channel_name      TEXT    NOT NULL UNIQUE,
    channel_group     TEXT    NOT NULL,
    cac_estimate_inr  REAL    NOT NULL CHECK (cac_estimate_inr >= 0)
);

-- -----------------------------------------------------------------------------
-- Dimension: Service Cities & Operational Tiers
-- -----------------------------------------------------------------------------
CREATE TABLE cities (
    city_id      INTEGER PRIMARY KEY,
    city_name    TEXT    NOT NULL UNIQUE,
    region       TEXT    NOT NULL CHECK (region IN ('North', 'South', 'East', 'West', 'Central')),
    city_tier    TEXT    NOT NULL CHECK (city_tier IN ('Tier 1', 'Tier 2', 'Tier 3')),
    launch_year  INTEGER NOT NULL CHECK (launch_year BETWEEN 2015 AND 2030),
    hub_count    INTEGER NOT NULL CHECK (hub_count > 0)
);

-- -----------------------------------------------------------------------------
-- Dimension: Customers (B2B Enterprise, B2B SMB, D2C Individual)
-- -----------------------------------------------------------------------------
CREATE TABLE customers (
    customer_id       INTEGER PRIMARY KEY,
    customer_segment  TEXT    NOT NULL CHECK (customer_segment IN ('B2B_Enterprise', 'B2B_SMB', 'D2C_Individual')),
    channel_id        INTEGER NOT NULL,
    city_id           INTEGER NOT NULL,
    device_primary    TEXT    NOT NULL CHECK (device_primary IN ('Desktop', 'Mobile', 'App')),
    signup_date       TEXT    NOT NULL, -- ISO-8601 YYYY-MM-DD
    company_size      TEXT    NOT NULL,
    FOREIGN KEY (channel_id) REFERENCES channels(channel_id),
    FOREIGN KEY (city_id)    REFERENCES cities(city_id)
);

-- -----------------------------------------------------------------------------
-- Fact: Raw Funnel Event Logs
-- Captures every tap/system event across the 6-stage enquiry-to-purchase flow.
-- Raw table intentionally retains duplicate retry taps so downstream SQL
-- deduplicates via window functions (see v_clean_funnel_events).
-- -----------------------------------------------------------------------------
CREATE TABLE events (
    event_id             INTEGER PRIMARY KEY,
    session_id           TEXT    NOT NULL,
    customer_id          INTEGER NOT NULL,
    event_name           TEXT    NOT NULL CHECK (event_name IN (
                             'enquiry_submitted',
                             'serviceability_checked',
                             'quote_generated',
                             'pickup_scheduled',
                             'payment_initiated',
                             'purchase_completed'
                         )),
    event_timestamp      TEXT    NOT NULL, -- ISO-8601 YYYY-MM-DD HH:MM:SS
    device_type          TEXT    NOT NULL CHECK (device_type IN ('Desktop', 'Mobile', 'App')),
    channel_id           INTEGER NOT NULL,
    drop_off_reason      TEXT,
    quoted_price_inr     REAL    CHECK (quoted_price_inr IS NULL OR quoted_price_inr > 0),
    quote_response_mins  REAL    CHECK (quote_response_mins IS NULL OR quote_response_mins >= 0),
    distance_km          REAL    CHECK (distance_km IS NULL OR distance_km > 0),
    FOREIGN KEY (customer_id) REFERENCES customers(customer_id),
    FOREIGN KEY (channel_id)  REFERENCES channels(channel_id)
);

-- -----------------------------------------------------------------------------
-- Fact: Completed Orders (1:1 with converted sessions)
-- -----------------------------------------------------------------------------
CREATE TABLE orders (
    order_id         INTEGER PRIMARY KEY,
    customer_id      INTEGER NOT NULL,
    session_id       TEXT    NOT NULL UNIQUE,
    order_timestamp  TEXT    NOT NULL, -- ISO-8601 YYYY-MM-DD HH:MM:SS
    service_type     TEXT    NOT NULL CHECK (service_type IN ('Express_2Hr', 'Same_Day', 'Next_Day', 'Standard_48Hr')),
    payment_method   TEXT    NOT NULL CHECK (payment_method IN ('Prepaid_UPI', 'Prepaid_Card', 'Credit_Invoice', 'COD')),
    order_value_inr  REAL    NOT NULL CHECK (order_value_inr > 0),
    discount_inr     REAL    NOT NULL CHECK (discount_inr >= 0 AND discount_inr <= order_value_inr),
    net_revenue_inr  REAL    NOT NULL CHECK (net_revenue_inr >= 0),
    weight_kg        REAL    NOT NULL CHECK (weight_kg > 0),
    distance_km      REAL    NOT NULL CHECK (distance_km > 0),
    delivery_status  TEXT    NOT NULL CHECK (delivery_status IN ('Delivered', 'In_Transit', 'Cancelled', 'RTO')),
    FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
);

-- -----------------------------------------------------------------------------
-- Performance Indexes for Funnel, Cohort & Segment Queries
-- -----------------------------------------------------------------------------
CREATE INDEX idx_customers_segment_city ON customers(customer_segment, city_id);
CREATE INDEX idx_customers_channel      ON customers(channel_id);
CREATE INDEX idx_events_session_stage   ON events(session_id, event_name, event_timestamp);
CREATE INDEX idx_events_customer_ts     ON events(customer_id, event_timestamp);
CREATE INDEX idx_events_name_ts         ON events(event_name, event_timestamp);
CREATE INDEX idx_events_channel         ON events(channel_id);
CREATE INDEX idx_orders_customer_ts     ON orders(customer_id, order_timestamp);
CREATE INDEX idx_orders_status          ON orders(delivery_status);

-- -----------------------------------------------------------------------------
-- Analytical View: Deduplicated Funnel Events (First Occurrence per Stage)
-- Preserves any non-null drop_off_reason attached to the stage while removing
-- double-tap retries inside the same (session_id, event_name).
-- -----------------------------------------------------------------------------
CREATE VIEW v_clean_funnel_events AS
WITH ranked_events AS (
    SELECT
        e.*,
        CASE e.event_name
            WHEN 'enquiry_submitted'      THEN 1
            WHEN 'serviceability_checked' THEN 2
            WHEN 'quote_generated'        THEN 3
            WHEN 'pickup_scheduled'       THEN 4
            WHEN 'payment_initiated'      THEN 5
            WHEN 'purchase_completed'     THEN 6
        END AS stage_order,
        ROW_NUMBER() OVER (
            PARTITION BY e.session_id, e.event_name
            ORDER BY e.event_timestamp ASC, e.event_id ASC
        ) AS rn,
        MAX(e.drop_off_reason) OVER (
            PARTITION BY e.session_id, e.event_name
        ) AS stage_drop_off_reason
    FROM events e
)
SELECT
    event_id,
    session_id,
    customer_id,
    event_name,
    stage_order,
    event_timestamp,
    device_type,
    channel_id,
    stage_drop_off_reason AS drop_off_reason,
    quoted_price_inr,
    quote_response_mins,
    distance_km
FROM ranked_events
WHERE rn = 1;

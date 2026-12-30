# Database Schema Diagram & Data Dictionary

The database uses a **normalized 3NF relational schema** (SQLite 3.45+, ANSI-compatible and directly portable to PostgreSQL) separating static operational dimensions (`channels`, `cities`, `customers`) from high-volume event logs (`events`) and finalized transactions (`orders`).

## Entity-Relationship Diagram (Mermaid)

```mermaid
erDiagram
    CHANNELS ||--o{ CUSTOMERS : "acquires"
    CHANNELS ||--o{ EVENTS : "attributes"
    CITIES ||--o{ CUSTOMERS : "locates"
    CUSTOMERS ||--o{ EVENTS : "generates"
    CUSTOMERS ||--o{ ORDERS : "places"
    EVENTS ||--o| ORDERS : "converts_to (1:1 session)"

    CHANNELS {
        int channel_id PK
        text channel_name UK
        text channel_group
        real cac_estimate_inr
    }

    CITIES {
        int city_id PK
        text city_name UK
        text region
        text city_tier
        int launch_year
        int hub_count
    }

    CUSTOMERS {
        int customer_id PK
        text customer_segment
        int channel_id FK
        int city_id FK
        text device_primary
        text signup_date
        text company_size
    }

    EVENTS {
        int event_id PK
        text session_id
        int customer_id FK
        text event_name
        text event_timestamp
        text device_type
        int channel_id FK
        text drop_off_reason
        real quoted_price_inr
        real quote_response_mins
        real distance_km
    }

    ORDERS {
        int order_id PK
        int customer_id FK
        text session_id UK
        text order_timestamp
        text service_type
        text payment_method
        real order_value_inr
        real discount_inr
        real net_revenue_inr
        real weight_kg
        real distance_km
        text delivery_status
    }
```

## Vector Visual Diagram

![Schema Diagram](schema_diagram.svg)

---

## Design Decisions & Rationale

1. **Raw Events vs. Clean Analytical View (`v_clean_funnel_events`):**
   - Raw `events` preserves double-tap/retry logs (196 duplicates detected across `enquiry_submitted` and `payment_initiated`) for full auditability.
   - Downstream funnel queries read from `v_clean_funnel_events`, which uses `ROW_NUMBER() OVER (PARTITION BY session_id, event_name ORDER BY event_timestamp, event_id)` to keep the first occurrence per stage while preserving any non-null `drop_off_reason` via `MAX(...) OVER (...)`.
2. **Strict Data Integrity Constraints:**
   - `PRAGMA foreign_keys = ON` enforced during load and verified with `PRAGMA foreign_key_check`.
   - `CHECK` constraints enforce valid enums (`customer_segment`, `city_tier`, `event_name`, `device_type`, `service_type`, `payment_method`, `delivery_status`) and numeric bounds (`order_value_inr > 0`, `0 <= discount_inr <= order_value_inr`, `hub_count > 0`).
   - `UNIQUE (session_id)` on `orders` prevents double-counting revenue for a single enquiry session.
3. **Indexing Strategy:**
   - Composite indexes on `events(session_id, event_name, event_timestamp)` accelerate funnel deduplication and `LAG`/`LEAD` timing queries.
   - `events(customer_id, event_timestamp)`, `orders(customer_id, order_timestamp)`, and `customers(customer_segment, city_id)` speed up cohort, repeat-buyer, and segment-comparison joins.

---

## Data Dictionary

| Table | Column | Type | Constraint | Description |
|---|---|---|---|---|
| `channels` | `channel_id` | INTEGER | PK | Unique acquisition channel identifier |
| `channels` | `channel_name` | TEXT | NOT NULL, UNIQUE | Channel label (e.g., Organic Search, Partner API) |
| `channels` | `channel_group` | TEXT | NOT NULL | High-level channel category |
| `channels` | `cac_estimate_inr` | REAL | NOT NULL, >= 0 | Estimated acquisition cost per lead (INR) |
| `cities` | `city_id` | INTEGER | PK | Unique city identifier |
| `cities` | `city_name` | TEXT | NOT NULL, UNIQUE | Service city name |
| `cities` | `region` | TEXT | CHECK | Geographic region (North, South, East, West, Central) |
| `cities` | `city_tier` | TEXT | CHECK | City classification (Tier 1, Tier 2, Tier 3) |
| `cities` | `launch_year` | INTEGER | CHECK 2015–2030 | Year operations launched in city |
| `cities` | `hub_count` | INTEGER | CHECK > 0 | Active last-mile dispatch hubs |
| `customers` | `customer_id` | INTEGER | PK | Unique customer/account identifier |
| `customers` | `customer_segment` | TEXT | CHECK | `B2B_Enterprise`, `B2B_SMB`, or `D2C_Individual` |
| `customers` | `channel_id` | INTEGER | FK → `channels` | First-touch acquisition channel |
| `customers` | `city_id` | INTEGER | FK → `cities` | Primary operating city |
| `customers` | `device_primary` | TEXT | CHECK | `Desktop`, `Mobile`, or `App` |
| `customers` | `signup_date` | TEXT | NOT NULL | ISO-8601 date of first enquiry (`YYYY-MM-DD`) |
| `customers` | `company_size` | TEXT | NOT NULL | Employee band (`Individual`, `1-10`, …, `1000+`) |
| `events` | `event_id` | INTEGER | PK | Unique raw event identifier |
| `events` | `session_id` | TEXT | NOT NULL | Single enquiry-to-purchase attempt identifier |
| `events` | `customer_id` | INTEGER | FK → `customers` | Account performing the event |
| `events` | `event_name` | TEXT | CHECK | One of the 6 funnel stages |
| `events` | `event_timestamp` | TEXT | NOT NULL | ISO-8601 event timestamp |
| `events` | `device_type` | TEXT | CHECK | Device used in this session |
| `events` | `channel_id` | INTEGER | FK → `channels` | Session attribution channel |
| `events` | `drop_off_reason` | TEXT | Nullable | Reason recorded on the last stage before exit |
| `events` | `quoted_price_inr` | REAL | Nullable, > 0 | Quoted delivery fee (INR) |
| `events` | `quote_response_mins` | REAL | Nullable, >= 0 | Minutes from serviceability check to quote delivery |
| `events` | `distance_km` | REAL | Nullable, > 0 | Route distance for the enquiry |
| `orders` | `order_id` | INTEGER | PK | Unique completed order identifier |
| `orders` | `customer_id` | INTEGER | FK → `customers` | Purchasing customer |
| `orders` | `session_id` | TEXT | NOT NULL, UNIQUE | Originating funnel session |
| `orders` | `order_timestamp` | TEXT | NOT NULL | Booking confirmation timestamp |
| `orders` | `service_type` | TEXT | CHECK | `Express_2Hr`, `Same_Day`, `Next_Day`, `Standard_48Hr` |
| `orders` | `payment_method` | TEXT | CHECK | `Prepaid_UPI`, `Prepaid_Card`, `Credit_Invoice`, `COD` |
| `orders` | `order_value_inr` | REAL | NOT NULL, > 0 | Gross quoted order price (INR) |
| `orders` | `discount_inr` | REAL | CHECK 0..gross | Promotional/contract discount applied (INR) |
| `orders` | `net_revenue_inr` | REAL | NOT NULL, >= 0 | Net realized revenue (`order_value_inr - discount_inr`) |
| `orders` | `weight_kg` | REAL | NOT NULL, > 0 | Parcel weight in kg |
| `orders` | `distance_km` | REAL | NOT NULL, > 0 | Delivery distance in km |
| `orders` | `delivery_status` | TEXT | CHECK | `Delivered`, `In_Transit`, `Cancelled`, or `RTO` |

*See `sql/01_schema.sql` for exact DDL statements.*

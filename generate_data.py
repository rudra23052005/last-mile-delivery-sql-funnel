#!/usr/bin/env python3
"""
Generate a realistic, reproducible synthetic event-log dataset for a
last-mile delivery company's enquiry-to-purchase conversion funnel.

Outputs CSV files under ./data/:
  - channels.csv
  - cities.csv
  - customers.csv
  - events.csv
  - orders.csv

Seeded for full reproducibility (SEED = 42).
Date range: 2026-07-01 to 2026-12-31 (6 months).
"""

from __future__ import annotations

import csv
import math
import os
import random
from datetime import datetime, timedelta
from pathlib import Path

SEED = 42
START_DATE = datetime(2026, 7, 1, 0, 0, 0)
END_DATE = datetime(2026, 12, 31, 23, 59, 59)
NUM_CUSTOMERS = 6200

OUT_DIR = Path(__file__).resolve().parent / "data"

CHANNELS = [
    # channel_id, channel_name, channel_group, cac_estimate_inr, weight
    (1, "Organic Search", "Inbound", 240, 0.23),
    (2, "Paid Search", "Paid Digital", 680, 0.20),
    (3, "Meta Ads", "Paid Social", 590, 0.22),
    (4, "Referral", "Organic Advocacy", 180, 0.13),
    (5, "Field Sales", "Outbound B2B", 1450, 0.11),
    (6, "Partner API", "Ecosystem", 320, 0.11),
]

CITIES = [
    # city_id, city_name, region, city_tier, launch_year, hub_count, weight
    (1, "Mumbai", "West", "Tier 1", 2020, 18, 0.19),
    (2, "Delhi NCR", "North", "Tier 1", 2020, 21, 0.18),
    (3, "Bengaluru", "South", "Tier 1", 2021, 16, 0.17),
    (4, "Hyderabad", "South", "Tier 1", 2021, 12, 0.11),
    (5, "Chennai", "South", "Tier 1", 2022, 10, 0.09),
    (6, "Pune", "West", "Tier 2", 2022, 7, 0.10),
    (7, "Ahmedabad", "West", "Tier 2", 2023, 6, 0.08),
    (8, "Jaipur", "North", "Tier 2", 2024, 4, 0.08),
]

FUNNEL_STAGES = [
    "enquiry_submitted",
    "serviceability_checked",
    "quote_generated",
    "pickup_scheduled",
    "payment_initiated",
    "purchase_completed",
]


def clamp(val: float, lo: float = 0.02, hi: float = 0.98) -> float:
    return max(lo, min(hi, val))


def weighted_choice(rng: random.Random, items: list, weights: list[float]):
    return rng.choices(items, weights=weights, k=1)[0]


def sample_enquiry_time(rng: random.Random) -> datetime:
    """Bias enquiries toward business hours (09:00-20:00) and weekdays."""
    total_days = (END_DATE - START_DATE).days + 1
    while True:
        day_offset = rng.randrange(total_days)
        dt = START_DATE + timedelta(days=day_offset)
        # Slightly lower volume on weekends
        if dt.weekday() >= 5 and rng.random() < 0.35:
            continue
        hour_weights = [
            0.3, 0.2, 0.1, 0.1, 0.2, 0.4,   # 00-05
            1.0, 2.2, 4.0, 7.0, 8.5, 8.8,   # 06-11
            7.2, 6.8, 7.8, 8.6, 8.2, 6.9,   # 12-17
            5.5, 4.2, 2.9, 1.8, 1.0, 0.5,   # 18-23
        ]
        hour = weighted_choice(rng, list(range(24)), hour_weights)
        minute = rng.randrange(60)
        second = rng.randrange(60)
        return dt.replace(hour=hour, minute=minute, second=second)


def pick_channel_for_segment(rng: random.Random, segment: str) -> int:
    if segment == "B2B_Enterprise":
        weights = [0.12, 0.12, 0.04, 0.16, 0.32, 0.24]
    elif segment == "B2B_SMB":
        weights = [0.24, 0.24, 0.16, 0.14, 0.10, 0.12]
    else:  # D2C_Individual
        weights = [0.25, 0.21, 0.34, 0.12, 0.01, 0.07]
    return weighted_choice(rng, [c[0] for c in CHANNELS], weights)


def pick_device_for_segment(rng: random.Random, segment: str) -> str:
    if segment == "B2B_Enterprise":
        return weighted_choice(rng, ["Desktop", "Mobile", "App"], [0.68, 0.18, 0.14])
    if segment == "B2B_SMB":
        return weighted_choice(rng, ["Desktop", "Mobile", "App"], [0.40, 0.36, 0.24])
    return weighted_choice(rng, ["Desktop", "Mobile", "App"], [0.16, 0.56, 0.28])


def sample_quote_response_mins(
    rng: random.Random, city_tier: str, segment: str, channel_name: str, dt: datetime
) -> float:
    """Fast automated quotes vs slower manual/peak-hour quotes."""
    # Partner API and App are fast; Field Sales / Tier 2 / peak hours slower
    base_mu = 1.65  # lognormal scale
    if channel_name == "Partner API":
        base_mu -= 0.75
    elif channel_name == "Field Sales":
        base_mu += 0.45
    if city_tier == "Tier 2":
        base_mu += 0.42
    if segment == "B2B_Enterprise":
        base_mu -= 0.15
    if 17 <= dt.hour <= 20:
        base_mu += 0.25
    mins = math.exp(rng.gauss(base_mu, 0.85))
    return round(max(0.5, min(180.0, mins)), 1)


def stage_probabilities(
    segment: str,
    city_tier: str,
    channel_name: str,
    device: str,
    quote_mins: float,
    month: int,
) -> dict[str, float]:
    """Return realistic conditional conversion probabilities per step."""
    # Base conditional step probabilities:
    # enquiry -> serviceability -> quote -> pickup_scheduled -> payment_initiated -> purchase_completed
    p_serv = 0.90
    p_quote = 0.86
    p_sched = 0.54
    p_pay_init = 0.80
    p_purchase = 0.77

    # Subtle seasonal uplift in Q4 festive peak (Oct-Nov) + operational improvement in Dec
    if month in (10, 11):
        p_sched += 0.03
        p_purchase += 0.02
    elif month == 12:
        p_serv += 0.01
        p_quote += 0.02

    # City tier effect: Tier 2 has weaker pincode coverage & hub density
    if city_tier == "Tier 2":
        p_serv -= 0.11
        p_quote -= 0.06
        p_sched -= 0.05
        p_purchase -= 0.03

    # Segment effect
    if segment == "B2B_Enterprise":
        p_serv += 0.04
        p_quote += 0.05
        p_sched += 0.12
        p_pay_init += 0.09
        p_purchase += 0.09
    elif segment == "B2B_SMB":
        p_serv += 0.01
        p_quote += 0.01
        p_sched += 0.02
        p_pay_init += 0.02
        p_purchase += 0.01
    else:  # D2C_Individual
        p_sched -= 0.09
        p_pay_init -= 0.06
        p_purchase -= 0.06

    # Channel quality effect
    channel_adj = {
        "Partner API": (0.04, 0.05, 0.10, 0.06, 0.05),
        "Referral": (0.02, 0.02, 0.08, 0.04, 0.04),
        "Field Sales": (0.03, 0.03, 0.07, 0.05, 0.05),
        "Organic Search": (0.01, 0.01, 0.02, 0.01, 0.01),
        "Paid Search": (0.00, 0.00, -0.02, -0.01, -0.01),
        "Meta Ads": (-0.03, -0.04, -0.10, -0.06, -0.06),
    }
    ds, dq, dsc, dpi, dpu = channel_adj[channel_name]
    p_serv += ds
    p_quote += dq
    p_sched += dsc
    p_pay_init += dpi
    p_purchase += dpu

    # Device friction: Mobile web suffers more checkout/payment drop-off
    if device == "Mobile":
        p_sched -= 0.03
        p_pay_init -= 0.04
        p_purchase -= 0.09
    elif device == "App":
        p_sched += 0.02
        p_pay_init += 0.02
        p_purchase += 0.03
    elif device == "Desktop":
        p_purchase += 0.03

    # Quote SLA latency effect (strong, realistic causal-like signal for stat test)
    if quote_mins <= 5.0:
        p_sched += 0.14
    elif quote_mins <= 15.0:
        p_sched += 0.02
    elif quote_mins <= 30.0:
        p_sched -= 0.12
    else:
        p_sched -= 0.22

    return {
        "serviceability_checked": clamp(p_serv, 0.55, 0.985),
        "quote_generated": clamp(p_quote, 0.50, 0.985),
        "pickup_scheduled": clamp(p_sched, 0.12, 0.92),
        "payment_initiated": clamp(p_pay_init, 0.45, 0.97),
        "purchase_completed": clamp(p_purchase, 0.35, 0.96),
    }


def pick_drop_reason(rng: random.Random, failed_stage: str, quote_mins: float, city_tier: str, device: str) -> str:
    if failed_stage == "serviceability_checked":
        if city_tier == "Tier 2":
            return weighted_choice(rng, ["pincode_unserviceable", "route_capacity_full", "abandoned_no_reason"], [0.64, 0.22, 0.14])
        return weighted_choice(rng, ["pincode_unserviceable", "route_capacity_full", "abandoned_no_reason"], [0.42, 0.33, 0.25])
    if failed_stage == "quote_generated":
        return weighted_choice(rng, ["quote_system_timeout", "incomplete_package_details", "abandoned_no_reason"], [0.40, 0.38, 0.22])
    if failed_stage == "pickup_scheduled":
        if quote_mins > 15.0:
            return weighted_choice(rng, ["slow_quote_response", "quote_too_expensive", "competitor_chosen", "no_same_day_slot", "abandoned_no_reason"], [0.42, 0.26, 0.14, 0.10, 0.08])
        return weighted_choice(rng, ["quote_too_expensive", "competitor_chosen", "no_same_day_slot", "abandoned_no_reason", "slow_quote_response"], [0.38, 0.24, 0.18, 0.15, 0.05])
    if failed_stage == "payment_initiated":
        return weighted_choice(rng, ["cod_unavailable", "checkout_form_friction", "abandoned_no_reason"], [0.36, 0.34, 0.30])
    # failed payment_initiated -> purchase_completed
    if device == "Mobile":
        return weighted_choice(rng, ["payment_failure", "upi_timeout", "cod_unavailable", "abandoned_no_reason"], [0.34, 0.36, 0.14, 0.16])
    return weighted_choice(rng, ["payment_failure", "approval_pending", "upi_timeout", "abandoned_no_reason"], [0.32, 0.30, 0.18, 0.20])


def compute_order_metrics(
    rng: random.Random, segment: str, city_tier: str, distance_km: float, weight_kg: float
):
    if segment == "B2B_Enterprise":
        service_type = weighted_choice(rng, ["Same_Day", "Next_Day", "Express_2Hr", "Standard_48Hr"], [0.34, 0.36, 0.10, 0.20])
        payment_method = weighted_choice(rng, ["Credit_Invoice", "Prepaid_UPI", "Prepaid_Card", "COD"], [0.62, 0.18, 0.16, 0.04])
        base_rate = 1450.0 + distance_km * 38.0 + weight_kg * 52.0
        discount_pct = rng.choice([0.0, 0.05, 0.08, 0.10, 0.12])
    elif segment == "B2B_SMB":
        service_type = weighted_choice(rng, ["Same_Day", "Next_Day", "Express_2Hr", "Standard_48Hr"], [0.30, 0.38, 0.12, 0.20])
        payment_method = weighted_choice(rng, ["Credit_Invoice", "Prepaid_UPI", "Prepaid_Card", "COD"], [0.22, 0.44, 0.18, 0.16])
        base_rate = 380.0 + distance_km * 18.0 + weight_kg * 26.0
        discount_pct = rng.choice([0.0, 0.0, 0.05, 0.08, 0.10])
    else:
        service_type = weighted_choice(rng, ["Same_Day", "Next_Day", "Express_2Hr", "Standard_48Hr"], [0.26, 0.30, 0.22, 0.22])
        payment_method = weighted_choice(rng, ["Prepaid_UPI", "COD", "Prepaid_Card", "Credit_Invoice"], [0.46, 0.36, 0.17, 0.01])
        base_rate = 85.0 + distance_km * 9.5 + weight_kg * 16.0
        discount_pct = rng.choice([0.0, 0.0, 0.0, 0.05, 0.10, 0.15])

    service_mult = {
        "Express_2Hr": 1.45,
        "Same_Day": 1.22,
        "Next_Day": 1.00,
        "Standard_48Hr": 0.85,
    }[service_type]
    if city_tier == "Tier 2":
        service_mult *= 0.92

    gross = round(max(69.0, base_rate * service_mult * rng.uniform(0.90, 1.15)), 2)
    discount = round(gross * discount_pct, 2)
    net = round(gross - discount, 2)

    status = weighted_choice(
        rng,
        ["Delivered", "In_Transit", "Cancelled", "RTO"],
        [0.86, 0.04, 0.06, 0.04] if payment_method != "COD" else [0.78, 0.04, 0.08, 0.10],
    )
    return service_type, payment_method, gross, discount, net, status


def main() -> None:
    rng = random.Random(SEED)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    channel_map = {c[0]: c[1] for c in CHANNELS}
    city_map = {c[0]: (c[1], c[3]) for c in CITIES}

    customers_rows = []
    events_rows = []
    orders_rows = []

    event_id = 1
    order_id = 1
    session_counter = 1

    # Track counts for sanity check
    dup_events_added = 0

    for cust_id in range(1, NUM_CUSTOMERS + 1):
        segment = weighted_choice(
            rng,
            ["D2C_Individual", "B2B_SMB", "B2B_Enterprise"],
            [0.52, 0.34, 0.14],
        )
        channel_id = pick_channel_for_segment(rng, segment)
        city_id = weighted_choice(rng, [c[0] for c in CITIES], [c[6] for c in CITIES])
        device_primary = pick_device_for_segment(rng, segment)
        company_size = (
            "Individual" if segment == "D2C_Individual"
            else weighted_choice(rng, ["1-10", "11-50"], [0.62, 0.38]) if segment == "B2B_SMB"
            else weighted_choice(rng, ["51-200", "201-1000", "1000+"], [0.35, 0.40, 0.25])
        )

        first_dt = sample_enquiry_time(rng)
        signup_date = first_dt.strftime("%Y-%m-%d")

        customers_rows.append([
            cust_id,
            segment,
            channel_id,
            city_id,
            device_primary,
            signup_date,
            company_size,
        ])

        # Some accounts submit repeat enquiries during the 6-month window
        if segment == "B2B_Enterprise":
            num_sessions = weighted_choice(rng, [1, 2, 3, 4], [0.52, 0.28, 0.14, 0.06])
        elif segment == "B2B_SMB":
            num_sessions = weighted_choice(rng, [1, 2, 3], [0.70, 0.22, 0.08])
        else:
            num_sessions = weighted_choice(rng, [1, 2], [0.88, 0.12])

        city_name, city_tier = city_map[city_id]
        channel_name = channel_map[channel_id]

        for s_idx in range(num_sessions):
            if s_idx == 0:
                dt = first_dt
            else:
                dt = first_dt + timedelta(days=rng.randint(4, 65), hours=rng.randint(0, 8), minutes=rng.randint(0, 59))
                if dt > END_DATE:
                    break

            session_id = f"SES-{session_counter:06d}"
            session_counter += 1

            # Minor device switching on repeat visits
            device = device_primary if rng.random() < 0.90 else rng.choice(["Desktop", "Mobile", "App"])
            # Distance & weight
            if segment == "B2B_Enterprise":
                distance_km = round(rng.uniform(4.0, 48.0), 1)
                weight_kg = round(rng.uniform(5.0, 85.0), 1)
            elif segment == "B2B_SMB":
                distance_km = round(rng.uniform(2.5, 32.0), 1)
                weight_kg = round(rng.uniform(1.5, 28.0), 1)
            else:
                distance_km = round(rng.uniform(1.5, 22.0), 1)
                weight_kg = round(rng.uniform(0.3, 9.0), 1)

            quote_mins = sample_quote_response_mins(rng, city_tier, segment, channel_name, dt)
            probs = stage_probabilities(segment, city_tier, channel_name, device, quote_mins, dt.month)

            # Compute quote & order metrics once so quoted_price_inr == order_value_inr
            order_metrics = compute_order_metrics(rng, segment, city_tier, distance_km, weight_kg)
            preview_gross = order_metrics[2]

            # Stage 1: enquiry_submitted
            curr_ts = dt
            events_rows.append([
                event_id, session_id, cust_id, "enquiry_submitted",
                curr_ts.strftime("%Y-%m-%d %H:%M:%S"),
                device, channel_id, "", "", "", distance_km,
            ])
            event_id += 1

            # Inject ~2% duplicate tap events so SQL deduplication is demonstrably useful
            if rng.random() < 0.02:
                dup_ts = curr_ts + timedelta(seconds=rng.randint(2, 18))
                events_rows.append([
                    event_id, session_id, cust_id, "enquiry_submitted",
                    dup_ts.strftime("%Y-%m-%d %H:%M:%S"),
                    device, channel_id, "", "", "", distance_km,
                ])
                event_id += 1
                dup_events_added += 1

            last_reached = "enquiry_submitted"
            failed_stage = None
            for stage in FUNNEL_STAGES[1:]:
                if rng.random() <= probs[stage]:
                    # Realistic elapsed time between stages
                    if stage == "serviceability_checked":
                        curr_ts += timedelta(seconds=rng.randint(15, 150))
                        quoted_price = ""
                        q_resp = ""
                    elif stage == "quote_generated":
                        curr_ts += timedelta(seconds=int(quote_mins * 60))
                        quoted_price = f"{preview_gross:.2f}"
                        q_resp = f"{quote_mins:.1f}"
                    elif stage == "pickup_scheduled":
                        curr_ts += timedelta(minutes=rng.randint(2, 180))
                        quoted_price = f"{preview_gross:.2f}"
                        q_resp = ""
                    elif stage == "payment_initiated":
                        curr_ts += timedelta(minutes=rng.randint(1, 25))
                        quoted_price = f"{preview_gross:.2f}"
                        q_resp = ""
                    else:  # purchase_completed
                        curr_ts += timedelta(seconds=rng.randint(20, 480))
                        quoted_price = f"{preview_gross:.2f}"
                        q_resp = ""

                    if curr_ts > END_DATE:
                        curr_ts = END_DATE

                    events_rows.append([
                        event_id, session_id, cust_id, stage,
                        curr_ts.strftime("%Y-%m-%d %H:%M:%S"),
                        device, channel_id, "", quoted_price, q_resp, distance_km,
                    ])
                    event_id += 1
                    last_reached = stage

                    # Occasional duplicate button-click on payment_initiated
                    if stage == "payment_initiated" and rng.random() < 0.018:
                        dup_ts = curr_ts + timedelta(seconds=rng.randint(3, 15))
                        events_rows.append([
                            event_id, session_id, cust_id, stage,
                            dup_ts.strftime("%Y-%m-%d %H:%M:%S"),
                            device, channel_id, "", quoted_price, q_resp, distance_km,
                        ])
                        event_id += 1
                        dup_events_added += 1
                else:
                    failed_stage = stage
                    # Attach drop_off_reason to the last reached stage event
                    reason = pick_drop_reason(rng, failed_stage, quote_mins, city_tier, device)
                    # Update the last event's drop_off_reason for this session
                    events_rows[-1][7] = reason
                    break

            if last_reached == "purchase_completed":
                service_type, payment_method, gross, discount, net, status = order_metrics
                orders_rows.append([
                    order_id, cust_id, session_id,
                    curr_ts.strftime("%Y-%m-%d %H:%M:%S"),
                    service_type, payment_method,
                    f"{gross:.2f}", f"{discount:.2f}", f"{net:.2f}",
                    weight_kg, distance_km, status,
                ])
                order_id += 1

    # Write CSVs
    def write_csv(filename: str, header: list[str], rows: list[list]):
        path = OUT_DIR / filename
        with path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(header)
            writer.writerows(rows)
        print(f"Wrote {path.name}: {len(rows):,} rows")

    write_csv(
        "channels.csv",
        ["channel_id", "channel_name", "channel_group", "cac_estimate_inr"],
        [c[:4] for c in CHANNELS],
    )
    write_csv(
        "cities.csv",
        ["city_id", "city_name", "region", "city_tier", "launch_year", "hub_count"],
        [c[:6] for c in CITIES],
    )
    write_csv(
        "customers.csv",
        ["customer_id", "customer_segment", "channel_id", "city_id", "device_primary", "signup_date", "company_size"],
        customers_rows,
    )
    write_csv(
        "events.csv",
        [
            "event_id", "session_id", "customer_id", "event_name", "event_timestamp",
            "device_type", "channel_id", "drop_off_reason", "quoted_price_inr",
            "quote_response_mins", "distance_km",
        ],
        events_rows,
    )
    write_csv(
        "orders.csv",
        [
            "order_id", "customer_id", "session_id", "order_timestamp",
            "service_type", "payment_method", "order_value_inr", "discount_inr",
            "net_revenue_inr", "weight_kg", "distance_km", "delivery_status",
        ],
        orders_rows,
    )

    print(f"Total sessions: {session_counter - 1:,} | Duplicate retry events injected: {dup_events_added:,}")


if __name__ == "__main__":
    main()

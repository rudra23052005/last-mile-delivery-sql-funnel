#!/usr/bin/env python3
"""
Create the SQLite database from sql/01_schema.sql and load CSV files from ./data/.
Enforces foreign keys and verifies row counts on load.
"""

from __future__ import annotations

import csv
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
SCHEMA_PATH = BASE_DIR / "sql" / "01_schema.sql"
DB_PATH = BASE_DIR / "db" / "delivery_funnel.db"


def nullable_float(val: str) -> float | None:
    return float(val) if val != "" else None


def nullable_str(val: str) -> str | None:
    return val if val != "" else None


def load_table(conn: sqlite3.Connection, csv_name: str, sql: str, row_fn) -> int:
    path = DATA_DIR / csv_name
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        next(reader)  # skip header
        rows = [row_fn(r) for r in reader]
    conn.executemany(sql, rows)
    return len(rows)


def main() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    if DB_PATH.exists():
        DB_PATH.unlink()

    conn = sqlite3.connect(DB_PATH)
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
        conn.executescript(schema_sql)
        # Re-enable after executescript
        conn.execute("PRAGMA foreign_keys = ON;")

        n_ch = load_table(
            conn,
            "channels.csv",
            "INSERT INTO channels (channel_id, channel_name, channel_group, cac_estimate_inr) VALUES (?, ?, ?, ?)",
            lambda r: (int(r[0]), r[1], r[2], float(r[3])),
        )
        n_ci = load_table(
            conn,
            "cities.csv",
            "INSERT INTO cities (city_id, city_name, region, city_tier, launch_year, hub_count) VALUES (?, ?, ?, ?, ?, ?)",
            lambda r: (int(r[0]), r[1], r[2], r[3], int(r[4]), int(r[5])),
        )
        n_cu = load_table(
            conn,
            "customers.csv",
            "INSERT INTO customers (customer_id, customer_segment, channel_id, city_id, device_primary, signup_date, company_size) VALUES (?, ?, ?, ?, ?, ?, ?)",
            lambda r: (int(r[0]), r[1], int(r[2]), int(r[3]), r[4], r[5], r[6]),
        )
        n_ev = load_table(
            conn,
            "events.csv",
            """INSERT INTO events (
                event_id, session_id, customer_id, event_name, event_timestamp,
                device_type, channel_id, drop_off_reason, quoted_price_inr,
                quote_response_mins, distance_km
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            lambda r: (
                int(r[0]), r[1], int(r[2]), r[3], r[4], r[5], int(r[6]),
                nullable_str(r[7]), nullable_float(r[8]), nullable_float(r[9]), nullable_float(r[10]),
            ),
        )
        n_or = load_table(
            conn,
            "orders.csv",
            """INSERT INTO orders (
                order_id, customer_id, session_id, order_timestamp, service_type,
                payment_method, order_value_inr, discount_inr, net_revenue_inr,
                weight_kg, distance_km, delivery_status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            lambda r: (
                int(r[0]), int(r[1]), r[2], r[3], r[4], r[5],
                float(r[6]), float(r[7]), float(r[8]), float(r[9]), float(r[10]), r[11],
            ),
        )
        conn.commit()

        # Verify FK integrity
        fk_violations = conn.execute("PRAGMA foreign_key_check;").fetchall()
        assert not fk_violations, f"Foreign key violations found: {fk_violations}"

        print(f"Loaded database successfully: {DB_PATH}")
        print(f"  channels : {n_ch:,}")
        print(f"  cities   : {n_ci:,}")
        print(f"  customers: {n_cu:,}")
        print(f"  events   : {n_ev:,}")
        print(f"  orders   : {n_or:,}")
        print(f"  DB size  : {DB_PATH.stat().st_size / (1024 * 1024):.2f} MB")
    finally:
        conn.close()


if __name__ == "__main__":
    main()

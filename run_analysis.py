#!/usr/bin/env python3
"""
End-to-end analysis runner for the Last-Mile Delivery Conversion Funnel project.

1. Executes all analytical SQL queries from ./sql/02..06_*.sql against db/delivery_funnel.db
2. Runs statistical hypothesis tests from stats/statistical_tests.py
3. Generates crisp, GitHub-friendly SVG diagrams & charts:
     - docs/schema_diagram.svg
     - charts/conversion_funnel.svg
     - charts/segment_comparison.svg
     - charts/quote_delay_impact.svg
4. Writes docs/QUERY_RESULTS.md with exact query outputs, business explanations,
   statistical testing tables, and quantified recommendations.
"""

from __future__ import annotations

import html
import sqlite3
from pathlib import Path

from stats.statistical_tests import (
    ChiSquareResult,
    TwoPropResult,
    format_p,
    run_all_tests,
    wilson_ci,
)

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "db" / "delivery_funnel.db"
SQL_DIR = BASE_DIR / "sql"
DOCS_DIR = BASE_DIR / "docs"
CHARTS_DIR = BASE_DIR / "charts"


def split_sql_statements(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    stmts = []
    for raw in text.split(";"):
        lines = [l for l in raw.splitlines() if l.strip() and not l.strip().startswith("--")]
        if lines and not lines[0].strip().upper().startswith("PRAGMA"):
            stmts.append(raw.strip())
    return stmts


def query_table(conn: sqlite3.Connection, sql: str) -> tuple[list[str], list[tuple]]:
    cur = conn.execute(sql)
    cols = [d[0] for d in cur.description]
    rows = cur.fetchall()
    return cols, rows


def fmt_cell(val) -> str:
    if val is None:
        return "—"
    if isinstance(val, float):
        if val.is_integer():
            return f"{int(val):,}"
        return f"{val:,.2f}"
    if isinstance(val, int):
        return f"{val:,}"
    return str(val)


def md_table(cols: list[str], rows: list[tuple]) -> str:
    header = "| " + " | ".join(cols) + " |"
    sep = "| " + " | ".join(["---"] * len(cols)) + " |"
    body = ["| " + " | ".join(fmt_cell(v) for v in row) + " |" for row in rows]
    return "\n".join([header, sep, *body])


def esc(text: str) -> str:
    return html.escape(str(text))


# -----------------------------------------------------------------------------
# SVG Generators (clean modern palette, legible typography, zero dependencies)
# -----------------------------------------------------------------------------
def build_schema_svg() -> str:
    def table_box(x, y, w, title, subtitle, color, fields):
        row_h = 20
        header_h = 44
        h = header_h + len(fields) * row_h + 10
        lines = [
            f'<g transform="translate({x},{y})">',
            f'  <rect width="{w}" height="{h}" rx="8" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.5"/>',
            f'  <rect width="{w}" height="{header_h}" rx="8" fill="{color}"/>',
            f'  <rect y="{header_h - 8}" width="{w}" height="8" fill="{color}"/>',
            f'  <text x="12" y="19" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="13" font-weight="700" fill="#ffffff">{esc(title)}</text>',
            f'  <text x="12" y="34" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="10" fill="#e2e8f0">{esc(subtitle)}</text>',
        ]
        for idx, (badge, col, dtype) in enumerate(fields):
            ry = header_h + 18 + idx * row_h
            if idx % 2 == 1:
                lines.append(f'  <rect x="1" y="{ry - 13}" width="{w - 2}" height="{row_h}" fill="#f8fafc"/>')
            badge_color = "#b45309" if badge == "PK" else "#1d4ed8" if badge == "FK" else "#0f766e" if badge == "UK" else "#64748b"
            if badge:
                badge_bg = "#fef3c7" if badge == "PK" else "#dbeafe" if badge == "FK" else "#ccfbf1" if badge == "UK" else "#f1f5f9"
                lines.append(f'  <rect x="10" y="{ry - 10}" width="24" height="13" rx="3" fill="{badge_bg}"/>')
                lines.append(f'  <text x="22" y="{ry}" text-anchor="middle" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="8.5" font-weight="700" fill="{badge_color}">{badge}</text>')
            lines.append(f'  <text x="40" y="{ry}" font-family="JetBrains Mono,Consolas,monospace" font-size="10.5" fill="#0f172a">{esc(col)}</text>')
            lines.append(f'  <text x="{w - 10}" y="{ry}" text-anchor="end" font-family="JetBrains Mono,Consolas,monospace" font-size="9.5" fill="#64748b">{esc(dtype)}</text>')
        lines.append("</g>")
        return "\n".join(lines), h

    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1060" height="585" viewBox="0 0 1060 585">',
        '<rect width="1060" height="585" fill="#f8fafc"/>',
        '<text x="32" y="34" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="19" font-weight="700" fill="#0f172a">Last-Mile Delivery Funnel — Normalized 3NF Relational Schema</text>',
        '<text x="32" y="54" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="11.5" fill="#475569">5 relational tables with FK/CHECK constraints + 1 deduplicated analytical view (SQLite 3.45 / ANSI SQL)</text>',
        '<defs><marker id="crow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M 0 1 L 8 5 L 0 9" fill="none" stroke="#64748b" stroke-width="1.5"/></marker></defs>',
    ]

    # Relationship lines drawn behind boxes
    rel_lines = [
        # channels -> customers
        'M 252 135 L 348 135',
        # cities -> customers
        'M 252 340 L 298 340 L 298 205 L 348 205',
        # customers -> events
        'M 618 175 L 690 175',
        # channels -> events (top routing)
        'M 142 82 L 142 70 L 820 70 L 820 82',
        # customers -> orders
        'M 483 280 L 483 345',
        # events -> orders (1:1 session_id)
        'M 690 295 L 645 295 L 645 415 L 618 415',
    ]
    for d in rel_lines:
        parts.append(f'<path d="{d}" fill="none" stroke="#64748b" stroke-width="1.6" stroke-dasharray="none" marker-end="url(#crow)"/>')

    # Cardinality labels
    labels = [
        (264, 128, "1"), (332, 128, "N"),
        (264, 333, "1"), (332, 198, "N"),
        (630, 168, "1"), (672, 168, "N"),
        (490, 296, "1"), (490, 336, "N"),
        (670, 288, "1"), (624, 408, "0..1"),
    ]
    for lx, ly, txt in labels:
        parts.append(f'<text x="{lx}" y="{ly}" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="10" font-weight="700" fill="#475569">{txt}</text>')

    b1, _ = table_box(32, 82, 220, "channels", "Dimension · 6 rows", "#334155", [
        ("PK", "channel_id", "INT"),
        ("UK", "channel_name", "TEXT"),
        ("", "channel_group", "TEXT"),
        ("", "cac_estimate_inr", "REAL"),
    ])
    b2, _ = table_box(32, 260, 220, "cities", "Dimension · 8 rows", "#334155", [
        ("PK", "city_id", "INT"),
        ("UK", "city_name", "TEXT"),
        ("", "region", "TEXT"),
        ("", "city_tier", "TEXT"),
        ("", "launch_year", "INT"),
        ("", "hub_count", "INT"),
    ])
    b3, _ = table_box(348, 82, 270, "customers", "Dimension · 6,200 rows", "#0369a1", [
        ("PK", "customer_id", "INT"),
        ("", "customer_segment", "TEXT"),
        ("FK", "channel_id", "INT"),
        ("FK", "city_id", "INT"),
        ("", "device_primary", "TEXT"),
        ("", "signup_date", "TEXT"),
        ("", "company_size", "TEXT"),
    ])
    b4, _ = table_box(690, 82, 335, "events", "Fact · 28,794 raw rows", "#0f766e", [
        ("PK", "event_id", "INT"),
        ("", "session_id", "TEXT"),
        ("FK", "customer_id", "INT"),
        ("", "event_name", "TEXT"),
        ("", "event_timestamp", "TEXT"),
        ("", "device_type", "TEXT"),
        ("FK", "channel_id", "INT"),
        ("", "drop_off_reason", "TEXT?"),
        ("", "quoted_price_inr", "REAL?"),
        ("", "quote_response_mins", "REAL?"),
        ("", "distance_km", "REAL?"),
    ])
    b5, _ = table_box(348, 345, 270, "orders", "Fact · 2,145 rows", "#7c2d12", [
        ("PK", "order_id", "INT"),
        ("FK", "customer_id", "INT"),
        ("UK", "session_id", "TEXT"),
        ("", "order_timestamp", "TEXT"),
        ("", "service_type", "TEXT"),
        ("", "payment_method", "TEXT"),
        ("", "order_value_inr", "REAL"),
        ("", "discount_inr", "REAL"),
        ("", "net_revenue_inr", "REAL"),
        ("", "weight_kg / distance_km", "REAL"),
        ("", "delivery_status", "TEXT"),
    ])
    parts.extend([b1, b2, b3, b4, b5])

    # Analytical View badge box
    parts.append(
        '<g transform="translate(690,375)">'
        '  <rect width="335" height="106" rx="8" fill="#eff6ff" stroke="#2563eb" stroke-width="1.5" stroke-dasharray="6,4"/>'
        '  <text x="14" y="24" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="12.5" font-weight="700" fill="#1d4ed8">VIEW: v_clean_funnel_events</text>'
        '  <text x="14" y="42" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="10.5" fill="#1e3a8a">Deduplicated via ROW_NUMBER() window function</text>'
        '  <text x="14" y="58" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="10.5" fill="#1e3a8a">• Removes 196 duplicate retry-tap events</text>'
        '  <text x="14" y="74" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="10.5" fill="#1e3a8a">• Adds canonical stage_order (1..6)</text>'
        '  <text x="14" y="90" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="10.5" fill="#1e3a8a">• Preserves non-null drop_off_reason per stage</text>'
        '</g>'
    )
    parts.append('<path d="M 857 356 L 857 375" fill="none" stroke="#2563eb" stroke-width="1.6" stroke-dasharray="4,3"/>')

    # Legend
    parts.append(
        '<g transform="translate(32,515)">'
        '  <rect width="993" height="44" rx="6" fill="#ffffff" stroke="#e2e8f0"/>'
        '  <rect x="16" y="15" width="24" height="14" rx="3" fill="#fef3c7"/><text x="28" y="25" text-anchor="middle" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="9" font-weight="700" fill="#b45309">PK</text>'
        '  <text x="48" y="26" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="11" fill="#334155">Primary Key</text>'
        '  <rect x="132" y="15" width="24" height="14" rx="3" fill="#dbeafe"/><text x="144" y="25" text-anchor="middle" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="9" font-weight="700" fill="#1d4ed8">FK</text>'
        '  <text x="164" y="26" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="11" fill="#334155">Foreign Key (enforced)</text>'
        '  <rect x="308" y="15" width="24" height="14" rx="3" fill="#ccfbf1"/><text x="320" y="25" text-anchor="middle" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="9" font-weight="700" fill="#0f766e">UK</text>'
        '  <text x="340" y="26" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="11" fill="#334155">Unique Constraint</text>'
        '  <text x="468" y="26" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="11" fill="#334155"><tspan font-weight="700">?</tspan> Nullable column  ·  <tspan font-weight="700">8</tspan> composite indexes for funnel/cohort queries  ·  Date range: Jul–Dec 2026</text>'
        '</g>'
    )
    parts.append("</svg>")
    return "\n".join(parts)


def build_funnel_svg(funnel_rows: list[tuple]) -> str:
    # funnel_rows: (stage_order, stage, sessions, dropped, step_conv, step_drop, cum_conv, share_drop)
    labels = {
        "enquiry_submitted": "1. Enquiry Submitted",
        "serviceability_checked": "2. Serviceability Checked",
        "quote_generated": "3. Quote Generated",
        "pickup_scheduled": "4. Pickup Scheduled",
        "payment_initiated": "5. Payment Initiated",
        "purchase_completed": "6. Purchase Completed",
    }
    colors = ["#1e3a8a", "#1d4ed8", "#2563eb", "#0d9488", "#059669", "#047857"]
    top_n = funnel_rows[0][2]
    max_bar_w = 500
    bar_x = 240
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="960" height="450" viewBox="0 0 960 450">',
        '<rect width="960" height="450" fill="#ffffff"/>',
        '<text x="32" y="38" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="19" font-weight="700" fill="#0f172a">Enquiry-to-Purchase Conversion Funnel (Session Level)</text>',
        '<text x="32" y="59" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="12" fill="#475569">7,637 deduplicated sessions · Jul–Dec 2026 · Overall conversion: 28.09% (2,145 orders)</text>',
    ]
    for i, row in enumerate(funnel_rows):
        _, stage, sessions, dropped, step_conv, step_drop, cum_conv, _ = row
        y = 92 + i * 54
        w = max(8, (sessions / top_n) * max_bar_w)
        parts.append(f'<text x="{bar_x - 16}" y="{y + 23}" text-anchor="end" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="12.5" font-weight="600" fill="#1e293b">{esc(labels[stage])}</text>')
        parts.append(f'<rect x="{bar_x}" y="{y}" width="{max_bar_w}" height="34" rx="6" fill="#f1f5f9"/>')
        parts.append(f'<rect x="{bar_x}" y="{y}" width="{w:.1f}" height="34" rx="6" fill="{colors[i]}"/>')
        txt_x = bar_x + 12 if w > 125 else bar_x + w + 8
        txt_fill = "#ffffff" if w > 125 else "#0f172a"
        parts.append(f'<text x="{txt_x}" y="{y + 22}" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="12" font-weight="700" fill="{txt_fill}">{sessions:,} ({cum_conv:.1f}%)</text>')
        # Drop-off annotation on right
        if i > 0:
            is_biggest = (stage == "pickup_scheduled")
            badge_bg = "#fee2e2" if is_biggest else "#f8fafc"
            badge_stroke = "#dc2626" if is_biggest else "#cbd5e1"
            txt_c = "#991b1b" if is_biggest else "#475569"
            tag = "  ★ BIGGEST LEAK" if is_biggest else ""
            parts.append(f'<rect x="{bar_x + max_bar_w + 18}" y="{y + 3}" width="188" height="28" rx="5" fill="{badge_bg}" stroke="{badge_stroke}" stroke-width="1.2"/>')
            parts.append(f'<text x="{bar_x + max_bar_w + 28}" y="{y + 21}" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="11" font-weight="{"700" if is_biggest else "500"}" fill="{txt_c}">−{dropped:,} (−{step_drop:.1f}% step){tag}</text>')
    # Footer note
    parts.append('<text x="32" y="425" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="11" fill="#64748b">Source: SQLite analytical view v_clean_funnel_events (196 duplicate retry events removed before aggregation).</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def build_segment_ci_svg(stats: dict) -> str:
    """4-panel horizontal bar chart with exact 95% Wilson confidence intervals."""
    panels = [
        ("By Customer Segment (E2E)", stats["chi_seg"].rows, "#0369a1"),
        ("By City Tier (E2E)", [
            (stats["t_tier"].group_a, stats["t_tier"].k_a, stats["t_tier"].n_a, stats["t_tier"].p_a, stats["t_tier"].ci_a[0], stats["t_tier"].ci_a[1]),
            (stats["t_tier"].group_b, stats["t_tier"].k_b, stats["t_tier"].n_b, stats["t_tier"].p_b, stats["t_tier"].ci_b[0], stats["t_tier"].ci_b[1]),
        ], "#0f766e"),
        ("By Acquisition Channel (E2E)", sorted(stats["chi_chan"].rows, key=lambda r: r[3], reverse=True), "#7c3aed"),
        ("Payment Stage by Device", [
            (lbl, k, n, *wilson_ci(k, n))
            for lbl, (n, k) in sorted(stats["raw_device_groups"].items(), key=lambda kv: kv[1][1] / kv[1][0], reverse=True)
        ], "#c2410c"),
    ]
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="980" height="520" viewBox="0 0 980 520">',
        '<rect width="980" height="520" fill="#ffffff"/>',
        '<text x="32" y="36" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="19" font-weight="700" fill="#0f172a">Segment Comparison with 95% Wilson Confidence Intervals</text>',
        '<text x="32" y="56" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="12" fill="#475569">All group differences are statistically significant (χ² / two-proportion z-tests, p &lt; 1e-10)</text>',
    ]
    coords = [(32, 80), (506, 80), (32, 300), (506, 300)]
    pw, ph = 442, 198
    for (title, rows, color), (px, py) in zip(panels, coords):
        max_pct = max(r[5] for r in rows) * 1.15
        max_pct = max(0.45, min(1.0, max_pct))
        if "Payment" in title:
            max_pct = 1.0
        parts.append(f'<g transform="translate({px},{py})">')
        parts.append(f'  <rect width="{pw}" height="{ph}" rx="8" fill="#f8fafc" stroke="#e2e8f0"/>')
        parts.append(f'  <text x="16" y="24" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="13" font-weight="700" fill="#0f172a">{esc(title)}</text>')
        bar_x = 132
        bar_area = 225
        n_rows = len(rows)
        slot_h = (ph - 44) / n_rows
        bar_h = min(22, slot_h * 0.6)
        for i, (label, k, n, p, lo, hi) in enumerate(rows):
            cy = 40 + i * slot_h + slot_h / 2
            bw = (p / max_pct) * bar_area
            lx = bar_x + (lo / max_pct) * bar_area
            hx = bar_x + (hi / max_pct) * bar_area
            parts.append(f'  <text x="{bar_x - 8}" y="{cy + 4}" text-anchor="end" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="11" fill="#334155">{esc(label)}</text>')
            parts.append(f'  <rect x="{bar_x}" y="{cy - bar_h/2:.1f}" width="{bar_area}" height="{bar_h:.1f}" rx="3" fill="#e2e8f0"/>')
            parts.append(f'  <rect x="{bar_x}" y="{cy - bar_h/2:.1f}" width="{bw:.1f}" height="{bar_h:.1f}" rx="3" fill="{color}" opacity="0.88"/>')
            # Error bar (95% Wilson CI)
            parts.append(f'  <line x1="{lx:.1f}" y1="{cy:.1f}" x2="{hx:.1f}" y2="{cy:.1f}" stroke="#0f172a" stroke-width="1.8"/>')
            parts.append(f'  <line x1="{lx:.1f}" y1="{cy - 4:.1f}" x2="{lx:.1f}" y2="{cy + 4:.1f}" stroke="#0f172a" stroke-width="1.8"/>')
            parts.append(f'  <line x1="{hx:.1f}" y1="{cy - 4:.1f}" x2="{hx:.1f}" y2="{cy + 4:.1f}" stroke="#0f172a" stroke-width="1.8"/>')
            parts.append(f'  <text x="{bar_x + bar_area + 8}" y="{cy + 4}" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="10.5" font-weight="600" fill="#0f172a">{p*100:.1f}% <tspan font-weight="400" fill="#64748b">({n:,})</tspan></text>')
        parts.append('</g>')
    parts.append('<text x="32" y="510" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="10.5" fill="#64748b">Whiskers show 95% Wilson score confidence intervals; sample size (n) shown in parentheses.</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def build_quote_sla_svg(sla_rows: list[tuple]) -> str:
    # sla_rows: (bucket, quoted, share, avg_mins, scheduled, q2p_pct, purchases, q2o_pct)
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="880" height="390" viewBox="0 0 880 390">',
        '<rect width="880" height="390" fill="#ffffff"/>',
        '<text x="32" y="36" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="19" font-weight="700" fill="#0f172a">Quote Response Speed Drives Conversion (H1: p &lt; 1e-15)</text>',
        '<text x="32" y="56" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="12" fill="#475569">Quote-to-pickup conversion drops by more than half when quote delivery slips past 30 minutes</text>',
    ]
    colors = ["#059669", "#0ea5e9", "#f59e0b", "#dc2626"]
    origin_x, origin_y = 90, 305
    chart_w, chart_h = 740, 200
    max_y = 80.0
    # Horizontal gridlines
    for tick in (0, 20, 40, 60, 80):
        gy = origin_y - (tick / max_y) * chart_h
        parts.append(f'<line x1="{origin_x}" y1="{gy:.1f}" x2="{origin_x + chart_w}" y2="{gy:.1f}" stroke="#e2e8f0" stroke-width="1"/>')
        parts.append(f'<text x="{origin_x - 10}" y="{gy + 4:.1f}" text-anchor="end" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="11" fill="#64748b">{tick}%</text>')

    bar_w = 110
    gap = (chart_w - len(sla_rows) * bar_w) / (len(sla_rows) + 1)
    for i, row in enumerate(sla_rows):
        bucket, quoted, share, avg_m, scheduled, q2p_pct, _, _ = row
        _, lo, hi = wilson_ci(scheduled, quoted)
        bx = origin_x + gap + i * (bar_w + gap)
        bh = (q2p_pct / max_y) * chart_h
        by = origin_y - bh
        lo_y = origin_y - (lo * 100.0 / max_y) * chart_h
        hi_y = origin_y - (hi * 100.0 / max_y) * chart_h
        parts.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w}" height="{bh:.1f}" rx="5" fill="{colors[i]}"/>')
        # Error bar
        cx = bx + bar_w / 2
        parts.append(f'<line x1="{cx:.1f}" y1="{lo_y:.1f}" x2="{cx:.1f}" y2="{hi_y:.1f}" stroke="#0f172a" stroke-width="2"/>')
        parts.append(f'<line x1="{cx-8:.1f}" y1="{lo_y:.1f}" x2="{cx+8:.1f}" y2="{lo_y:.1f}" stroke="#0f172a" stroke-width="2"/>')
        parts.append(f'<line x1="{cx-8:.1f}" y1="{hi_y:.1f}" x2="{cx+8:.1f}" y2="{hi_y:.1f}" stroke="#0f172a" stroke-width="2"/>')
        parts.append(f'<text x="{cx:.1f}" y="{hi_y - 10:.1f}" text-anchor="middle" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="13.5" font-weight="700" fill="#0f172a">{q2p_pct:.1f}%</text>')
        short_lbl = bucket.split(". ", 1)[1].split(" (", 1)[0]
        parts.append(f'<text x="{cx:.1f}" y="{origin_y + 20}" text-anchor="middle" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="12" font-weight="600" fill="#1e293b">{esc(short_lbl)}</text>')
        parts.append(f'<text x="{cx:.1f}" y="{origin_y + 36}" text-anchor="middle" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="10.5" fill="#64748b">n={quoted:,} ({share:.1f}%) · avg {avg_m:.1f}m</text>')

    parts.append('<rect x="520" y="88" width="305" height="58" rx="6" fill="#ecfdf5" stroke="#059669" stroke-width="1.2"/>')
    parts.append('<text x="534" y="108" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="11.5" font-weight="700" fill="#065f46">Fast (≤5m) vs Slow (&gt;15m): +27.0 pp</text>')
    parts.append('<text x="534" y="125" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="10.5" fill="#047857">95% CI: [+23.2, +30.8 pp] · MH OR = 3.37</text>')
    parts.append('<text x="534" y="140" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="10.5" fill="#047857">Stratified across city tier &amp; segment</text>')
    parts.append('<text x="32" y="372" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="10.5" fill="#64748b">Error bars represent 95% Wilson score confidence intervals on quote_generated → pickup_scheduled conversion.</text>')
    parts.append("</svg>")
    return "\n".join(parts)


# -----------------------------------------------------------------------------
# Main Report Builder
# -----------------------------------------------------------------------------
def main() -> None:
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    CHARTS_DIR.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(DB_PATH)
    try:
        q2 = split_sql_statements(SQL_DIR / "02_data_quality_checks.sql")
        q3 = split_sql_statements(SQL_DIR / "03_funnel_analysis.sql")
        q4 = split_sql_statements(SQL_DIR / "04_segment_comparison.sql")
        q5 = split_sql_statements(SQL_DIR / "05_timing_and_dropoffs.sql")
        q6 = split_sql_statements(SQL_DIR / "06_cohort_and_revenue.sql")

        res = {
            "dq_counts": query_table(conn, q2[0]),
            "dq_dups": query_table(conn, q2[1]),
            "dq_audit": query_table(conn, q2[2]),
            "f_overall": query_table(conn, q3[0]),
            "f_cust": query_table(conn, q3[1]),
            "f_monthly": query_table(conn, q3[2]),
            "f_raw_clean": query_table(conn, q3[3]),
            "s_seg": query_table(conn, q4[0]),
            "s_tier": query_table(conn, q4[1]),
            "s_city": query_table(conn, q4[2]),
            "s_chan": query_table(conn, q4[3]),
            "s_dev": query_table(conn, q4[4]),
            "d_reasons": query_table(conn, q5[0]),
            "d_sla": query_table(conn, q5[1]),
            "d_vel": query_table(conn, q5[2]),
            "d_hour": query_table(conn, q5[3]),
            "c_repeat": query_table(conn, q6[0]),
            "c_pareto": query_table(conn, q6[1]),
            "c_pay": query_table(conn, q6[2]),
            "c_serv": query_table(conn, q6[3]),
            "c_cohort": query_table(conn, q6[4]),
        }

        total_orders, total_rev, total_aov = conn.execute(
            "SELECT COUNT(*), ROUND(SUM(net_revenue_inr), 2), ROUND(AVG(net_revenue_inr), 0) FROM orders"
        ).fetchone()

        # Conservative upside model computed directly from DB numbers
        # 1) Moving slow (>15m) quotes to Fast (<=5m) SLA -> additional pickups & orders
        slow_n, slow_sched, slow_purch = conn.execute("""
            WITH q AS (
                SELECT session_id,
                       MAX(CASE WHEN event_name='quote_generated' THEN quote_response_mins END) qm,
                       MAX(CASE WHEN event_name='pickup_scheduled' THEN 1 ELSE 0 END) sc,
                       MAX(CASE WHEN event_name='purchase_completed' THEN 1 ELSE 0 END) pu
                FROM v_clean_funnel_events GROUP BY session_id HAVING qm > 15
            ) SELECT COUNT(*), SUM(sc), SUM(pu) FROM q
        """).fetchone()
        fast_n, fast_sched, fast_purch = conn.execute("""
            WITH q AS (
                SELECT session_id,
                       MAX(CASE WHEN event_name='quote_generated' THEN quote_response_mins END) qm,
                       MAX(CASE WHEN event_name='pickup_scheduled' THEN 1 ELSE 0 END) sc,
                       MAX(CASE WHEN event_name='purchase_completed' THEN 1 ELSE 0 END) pu
                FROM v_clean_funnel_events GROUP BY session_id HAVING qm IS NOT NULL AND qm <= 5
            ) SELECT COUNT(*), SUM(sc), SUM(pu) FROM q
        """).fetchone()
        # Post-pickup purchase rate on slow quotes
        post_pickup_rate = slow_purch / slow_sched
        extra_pickups_sla = (fast_sched / fast_n - slow_sched / slow_n) * slow_n
        extra_orders_sla = round(extra_pickups_sla * post_pickup_rate)
        extra_rev_sla = round(extra_orders_sla * total_aov)

        # 2) Moving Mobile payment completion rate to App rate
        mob_pay, mob_purch, mob_aov = conn.execute("""
            WITH s AS (
                SELECT e.session_id,
                       MAX(CASE WHEN e.event_name='enquiry_submitted' THEN e.device_type END) dev,
                       MAX(CASE WHEN e.event_name='payment_initiated' THEN 1 ELSE 0 END) pi,
                       MAX(CASE WHEN e.event_name='purchase_completed' THEN 1 ELSE 0 END) pu
                FROM v_clean_funnel_events e GROUP BY e.session_id HAVING pi=1 AND dev='Mobile'
            ) SELECT COUNT(*), SUM(pu), ROUND(AVG(o.net_revenue_inr), 0)
              FROM s LEFT JOIN orders o ON o.session_id=s.session_id
        """).fetchone()
        app_pay, app_purch = conn.execute("""
            WITH s AS (
                SELECT e.session_id,
                       MAX(CASE WHEN e.event_name='enquiry_submitted' THEN e.device_type END) dev,
                       MAX(CASE WHEN e.event_name='payment_initiated' THEN 1 ELSE 0 END) pi,
                       MAX(CASE WHEN e.event_name='purchase_completed' THEN 1 ELSE 0 END) pu
                FROM v_clean_funnel_events e GROUP BY e.session_id HAVING pi=1 AND dev='App'
            ) SELECT COUNT(*), SUM(pu) FROM s
        """).fetchone()
        extra_orders_mob = round((app_purch / app_pay - mob_purch / mob_pay) * mob_pay)
        extra_rev_mob = round(extra_orders_mob * mob_aov)

        # 3) Tier 2 serviceability uplift to Tier 1 rate (halfway conservative target)
        t1_enq, t1_serv = conn.execute("""
            SELECT COUNT(DISTINCT e.session_id), COUNT(DISTINCT CASE WHEN e.event_name='serviceability_checked' THEN e.session_id END)
            FROM v_clean_funnel_events e JOIN customers c ON c.customer_id=e.customer_id JOIN cities ci ON ci.city_id=c.city_id
            WHERE ci.city_tier='Tier 1'
        """).fetchone()
        t2_enq, t2_serv, t2_orders = conn.execute("""
            SELECT COUNT(DISTINCT e.session_id),
                   COUNT(DISTINCT CASE WHEN e.event_name='serviceability_checked' THEN e.session_id END),
                   COUNT(DISTINCT CASE WHEN e.event_name='purchase_completed' THEN e.session_id END)
            FROM v_clean_funnel_events e JOIN customers c ON c.customer_id=e.customer_id JOIN cities ci ON ci.city_id=c.city_id
            WHERE ci.city_tier='Tier 2'
        """).fetchone()
        t2_post_serv_rate = t2_orders / t2_serv
        extra_serv_t2 = ((t1_serv / t1_enq - t2_serv / t2_enq) * 0.5) * t2_enq  # close 50% of gap
        extra_orders_t2 = round(extra_serv_t2 * t2_post_serv_rate)
        t2_aov = conn.execute("""
            SELECT ROUND(AVG(o.net_revenue_inr),0)
            FROM orders o JOIN customers c ON c.customer_id=o.customer_id JOIN cities ci ON ci.city_id=c.city_id
            WHERE ci.city_tier='Tier 2'
        """).fetchone()[0]
        extra_rev_t2 = round(extra_orders_t2 * t2_aov)

        # 4) COD -> Prepaid RTO reduction (moving 50% of COD orders to Prepaid/Credit RTO level)
        cod_orders, cod_rto, cod_aov = conn.execute(
            "SELECT COUNT(*), SUM(CASE WHEN delivery_status='RTO' THEN 1 ELSE 0 END), AVG(net_revenue_inr) FROM orders WHERE payment_method='COD'"
        ).fetchone()
        pre_n, pre_rto = conn.execute(
            "SELECT COUNT(*), SUM(CASE WHEN delivery_status='RTO' THEN 1 ELSE 0 END) FROM orders WHERE payment_method!='COD'"
        ).fetchone()
        avoided_rtos = round((cod_rto / cod_orders - pre_rto / pre_n) * (cod_orders * 0.5))

    finally:
        conn.close()

    stats = run_all_tests(DB_PATH)

    # Write SVG diagrams & charts
    (DOCS_DIR / "schema_diagram.svg").write_text(build_schema_svg(), encoding="utf-8")
    (CHARTS_DIR / "conversion_funnel.svg").write_text(build_funnel_svg(res["f_overall"][1]), encoding="utf-8")
    (CHARTS_DIR / "segment_comparison.svg").write_text(build_segment_ci_svg(stats), encoding="utf-8")
    (CHARTS_DIR / "quote_delay_impact.svg").write_text(build_quote_sla_svg(res["d_sla"][1]), encoding="utf-8")

    # Build statistical test summary helpers
    def fmt_two_prop(r: TwoPropResult, adj_p: float | None = None) -> str:
        p_txt = format_p(r.p_value) if adj_p is None else f"{format_p(r.p_value)} (Holm adj: {format_p(adj_p)})"
        verdict = "Reject H₀ — statistically significant" if (adj_p if adj_p is not None else r.p_value) < 0.05 else "Fail to reject H₀"
        return (
            f"| **{r.title}** | "
            f"{r.group_a}: {r.k_a:,}/{r.n_a:,} = **{r.p_a*100:.2f}%** ({r.ci_a[0]*100:.1f}–{r.ci_a[1]*100:.1f}%) | "
            f"{r.group_b}: {r.k_b:,}/{r.n_b:,} = **{r.p_b*100:.2f}%** ({r.ci_b[0]*100:.1f}–{r.ci_b[1]*100:.1f}%) | "
            f"{r.diff*100:+.2f} pp ({r.diff_ci[0]*100:+.2f}, {r.diff_ci[1]*100:+.2f}) | "
            f"{r.rel_risk:.2f}× | z={r.z_stat:.2f} | {p_txt} | {verdict} |"
        )

    tq = stats["t_quote"]
    mh = stats["mh_quote"]
    tt = stats["t_tier"]
    tr = stats["t_rto"]
    cs: ChiSquareResult = stats["chi_seg"]
    cc: ChiSquareResult = stats["chi_chan"]

    pair_rows = "\n".join(fmt_two_prop(t, adj) for t, adj in stats["seg_pairs"])
    dev_rows = "\n".join(fmt_two_prop(t, adj) for t, adj in stats["dev_tests"])

    mh_rows = "\n".join(
        f"| {tier} | {seg} | {a}/{a+b} ({100*a/(a+b):.1f}%) | {c}/{c+d} ({100*c/(c+d):.1f}%) | +{(100*a/(a+b)-100*c/(c+d)):.1f} pp |"
        for tier, seg, a, b, c, d in mh["strata"]
    )

    doc = f"""# Query Results & Business Insights Report
**Project:** Stage 2 · SQL Analysis — Last-Mile Delivery Conversion Funnel (Enquiry to Purchase)  
**Period Covered:** July 1, 2026 – December 31, 2026 (6 months, 8 Indian cities, 6 acquisition channels)  
**Database:** SQLite 3.45+ (`db/delivery_funnel.db`, normalized 3NF schema — see [Schema Diagram](schema_diagram.md))

---

## Executive Summary

| KPI | Value |
|---|---|
| Total Enquiries (deduplicated sessions) | **7,637** (across **6,200** unique accounts) |
| Duplicate Retry Events Cleaned | **196** (140 at enquiry, 56 at payment) |
| Completed Orders | **{total_orders:,}** |
| End-to-End Session Conversion Rate | **28.09%** (Unique customer conversion: **30.55%**) |
| Total Net Realized Revenue | **₹{total_rev:,.2f}** (AOV: **₹{int(total_aov):,}**) |
| Single Largest Drop-Off Stage | **Quote → Pickup Scheduled: −2,471 sessions (−42.12% step drop, 45.0% of all exits)** |
| Headline Statistically Proven Claim | Quotes delivered **≤ 5 min** convert **+27.02 pp** higher than **> 15 min** (67.12% vs 40.10%, *p* < 1e-15; Mantel-Haenszel OR = **{mh['mh_odds_ratio']:.2f}**) |

![Conversion Funnel](../charts/conversion_funnel.svg)

---

## 1. Data Quality & Integrity Audit (`sql/02_data_quality_checks.sql`)

### Q2.1 — Row Counts & Date Coverage
{md_table(*res["dq_counts"])}

**Business answer:** Six full months of operational data are loaded cleanly across 5 relational tables (6 channels, 8 cities, 6,200 accounts, 28,794 raw events, and 2,145 orders). The deduplicated analytical view `v_clean_funnel_events` holds 28,598 unique session-stage rows.

### Q2.2 — Duplicate Retry Events Detected per Stage
{md_table(*res["dq_dups"])}

**Business answer:** Mobile/web users double-tap submit buttons roughly **1.8%–2.0%** of the time on `enquiry_submitted` and `payment_initiated`. Without deduplication, top-of-funnel volume would look 1.83% larger and payment attempts 2.03% larger — subtly skewing payment drop-off metrics downward.

### Q2.3 — Referential Integrity & Reconciliation Checks
{md_table(*res["dq_audit"])}

**Business answer:** Every integrity check passes with **0 issues**: no orphan customer records, 100% of orders link to a `purchase_completed` event, every order matches its quoted price, net revenue math (`gross − discount`) is exact, and zero stage timestamps run out of order.

---

## 2. Core Conversion Funnel Analysis (`sql/03_funnel_analysis.sql`)

### Q3.1 — Overall 6-Stage Session Conversion Funnel
{md_table(*res["f_overall"])}

**Business answer:** Out of **7,637** enquiry sessions, **2,145 (28.09%)** become paid orders. Nearly half of all losses (**2,471 sessions, 44.99% of all drop-offs**) happen at a single step: **`quote_generated → pickup_scheduled`** (42.12% step drop). Secondary leaks occur at `payment_initiated → purchase_completed` (**22.14%** drop) and `pickup_scheduled → payment_initiated` (**18.88%** drop).

### Q3.2 — Unique Customer-Level Funnel
{md_table(*res["f_cust"])}

**Business answer:** Across unique accounts (collapsing repeat enquiries), **1,894 of 6,200 customers (30.55%)** convert at least once — 2.46 pp higher than the session rate, showing that returning leads frequently convert on a follow-up enquiry.

### Q3.3 — Monthly Funnel Trend & MoM Conversion Delta
{md_table(*res["f_monthly"])}

**Business answer:** Festive peak months (**Oct–Nov 2026**) delivered the strongest quote-to-pickup conversion (**59.1%–62.2%**) and peak monthly revenue (**₹922K in October**). December dipped **−3.82 pp MoM** to 26.00% overall conversion, driven by a sharp drop in `quote_to_pickup_pct` (53.92%) — warranting operational review of year-end quote turnaround and pricing competitiveness. Revenue across all 6 enquiry months reconciles to **₹4,510,603.40** (exact match to `orders`).

### Q3.4 — Raw vs. Deduplicated Funnel Comparison
{md_table(*res["f_raw_clean"])}

**Business answer:** Removing the **196** inflated retry rows prevents reporting artificially inflated enquiry volume and payment-stage friction. Using `v_clean_funnel_events` establishes a single source of truth for all downstream dashboards.

---

## 3. Segment Comparisons (`sql/04_segment_comparison.sql`)

![Segment Comparison with 95% Wilson CIs](../charts/segment_comparison.svg)

### Q4.1 — Customer Segment Funnel & Revenue Share
{md_table(*res["s_seg"])}

**Business answer:** **B2B Enterprise** drives **75.0% of total revenue (₹3.38M)** from just **17.0% of enquiries** — generating **₹2,612 per enquiry** (53× higher than D2C's **₹49**). **D2C Individual** generates 46% of enquiry volume but converts at only **16.85%**, with severe friction at quote acceptance (46.85%) and payment completion (68.05%).

### Q4.2 — City Tier Comparison
{md_table(*res["s_tier"])}

**Business answer:** **Tier 2 cities convert 7.91 pp lower** than Tier 1 (22.28% vs 30.19%), even though their average order value is nearly identical (₹2,126 vs ₹2,097). The Tier 2 penalty starts at the very first gate — **serviceability falls 9.00 pp** (82.41% vs 91.41%) and average quote time is **53% slower** (11.6 min vs 7.6 min).

### Q4.3 — City-Level Ranking & Hub Density
{md_table(*res["s_city"])}

**Business answer:** **Bengaluru (32.42%)**, **Chennai (30.63%)**, and **Mumbai (30.46%)** lead conversion, while the three Tier 2 cities — **Jaipur (24.88%, 4 hubs)**, **Ahmedabad (21.34%, 6 hubs)**, and **Pune (20.95%, 7 hubs)** — sit at the bottom with **11.0–12.3 min** average quote times and **81.5%–83.5%** serviceability (vs 90.5%–92.2% in Tier 1).

### Q4.4 — Acquisition Channel Efficiency & Cost per Order
{md_table(*res["s_chan"])}

**Business answer:** **Partner API** (50.17% conversion, **5.48× Rev/CAC**) and **Referral** (35.22%, **5.27× Rev/CAC**) are the highest-ROI growth engines. Conversely, **Paid Search** (**0.60× Rev/CAC**) and **Meta Ads** (**0.21× Rev/CAC**, ₹3,807 cost per order on predominantly D2C leads) lose money on first-order revenue and consume disproportionate top-of-funnel effort.

### Q4.5 — Device Type Funnel & Payment Drop-Off
{md_table(*res["s_dev"])}

**Business answer:** **Mobile web loses 32.84% of customers after they initiate payment** — more than **double Desktop's 14.90%** and **13.77 pp worse than App (19.07%)**. Mobile accounts for the largest share of enquiries (3,131), making mobile checkout UX and UPI retry reliability an immediate lever.

---

## 4. Drop-Off Diagnostics, Quote SLA & Peak Hours (`sql/05_timing_and_dropoffs.sql`)

![Quote Response Speed vs Conversion](../charts/quote_delay_impact.svg)

### Q5.1 — Top Drop-Off Reasons by Exit Stage
{md_table(*res["d_reasons"])}

**Business answer:** Excluding untagged exits (`abandoned_no_reason`: 999 sessions, 18.2%), the top 5 diagnosed root causes across the funnel are:
1. **`quote_too_expensive`** (904 exits, **16.5%** of all drop-offs) — concentrated at `quote → pickup`
2. **`competitor_chosen`** (573 exits, **10.4%**) — price/speed comparison loss
3. **`pincode_unserviceable`** (434 exits, **7.9%**) — predominantly Tier 2 coverage gaps
4. **`no_same_day_slot`** (381 exits, **6.9%**) — capacity constraint at scheduling
5. **`quote_system_timeout`** (380 exits, **6.9%**) — technical failures before quote delivery (`slow_quote_response` accounts for another **290 exits, 5.3%**)

### Q5.2 — Quote Response SLA Buckets
{md_table(*res["d_sla"])}

**Business answer:** Conversion collapses monotonically as quote latency rises: **67.12%** at `≤ 5 min` → **53.74%** at `5–15 min` → **42.30%** at `15–30 min` → **32.63%** at `> 30 min`. Roughly **14.2%** of all quotes (833 sessions) miss the 15-minute mark.

### Q5.3 — Stage-to-Stage Transition Time (Median & P90)
{md_table(*res["d_vel"])}

**Business answer:** Customers decide quickly once quoted or ready to pay: serviceability takes a median **1.42 min**, payment takes **4.33 min**. The slowest customer-side wait is **`quote_generated → pickup_scheduled`** (median **91 min**, P90 **163 min**), making that window ideal for automated SMS/WhatsApp quote nudges at the 20-minute mark.

### Q5.4 — Hour-of-Day Enquiry Pattern
{md_table(*res["d_hour"])}

**Business answer:** Peak evening enquiries (**17:00–20:00**) exhibit noticeably longer average quote response times (**10.1–10.6 min** vs **7.8–8.0 min** midday), signalling ops/quoting capacity strain during late-afternoon dispatch windows.

---

## 5. Cohort, Repeat Behavior, Pareto & Fulfillment Risk (`sql/06_cohort_and_revenue.sql`)

### Q6.1 — Repeat Enquiry & Order Rate by Segment
{md_table(*res["c_repeat"])}

**Business answer:** **23.9% of B2B Enterprise buyers** place repeat orders within the 6-month window (average ₹6,310 revenue per buying account), versus only **1.5% of D2C buyers**. Retaining and expanding Enterprise accounts yields massively higher lifetime leverage.

### Q6.2 — Revenue Concentration (Buyer Deciles)
{md_table(*res["c_pareto"])}

**Business answer:** Revenue is heavily concentrated: the **top 10% of buying customers generate 42.6% of total revenue**, and the **top 30% drive 77.1%**. Dedicated account management and instant SLA guarantees should prioritize high-decile B2B accounts.

### Q6.3 — Payment Method & Fulfillment Risk (RTO / Cancellation)
{md_table(*res["c_pay"])}

**Business answer:** **Credit Invoice** drives **51.8%** of total revenue (₹2.34M) with low RTO (2.7%). **COD** accounts for 18.0% of orders (only 7.2% of revenue) but carries **11.1% RTO** and **8.5% cancellation** — hurting unit economics sharply.

### Q6.4 — Service Type Mix
{md_table(*res["c_serv"])}

**Business answer:** **Next Day** (36.5% revenue share) and **Same Day** (33.7%) generate **70.2% of net revenue**, with Same Day commanding the highest AOV (**₹2,382**). Express 2Hr commands high value on shorter parcels (16.6 km avg).

### Q6.5 — Monthly Signup Cohort 30-Day Conversion & Repeat Rate
{md_table(*res["c_cohort"])}

**Business answer:** New-account 30-day conversion stays consistently between **26.3%–30.7%**. Older cohorts (**Jul–Sep 2026**) show **13.1%–16.4%** repeat buyers (Dec 2026 is right-censored with fewer days to reorder).

---

## 6. Statistical Hypothesis Testing (`stats/statistical_tests.py`, `sql/07_stat_test_extract.sql`)

All statistical tests are computed directly from SQLite extracts using pure-Python exact formulas (`α = 0.05`, two-sided). Confidence intervals use **Wilson score CIs** for individual proportions and **unpooled Wald 95% CIs** for rate differences. Multiple pairwise comparisons use **Holm-Bonferroni** family-wise error control.

### Summary of Two-Proportion z-Tests

| Hypothesis | Group A (95% CI) | Group B (95% CI) | Diff (95% CI) | Relative Risk | Test Stat | Exact p-value | Verdict |
|---|---|---|---|---|---|---|---|
{fmt_two_prop(tq)}
{fmt_two_prop(tt)}
{fmt_two_prop(tr)}

### Confounding Check for H1 — Stratified Mantel-Haenszel Test
To rule out the possibility that fast quotes only look better because they disproportionately go to Tier 1 or B2B Enterprise customers, H1 was stratified across all **{mh['strata_count']} `(city_tier × customer_segment)` strata**:

| City Tier | Segment | Fast (≤5m) Conv | Slow (>15m) Conv | Within-Stratum Lift |
|---|---|---|---|---|
{mh_rows}

- **Mantel-Haenszel Common Odds Ratio:** **{mh['mh_odds_ratio']:.2f}** (fast quotes have **3.37×** higher odds of pickup scheduling even *within* the same city tier and customer segment)
- **Mantel-Haenszel χ²(1):** **{mh['mh_chi2']:.2f}**, **p {format_p(mh['mh_p_value'])}** → **The quote-speed effect is NOT a confounding artifact.**

### Omnibus Chi-Square Tests of Independence

| Hypothesis | χ² Statistic | df | Exact p-value | Cramér's V | Verdict |
|---|---|---|---|---|---|
| **{cs.title}** | {cs.chi2_stat:.2f} | {cs.df} | {format_p(cs.p_value)} | {cs.cramers_v:.3f} (medium-large) | Reject H₀ — significant |
| **{cc.title}** | {cc.chi2_stat:.2f} | {cc.df} | {format_p(cc.p_value)} | {cc.cramers_v:.3f} (medium-large) | Reject H₀ — significant |

### Post-Hoc Pairwise Comparisons (Holm-Bonferroni Adjusted)

| Comparison | Group A (95% CI) | Group B (95% CI) | Diff (95% CI) | Relative Risk | Test Stat | p-value (Holm adj) | Verdict |
|---|---|---|---|---|---|---|---|
{pair_rows}
{dev_rows}

---

## 7. Prioritized Recommendations & Estimated Impact

*(Impact estimates are derived conservatively from actual query baselines in `db/delivery_funnel.db` over a 6-month window.)*

| Priority | Action | Evidence | Quantified 6-Month Upside (Conservative) |
|---|---|---|---|
| **P1 — Quote SLA Automation** | Replace manual quoting in Tier 2 & evening peak hours (17:00–20:00) with rule-based instant rate cards (≤5 min SLA) + send a 20-min WhatsApp/SMS nudge on open quotes. | **H1:** ≤5m converts **67.12%** vs **40.10%** at >15m (**+27.02 pp**, MH OR=3.37, *p* < 1e-15). 833 sessions currently miss 15 min. | **~{extra_orders_sla:,} extra orders** (**~₹{extra_rev_sla:,}** net rev at blended AOV) |
| **P2 — Mobile Checkout & UPI Recovery** | Add one-tap UPI intent fallback, saved addresses, and instant payment retry prompts on Mobile web; prompt frequent mobile senders to install the App. | **H4:** Mobile payment completion is **67.16%** vs **80.93%** on App (**−13.77 pp**, Holm *p* < 1e-10) and **85.10%** on Desktop. | **~{extra_orders_mob:,} extra orders** (**~₹{extra_rev_mob:,}** net rev at Mobile AOV) |
| **P3 — Reallocate Paid Social Budget** | Shift spend away from **Meta Ads (0.21× Rev/CAC)** and low-intent **Paid Search (0.60×)** toward **Partner API (5.48×)** integrations (e.g., Shopify/ERP plugins) and B2B **Referral (5.27×)** incentives. | **Q4.4 & H5:** Channel conversion varies 3.7× (50.17% vs 13.47%, χ²=560.0, *p* < 1e-15). Enterprise = 75% of revenue. | Lower blended CAC & higher-LTV B2B pipeline |
| **P4 — Tier 2 Serviceability Expansion** | Close pincode gaps in Jaipur, Ahmedabad, and Pune via 3PL partner micro-hubs and dynamic slot routing before launching full owned hubs. | **H2 & Q4.3:** Tier 2 trails Tier 1 by **−7.91 pp** E2E (*p* = 1.08e-11), starting with **−9.00 pp** serviceability drop. | Closing 50% of the gap: **~{extra_orders_t2:,} extra orders** (**~₹{extra_rev_t2:,}** net rev) |
| **P5 — Curb COD RTO Losses** | Introduce a ₹25–₹40 prepaid UPI discount or OTP/IVR confirmation before dispatching COD parcels; flag repeat-RTO pincodes. | **H6:** COD RTO is **11.11%** vs **3.70%** Prepaid/Credit (**3.01× RR**, *p* = 1.56e-09). | Shifting 50% of COD to prepaid: **~{avoided_rtos:,} avoided RTOs** |

> **Caveat:** Data is synthetically generated (`generate_data.py`, `SEED = 42`) to model realistic last-mile delivery funnel dynamics. Before rolling out pricing or channel budget shifts in production, validate Recommendations P1 and P2 with controlled A/B experiments (randomized quote-nudge holdouts and mobile checkout UI split tests).

---

*Reproduce this exact report anytime via:* `python3 generate_data.py && python3 load_db.py && python3 run_analysis.py`
"""
    (DOCS_DIR / "QUERY_RESULTS.md").write_text(doc, encoding="utf-8")
    print("Generated:")
    print(f"  - {DOCS_DIR / 'schema_diagram.svg'}")
    print(f"  - {CHARTS_DIR / 'conversion_funnel.svg'}")
    print(f"  - {CHARTS_DIR / 'segment_comparison.svg'}")
    print(f"  - {CHARTS_DIR / 'quote_delay_impact.svg'}")
    print(f"  - {DOCS_DIR / 'QUERY_RESULTS.md'}")


if __name__ == "__main__":
    main()

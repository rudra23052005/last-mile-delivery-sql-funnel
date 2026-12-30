# Last-Mile Delivery Conversion Funnel — SQL Analysis (Stage 2)

End-to-end SQL conversion funnel analysis for a last-mile delivery company (**enquiry → purchase**) using 6 months of event logs (Jul–Dec 2026), built on a **normalized 3NF relational schema** with **CTEs, multi-table JOINs, window functions, and rigorous statistical hypothesis testing**.

![Conversion Funnel](charts/conversion_funnel.svg)

---

## Key Headline Findings

- **Overall Conversion:** **2,145 orders** from **7,637 deduplicated sessions** (**28.09%** session conversion; **30.55%** unique customer conversion) generating **₹4,510,603.40** net revenue (AOV: **₹2,103**).
- **Biggest Funnel Leak:** **`quote_generated → pickup_scheduled`** loses **2,471 sessions (−42.12% step drop)** — accounting for **44.99%** of all exits.
- **Statistically Proven Claim (H1):** Quotes delivered **≤ 5 min** convert **+27.02 pp higher** than quotes taking **> 15 min** (**67.12%** vs **40.10%**, 95% CI: +23.24 to +30.80 pp, *z* = 13.94, *p* < 1e-15). Holds even after Mantel-Haenszel stratification across all 6 `(city_tier × customer_segment)` strata (**MH OR = 3.37**, *p* < 1e-15).
- **Segment Gap (H2 & H3):** **B2B Enterprise** drives **75.0% of net revenue** from 17.0% of enquiries (54.29% conv vs 16.85% D2C; χ² = 665.30, *p* < 1e-15). **Tier 2** cities trail Tier 1 by **−7.91 pp** (*p* = 1.08e-11), starting at serviceability (−9.00 pp).
- **Checkout Friction (H4) & Channel ROI (H5):** Mobile web loses **32.84%** at payment vs **14.90%** Desktop and **19.07%** App (*p* < 1e-10). **Partner API** (5.48× Rev/CAC) and **Referral** (5.27×) vastly outperform **Meta Ads** (0.21×) and **Paid Search** (0.60×).
- **COD RTO Risk (H6):** Cash on Delivery suffers **3.01×** higher Return-to-Origin (**11.11%** vs **3.70%**, *p* = 1.56e-09).

---

## Assignment Deliverables Map

| Requirement | Deliverable File |
|---|---|
| Normalized SQL schema & data loading | [`sql/01_schema.sql`](sql/01_schema.sql), [`load_db.py`](load_db.py), [`sql/02_data_quality_checks.sql`](sql/02_data_quality_checks.sql) |
| Schema diagram (Mermaid ER + SVG + data dictionary) | [`docs/schema_diagram.md`](docs/schema_diagram.md), [`docs/schema_diagram.svg`](docs/schema_diagram.svg) |
| Funnel query with drop-offs (CTEs, JOINs, window funcs) | [`sql/03_funnel_analysis.sql`](sql/03_funnel_analysis.sql) |
| Segment comparison (customer type, city/tier, channel, device) | [`sql/04_segment_comparison.sql`](sql/04_segment_comparison.sql) |
| Drop-off reasons, quote SLA, timing velocity & peak hours | [`sql/05_timing_and_dropoffs.sql`](sql/05_timing_and_dropoffs.sql) |
| Cohorts, repeat behavior, Pareto revenue & RTO risk | [`sql/06_cohort_and_revenue.sql`](sql/06_cohort_and_revenue.sql) |
| Statistical testing (p-values, 95% Wilson CIs, Mantel-Haenszel) | [`sql/07_stat_test_extract.sql`](sql/07_stat_test_extract.sql), [`stats/statistical_tests.py`](stats/statistical_tests.py) |
| Full query-results document, business answers & recommendations | [`docs/QUERY_RESULTS.md`](docs/QUERY_RESULTS.md) |
| Visual charts | [`charts/conversion_funnel.svg`](charts/conversion_funnel.svg), [`charts/segment_comparison.svg`](charts/segment_comparison.svg), [`charts/quote_delay_impact.svg`](charts/quote_delay_impact.svg) |

---

## Quick Preview

![Segment Comparison](charts/segment_comparison.svg)
![Quote Response Speed vs Conversion](charts/quote_delay_impact.svg)

---

## How to Reproduce (Zero External Dependencies)

Uses only **Python 3.12+ standard library** (`sqlite3`, `csv`, `math`, `random`) — no `pip install` needed.

```bash
# 1. Generate reproducible synthetic dataset (SEED = 42) into ./data/
python3 generate_data.py

# 2. Build normalized SQLite DB (db/delivery_funnel.db) & enforce foreign keys
python3 load_db.py

# 3. Execute all SQL queries, run statistical tests, regenerate SVGs & docs/QUERY_RESULTS.md
python3 run_analysis.py
```

### Repository Structure

```text
last-mile-delivery-sql-funnel/
├── generate_data.py              # Reproducible synthetic event & dimension generator
├── load_db.py                    # Schema creation + CSV loader + FK check
├── run_analysis.py               # Runs SQL + stats + generates SVGs & QUERY_RESULTS.md
├── data/                         # Generated CSV datasets (channels, cities, customers, events, orders)
├── db/delivery_funnel.db         # Pre-built SQLite database (7.86 MB)
├── sql/
│   ├── 01_schema.sql             # 3NF schema, constraints, indexes & v_clean_funnel_events view
│   ├── 02_data_quality_checks.sql
│   ├── 03_funnel_analysis.sql
│   ├── 04_segment_comparison.sql
│   ├── 05_timing_and_dropoffs.sql
│   ├── 06_cohort_and_revenue.sql
│   └── 07_stat_test_extract.sql
├── stats/
│   └── statistical_tests.py      # Two-proportion z-test, Wilson CIs, chi-square, Holm, Mantel-Haenszel
├── charts/                       # Vector SVG charts (rendered natively on GitHub)
└── docs/
    ├── schema_diagram.md         # Mermaid ER diagram + data dictionary
    ├── schema_diagram.svg        # Vector ER diagram
    └── QUERY_RESULTS.md          # Complete outputs, business answers, stat tests & recommendations
```

> **Note on data:** Since no external raw dataset was supplied, `generate_data.py` synthesizes a realistic, reproducible last-mile delivery event log (`SEED = 42`) including 196 duplicate retry-tap events to demonstrate production-grade SQL deduplication. Every SQL script runs identically on real data matching the schema in `sql/01_schema.sql`.

# Query Results & Business Insights Report
**Project:** Stage 2 · SQL Analysis — Last-Mile Delivery Conversion Funnel (Enquiry to Purchase)  
**Period Covered:** July 1, 2026 – December 31, 2026 (6 months, 8 Indian cities, 6 acquisition channels)  
**Database:** SQLite 3.45+ (`db/delivery_funnel.db`, normalized 3NF schema — see [Schema Diagram](schema_diagram.md))

---

## Executive Summary

| KPI | Value |
|---|---|
| Total Enquiries (deduplicated sessions) | **7,637** (across **6,200** unique accounts) |
| Duplicate Retry Events Cleaned | **196** (140 at enquiry, 56 at payment) |
| Completed Orders | **2,145** |
| End-to-End Session Conversion Rate | **28.09%** (Unique customer conversion: **30.55%**) |
| Total Net Realized Revenue | **₹4,510,603.40** (AOV: **₹2,103**) |
| Single Largest Drop-Off Stage | **Quote → Pickup Scheduled: −2,471 sessions (−42.12% step drop, 45.0% of all exits)** |
| Headline Statistically Proven Claim | Quotes delivered **≤ 5 min** convert **+27.02 pp** higher than **> 15 min** (67.12% vs 40.10%, *p* < 1e-15; Mantel-Haenszel OR = **3.37**) |

![Conversion Funnel](../charts/conversion_funnel.svg)

---

## 1. Data Quality & Integrity Audit (`sql/02_data_quality_checks.sql`)

### Q2.1 — Row Counts & Date Coverage
| table_name | row_count | min_date | max_date |
| --- | --- | --- | --- |
| channels | 6 | — | — |
| cities | 8 | — | — |
| customers | 6,200 | 2026-07-01 | 2026-12-31 |
| events_raw | 28,794 | 2026-07-01 07:42:14 | 2026-12-31 20:55:10 |
| events_clean_view | 28,598 | 2026-07-01 07:42:14 | 2026-12-31 20:55:10 |
| orders | 2,145 | 2026-07-01 09:13:39 | 2026-12-31 20:55:10 |

**Business answer:** Six full months of operational data are loaded cleanly across 5 relational tables (6 channels, 8 cities, 6,200 accounts, 28,794 raw events, and 2,145 orders). The deduplicated analytical view `v_clean_funnel_events` holds 28,598 unique session-stage rows.

### Q2.2 — Duplicate Retry Events Detected per Stage
| event_name | raw_events | unique_sessions | duplicate_retries_removed | duplicate_pct |
| --- | --- | --- | --- | --- |
| enquiry_submitted | 7,777 | 7,637 | 140 | 1.80 |
| serviceability_checked | 6,798 | 6,798 | 0 | 0 |
| quote_generated | 5,867 | 5,867 | 0 | 0 |
| pickup_scheduled | 3,396 | 3,396 | 0 | 0 |
| payment_initiated | 2,811 | 2,755 | 56 | 1.99 |
| purchase_completed | 2,145 | 2,145 | 0 | 0 |

**Business answer:** Mobile/web users double-tap submit buttons roughly **1.8%–2.0%** of the time on `enquiry_submitted` and `payment_initiated`. Without deduplication, top-of-funnel volume would look 1.83% larger and payment attempts 2.03% larger — subtly skewing payment drop-off metrics downward.

### Q2.3 — Referential Integrity & Reconciliation Checks
| check_name | issue_count | status |
| --- | --- | --- |
| orphan_event_customers | 0 | PASS |
| orders_without_purchase_event | 0 | PASS |
| quote_vs_order_price_mismatch | 0 | PASS |
| net_revenue_math_error | 0 | PASS |
| out_of_order_stage_timestamps | 0 | PASS |

**Business answer:** Every integrity check passes with **0 issues**: no orphan customer records, 100% of orders link to a `purchase_completed` event, every order matches its quoted price, net revenue math (`gross − discount`) is exact, and zero stage timestamps run out of order.

---

## 2. Core Conversion Funnel Analysis (`sql/03_funnel_analysis.sql`)

### Q3.1 — Overall 6-Stage Session Conversion Funnel
| stage_order | funnel_stage | sessions_reached | dropped_from_prev | step_conversion_pct | step_drop_off_pct | cumulative_conversion_pct | share_of_total_dropoffs_pct |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | enquiry_submitted | 7,637 | 0 | — | — | 100 | — |
| 2 | serviceability_checked | 6,798 | 839 | 89.01 | 10.99 | 89.01 | 15.28 |
| 3 | quote_generated | 5,867 | 931 | 86.30 | 13.70 | 76.82 | 16.95 |
| 4 | pickup_scheduled | 3,396 | 2,471 | 57.88 | 42.12 | 44.47 | 44.99 |
| 5 | payment_initiated | 2,755 | 641 | 81.12 | 18.88 | 36.07 | 11.67 |
| 6 | purchase_completed | 2,145 | 610 | 77.86 | 22.14 | 28.09 | 11.11 |

**Business answer:** Out of **7,637** enquiry sessions, **2,145 (28.09%)** become paid orders. Nearly half of all losses (**2,471 sessions, 44.99% of all drop-offs**) happen at a single step: **`quote_generated → pickup_scheduled`** (42.12% step drop). Secondary leaks occur at `payment_initiated → purchase_completed` (**22.14%** drop) and `pickup_scheduled → payment_initiated` (**18.88%** drop).

### Q3.2 — Unique Customer-Level Funnel
| stage_order | funnel_stage | unique_customers | customers_dropped | step_conversion_pct | cumulative_conversion_pct |
| --- | --- | --- | --- | --- | --- |
| 1 | enquiry_submitted | 6,200 | 0 | — | 100 |
| 2 | serviceability_checked | 5,600 | 600 | 90.32 | 90.32 |
| 3 | quote_generated | 4,906 | 694 | 87.61 | 79.13 |
| 4 | pickup_scheduled | 2,939 | 1,967 | 59.91 | 47.40 |
| 5 | payment_initiated | 2,399 | 540 | 81.63 | 38.69 |
| 6 | purchase_completed | 1,894 | 505 | 78.95 | 30.55 |

**Business answer:** Across unique accounts (collapsing repeat enquiries), **1,894 of 6,200 customers (30.55%)** convert at least once — 2.46 pp higher than the session rate, showing that returning leads frequently convert on a follow-up enquiry.

### Q3.3 — Monthly Funnel Trend & MoM Conversion Delta
| enquiry_month | enquiries | quotes_sent | pickups_scheduled | purchases | quote_to_pickup_pct | e2e_conv_pct | mom_conv_delta_pp | net_revenue_inr |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-07 | 1,093 | 839 | 458 | 272 | 54.59 | 24.89 | — | 534,774.39 |
| 2026-08 | 1,228 | 929 | 561 | 361 | 60.39 | 29.40 | 4.51 | 751,810.88 |
| 2026-09 | 1,375 | 1,057 | 600 | 377 | 56.76 | 27.42 | -1.98 | 784,965.85 |
| 2026-10 | 1,350 | 1,042 | 616 | 411 | 59.12 | 30.44 | 3.02 | 922,270.79 |
| 2026-11 | 1,318 | 1,004 | 624 | 393 | 62.15 | 29.82 | -0.62 | 793,347.02 |
| 2026-12 | 1,273 | 996 | 537 | 331 | 53.92 | 26 | -3.82 | 723,434.47 |

**Business answer:** Festive peak months (**Oct–Nov 2026**) delivered the strongest quote-to-pickup conversion (**59.1%–62.2%**) and peak monthly revenue (**₹922K in October**). December dipped **−3.82 pp MoM** to 26.00% overall conversion, driven by a sharp drop in `quote_to_pickup_pct` (53.92%) — warranting operational review of year-end quote turnaround and pricing competitiveness. Revenue across all 6 enquiry months reconciles to **₹4,510,603.40** (exact match to `orders`).

### Q3.4 — Raw vs. Deduplicated Funnel Comparison
| event_name | raw_event_rows | clean_session_events | inflated_rows_removed | inflation_pct |
| --- | --- | --- | --- | --- |
| enquiry_submitted | 7,777 | 7,637 | 140 | 1.83 |
| serviceability_checked | 6,798 | 6,798 | 0 | 0 |
| quote_generated | 5,867 | 5,867 | 0 | 0 |
| pickup_scheduled | 3,396 | 3,396 | 0 | 0 |
| payment_initiated | 2,811 | 2,755 | 56 | 2.03 |
| purchase_completed | 2,145 | 2,145 | 0 | 0 |

**Business answer:** Removing the **196** inflated retry rows prevents reporting artificially inflated enquiry volume and payment-stage friction. Using `v_clean_funnel_events` establishes a single source of truth for all downstream dashboards.

---

## 3. Segment Comparisons (`sql/04_segment_comparison.sql`)

![Segment Comparison with 95% Wilson CIs](../charts/segment_comparison.svg)

### Q4.1 — Customer Segment Funnel & Revenue Share
| customer_segment | enquiries | share_of_enquiries_pct | enq_to_serv_pct | serv_to_quote_pct | quote_to_pickup_pct | pay_to_purch_pct | orders | e2e_conv_pct | avg_quote_mins | aov_inr | total_net_revenue_inr | share_of_revenue_pct | revenue_per_enquiry_inr |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| B2B_Enterprise | 1,295 | 17 | 93.59 | 91.67 | 77.77 | 88.21 | 703 | 54.29 | 8.70 | 4,811 | 3,381,970 | 75 | 2,612 |
| B2B_SMB | 2,828 | 37 | 89.25 | 86.45 | 60.77 | 78.13 | 850 | 30.06 | 8.70 | 1,125 | 956,236 | 21.20 | 338 |
| D2C_Individual | 3,514 | 46 | 87.14 | 84.06 | 46.85 | 68.05 | 592 | 16.85 | 8.30 | 291 | 172,398 | 3.80 | 49 |

**Business answer:** **B2B Enterprise** drives **75.0% of total revenue (₹3.38M)** from just **17.0% of enquiries** — generating **₹2,612 per enquiry** (53× higher than D2C's **₹49**). **D2C Individual** generates 46% of enquiry volume but converts at only **16.85%**, with severe friction at quote acceptance (46.85%) and payment completion (68.05%).

### Q4.2 — City Tier Comparison
| city_tier | enquiries | enq_to_serv_pct | serv_to_quote_pct | quote_to_pickup_pct | pay_to_purch_pct | orders | e2e_conv_pct | avg_quote_mins | aov_inr | total_net_revenue_inr |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Tier 1 | 5,608 | 91.41 | 87.85 | 59.56 | 78.53 | 1,693 | 30.19 | 7.60 | 2,097 | 3,549,475 |
| Tier 2 | 2,029 | 82.41 | 81.58 | 52.35 | 75.46 | 452 | 22.28 | 11.60 | 2,126 | 961,129 |

**Business answer:** **Tier 2 cities convert 7.91 pp lower** than Tier 1 (22.28% vs 30.19%), even though their average order value is nearly identical (₹2,126 vs ₹2,097). The Tier 2 penalty starts at the very first gate — **serviceability falls 9.00 pp** (82.41% vs 91.41%) and average quote time is **53% slower** (11.6 min vs 7.6 min).

### Q4.3 — City-Level Ranking & Hub Density
| conv_rank | city_name | city_tier | hub_count | enquiries | serviceability_pct | quote_to_pickup_pct | orders | e2e_conv_pct | avg_quote_mins | net_revenue_inr |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Bengaluru | Tier 1 | 16 | 1,314 | 92.16 | 60.26 | 426 | 32.42 | 7.80 | 985,032 |
| 2 | Chennai | Tier 1 | 10 | 679 | 90.87 | 61.33 | 208 | 30.63 | 7.30 | 393,986 |
| 3 | Mumbai | Tier 1 | 18 | 1,464 | 91.80 | 59.21 | 446 | 30.46 | 7.30 | 959,196 |
| 4 | Hyderabad | Tier 1 | 12 | 872 | 91.40 | 57.86 | 255 | 29.24 | 7.80 | 477,669 |
| 5 | Delhi NCR | Tier 1 | 21 | 1,279 | 90.46 | 59.45 | 358 | 27.99 | 7.70 | 733,591 |
| 6 | Jaipur | Tier 2 | 4 | 623 | 83.47 | 54.93 | 155 | 24.88 | 11 | 373,113 |
| 7 | Ahmedabad | Tier 2 | 6 | 628 | 81.53 | 50.48 | 134 | 21.34 | 12.30 | 260,396 |
| 8 | Pune | Tier 2 | 7 | 778 | 82.26 | 51.73 | 163 | 20.95 | 11.40 | 327,621 |

**Business answer:** **Bengaluru (32.42%)**, **Chennai (30.63%)**, and **Mumbai (30.46%)** lead conversion, while the three Tier 2 cities — **Jaipur (24.88%, 4 hubs)**, **Ahmedabad (21.34%, 6 hubs)**, and **Pune (20.95%, 7 hubs)** — sit at the bottom with **11.0–12.3 min** average quote times and **81.5%–83.5%** serviceability (vs 90.5%–92.2% in Tier 1).

### Q4.4 — Acquisition Channel Efficiency & Cost per Order
| conv_rank | channel_name | channel_group | enquiries | orders | quote_to_pickup_pct | e2e_conv_pct | est_cac_per_lead_inr | est_cost_per_order_inr | net_revenue_inr | rev_to_cac_ratio |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Partner API | Ecosystem | 905 | 454 | 77.08 | 50.17 | 320 | 493 | 1,226,353 | 5.48 |
| 2 | Field Sales | Outbound B2B | 782 | 345 | 69.38 | 44.12 | 1,450 | 2,278 | 1,256,586 | 1.60 |
| 3 | Referral | Organic Advocacy | 988 | 348 | 65.26 | 35.22 | 180 | 400 | 732,599 | 5.27 |
| 4 | Organic Search | Inbound | 1,753 | 438 | 54.94 | 24.99 | 240 | 802 | 608,319 | 1.73 |
| 5 | Paid Search | Paid Digital | 1,487 | 328 | 51.30 | 22.06 | 680 | 2,540 | 498,024 | 0.60 |
| 6 | Meta Ads | Paid Social | 1,722 | 232 | 43.01 | 13.47 | 590 | 3,807 | 188,721 | 0.21 |

**Business answer:** **Partner API** (50.17% conversion, **5.48× Rev/CAC**) and **Referral** (35.22%, **5.27× Rev/CAC**) are the highest-ROI growth engines. Conversely, **Paid Search** (**0.60× Rev/CAC**) and **Meta Ads** (**0.21× Rev/CAC**, ₹3,807 cost per order on predominantly D2C leads) lose money on first-order revenue and consume disproportionate top-of-funnel effort.

### Q4.5 — Device Type Funnel & Payment Drop-Off
| device_type | enquiries | quote_to_pickup_pct | pickup_to_pay_pct | pay_to_purch_pct | payment_dropoff_pct | orders | e2e_conv_pct | aov_inr |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Desktop | 2,522 | 62.91 | 84.88 | 85.10 | 14.90 | 908 | 36 | 2,936 |
| App | 1,984 | 59.93 | 83.43 | 80.93 | 19.07 | 607 | 30.59 | 1,554 |
| Mobile | 3,131 | 52.34 | 75.65 | 67.16 | 32.84 | 630 | 20.12 | 1,431 |

**Business answer:** **Mobile web loses 32.84% of customers after they initiate payment** — more than **double Desktop's 14.90%** and **13.77 pp worse than App (19.07%)**. Mobile accounts for the largest share of enquiries (3,131), making mobile checkout UX and UPI retry reliability an immediate lever.

---

## 4. Drop-Off Diagnostics, Quote SLA & Peak Hours (`sql/05_timing_and_dropoffs.sql`)

![Quote Response Speed vs Conversion](../charts/quote_delay_impact.svg)

### Q5.1 — Top Drop-Off Reasons by Exit Stage
| stage_order | transition_failed | drop_off_reason | dropped_sessions | share_of_stage_pct | share_of_all_dropoffs_pct |
| --- | --- | --- | --- | --- | --- |
| 1 | enquiry -> serviceability | pincode_unserviceable | 434 | 51.70 | 7.90 |
| 1 | enquiry -> serviceability | route_capacity_full | 232 | 27.70 | 4.20 |
| 1 | enquiry -> serviceability | abandoned_no_reason | 173 | 20.60 | 3.20 |
| 2 | serviceability -> quote | quote_system_timeout | 380 | 40.80 | 6.90 |
| 2 | serviceability -> quote | incomplete_package_details | 347 | 37.30 | 6.30 |
| 2 | serviceability -> quote | abandoned_no_reason | 204 | 21.90 | 3.70 |
| 3 | quote -> pickup_scheduled | quote_too_expensive | 904 | 36.60 | 16.50 |
| 3 | quote -> pickup_scheduled | competitor_chosen | 573 | 23.20 | 10.40 |
| 3 | quote -> pickup_scheduled | no_same_day_slot | 381 | 15.40 | 6.90 |
| 3 | quote -> pickup_scheduled | abandoned_no_reason | 323 | 13.10 | 5.90 |
| 3 | quote -> pickup_scheduled | slow_quote_response | 290 | 11.70 | 5.30 |
| 4 | pickup -> payment_initiated | cod_unavailable | 232 | 36.20 | 4.20 |
| 4 | pickup -> payment_initiated | checkout_form_friction | 206 | 32.10 | 3.80 |
| 4 | pickup -> payment_initiated | abandoned_no_reason | 203 | 31.70 | 3.70 |
| 5 | payment -> purchase | payment_failure | 204 | 33.40 | 3.70 |
| 5 | payment -> purchase | upi_timeout | 178 | 29.20 | 3.20 |
| 5 | payment -> purchase | abandoned_no_reason | 96 | 15.70 | 1.70 |
| 5 | payment -> purchase | approval_pending | 96 | 15.70 | 1.70 |
| 5 | payment -> purchase | cod_unavailable | 36 | 5.90 | 0.70 |

**Business answer:** Excluding untagged exits (`abandoned_no_reason`: 999 sessions, 18.2%), the top 5 diagnosed root causes across the funnel are:
1. **`quote_too_expensive`** (904 exits, **16.5%** of all drop-offs) — concentrated at `quote → pickup`
2. **`competitor_chosen`** (573 exits, **10.4%**) — price/speed comparison loss
3. **`pincode_unserviceable`** (434 exits, **7.9%**) — predominantly Tier 2 coverage gaps
4. **`no_same_day_slot`** (381 exits, **6.9%**) — capacity constraint at scheduling
5. **`quote_system_timeout`** (380 exits, **6.9%**) — technical failures before quote delivery (`slow_quote_response` accounts for another **290 exits, 5.3%**)

### Q5.2 — Quote Response SLA Buckets
| quote_sla_bucket | quoted_sessions | share_of_quotes_pct | avg_response_mins | pickups_scheduled | quote_to_pickup_pct | purchases | quote_to_purchase_pct |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1. <= 5 mins (Instant) | 2,667 | 45.50 | 2.80 | 1,790 | 67.12 | 1,133 | 42.48 |
| 2. 5-15 mins (Fast) | 2,367 | 40.30 | 8.70 | 1,272 | 53.74 | 782 | 33.04 |
| 3. 15-30 mins (Slow) | 643 | 11 | 20.40 | 272 | 42.30 | 189 | 29.39 |
| 4. > 30 mins (Delayed) | 190 | 3.20 | 45.90 | 62 | 32.63 | 41 | 21.58 |

**Business answer:** Conversion collapses monotonically as quote latency rises: **67.12%** at `≤ 5 min` → **53.74%** at `5–15 min` → **42.30%** at `15–30 min` → **32.63%** at `> 30 min`. Roughly **14.2%** of all quotes (833 sessions) miss the 15-minute mark.

### Q5.3 — Stage-to-Stage Transition Time (Median & P90)
| stage_order | transition | transitions_count | avg_mins | median_mins | p90_mins |
| --- | --- | --- | --- | --- | --- |
| 1 | enquiry_submitted -> serviceability_checked | 6,798 | 1.39 | 1.42 | 2.32 |
| 2 | serviceability_checked -> quote_generated | 5,867 | 8.51 | 5.70 | 18 |
| 3 | quote_generated -> pickup_scheduled | 3,396 | 90.80 | 91 | 163 |
| 4 | pickup_scheduled -> payment_initiated | 2,755 | 12.92 | 14 | 24 |
| 5 | payment_initiated -> purchase_completed | 2,145 | 4.27 | 4.33 | 7.28 |

**Business answer:** Customers decide quickly once quoted or ready to pay: serviceability takes a median **1.42 min**, payment takes **4.33 min**. The slowest customer-side wait is **`quote_generated → pickup_scheduled`** (median **91 min**, P90 **163 min**), making that window ideal for automated SMS/WhatsApp quote nudges at the 20-minute mark.

### Q5.4 — Hour-of-Day Enquiry Pattern
| hour_bucket | enquiries | avg_quote_mins | orders | e2e_conv_pct | time_window |
| --- | --- | --- | --- | --- | --- |
| 00:00 | 88 | 6.20 | 27 | 30.68 | Off-Peak |
| 01:00 | 55 | 7.50 | 19 | 34.55 | Off-Peak |
| 02:00 | 42 | 6.10 | 13 | 30.95 | Off-Peak |
| 03:00 | 27 | 8.50 | 7 | 25.93 | Off-Peak |
| 04:00 | 25 | 10.20 | 5 | 20 | Off-Peak |
| 05:00 | 30 | 6.40 | 12 | 40 | Off-Peak |
| 06:00 | 60 | 9.50 | 20 | 33.33 | Off-Peak |
| 07:00 | 173 | 8.80 | 47 | 27.17 | Off-Peak |
| 08:00 | 290 | 8.80 | 83 | 28.62 | Off-Peak |
| 09:00 | 433 | 7.90 | 105 | 24.25 | Business Hours |
| 10:00 | 579 | 7.50 | 188 | 32.47 | Business Hours |
| 11:00 | 618 | 7.90 | 173 | 27.99 | Business Hours |
| 12:00 | 559 | 7.80 | 144 | 25.76 | Business Hours |
| 13:00 | 504 | 8 | 132 | 26.19 | Business Hours |
| 14:00 | 634 | 7.80 | 173 | 27.29 | Business Hours |
| 15:00 | 678 | 7.80 | 189 | 27.88 | Business Hours |
| 16:00 | 654 | 7.90 | 186 | 28.44 | Business Hours |
| 17:00 | 551 | 10.10 | 144 | 26.13 | Evening Peak |
| 18:00 | 495 | 10.20 | 141 | 28.48 | Evening Peak |
| 19:00 | 365 | 10.50 | 105 | 28.77 | Evening Peak |
| 20:00 | 284 | 10.60 | 82 | 28.87 | Evening Peak |
| 21:00 | 242 | 8.40 | 77 | 31.82 | Off-Peak |
| 22:00 | 155 | 10.70 | 43 | 27.74 | Off-Peak |
| 23:00 | 96 | 7.60 | 30 | 31.25 | Off-Peak |

**Business answer:** Peak evening enquiries (**17:00–20:00**) exhibit noticeably longer average quote response times (**10.1–10.6 min** vs **7.8–8.0 min** midday), signalling ops/quoting capacity strain during late-afternoon dispatch windows.

---

## 5. Cohort, Repeat Behavior, Pareto & Fulfillment Risk (`sql/06_cohort_and_revenue.sql`)

### Q6.1 — Repeat Enquiry & Order Rate by Segment
| customer_segment | customers | avg_enquiries_per_customer | repeat_enquirer_pct | buying_customers | repeat_buyer_pct | avg_rev_per_buyer_inr |
| --- | --- | --- | --- | --- | --- | --- |
| B2B_Enterprise | 822 | 1.58 | 38.40 | 536 | 23.90 | 6,310 |
| B2B_SMB | 2,172 | 1.30 | 24.20 | 775 | 9.20 | 1,234 |
| D2C_Individual | 3,206 | 1.10 | 9.60 | 583 | 1.50 | 296 |

**Business answer:** **23.9% of B2B Enterprise buyers** place repeat orders within the 6-month window (average ₹6,310 revenue per buying account), versus only **1.5% of D2C buyers**. Retaining and expanding Enterprise accounts yields massively higher lifetime leverage.

### Q6.2 — Revenue Concentration (Buyer Deciles)
| rev_decile | buyers | orders | decile_revenue_inr | revenue_share_pct | cumulative_revenue_share_pct | avg_buyer_rev_inr |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 190 | 349 | 1,921,596 | 42.60 | 42.60 | 10,114 |
| 2 | 190 | 200 | 958,902 | 21.30 | 63.90 | 5,047 |
| 3 | 190 | 233 | 598,981 | 13.30 | 77.10 | 3,153 |
| 4 | 190 | 219 | 320,482 | 7.10 | 84.20 | 1,687 |
| 5 | 189 | 190 | 233,098 | 5.20 | 89.40 | 1,233 |
| 6 | 189 | 189 | 184,203 | 4.10 | 93.50 | 975 |
| 7 | 189 | 194 | 130,733 | 2.90 | 96.40 | 692 |
| 8 | 189 | 193 | 74,215 | 1.60 | 98 | 393 |
| 9 | 189 | 189 | 52,684 | 1.20 | 99.20 | 279 |
| 10 | 189 | 189 | 35,709 | 0.80 | 100 | 189 |

**Business answer:** Revenue is heavily concentrated: the **top 10% of buying customers generate 42.6% of total revenue**, and the **top 30% drive 77.1%**. Dedicated account management and instant SLA guarantees should prioritize high-decile B2B accounts.

### Q6.3 — Payment Method & Fulfillment Risk (RTO / Cancellation)
| payment_method | orders | order_share_pct | aov_inr | net_revenue_inr | delivered_pct | cancelled_pct | rto_pct |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Credit_Invoice | 631 | 29.40 | 3,705 | 2,337,988 | 87.30 | 5.40 | 2.70 |
| Prepaid_UPI | 776 | 36.20 | 1,421 | 1,102,426 | 85.60 | 5.50 | 4.50 |
| Prepaid_Card | 351 | 16.40 | 2,122 | 744,886 | 88.60 | 3.10 | 3.70 |
| COD | 387 | 18 | 841 | 325,304 | 75.50 | 8.50 | 11.10 |

**Business answer:** **Credit Invoice** drives **51.8%** of total revenue (₹2.34M) with low RTO (2.7%). **COD** accounts for 18.0% of orders (only 7.2% of revenue) but carries **11.1% RTO** and **8.5% cancellation** — hurting unit economics sharply.

### Q6.4 — Service Type Mix
| service_type | orders | order_share_pct | avg_distance_km | avg_weight_kg | aov_inr | net_revenue_inr | revenue_share_pct |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Next_Day | 756 | 35.20 | 19.20 | 23.90 | 2,175 | 1,644,331 | 36.50 |
| Same_Day | 638 | 29.70 | 18.50 | 21.80 | 2,382 | 1,519,935 | 33.70 |
| Standard_48Hr | 453 | 21.10 | 18.80 | 21.40 | 1,602 | 725,617 | 16.10 |
| Express_2Hr | 298 | 13.90 | 16.60 | 16.80 | 2,083 | 620,720 | 13.80 |

**Business answer:** **Next Day** (36.5% revenue share) and **Same Day** (33.7%) generate **70.2% of net revenue**, with Same Day commanding the highest AOV (**₹2,382**). Express 2Hr commands high value on shorter parcels (16.6 km avg).

### Q6.5 — Monthly Signup Cohort 30-Day Conversion & Repeat Rate
| cohort_month | cohort_customers | buyers_within_30d | conv_30d_pct | repeat_buyers | repeat_rate_of_buyers_pct | total_net_revenue_inr |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-07 | 1,049 | 277 | 26.41 | 48 | 15.70 | 790,055 |
| 2026-08 | 1,034 | 308 | 29.79 | 44 | 13.10 | 848,408 |
| 2026-09 | 1,055 | 294 | 27.87 | 56 | 16.40 | 867,166 |
| 2026-10 | 1,004 | 308 | 30.68 | 36 | 11 | 830,481 |
| 2026-11 | 1,028 | 304 | 29.57 | 21 | 6.70 | 619,911 |
| 2026-12 | 1,030 | 271 | 26.31 | 3 | 1.10 | 554,582 |

**Business answer:** New-account 30-day conversion stays consistently between **26.3%–30.7%**. Older cohorts (**Jul–Sep 2026**) show **13.1%–16.4%** repeat buyers (Dec 2026 is right-censored with fewer days to reorder).

---

## 6. Statistical Hypothesis Testing (`stats/statistical_tests.py`, `sql/07_stat_test_extract.sql`)

All statistical tests are computed directly from SQLite extracts using pure-Python exact formulas (`α = 0.05`, two-sided). Confidence intervals use **Wilson score CIs** for individual proportions and **unpooled Wald 95% CIs** for rate differences. Multiple pairwise comparisons use **Holm-Bonferroni** family-wise error control.

### Summary of Two-Proportion z-Tests

| Hypothesis | Group A (95% CI) | Group B (95% CI) | Diff (95% CI) | Relative Risk | Test Stat | Exact p-value | Verdict |
|---|---|---|---|---|---|---|---|
| **H1: Fast Quote (<=5 min) vs Slow Quote (>15 min) — Quote-to-Pickup Conversion** | Fast (<=5m): 1,790/2,667 = **67.12%** (65.3–68.9%) | Slow (>15m): 334/833 = **40.10%** (36.8–43.5%) | +27.02 pp (+23.24, +30.80) | 1.67× | z=13.94 | < 1e-15 | Reject H₀ — statistically significant |
| **H2: Tier 1 Cities vs Tier 2 Cities — End-to-End Conversion** | Tier 1: 1,693/5,608 = **30.19%** (29.0–31.4%) | Tier 2: 452/2,029 = **22.28%** (20.5–24.1%) | +7.91 pp (+5.74, +10.08) | 1.36× | z=6.80 | 1.08e-11 | Reject H₀ — statistically significant |
| **H6: COD vs Prepaid/Credit — Return-to-Origin (RTO) Rate** | COD: 43/387 = **11.11%** (8.4–14.6%) | Prepaid_or_Credit: 65/1,758 = **3.70%** (2.9–4.7%) | +7.41 pp (+4.16, +10.67) | 3.01× | z=6.04 | 1.56e-09 | Reject H₀ — statistically significant |

### Confounding Check for H1 — Stratified Mantel-Haenszel Test
To rule out the possibility that fast quotes only look better because they disproportionately go to Tier 1 or B2B Enterprise customers, H1 was stratified across all **6 `(city_tier × customer_segment)` strata**:

| City Tier | Segment | Fast (≤5m) Conv | Slow (>15m) Conv | Within-Stratum Lift |
|---|---|---|---|---|
| Tier 1 | B2B_Enterprise | 349/393 (88.8%) | 58/100 (58.0%) | +30.8 pp |
| Tier 1 | B2B_SMB | 587/835 (70.3%) | 95/205 (46.3%) | +24.0 pp |
| Tier 1 | D2C_Individual | 575/1015 (56.7%) | 55/210 (26.2%) | +30.5 pp |
| Tier 2 | B2B_Enterprise | 89/100 (89.0%) | 43/76 (56.6%) | +32.4 pp |
| Tier 2 | B2B_SMB | 92/148 (62.2%) | 49/114 (43.0%) | +19.2 pp |
| Tier 2 | D2C_Individual | 98/176 (55.7%) | 34/128 (26.6%) | +29.1 pp |

- **Mantel-Haenszel Common Odds Ratio:** **3.37** (fast quotes have **3.37×** higher odds of pickup scheduling even *within* the same city tier and customer segment)
- **Mantel-Haenszel χ²(1):** **201.96**, **p < 1e-15** → **The quote-speed effect is NOT a confounding artifact.**

### Omnibus Chi-Square Tests of Independence

| Hypothesis | χ² Statistic | df | Exact p-value | Cramér's V | Verdict |
|---|---|---|---|---|---|
| **H3: Customer Segment Independence — End-to-End Conversion** | 665.30 | 2 | < 1e-15 | 0.295 (medium-large) | Reject H₀ — significant |
| **H5: Acquisition Channel Independence — End-to-End Conversion** | 560.01 | 5 | < 1e-15 | 0.271 (medium-large) | Reject H₀ — significant |

### Post-Hoc Pairwise Comparisons (Holm-Bonferroni Adjusted)

| Comparison | Group A (95% CI) | Group B (95% CI) | Diff (95% CI) | Relative Risk | Test Stat | p-value (Holm adj) | Verdict |
|---|---|---|---|---|---|---|---|
| **B2B_Enterprise vs B2B_SMB** | B2B_Enterprise: 703/1,295 = **54.29%** (51.6–57.0%) | B2B_SMB: 850/2,828 = **30.06%** (28.4–31.8%) | +24.23 pp (+21.03, +27.43) | 1.81× | z=14.90 | < 1e-15 (Holm adj: < 1e-15) | Reject H₀ — statistically significant |
| **B2B_Enterprise vs D2C_Individual** | B2B_Enterprise: 703/1,295 = **54.29%** (51.6–57.0%) | D2C_Individual: 592/3,514 = **16.85%** (15.6–18.1%) | +37.44 pp (+34.46, +40.42) | 3.22× | z=25.96 | < 1e-15 (Holm adj: < 1e-15) | Reject H₀ — statistically significant |
| **B2B_SMB vs D2C_Individual** | B2B_SMB: 850/2,828 = **30.06%** (28.4–31.8%) | D2C_Individual: 592/3,514 = **16.85%** (15.6–18.1%) | +13.21 pp (+11.12, +15.30) | 1.78× | z=12.48 | < 1e-15 (Holm adj: < 1e-15) | Reject H₀ — statistically significant |
| **H4a: Desktop vs Mobile — Payment Completion Rate** | Desktop: 908/1,067 = **85.10%** (82.8–87.1%) | Mobile: 630/938 = **67.16%** (64.1–70.1%) | +17.93 pp (+14.25, +21.62) | 1.27× | z=9.48 | < 1e-15 (Holm adj: < 1e-15) | Reject H₀ — statistically significant |
| **H4b: App vs Mobile — Payment Completion Rate** | App: 607/750 = **80.93%** (78.0–83.6%) | Mobile: 630/938 = **67.16%** (64.1–70.1%) | +13.77 pp (+9.65, +17.88) | 1.21× | z=6.35 | 2.12e-10 (Holm adj: 2.12e-10) | Reject H₀ — statistically significant |

---

## 7. Prioritized Recommendations & Estimated Impact

*(Impact estimates are derived conservatively from actual query baselines in `db/delivery_funnel.db` over a 6-month window.)*

| Priority | Action | Evidence | Quantified 6-Month Upside (Conservative) |
|---|---|---|---|
| **P1 — Quote SLA Automation** | Replace manual quoting in Tier 2 & evening peak hours (17:00–20:00) with rule-based instant rate cards (≤5 min SLA) + send a 20-min WhatsApp/SMS nudge on open quotes. | **H1:** ≤5m converts **67.12%** vs **40.10%** at >15m (**+27.02 pp**, MH OR=3.37, *p* < 1e-15). 833 sessions currently miss 15 min. | **~155 extra orders** (**~₹325,965** net rev at blended AOV) |
| **P2 — Mobile Checkout & UPI Recovery** | Add one-tap UPI intent fallback, saved addresses, and instant payment retry prompts on Mobile web; prompt frequent mobile senders to install the App. | **H4:** Mobile payment completion is **67.16%** vs **80.93%** on App (**−13.77 pp**, Holm *p* < 1e-10) and **85.10%** on Desktop. | **~129 extra orders** (**~₹184,599** net rev at Mobile AOV) |
| **P3 — Reallocate Paid Social Budget** | Shift spend away from **Meta Ads (0.21× Rev/CAC)** and low-intent **Paid Search (0.60×)** toward **Partner API (5.48×)** integrations (e.g., Shopify/ERP plugins) and B2B **Referral (5.27×)** incentives. | **Q4.4 & H5:** Channel conversion varies 3.7× (50.17% vs 13.47%, χ²=560.0, *p* < 1e-15). Enterprise = 75% of revenue. | Lower blended CAC & higher-LTV B2B pipeline |
| **P4 — Tier 2 Serviceability Expansion** | Close pincode gaps in Jaipur, Ahmedabad, and Pune via 3PL partner micro-hubs and dynamic slot routing before launching full owned hubs. | **H2 & Q4.3:** Tier 2 trails Tier 1 by **−7.91 pp** E2E (*p* = 1.08e-11), starting with **−9.00 pp** serviceability drop. | Closing 50% of the gap: **~25 extra orders** (**~₹53,150** net rev) |
| **P5 — Curb COD RTO Losses** | Introduce a ₹25–₹40 prepaid UPI discount or OTP/IVR confirmation before dispatching COD parcels; flag repeat-RTO pincodes. | **H6:** COD RTO is **11.11%** vs **3.70%** Prepaid/Credit (**3.01× RR**, *p* = 1.56e-09). | Shifting 50% of COD to prepaid: **~14 avoided RTOs** |

> **Caveat:** Data is synthetically generated (`generate_data.py`, `SEED = 42`) to model realistic last-mile delivery funnel dynamics. Before rolling out pricing or channel budget shifts in production, validate Recommendations P1 and P2 with controlled A/B experiments (randomized quote-nudge holdouts and mobile checkout UI split tests).

---

*Reproduce this exact report anytime via:* `python3 generate_data.py && python3 load_db.py && python3 run_analysis.py`

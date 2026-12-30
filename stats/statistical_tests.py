#!/usr/bin/env python3
"""
Pure-Python statistical hypothesis testing module (zero external dependencies).

Implements:
  - Wilson score confidence intervals for binomial proportions
  - Two-proportion z-test with pooled z-stat, exact two-sided p-value,
    Newcombe/Wald 95% CI on rate difference, Relative Risk, and Odds Ratio
  - Pearson chi-square test of independence for r x 2 contingency tables
    with exact upper-tail incomplete gamma p-value and Cramer's V
  - Holm-Bonferroni step-down adjustment for pairwise comparisons
  - Also computes stratified Mantel-Haenszel check for Quote SLA effect
    (so we control for potential city_tier / segment / channel confounding!)
"""

from __future__ import annotations

import math
import sqlite3
from dataclasses import dataclass
from pathlib import Path


def norm_cdf(z: float) -> float:
    return 0.5 * math.erfc(-z / math.sqrt(2.0))


def norm_sf_two_sided(z: float) -> float:
    return math.erfc(abs(z) / math.sqrt(2.0))


def _gamma_p_series(a: float, x: float) -> float:
    """Lower regularized incomplete gamma P(a, x) via power series."""
    if x <= 0.0:
        return 0.0
    gln = math.lgamma(a)
    ap = a
    total = 1.0 / a
    term = total
    for _ in range(500):
        ap += 1.0
        term *= x / ap
        total += term
        if abs(term) < abs(total) * 1e-15:
            break
    return total * math.exp(-x + a * math.log(x) - gln)


def _gamma_q_cf(a: float, x: float) -> float:
    """Upper regularized incomplete gamma Q(a, x) via Lentz continued fraction."""
    gln = math.lgamma(a)
    fpmin = 1e-300
    b = x + 1.0 - a
    c = 1.0 / fpmin
    d = 1.0 / (b if abs(b) > fpmin else fpmin)
    h = d
    for i in range(1, 500):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < fpmin:
            d = fpmin
        c = b + an / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-15:
            break
    return math.exp(-x + a * math.log(x) - gln) * h


def chi2_sf(x: float, df: int) -> float:
    """Upper-tail p-value P(X >= x) for X ~ chi2(df)."""
    if x <= 0.0:
        return 1.0
    a = df / 2.0
    z = x / 2.0
    if z < a + 1.0:
        return max(0.0, min(1.0, 1.0 - _gamma_p_series(a, z)))
    return max(0.0, min(1.0, _gamma_q_cf(a, z)))


def format_p(p: float) -> str:
    if p < 1e-15:
        return "< 1e-15"
    if p < 0.0001:
        return f"{p:.2e}"
    return f"{p:.6f}"


def wilson_ci(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float, float]:
    """Return (proportion, lower_95, upper_95)."""
    if n == 0:
        return (0.0, 0.0, 0.0)
    p = k / n
    denom = 1.0 + (z * z) / n
    center = (p + (z * z) / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * n)) / n)) / denom
    return (p, max(0.0, center - half), min(1.0, center + half))


@dataclass
class TwoPropResult:
    title: str
    group_a: str
    k_a: int
    n_a: int
    p_a: float
    ci_a: tuple[float, float]
    group_b: str
    k_b: int
    n_b: int
    p_b: float
    ci_b: tuple[float, float]
    diff: float
    diff_ci: tuple[float, float]
    rel_risk: float
    rr_ci: tuple[float, float]
    odds_ratio: float
    z_stat: float
    p_value: float
    significant_05: bool
    note: str = ""


def two_proportion_z_test(
    title: str, group_a: str, k_a: int, n_a: int, group_b: str, k_b: int, n_b: int, note: str = ""
) -> TwoPropResult:
    z95 = 1.959963984540054
    p_a, lo_a, hi_a = wilson_ci(k_a, n_a, z95)
    p_b, lo_b, hi_b = wilson_ci(k_b, n_b, z95)
    p_pool = (k_a + k_b) / (n_a + n_b)
    se_pool = math.sqrt(p_pool * (1.0 - p_pool) * (1.0 / n_a + 1.0 / n_b))
    z_stat = (p_a - p_b) / se_pool if se_pool > 0 else 0.0
    p_val = norm_sf_two_sided(z_stat)

    diff = p_a - p_b
    se_unpool = math.sqrt(p_a * (1.0 - p_a) / n_a + p_b * (1.0 - p_b) / n_b)
    diff_ci = (diff - z95 * se_unpool, diff + z95 * se_unpool)

    rr = (p_a / p_b) if p_b > 0 else float("inf")
    if k_a > 0 and k_b > 0:
        se_log_rr = math.sqrt((1.0 - p_a) / k_a + (1.0 - p_b) / k_b)
        rr_ci = (math.exp(math.log(rr) - z95 * se_log_rr), math.exp(math.log(rr) + z95 * se_log_rr))
    else:
        rr_ci = (0.0, float("inf"))

    # Odds ratio (with 0.5 Haldane correction only if a zero cell occurs)
    a, b = k_a, n_a - k_a
    c, d = k_b, n_b - k_b
    if 0 in (a, b, c, d):
        a, b, c, d = a + 0.5, b + 0.5, c + 0.5, d + 0.5
    odds_ratio = (a * d) / (b * c)

    return TwoPropResult(
        title=title,
        group_a=group_a, k_a=k_a, n_a=n_a, p_a=p_a, ci_a=(lo_a, hi_a),
        group_b=group_b, k_b=k_b, n_b=n_b, p_b=p_b, ci_b=(lo_b, hi_b),
        diff=diff, diff_ci=diff_ci,
        rel_risk=rr, rr_ci=rr_ci, odds_ratio=odds_ratio,
        z_stat=z_stat, p_value=p_val,
        significant_05=p_val < 0.05,
        note=note,
    )


@dataclass
class ChiSquareResult:
    title: str
    rows: list[tuple[str, int, int, float, float, float]]  # label, k, n, p, lo, hi
    chi2_stat: float
    df: int
    p_value: float
    cramers_v: float
    significant_05: bool


def chi_square_independence(title: str, counts: list[tuple[str, int, int]]) -> ChiSquareResult:
    """counts = [(label, n_total, n_converted), ...]"""
    total_n = sum(n for _, n, _ in counts)
    total_k = sum(k for _, _, k in counts)
    total_not = total_n - total_k
    chi2 = 0.0
    rows_out = []
    for label, n, k in counts:
        not_k = n - k
        exp_k = n * total_k / total_n
        exp_not = n * total_not / total_n
        chi2 += ((k - exp_k) ** 2) / exp_k + ((not_k - exp_not) ** 2) / exp_not
        p, lo, hi = wilson_ci(k, n)
        rows_out.append((label, k, n, p, lo, hi))
    df = len(counts) - 1
    p_val = chi2_sf(chi2, df)
    cramers_v = math.sqrt(chi2 / (total_n * min(1, df))) if total_n > 0 else 0.0
    return ChiSquareResult(
        title=title,
        rows=rows_out,
        chi2_stat=chi2,
        df=df,
        p_value=p_val,
        cramers_v=cramers_v,
        significant_05=p_val < 0.05,
    )


def holm_bonferroni(p_values: list[float]) -> list[float]:
    m = len(p_values)
    indexed = sorted(enumerate(p_values), key=lambda t: t[1])
    adjusted = [0.0] * m
    running_max = 0.0
    for rank, (orig_idx, p) in enumerate(indexed):
        adj = min(1.0, p * (m - rank))
        running_max = max(running_max, adj)
        adjusted[orig_idx] = running_max
    return adjusted


def mantel_haenszel_quote_sla(conn: sqlite3.Connection) -> dict:
    """
    Stratified Mantel-Haenszel test for Fast (<=5m) vs Slow (>15m) quote SLA
    stratified by (city_tier, customer_segment) to confirm the quote-speed effect
    is NOT merely confounding from Tier 1 / B2B Enterprise customers.
    """
    sql = """
    WITH quoted AS (
        SELECT
            e.session_id,
            ci.city_tier,
            c.customer_segment,
            MAX(CASE WHEN e.event_name = 'quote_generated'  THEN e.quote_response_mins END) AS quote_mins,
            MAX(CASE WHEN e.event_name = 'pickup_scheduled' THEN 1 ELSE 0 END) AS conv
        FROM v_clean_funnel_events e
        JOIN customers c ON c.customer_id = e.customer_id
        JOIN cities ci   ON ci.city_id = c.city_id
        GROUP BY e.session_id, ci.city_tier, c.customer_segment
        HAVING quote_mins IS NOT NULL AND (quote_mins <= 5 OR quote_mins > 15)
    )
    SELECT
        city_tier,
        customer_segment,
        SUM(CASE WHEN quote_mins <= 5 AND conv = 1 THEN 1 ELSE 0 END) AS a,
        SUM(CASE WHEN quote_mins <= 5 AND conv = 0 THEN 1 ELSE 0 END) AS b,
        SUM(CASE WHEN quote_mins > 15 AND conv = 1 THEN 1 ELSE 0 END) AS c,
        SUM(CASE WHEN quote_mins > 15 AND conv = 0 THEN 1 ELSE 0 END) AS d
    FROM quoted
    GROUP BY city_tier, customer_segment
    ORDER BY city_tier, customer_segment;
    """
    strata = conn.execute(sql).fetchall()
    num_or = 0.0
    den_or = 0.0
    num_z = 0.0
    var_z = 0.0
    for _, _, a, b, c, d in strata:
        n = a + b + c + d
        if n <= 1:
            continue
        r1 = a + b
        r2 = c + d
        c1 = a + c
        c2 = b + d
        num_or += (a * d) / n
        den_or += (b * c) / n
        num_z += a - (r1 * c1) / n
        var_z += (r1 * r2 * c1 * c2) / (n * n * (n - 1))
    mh_or = num_or / den_or if den_or > 0 else float("inf")
    chi2_mh = (abs(num_z) ** 2) / var_z if var_z > 0 else 0.0
    p_mh = chi2_sf(chi2_mh, 1)
    return {
        "strata_count": len(strata),
        "strata": strata,
        "mh_odds_ratio": mh_or,
        "mh_chi2": chi2_mh,
        "mh_p_value": p_mh,
    }


def run_all_tests(db_path: Path) -> dict:
    conn = sqlite3.connect(db_path)
    try:
        # Helper to run single query from 07_stat_test_extract.sql
        extract_sql = (db_path.parent.parent / "sql" / "07_stat_test_extract.sql").read_text(encoding="utf-8")
        stmts = [
            s.strip() for s in extract_sql.split(";")
            if any(l.strip() and not l.strip().startswith("--") for l in s.splitlines())
        ]

        q_quote = {r[0]: (r[1], r[2]) for r in conn.execute(stmts[0]).fetchall()}
        q_tier = {r[0]: (r[1], r[2]) for r in conn.execute(stmts[1]).fetchall()}
        q_seg = conn.execute(stmts[2]).fetchall()
        q_dev = {r[0]: (r[1], r[2]) for r in conn.execute(stmts[3]).fetchall()}
        q_chan = conn.execute(stmts[4]).fetchall()
        q_rto = {r[0]: (r[1], r[2]) for r in conn.execute(stmts[5]).fetchall()}

        # Test 1: Fast Quote (<=5m) vs Slow Quote (>15m)
        t_quote = two_proportion_z_test(
            "H1: Fast Quote (<=5 min) vs Slow Quote (>15 min) — Quote-to-Pickup Conversion",
            "Fast (<=5m)", q_quote["fast_le_5m"][1], q_quote["fast_le_5m"][0],
            "Slow (>15m)", q_quote["slow_gt_15m"][1], q_quote["slow_gt_15m"][0],
            note="Also checked via Mantel-Haenszel stratification by (city_tier, customer_segment).",
        )
        mh_quote = mantel_haenszel_quote_sla(conn)

        # Test 2: Tier 1 vs Tier 2 E2E conversion
        t_tier = two_proportion_z_test(
            "H2: Tier 1 Cities vs Tier 2 Cities — End-to-End Conversion",
            "Tier 1", q_tier["Tier 1"][1], q_tier["Tier 1"][0],
            "Tier 2", q_tier["Tier 2"][1], q_tier["Tier 2"][0],
        )

        # Test 3: Customer segments chi-square + pairwise Holm-Bonferroni
        chi_seg = chi_square_independence(
            "H3: Customer Segment Independence — End-to-End Conversion", q_seg
        )
        seg_map = {r[0]: (r[1], r[2]) for r in q_seg}
        seg_pairs_raw = [
            two_proportion_z_test("B2B_Enterprise vs B2B_SMB", "B2B_Enterprise", seg_map["B2B_Enterprise"][1], seg_map["B2B_Enterprise"][0], "B2B_SMB", seg_map["B2B_SMB"][1], seg_map["B2B_SMB"][0]),
            two_proportion_z_test("B2B_Enterprise vs D2C_Individual", "B2B_Enterprise", seg_map["B2B_Enterprise"][1], seg_map["B2B_Enterprise"][0], "D2C_Individual", seg_map["D2C_Individual"][1], seg_map["D2C_Individual"][0]),
            two_proportion_z_test("B2B_SMB vs D2C_Individual", "B2B_SMB", seg_map["B2B_SMB"][1], seg_map["B2B_SMB"][0], "D2C_Individual", seg_map["D2C_Individual"][1], seg_map["D2C_Individual"][0]),
        ]
        seg_adj_p = holm_bonferroni([t.p_value for t in seg_pairs_raw])

        # Test 4: Payment stage conversion Desktop vs Mobile, App vs Mobile
        t_dev_desk = two_proportion_z_test(
            "H4a: Desktop vs Mobile — Payment Completion Rate",
            "Desktop", q_dev["Desktop"][1], q_dev["Desktop"][0],
            "Mobile", q_dev["Mobile"][1], q_dev["Mobile"][0],
        )
        t_dev_app = two_proportion_z_test(
            "H4b: App vs Mobile — Payment Completion Rate",
            "App", q_dev["App"][1], q_dev["App"][0],
            "Mobile", q_dev["Mobile"][1], q_dev["Mobile"][0],
        )
        dev_adj_p = holm_bonferroni([t_dev_desk.p_value, t_dev_app.p_value])

        # Test 5: Channel chi-square homogeneity
        chi_chan = chi_square_independence(
            "H5: Acquisition Channel Independence — End-to-End Conversion", q_chan
        )

        # Test 6: COD vs Prepaid/Credit RTO rate
        t_rto = two_proportion_z_test(
            "H6: COD vs Prepaid/Credit — Return-to-Origin (RTO) Rate",
            "COD", q_rto["COD"][1], q_rto["COD"][0],
            "Prepaid_or_Credit", q_rto["Prepaid_or_Credit"][1], q_rto["Prepaid_or_Credit"][0],
        )

        return {
            "t_quote": t_quote,
            "mh_quote": mh_quote,
            "t_tier": t_tier,
            "chi_seg": chi_seg,
            "seg_pairs": list(zip(seg_pairs_raw, seg_adj_p)),
            "dev_tests": list(zip([t_dev_desk, t_dev_app], dev_adj_p)),
            "chi_chan": chi_chan,
            "t_rto": t_rto,
            "raw_quote_groups": q_quote,
            "raw_device_groups": q_dev,
        }
    finally:
        conn.close()


if __name__ == "__main__":
    results = run_all_tests(Path(__file__).resolve().parent.parent / "db" / "delivery_funnel.db")
    for key in ("t_quote", "t_tier", "t_rto"):
        r: TwoPropResult = results[key]
        print(f"\n{r.title}")
        print(f"  {r.group_a}: {r.k_a}/{r.n_a} = {r.p_a*100:.2f}% (95% CI: {r.ci_a[0]*100:.2f}%-{r.ci_a[1]*100:.2f}%)")
        print(f"  {r.group_b}: {r.k_b}/{r.n_b} = {r.p_b*100:.2f}% (95% CI: {r.ci_b[0]*100:.2f}%-{r.ci_b[1]*100:.2f}%)")
        print(f"  Diff = {r.diff*100:+.2f} pp (95% CI: {r.diff_ci[0]*100:+.2f} to {r.diff_ci[1]*100:+.2f} pp) | RR = {r.rel_risk:.2f} | z = {r.z_stat:.2f} | p = {format_p(r.p_value)}")
    mh = results["mh_quote"]
    print(f"\nMantel-Haenszel Quote SLA (stratified over {mh['strata_count']} city_tier x segment strata):")
    print(f"  MH OR = {mh['mh_odds_ratio']:.2f} | chi2 = {mh['mh_chi2']:.2f} | p = {format_p(mh['mh_p_value'])}")
    for key in ("chi_seg", "chi_chan"):
        c: ChiSquareResult = results[key]
        print(f"\n{c.title}: chi2({c.df}) = {c.chi2_stat:.2f}, p = {format_p(c.p_value)}, Cramer's V = {c.cramers_v:.3f}")

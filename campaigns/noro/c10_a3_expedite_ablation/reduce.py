#!/usr/bin/env python3
"""Reduce C10 Norovirus Option A1-expedite 3-hull ablation artifacts.

Enforces fail-closed estimator hygiene across all 5 fixed arm specs, 3 hulls
(``explorer_seas_06``, ``mega_cruise_5000``, ``expedition_cruise_450``), and
both strata (``nonfood_primary`` and ``food_only_parity``):
  - A5_posted in [2.5, 4.5] per primary hull (``explorer_seas_06`` and
    ``expedition_cruise_450``) AND person-weighted pooled (strictly retaining
    zero-denominator +inf rows — NEVER silently dropping +inf).
    ``mega_cruise_5000`` A5_posted is reported as diagnostic-only pending the
    separate ADV-117 crew sanitary-head layout fix.
  - Restructured C10 A3_runtime construction-band gate: pooled A3_runtime in
    [0.35, 0.45], median A3_runtime in [0.35, 0.45], and zero AGE-ineligible
    syndromic reports (``age_ineligible_reported_total == 0``), accompanied by
    Wilson 95% CI and finite-n Binomial per-voyage in-band diagnostics.
  - Restored ``food_only_parity`` posting ceiling, zero crew-only leaks, route
    shares, zero HVAC airborne, and zero AGE-ineligible reports.
  - Orthogonal contrasts across all 3 hulls (``N1 vs N0``, ``N2_low vs N0``,
    ``N2_johnson_hi vs N0``, ``N2_johnson_hi vs N2_low``, ``N3_rot0 vs N0``)
    via paired-CRN sign-flip tests when seeds overlap and independent-seed
    permutation tests only when seed sets are disjoint.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import statistics
import sys
import tempfile
from pathlib import Path
from typing import Any

import numpy as np

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))
_CAMPAIGN_DIR = str(Path(__file__).resolve().parent)
if _CAMPAIGN_DIR not in sys.path:
    sys.path.insert(0, _CAMPAIGN_DIR)

from design import (  # noqa: E402
    ARMS,
    BASELINE_ARM_ID,
    CAMPAIGN_CLASS,
    CAMPAIGN_ID,
    CELL_SCHEMA,
    CSV_SCHEMA_COLUMNS,
    HOLDOUT_PROTECTIONS,
    HULL_BY_LABEL,
    HULLS,
    MATRIX,
    MEGA_HULL_LABEL,
    PRIMARY_A5_HULL_LABELS,
    cell_for_index,
    matrix_coordinate,
)

from picard_framework.analysis.norovirus_a3_food import (  # noqa: E402
    SMALL_CREW_BOOTSTRAP_HULLS,
    complement_weighted_pooled_a5_with_bootstrap_ci,
    evaluate_food_posting_by_conditioning,
)
from simulation_utils.paths import prepare_output_directory, resolve_child_path  # noqa: E402
from telemetry_buffer.observation_model.score_anchors import (  # noqa: E402
    passes_vsp_passenger_posting_rule,
)

GATE_SCHEMA = "crusher/c10-a3-expedite-ablation-gate-evaluation/v1"
REDUCTION_SCHEMA = "crusher/c10-a3-expedite-ablation-reduction/v1"
C5_SUMMARY_PATH = _REPO_ROOT / "docs/norovirus/c5_confirmatory_n20_run_summary.csv"
C5_SUMMARY_EXPECTED_SHA256 = (
    "35fd164dd496f092fd9849f900c5efbc8feefcd4f472ef47b236cb5ff85d652f"
)

A5_LOW = 2.5
A5_HIGH = 4.5
A3_LOW = 0.35
A3_HIGH = 0.45
WILSON_Z_95 = 1.959963984540054

FOOD_PARITY_MAX_POSTING_RATE = 0.50
FOOD_PARITY_MAX_HULL_POSTING_RATE = 0.625
FOOD_PARITY_MIN_FOOD_SHARE = 0.35
FOOD_PARITY_MAX_SECONDARY_FOMITE_FLUSH_SHARE = 0.55

CONTRAST_PAIRS: tuple[tuple[str, str, str], ...] = (
    ("N1_vs_N0", BASELINE_ARM_ID, "N1_hand_wash"),
    ("N2_low_vs_N0", BASELINE_ARM_ID, "N2_wet_unit_flush_low"),
    ("N2_johnson_hi_vs_N0", BASELINE_ARM_ID, "N2_wet_unit_flush_johnson_hi"),
    ("N2_johnson_hi_vs_N2_low", "N2_wet_unit_flush_low", "N2_wet_unit_flush_johnson_hi"),
    ("N3_rot0_vs_N0", BASELINE_ARM_ID, "N3_rot0"),
)

CONTRAST_METRICS: tuple[str, ...] = (
    "a5_posted",
    "a3_runtime",
    "vsp_posted",
    "pax_reported_ar",
    "crew_reported_ar",
    "route_count_flush_aerosol",
    "route_count_fomite",
    "route_count_food",
    "caregiver_expedited_reports",
)

DEFAULT_PERMUTATIONS = 2000


def _parse_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        v = float(value)
        return None if math.isnan(v) else v
    text = str(value).strip().lower()
    if text in ("", "none", "null", "nan"):
        return None
    if text in ("inf", "+inf", "infinity", "+infinity"):
        return math.inf
    if text in ("-inf", "-infinity"):
        return -math.inf
    try:
        v = float(text)
    except ValueError:
        return None
    return None if math.isnan(v) else v


def _parse_nonneg_int(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value if value >= 0 else None
    if isinstance(value, float):
        if math.isfinite(value) and value >= 0 and value.is_integer():
            return int(value)
        return None
    text = str(value).strip()
    if not text or text.lower() in ("none", "null"):
        return None
    try:
        parsed = int(text)
    except ValueError:
        return None
    return parsed if parsed >= 0 else None


def _is_true(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("true", "1", "yes")


def _has_valid_vsp_731_audit_witness(
    payload: dict[str, Any], row: dict[str, Any], reported_violations: int,
) -> bool:
    diagnostics = payload.get("diagnostics")
    if not isinstance(diagnostics, dict):
        return False
    audit = diagnostics.get("vsp_731_audit")
    if not isinstance(audit, dict):
        return False
    audit_epochs = _parse_nonneg_int(audit.get("audit_epochs"))
    audit_violations = _parse_nonneg_int(audit.get("violations"))
    expected_epochs = _parse_nonneg_int(row.get("num_epochs"))
    if audit_epochs is None or audit_violations is None or expected_epochs is None:
        return False
    return audit_epochs == expected_epochs and audit_violations == reported_violations


def _pax_driven(row: dict[str, Any]) -> bool:
    """Shared VSP passenger-posting eligibility rule (excludes crew-only postings)."""
    if not _is_true(row.get("vsp_posted")):
        return False
    pax_ar = _parse_float(row.get("pax_reported_ar"))
    if pax_ar is None or not math.isfinite(pax_ar):
        return False
    return passes_vsp_passenger_posting_rule(
        {"reported_case_attack_rate_passenger": pax_ar},
    )


def _row_a5_value(row: dict[str, Any]) -> float | None:
    """Return per-voyage passenger-posted A5, retaining +inf when crew AR == 0."""
    if not _pax_driven(row):
        return None
    raw_a5 = _parse_float(row.get("a5_posted"))
    if raw_a5 is not None:
        if math.isinf(raw_a5) and raw_a5 > 0.0:
            return math.inf
        if math.isfinite(raw_a5) and raw_a5 >= 0.0:
            return raw_a5
    pax_ar = _parse_float(row.get("pax_reported_ar"))
    crew_ar = _parse_float(row.get("crew_reported_ar"))
    if pax_ar is None or crew_ar is None:
        return None
    if crew_ar > 0.0:
        return pax_ar / crew_ar
    if pax_ar > 0.0:
        return math.inf
    return None


def _median_with_inf(values: list[float]) -> float | None:
    """Compute exact sample median while preserving +inf at the upper tail."""
    if not values:
        return None
    ordered = sorted(values)
    n = len(ordered)
    mid = n // 2
    if n % 2 == 1:
        return ordered[mid]
    lo, hi = ordered[mid - 1], ordered[mid]
    if math.isinf(lo) or math.isinf(hi):
        return math.inf
    return 0.5 * (lo + hi)


def _sum_complement_counts(
    posted: list[dict[str, Any]],
) -> tuple[float, float, float, float] | None:
    sum_rep_pax = 0.0
    sum_n_pax = 0.0
    sum_rep_crew = 0.0
    sum_n_crew = 0.0
    for r in posted:
        rp = _parse_float(r.get("reported_pax"))
        npax = _parse_float(r.get("n_pax"))
        rc = _parse_float(r.get("reported_crew"))
        ncrew = _parse_float(r.get("n_crew"))
        if None in (rp, npax, rc, ncrew) or npax <= 0.0 or ncrew <= 0.0:
            return None
        sum_rep_pax += float(rp)
        sum_n_pax += float(npax)
        sum_rep_crew += float(rc)
        sum_n_crew += float(ncrew)
    return (sum_rep_pax, sum_n_pax, sum_rep_crew, sum_n_crew)


def _complement_weighted_pooled_a5_ratio(rows: list[dict[str, Any]]) -> float | None:
    """Compute person-weighted pooled A5 over passenger-posted voyages only."""
    posted = [r for r in rows if _pax_driven(r)]
    if not posted:
        return None
    counts = _sum_complement_counts(posted)
    if counts is not None:
        sum_rep_pax, sum_n_pax, sum_rep_crew, sum_n_crew = counts
        pax_rate = sum_rep_pax / sum_n_pax
        crew_rate = sum_rep_crew / sum_n_crew
        if crew_rate > 0.0:
            return pax_rate / crew_rate
        return math.inf if pax_rate > 0.0 else None
    pax_ars = [v for r in posted if (v := _parse_float(r.get("pax_reported_ar"))) is not None]
    crew_ars = [v for r in posted if (v := _parse_float(r.get("crew_reported_ar"))) is not None]
    if not pax_ars or not crew_ars:
        return None
    mean_pax = statistics.fmean(pax_ars)
    mean_crew = statistics.fmean(crew_ars)
    if mean_crew > 0.0:
        return mean_pax / mean_crew
    return math.inf if mean_pax > 0.0 else None


def _in_a5_band(value: float | None) -> bool:
    return (
        value is not None
        and math.isfinite(value)
        and A5_LOW <= value <= A5_HIGH
    )


def _a5_subset_metrics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    crew_only_excluded = sum(
        1 for r in rows if _is_true(r.get("vsp_posted")) and not _pax_driven(r)
    )
    vals = [v for r in rows if (v := _row_a5_value(r)) is not None]
    zero_crew = sum(1 for v in vals if math.isinf(v) and v > 0.0)
    median_val = _median_with_inf(vals)
    cw_pooled = _complement_weighted_pooled_a5_ratio(rows)
    passed = _in_a5_band(median_val) and _in_a5_band(cw_pooled)
    return {
        "posted_rows": len(vals),
        "zero_crew_posted_rows": zero_crew,
        "crew_only_excluded": crew_only_excluded,
        "median_a5_posted": median_val,
        "complement_weighted_pooled_a5": cw_pooled,
        "band": [A5_LOW, A5_HIGH],
        "pass": bool(passed),
    }


def _a5_gate(rows: list[dict[str, Any]], target_hulls: set[str]) -> dict[str, Any]:
    """Evaluate A5_posted in [2.5, 4.5] per hull AND person-weighted pooled, retaining +inf."""
    subset = [r for r in rows if str(r.get("hull_label")) in target_hulls]
    pooled = _a5_subset_metrics(subset)
    per_hull: dict[str, dict[str, Any]] = {}
    for hull in sorted(target_hulls):
        hull_rows = [r for r in subset if str(r.get("hull_label")) == hull]
        per_hull[hull] = _a5_subset_metrics(hull_rows)
    per_hull_ok = bool(per_hull) and all(bool(m["pass"]) for m in per_hull.values())
    gate_pass = bool(pooled["pass"]) and per_hull_ok
    return {
        **pooled,
        "per_hull": per_hull,
        "per_hull_all_pass": bool(per_hull_ok),
        "pass": bool(gate_pass),
    }


def _wilson_ci_95(successes: int, total: int) -> list[float] | None:
    """Two-sided 95% Wilson score interval for a Binomial proportion."""
    if total <= 0 or successes < 0 or successes > total:
        return None
    z2 = WILSON_Z_95 * WILSON_Z_95
    p = successes / total
    denom = 1.0 + z2 / total
    center = (p + z2 / (2.0 * total)) / denom
    half = (WILSON_Z_95 / denom) * math.sqrt((p * (1.0 - p) + z2 / (4.0 * total)) / total)
    return [max(0.0, center - half), min(1.0, center + half)]


def _binomial_in_band_prob(n: int, p: float, lo: float, hi: float) -> float:
    """Exact Binomial P(lo <= K/n <= hi) for finite-n A3_runtime calibration diagnostics."""
    if n <= 0 or not (0.0 <= p <= 1.0):
        return 0.0
    if p == 0.0:
        return 1.0 if lo <= 0.0 <= hi else 0.0
    if p == 1.0:
        return 1.0 if lo <= 1.0 <= hi else 0.0
    k_lo = math.ceil(lo * n - 1e-12)
    k_hi = math.floor(hi * n + 1e-12)
    if k_hi < k_lo:
        return 0.0
    log_p = math.log(p)
    log_q = math.log(1.0 - p)
    total = 0.0
    for k in range(max(0, k_lo), min(n, k_hi) + 1):
        log_pmf = math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)
        log_pmf += k * log_p + (n - k) * log_q
        total += math.exp(log_pmf)
    return min(1.0, total)


def _pooled_a3_from_counts(
    posted: list[dict[str, Any]],
) -> tuple[float, list[float] | None, float | None, int, int] | None:
    """Return (pooled_a3, wilson_ci, expected_in_band_frac, sum_rep, sum_ill) if counts present."""
    rep_sum = 0
    ill_sum = 0
    ill_sizes: list[int] = []
    for row in posted:
        rep = _parse_nonneg_int(row.get("reported_total"))
        ill = _parse_nonneg_int(row.get("ever_ill"))
        if rep is None or ill is None or ill <= 0:
            return None
        rep_sum += rep
        ill_sum += ill
        ill_sizes.append(ill)
    if ill_sum <= 0:
        return None
    pooled = rep_sum / ill_sum
    clamped = min(1.0, max(0.0, pooled))
    ci = _wilson_ci_95(min(rep_sum, ill_sum), ill_sum)
    expected_frac = statistics.fmean(
        _binomial_in_band_prob(n, clamped, A3_LOW, A3_HIGH) for n in ill_sizes
    )
    return pooled, ci, expected_frac, rep_sum, ill_sum


def _sum_nonneg_col(rows: list[dict[str, Any]], col: str) -> int:
    total = 0
    for row in rows:
        val = _parse_nonneg_int(row.get(col))
        if val is not None:
            total += val
    return total


def _finite_a3_values(posted: list[dict[str, Any]]) -> list[float]:
    vals: list[float] = []
    for row in posted:
        val = _parse_float(row.get("a3_runtime"))
        if val is not None and math.isfinite(val):
            vals.append(val)
    return vals


def _resolve_pooled_a3(
    posted: list[dict[str, Any]], vals: list[float],
) -> tuple[float | None, list[float] | None, float | None, int, int]:
    if not vals:
        return None, None, None, 0, 0
    counts_bundle = _pooled_a3_from_counts(posted)
    if counts_bundle is not None:
        return counts_bundle
    return statistics.fmean(vals), None, None, 0, 0


def _in_a3_band(value: float | None) -> bool:
    return value is not None and A3_LOW <= value <= A3_HIGH


def evaluate_a3_runtime_gate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """C10 construction-band A3_runtime gate: pooled + median in [0.35, 0.45] & zero AGE leaks."""
    posted = [r for r in rows if _pax_driven(r)]
    vals = _finite_a3_values(posted)
    in_band = sum(1 for v in vals if A3_LOW <= v <= A3_HIGH)
    frac = (in_band / len(vals)) if vals else 0.0
    med = statistics.median(vals) if vals else None
    pooled, ci_95, expected_in_band, rep_sum, ill_sum = _resolve_pooled_a3(posted, vals)
    inelig_total = _sum_nonneg_col(rows, "age_ineligible_reported_count")
    cg_total = _sum_nonneg_col(rows, "caregiver_expedited_reports")
    age_elig_total = _sum_nonneg_col(rows, "age_eligible_count")
    gate_pass = bool(vals) and _in_a3_band(pooled) and _in_a3_band(med) and inelig_total == 0
    return {
        "gate_mode": "c10_construction_band_pooled_median_and_zero_age_leaks",
        "posted_rows": len(posted),
        "valid_a3_rows": len(vals),
        "pooled_reported_total": rep_sum,
        "pooled_ever_ill": ill_sum,
        "pooled_a3_runtime": pooled,
        "pooled_a3_wilson_ci_95": ci_95,
        "median_a3_runtime": med,
        "per_voyage_in_band_rows": in_band,
        "per_voyage_in_band_fraction": frac,
        "expected_per_voyage_in_band_fraction": expected_in_band,
        "age_eligible_total": age_elig_total,
        "age_ineligible_reported_total": inelig_total,
        "caregiver_expedited_reports_total": cg_total,
        "band": [A3_LOW, A3_HIGH],
        "pass": bool(gate_pass),
    }


def _food_route_totals(rows: list[dict[str, Any]]) -> dict[str, float]:
    def _sum_col(col: str) -> float:
        return sum(float(_parse_float(r.get(col)) or 0.0) for r in rows)

    food = _sum_col("route_count_food")
    fomite = _sum_col("route_count_fomite")
    flush = _sum_col("route_count_flush_aerosol")
    hvac = _sum_col("route_count_hvac_airborne")
    other = (
        _sum_col("route_count_direct_contact")
        + _sum_col("route_count_caregiver")
        + _sum_col("route_count_aerosol")
        + _sum_col("route_count_droplet")
        + _sum_col("route_count_emesis_aerosol")
        + _sum_col("route_count_environmental_source")
        + _sum_col("route_count_other")
    )
    total = food + fomite + flush + hvac + other
    return {
        "food": food,
        "fomite_plus_flush": fomite + flush,
        "hvac": hvac,
        "total": total,
    }


def _per_hull_posting_rates(rows: list[dict[str, Any]]) -> dict[str, float]:
    counts: dict[str, list[int]] = {}
    for row in rows:
        hull = str(row.get("hull_label"))
        bucket = counts.setdefault(hull, [0, 0])
        bucket[1] += 1
        if _is_true(row.get("vsp_posted")):
            bucket[0] += 1
    return {h: counts[h][0] / counts[h][1] for h in sorted(counts)}


def _count_crew_only_leaks(rows: list[dict[str, Any]]) -> int:
    leaks = 0
    for row in rows:
        if not _is_true(row.get("vsp_posted")):
            continue
        pax_ar = _parse_float(row.get("pax_reported_ar"))
        if (pax_ar or 0.0) < 0.03:
            leaks += 1
    return leaks


def evaluate_food_only_parity_gate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Hard-gate food_only_parity posting ceiling, zero crew-only leaks, routes, and AGE leaks."""
    food_rows = [r for r in rows if str(r.get("cohort_type")) == "food_only_parity"]
    if not food_rows:
        return {
            "stratum_present": False,
            "evaluated": False,
            "rows": 0,
            "pass": False,
        }
    posted = [r for r in food_rows if _is_true(r.get("vsp_posted"))]
    posting_rate = len(posted) / len(food_rows)
    per_hull_rates = _per_hull_posting_rates(food_rows)
    max_hull_rate = max(per_hull_rates.values())
    crew_leaks = _count_crew_only_leaks(food_rows)
    inelig_total = _sum_nonneg_col(food_rows, "age_ineligible_reported_count")
    totals = _food_route_totals(food_rows)
    denom = totals["total"]
    food_share = (totals["food"] / denom) if denom > 0.0 else 0.0
    sec_share = (totals["fomite_plus_flush"] / denom) if denom > 0.0 else 1.0
    hvac_zero = totals["hvac"] == 0.0
    gate_pass = all((
        crew_leaks == 0,
        inelig_total == 0,
        posting_rate <= FOOD_PARITY_MAX_POSTING_RATE,
        max_hull_rate <= FOOD_PARITY_MAX_HULL_POSTING_RATE,
        food_share >= FOOD_PARITY_MIN_FOOD_SHARE,
        sec_share <= FOOD_PARITY_MAX_SECONDARY_FOMITE_FLUSH_SHARE,
        hvac_zero,
    ))
    return {
        "stratum_present": True,
        "evaluated": True,
        "rows": len(food_rows),
        "posted_rows": len(posted),
        "posting_rate": posting_rate,
        "max_hull_posting_rate": max_hull_rate,
        "per_hull_posting_rate": per_hull_rates,
        "crew_only_leaks": crew_leaks,
        "age_ineligible_reported_total": inelig_total,
        "food_route_share": food_share,
        "secondary_fomite_flush_share": sec_share,
        "hvac_airborne_zero": hvac_zero,
        "pass": bool(gate_pass),
    }


def _midranks(values: list[float]) -> np.ndarray:
    """Compute average (mid) ranks preserving +inf at the top of the ordering."""
    n = len(values)
    order = sorted(range(n), key=lambda idx: values[idx])
    ranks = np.empty(n, dtype=float)
    i = 0
    while i < n:
        j = i + 1
        while j < n and values[order[j]] == values[order[i]]:
            j += 1
        avg_rank = 0.5 * (i + 1 + j)
        for k in range(i, j):
            ranks[order[k]] = avg_rank
        i = j
    return ranks


def independent_seed_permutation_test(
    values_a: list[float],
    values_b: list[float],
    *,
    n_permutations: int = DEFAULT_PERMUTATIONS,
    seed: int = 0,
) -> dict[str, Any]:
    """Two-sided independent-seed permutation test; uses mid-ranks if +inf is present."""
    n_a = len(values_a)
    n_b = len(values_b)
    if n_a == 0 or n_b == 0:
        return {
            "n_a": n_a,
            "n_b": n_b,
            "statistic_mode": "empty",
            "observed_stat": None,
            "p_value": None,
            "n_permutations": int(n_permutations),
        }
    combined = list(values_a) + list(values_b)
    has_inf = any(math.isinf(v) for v in combined)
    scores = _midranks(combined) if has_inf else np.asarray(combined, dtype=float)
    mode = "midrank_mean_diff_inf_retained" if has_inf else "mean_diff"
    obs = float(scores[n_a:].mean() - scores[:n_a].mean())
    rng = np.random.default_rng(int(seed))
    exceed = 0
    abs_obs = abs(obs)
    for _ in range(int(n_permutations)):
        perm = rng.permutation(scores)
        stat = float(perm[n_a:].mean() - perm[:n_a].mean())
        if abs(stat) >= abs_obs - 1e-12:
            exceed += 1
    p_value = (1 + exceed) / (int(n_permutations) + 1)
    return {
        "n_a": n_a,
        "n_b": n_b,
        "n_inf_a": sum(1 for v in values_a if math.isinf(v)),
        "n_inf_b": sum(1 for v in values_b if math.isinf(v)),
        "statistic_mode": mode,
        "observed_stat": obs,
        "median_a": _median_with_inf(values_a),
        "median_b": _median_with_inf(values_b),
        "p_value": float(p_value),
        "n_permutations": int(n_permutations),
    }


def _paired_diff_value(val_a: float, val_b: float, use_sign: bool) -> float:
    if use_sign:
        if val_b > val_a:
            return 1.0
        if val_b < val_a:
            return -1.0
        return 0.0
    return float(val_b - val_a)


def paired_crn_permutation_test(
    pairs: list[tuple[float, float]],
    *,
    n_permutations: int = DEFAULT_PERMUTATIONS,
    seed: int = 0,
) -> dict[str, Any]:
    """Two-sided paired CRN sign-flip permutation test retaining +inf via directional signs."""
    n_pairs = len(pairs)
    if n_pairs == 0:
        return {
            "n_pairs": 0,
            "statistic_mode": "empty",
            "observed_stat": None,
            "p_value": None,
            "n_permutations": int(n_permutations),
        }
    has_inf = any(math.isinf(a) or math.isinf(b) for a, b in pairs)
    diffs = np.asarray(
        [_paired_diff_value(a, b, has_inf) for a, b in pairs],
        dtype=float,
    )
    mode = "paired_sign_inf_retained" if has_inf else "paired_mean_diff"
    obs = float(diffs.mean())
    rng = np.random.default_rng(int(seed))
    signs = rng.choice((-1.0, 1.0), size=(int(n_permutations), n_pairs))
    perm_stats = (signs * diffs).mean(axis=1)
    exceed = int(np.sum(np.abs(perm_stats) >= abs(obs) - 1e-12))
    p_value = (1 + exceed) / (int(n_permutations) + 1)
    return {
        "n_pairs": n_pairs,
        "statistic_mode": mode,
        "observed_stat": obs,
        "p_value": float(p_value),
        "n_permutations": int(n_permutations),
    }


def _extract_metric_value(row: dict[str, Any], metric: str) -> float | None:
    if metric == "a5_posted":
        return _row_a5_value(row)
    if metric == "vsp_posted":
        return 1.0 if _is_true(row.get("vsp_posted")) else 0.0
    if metric == "a3_runtime":
        if not _pax_driven(row):
            return None
        return _parse_float(row.get("a3_runtime"))
    return _parse_float(row.get(metric))


def _evaluate_contrast_metric(
    map_a: dict[int, dict[str, Any]],
    map_b: dict[int, dict[str, Any]],
    shared_seeds: list[int],
    metric: str,
    *,
    n_permutations: int,
    perm_seed: int,
) -> dict[str, Any]:
    vals_a = [
        v for s in sorted(map_a)
        if (v := _extract_metric_value(map_a[s], metric)) is not None
    ]
    vals_b = [
        v for s in sorted(map_b)
        if (v := _extract_metric_value(map_b[s], metric)) is not None
    ]
    if shared_seeds:
        pairs = [
            (va, vb)
            for s in shared_seeds
            if (va := _extract_metric_value(map_a[s], metric)) is not None
            and (vb := _extract_metric_value(map_b[s], metric)) is not None
        ]
        return {
            "primary_test": "paired_crn_permutation",
            "paired_crn_permutation": {
                "status": "evaluated",
                **paired_crn_permutation_test(
                    pairs, n_permutations=n_permutations, seed=perm_seed + 50,
                ),
            },
            "independent_seed_permutation": {
                "status": "unavailable_shared_crn_seeds",
                "n_a": len(vals_a),
                "n_b": len(vals_b),
                "n_shared_crn_seeds": len(shared_seeds),
                "p_value": None,
            },
        }
    return {
        "primary_test": "independent_seed_permutation",
        "independent_seed_permutation": {
            "status": "evaluated",
            **independent_seed_permutation_test(
                vals_a, vals_b, n_permutations=n_permutations, seed=perm_seed,
            ),
        },
        "paired_crn_permutation": {
            "status": "unavailable_no_shared_seeds",
            "n_pairs": 0,
            "statistic_mode": "empty",
            "observed_stat": None,
            "p_value": None,
            "n_permutations": int(n_permutations),
        },
    }


def evaluate_orthogonal_contrasts(
    rows: list[dict[str, Any]],
    *,
    n_permutations: int = DEFAULT_PERMUTATIONS,
) -> dict[str, Any]:
    """Compute paired-CRN or independent-seed permutation tests on nonfood_primary rows."""
    by_arm_hull: dict[tuple[str, str], dict[int, dict[str, Any]]] = {}
    for row in rows:
        if str(row.get("cohort_type", "nonfood_primary")) != "nonfood_primary":
            continue
        arm_id = str(row.get("arm_id"))
        hull = str(row.get("hull_label"))
        seed = _parse_nonneg_int(row.get("seed"))
        if seed is None:
            continue
        by_arm_hull.setdefault((arm_id, hull), {})[seed] = row

    contrasts: dict[str, Any] = {}
    for c_idx, (cname, arm_a, arm_b) in enumerate(CONTRAST_PAIRS):
        per_hull: dict[str, Any] = {}
        for h_idx, hull_spec in enumerate(HULLS):
            hull = hull_spec["hull_label"]
            map_a = by_arm_hull.get((arm_a, hull), {})
            map_b = by_arm_hull.get((arm_b, hull), {})
            shared_seeds = sorted(set(map_a) & set(map_b))
            metrics_out = {
                metric: _evaluate_contrast_metric(
                    map_a,
                    map_b,
                    shared_seeds,
                    metric,
                    n_permutations=n_permutations,
                    perm_seed=10000 + c_idx * 1000 + h_idx * 100 + m_idx,
                )
                for m_idx, metric in enumerate(CONTRAST_METRICS)
            }
            per_hull[hull] = {
                "arm_a": arm_a,
                "arm_b": arm_b,
                "n_seeds_a": len(map_a),
                "n_seeds_b": len(map_b),
                "n_shared_crn_seeds": len(shared_seeds),
                "seed_overlap_mode": "shared_crn" if shared_seeds else "disjoint_independent",
                "metrics": metrics_out,
            }
        contrasts[cname] = per_hull
    return contrasts


def _evaluate_single_arm_gates(
    arm: dict[str, Any],
    arm_all_rows: list[dict[str, Any]],
    primary_hulls: set[str],
    all_hulls: set[str],
) -> dict[str, Any]:
    nonfood_rows = [
        r for r in arm_all_rows
        if str(r.get("cohort_type", "nonfood_primary")) == "nonfood_primary"
    ]
    a5_primary = _a5_gate(nonfood_rows, primary_hulls)
    a5_mega_diag = {
        **_a5_gate(nonfood_rows, {MEGA_HULL_LABEL}),
        "diagnostic_only": True,
        "diagnostic_reason": "pending_adv117_crew_sanitary_head_layout",
    }
    a5_all_diag = _a5_gate(nonfood_rows, all_hulls)
    a3 = evaluate_a3_runtime_gate(nonfood_rows)
    food = evaluate_food_only_parity_gate(arm_all_rows)
    vsp_731_total = _sum_nonneg_col(arm_all_rows, "vsp_731_violations")
    recon_all = bool(arm_all_rows) and all(_is_true(r.get("recon_ok")) for r in arm_all_rows)
    food_ok = (not food["stratum_present"]) or bool(food["pass"])
    posted_count = sum(1 for r in nonfood_rows if _is_true(r.get("vsp_posted")))
    arm_pass = all((
        a5_primary["pass"],
        a3["pass"],
        food_ok,
        vsp_731_total == 0,
        recon_all,
    ))
    return {
        "arm_group": arm["group"],
        "rows": len(nonfood_rows),
        "food_parity_rows": food["rows"],
        "vsp_posted_rows": posted_count,
        "a5_gate": a5_primary,
        "a5_mega_diagnostic": a5_mega_diag,
        "a5_all_hulls_diagnostic": a5_all_diag,
        "a3_runtime_gate": a3,
        "food_only_parity_gate": food,
        "vsp_731_violations": vsp_731_total,
        "recon_ok": recon_all,
        "arm_gates_pass": bool(arm_pass),
    }


def _evaluate_arm_gates(rows: list[dict[str, Any]]) -> dict[str, Any]:
    primary_hulls = set(PRIMARY_A5_HULL_LABELS)
    all_hulls = {h["hull_label"] for h in HULLS}
    rows_by_arm: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        rows_by_arm.setdefault(str(row.get("arm_id")), []).append(row)
    return {
        arm["arm_id"]: _evaluate_single_arm_gates(
            arm, rows_by_arm.get(arm["arm_id"], []), primary_hulls, all_hulls,
        )
        for arm in ARMS
    }


def _check_c5_immutability() -> dict[str, Any]:
    if not C5_SUMMARY_PATH.is_file():
        return {"exists": False, "sha256": None, "matches": False}
    digest = hashlib.sha256(C5_SUMMARY_PATH.read_bytes()).hexdigest()
    return {
        "exists": True,
        "sha256": digest,
        "expected_sha256": C5_SUMMARY_EXPECTED_SHA256,
        "matches": digest == C5_SUMMARY_EXPECTED_SHA256,
    }


def _row_matches_designed_epochs(row: dict[str, Any]) -> bool:
    hull_spec = HULL_BY_LABEL.get(str(row.get("hull_label")))
    if hull_spec is None:
        return False
    actual = _parse_nonneg_int(row.get("num_epochs"))
    return actual == int(hull_spec["epochs"])



def _wave1c_reducer_diagnostics(
    rows: list[dict[str, Any]],
    *,
    legacy_food_parity_conditioned: bool | None = False,
    diagnostics_by_row: list[dict[str, Any] | None] | None = None,
) -> dict[str, Any]:
    """Additive ADV-117 / ADV-134 readouts (small-crew A5 bootstrap & food conditioning)."""
    small_crew_a5: dict[str, Any] = {}
    for arm in ARMS:
        arm_id = arm["arm_id"]
        arm_rows = [
            r for r in rows
            if str(r.get("arm_id")) == arm_id
            and str(r.get("cohort_type", "nonfood_primary")) == "nonfood_primary"
            and str(r.get("hull_label")) in SMALL_CREW_BOOTSTRAP_HULLS
        ]
        small_crew_a5[arm_id] = complement_weighted_pooled_a5_with_bootstrap_ci(
            arm_rows,
            n_bootstrap=2000,
            seed=117001,
        )
    return {
        "small_crew_complement_weighted_a5_bootstrap": small_crew_a5,
        "food_posting_by_conditioning": evaluate_food_posting_by_conditioning(
            rows,
            legacy_food_parity_conditioned=legacy_food_parity_conditioned,
            diagnostics_by_row=diagnostics_by_row,
        ),
    }


def evaluate_ablation(
    rows: list[dict[str, Any]],
    *,
    n_permutations: int = DEFAULT_PERMUTATIONS,
    legacy_food_parity_conditioned: bool | None = False,
    diagnostics_by_row: list[dict[str, Any] | None] | None = None,
) -> dict[str, Any]:
    """Evaluate all C10 Option A1-expedite ablation gates and permutation contrasts."""
    arms_summary = _evaluate_arm_gates(rows)
    contrasts = evaluate_orthogonal_contrasts(rows, n_permutations=n_permutations)
    food_overall = evaluate_food_only_parity_gate(rows)
    c5_check = _check_c5_immutability()
    short_epoch_rows = sum(1 for r in rows if not _row_matches_designed_epochs(r))
    designed_epochs_valid = bool(rows) and short_epoch_rows == 0
    complete = (len(rows) == len(MATRIX)) and designed_epochs_valid
    return {
        "schema": GATE_SCHEMA,
        "campaign_id": CAMPAIGN_ID,
        "campaign_class": CAMPAIGN_CLASS,
        "expected_cells": len(MATRIX),
        "observed_cells": len(rows),
        "short_epoch_rows": short_epoch_rows,
        "designed_epochs_valid": designed_epochs_valid,
        "matrix_complete": complete,
        "holdout_protections": HOLDOUT_PROTECTIONS,
        "c5_summary_immutability": c5_check,
        "arms": arms_summary,
        "food_only_parity_overall": food_overall,
        "orthogonal_contrasts": contrasts,
        "wave1c_diagnostics": _wave1c_reducer_diagnostics(
            rows,
            legacy_food_parity_conditioned=legacy_food_parity_conditioned,
            diagnostics_by_row=diagnostics_by_row,
        ),
    }


def load_artifacts(input_dir: Path) -> dict[int, dict[str, Any]]:
    cells: dict[int, dict[str, Any]] = {}
    for path in sorted(input_dir.glob("c10_cell_*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        idx = int(payload["matrix_index"])
        cells[idx] = payload
    return cells


def _sanitize_json_value(obj: Any) -> Any:
    if isinstance(obj, float):
        if math.isinf(obj):
            return "+inf" if obj > 0.0 else "-inf"
        if math.isnan(obj):
            return None
        return obj
    if isinstance(obj, dict):
        return {k: _sanitize_json_value(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize_json_value(v) for v in obj]
    return obj


def _write_summary_csv(rows: list[dict[str, Any]], csv_path: Path) -> None:
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_SCHEMA_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            clean = {k: _sanitize_json_value(row.get(k)) for k in CSV_SCHEMA_COLUMNS}
            writer.writerow(clean)


def _validate_and_extract_row(
    idx: int,
    payload: dict[str, Any],
    *,
    allow_short_epochs: bool,
) -> dict[str, Any]:
    if payload.get("schema") != CELL_SCHEMA:
        raise RuntimeError(f"index {idx}: unexpected schema {payload.get('schema')!r}")
    design = cell_for_index(idx)
    expected_coord = matrix_coordinate(design)
    row = dict(payload["row"])
    actual_coord = (
        str(row.get("cohort_type")),
        str(row.get("arm_id")),
        str(row.get("hull_label")),
        int(row["seed"]),
    )
    if actual_coord != expected_coord:
        raise RuntimeError(f"index {idx}: coordinate mismatch {actual_coord} != {expected_coord}")
    expected_epochs = int(design["hull"]["epochs"])
    actual_epochs = _parse_nonneg_int(row.get("num_epochs"))
    if not allow_short_epochs and actual_epochs != expected_epochs:
        hull_label = design["hull"]["hull_label"]
        raise RuntimeError(
            f"index {idx}: num_epochs {actual_epochs} != designed "
            f"{expected_epochs} for {hull_label}",
        )
    return row


def reduce_directory(
    input_dir: Path,
    out_dir: Path,
    *,
    allow_partial: bool = False,
    allow_short_epochs: bool = False,
    n_permutations: int = DEFAULT_PERMUTATIONS,
) -> dict[str, Any]:
    if allow_short_epochs and not allow_partial:
        raise ValueError("allow_short_epochs=True is permitted only with allow_partial=True")
    cells = load_artifacts(input_dir)
    expected = set(range(len(MATRIX)))
    missing = sorted(expected - set(cells))
    if missing and not allow_partial:
        raise RuntimeError(f"missing {len(missing)} C10 cell artifacts (first 5: {missing[:5]})")

    ordered_indices = sorted(cells)
    rows = [
        _validate_and_extract_row(idx, cells[idx], allow_short_epochs=allow_short_epochs)
        for idx in ordered_indices
    ]
    diagnostics_by_row = [
        cells[idx].get("diagnostics") if isinstance(cells[idx].get("diagnostics"), dict) else None
        for idx in ordered_indices
    ]

    out_path = Path(
        prepare_output_directory(
            str(out_dir), allowed_roots=(str(_REPO_ROOT), tempfile.gettempdir()),
        ),
    )
    csv_path = Path(resolve_child_path(str(out_path), "c10_a3_expedite_ablation_run_summary.csv"))
    _write_summary_csv(rows, csv_path)
    evaluation = evaluate_ablation(
        rows,
        n_permutations=n_permutations,
        legacy_food_parity_conditioned=False,
        diagnostics_by_row=diagnostics_by_row,
    )
    report = {
        "schema": REDUCTION_SCHEMA,
        "summary_csv": str(csv_path),
        "missing_indexes": missing,
        "smoke_sample": bool(allow_short_epochs),
        "evaluation": evaluation,
    }
    eval_path = Path(resolve_child_path(str(out_path), "c10_a3_expedite_ablation_evaluation.json"))
    eval_path.write_text(
        json.dumps(_sanitize_json_value(report), indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    return report


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--out", "--output-dir", dest="out", type=Path, required=True)
    parser.add_argument("--allow-partial", action="store_true")
    parser.add_argument(
        "--smoke-sample",
        action="store_true",
        help="Launch Gate Tier 3 smoke dry-run mode (allows partial short-epoch samples; stamps smoke_sample=true).",
    )
    parser.add_argument("--permutations", type=int, default=DEFAULT_PERMUTATIONS)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    report = reduce_directory(
        args.input_dir,
        args.out,
        allow_partial=args.allow_partial or args.smoke_sample,
        allow_short_epochs=args.smoke_sample,
        n_permutations=args.permutations,
    )
    print(
        json.dumps(
            {
                "campaign_id": CAMPAIGN_ID,
                "observed_cells": report["evaluation"]["observed_cells"],
                "expected_cells": report["evaluation"]["expected_cells"],
                "matrix_complete": report["evaluation"]["matrix_complete"],
            },
        ),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Stage 2a -> Stage 2b decision gate, empirical replicate sizing, and Stage 2b criteria.

Implements:
1. Empirical per-hull Stage 2b replicate sizing directly from Stage 2a observed
   strict passenger posting yield (``pax_reported_ar >= 0.03``), targeting
   ``>= 10`` strict passenger-posted voyages on every canonical hull with
   configurable binomial assurance (default 90%).
2. Hard Stage 2a Scientific Canary decision gate (``go_for_stage2b``), wired
   mechanically to ``campaign.json["execution_lock"]["production_receipt_gate_path"]``
   so Stage 2b production fails closed if ``v3`` nondegeneracy, ``ADV-127``
   100% telemetry, PR #1629 variable occupancy, route parity, pathogen-free
   nulls, per-hull posting coverage, or ``FOOD-1-OPTION-A`` fails.
3. Stage 2b Powered 5-Hull Production success criteria evaluator (``>= 10``
   strict passenger-posted voyages per hull, 0 zero-posting hulls, fleet
   ``A5_posted in [2.0, 4.5]``, 95% CI half-width ``<= 0.75``, max/min per-hull
   ``A5_posted <= 3.0x``, plus ``emesis_aerosol`` reported strictly as
   telemetry-only per PR #1678 ``ADV-149``).
"""

from __future__ import annotations

import math
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

_CAMPAIGN_DIR = Path(__file__).resolve().parent
if str(_CAMPAIGN_DIR) not in sys.path:
    sys.path.insert(0, str(_CAMPAIGN_DIR))

from _runtime import load_local_design  # noqa: E402

from picard_framework.analysis.norovirus_a3_food import (
    is_crew_only_vsp_posting,
    is_strict_vsp_passenger_posted,
)

_design = load_local_design()

TARGET_MIN_STRICT_POSTED_PER_HULL = 10
STAGE2B_ASSURANCE_CONFIDENCE = 0.90
STAGE2B_DEFAULT_MIN_ACTIVE_PER_HULL = 30
STAGE2B_SYM_TARGET_FRACTION = 2.0 / 3.0
FLEET_A5_BAND = (2.0, 4.5)
FLEET_A5_CI95_HALF_WIDTH_MAX = 0.75
PER_HULL_A5_MAX_MIN_RATIO_MAX = 3.0

_ADV127_BOOL_COLS = frozenset({"crew_duty_exclusion_enabled", "steward_mlc_14h_exceeded"})
_ADV127_INT_COLS = frozenset({
    "n_crew_bridge",
    "crew_duty_exclusion_excluded_hosts",
    "crew_duty_exclusion_food_hosts",
    "crew_duty_exclusion_nonfood_hosts",
    "crew_duty_exclusion_refused_events",
    "crew_duty_exclusion_released_events",
    "crew_duty_exclusion_off_duty_at_end",
})
_ADV127_FLOAT_COLS = frozenset({
    "steward_deliveries_per_steward_day",
    "steward_cleanups_per_steward_day",
    "steward_mlc_load_hours_per_steward_day",
    "steward_mlc_14h_utilization",
})

_ROUTED_COUNT_COLUMNS: tuple[str, ...] = (
    "route_count_food",
    "route_count_fomite",
    "route_count_flush_aerosol",
    "route_count_hvac_airborne",
    "route_count_direct_contact",
    "route_count_caregiver",
    "route_count_aerosol",
    "route_count_droplet",
    "route_count_emesis_aerosol",
    "route_count_environmental_source",
    "route_count_other",
)


def _is_finite_nonneg_float(value: Any) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    val = float(value)
    return math.isfinite(val) and val >= 0.0


def _is_nonneg_int(value: Any) -> bool:
    return not isinstance(value, bool) and isinstance(value, int) and value >= 0


def validate_adv127_row_fields(row: Mapping[str, Any]) -> list[str]:
    """Return errors if any of the 13 ADV-127 telemetry columns is missing or invalid."""
    errors: list[str] = []
    for col in _design.ADV127_TELEMETRY_COLUMNS:
        if col not in row or row[col] is None:
            errors.append(f"missing ADV-127 column {col}")
            continue
        val = row[col]
        if col in _ADV127_BOOL_COLS:
            if not isinstance(val, bool):
                errors.append(f"ADV-127 {col} is not bool")
            elif col == "crew_duty_exclusion_enabled" and val is not True:
                errors.append("ADV-127 crew_duty_exclusion_enabled is not True")
        elif col in _ADV127_INT_COLS:
            if not _is_nonneg_int(val):
                errors.append(f"ADV-127 {col} is not non-negative int")
            elif col == "n_crew_bridge" and int(val) <= 0:
                errors.append("ADV-127 n_crew_bridge must be > 0")
        elif col in _ADV127_FLOAT_COLS and not _is_finite_nonneg_float(val):
            errors.append(f"ADV-127 {col} is not finite non-negative float")
    return errors


def summarize_adv127_telemetry(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Audit 100% ADV-127 operational telemetry coverage across all rows."""
    failing_cells = 0
    sample_errors: list[str] = []
    duty_excl_enabled = 0
    mlc_exceeded = 0
    for idx, row in enumerate(rows):
        errs = validate_adv127_row_fields(row)
        if errs:
            failing_cells += 1
            if len(sample_errors) < 10:
                sample_errors.append(f"row[{idx}]: {errs[0]}")
        else:
            duty_excl_enabled += int(bool(row["crew_duty_exclusion_enabled"]))
            mlc_exceeded += int(bool(row["steward_mlc_14h_exceeded"]))
    total = len(rows)
    complete = total - failing_cells
    coverage = (complete / total) if total > 0 else 0.0
    return {
        "cells_checked": total,
        "cells_complete": complete,
        "coverage_fraction": coverage,
        "complete_100pct": total > 0 and failing_cells == 0,
        "crew_duty_exclusion_enabled_cells": duty_excl_enabled,
        "steward_mlc_14h_exceeded_cells": mlc_exceeded,
        "sample_errors": sample_errors,
    }


def summarize_emesis_aerosol_telemetry(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Report PR #1678 (ADV-149) emesis-aerosol counts strictly as telemetry-only."""
    emesis_total = 0
    fomite_total = 0
    food_total = 0
    hvac_total = 0
    routed_total = 0
    for row in rows:
        emesis_total += int(row.get("route_count_emesis_aerosol") or 0)
        fomite_total += int(row.get("route_count_fomite") or 0)
        food_total += int(row.get("route_count_food") or 0)
        hvac_total += int(row.get("route_count_hvac_airborne") or 0)
        routed_total += sum(int(row.get(col) or 0) for col in _ROUTED_COUNT_COLUMNS)
    nonfood_total = max(0, routed_total - food_total)
    return {
        "gate_policy": _design.EMESIS_AEROSOL_CONTRACT,
        "is_pass_fail_gate": False,
        "hvac_airborne_multiplier_preserved": _design.EXPECTED_HVAC_AIRBORNE_MULTIPLIER,
        "emesis_aerosol_multiplier_preserved": _design.EXPECTED_EMESIS_AEROSOL_MULTIPLIER,
        "cells_examined": len(rows),
        "route_count_emesis_aerosol_total": emesis_total,
        "route_count_fomite_total": fomite_total,
        "route_count_food_total": food_total,
        "route_count_hvac_airborne_total": hvac_total,
        "routed_infections_total": routed_total,
        "nonfood_secondary_total": nonfood_total,
        "emesis_share_of_routed": (emesis_total / routed_total) if routed_total > 0 else None,
        "emesis_share_of_nonfood_secondary": (
            (emesis_total / nonfood_total) if nonfood_total > 0 else None
        ),
        "fomite_to_emesis_ratio": (fomite_total / emesis_total) if emesis_total > 0 else None,
    }


def _binom_tail_ge(k: int, n: int, p: float) -> float:
    """Exact binomial upper tail P(Bin(n, p) >= k) computed in log-space for stability."""
    if k <= 0:
        return 1.0
    if k > n or p <= 0.0:
        return 0.0
    if p >= 1.0:
        return 1.0
    log_p = math.log(p)
    log_q = math.log1p(-p)
    log_n_fact = math.lgamma(n + 1)
    total = 0.0
    for j in range(k, n + 1):
        log_pmf = (
            log_n_fact
            - math.lgamma(j + 1)
            - math.lgamma(n - j + 1)
            + j * log_p
            + (n - j) * log_q
        )
        total += math.exp(log_pmf)
    return min(1.0, total)


def wilson_lower_bound(k: int, n: int, z: float = 1.2815515655446004) -> float:
    """One-sided lower Wilson score bound (default z=1.2816 -> ~90% lower confidence)."""
    if n <= 0:
        return 0.0
    p_hat = k / n
    z2 = z * z
    denom = 1.0 + z2 / n
    center = p_hat + z2 / (2.0 * n)
    margin = z * math.sqrt((p_hat * (1.0 - p_hat) + z2 / (4.0 * n)) / n)
    return max(0.0, (center - margin) / denom)


def size_replicates_for_target_postings(
    posting_yield: float,
    *,
    target_posted: int = TARGET_MIN_STRICT_POSTED_PER_HULL,
    confidence: float = STAGE2B_ASSURANCE_CONFIDENCE,
    min_n: int = STAGE2B_DEFAULT_MIN_ACTIVE_PER_HULL,
    max_n: int = 120,
) -> dict[str, Any]:
    """Find smallest active replicate count N with P(Bin(N, p) >= target) >= confidence."""
    if posting_yield <= 0.0:
        return {
            "required_n": None,
            "recommended_n": int(max_n),
            "within_bank_capacity": False,
            "achieved_assurance": 0.0,
        }
    start_n = max(int(target_posted), int(min_n))
    for candidate in range(start_n, int(max_n) + 1):
        assurance = _binom_tail_ge(int(target_posted), candidate, posting_yield)
        if assurance >= confidence:
            return {
                "required_n": candidate,
                "recommended_n": candidate,
                "within_bank_capacity": True,
                "achieved_assurance": round(assurance, 6),
            }
    assurance_at_cap = _binom_tail_ge(int(target_posted), int(max_n), posting_yield)
    # Search upward (bounded at 2000) to report exact required_n when exceeding bank cap.
    required_uncapped: int | None = None
    for candidate in range(int(max_n) + 1, 2001):
        if _binom_tail_ge(int(target_posted), candidate, posting_yield) >= confidence:
            required_uncapped = candidate
            break
    return {
        "required_n": required_uncapped,
        "recommended_n": int(max_n),
        "within_bank_capacity": False,
        "achieved_assurance": round(assurance_at_cap, 6),
    }


def _split_hull_replicates(
    hull_label: str,
    total_n: int,
    sym_fraction: float = STAGE2B_SYM_TARGET_FRACTION,
) -> dict[str, int]:
    """Split a per-hull total active replicate count into (sym, asym) honoring floors & bank caps."""
    floors = _design.STAGE2A_BOARDING_ALLOCATION[hull_label]
    caps = _design.BANKED_BOARDING_CAPACITY_BY_HULL[hull_label]
    sym_floor, asym_floor = floors["sym_founder_present"], floors["asym_only_founder"]
    sym_cap, asym_cap = caps["sym_founder_present"], caps["asym_only_founder"]
    clamped_total = min(sym_cap + asym_cap, max(sym_floor + asym_floor, int(total_n)))
    sym_target = round(clamped_total * sym_fraction)
    sym_n = min(sym_cap, max(sym_floor, sym_target))
    asym_n = clamped_total - sym_n
    if asym_n < asym_floor:
        asym_n = asym_floor
        sym_n = min(sym_cap, max(sym_floor, clamped_total - asym_n))
    elif asym_n > asym_cap:
        asym_n = asym_cap
        sym_n = min(sym_cap, max(sym_floor, clamped_total - asym_n))
    return {"sym_founder_present": int(sym_n), "asym_only_founder": int(asym_n)}


def _hull_stage2a_posting_record(
    hull_label: str,
    hull_rows: Sequence[Mapping[str, Any]],
    *,
    target_posted: int,
    confidence: float,
) -> dict[str, Any]:
    bank = _design.RENEWAL_BOARDING_BANKS[hull_label]
    analytic = {
        str(k): float(v)
        for k, v in bank["pooled"]["analytic_stratum_probabilities"].items()
    }
    sym_rows = [r for r in hull_rows if str(r.get("stratum")) == "sym_founder_present"]
    asym_rows = [r for r in hull_rows if str(r.get("stratum")) == "asym_only_founder"]
    n_active = len(hull_rows)
    strict_posted = sum(1 for r in hull_rows if is_strict_vsp_passenger_posted(r))
    crew_only = sum(1 for r in hull_rows if is_crew_only_vsp_posting(r))
    sym_posted = sum(1 for r in sym_rows if is_strict_vsp_passenger_posted(r))
    asym_posted = sum(1 for r in asym_rows if is_strict_vsp_passenger_posted(r))

    sym_rate = (sym_posted / len(sym_rows)) if sym_rows else None
    asym_rate = (asym_posted / len(asym_rows)) if asym_rows else None
    raw_rate = (strict_posted / n_active) if n_active > 0 else None
    # Active-conditional analytic weighted posting rate across sym + asym strata
    active_prob_mass = analytic.get("sym_founder_present", 0.0) + analytic.get("asym_only_founder", 0.0)
    weighted_rate: float | None = None
    if sym_rate is not None and asym_rate is not None and active_prob_mass > 0.0:
        weighted_rate = (
            analytic.get("sym_founder_present", 0.0) * sym_rate
            + analytic.get("asym_only_founder", 0.0) * asym_rate
        ) / active_prob_mass

    # Planning rate for Stage 2b sizing: conservative lower Wilson bound on active sample,
    # bounded above by the observed active-conditional stratum-weighted yield when available.
    wilson_lb = wilson_lower_bound(strict_posted, n_active) if n_active > 0 else 0.0
    planning_rate = min(wilson_lb, weighted_rate) if (weighted_rate is not None and weighted_rate > 0.0) else wilson_lb
    caps = _design.BANKED_BOARDING_CAPACITY_BY_HULL[hull_label]
    cap_total = caps["sym_founder_present"] + caps["asym_only_founder"]
    default_min = max(
        STAGE2B_DEFAULT_MIN_ACTIVE_PER_HULL,
        sum(_design.STAGE2A_BOARDING_ALLOCATION[hull_label].values()),
    )
    sizing = size_replicates_for_target_postings(
        planning_rate,
        target_posted=target_posted,
        confidence=confidence,
        min_n=default_min,
        max_n=cap_total,
    )
    split = _split_hull_replicates(hull_label, int(sizing["recommended_n"]))
    return {
        "stage2a_active_rows": n_active,
        "stage2a_sym_rows": len(sym_rows),
        "stage2a_asym_rows": len(asym_rows),
        "strict_posted_rows": strict_posted,
        "crew_only_posted_rows_excluded": crew_only,
        "observed_strict_posting_yield": raw_rate,
        "sym_strict_posting_yield": sym_rate,
        "asym_strict_posting_yield": asym_rate,
        "analytic_weighted_active_posting_yield": weighted_rate,
        "planning_posting_yield_lower_bound": round(planning_rate, 6),
        "banked_active_capacity": cap_total,
        "stage2b_sizing": sizing,
        "recommended_stage2b_allocation": split,
    }


def compute_stage2b_per_hull_sizing(
    boarding_active_rows: Sequence[Mapping[str, Any]],
    *,
    target_posted: int = TARGET_MIN_STRICT_POSTED_PER_HULL,
    confidence: float = STAGE2B_ASSURANCE_CONFIDENCE,
) -> dict[str, Any]:
    """Empirically size Stage 2b per-hull renewal replicates from Stage 2a posting yields."""
    per_hull: dict[str, Any] = {}
    recommended_allocation: dict[str, dict[str, int]] = {}
    zero_posting_hulls: list[str] = []
    capacity_exceeded_hulls: list[str] = []

    for hull in _design.HULLS:
        label = hull["hull_label"]
        hull_rows = [r for r in boarding_active_rows if str(r.get("hull_label")) == label]
        rec = _hull_stage2a_posting_record(
            label, hull_rows, target_posted=target_posted, confidence=confidence,
        )
        per_hull[label] = rec
        recommended_allocation[label] = rec["recommended_stage2b_allocation"]
        if rec["strict_posted_rows"] == 0:
            zero_posting_hulls.append(label)
        if not rec["stage2b_sizing"]["within_bank_capacity"]:
            capacity_exceeded_hulls.append(label)

    total_active = sum(sum(v.values()) for v in recommended_allocation.values())
    total_cells = (
        _design.FOOD_TOTAL_CELL_COUNT
        + _design.BOARDING_NULL_CELL_COUNT
        + total_active
    )
    return {
        "target_min_strict_posted_per_hull": int(target_posted),
        "assurance_confidence": float(confidence),
        "per_hull": per_hull,
        "recommended_stage2b_boarding_allocation": recommended_allocation,
        "recommended_stage2b_active_boarding_cells": total_active,
        "recommended_stage2b_total_cells": total_cells,
        "zero_posting_canary_hulls": zero_posting_hulls,
        "capacity_exceeded_hulls": capacity_exceeded_hulls,
        "all_hulls_within_bank_capacity": not capacity_exceeded_hulls,
    }


def _five_hull_a5_range(iw_a5: Mapping[str, Any]) -> dict[str, Any]:
    per_hull_vals: dict[str, float | None] = {}
    finite_vals: list[float] = []
    for hull in _design.HULLS:
        label = hull["hull_label"]
        entry = (iw_a5.get("per_hull") or {}).get(label) or {}
        val = entry.get("a5_posted")
        if isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(float(val)) and float(val) > 0.0:
            fval = float(val)
            per_hull_vals[label] = fval
            finite_vals.append(fval)
        else:
            per_hull_vals[label] = None
    all_finite = len(finite_vals) == len(_design.HULLS)
    min_a5 = min(finite_vals) if finite_vals else None
    max_a5 = max(finite_vals) if finite_vals else None
    ratio = (max_a5 / min_a5) if (min_a5 is not None and max_a5 is not None and min_a5 > 0.0) else None
    return {
        "per_hull_a5_posted": per_hull_vals,
        "hulls_with_finite_positive_a5": len(finite_vals),
        "all_five_hulls_finite_positive": all_finite,
        "min_hull_a5_posted": min_a5,
        "max_hull_a5_posted": max_a5,
        "max_to_min_ratio": ratio,
    }


def evaluate_stage2a_decision_gate(
    *,
    validation_result: Mapping[str, Any],
    rows: Sequence[Mapping[str, Any]],
    diags: Sequence[Mapping[str, Any]],
    food_option_a_report: Mapping[str, Any],
    renewal_boarding_report: Mapping[str, Any],
    route_parity_all_exact: bool,
) -> dict[str, Any]:
    """Evaluate the hard Stage 2a Scientific Canary -> Stage 2b decision gate."""
    boarding_active = [r for r in rows if str(r.get("cohort_type")) == "renewal_boarding_primary"]
    null_rows = [
        r for r in rows
        if str(r.get("cohort_type")) in ("food_only_receipt_null", "renewal_boarding_null")
    ]
    null_clean = bool(null_rows) and all(
        int(r.get("ever_infected") or 0) == 0
        and int(r.get("ever_ill") or 0) == 0
        and int(r.get("reported_total") or 0) == 0
        for r in null_rows
    )
    adv127 = summarize_adv127_telemetry(rows)
    emesis = summarize_emesis_aerosol_telemetry(rows)
    sizing = compute_stage2b_per_hull_sizing(boarding_active)
    iw_a5 = renewal_boarding_report.get("importance_weighted_a5_posted") or {}
    a5_range = _five_hull_a5_range(iw_a5)
    food_contract = food_option_a_report.get("option_a_contract") or {}

    occ_wired = bool(diags) and all(
        bool((d.get("cabin_occupancy_witness") or {}).get("variable_occupancy_declared"))
        and int((d.get("cabin_occupancy_witness") or {}).get("solo_minor_cabins_total", -1)) == 0
        for d in diags
    )
    covered_hulls = {str(r.get("hull_label")) for r in boarding_active}
    expected_hulls = {h["hull_label"] for h in _design.HULLS}

    checks: dict[str, bool] = {
        "v3_nondegeneracy_valid": (
            validation_result.get("valid") is True
            and validation_result.get("canary_nondegenerate") is True
            and validation_result.get("scientific_payload_contract") == _design.SCIENTIFIC_PAYLOAD_CONTRACT
            and int(validation_result.get("canary_cells_validated") or 0) >= _design.LAUNCHER_MIN_CANARY_CELLS
        ),
        "all_five_hulls_covered": covered_hulls == expected_hulls,
        "adv127_telemetry_100pct": bool(adv127["complete_100pct"]),
        "cabin_occupancy_wired_zero_solo_minors": occ_wired,
        "route_parity_exact": bool(route_parity_all_exact),
        "pathogen_free_nulls_clean": null_clean,
        "food_option_a_passed": food_contract.get("pass") is True,
        "zero_crew_only_leaks_and_zero_dropped_inf": (
            int(food_contract.get("crew_only_leaks") or 0) == 0
            and int(iw_a5.get("crew_only_posted_rows_in_renewal_a5") or 0) == 0
            and int(iw_a5.get("dropped_inf_bootstrap_draws") or 0) == 0
        ),
        "all_hulls_positive_strict_posting_yield": not sizing["zero_posting_canary_hulls"],
        "stage2b_sizing_within_bank_capacity": bool(sizing["all_hulls_within_bank_capacity"]),
        "five_hull_a5_range_measured": bool(a5_range["all_five_hulls_finite_positive"]),
    }
    blocking_reasons = [name for name, passed in checks.items() if not passed]
    return {
        "gate_id": "STAGE2A_TO_STAGE2B_HARD_GATE",
        "scientific_payload_contract": _design.SCIENTIFIC_PAYLOAD_CONTRACT,
        "go_for_stage2b": all(checks.values()),
        "blocking_reasons": blocking_reasons,
        "checks": checks,
        "adv127_telemetry": adv127,
        "five_hull_a5_range": a5_range,
        "stage2b_replicate_sizing": sizing,
        "food_option_a_pass": food_contract.get("pass") is True,
        "food_option_a_checks": dict(food_contract.get("checks") or {}),
        "emesis_aerosol_telemetry_only": emesis,
    }


def evaluate_stage2b_production_criteria(
    *,
    rows: Sequence[Mapping[str, Any]],
    diags: Sequence[Mapping[str, Any]],
    food_option_a_report: Mapping[str, Any],
    renewal_boarding_report: Mapping[str, Any],
    route_parity_all_exact: bool,
    v3_validation_passed: bool | None = None,
) -> dict[str, Any]:
    """Evaluate Stage 2b Powered 5-Hull Production exit criteria."""
    iw_a5 = renewal_boarding_report.get("importance_weighted_a5_posted") or {}
    per_hull_iw = iw_a5.get("per_hull") or {}
    strict_posted_by_hull = {
        h["hull_label"]: int((per_hull_iw.get(h["hull_label"]) or {}).get("strict_posted_rows") or 0)
        for h in _design.HULLS
    }
    zero_posting_hulls = [h for h, count in strict_posted_by_hull.items() if count == 0]
    under_powered_hulls = [
        h for h, count in strict_posted_by_hull.items() if count < TARGET_MIN_STRICT_POSTED_PER_HULL
    ]

    fleet_a5 = iw_a5.get("a5_posted")
    fleet_a5_finite = (
        isinstance(fleet_a5, (int, float))
        and not isinstance(fleet_a5, bool)
        and math.isfinite(float(fleet_a5))
    )
    fleet_in_band = fleet_a5_finite and (FLEET_A5_BAND[0] <= float(fleet_a5) <= FLEET_A5_BAND[1])

    ci = iw_a5.get("bootstrap_ci_95")
    ci_half_width: float | None = None
    if (
        isinstance(ci, Sequence)
        and len(ci) == 2
        and all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v)) for v in ci)
    ):
        ci_half_width = (float(ci[1]) - float(ci[0])) / 2.0
    ci_width_ok = ci_half_width is not None and ci_half_width <= FLEET_A5_CI95_HALF_WIDTH_MAX

    a5_range = _five_hull_a5_range(iw_a5)
    ratio_ok = (
        a5_range["all_five_hulls_finite_positive"]
        and a5_range["max_to_min_ratio"] is not None
        and float(a5_range["max_to_min_ratio"]) <= PER_HULL_A5_MAX_MIN_RATIO_MAX
    )

    adv127 = summarize_adv127_telemetry(rows)
    emesis = summarize_emesis_aerosol_telemetry(rows)
    food_contract = food_option_a_report.get("option_a_contract") or {}
    occ_wired = bool(diags) and all(
        bool((d.get("cabin_occupancy_witness") or {}).get("variable_occupancy_declared"))
        and int((d.get("cabin_occupancy_witness") or {}).get("solo_minor_cabins_total", -1)) == 0
        for d in diags
    )

    checks: dict[str, bool] = {
        "min_strict_posted_per_hull_ge_10": not under_powered_hulls,
        "zero_zero_posting_hulls": not zero_posting_hulls,
        "fleet_a5_posted_in_band": fleet_in_band,
        "fleet_a5_ci95_half_width_le_0_75": ci_width_ok,
        "per_hull_a5_max_min_ratio_le_3_0": ratio_ok,
        "zero_crew_only_leaks_and_zero_dropped_inf": (
            int(food_contract.get("crew_only_leaks") or 0) == 0
            and int(iw_a5.get("crew_only_posted_rows_in_renewal_a5") or 0) == 0
            and int(iw_a5.get("dropped_inf_bootstrap_draws") or 0) == 0
        ),
        "food_option_a_passed": food_contract.get("pass") is True,
        "adv127_telemetry_100pct": bool(adv127["complete_100pct"]),
        "cabin_occupancy_wired_zero_solo_minors": occ_wired,
        "route_parity_exact": bool(route_parity_all_exact),
    }
    if v3_validation_passed is not None:
        checks["v3_nondegeneracy_valid"] = bool(v3_validation_passed)

    return {
        "criteria_id": "STAGE2B_POWERED_FIVE_HULL_PRODUCTION",
        "pass": all(checks.values()),
        "failed_checks": [k for k, ok in checks.items() if not ok],
        "checks": checks,
        "strict_posted_by_hull": strict_posted_by_hull,
        "zero_posting_hulls": zero_posting_hulls,
        "under_powered_hulls": under_powered_hulls,
        "fleet_a5_posted": fleet_a5 if fleet_a5_finite else None,
        "fleet_a5_band": list(FLEET_A5_BAND),
        "fleet_a5_bootstrap_ci_95": list(ci) if isinstance(ci, Sequence) and len(ci) == 2 else None,
        "fleet_a5_ci95_half_width": ci_half_width,
        "fleet_a5_ci95_half_width_ceiling": FLEET_A5_CI95_HALF_WIDTH_MAX,
        "five_hull_a5_range": a5_range,
        "per_hull_a5_max_min_ratio_ceiling": PER_HULL_A5_MAX_MIN_RATIO_MAX,
        "adv127_telemetry": adv127,
        "emesis_aerosol_telemetry_only": emesis,
    }

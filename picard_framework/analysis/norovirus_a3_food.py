"""Wave 1C Norovirus structural diagnostics: dual A3-1/A3-2, FOOD-3, and A5 bootstrap.

Implements:
- ``ADV-133``: Dual ``A3-1`` (pre-censoring AGE-reportable and uncensored
  all-symptomatic) vs. ``A3-2`` (voyage-end right-censored onboard diagnostic)
  estimands from per-case sentinel line-list episode fields with zero hazard
  retuning.
- ``ADV-134``: ``FOOD-3`` object-level telemetry (``lots_minted``,
  ``servings_served``, ``primary_food_onsets``, ``day0_2_food_share``,
  ``secondary_per_primary_ratio``), Days 3-6 secondary fomite cascade
  decomposition by spatial hub and cleaning cadence, and separation of
  unconditional vs. ``0xF00D`` embarkation-receipt-conditioned posting readouts
  without relaxing hard ``food_only_parity`` gates.
- ``ADV-114``: Promoted ``N1_hand_wash`` Norovirus baseline and retired
  ``N3_rot0`` registry constants.
- ``ADV-117``: Complement-weighted pooled ``A5_posted`` with deterministic
  seed-cluster bootstrap 95% CI retaining zero-crew ``+inf`` realizations for
  small-crew hulls (notably ``expedition_cruise_450``).
"""

from __future__ import annotations

import math
import statistics
from typing import Any, Mapping, Sequence

import numpy as np

from telemetry_buffer.observation_model.score_anchors import (
    passes_vsp_passenger_posting_rule,
)

PROMOTED_NORO_BASELINE_ARM_ID = "N1_hand_wash"
RETIRED_NORO_ARM_IDS: frozenset[str] = frozenset({"N3_rot0"})
SMALL_CREW_BOOTSTRAP_HULLS: frozenset[str] = frozenset({"expedition_cruise_450"})

A5_BAND_LOW = 2.5
A5_BAND_HIGH = 4.5
WILSON_Z_95 = 1.959963984540054

# Hard food_only_parity gates (permanently frozen; never relaxed post-hoc).
FOOD_PARITY_MAX_POSTING_RATE = 0.50
FOOD_PARITY_MAX_HULL_POSTING_RATE = 0.625
FOOD_PARITY_MIN_FOOD_SHARE = 0.35
FOOD_PARITY_MAX_SECONDARY_FOMITE_FLUSH_SHARE = 0.55

_A3_COUNT_KEYS = (
    "total_symptomatic",
    "age_eligible_total",
    "age_ineligible_total",
    "age_unknown_total",
    "reported_total",
    "reported_age_eligible",
    "reported_age_ineligible",
    "reported_by_caregiver",
    "uncensored_total",
    "uncensored_reported",
    "uncensored_age_eligible",
    "uncensored_age_eligible_reported",
    "right_censored_total",
    "right_censored_reported",
)

_FOOD3_ROW_FIELDS = (
    ("food3_lots_minted", "lots_minted"),
    ("food3_servings_served", "servings_served"),
    ("food3_primary_food_onsets", "primary_food_onsets"),
    ("food3_day0_2_food_onsets", "day0_2_food_onsets"),
    ("food3_secondary_nonfood_onsets", "secondary_nonfood_onsets"),
)


def _parse_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        val = float(value)
        return None if math.isnan(val) else val
    text = str(value).strip().lower()
    if text in ("", "none", "null", "nan"):
        return None
    if text in ("inf", "+inf", "infinity", "+infinity"):
        return math.inf
    if text in ("-inf", "-infinity"):
        return -math.inf
    try:
        val = float(text)
    except ValueError:
        return None
    return None if math.isnan(val) else val


def _parse_nonneg_int(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value if value >= 0 else None
    if isinstance(value, float):
        if math.isfinite(value) and value >= 0.0 and value.is_integer():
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


def _int_field(mapping: Mapping[str, Any], key: str) -> int:
    return int(mapping.get(key, 0) or 0)


def _is_true(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("true", "1", "yes")


def wilson_ci_95(successes: int, total: int) -> list[float] | None:
    """Two-sided 95% Wilson score interval for a Binomial proportion."""
    if total <= 0 or successes < 0 or successes > total:
        return None
    z2 = WILSON_Z_95 * WILSON_Z_95
    p = successes / total
    denom = 1.0 + z2 / total
    center = (p + z2 / (2.0 * total)) / denom
    half = (WILSON_Z_95 / denom) * math.sqrt(
        (p * (1.0 - p) + z2 / (4.0 * total)) / total,
    )
    return [max(0.0, center - half), min(1.0, center + half)]


def _safe_ratio(num: float, den: float) -> float | None:
    if den <= 0:
        return None
    return float(num) / float(den)


def _optional_diff(lhs: float | None, rhs: float | None) -> float | None:
    if lhs is None or rhs is None:
        return None
    return lhs - rhs


def _extract_clinical_cases(
    line_list_or_cases: Mapping[str, Any] | Sequence[Mapping[str, Any]] | None,
) -> list[Mapping[str, Any]]:
    if line_list_or_cases is None:
        return []
    if isinstance(line_list_or_cases, Mapping):
        raw = line_list_or_cases.get("clinical_cases") or []
        return [c for c in raw if isinstance(c, Mapping)]
    return [c for c in line_list_or_cases if isinstance(c, Mapping)]


def _case_reported_onboard(case: Mapping[str, Any]) -> bool:
    return str(case.get("reported_via") or "").strip() == "sick_call"


def _case_is_uncensored(case: Mapping[str, Any], voyage_days: float) -> bool:
    onset = _parse_float(case.get("onset_day"))
    rec_duration = _parse_float(case.get("recovery_day"))
    if (
        onset is None
        or rec_duration is None
        or not math.isfinite(onset)
        or not math.isfinite(rec_duration)
    ):
        return False
    return (onset + rec_duration) <= float(voyage_days) + 1e-9


def _tally_a3_age_eligibility(
    counts: dict[str, int],
    elig: Any,
    reported: bool,
) -> None:
    if elig is True:
        counts["age_eligible_total"] += 1
        if reported:
            counts["reported_age_eligible"] += 1
        return
    if elig is False:
        counts["age_ineligible_total"] += 1
        if reported:
            counts["reported_age_ineligible"] += 1
        return
    counts["age_unknown_total"] += 1


def _tally_a3_censoring(
    counts: dict[str, int],
    uncensored: bool,
    elig: Any,
    reported: bool,
) -> None:
    if not uncensored:
        counts["right_censored_total"] += 1
        if reported:
            counts["right_censored_reported"] += 1
        return
    counts["uncensored_total"] += 1
    if reported:
        counts["uncensored_reported"] += 1
    if elig is True:
        counts["uncensored_age_eligible"] += 1
        if reported:
            counts["uncensored_age_eligible_reported"] += 1


def _accumulate_dual_a3_case(
    counts: dict[str, int],
    case: Mapping[str, Any],
    voyage_days: float,
) -> None:
    counts["total_symptomatic"] += 1
    reported = _case_reported_onboard(case)
    elig = case.get("episode_age_eligible")
    uncensored = _case_is_uncensored(case, voyage_days)
    if reported:
        counts["reported_total"] += 1
        if bool(case.get("reported_by_caregiver")):
            counts["reported_by_caregiver"] += 1
    _tally_a3_age_eligibility(counts, elig, reported)
    _tally_a3_censoring(counts, uncensored, elig, reported)


def compute_dual_a3_estimands(
    line_list_or_cases: Mapping[str, Any] | Sequence[Mapping[str, Any]] | None,
    *,
    voyage_days: float,
) -> dict[str, Any]:
    """Compute ADV-133 dual A3-1 (pre-censoring) and A3-2 (right-censored) estimands.

    Zero hazard retuning: purely partitions realized symptomatic cases in
    ``sentinel_line_list.json`` by ``episode_age_eligible``, ``recovery_day`` vs.
    ``voyage_days``, and ``reported_by_caregiver``.
    """
    cases = _extract_clinical_cases(line_list_or_cases)
    counts = dict.fromkeys(_A3_COUNT_KEYS, 0)
    for case in cases:
        _accumulate_dual_a3_case(counts, case, voyage_days)

    a3_1_age = _safe_ratio(
        counts["uncensored_age_eligible_reported"],
        counts["uncensored_age_eligible"],
    )
    a3_1_all = _safe_ratio(
        counts["uncensored_reported"],
        counts["uncensored_total"],
    )
    a3_2_onboard = _safe_ratio(
        counts["reported_total"],
        counts["total_symptomatic"],
    )
    a3_2_age = _safe_ratio(
        counts["reported_age_eligible"],
        counts["age_eligible_total"],
    )
    return {
        "voyage_days": round(float(voyage_days), 6),
        "a3_1_pre_censoring_age_reportable": a3_1_age,
        "a3_1_uncensored_all_symptomatic": a3_1_all,
        "a3_2_onboard_right_censored": a3_2_onboard,
        "a3_2_onboard_age_reportable": a3_2_age,
        "censoring_delta": _optional_diff(a3_2_onboard, a3_1_all),
        "age_eligibility_delta": _optional_diff(a3_1_all, a3_1_age),
        "counts": counts,
    }


def _pooled_a3_block(totals: Mapping[str, int], num_key: str, den_key: str) -> dict[str, Any]:
    num = totals[num_key]
    den = totals[den_key]
    return {
        "numerator": num,
        "denominator": den,
        "pooled": _safe_ratio(num, den),
        "wilson_ci_95": wilson_ci_95(min(num, den), den),
    }


def aggregate_dual_a3_across_cells(
    estimands: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Pool dual A3-1 / A3-2 numerators and denominators across cells with 95% Wilson CIs."""
    totals = dict.fromkeys(_A3_COUNT_KEYS, 0)
    for est in estimands:
        counts = est.get("counts") if isinstance(est, Mapping) else None
        if not isinstance(counts, Mapping):
            continue
        for k in _A3_COUNT_KEYS:
            totals[k] += _int_field(counts, k)

    return {
        "cells": len(estimands),
        "a3_1_pre_censoring_age_reportable": _pooled_a3_block(
            totals,
            "uncensored_age_eligible_reported",
            "uncensored_age_eligible",
        ),
        "a3_1_uncensored_all_symptomatic": _pooled_a3_block(
            totals,
            "uncensored_reported",
            "uncensored_total",
        ),
        "a3_2_onboard_right_censored": _pooled_a3_block(
            totals,
            "reported_total",
            "total_symptomatic",
        ),
        "a3_2_onboard_age_reportable": _pooled_a3_block(
            totals,
            "reported_age_eligible",
            "age_eligible_total",
        ),
        "counts": totals,
    }


def _rank_hub_breakdown(
    by_hub: Mapping[str, Mapping[str, Any]],
    total_day3_6: int,
) -> list[dict[str, Any]]:
    ranked: list[dict[str, Any]] = []
    for hub, entry in by_hub.items():
        if not isinstance(entry, Mapping):
            continue
        d36 = _int_field(entry, "day3_6")
        tot = _int_field(entry, "total")
        ranked.append({
            "spatial_hub": str(hub),
            "total": tot,
            "day3_6": d36,
            "day3_6_share": (d36 / total_day3_6) if total_day3_6 > 0 else 0.0,
            "fomite_zone_class": entry.get("fomite_zone_class"),
            "routine_events_per_day": entry.get("routine_events_per_day"),
            "routine_coverage": entry.get("routine_coverage"),
        })
    ranked.sort(key=lambda item: (-int(item["day3_6"]), -int(item["total"]), item["spatial_hub"]))
    return ranked


def _in_day_window(onset_day: float | None, lo: float, hi: float) -> bool:
    return onset_day is not None and lo <= onset_day < hi


def _tally_food3_onsets(cases: Sequence[Mapping[str, Any]]) -> tuple[int, int, int, int]:
    primary_food = 0
    day0_2_food = 0
    secondary_nonfood = 0
    day3_6_secondary = 0
    for case in cases:
        route = str(case.get("dominant_route", "") or "").strip()
        if not route:
            continue
        onset_day = _parse_float(case.get("onset_day"))
        if route in ("food", "common_source_food"):
            primary_food += 1
            day0_2_food += int(_in_day_window(onset_day, 0.0, 3.0))
        else:
            secondary_nonfood += 1
            day3_6_secondary += int(_in_day_window(onset_day, 3.0, 7.0))
    return primary_food, day0_2_food, secondary_nonfood, day3_6_secondary


def _coerce_int_mapping(raw: Any) -> dict[str, int]:
    if not isinstance(raw, Mapping):
        return {}
    return {str(k): int(v) for k, v in raw.items()}


def compute_food3_telemetry(
    common_source_telemetry: Mapping[str, Any] | None,
    secondary_fomite_telemetry: Mapping[str, Any] | None,
    line_list_or_cases: Mapping[str, Any] | Sequence[Mapping[str, Any]] | None,
    *,
    lots_minted_by_item_line: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build ADV-134 FOOD-3 object-level telemetry and Days 3-6 fomite hub decomposition."""
    cs = common_source_telemetry if isinstance(common_source_telemetry, Mapping) else {}
    sf = secondary_fomite_telemetry if isinstance(secondary_fomite_telemetry, Mapping) else {}
    cases = _extract_clinical_cases(line_list_or_cases)

    (
        primary_food_onsets,
        day0_2_food_onsets,
        secondary_nonfood_onsets,
        day3_6_secondary_onsets,
    ) = _tally_food3_onsets(cases)

    day3_6_fomite_flush = _int_field(sf, "day3_6_fomite_flush_events")
    raw_hubs = sf.get("by_spatial_hub")
    by_hub = raw_hubs if isinstance(raw_hubs, Mapping) else {}
    lots_source = (
        lots_minted_by_item_line
        if isinstance(lots_minted_by_item_line, Mapping)
        else cs.get("lots_minted_by_item_line")
    )
    cascade = {
        "total_secondary_events": _int_field(sf, "total_secondary_events"),
        "day3_6_secondary_events": _int_field(sf, "day3_6_secondary_events"),
        "total_fomite_flush_events": _int_field(sf, "total_fomite_flush_events"),
        "day3_6_fomite_flush_events": day3_6_fomite_flush,
        "ranked_spatial_hubs": _rank_hub_breakdown(by_hub, day3_6_fomite_flush),
        "by_cleaning_cadence": dict(sf.get("by_cleaning_cadence") or {}),
        "by_pathway": dict(sf.get("by_pathway") or {}),
    }
    sf_outbreak = sf.get("by_outbreak_disinfection_state")
    if isinstance(sf_outbreak, Mapping):
        cascade["by_outbreak_disinfection_state"] = dict(sf_outbreak)
    sf_pathway_family = sf.get("by_pathway_family")
    if isinstance(sf_pathway_family, Mapping):
        cascade["by_pathway_family"] = dict(sf_pathway_family)
    return {
        "lots_minted": _int_field(cs, "lots_minted"),
        "lots_minted_by_item_line": _coerce_int_mapping(lots_source),
        "servings_served": _int_field(cs, "servings_served"),
        "servings_served_provisioned_lot": _int_field(cs, "servings_served_provisioned_lot"),
        "servings_served_ill_handler": _int_field(cs, "servings_served_ill_handler"),
        "servings_served_ill_diner": _int_field(cs, "servings_served_ill_diner"),
        "objects_minted": _int_field(cs, "objects_minted"),
        "objects_provisioned_lot": _int_field(cs, "objects_provisioned_lot"),
        "exposures": _int_field(cs, "exposures"),
        "infections": _int_field(cs, "infections"),
        "handler_food_infections": _int_field(cs, "handler_food_infections"),
        "primary_food_onsets": primary_food_onsets,
        "day0_2_food_onsets": day0_2_food_onsets,
        "day0_2_food_share": _safe_ratio(day0_2_food_onsets, primary_food_onsets),
        "secondary_nonfood_onsets": secondary_nonfood_onsets,
        "day3_6_secondary_onsets": day3_6_secondary_onsets,
        "secondary_per_primary_ratio": _safe_ratio(
            secondary_nonfood_onsets,
            primary_food_onsets,
        ),
        "secondary_fomite_cascade": cascade,
    }


def _food_route_totals(rows: Sequence[Mapping[str, Any]]) -> dict[str, float]:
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
    return {
        "food": food,
        "fomite_plus_flush": fomite + flush,
        "hvac": hvac,
        "total": food + fomite + flush + hvac + other,
    }


def _food3_row_field(row: Mapping[str, Any], flat_key: str, diag_key: str) -> int:
    val = _parse_nonneg_int(row.get(flat_key))
    if val is not None:
        return val
    diag = row.get("diagnostics")
    f3 = diag.get("food3_telemetry") if isinstance(diag, Mapping) else None
    if isinstance(f3, Mapping):
        nested = _parse_nonneg_int(f3.get(diag_key))
        if nested is not None:
            return nested
    return 0


def _summarize_food_stratum_rows(
    rows: Sequence[Mapping[str, Any]],
) -> tuple[dict[str, float], int, int]:
    per_hull: dict[str, list[int]] = {}
    crew_leaks = 0
    inelig_total = 0
    for row in rows:
        hull = str(row.get("hull_label"))
        bucket = per_hull.setdefault(hull, [0, 0])
        bucket[1] += 1
        if _is_true(row.get("vsp_posted")):
            bucket[0] += 1
            if (_parse_float(row.get("pax_reported_ar")) or 0.0) < 0.03:
                crew_leaks += 1
        inelig = _parse_nonneg_int(row.get("age_ineligible_reported_count"))
        if inelig is not None:
            inelig_total += inelig
    per_hull_rates = {h: per_hull[h][0] / per_hull[h][1] for h in sorted(per_hull)}
    return per_hull_rates, crew_leaks, inelig_total


def _summarize_food3_totals(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    lots_total = sum(_food3_row_field(r, "food3_lots_minted", "lots_minted") for r in rows)
    servings_total = sum(
        _food3_row_field(r, "food3_servings_served", "servings_served")
        for r in rows
    )
    prim_onsets = sum(
        _food3_row_field(r, "food3_primary_food_onsets", "primary_food_onsets")
        for r in rows
    )
    d02_onsets = sum(
        _food3_row_field(r, "food3_day0_2_food_onsets", "day0_2_food_onsets")
        for r in rows
    )
    sec_onsets = sum(
        _food3_row_field(r, "food3_secondary_nonfood_onsets", "secondary_nonfood_onsets")
        for r in rows
    )
    return {
        "lots_minted_total": lots_total,
        "servings_served_total": servings_total,
        "primary_food_onsets_total": prim_onsets,
        "day0_2_food_onsets_total": d02_onsets,
        "day0_2_food_share": _safe_ratio(d02_onsets, prim_onsets),
        "secondary_nonfood_onsets_total": sec_onsets,
        "secondary_per_primary_ratio": _safe_ratio(sec_onsets, prim_onsets),
    }


def _mapping_has_active_ablation(mapping: Mapping[str, Any]) -> bool:
    if (
        _is_true(mapping.get("non_operating_ablation_active"))
        or _is_true(mapping.get("any_non_operating_ablation"))
        or mapping.get("operating_gate_eligible") is False
    ):
        return True
    if any(
        str(k).startswith("non_operating_") and _is_true(v)
        for k, v in mapping.items()
    ):
        return True
    flags = mapping.get("flags")
    return isinstance(flags, Mapping) and any(_is_true(v) for v in flags.values())


def row_has_non_operating_ablation(row: Mapping[str, Any]) -> bool:
    """Return True if a row carries any active non-operating diagnostic ablation."""
    if _mapping_has_active_ablation(row):
        return True
    diag = row.get("diagnostics")
    nested = (
        row.get("diagnostic_ablations"),
        diag.get("diagnostic_ablations") if isinstance(diag, Mapping) else None,
        diag.get("diagnostic_ablation_witness") if isinstance(diag, Mapping) else None,
    )
    return any(
        isinstance(candidate, Mapping) and _mapping_has_active_ablation(candidate)
        for candidate in nested
    )


def _evaluate_food_stratum(rows: Sequence[Mapping[str, Any]], label: str) -> dict[str, Any]:
    if not rows:
        return {
            "conditioning_label": label,
            "rows": 0,
            "evaluated": False,
            "pass": None,
        }
    posted = [r for r in rows if _is_true(r.get("vsp_posted"))]
    posting_rate = len(posted) / len(rows)
    per_hull_rates, crew_leaks, inelig_total = _summarize_food_stratum_rows(rows)
    max_hull_rate = max(per_hull_rates.values())
    totals = _food_route_totals(rows)
    denom = totals["total"]
    food_share = (totals["food"] / denom) if denom > 0.0 else 0.0
    sec_share = (totals["fomite_plus_flush"] / denom) if denom > 0.0 else 1.0
    hvac_zero = math.isclose(totals["hvac"], 0.0, abs_tol=1e-12)
    non_operating_ablation_rows = sum(
        1 for r in rows if row_has_non_operating_ablation(r)
    )
    gate_pass = all((
        crew_leaks == 0,
        inelig_total == 0,
        posting_rate <= FOOD_PARITY_MAX_POSTING_RATE,
        max_hull_rate <= FOOD_PARITY_MAX_HULL_POSTING_RATE,
        food_share >= FOOD_PARITY_MIN_FOOD_SHARE,
        sec_share <= FOOD_PARITY_MAX_SECONDARY_FOMITE_FLUSH_SHARE,
        hvac_zero,
        non_operating_ablation_rows == 0,
    ))
    return {
        "conditioning_label": label,
        "rows": len(rows),
        "evaluated": True,
        "posted_rows": len(posted),
        "posting_rate": posting_rate,
        "posting_rate_wilson_ci_95": wilson_ci_95(len(posted), len(rows)),
        "per_hull_posting_rate": per_hull_rates,
        "max_hull_posting_rate": max_hull_rate,
        "crew_only_leaks": crew_leaks,
        "age_ineligible_reported_total": inelig_total,
        "food_route_share": food_share,
        "secondary_fomite_flush_share": sec_share,
        "hvac_airborne_zero": hvac_zero,
        "food3_summary": _summarize_food3_totals(rows),
        "hard_gate_thresholds": {
            "max_posting_rate": FOOD_PARITY_MAX_POSTING_RATE,
            "max_hull_posting_rate": FOOD_PARITY_MAX_HULL_POSTING_RATE,
            "min_food_share": FOOD_PARITY_MIN_FOOD_SHARE,
            "max_secondary_fomite_flush_share": FOOD_PARITY_MAX_SECONDARY_FOMITE_FLUSH_SHARE,
        },
        "pass": bool(gate_pass),
    }


def _parse_optional_bool(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if value is None:
        return None
    norm = str(value).strip().lower()
    if norm in ("true", "1", "yes"):
        return True
    if norm in ("false", "0", "no"):
        return False
    return None


def _conditioning_label_from_flag(flag: bool | None) -> str:
    if flag is True:
        return "receipt_conditioned_0xF00D"
    if flag is False:
        return "unconditional"
    return "unspecified"


def _classify_food_conditioning(
    row: Mapping[str, Any],
    *,
    legacy_food_parity_conditioned: bool | None = None,
) -> str | None:
    cohort = str(row.get("cohort_type", "")).strip()
    if cohort == "food_only_unconditional":
        return "unconditional"
    flag = _parse_optional_bool(row.get("food_receipt_conditioned"))
    if cohort == "food_only_receipt_conditioned":
        return "unconditional" if flag is False else "receipt_conditioned_0xF00D"
    if cohort == "food_only_parity":
        effective = flag if flag is not None else legacy_food_parity_conditioned
        return _conditioning_label_from_flag(effective)
    return None


def _hydrate_food3_row(
    row: Mapping[str, Any],
    diag: Mapping[str, Any] | None,
) -> Mapping[str, Any]:
    if not isinstance(diag, Mapping):
        return row
    f3 = diag.get("food3_telemetry")
    if not isinstance(f3, Mapping):
        return row
    hydrated = dict(row)
    for flat_key, diag_key in _FOOD3_ROW_FIELDS:
        if hydrated.get(flat_key) is None and f3.get(diag_key) is not None:
            hydrated[flat_key] = f3[diag_key]
    return hydrated


def evaluate_food_posting_by_conditioning(
    rows: Sequence[Mapping[str, Any]],
    *,
    legacy_food_parity_conditioned: bool | None = None,
    diagnostics_by_row: Sequence[Mapping[str, Any] | None] | None = None,
) -> dict[str, Any]:
    """Separate unconditional vs. 0xF00D receipt-conditioned food posting readouts (ADV-134)."""
    unconditional_rows: list[Mapping[str, Any]] = []
    conditioned_rows: list[Mapping[str, Any]] = []
    unspecified_rows: list[Mapping[str, Any]] = []
    for idx, row in enumerate(rows):
        diag = (
            diagnostics_by_row[idx]
            if diagnostics_by_row is not None and idx < len(diagnostics_by_row)
            else None
        )
        view = _hydrate_food3_row(row, diag)
        bucket = _classify_food_conditioning(
            view,
            legacy_food_parity_conditioned=legacy_food_parity_conditioned,
        )
        if bucket == "unconditional":
            unconditional_rows.append(view)
        elif bucket == "receipt_conditioned_0xF00D":
            conditioned_rows.append(view)
        elif bucket == "unspecified":
            unspecified_rows.append(view)
    out: dict[str, Any] = {
        "unconditional": _evaluate_food_stratum(unconditional_rows, "unconditional"),
        "receipt_conditioned_0xF00D": _evaluate_food_stratum(
            conditioned_rows,
            "receipt_conditioned_0xF00D",
        ),
    }
    if unspecified_rows:
        out["unspecified"] = _evaluate_food_stratum(unspecified_rows, "unspecified")
    return out


def _effective_pax_reported_ar(row: Mapping[str, Any]) -> float | None:
    """Resolve passenger reported attack rate from ``pax_reported_ar`` or counts."""
    pax_ar = _parse_float(row.get("pax_reported_ar"))
    if pax_ar is not None and math.isfinite(pax_ar):
        return pax_ar
    rp = _parse_float(row.get("reported_pax"))
    npax = _parse_float(row.get("n_pax"))
    if rp is None or npax is None or not math.isfinite(rp) or not math.isfinite(npax):
        return None
    return (rp / npax) if npax > 0.0 else None


def is_strict_vsp_passenger_posted(row: Mapping[str, Any]) -> bool:
    """Return True iff the voyage is VSP-posted AND passes passenger >= 3% AR."""
    if not _is_true(row.get("vsp_posted")):
        return False
    pax_ar = _effective_pax_reported_ar(row)
    if pax_ar is None or not math.isfinite(pax_ar):
        return False
    return passes_vsp_passenger_posting_rule(
        {"reported_case_attack_rate_passenger": pax_ar},
    )


def is_crew_only_vsp_posting(row: Mapping[str, Any]) -> bool:
    """Return True iff ``vsp_posted`` is True without passenger >= 3% posting."""
    return _is_true(row.get("vsp_posted")) and not is_strict_vsp_passenger_posted(row)


def _pax_driven(row: Mapping[str, Any]) -> bool:
    if not _is_true(row.get("vsp_posted")):
        return False
    pax_ar = _parse_float(row.get("pax_reported_ar"))
    if pax_ar is None or not math.isfinite(pax_ar):
        return False
    return passes_vsp_passenger_posting_rule(
        {"reported_case_attack_rate_passenger": pax_ar},
    )


def _complement_ratio_from_rows(posted: Sequence[Mapping[str, Any]]) -> float | None:
    if not posted:
        return None
    sum_rp = 0.0
    sum_np = 0.0
    sum_rc = 0.0
    sum_nc = 0.0
    for row in posted:
        rp = _parse_float(row.get("reported_pax"))
        npax = _parse_float(row.get("n_pax"))
        rc = _parse_float(row.get("reported_crew"))
        ncrew = _parse_float(row.get("n_crew"))
        if None in (rp, npax, rc, ncrew) or npax <= 0.0 or ncrew <= 0.0:
            return None
        sum_rp += float(rp)
        sum_np += float(npax)
        sum_rc += float(rc)
        sum_nc += float(ncrew)
    pax_rate = sum_rp / sum_np
    crew_rate = sum_rc / sum_nc
    if crew_rate > 0.0:
        return pax_rate / crew_rate
    return math.inf if pax_rate > 0.0 else None


def _ordered_quantile_with_inf(ordered: Sequence[float], q: float) -> float:
    n = len(ordered)
    if n == 1:
        return ordered[0]
    pos = q * (n - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    v_lo = ordered[lo]
    v_hi = ordered[hi]
    if math.isinf(v_lo) or math.isinf(v_hi):
        return math.inf
    if lo == hi:
        return v_lo
    frac = pos - lo
    return v_lo + frac * (v_hi - v_lo)


def _build_a5_cluster_sums(posted: Sequence[Mapping[str, Any]]) -> np.ndarray:
    clusters_map: dict[int, list[tuple[float, float, float, float]]] = {}
    for idx, row in enumerate(posted):
        cluster_key = _parse_nonneg_int(row.get("seed"))
        if cluster_key is None:
            cluster_key = idx
        clusters_map.setdefault(cluster_key, []).append((
            float(_parse_float(row.get("reported_pax")) or 0.0),
            float(_parse_float(row.get("n_pax")) or 0.0),
            float(_parse_float(row.get("reported_crew")) or 0.0),
            float(_parse_float(row.get("n_crew")) or 0.0),
        ))
    return np.asarray(
        [
            [
                sum(t[0] for t in items),
                sum(t[1] for t in items),
                sum(t[2] for t in items),
                sum(t[3] for t in items),
            ]
            for _, items in sorted(clusters_map.items())
        ],
        dtype=float,
    )


def _bootstrap_a5_ratios(
    cluster_sums: np.ndarray,
    n_bootstrap: int,
    seed: int,
) -> tuple[list[float], int]:
    n_clusters = int(cluster_sums.shape[0])
    rng = np.random.default_rng(int(seed))
    draws = rng.integers(0, n_clusters, size=(int(n_bootstrap), n_clusters))
    sampled = cluster_sums[draws].sum(axis=1)
    pax_rates = sampled[:, 0] / sampled[:, 1]
    crew_rates = sampled[:, 2] / sampled[:, 3]
    boot_vals: list[float] = []
    inf_count = 0
    for pr, cr in zip(pax_rates, crew_rates):
        if cr > 0.0:
            boot_vals.append(float(pr / cr))
        elif pr > 0.0:
            boot_vals.append(math.inf)
            inf_count += 1
    boot_vals.sort()
    return boot_vals, inf_count


def complement_weighted_pooled_a5_with_bootstrap_ci(
    rows: Sequence[Mapping[str, Any]],
    *,
    n_bootstrap: int = 2000,
    seed: int = 117001,
    alpha: float = 0.05,
) -> dict[str, Any]:
    """Complement-weighted pooled A5_posted + deterministic seed-cluster bootstrap CI (ADV-117).

    Retains zero-crew ``+inf`` realizations both in the point estimate and in
    bootstrap resamples (never silently dropping ``+inf``).
    """
    posted = [r for r in rows if _pax_driven(r)]
    zero_crew_rows = sum(
        1 for r in posted if (_parse_float(r.get("reported_crew")) or 0.0) <= 0.0
    )
    point = _complement_ratio_from_rows(posted)
    if not posted or point is None:
        return {
            "posted_rows": len(posted),
            "zero_crew_posted_rows": zero_crew_rows,
            "n_clusters": 0,
            "point_estimate": point,
            "ci_95": None,
            "bootstrap_inf_fraction": None,
            "bootstrap_resamples": int(n_bootstrap),
            "bootstrap_seed": int(seed),
            "band": [A5_BAND_LOW, A5_BAND_HIGH],
            "in_band": False,
        }

    cluster_sums = _build_a5_cluster_sums(posted)
    boot_vals, inf_count = _bootstrap_a5_ratios(cluster_sums, n_bootstrap, seed)
    ci = (
        [
            _ordered_quantile_with_inf(boot_vals, alpha / 2.0),
            _ordered_quantile_with_inf(boot_vals, 1.0 - alpha / 2.0),
        ]
        if boot_vals
        else None
    )
    in_band = math.isfinite(point) and (A5_BAND_LOW <= point <= A5_BAND_HIGH)
    return {
        "posted_rows": len(posted),
        "zero_crew_posted_rows": zero_crew_rows,
        "n_clusters": int(cluster_sums.shape[0]),
        "point_estimate": point,
        "ci_95": ci,
        "bootstrap_inf_fraction": (inf_count / len(boot_vals)) if boot_vals else None,
        "bootstrap_resamples": int(n_bootstrap),
        "bootstrap_seed": int(seed),
        "band": [A5_BAND_LOW, A5_BAND_HIGH],
        "in_band": bool(in_band),
    }


def _merge_spatial_hubs(
    hubs: dict[str, dict[str, Any]],
    by_hub: Any,
) -> None:
    if not isinstance(by_hub, Mapping):
        return
    for hub, entry in by_hub.items():
        if not isinstance(entry, Mapping):
            continue
        acc = hubs.setdefault(
            str(hub),
            {
                "total": 0,
                "day3_6": 0,
                "fomite_zone_class": entry.get("fomite_zone_class"),
                "routine_events_per_day": entry.get("routine_events_per_day"),
                "routine_coverage": entry.get("routine_coverage"),
            },
        )
        acc["total"] += _int_field(entry, "total")
        acc["day3_6"] += _int_field(entry, "day3_6")


def _merge_count_buckets(
    dest: dict[str, dict[str, int]],
    src: Any,
) -> None:
    if not isinstance(src, Mapping):
        return
    for key, entry in src.items():
        if not isinstance(entry, Mapping):
            continue
        acc = dest.setdefault(str(key), {"total": 0, "day3_6": 0})
        acc["total"] += _int_field(entry, "total")
        acc["day3_6"] += _int_field(entry, "day3_6")


def summarize_secondary_fomite_hubs_across_cells(
    fomite_telemetries: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Aggregate repaired ADV-134 telemetry; legacy inputs without family buckets fail closed."""
    total_sec = 0
    day3_6_sec = 0
    total_ff = 0
    day3_6_ff = 0
    hubs: dict[str, dict[str, Any]] = {}
    cadences: dict[str, dict[str, int]] = {}
    outbreak_states: dict[str, dict[str, int]] = {}
    pathways: dict[str, dict[str, int]] = {}
    pathway_families: dict[str, dict[str, int]] = {}
    for tel in fomite_telemetries:
        if not isinstance(tel, Mapping):
            continue
        total_sec += _int_field(tel, "total_secondary_events")
        day3_6_sec += _int_field(tel, "day3_6_secondary_events")
        total_ff += _int_field(tel, "total_fomite_flush_events")
        day3_6_ff += _int_field(tel, "day3_6_fomite_flush_events")
        _merge_spatial_hubs(hubs, tel.get("by_spatial_hub"))
        _merge_count_buckets(cadences, tel.get("by_cleaning_cadence"))
        _merge_count_buckets(outbreak_states, tel.get("by_outbreak_disinfection_state"))
        _merge_count_buckets(pathways, tel.get("by_pathway"))
        family_buckets = tel.get("by_pathway_family")
        if not isinstance(family_buckets, Mapping):
            raise ValueError(
                "secondary fomite cascade telemetry lacks valid by_pathway_family; "
                "legacy pre-repair artifacts are outside the repaired reduction contract",
            )
        _merge_count_buckets(pathway_families, family_buckets)
    return {
        "cells": len(fomite_telemetries),
        "total_secondary_events": total_sec,
        "day3_6_secondary_events": day3_6_sec,
        "total_fomite_flush_events": total_ff,
        "day3_6_fomite_flush_events": day3_6_ff,
        "ranked_spatial_hubs": _rank_hub_breakdown(hubs, day3_6_ff),
        "by_cleaning_cadence": cadences,
        "by_outbreak_disinfection_state": outbreak_states,
        "by_pathway": pathways,
        "by_pathway_family": pathway_families,
    }


_PARITY_FAMILY_TO_ROW_COL: tuple[tuple[str, str], ...] = (
    ("fomite", "route_count_fomite"),
    ("direct_contact", "route_count_direct_contact"),
    ("caregiver", "route_count_caregiver"),
    ("emesis_aerosol", "route_count_emesis_aerosol"),
    ("flush_aerosol", "route_count_flush_aerosol"),
    ("hvac_airborne", "route_count_hvac_airborne"),
    ("droplet", "route_count_droplet"),
    ("aerosol", "route_count_aerosol"),
    ("environmental_source", "route_count_environmental_source"),
)

_PARITY_FAMILY_ALIAS: dict[str, str] = {
    "direct": "direct_contact",
    "droplet_contact": "direct_contact",
    "service_to_host": "caregiver",
    "environmental": "environmental_source",
}


def _canonical_parity_family(raw_family: str) -> str:
    return _PARITY_FAMILY_ALIAS.get(raw_family, raw_family)


def check_route_accounting_parity(
    row: Mapping[str, Any],
    common_source_telemetry: Mapping[str, Any] | None,
    secondary_fomite_telemetry: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """Verify exact cross-channel parity between cumulative route counts and cascade/food telemetry.

    Enforces zero dropped handler-food events and zero single-epoch vs.
    cumulative drift across every route family.
    """
    cs = common_source_telemetry if isinstance(common_source_telemetry, Mapping) else {}
    sf = secondary_fomite_telemetry if isinstance(secondary_fomite_telemetry, Mapping) else {}
    cs_food = _int_field(cs, "infections")
    handler_food = _int_field(cs, "handler_food_infections")
    food_tel_total = cs_food + handler_food
    food_row = _int_field(row, "route_count_food")

    by_fam_raw = sf.get("by_pathway_family") if isinstance(sf.get("by_pathway_family"), Mapping) else {}
    fam_totals: dict[str, int] = {}
    for fam, entry in by_fam_raw.items():
        if isinstance(entry, Mapping):
            canon = _canonical_parity_family(str(fam))
            fam_totals[canon] = fam_totals.get(canon, 0) + _int_field(entry, "total")

    mismatches: dict[str, dict[str, int]] = {}
    if food_tel_total != food_row:
        mismatches["food"] = {"telemetry": food_tel_total, "row": food_row, "delta": food_row - food_tel_total}

    row_total = food_row + _int_field(row, "route_count_other")
    for fam, col in _PARITY_FAMILY_TO_ROW_COL:
        r_val = _int_field(row, col)
        t_val = fam_totals.get(fam, 0)
        row_total += r_val
        if t_val != r_val:
            mismatches[fam] = {"telemetry": t_val, "row": r_val, "delta": r_val - t_val}

    sec_total = _int_field(sf, "total_secondary_events")
    tel_total = food_tel_total + sec_total
    dropped_events = row_total - tel_total
    return {
        "parity_ok": (not mismatches) and dropped_events == 0,
        "row_route_total": row_total,
        "telemetry_total": tel_total,
        "dropped_events": dropped_events,
        "food_common_source": cs_food,
        "food_handler": handler_food,
        "food_row": food_row,
        "secondary_total": sec_total,
        "mismatches": mismatches,
    }


OPTION_A_PRIMARY_DAY0_2_SHARE_FLOOR = 0.65
OPTION_A_UNCONDITIONAL_POSTING_CEILING = 0.01
OPTION_A_CONDITIONAL_POSTING_CEILING = FOOD_PARITY_MAX_POSTING_RATE
OPTION_A_MAX_HULL_CONDITIONAL_POSTING_CEILING = FOOD_PARITY_MAX_HULL_POSTING_RATE
OPTION_A_MIN_FOOD_ROUTE_SHARE = FOOD_PARITY_MIN_FOOD_SHARE
OPTION_A_MAX_SECONDARY_FOMITE_FLUSH_SHARE = FOOD_PARITY_MAX_SECONDARY_FOMITE_FLUSH_SHARE


def _resolve_positive_food_probs(
    unconditional_posting_estimate: Mapping[str, Any] | None,
    food_analytic_probs: Mapping[str, float] | None,
) -> dict[str, float]:
    raw: Mapping[str, Any] | None = food_analytic_probs
    if raw is None and isinstance(unconditional_posting_estimate, Mapping):
        candidate = unconditional_posting_estimate.get("stratum_probabilities")
        if isinstance(candidate, Mapping):
            raw = candidate
    if not isinstance(raw, Mapping):
        return {}
    out: dict[str, float] = {}
    for key, val in raw.items():
        label = str(key)
        prob = _parse_float(val)
        if label != "null" and prob is not None and math.isfinite(prob) and prob > 0.0:
            out[label] = prob
    return out


def _food_row_stratum(
    row: Mapping[str, Any],
    food_stratum_by_seed: Mapping[int, str] | None,
) -> str | None:
    for key in ("stratum", "receipt_stratum"):
        val = str(row.get(key) or "").strip()
        if val and val != "null":
            return val
    if food_stratum_by_seed is None:
        return None
    seed = _parse_nonneg_int(row.get("seed"))
    return food_stratum_by_seed.get(seed) if seed is not None else None


def _summarize_option_a_food_posting(
    pos_rows: Sequence[Mapping[str, Any]],
    null_rows: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    per_hull_counts: dict[str, list[int]] = {}
    strict_pos_posted = 0
    raw_pos_posted = 0
    crew_leaks_pos = 0
    for row in pos_rows:
        hull = str(row.get("hull_label") or "unknown")
        bucket = per_hull_counts.setdefault(hull, [0, 0])
        bucket[1] += 1
        if _is_true(row.get("vsp_posted")):
            raw_pos_posted += 1
        if is_strict_vsp_passenger_posted(row):
            strict_pos_posted += 1
            bucket[0] += 1
        elif is_crew_only_vsp_posting(row):
            crew_leaks_pos += 1
    crew_leaks_null = sum(1 for row in null_rows if is_crew_only_vsp_posting(row))
    null_strict_posted = sum(1 for row in null_rows if is_strict_vsp_passenger_posted(row))
    per_hull_rates = {
        hull: counts[0] / counts[1]
        for hull, counts in sorted(per_hull_counts.items())
    }
    cond_rate = (strict_pos_posted / len(pos_rows)) if pos_rows else None
    max_hull_rate = max(per_hull_rates.values()) if per_hull_rates else None
    return {
        "raw_positive_posted_rows": raw_pos_posted,
        "strict_positive_posted_rows": strict_pos_posted,
        "null_strict_posted_rows": null_strict_posted,
        "crew_only_leaks": crew_leaks_pos + crew_leaks_null,
        "crew_only_leaks_positive": crew_leaks_pos,
        "crew_only_leaks_null": crew_leaks_null,
        "crew_only_posted_rows_in_food_option_a": 0,
        "conditional_posting_rate": cond_rate,
        "per_hull_conditional_posting_rate": per_hull_rates,
        "max_hull_conditional_posting_rate": max_hull_rate,
    }


def _stratum_weighted_option_a_food_metrics(
    pos_rows: Sequence[Mapping[str, Any]],
    pos_probs: Mapping[str, float],
    food_stratum_by_seed: Mapping[int, str] | None,
) -> dict[str, Any]:
    if not pos_probs or not pos_rows:
        return {
            "weighted": False,
            "day0_2_food_share": None,
            "secondary_per_primary_ratio": None,
            "conditional_posting_rate": None,
            "stratum_row_counts": {},
        }
    grouped: dict[str, list[Mapping[str, Any]]] = {}
    for row in pos_rows:
        label = _food_row_stratum(row, food_stratum_by_seed)
        if label is not None and label in pos_probs:
            grouped.setdefault(label, []).append(row)
    counts = {s: len(grouped.get(s, ())) for s in sorted(pos_probs)}
    if any(count == 0 for count in counts.values()):
        return {
            "weighted": False,
            "day0_2_food_share": None,
            "secondary_per_primary_ratio": None,
            "conditional_posting_rate": None,
            "stratum_row_counts": counts,
        }
    pos_mass = sum(pos_probs.values())
    w_prim = 0.0
    w_d02 = 0.0
    w_sec = 0.0
    w_post = 0.0
    for stratum, prob in pos_probs.items():
        s_rows = grouped[stratum]
        n = float(len(s_rows))
        w_prim += prob * (sum(_food3_row_field(r, "food3_primary_food_onsets", "primary_food_onsets") for r in s_rows) / n)
        w_d02 += prob * (sum(_food3_row_field(r, "food3_day0_2_food_onsets", "day0_2_food_onsets") for r in s_rows) / n)
        w_sec += prob * (sum(_food3_row_field(r, "food3_secondary_nonfood_onsets", "secondary_nonfood_onsets") for r in s_rows) / n)
        w_post += prob * (sum(1.0 for r in s_rows if is_strict_vsp_passenger_posted(r)) / n)
    return {
        "weighted": True,
        "day0_2_food_share": _safe_ratio(w_d02, w_prim),
        "secondary_per_primary_ratio": _safe_ratio(w_sec, w_prim),
        "conditional_posting_rate": _safe_ratio(w_post, pos_mass),
        "stratum_row_counts": counts,
    }


def _option_a_effective_uncond_ceiling(pos_probs: Mapping[str, float]) -> tuple[float | None, float | None]:
    if not pos_probs:
        return None, None
    pos_mass = float(sum(pos_probs.values()))
    if not math.isfinite(pos_mass) or pos_mass <= 0.0:
        return None, None
    binding_ceiling = min(
        OPTION_A_UNCONDITIONAL_POSTING_CEILING,
        pos_mass * OPTION_A_CONDITIONAL_POSTING_CEILING,
    )
    return pos_mass, binding_ceiling


def _option_a_contract_checks(
    *,
    pos_count: int,
    block_complete: bool,
    full_length_epochs: bool,
    crew_only_leaks: int,
    d02_share: float | None,
    cond_post_rate: float | None,
    cond_post_rate_sw: float | None,
    max_hull_cond_post_rate: float | None,
    uncond_mean: float | None,
    effective_uncond_ceiling: float | None,
    food_route_share: float,
    sec_fomite_flush_share: float,
    age_inelig: int,
    hvac_cum: int,
    parity_failures: int,
    dropped_total: int,
    non_operating_ablation_rows: int = 0,
) -> dict[str, bool]:
    cond_unweighted_ok = (
        cond_post_rate is not None
        and cond_post_rate <= OPTION_A_CONDITIONAL_POSTING_CEILING + 1e-15
    )
    cond_weighted_ok = (
        cond_post_rate_sw is not None
        and cond_post_rate_sw <= OPTION_A_CONDITIONAL_POSTING_CEILING + 1e-15
    )
    return {
        "positive_rows_present": pos_count > 0,
        "food_block_complete": block_complete,
        "food_cells_full_length": bool(full_length_epochs),
        "crew_only_leaks_zero": crew_only_leaks == 0,
        "primary_day0_2_share_ge_floor": (
            d02_share is not None and d02_share >= OPTION_A_PRIMARY_DAY0_2_SHARE_FLOOR
        ),
        "conditional_posting_le_ceiling": cond_unweighted_ok and cond_weighted_ok,
        "max_hull_conditional_posting_le_ceiling": (
            max_hull_cond_post_rate is not None
            and max_hull_cond_post_rate <= OPTION_A_MAX_HULL_CONDITIONAL_POSTING_CEILING + 1e-15
        ),
        "unconditional_posting_le_ceiling": (
            uncond_mean is not None
            and effective_uncond_ceiling is not None
            and uncond_mean <= effective_uncond_ceiling + 1e-15
        ),
        "food_route_share_ge_floor": food_route_share >= OPTION_A_MIN_FOOD_ROUTE_SHARE,
        "secondary_fomite_flush_share_le_ceiling": (
            sec_fomite_flush_share <= OPTION_A_MAX_SECONDARY_FOMITE_FLUSH_SHARE
        ),
        "age_ineligible_zero": age_inelig == 0,
        "cumulative_hvac_zero": hvac_cum == 0,
        "route_accounting_parity_exact": parity_failures == 0 and dropped_total == 0,
        "no_non_operating_ablations": non_operating_ablation_rows == 0,
    }


def _option_a_route_and_parity_summary(
    pos_rows: Sequence[Mapping[str, Any]],
    parity_checks: Sequence[Mapping[str, Any]] | None,
) -> dict[str, Any]:
    route_totals = _food_route_totals(pos_rows)
    route_denom = route_totals["total"]
    food_route_share = (route_totals["food"] / route_denom) if route_denom > 0.0 else 0.0
    sec_share = (route_totals["fomite_plus_flush"] / route_denom) if route_denom > 0.0 else 1.0
    parity_list = list(parity_checks or ())
    return {
        "age_inelig": sum(_int_field(r, "age_ineligible_reported_count") for r in pos_rows),
        "hvac_cum": sum(_int_field(r, "route_count_hvac_airborne") for r in pos_rows),
        "food_route_share": food_route_share,
        "sec_fomite_flush_share": sec_share,
        "parity_checked": len(parity_list),
        "parity_failures": sum(1 for item in parity_list if not bool(item.get("parity_ok"))),
        "dropped_total": sum(int(item.get("dropped_events", 0)) for item in parity_list),
    }


def _select_weighted_or_fallback(weighted: bool, sw_val: float | None, fallback: float | None) -> float | None:
    return sw_val if weighted else fallback


def _extract_uncond_mean(est: Mapping[str, Any] | None) -> float | None:
    if not isinstance(est, Mapping):
        return None
    return _parse_float(est.get("unconditional_mean"))


def _matches_expected_count(observed: int, expected: int | None) -> bool:
    return expected is None or observed == int(expected)


def evaluate_option_a_food_contract(
    rows: Sequence[Mapping[str, Any]],
    *,
    unconditional_posting_estimate: Mapping[str, Any] | None,
    parity_checks: Sequence[Mapping[str, Any]] | None = None,
    expected_positive_rows: int | None = None,
    expected_null_rows: int | None = None,
    full_length_epochs: bool = True,
    food_analytic_probs: Mapping[str, float] | None = None,
    food_stratum_by_seed: Mapping[int, str] | None = None,
) -> dict[str, Any]:
    """Option A FOOD-1 contract: jointly binding conditional + unconditional contract.

    Enforces (ADV-146 / ADV-134):
    - Strict passenger >= 3% VSP posting with zero crew-only posting leaks
      (``crew_only_leaks == 0``, ``crew_only_posted_rows_in_food_option_a == 0``).
    - Jointly binding conditional posting ceilings (``<= 0.50`` fleet unweighted
      and stratum-weighted, ``<= 0.625`` max hull) AND a binding unconditional
      posting ceiling tied to positive receipt probability mass
      (``min(0.01, P(receipt_positive) * 0.50)``), closing the tautological
      ``<= 0.01`` loophole.
    - Analytic positive-stratum-weighted ``day0_2_food_share >= 0.65`` (with
      unweighted fallback only when strata are unannotated).
    - Explicit conditional post-receipt fomite/amplification contract metrics
      (``food_route_share >= 0.35``, ``secondary_fomite_flush_share <= 0.55``,
      ``secondary_per_primary_ratio``) without relaxing frozen ``food_only_parity``
      thresholds.
    """
    pos_rows = [
        r for r in rows
        if str(r.get("cohort_type") or "") == "food_only_receipt_conditioned"
    ]
    null_rows = [
        r for r in rows
        if str(r.get("cohort_type") or "") == "food_only_receipt_null"
    ]
    food3 = _summarize_food3_totals(pos_rows)
    prim_onsets = int(food3["primary_food_onsets_total"])
    d02_onsets = int(food3["day0_2_food_onsets_total"])
    sec_onsets = int(food3["secondary_nonfood_onsets_total"])
    d02_share_unweighted = food3["day0_2_food_share"]
    sec_per_prim_unweighted = food3["secondary_per_primary_ratio"]

    rp_info = _option_a_route_and_parity_summary(pos_rows, parity_checks)
    age_inelig = int(rp_info["age_inelig"])
    hvac_cum = int(rp_info["hvac_cum"])
    food_route_share = float(rp_info["food_route_share"])
    sec_fomite_flush_share = float(rp_info["sec_fomite_flush_share"])
    parity_failures = int(rp_info["parity_failures"])
    dropped_total = int(rp_info["dropped_total"])

    uncond_mean = _extract_uncond_mean(unconditional_posting_estimate)
    pos_probs = _resolve_positive_food_probs(unconditional_posting_estimate, food_analytic_probs)
    pos_mass, effective_uncond_ceiling = _option_a_effective_uncond_ceiling(pos_probs)
    posting = _summarize_option_a_food_posting(pos_rows, null_rows)
    sw = _stratum_weighted_option_a_food_metrics(pos_rows, pos_probs, food_stratum_by_seed)

    is_weighted = bool(sw["weighted"])
    d02_share = _select_weighted_or_fallback(is_weighted, sw["day0_2_food_share"], d02_share_unweighted)
    sec_per_prim = _select_weighted_or_fallback(
        is_weighted, sw["secondary_per_primary_ratio"], sec_per_prim_unweighted,
    )
    implied_cond_from_uncond = _safe_ratio(uncond_mean, pos_mass) if uncond_mean is not None else None
    cond_post_rate_sw = _select_weighted_or_fallback(
        is_weighted, sw["conditional_posting_rate"], implied_cond_from_uncond,
    )

    pos_complete = _matches_expected_count(len(pos_rows), expected_positive_rows)
    null_complete = _matches_expected_count(len(null_rows), expected_null_rows)
    non_operating_ablation_rows = sum(
        1 for r in rows if row_has_non_operating_ablation(r)
    )
    checks = _option_a_contract_checks(
        pos_count=len(pos_rows),
        block_complete=pos_complete and null_complete,
        full_length_epochs=full_length_epochs,
        crew_only_leaks=int(posting["crew_only_leaks"]),
        d02_share=d02_share,
        cond_post_rate=posting["conditional_posting_rate"],
        cond_post_rate_sw=cond_post_rate_sw,
        max_hull_cond_post_rate=posting["max_hull_conditional_posting_rate"],
        uncond_mean=uncond_mean,
        effective_uncond_ceiling=effective_uncond_ceiling,
        food_route_share=food_route_share,
        sec_fomite_flush_share=sec_fomite_flush_share,
        age_inelig=age_inelig,
        hvac_cum=hvac_cum,
        parity_failures=parity_failures,
        dropped_total=dropped_total,
        non_operating_ablation_rows=non_operating_ablation_rows,
    )
    return {
        "contract_id": "FOOD-1-OPTION-A",
        "contract_version": "joint_conditional_unconditional_v2",
        "positive_rows": len(pos_rows),
        "null_rows": len(null_rows),
        "expected_positive_rows": expected_positive_rows,
        "expected_null_rows": expected_null_rows,
        "positive_receipt_probability_mass": pos_mass,
        "primary_food_onsets_total": prim_onsets,
        "day0_2_food_onsets_total": d02_onsets,
        "secondary_nonfood_onsets_total": sec_onsets,
        "day0_2_food_share": d02_share,
        "day0_2_food_share_weighting": (
            "analytic_positive_stratum_weighted" if is_weighted else "unweighted_fallback"
        ),
        "day0_2_food_share_stratum_weighted": sw["day0_2_food_share"],
        "day0_2_food_share_unweighted": d02_share_unweighted,
        "secondary_per_primary_ratio": sec_per_prim,
        "secondary_per_primary_ratio_stratum_weighted": sw["secondary_per_primary_ratio"],
        "secondary_per_primary_ratio_unweighted": sec_per_prim_unweighted,
        "food_route_share": food_route_share,
        "secondary_fomite_flush_share": sec_fomite_flush_share,
        "conditional_posting_rate": posting["conditional_posting_rate"],
        "conditional_posting_rate_stratum_weighted": cond_post_rate_sw,
        "conditional_posting_rate_implied_from_unconditional": implied_cond_from_uncond,
        "per_hull_conditional_posting_rate": posting["per_hull_conditional_posting_rate"],
        "max_hull_conditional_posting_rate": posting["max_hull_conditional_posting_rate"],
        "strict_positive_posted_rows": posting["strict_positive_posted_rows"],
        "raw_positive_posted_rows": posting["raw_positive_posted_rows"],
        "null_strict_posted_rows": posting["null_strict_posted_rows"],
        "crew_only_leaks": posting["crew_only_leaks"],
        "crew_only_posted_rows_in_food_option_a": posting["crew_only_posted_rows_in_food_option_a"],
        "unconditional_posting_mean": uncond_mean,
        "effective_unconditional_posting_ceiling": effective_uncond_ceiling,
        "age_ineligible_reported_total": age_inelig,
        "cumulative_hvac_food_total": hvac_cum,
        "route_accounting_parity_checked_rows": int(rp_info["parity_checked"]),
        "route_accounting_parity_failures": parity_failures,
        "route_accounting_dropped_events": dropped_total,
        "non_operating_ablation_rows": non_operating_ablation_rows,
        "stratum_row_counts": sw["stratum_row_counts"],
        "thresholds": {
            "min_day0_2_primary_food_share": OPTION_A_PRIMARY_DAY0_2_SHARE_FLOOR,
            "max_conditional_posting_rate": OPTION_A_CONDITIONAL_POSTING_CEILING,
            "max_hull_conditional_posting_rate": OPTION_A_MAX_HULL_CONDITIONAL_POSTING_CEILING,
            "max_unconditional_posting_rate_cap": OPTION_A_UNCONDITIONAL_POSTING_CEILING,
            "max_unconditional_posting_rate_effective": effective_uncond_ceiling,
            "min_food_route_share": OPTION_A_MIN_FOOD_ROUTE_SHARE,
            "max_secondary_fomite_flush_share": OPTION_A_MAX_SECONDARY_FOMITE_FLUSH_SHARE,
            "max_crew_only_leaks": 0,
        },
        "checks": checks,
        "pass": all(checks.values()),
    }


def _posted_row_quad(row: Mapping[str, Any]) -> tuple[float, float, float, float]:
    """Return ``(pax_rep, pax_denom, crew_rep, crew_denom)`` gated on strict passenger >= 3% VSP posting."""
    if not is_strict_vsp_passenger_posted(row):
        return (0.0, 0.0, 0.0, 0.0)
    return (
        float(_int_field(row, "reported_pax")),
        float(_int_field(row, "n_pax")),
        float(_int_field(row, "reported_crew")),
        float(_int_field(row, "n_crew")),
    )


def _ratio_from_quad(quad: Sequence[float]) -> dict[str, float | None]:
    pax_rep, pax_den, crew_rep, crew_den = (
        float(quad[0]), float(quad[1]), float(quad[2]), float(quad[3]),
    )
    pax_ar = (pax_rep / pax_den) if pax_den > 0.0 else None
    crew_ar = (crew_rep / crew_den) if crew_den > 0.0 else None
    if pax_ar is None or crew_ar is None:
        a5: float | None = None
    elif crew_ar > 0.0:
        a5 = pax_ar / crew_ar
    else:
        a5 = math.inf if pax_ar > 0.0 else None
    return {
        "posted_pax_ar": pax_ar,
        "posted_crew_ar": crew_ar,
        "a5_posted": a5,
    }


def _weighted_hull_quad(
    stratum_arrays: Mapping[str, np.ndarray],
    analytic_probs: Mapping[str, float],
    active_strata: Sequence[str],
) -> tuple[np.ndarray | None, dict[str, float | None]]:
    """Compute Horvitz-Thompson weighted posted 4-tuple and posterior posted weights."""
    if any(s not in stratum_arrays or len(stratum_arrays[s]) == 0 for s in active_strata):
        return None, {s: None for s in active_strata}
    total = np.zeros(4, dtype=float)
    post_mass: dict[str, float] = {}
    for stratum in active_strata:
        prob = float(analytic_probs.get(stratum, 0.0))
        arr = stratum_arrays[stratum]
        mean_quad = arr.mean(axis=0)
        total += prob * mean_quad
        post_rate = float(np.mean(arr[:, 1] > 0.0))
        post_mass[stratum] = prob * post_rate
    denom_mass = sum(post_mass.values())
    post_weights = {
        s: (post_mass[s] / denom_mass if denom_mass > 0.0 else None)
        for s in active_strata
    }
    return total, post_weights


def _bootstrap_summary_from_totals(totals: np.ndarray) -> dict[str, Any]:
    """Summarize bootstrap 4-tuple totals while retaining zero-crew ``+inf`` draws."""
    posted_mask = (totals[:, 1] > 0.0) & (totals[:, 3] > 0.0)
    zero_posted_draws = int(np.sum(~posted_mask))
    finite_mask = posted_mask & (totals[:, 2] > 0.0)
    inf_mask = posted_mask & (totals[:, 2] <= 0.0) & (totals[:, 0] > 0.0)

    finite_ratios: list[float] = []
    if np.any(finite_mask):
        pax_ar = totals[finite_mask, 0] / totals[finite_mask, 1]
        crew_ar = totals[finite_mask, 2] / totals[finite_mask, 3]
        finite_ratios = sorted(float(v) for v in (pax_ar / crew_ar))

    inf_draws = int(np.sum(inf_mask))
    ordered = finite_ratios + [math.inf] * inf_draws
    ci = (
        [
            _ordered_quantile_with_inf(ordered, 0.025),
            _ordered_quantile_with_inf(ordered, 0.975),
        ]
        if ordered
        else None
    )
    return {
        "bootstrap_ci_95": ci,
        "bootstrap_valid_draws": len(ordered),
        "bootstrap_finite_draws": len(finite_ratios),
        "bootstrap_inf_draws": inf_draws,
        "bootstrap_inf_fraction": (inf_draws / len(ordered)) if ordered else None,
        "bootstrap_zero_posted_draws": zero_posted_draws,
        "dropped_inf_bootstrap_draws": 0,
    }


def _stratified_bootstrap_a5_summary(
    complete_hulls: Sequence[str],
    arrays_by_hull: Mapping[str, Mapping[str, np.ndarray]],
    analytic_probs_by_hull: Mapping[str, Mapping[str, float]],
    active_strata: Sequence[str],
    *,
    n_bootstrap: int,
    bootstrap_seed: int,
) -> dict[str, Any]:
    if not complete_hulls or n_bootstrap <= 0:
        return {
            "bootstrap_ci_95": None,
            "bootstrap_valid_draws": 0,
            "bootstrap_finite_draws": 0,
            "bootstrap_inf_draws": 0,
            "bootstrap_inf_fraction": None,
            "bootstrap_zero_posted_draws": 0,
            "dropped_inf_bootstrap_draws": 0,
        }
    rng = np.random.default_rng(int(bootstrap_seed))
    totals = np.zeros((n_bootstrap, 4), dtype=float)
    for hull in complete_hulls:
        probs = analytic_probs_by_hull[hull]
        for stratum in active_strata:
            prob = float(probs.get(stratum, 0.0))
            arr = arrays_by_hull[hull][stratum]
            n = len(arr)
            idx = rng.integers(0, n, size=(n_bootstrap, n))
            means = arr[idx].mean(axis=1)
            totals += prob * means
    return _bootstrap_summary_from_totals(totals)


def _stratified_bootstrap_a5_ci(
    complete_hulls: Sequence[str],
    arrays_by_hull: Mapping[str, Mapping[str, np.ndarray]],
    analytic_probs_by_hull: Mapping[str, Mapping[str, float]],
    active_strata: Sequence[str],
    *,
    n_bootstrap: int,
    bootstrap_seed: int,
) -> list[float] | None:
    return _stratified_bootstrap_a5_summary(
        complete_hulls,
        arrays_by_hull,
        analytic_probs_by_hull,
        active_strata,
        n_bootstrap=n_bootstrap,
        bootstrap_seed=bootstrap_seed,
    )["bootstrap_ci_95"]


def _group_renewal_rows(
    rows: Sequence[Mapping[str, Any]],
    analytic_probs_by_hull: Mapping[str, Mapping[str, float]],
    active_strata: Sequence[str],
) -> tuple[dict[str, dict[str, np.ndarray]], dict[str, int], dict[str, int]]:
    grouped: dict[str, dict[str, list[tuple[float, float, float, float]]]] = {}
    strict_counts: dict[str, int] = dict.fromkeys(analytic_probs_by_hull, 0)
    crew_only_counts: dict[str, int] = dict.fromkeys(analytic_probs_by_hull, 0)
    for row in rows:
        hull = str(row.get("hull_label") or "")
        stratum = str(row.get("stratum") or "")
        if hull not in analytic_probs_by_hull or stratum not in active_strata:
            continue
        grouped.setdefault(hull, {}).setdefault(stratum, []).append(_posted_row_quad(row))
        if is_strict_vsp_passenger_posted(row):
            strict_counts[hull] += 1
        elif is_crew_only_vsp_posting(row):
            crew_only_counts[hull] += 1
    arrays = {
        hull: {s: np.asarray(quads, dtype=float) for s, quads in strata_map.items()}
        for hull, strata_map in grouped.items()
    }
    return arrays, strict_counts, crew_only_counts


def importance_weighted_renewal_a5_with_bootstrap_ci(
    rows: Sequence[Mapping[str, Any]],
    analytic_probs_by_hull: Mapping[str, Mapping[str, float]],
    *,
    active_strata: Sequence[str] = ("sym_founder_present", "asym_only_founder"),
    n_bootstrap: int = 2000,
    bootstrap_seed: int = 20261231,
) -> dict[str, Any]:
    """Compute analytic-stratum importance-weighted renewal ``A5_posted`` per hull and pooled.

    Enforces strict passenger >= 3% VSP posting (``crew_only_posted_rows_in_renewal_a5 == 0``),
    weights each ``(hull, stratum)`` cell's posted passenger/crew reported counts
    and complements by its exact zero-epoch analytic probability ``P_h(stratum)``,
    and retains zero-crew ``+inf`` bootstrap draws via ordered extended-real
    quantiles (``dropped_inf_bootstrap_draws == 0``).
    """
    arrays_by_hull, strict_by_hull, crew_only_by_hull = _group_renewal_rows(
        rows, analytic_probs_by_hull, active_strata,
    )
    per_hull: dict[str, Any] = {}
    complete_hulls: list[str] = []
    pooled_quad = np.zeros(4, dtype=float)

    for hull in sorted(analytic_probs_by_hull):
        stratum_arrays = arrays_by_hull.get(hull, {})
        quad, post_weights = _weighted_hull_quad(
            stratum_arrays, analytic_probs_by_hull[hull], active_strata,
        )
        counts = {s: len(stratum_arrays.get(s, ())) for s in active_strata}
        if quad is None:
            per_hull[hull] = {
                "status": "incomplete_strata",
                "replicate_counts": counts,
                "strict_posted_rows": strict_by_hull[hull],
                "crew_only_posted_rows_excluded": crew_only_by_hull[hull],
                "crew_only_posted_rows_in_renewal_a5": 0,
                "posterior_posted_weights": post_weights,
                "a5_posted": None,
                "bootstrap_ci_95": None,
                "dropped_inf_bootstrap_draws": 0,
            }
            continue
        complete_hulls.append(hull)
        pooled_quad += quad
        hull_boot = _stratified_bootstrap_a5_summary(
            [hull],
            arrays_by_hull,
            analytic_probs_by_hull,
            active_strata,
            n_bootstrap=n_bootstrap,
            bootstrap_seed=bootstrap_seed,
        )
        per_hull[hull] = {
            "status": "complete",
            "replicate_counts": counts,
            "strict_posted_rows": strict_by_hull[hull],
            "crew_only_posted_rows_excluded": crew_only_by_hull[hull],
            "crew_only_posted_rows_in_renewal_a5": 0,
            "posterior_posted_weights": post_weights,
            **_ratio_from_quad(quad),
            **hull_boot,
        }

    pooled_ratios = _ratio_from_quad(pooled_quad) if complete_hulls else {
        "posted_pax_ar": None,
        "posted_crew_ar": None,
        "a5_posted": None,
    }
    pooled_boot = _stratified_bootstrap_a5_summary(
        complete_hulls,
        arrays_by_hull,
        analytic_probs_by_hull,
        active_strata,
        n_bootstrap=n_bootstrap,
        bootstrap_seed=bootstrap_seed,
    )
    all_complete = len(complete_hulls) == len(analytic_probs_by_hull) and bool(complete_hulls)
    return {
        "estimand": "importance_weighted_complement_pooled_a5_posted",
        "weighting": "per_hull_exact_analytic_boarding_stratum_probabilities",
        "posting_rule": "strict_passenger_vsp_ge_3pct",
        "active_strata": list(active_strata),
        "complete_hulls": complete_hulls,
        "all_hulls_complete": all_complete,
        "strict_posted_rows": sum(strict_by_hull.values()),
        "crew_only_posted_rows_excluded": sum(crew_only_by_hull.values()),
        "crew_only_posted_rows_in_renewal_a5": 0,
        **pooled_ratios,
        **pooled_boot,
        "n_bootstrap": int(n_bootstrap),
        "per_hull": per_hull,
    }


def sanitize_json_value(obj: Any) -> Any:
    """Convert non-finite floats (+inf, -inf, NaN) to JSON-safe tokens."""
    if isinstance(obj, float):
        if math.isinf(obj):
            return "+inf" if obj > 0.0 else "-inf"
        if math.isnan(obj):
            return None
        return obj
    if isinstance(obj, Mapping):
        return {str(k): sanitize_json_value(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [sanitize_json_value(v) for v in obj]
    return obj


def median_finite(values: Sequence[float | None]) -> float | None:
    clean = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    return statistics.median(clean) if clean else None

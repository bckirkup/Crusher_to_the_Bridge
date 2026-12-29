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


def _safe_ratio(num: int, den: int) -> float | None:
    if den <= 0:
        return None
    return float(num) / float(den)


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
    counts = {
        "total_symptomatic": 0,
        "age_eligible_total": 0,
        "age_ineligible_total": 0,
        "age_unknown_total": 0,
        "reported_total": 0,
        "reported_age_eligible": 0,
        "reported_age_ineligible": 0,
        "reported_by_caregiver": 0,
        "uncensored_total": 0,
        "uncensored_reported": 0,
        "uncensored_age_eligible": 0,
        "uncensored_age_eligible_reported": 0,
        "right_censored_total": 0,
        "right_censored_reported": 0,
    }
    for case in cases:
        counts["total_symptomatic"] += 1
        reported = _case_reported_onboard(case)
        elig = case.get("episode_age_eligible")
        uncensored = _case_is_uncensored(case, voyage_days)
        if reported:
            counts["reported_total"] += 1
            if bool(case.get("reported_by_caregiver")):
                counts["reported_by_caregiver"] += 1
        if elig is True:
            counts["age_eligible_total"] += 1
            if reported:
                counts["reported_age_eligible"] += 1
        elif elig is False:
            counts["age_ineligible_total"] += 1
            if reported:
                counts["reported_age_ineligible"] += 1
        else:
            counts["age_unknown_total"] += 1
        if uncensored:
            counts["uncensored_total"] += 1
            if reported:
                counts["uncensored_reported"] += 1
            if elig is True:
                counts["uncensored_age_eligible"] += 1
                if reported:
                    counts["uncensored_age_eligible_reported"] += 1
        else:
            counts["right_censored_total"] += 1
            if reported:
                counts["right_censored_reported"] += 1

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
    censoring_delta = (
        (a3_2_onboard - a3_1_all)
        if (a3_2_onboard is not None and a3_1_all is not None)
        else None
    )
    age_elig_delta = (
        (a3_1_all - a3_1_age)
        if (a3_1_all is not None and a3_1_age is not None)
        else None
    )
    return {
        "voyage_days": round(float(voyage_days), 6),
        "a3_1_pre_censoring_age_reportable": a3_1_age,
        "a3_1_uncensored_all_symptomatic": a3_1_all,
        "a3_2_onboard_right_censored": a3_2_onboard,
        "a3_2_onboard_age_reportable": a3_2_age,
        "censoring_delta": censoring_delta,
        "age_eligibility_delta": age_elig_delta,
        "counts": counts,
    }


def aggregate_dual_a3_across_cells(
    estimands: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Pool dual A3-1 / A3-2 numerators and denominators across cells with 95% Wilson CIs."""
    keys = (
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
    totals = {k: 0 for k in keys}
    for est in estimands:
        counts = est.get("counts") if isinstance(est, Mapping) else None
        if not isinstance(counts, Mapping):
            continue
        for k in keys:
            totals[k] += int(counts.get(k, 0) or 0)

    def _pooled_block(num_key: str, den_key: str) -> dict[str, Any]:
        num = totals[num_key]
        den = totals[den_key]
        return {
            "numerator": num,
            "denominator": den,
            "pooled": _safe_ratio(num, den),
            "wilson_ci_95": wilson_ci_95(min(num, den), den),
        }

    return {
        "cells": len(estimands),
        "a3_1_pre_censoring_age_reportable": _pooled_block(
            "uncensored_age_eligible_reported",
            "uncensored_age_eligible",
        ),
        "a3_1_uncensored_all_symptomatic": _pooled_block(
            "uncensored_reported",
            "uncensored_total",
        ),
        "a3_2_onboard_right_censored": _pooled_block(
            "reported_total",
            "total_symptomatic",
        ),
        "a3_2_onboard_age_reportable": _pooled_block(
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
        d36 = int(entry.get("day3_6", 0) or 0)
        tot = int(entry.get("total", 0) or 0)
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

    primary_food_onsets = 0
    day0_2_food_onsets = 0
    secondary_nonfood_onsets = 0
    day3_6_secondary_onsets = 0
    for case in cases:
        route = str(case.get("dominant_route", "") or "").strip()
        onset_day = _parse_float(case.get("onset_day"))
        if route in ("food", "common_source_food"):
            primary_food_onsets += 1
            if onset_day is not None and 0.0 <= onset_day < 3.0:
                day0_2_food_onsets += 1
        elif route:
            secondary_nonfood_onsets += 1
            if onset_day is not None and 3.0 <= onset_day < 7.0:
                day3_6_secondary_onsets += 1

    day0_2_food_share = _safe_ratio(day0_2_food_onsets, primary_food_onsets)
    sec_per_primary = _safe_ratio(secondary_nonfood_onsets, primary_food_onsets)
    day3_6_fomite_flush = int(sf.get("day3_6_fomite_flush_events", 0) or 0)
    by_hub = sf.get("by_spatial_hub") if isinstance(sf.get("by_spatial_hub"), Mapping) else {}
    ranked_hubs = _rank_hub_breakdown(by_hub, day3_6_fomite_flush)

    lots_by_line = (
        lots_minted_by_item_line
        if isinstance(lots_minted_by_item_line, Mapping)
        else cs.get("lots_minted_by_item_line")
    )
    return {
        "lots_minted": int(cs.get("lots_minted", 0) or 0),
        "lots_minted_by_item_line": (
            {str(k): int(v) for k, v in lots_by_line.items()}
            if isinstance(lots_by_line, Mapping)
            else {}
        ),
        "servings_served": int(cs.get("servings_served", 0) or 0),
        "servings_served_provisioned_lot": int(
            cs.get("servings_served_provisioned_lot", 0) or 0,
        ),
        "servings_served_ill_handler": int(cs.get("servings_served_ill_handler", 0) or 0),
        "servings_served_ill_diner": int(cs.get("servings_served_ill_diner", 0) or 0),
        "objects_minted": int(cs.get("objects_minted", 0) or 0),
        "objects_provisioned_lot": int(cs.get("objects_provisioned_lot", 0) or 0),
        "exposures": int(cs.get("exposures", 0) or 0),
        "infections": int(cs.get("infections", 0) or 0),
        "primary_food_onsets": primary_food_onsets,
        "day0_2_food_onsets": day0_2_food_onsets,
        "day0_2_food_share": day0_2_food_share,
        "secondary_nonfood_onsets": secondary_nonfood_onsets,
        "day3_6_secondary_onsets": day3_6_secondary_onsets,
        "secondary_per_primary_ratio": sec_per_primary,
        "secondary_fomite_cascade": {
            "total_secondary_events": int(sf.get("total_secondary_events", 0) or 0),
            "day3_6_secondary_events": int(sf.get("day3_6_secondary_events", 0) or 0),
            "total_fomite_flush_events": int(sf.get("total_fomite_flush_events", 0) or 0),
            "day3_6_fomite_flush_events": day3_6_fomite_flush,
            "ranked_spatial_hubs": ranked_hubs,
            "by_cleaning_cadence": dict(sf.get("by_cleaning_cadence") or {}),
            "by_pathway": dict(sf.get("by_pathway") or {}),
        },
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
    max_hull_rate = max(per_hull_rates.values())
    totals = _food_route_totals(rows)
    denom = totals["total"]
    food_share = (totals["food"] / denom) if denom > 0.0 else 0.0
    sec_share = (totals["fomite_plus_flush"] / denom) if denom > 0.0 else 1.0
    hvac_zero = totals["hvac"] == 0.0
    def _food3_field(row: Mapping[str, Any], flat_key: str, diag_key: str) -> int:
        val = _parse_nonneg_int(row.get(flat_key))
        if val is not None:
            return val
        diag = row.get("diagnostics")
        if isinstance(diag, Mapping):
            f3 = diag.get("food3_telemetry")
            if isinstance(f3, Mapping):
                nested = _parse_nonneg_int(f3.get(diag_key))
                if nested is not None:
                    return nested
        return 0

    lots_total = sum(_food3_field(r, "food3_lots_minted", "lots_minted") for r in rows)
    servings_total = sum(_food3_field(r, "food3_servings_served", "servings_served") for r in rows)
    prim_onsets = sum(_food3_field(r, "food3_primary_food_onsets", "primary_food_onsets") for r in rows)
    d02_onsets = sum(_food3_field(r, "food3_day0_2_food_onsets", "day0_2_food_onsets") for r in rows)
    sec_onsets = sum(
        _food3_field(r, "food3_secondary_nonfood_onsets", "secondary_nonfood_onsets")
        for r in rows
    )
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
        "food3_summary": {
            "lots_minted_total": lots_total,
            "servings_served_total": servings_total,
            "primary_food_onsets_total": prim_onsets,
            "day0_2_food_onsets_total": d02_onsets,
            "day0_2_food_share": _safe_ratio(d02_onsets, prim_onsets),
            "secondary_nonfood_onsets_total": sec_onsets,
            "secondary_per_primary_ratio": _safe_ratio(sec_onsets, prim_onsets),
        },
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


def _classify_food_conditioning(
    row: Mapping[str, Any],
    *,
    legacy_food_parity_conditioned: bool | None = None,
) -> str | None:
    cohort = str(row.get("cohort_type", "")).strip()
    if cohort == "food_only_unconditional":
        return "unconditional"
    if cohort == "food_only_receipt_conditioned":
        flag = _parse_optional_bool(row.get("food_receipt_conditioned"))
        return "unconditional" if flag is False else "receipt_conditioned_0xF00D"
    if cohort == "food_only_parity":
        flag = _parse_optional_bool(row.get("food_receipt_conditioned"))
        if flag is not None:
            return "receipt_conditioned_0xF00D" if flag else "unconditional"
        if legacy_food_parity_conditioned is True:
            return "receipt_conditioned_0xF00D"
        if legacy_food_parity_conditioned is False:
            return "unconditional"
        return "unspecified"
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
    for flat_key, diag_key in (
        ("food3_lots_minted", "lots_minted"),
        ("food3_servings_served", "servings_served"),
        ("food3_primary_food_onsets", "primary_food_onsets"),
        ("food3_day0_2_food_onsets", "day0_2_food_onsets"),
        ("food3_secondary_nonfood_onsets", "secondary_nonfood_onsets"),
    ):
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
            conditioned_rows, "receipt_conditioned_0xF00D",
        ),
    }
    if unspecified_rows:
        out["unspecified"] = _evaluate_food_stratum(unspecified_rows, "unspecified")
    return out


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
    cluster_sums = np.asarray(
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
        "n_clusters": n_clusters,
        "point_estimate": point,
        "ci_95": ci,
        "bootstrap_inf_fraction": (inf_count / len(boot_vals)) if boot_vals else None,
        "bootstrap_resamples": int(n_bootstrap),
        "bootstrap_seed": int(seed),
        "band": [A5_BAND_LOW, A5_BAND_HIGH],
        "in_band": bool(in_band),
    }


def summarize_secondary_fomite_hubs_across_cells(
    fomite_telemetries: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Aggregate ADV-134 Days 3-6 secondary fomite spatial hubs and cleaning cadences."""
    total_sec = 0
    day3_6_sec = 0
    total_ff = 0
    day3_6_ff = 0
    hubs: dict[str, dict[str, Any]] = {}
    cadences: dict[str, dict[str, int]] = {}
    pathways: dict[str, dict[str, int]] = {}
    for tel in fomite_telemetries:
        if not isinstance(tel, Mapping):
            continue
        total_sec += int(tel.get("total_secondary_events", 0) or 0)
        day3_6_sec += int(tel.get("day3_6_secondary_events", 0) or 0)
        total_ff += int(tel.get("total_fomite_flush_events", 0) or 0)
        day3_6_ff += int(tel.get("day3_6_fomite_flush_events", 0) or 0)
        for hub, entry in (tel.get("by_spatial_hub") or {}).items():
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
            acc["total"] += int(entry.get("total", 0) or 0)
            acc["day3_6"] += int(entry.get("day3_6", 0) or 0)
        for cad, entry in (tel.get("by_cleaning_cadence") or {}).items():
            if not isinstance(entry, Mapping):
                continue
            acc = cadences.setdefault(str(cad), {"total": 0, "day3_6": 0})
            acc["total"] += int(entry.get("total", 0) or 0)
            acc["day3_6"] += int(entry.get("day3_6", 0) or 0)
        for pw, entry in (tel.get("by_pathway") or {}).items():
            if not isinstance(entry, Mapping):
                continue
            acc = pathways.setdefault(str(pw), {"total": 0, "day3_6": 0})
            acc["total"] += int(entry.get("total", 0) or 0)
            acc["day3_6"] += int(entry.get("day3_6", 0) or 0)
    return {
        "cells": len(fomite_telemetries),
        "total_secondary_events": total_sec,
        "day3_6_secondary_events": day3_6_sec,
        "total_fomite_flush_events": total_ff,
        "day3_6_fomite_flush_events": day3_6_ff,
        "ranked_spatial_hubs": _rank_hub_breakdown(hubs, day3_6_ff),
        "by_cleaning_cadence": cadences,
        "by_pathway": pathways,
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

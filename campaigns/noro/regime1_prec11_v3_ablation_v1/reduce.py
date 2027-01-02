#!/usr/bin/env python3
"""Deterministic mechanistic reducer for the 24-cell Stage 2a ablation campaign."""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path
from typing import Any

_CAMPAIGN_DIR = Path(__file__).resolve().parent
if str(_CAMPAIGN_DIR) not in sys.path:
    sys.path.insert(0, str(_CAMPAIGN_DIR))

from _ablation_runtime import (  # noqa: E402
    REPO_ROOT,
    load_local_design,
    load_local_validate,
)

from engines.mechanistic_telemetry import (  # noqa: E402
    CANONICAL_SURFACE_COMPARTMENTS,
    ZONE_GROUP_HUBS,
)
from picard_framework.analysis.norovirus_a3_food import (  # noqa: E402
    evaluate_option_a_food_contract,
    is_strict_vsp_passenger_posted,
    row_has_non_operating_ablation,
    sanitize_json_value,
)
from simulation_utils.paths import prepare_output_directory, resolve_child_path  # noqa: E402

_design = load_local_design()
_validate = load_local_validate()

SUMMARY_JSON_NAME = "noro_regime1_prec11_v3_ablation_v1_summary.json"
SUMMARY_CSV_NAME = "noro_regime1_prec11_v3_ablation_v1_summary.csv"
REPORT_MD_NAME = "noro_regime1_prec11_v3_ablation_v1_report.md"
_CANONICAL_ZONE_GROUPS: tuple[str, ...] = tuple(ZONE_GROUP_HUBS.keys()) + ("other",)
_OUTBREAK_DISINFECTION_REGIMES: tuple[str, ...] = (
    "cleaning_disabled",
    "routine_only",
    "outbreak_active",
)
_ROUTE_COUNT_KEYS: tuple[str, ...] = (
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


def _bucket_int(container: dict[str, Any], key: str, field: str = "total") -> int:
    val = container.get(key)
    if isinstance(val, dict):
        return int(val.get(field, 0))
    return int(val or 0)


def _bucket_float(container: dict[str, Any], key: str, field: str = "total") -> float:
    val = container.get(key)
    if isinstance(val, dict):
        return float(val.get(field, 0.0))
    return float(val or 0.0)


def _safe_div(num: float, den: float) -> float | None:
    if not math.isfinite(num) or not math.isfinite(den) or den <= 0.0:
        return None
    return float(num) / float(den)


def compute_a5_row(row: dict[str, Any]) -> float | None:
    """Compute A5 = pax_reported_ar / crew_reported_ar preserving +inf (ADV-144)."""
    explicit = row.get("a5_posted")
    if explicit is not None:
        try:
            explicit_val = float(explicit)
        except (TypeError, ValueError):
            explicit_val = math.nan
        if math.isinf(explicit_val) and explicit_val > 0.0:
            return math.inf
        if math.isfinite(explicit_val) and explicit_val > 0.0:
            return explicit_val
    try:
        pax_ar = float(row.get("pax_reported_ar", 0.0))
        crew_ar = float(row.get("crew_reported_ar", 0.0))
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(pax_ar) and math.isfinite(crew_ar)):
        return None
    if pax_ar <= 0.0:
        return None
    if crew_ar <= 0.0:
        return math.inf
    return pax_ar / crew_ar


def _fmt_float(val: float | int | str | None, digits: int = 4) -> str:
    if val is None:
        return "NA"
    if isinstance(val, str):
        token = val.strip().lower()
        if token in {"+inf", "inf", "+infinity", "infinity"}:
            return "+inf"
        if token in {"-inf", "-infinity"}:
            return "-inf"
        if token in {"", "na", "nan", "+nan", "-nan"}:
            return "NA"
        try:
            num = float(token)
        except ValueError:
            return "NA"
    else:
        num = float(val)
    if math.isinf(num):
        return "+inf" if num > 0.0 else "-inf"
    if not math.isfinite(num):
        return "NA"
    return f"{num:.{digits}f}"


def _surface_compartment_state_summary(sf: dict[str, Any]) -> dict[str, Any]:
    """Return exact dominant-compartment counts and shares by disinfection regime."""
    by_state = dict(sf.get("by_surface_compartment_and_outbreak_state") or {})
    out: dict[str, Any] = {}
    for regime in _OUTBREAK_DISINFECTION_REGIMES:
        counts = {
            comp: _bucket_int(by_state, f"{regime}|{comp}")
            for comp in CANONICAL_SURFACE_COMPARTMENTS
        }
        total = sum(counts.values())
        out[regime] = {
            "counts": counts,
            "total": total,
            "shares": {
                comp: _safe_div(float(count), float(total))
                for comp, count in counts.items()
            },
        }
    return out


def _route_count_summary(row: dict[str, Any]) -> dict[str, Any]:
    counts = {key: int(row.get(key, 0) or 0) for key in _ROUTE_COUNT_KEYS}
    fomite_flush = counts["route_count_fomite"] + counts["route_count_flush_aerosol"]
    total = sum(counts.values())
    return {
        "counts": counts,
        "fomite_plus_flush": fomite_flush,
        "total": total,
        "fomite_flush_share": _safe_div(float(fomite_flush), float(total)),
    }


def _extract_cell_summary(payload: dict[str, Any]) -> dict[str, Any]:
    row = dict(payload.get("row") or {})
    meta = dict(payload.get("cell") or {})
    diag = dict(payload.get("diagnostics") or {})
    sf = dict(diag.get("secondary_fomite_cascade_telemetry") or {})
    occ = dict(diag.get("zone_occupancy_person_time_telemetry") or {})
    sv = dict(occ.get("sanitary_visits") or {})
    by_comp = dict(sf.get("by_surface_compartment") or {})
    by_comp_dw = dict(sf.get("by_surface_compartment_dose_weighted") or {})
    by_rp = dict(sf.get("by_role_pair") or {})
    fomite_total = int(sf.get("total_fomite_flush_events", 0))
    boarding_entry = ((diag.get("initiation_manifest") or {}).get("boarding") or {}).get(
        _design.PATHOGEN_ID, {},
    )
    cw = dict(boarding_entry.get("count_stream_witness") or {})
    rec = dict(boarding_entry.get("cleared_reconciliation") or {})
    refuge_dom = _bucket_int(by_comp, "uncleaned_refuge")
    refuge_dw = _bucket_float(by_comp_dw, "uncleaned_refuge")
    route = _route_count_summary(row)
    compartment_states = _surface_compartment_state_summary(sf)
    return {
        "matrix_index": int(payload["matrix_index"]),
        "run_id": str(row.get("run_id") or ""),
        "leg": str(meta.get("leg") or ""),
        "pair_id": str(meta.get("pair_id") or ""),
        "treatment_id": str(meta.get("treatment_id") or ""),
        "arm_id": str(meta.get("arm_id") or ""),
        "stratum": str(meta.get("stratum") or ""),
        "hull_label": str(meta.get("hull_label") or ""),
        "seed": int(meta.get("seed", 0)),
        "operating_gate_eligible": not row_has_non_operating_ablation(row),
        "vsp_posted": bool(row.get("vsp_posted", False)),
        "strict_vsp_passenger_posted": bool(is_strict_vsp_passenger_posted(row)),
        "food_receipt_conditioned": bool(row.get("food_receipt_conditioned", False)),
        "pax_reported_ar": float(row.get("pax_reported_ar", 0.0)),
        "crew_reported_ar": float(row.get("crew_reported_ar", 0.0)),
        "a5_ratio": compute_a5_row(row),
        "ever_infected": int(row.get("ever_infected", 0)),
        "reported_pax": int(row.get("reported_pax", 0)),
        "reported_crew": int(row.get("reported_crew", 0)),
        "n_pax": int(row.get("n_pax", 0)),
        "n_crew": int(row.get("n_crew", 0)),
        "route_counts": route["counts"],
        "route_count_fomite_plus_flush": int(route["fomite_plus_flush"]),
        "route_count_total": int(route["total"]),
        "fomite_flush_route_share": route["fomite_flush_share"],
        "primary_food_onsets": int(row.get("food3_primary_food_onsets", 0)),
        "secondary_nonfood_onsets": int(row.get("food3_secondary_nonfood_onsets", 0)),
        "total_secondary_events": int(sf.get("total_secondary_events", 0)),
        "fomite_flush_events": fomite_total,
        "day3_6_fomite_flush_events": int(sf.get("day3_6_fomite_flush_events", 0)),
        "surface_compartments": {c: _bucket_int(by_comp, c) for c in CANONICAL_SURFACE_COMPARTMENTS},
        "surface_compartments_dose_weighted": {
            c: _bucket_float(by_comp_dw, c) for c in CANONICAL_SURFACE_COMPARTMENTS
        },
        "surface_compartments_by_outbreak_state": compartment_states,
        "refuge_share_dominant": _safe_div(float(refuge_dom), float(fomite_total)),
        "refuge_share_dose_weighted": _safe_div(float(refuge_dw), float(fomite_total)),
        "role_pairs": {
            "passenger->passenger": _bucket_int(by_rp, "passenger->passenger"),
            "passenger->crew": _bucket_int(by_rp, "passenger->crew"),
            "crew->passenger": _bucket_int(by_rp, "crew->passenger"),
            "crew->crew": _bucket_int(by_rp, "crew->crew"),
            "unattributed->passenger": _bucket_int(by_rp, "unattributed->passenger"),
            "unattributed->crew": _bucket_int(by_rp, "unattributed->crew"),
        },
        "secondary_by_day": dict(sf.get("by_day") or {}),
        "boarding_drawn_pax": int(cw.get("sym_pax", 0)) + int(cw.get("asym_pax", 0)),
        "boarding_drawn_crew": int(cw.get("sym_crew", 0)) + int(cw.get("asym_crew", 0)),
        "boarding_admitted_infectious_total": int(rec.get("admitted_infectious_total", 0)),
        "zone_occupancy_by_group": dict(occ.get("by_zone_group") or {}),
        "sanitary_visits_by_role": dict(sv.get("by_role_visits") or {}),
        "sanitary_person_hours_by_role": dict(sv.get("by_role_person_hours") or {}),
        "onboard_person_hours": float(occ.get("onboard_person_hours", 0.0)),
        "off_floor_person_hours": float(occ.get("off_floor_person_hours", 0.0)),
        "total_agent_person_hours": float(occ.get("total_agent_person_hours", 0.0)),
    }


def _build_food_paired_table(summaries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_pair: dict[str, dict[str, dict[str, Any]]] = {}
    for item in summaries:
        if item["leg"] == "food_mechanistic_ablation":
            by_pair.setdefault(item["pair_id"], {})[item["treatment_id"]] = item
    paired: list[dict[str, Any]] = []
    for anchor in _design.FOOD_ANCHORS:
        pid = str(anchor["pair_id"])
        group = by_pair.get(pid, {})
        base = group.get("baseline_full_cascade")
        prim = group.get("ablation_primary_only")
        unit = group.get("ablation_unity_disinfection_zero_refuge")
        if base is None and prim is None and unit is None:
            continue
        paired.append(
            {
                "pair_id": pid,
                "stratum": str(anchor["stratum"]),
                "hull_label": str(anchor["hull_label"]),
                "seed": int(anchor["seed"]),
                "baseline_full_cascade": base,
                "ablation_primary_only": prim,
                "ablation_unity_disinfection_zero_refuge": unit,
                "deltas": {
                    "primary_only_minus_baseline_pax_ar": (
                        prim["pax_reported_ar"] - base["pax_reported_ar"]
                        if (prim and base) else None
                    ),
                    "unity_minus_baseline_pax_ar": (
                        unit["pax_reported_ar"] - base["pax_reported_ar"]
                        if (unit and base) else None
                    ),
                    "unity_minus_baseline_fomite_events": (
                        unit["fomite_flush_events"] - base["fomite_flush_events"]
                        if (unit and base) else None
                    ),
                    "primary_only_posting_dropped": (
                        bool(base["vsp_posted"]) and not bool(prim["vsp_posted"])
                        if (prim and base) else None
                    ),
                    "unity_posting_dropped": (
                        bool(base["vsp_posted"]) and not bool(unit["vsp_posted"])
                        if (unit and base) else None
                    ),
                },
            }
        )
    return paired


def _build_renewal_paired_table(summaries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_pair: dict[str, dict[str, dict[str, Any]]] = {}
    for item in summaries:
        if item["leg"] == "renewal_founder_ablation":
            by_pair.setdefault(item["pair_id"], {})[item["treatment_id"]] = item
    paired: list[dict[str, Any]] = []
    for anchor in _design.RENEWAL_ANCHORS:
        pid = str(anchor["pair_id"])
        group = by_pair.get(pid, {})
        inc = group.get("renewal_crew_inclusive")
        pax = group.get("renewal_pax_only")
        if inc is None and pax is None:
            continue
        paired.append(
            {
                "pair_id": pid,
                "hull_label": str(anchor["hull_label"]),
                "seed": int(anchor["seed"]),
                "renewal_crew_inclusive": inc,
                "renewal_pax_only": pax,
                "deltas": {
                    "pax_only_minus_crew_inc_crew_ar": (
                        pax["crew_reported_ar"] - inc["crew_reported_ar"]
                        if (pax and inc) else None
                    ),
                    "pax_only_minus_crew_inc_pax_ar": (
                        pax["pax_reported_ar"] - inc["pax_reported_ar"]
                        if (pax and inc) else None
                    ),
                    "pax_only_minus_crew_inc_pax_to_crew": (
                        pax["role_pairs"]["passenger->crew"] - inc["role_pairs"]["passenger->crew"]
                        if (pax and inc) else None
                    ),
                    "pax_only_minus_crew_inc_crew_to_crew": (
                        pax["role_pairs"]["crew->crew"] - inc["role_pairs"]["crew->crew"]
                        if (pax and inc) else None
                    ),
                },
            }
        )
    return paired


def _delta_or_none(treatment: float | int | None, baseline: float | int | None) -> float | None:
    if treatment is None or baseline is None:
        return None
    return float(treatment) - float(baseline)


def _ratio_preserving_zero_denominator(num: float, den: float) -> float | None:
    if den > 0.0:
        return float(num) / float(den)
    if num > 0.0:
        return math.inf
    return None


def _matched_pair_ids(items: list[dict[str, Any]], treatment_ids: tuple[str, ...]) -> set[str]:
    pair_sets: list[set[str]] = []
    for treatment_id in treatment_ids:
        ids = {str(item["pair_id"]) for item in items if item["treatment_id"] == treatment_id}
        if not ids:
            return set()
        pair_sets.append(ids)
    return set.intersection(*pair_sets)


def _summarize_food_treatment_group(
    items: list[dict[str, Any]],
    *,
    hull_label: str,
    treatment_id: str,
) -> dict[str, Any]:
    route_counts = {key: sum(int(item["route_counts"].get(key, 0)) for item in items) for key in _ROUTE_COUNT_KEYS}
    fomite_flush = sum(int(item["route_count_fomite_plus_flush"]) for item in items)
    route_total = sum(int(item["route_count_total"]) for item in items)
    outbreak_counts = {
        comp: sum(
            int(item["surface_compartments_by_outbreak_state"]["outbreak_active"]["counts"].get(comp, 0))
            for item in items
        )
        for comp in CANONICAL_SURFACE_COMPARTMENTS
    }
    outbreak_total = sum(outbreak_counts.values())
    dose_weighted = {
        comp: sum(
            float(item["surface_compartments_dose_weighted"].get(comp, 0.0))
            for item in items
        )
        for comp in CANONICAL_SURFACE_COMPARTMENTS
    }
    dose_weighted_total = sum(dose_weighted.values())
    strict_posted = sum(1 for item in items if item["strict_vsp_passenger_posted"])
    positive_receipt_rows = sum(1 for item in items if item["food_receipt_conditioned"])
    return {
        "scope": hull_label,
        "treatment_id": treatment_id,
        "n_cells": len(items),
        "positive_receipt_rows": positive_receipt_rows,
        "strict_passenger_posted_rows": strict_posted,
        "conditional_posting_rate": _safe_div(float(strict_posted), float(positive_receipt_rows)),
        "route_counts": route_counts,
        "route_count_fomite_plus_flush": fomite_flush,
        "route_count_total": route_total,
        "secondary_fomite_flush_share": _safe_div(float(fomite_flush), float(route_total)),
        "outbreak_active_fomite_events": outbreak_total,
        "outbreak_active_compartment_counts": outbreak_counts,
        "outbreak_active_compartment_shares": {
            comp: _safe_div(float(count), float(outbreak_total))
            for comp, count in outbreak_counts.items()
        },
        "surface_compartment_dose_weighted_totals": dose_weighted,
        "surface_compartment_dose_weighted_shares": {
            comp: _safe_div(float(value), float(dose_weighted_total))
            for comp, value in dose_weighted.items()
        },
    }


def _aggregate_food_treatments(summaries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    food = [item for item in summaries if item["leg"] == "food_mechanistic_ablation"]
    treatments = (
        "baseline_full_cascade",
        "ablation_primary_only",
        "ablation_unity_disinfection_zero_refuge",
    )
    hulls = sorted({item["hull_label"] for item in food})
    rows: list[dict[str, Any]] = []
    for treatment in treatments:
        for hull in [*hulls, "fleet"]:
            items = [
                item for item in food
                if item["treatment_id"] == treatment and (hull == "fleet" or item["hull_label"] == hull)
            ]
            if items:
                rows.append(_summarize_food_treatment_group(items, hull_label=hull, treatment_id=treatment))
    return rows


def _build_food_effect_summary(summaries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    food = [item for item in summaries if item["leg"] == "food_mechanistic_ablation"]
    treatments = (
        "baseline_full_cascade",
        "ablation_primary_only",
        "ablation_unity_disinfection_zero_refuge",
    )
    rows: list[dict[str, Any]] = []
    for scope in sorted({item["hull_label"] for item in food} | {"fleet"}):
        scoped = [
            item for item in food
            if scope == "fleet" or item["hull_label"] == scope
        ]
        matched_pair_ids = _matched_pair_ids(scoped, treatments)
        if not matched_pair_ids:
            continue
        matched = [item for item in scoped if item["pair_id"] in matched_pair_ids]
        by_treatment = {
            treatment: _summarize_food_treatment_group(
                [item for item in matched if item["treatment_id"] == treatment],
                hull_label=scope,
                treatment_id=treatment,
            )
            for treatment in treatments
        }
        base = by_treatment["baseline_full_cascade"]
        primary = by_treatment["ablation_primary_only"]
        unity = by_treatment["ablation_unity_disinfection_zero_refuge"]
        rows.append(
            {
                "scope": scope,
                "n_matched_pairs": len(matched_pair_ids),
                "matched_pair_ids": sorted(matched_pair_ids),
                "baseline": base,
                "ablation_primary_only": primary,
                "ablation_unity_disinfection_zero_refuge": unity,
                "primary_only_minus_baseline": {
                    "conditional_posting_rate": _delta_or_none(
                        primary["conditional_posting_rate"], base["conditional_posting_rate"],
                    ),
                    "secondary_fomite_flush_share": _delta_or_none(
                        primary["secondary_fomite_flush_share"], base["secondary_fomite_flush_share"],
                    ),
                    "fomite_plus_flush_events": _delta_or_none(
                        primary["route_count_fomite_plus_flush"], base["route_count_fomite_plus_flush"],
                    ),
                },
                "unity_zero_refuge_minus_baseline": {
                    "conditional_posting_rate": _delta_or_none(
                        unity["conditional_posting_rate"], base["conditional_posting_rate"],
                    ),
                    "secondary_fomite_flush_share": _delta_or_none(
                        unity["secondary_fomite_flush_share"], base["secondary_fomite_flush_share"],
                    ),
                    "fomite_plus_flush_events": _delta_or_none(
                        unity["route_count_fomite_plus_flush"], base["route_count_fomite_plus_flush"],
                    ),
                    "fomite_plus_flush_relative_reduction": _safe_div(
                        float(base["route_count_fomite_plus_flush"] - unity["route_count_fomite_plus_flush"]),
                        float(base["route_count_fomite_plus_flush"]),
                    ),
                },
            }
        )
    return rows


def _summarize_renewal_treatment_group(
    items: list[dict[str, Any]],
    *,
    hull_label: str,
    treatment_id: str,
) -> dict[str, Any]:
    reported_pax = sum(int(item["reported_pax"]) for item in items)
    reported_crew = sum(int(item["reported_crew"]) for item in items)
    n_pax = sum(int(item["n_pax"]) for item in items)
    n_crew = sum(int(item["n_crew"]) for item in items)
    pax_ar = _safe_div(float(reported_pax), float(n_pax))
    crew_ar = _safe_div(float(reported_crew), float(n_crew))
    return {
        "hull_label": hull_label,
        "treatment_id": treatment_id,
        "n_cells": len(items),
        "reported_pax": reported_pax,
        "reported_crew": reported_crew,
        "n_pax": n_pax,
        "n_crew": n_crew,
        "pooled_pax_reported_ar": pax_ar,
        "pooled_crew_reported_ar": crew_ar,
        "pooled_a5_ratio": (
            _ratio_preserving_zero_denominator(float(pax_ar), float(crew_ar))
            if pax_ar is not None and crew_ar is not None
            else (math.inf if pax_ar and pax_ar > 0.0 else None)
        ),
        "role_pair_totals": {
            pair: sum(int(item["role_pairs"].get(pair, 0)) for item in items)
            for pair in (
                "passenger->passenger",
                "passenger->crew",
                "crew->passenger",
                "crew->crew",
                "unattributed->passenger",
                "unattributed->crew",
            )
        },
    }


def _aggregate_renewal_treatments(summaries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    renewal = [item for item in summaries if item["leg"] == "renewal_founder_ablation"]
    rows: list[dict[str, Any]] = []
    for hull in sorted({item["hull_label"] for item in renewal}):
        for treatment in ("renewal_crew_inclusive", "renewal_pax_only"):
            items = [
                item for item in renewal
                if item["hull_label"] == hull and item["treatment_id"] == treatment
            ]
            if items:
                rows.append(
                    _summarize_renewal_treatment_group(
                        items,
                        hull_label=hull,
                        treatment_id=treatment,
                    )
                )
    return rows


def _build_renewal_effect_summary(summaries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    renewal = [item for item in summaries if item["leg"] == "renewal_founder_ablation"]
    treatments = ("renewal_crew_inclusive", "renewal_pax_only")
    rows: list[dict[str, Any]] = []
    for hull in sorted({item["hull_label"] for item in renewal}):
        scoped = [item for item in renewal if item["hull_label"] == hull]
        matched_pair_ids = _matched_pair_ids(scoped, treatments)
        if not matched_pair_ids:
            continue
        matched = [item for item in scoped if item["pair_id"] in matched_pair_ids]
        by_treatment = {
            treatment: _summarize_renewal_treatment_group(
                [item for item in matched if item["treatment_id"] == treatment],
                hull_label=hull,
                treatment_id=treatment,
            )
            for treatment in treatments
        }
        inc = by_treatment["renewal_crew_inclusive"]
        pax = by_treatment["renewal_pax_only"]
        rows.append(
            {
                "hull_label": hull,
                "n_matched_pairs": len(matched_pair_ids),
                "matched_pair_ids": sorted(matched_pair_ids),
                "renewal_crew_inclusive": inc,
                "renewal_pax_only": pax,
                "pax_only_minus_crew_inclusive": {
                    "pooled_pax_reported_ar": _delta_or_none(
                        pax["pooled_pax_reported_ar"], inc["pooled_pax_reported_ar"],
                    ),
                    "pooled_crew_reported_ar": _delta_or_none(
                        pax["pooled_crew_reported_ar"], inc["pooled_crew_reported_ar"],
                    ),
                    "pooled_a5_ratio": _delta_or_none(pax["pooled_a5_ratio"], inc["pooled_a5_ratio"]),
                    "role_pair_totals": {
                        pair: int(pax["role_pair_totals"].get(pair, 0)) - int(inc["role_pair_totals"].get(pair, 0))
                        for pair in inc["role_pair_totals"]
                    },
                },
            }
        )
    return rows


def _aggregate_zone_occupancy(summaries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    buckets: dict[tuple[str, str, str], dict[str, dict[str, float]]] = {}
    counts: dict[tuple[str, str, str], int] = {}
    san_visits: dict[tuple[str, str, str], dict[str, float]] = {}
    for item in summaries:
        key = (item["leg"], item["hull_label"], item["treatment_id"])
        counts[key] = counts.get(key, 0) + 1
        zg_acc = buckets.setdefault(
            key,
            {zg: {"passenger": 0.0, "crew": 0.0} for zg in _CANONICAL_ZONE_GROUPS},
        )
        for zg in _CANONICAL_ZONE_GROUPS:
            src = dict(item["zone_occupancy_by_group"].get(zg) or {})
            zg_acc[zg]["passenger"] += float(src.get("passenger", 0.0))
            zg_acc[zg]["crew"] += float(src.get("crew", 0.0))
        sv_acc = san_visits.setdefault(key, {"passenger": 0.0, "crew": 0.0})
        sv_src = dict(item.get("sanitary_visits_by_role") or {})
        sv_acc["passenger"] += float(sv_src.get("passenger", 0.0))
        sv_acc["crew"] += float(sv_src.get("crew", 0.0))

    rows: list[dict[str, Any]] = []
    for (leg, hull, treatment), zg_acc in sorted(buckets.items()):
        n = float(counts[(leg, hull, treatment)])
        for zg in _CANONICAL_ZONE_GROUPS:
            pax_h = zg_acc[zg]["passenger"] / n
            crew_h = zg_acc[zg]["crew"] / n
            rows.append(
                {
                    "leg": leg,
                    "hull_label": hull,
                    "treatment_id": treatment,
                    "n_cells": int(counts[(leg, hull, treatment)]),
                    "zone_group": zg,
                    "mean_pax_person_hours": pax_h,
                    "mean_crew_person_hours": crew_h,
                    "crew_share_of_zone_group": _safe_div(crew_h, pax_h + crew_h),
                    "mean_pax_sanitary_visits": san_visits[(leg, hull, treatment)]["passenger"] / n,
                    "mean_crew_sanitary_visits": san_visits[(leg, hull, treatment)]["crew"] / n,
                }
            )
    return rows


def _render_food_pair_rows(report: dict[str, Any]) -> list[str]:
    lines = [
        "| Pair | Stratum | Hull | Seed | Treatment | Strict Pax Posted | Pax AR | Crew AR | Primary Onsets | Secondary Onsets | Fomite Events | Day 3-6 Fomite | Refuge Share (Dom.) | Refuge Share (Dose-Wt) |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    treatments = (
        "baseline_full_cascade",
        "ablation_primary_only",
        "ablation_unity_disinfection_zero_refuge",
    )
    for pair in report["food_mechanistic_pairs"]:
        for trt in treatments:
            item = pair.get(trt)
            if item is None:
                continue
            lines.append(
                f"| {pair['pair_id']} | {pair['stratum']} | {pair['hull_label']} | {pair['seed']} | "
                f"{trt} | {item['strict_vsp_passenger_posted']} | {_fmt_float(item['pax_reported_ar'])} | "
                f"{_fmt_float(item['crew_reported_ar'])} | {item['primary_food_onsets']} | "
                f"{item['secondary_nonfood_onsets']} | {item['fomite_flush_events']} | "
                f"{item['day3_6_fomite_flush_events']} | "
                f"{_fmt_float(item['refuge_share_dominant'])} | "
                f"{_fmt_float(item['refuge_share_dose_weighted'])} |"
            )
    return lines


def _render_food_treatment_summary(report: dict[str, Any]) -> list[str]:
    lines = [
        "",
        "### 1a. Aggregate Food Treatment Effects",
        "",
        "| Scope | Treatment | Cells | Positive Receipt Rows | Strict Posted | Conditional Posting | Route Events | Fomite+Flush Events | Fomite+Flush Route Share | Outbreak-Active Fomite Events |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for trow in report["food_treatment_summary"]:
        lines.append(
            f"| {trow['scope']} | {trow['treatment_id']} | {trow['n_cells']} | "
            f"{trow['positive_receipt_rows']} | {trow['strict_passenger_posted_rows']} | "
            f"{_fmt_float(trow['conditional_posting_rate'], 6)} | "
            f"{trow['route_count_total']} | {trow['route_count_fomite_plus_flush']} | "
            f"{_fmt_float(trow['secondary_fomite_flush_share'], 6)} | "
            f"{trow['outbreak_active_fomite_events']} |"
        )
    return lines


def _render_outbreak_compartment_shares(report: dict[str, Any]) -> list[str]:
    lines = [
        "",
        "### 1b. Exact Outbreak-Active Dominant Surface-Compartment Shares",
        "",
        "| Scope | Treatment | Compartment | Events | Share of Outbreak-Active Fomite Events |",
        "| --- | --- | --- | --- | --- |",
    ]
    for trow in report["food_treatment_summary"]:
        for comp in CANONICAL_SURFACE_COMPARTMENTS:
            lines.append(
                f"| {trow['scope']} | {trow['treatment_id']} | {comp} | "
                f"{trow['outbreak_active_compartment_counts'][comp]} | "
                f"{_fmt_float(trow['outbreak_active_compartment_shares'][comp], 8)} |"
            )
    return lines


def _render_dose_weighted_compartment_shares(report: dict[str, Any]) -> list[str]:
    lines = [
        "",
        "### 1c. All-Regime Fractional Dose-Weighted Surface-Compartment Shares",
        "",
        "| Scope | Treatment | Compartment | Dose-Weighted Total | Share of Fomite+Flush Events |",
        "| --- | --- | --- | --- | --- |",
    ]
    for trow in report["food_treatment_summary"]:
        for comp in CANONICAL_SURFACE_COMPARTMENTS:
            lines.append(
                f"| {trow['scope']} | {trow['treatment_id']} | {comp} | "
                f"{trow['surface_compartment_dose_weighted_totals'][comp]:.10f} | "
                f"{_fmt_float(trow['surface_compartment_dose_weighted_shares'][comp], 10)} |"
            )
    return lines


def _render_food_effect_summary(report: dict[str, Any]) -> list[str]:
    lines = [
        "",
        "### 1d. Unity-Coverage / Zero-Refuge Paired Effect",
        "",
        "| Scope | Metric | Baseline | Primary-Only − Baseline | Unity/Zero-Refuge − Baseline |",
        "| --- | --- | --- | --- | --- |",
    ]
    key_map = {
        "conditional_posting_rate": "conditional_posting_rate",
        "secondary_fomite_flush_share": "secondary_fomite_flush_share",
        "fomite_plus_flush_events": "route_count_fomite_plus_flush",
    }
    for effect in report["food_ablation_effect_summary"]:
        base = effect["baseline"]
        prim_delta = effect["primary_only_minus_baseline"]
        unity_delta = effect["unity_zero_refuge_minus_baseline"]
        for label, key in (
            ("conditional posting rate", "conditional_posting_rate"),
            ("fomite+flush route share", "secondary_fomite_flush_share"),
            ("fomite+flush events", "fomite_plus_flush_events"),
        ):
            lines.append(
                f"| {effect['scope']} | {label} | {_fmt_float(base[key_map[key]], 6)} | "
                f"{_fmt_float(prim_delta[key], 6)} | {_fmt_float(unity_delta[key], 6)} |"
            )
    return lines


def _render_renewal_pair_rows(report: dict[str, Any]) -> list[str]:
    lines = [
        "",
        "## 2. Renewal Leg: Founder Composition and Passenger-to-Crew Bridging",
        "",
        "| Pair | Hull | Seed | Treatment | Drawn Pax/Crew | Pax AR | Crew AR | A5 Ratio | Pax->Pax | Pax->Crew | Crew->Pax | Crew->Crew | Unattr->Crew |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for pair in report["renewal_founder_pairs"]:
        for trt in ("renewal_crew_inclusive", "renewal_pax_only"):
            item = pair.get(trt)
            if item is None:
                continue
            rp = item["role_pairs"]
            lines.append(
                f"| {pair['pair_id']} | {pair['hull_label']} | {pair['seed']} | {trt} | "
                f"{item['boarding_drawn_pax']}/{item['boarding_drawn_crew']} | "
                f"{_fmt_float(item['pax_reported_ar'])} | {_fmt_float(item['crew_reported_ar'])} | "
                f"{_fmt_float(item['a5_ratio'], 3)} | {rp['passenger->passenger']} | "
                f"{rp['passenger->crew']} | {rp['crew->passenger']} | {rp['crew->crew']} | "
                f"{rp['unattributed->crew']} |"
            )
    return lines


def _render_renewal_treatment_summary(report: dict[str, Any]) -> list[str]:
    lines = [
        "",
        "### 2a. Pooled Renewal Founder Effects by Hull",
        "",
        "| Hull | Treatment | Cells | Reported Pax/Crew | Pooled Pax AR | Pooled Crew AR | Pooled A5 | Pax->Pax | Pax->Crew | Crew->Pax | Crew->Crew |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for rrow in report["renewal_treatment_summary"]:
        rp = rrow["role_pair_totals"]
        lines.append(
            f"| {rrow['hull_label']} | {rrow['treatment_id']} | {rrow['n_cells']} | "
            f"{rrow['reported_pax']}/{rrow['reported_crew']} | "
            f"{_fmt_float(rrow['pooled_pax_reported_ar'], 6)} | {_fmt_float(rrow['pooled_crew_reported_ar'], 6)} | "
            f"{_fmt_float(rrow['pooled_a5_ratio'], 4)} | {rp['passenger->passenger']} | "
            f"{rp['passenger->crew']} | {rp['crew->passenger']} | {rp['crew->crew']} |"
        )
    return lines


def _render_renewal_effect_summary(report: dict[str, Any]) -> list[str]:
    lines = [
        "",
        "### 2b. Pax-Only Minus Crew-Inclusive Founder Contrasts",
        "",
        "| Hull | Δ Pooled Pax AR | Δ Pooled Crew AR | Δ Pooled A5 | Δ Pax->Pax | Δ Pax->Crew | Δ Crew->Pax | Δ Crew->Crew |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for effect in report["renewal_founder_effect_summary"]:
        delta = effect["pax_only_minus_crew_inclusive"]
        rp = delta["role_pair_totals"]
        lines.append(
            f"| {effect['hull_label']} | {_fmt_float(delta['pooled_pax_reported_ar'], 6)} | "
            f"{_fmt_float(delta['pooled_crew_reported_ar'], 6)} | {_fmt_float(delta['pooled_a5_ratio'], 4)} | "
            f"{rp['passenger->passenger']} | {rp['passenger->crew']} | {rp['crew->passenger']} | {rp['crew->crew']} |"
        )
    return lines


def _render_zone_occupancy(report: dict[str, Any]) -> list[str]:
    lines = [
        "",
        "## 3. Zone Occupancy Person-Time (Mean Person-Hours per Cell)",
        "",
        "| Leg | Hull | Treatment | N Cells | Zone Group | Pax Person-Hours | Crew Person-Hours | Crew Share |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for zrow in report["zone_occupancy_summary"]:
        lines.append(
            f"| {zrow['leg']} | {zrow['hull_label']} | {zrow['treatment_id']} | {zrow['n_cells']} | {zrow['zone_group']} | "
            f"{zrow['mean_pax_person_hours']:.1f} | {zrow['mean_crew_person_hours']:.1f} | "
            f"{_fmt_float(zrow['crew_share_of_zone_group'])} |"
        )
    return lines


def _render_markdown_report(report: dict[str, Any]) -> str:
    lines: list[str] = [
        "# Norovirus Stage 2a Mechanistic Ablation Readout",
        "",
        "> **Governance Notice:** Non-operating diagnostic ablation readout only. "
        "Ablated cells fail closed against `FOOD-1-OPTION-A` and Stage 2b gates; "
        "`stage2b_authorized = false`.",
        "",
        f"- Campaign: `{report['campaign']}`",
        f"- Observed cells: `{report['observed_cells']}` / `{report['expected_cells']}`",
        f"- Validation valid: `{report['validation']['valid']}`",
        f"- Operating-gate rejection verified on ablated food rows: "
        f"`{report['operating_gate_firewall']['ablated_food_rows_rejected_by_option_a']}`",
        "",
        "## 1. Food Leg: Primary vs. Cascade Posting and ADV-148 Refuge Attribution",
        "",
    ]
    lines.extend(_render_food_pair_rows(report))
    lines.extend(_render_food_treatment_summary(report))
    lines.extend(_render_outbreak_compartment_shares(report))
    lines.extend(_render_dose_weighted_compartment_shares(report))
    lines.extend(_render_food_effect_summary(report))
    lines.extend(_render_renewal_pair_rows(report))
    lines.extend(_render_renewal_treatment_summary(report))
    lines.extend(_render_renewal_effect_summary(report))
    lines.extend(_render_zone_occupancy(report))
    lines.append("")
    return "\n".join(lines)

def _write_flat_csv(out_path: Path, summaries: list[dict[str, Any]]) -> None:
    fieldnames = [
        "matrix_index",
        "run_id",
        "leg",
        "pair_id",
        "treatment_id",
        "arm_id",
        "stratum",
        "hull_label",
        "seed",
        "operating_gate_eligible",
        "vsp_posted",
        "strict_vsp_passenger_posted",
        "food_receipt_conditioned",
        "pax_reported_ar",
        "crew_reported_ar",
        "a5_ratio",
        "ever_infected",
        "reported_pax",
        "reported_crew",
        "primary_food_onsets",
        "secondary_nonfood_onsets",
        "total_secondary_events",
        "fomite_flush_events",
        "day3_6_fomite_flush_events",
        "route_count_total",
        "route_count_fomite_plus_flush",
        "fomite_flush_route_share",
        "outbreak_active_fomite_events",
        "outbreak_active_uncleaned_refuge_share",
        "outbreak_active_routine_cleanable_share",
        "outbreak_active_outbreak_extra_share",
        "outbreak_active_emesis_patch_share",
        "refuge_share_dominant",
        "refuge_share_dose_weighted",
        "pax_to_pax_events",
        "pax_to_crew_events",
        "crew_to_pax_events",
        "crew_to_crew_events",
        "unattributed_to_crew_events",
        "onboard_person_hours",
        "off_floor_person_hours",
        "total_agent_person_hours",
    ]
    with out_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        for item in summaries:
            rp = item["role_pairs"]
            outbreak = item["surface_compartments_by_outbreak_state"]["outbreak_active"]
            writer.writerow(
                {
                    "matrix_index": item["matrix_index"],
                    "run_id": item["run_id"],
                    "leg": item["leg"],
                    "pair_id": item["pair_id"],
                    "treatment_id": item["treatment_id"],
                    "arm_id": item["arm_id"],
                    "stratum": item["stratum"],
                    "hull_label": item["hull_label"],
                    "seed": item["seed"],
                    "operating_gate_eligible": item["operating_gate_eligible"],
                    "vsp_posted": item["vsp_posted"],
                    "strict_vsp_passenger_posted": item["strict_vsp_passenger_posted"],
                    "food_receipt_conditioned": item["food_receipt_conditioned"],
                    "pax_reported_ar": item["pax_reported_ar"],
                    "crew_reported_ar": item["crew_reported_ar"],
                    "a5_ratio": item["a5_ratio"],
                    "ever_infected": item["ever_infected"],
                    "reported_pax": item["reported_pax"],
                    "reported_crew": item["reported_crew"],
                    "primary_food_onsets": item["primary_food_onsets"],
                    "secondary_nonfood_onsets": item["secondary_nonfood_onsets"],
                    "total_secondary_events": item["total_secondary_events"],
                    "fomite_flush_events": item["fomite_flush_events"],
                    "day3_6_fomite_flush_events": item["day3_6_fomite_flush_events"],
                    "route_count_total": item["route_count_total"],
                    "route_count_fomite_plus_flush": item["route_count_fomite_plus_flush"],
                    "fomite_flush_route_share": item["fomite_flush_route_share"],
                    "outbreak_active_fomite_events": outbreak["total"],
                    "outbreak_active_uncleaned_refuge_share": outbreak["shares"]["uncleaned_refuge"],
                    "outbreak_active_routine_cleanable_share": outbreak["shares"]["routine_cleanable"],
                    "outbreak_active_outbreak_extra_share": outbreak["shares"]["outbreak_extra"],
                    "outbreak_active_emesis_patch_share": outbreak["shares"]["emesis_patch"],
                    "refuge_share_dominant": item["refuge_share_dominant"],
                    "refuge_share_dose_weighted": item["refuge_share_dose_weighted"],
                    "pax_to_pax_events": rp["passenger->passenger"],
                    "pax_to_crew_events": rp["passenger->crew"],
                    "crew_to_pax_events": rp["crew->passenger"],
                    "crew_to_crew_events": rp["crew->crew"],
                    "unattributed_to_crew_events": rp["unattributed->crew"],
                    "onboard_person_hours": item["onboard_person_hours"],
                    "off_floor_person_hours": item["off_floor_person_hours"],
                    "total_agent_person_hours": item["total_agent_person_hours"],
                }
            )


def _check_option_a_ablation_firewall(cells: dict[int, dict[str, Any]]) -> dict[str, Any]:
    ablated_food_rows = [
        dict(payload.get("row") or {})
        for payload in cells.values()
        if (payload.get("cell") or {}).get("leg") == "food_mechanistic_ablation"
        and row_has_non_operating_ablation(payload.get("row") or {})
    ]
    if not ablated_food_rows:
        return {
            "ablated_food_rows_checked": 0,
            "ablated_food_rows_rejected_by_option_a": True,
        }
    contract = evaluate_option_a_food_contract(
        ablated_food_rows,
        unconditional_posting_estimate=None,
    )
    return {
        "ablated_food_rows_checked": len(ablated_food_rows),
        "ablated_food_rows_rejected_by_option_a": (
            not bool(contract["pass"])
            and not bool(contract["checks"].get("no_non_operating_ablations", True))
        ),
    }


def reduce_cells(
    cells: dict[int, dict[str, Any]],
    *,
    expected_indexes: tuple[int, ...] | list[int] | None = None,
) -> dict[str, Any]:
    """Reduce validated cell payloads into mechanistic attribution tables."""
    validation = _validate.validate_cells(cells, expected_indexes=expected_indexes)
    summaries = [_extract_cell_summary(cells[idx]) for idx in sorted(cells)]
    food_treatments = _aggregate_food_treatments(summaries)
    renewal_treatments = _aggregate_renewal_treatments(summaries)
    return sanitize_json_value(
        {
            "campaign": _design.CAMPAIGN_ID,
            "campaign_class": _design.CAMPAIGN_CLASS,
            "scientific_payload_contract": _design.SCIENTIFIC_PAYLOAD_CONTRACT,
            "operating_gate_verdict": "not_applicable_diagnostic_ablation_only",
            "stage2b_authorized": False,
            "expected_cells": validation["expected_count"],
            "observed_cells": len(summaries),
            "validation": validation,
            "operating_gate_firewall": _check_option_a_ablation_firewall(cells),
            "food_mechanistic_pairs": _build_food_paired_table(summaries),
            "renewal_founder_pairs": _build_renewal_paired_table(summaries),
            "food_treatment_summary": food_treatments,
            "food_ablation_effect_summary": _build_food_effect_summary(summaries),
            "renewal_treatment_summary": renewal_treatments,
            "renewal_founder_effect_summary": _build_renewal_effect_summary(summaries),
            "zone_occupancy_summary": _aggregate_zone_occupancy(summaries),
            "cells": summaries,
        }
    )


def reduce_directory(
    input_dir: Path,
    out_dir: Path,
    *,
    expected_indexes: tuple[int, ...] | list[int] | None = None,
    allow_partial: bool = False,
) -> dict[str, Any]:
    """Load, validate, reduce, and write JSON, CSV, and Markdown attribution outputs."""
    cells = _validate.load_artifact_directory(input_dir)
    if not cells:
        raise ValueError(f"no ablation cell artifacts found in {input_dir}")
    if allow_partial:
        invalid_indexes = sorted(idx for idx in cells if idx < 0 or idx >= len(_design.MATRIX))
        if invalid_indexes:
            raise ValueError(f"out-of-range matrix indexes in {input_dir}: {invalid_indexes}")
        if expected_indexes is not None:
            selected = {int(idx) for idx in expected_indexes}
            cells = {idx: payload for idx, payload in cells.items() if idx in selected}
            if not cells:
                raise ValueError(f"no ablation cell artifacts found for selected matrix indexes in {input_dir}")
        expected_indexes = tuple(sorted(cells))
    report = reduce_cells(cells, expected_indexes=expected_indexes)
    prepare_output_directory(
        str(out_dir),
        allowed_roots=(str(REPO_ROOT), str(out_dir.resolve())),
    )
    json_path = Path(resolve_child_path(str(out_dir), SUMMARY_JSON_NAME))
    csv_path = Path(resolve_child_path(str(out_dir), SUMMARY_CSV_NAME))
    md_path = Path(resolve_child_path(str(out_dir), REPORT_MD_NAME))
    json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    _write_flat_csv(csv_path, report["cells"])
    md_path.write_text(_render_markdown_report(report), encoding="utf-8")
    return report


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Reduce Norovirus Stage 2a mechanistic ablation artifacts.",
    )
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--out", "--output-dir", dest="out", type=Path, required=True)
    parser.add_argument(
        "--block",
        choices=("all", "food_mechanistic_ablation", "renewal_founder_ablation"),
        default="all",
    )
    parser.add_argument("--allow-partial", action="store_true")
    parser.add_argument("--smoke-sample", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.block == "all":
        expected = tuple(range(len(_design.MATRIX)))
    else:
        expected = tuple(_design.block_seed_indexes()[args.block])
    report = reduce_directory(
        args.input_dir,
        args.out,
        expected_indexes=expected,
        allow_partial=args.allow_partial or args.smoke_sample,
    )
    print(f"reduced {report['observed_cells']} cells (valid={report['validation']['valid']}) -> {args.out}")
    return 0 if report["validation"]["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

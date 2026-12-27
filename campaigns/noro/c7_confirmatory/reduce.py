#!/usr/bin/env python3
"""Reduce powered C7 Norovirus confirmatory cell artifacts into CSV and gate tables."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import statistics
import sys
from pathlib import Path
from typing import Any

_REPO_ROOT = str(Path(__file__).resolve().parents[3])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)
_CAMPAIGN_DIR = str(Path(__file__).resolve().parent)
if _CAMPAIGN_DIR not in sys.path:
    sys.path.insert(0, _CAMPAIGN_DIR)

from design import (  # noqa: E402
    ARMS,
    CAMPAIGN_ID,
    CSV_SCHEMA_COLUMNS,
    EXPLORER_HULL_LABEL,
    FLEET_A5_HULL_LABELS,
    FOOD_HULLS,
    FOOD_SEEDS,
    HULL_BY_LABEL,
    ISAKBAEVA_HULL_LABEL,
    MEGA_HULL_LABEL,
    NONFOOD_SEEDS,
    PATHOGEN_FREE_HULLS,
    PATHOGEN_FREE_SEEDS,
)
from scipy.stats import beta, binom  # noqa: E402

from telemetry_buffer.observation_model.score_anchors import (  # noqa: E402
    clopper_pearson_ci,
    passes_vsp_passenger_posting_rule,
)

GATE_SCHEMA = "crusher/c7-confirmatory-gate-evaluation/v1"
A5_MIN = 2.5
A5_MAX = 4.5
EXPLORER_TAKEOFF_P0 = 0.25
ALPHA = 0.05
EXPECTED_NONFOOD_N = len(NONFOOD_SEEDS)
EXPECTED_FOOD_COORDINATES: tuple[tuple[str, int], ...] = tuple(
    (hull["hull_label"], int(seed))
    for hull in FOOD_HULLS
    for seed in FOOD_SEEDS
)
EXPECTED_FOOD_CELLS = len(EXPECTED_FOOD_COORDINATES)
EXPECTED_NULL_VOYAGES = len(PATHOGEN_FREE_SEEDS) * len(PATHOGEN_FREE_HULLS)
ZERO_EVENT_SCREEN_NOTE = (
    f"C6 is a zero-event operational screen across all 5 canonical cruise hulls: "
    f"0/{EXPECTED_NULL_VOYAGES} family events is required."
)

FLOAT6_COLUMNS = {
    "pax_reported_ar", "crew_reported_ar", "a2_onboard_presentation",
    "a3_runtime", "resolved_a2_clinical_fraction", "a5_posted", "a5_raw",
    "cabinmate_sar_strict_temporal", "cabinmate_sar_any_additional",
    "sukhrie_r_sym", "sukhrie_r_asym", "sukhrie_r_asym_over_r_sym",
}
PLAIN_FLOAT_COLUMNS = {
    "dose_adjustment", "dining_rotation_probability", "prevalence_scale",
    "flush_aerosol_fraction",
}
ROUTE_COUNT_COLUMNS = [
    "route_count_direct_contact",
    "route_count_caregiver",
    "route_count_fomite",
    "route_count_food",
    "route_count_aerosol",
    "route_count_droplet",
    "route_count_hvac_airborne",
    "route_count_emesis_aerosol",
    "route_count_flush_aerosol",
    "route_count_environmental_source",
    "route_count_other",
]


def _format_value(column: str, value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return str(value)
    if column in FLOAT6_COLUMNS:
        return f"{float(value):.6f}".rstrip("0").rstrip(".") if float(value) != 0 else "0.0"
    if column in PLAIN_FLOAT_COLUMNS:
        return str(float(value))
    if column == "wall_clock_s":
        return f"{float(value):.1f}"
    if isinstance(value, float):
        return str(value)
    return str(value)


def load_artifacts(input_dir: Path) -> dict[int, dict[str, Any]]:
    cells: dict[int, dict[str, Any]] = {}
    for path in sorted(input_dir.rglob("c7_cell_*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        index = int(payload["matrix_index"])
        if index in cells:
            raise ValueError(f"duplicate matrix index {index}: {path}")
        cells[index] = payload
    return cells


def _parse_nonneg_int(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value >= 0 else None
    if isinstance(value, float):
        if not math.isfinite(value) or not value.is_integer():
            return None
        parsed = int(value)
        return parsed if parsed >= 0 else None
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            parsed = int(text)
        except ValueError:
            return None
        return parsed if parsed >= 0 else None
    return None


def _finite_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    return parsed if math.isfinite(parsed) else None


def _has_valid_vsp_731_audit_witness(
    payload: dict[str, Any], row: dict[str, Any], violations: int,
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
    return audit_epochs == expected_epochs and audit_violations == violations


def _rows(cells: dict[int, dict[str, Any]]) -> list[dict[str, Any]]:
    return [cells[index]["row"] for index in sorted(cells)]


def _select(rows: list[dict[str, Any]], **criteria: Any) -> list[dict[str, Any]]:
    return [row for row in rows if all(row.get(k) == v for k, v in criteria.items())]


def _median_finite(values: list[Any]) -> float | None:
    finite = [float(v) for v in values if _finite_float(v) is not None]
    return statistics.median(finite) if finite else None


def _mean_finite(values: list[Any]) -> float | None:
    finite = [float(v) for v in values if _finite_float(v) is not None]
    return sum(finite) / len(finite) if finite else None


def _bool_count(rows: list[dict[str, Any]], key: str) -> int:
    return sum(1 for row in rows if row.get(key) is True)


def _pax_driven(row: dict[str, Any]) -> bool:
    pax_ar = _finite_float(row.get("pax_reported_ar"))
    if pax_ar is None:
        return False
    return passes_vsp_passenger_posting_rule({"reported_case_attack_rate_passenger": pax_ar})


def _row_a5_value(row: dict[str, Any]) -> float | None:
    for key in ("a5_posted", "a5_raw"):
        val = _finite_float(row.get(key))
        if val is not None:
            return val
    pax_ar = _finite_float(row.get("pax_reported_ar"))
    crew_ar = _finite_float(row.get("crew_reported_ar"))
    if pax_ar is not None and crew_ar is not None and crew_ar > 0.0:
        return pax_ar / crew_ar
    return None


def _pooled_a5_ratio(rows: list[dict[str, Any]]) -> float | None:
    sum_pax = 0.0
    sum_crew = 0.0
    for row in rows:
        pax_ar = _finite_float(row.get("pax_reported_ar"))
        crew_ar = _finite_float(row.get("crew_reported_ar"))
        if pax_ar is not None and crew_ar is not None:
            sum_pax += pax_ar
            sum_crew += crew_ar
    return (sum_pax / sum_crew) if sum_crew > 0.0 else None


def _complement_weighted_pooled_a5_ratio(rows: list[dict[str, Any]]) -> float | None:
    sum_rep_pax = 0.0
    sum_n_pax = 0.0
    sum_rep_crew = 0.0
    sum_n_crew = 0.0
    for row in rows:
        rep_pax = _finite_float(row.get("reported_pax"))
        n_pax = _finite_float(row.get("n_pax"))
        rep_crew = _finite_float(row.get("reported_crew"))
        n_crew = _finite_float(row.get("n_crew"))
        if None not in (rep_pax, n_pax, rep_crew, n_crew) and n_pax > 0.0 and n_crew > 0.0:
            sum_rep_pax += rep_pax
            sum_n_pax += n_pax
            sum_rep_crew += rep_crew
            sum_n_crew += n_crew
    if sum_n_pax <= 0.0 or sum_n_crew <= 0.0 or sum_rep_crew <= 0.0:
        return None
    return (sum_rep_pax / sum_n_pax) / (sum_rep_crew / sum_n_crew)


def _a5_gate(rows: list[dict[str, Any]], hulls: set[str]) -> dict[str, Any]:
    hull_rows = [row for row in rows if row["hull_label"] in hulls]
    crew_only_excluded = sum(
        1 for row in hull_rows if row.get("vsp_posted") is True and not _pax_driven(row)
    )
    pax_posted_rows = [row for row in hull_rows if _pax_driven(row)]
    a5_values = [val for row in pax_posted_rows if (val := _row_a5_value(row)) is not None]
    median_a5 = _median_finite(a5_values)
    return {
        "estimator": "median",
        "posted_rows": len(a5_values),
        "crew_only_excluded": crew_only_excluded,
        "median_a5_posted": median_a5,
        "pooled_a5_posted": _pooled_a5_ratio(pax_posted_rows),
        "complement_weighted_pooled_a5_posted": _complement_weighted_pooled_a5_ratio(
            pax_posted_rows,
        ),
        "mean_a5_posted": _mean_finite(a5_values),
        "pass": median_a5 is not None and A5_MIN <= median_a5 <= A5_MAX,
    }


def exact_binomial_upper_tail(x: int, n: int, p0: float) -> float:
    if n <= 0 or x < 0 or x > n or not 0.0 <= p0 <= 1.0:
        raise ValueError(f"invalid exact binomial inputs x={x}, n={n}, p0={p0}")
    return float(binom.sf(x - 1, n, p0))


def one_sided_binomial_upper_bound(x: int, n: int, confidence: float = 0.95) -> float:
    if n <= 0 or x < 0 or x > n or not 0.0 < confidence < 1.0:
        raise ValueError(f"invalid upper-bound inputs x={x}, n={n}, confidence={confidence}")
    if x == n:
        return 1.0
    return float(beta.ppf(confidence, x + 1, n - x))


def holm_adjust(p_values: dict[str, float]) -> dict[str, float]:
    if not p_values:
        return {}
    family_size = len(p_values)
    adjusted: dict[str, float] = {}
    running_max = 0.0
    ordered = sorted(p_values.items(), key=lambda item: (item[1], item[0]))
    for rank, (name, p_value) in enumerate(ordered, start=1):
        candidate = min(1.0, (family_size - rank + 1) * float(p_value))
        running_max = max(running_max, candidate)
        adjusted[name] = running_max
    return adjusted


def _per_hull_crew_only_leaks(
    rows: list[dict[str, Any]],
    fleet_hulls: list[str],
) -> dict[str, int]:
    leaks: dict[str, int] = {}
    for hull_label in fleet_hulls:
        hull_posted = [
            row for row in _select(rows, hull_label=hull_label)
            if row.get("vsp_posted") is True
        ]
        hull_pax = sum(1 for row in hull_posted if _pax_driven(row))
        leaks[hull_label] = len(hull_posted) - hull_pax
    return leaks


def _food_only_coverage(
    food_rows: list[dict[str, Any]],
    fleet_hulls: list[str],
) -> dict[str, Any]:
    expected_set = set(EXPECTED_FOOD_COORDINATES)
    observed_coords: list[tuple[str, int]] = []
    invalid_coord_rows = 0
    for row in food_rows:
        hull_label = row.get("hull_label")
        seed = _parse_nonneg_int(row.get("seed"))
        if isinstance(hull_label, str) and seed is not None:
            observed_coords.append((hull_label, seed))
        else:
            invalid_coord_rows += 1
    observed_set = set(observed_coords)
    missing = sorted(expected_set - observed_set)
    unexpected = sorted(observed_set - expected_set)
    valid_observed = observed_set & expected_set
    per_hull_observed = {
        hull_label: sum(1 for h, _ in valid_observed if h == hull_label)
        for hull_label in fleet_hulls
    }
    per_hull_missing = {
        hull_label: sum(1 for h, _ in missing if h == hull_label)
        for hull_label in fleet_hulls
    }
    coverage_complete = (
        len(food_rows) == EXPECTED_FOOD_CELLS
        and invalid_coord_rows == 0
        and len(observed_set) == EXPECTED_FOOD_CELLS
        and not missing
        and not unexpected
    )
    return {
        "expected_cells": EXPECTED_FOOD_CELLS,
        "observed_cells": len(food_rows),
        "missing_cells": len(missing),
        "missing_coordinates": [
            {"hull_label": hull_label, "seed": seed} for hull_label, seed in missing
        ],
        "unexpected_coordinates": [
            {"hull_label": hull_label, "seed": seed} for hull_label, seed in unexpected
        ],
        "per_hull_observed": per_hull_observed,
        "per_hull_missing": per_hull_missing,
        "coverage_complete": coverage_complete,
    }


def _evaluate_c1_fleet_posting(rows: list[dict[str, Any]]) -> dict[str, Any]:
    nonfood_rows = _select(rows, cohort_type="nonfood_primary")
    food_rows = _select(rows, cohort_type="food_only_parity")
    mega_rows = _select(nonfood_rows, hull_label=MEGA_HULL_LABEL)
    mega_posted = [row for row in mega_rows if row.get("vsp_posted") is True]
    mega_pax = sum(1 for row in mega_posted if _pax_driven(row))
    mega_leaks = len(mega_posted) - mega_pax

    fleet_hulls = sorted(HULL_BY_LABEL)
    nonfood_leaks = _per_hull_crew_only_leaks(nonfood_rows, fleet_hulls)
    food_leaks = _per_hull_crew_only_leaks(food_rows, fleet_hulls)
    food_cov = _food_only_coverage(food_rows, fleet_hulls)
    per_hull_leaks = {
        hull_label: nonfood_leaks[hull_label] + food_leaks[hull_label]
        for hull_label in fleet_hulls
    }
    food_fleet_leaks = sum(food_leaks.values())
    fleet_leaks = sum(per_hull_leaks.values())
    return {
        "hull": MEGA_HULL_LABEL,
        "rows": len(mega_rows),
        "posted_rows": len(mega_posted),
        "passenger_driven_postings": mega_pax,
        "crew_only_posting_leaks": mega_leaks,
        "fleet_hulls_checked": fleet_hulls,
        "cohorts_checked": ["nonfood_primary", "food_only_parity"],
        "per_hull_crew_only_posting_leaks": per_hull_leaks,
        "per_hull_nonfood_crew_only_posting_leaks": nonfood_leaks,
        "per_hull_food_only_parity_crew_only_posting_leaks": food_leaks,
        "food_only_parity_crew_only_posting_leaks": food_fleet_leaks,
        "food_only_parity_expected_cells": food_cov["expected_cells"],
        "food_only_parity_observed_cells": food_cov["observed_cells"],
        "food_only_parity_missing_cells": food_cov["missing_cells"],
        "food_only_parity_missing_coordinates": food_cov["missing_coordinates"],
        "food_only_parity_unexpected_coordinates": food_cov["unexpected_coordinates"],
        "per_hull_food_only_parity_observed_cells": food_cov["per_hull_observed"],
        "per_hull_food_only_parity_missing_cells": food_cov["per_hull_missing"],
        "food_only_parity_coverage_complete": food_cov["coverage_complete"],
        "fleet_crew_only_posting_leaks": fleet_leaks,
        "pass": (
            mega_pax > 0
            and mega_leaks == 0
            and food_cov["coverage_complete"]
            and food_fleet_leaks == 0
            and fleet_leaks == 0
        ),
    }


def _evaluate_c3_family(rows_by_arm: dict[str, list[dict[str, Any]]]) -> dict[str, dict[str, Any]]:
    per_arm: dict[str, dict[str, Any]] = {}
    raw_p: dict[str, float] = {}
    for arm_id, rows in rows_by_arm.items():
        explorer_rows = _select(rows, cohort_type="nonfood_primary", hull_label=EXPLORER_HULL_LABEL)
        n_rows = len(explorer_rows)
        took_off = _bool_count(explorer_rows, "epidemic_took_off")
        ci_low, ci_high = clopper_pearson_ci(took_off, n_rows) if n_rows else (None, None)
        p_value = exact_binomial_upper_tail(took_off, n_rows, EXPLORER_TAKEOFF_P0) if n_rows else 1.0
        raw_p[arm_id] = p_value
        per_arm[arm_id] = {
            "hull": EXPLORER_HULL_LABEL,
            "n": n_rows,
            "expected_n": EXPECTED_NONFOOD_N,
            "took_off_count": took_off,
            "takeoff_rate": took_off / n_rows if n_rows else None,
            "clopper_pearson_ci95": [ci_low, ci_high],
            "exact_binomial_p_one_sided": p_value,
            "null_hypothesis": "H0: p <= 0.25",
            "alternative_hypothesis": "H1: p > 0.25",
        }
    adjusted = holm_adjust(raw_p)
    for arm_id, gate in per_arm.items():
        gate["holm_adjusted_p"] = adjusted[arm_id]
        gate["holm_family"] = sorted(raw_p)
        gate["pass"] = (
            gate["n"] == gate["expected_n"]
            and gate["takeoff_rate"] is not None
            and gate["takeoff_rate"] >= EXPLORER_TAKEOFF_P0
            and gate["holm_adjusted_p"] <= ALPHA
        )
    return per_arm


def _evaluate_c4_isakbaeva(rows: list[dict[str, Any]]) -> dict[str, Any]:
    isak_rows = _select(rows, cohort_type="nonfood_primary", hull_label=ISAKBAEVA_HULL_LABEL)
    median_sar = _median_finite([row.get("cabinmate_sar_strict_temporal") for row in isak_rows])
    secondary_total = sum(int(row.get("strict_secondary_cases") or 0) for row in isak_rows)
    at_risk_total = sum(int(row.get("strict_at_risk_cabinmates") or 0) for row in isak_rows)
    pooled_sar = secondary_total / at_risk_total if at_risk_total else None
    return {
        "hull": ISAKBAEVA_HULL_LABEL,
        "rows": len(isak_rows),
        "median_cabinmate_sar_strict_temporal": median_sar,
        "pooled_cabinmate_sar_strict_temporal": pooled_sar,
        "day5_cabinmate_or_scored": False,
        "pass": median_sar is not None and 0.10 <= median_sar <= 0.35,
    }


def _evaluate_c5_sukhrie(rows: list[dict[str, Any]]) -> dict[str, Any]:
    active_rows = [row for row in rows if row["cohort_type"] != "pathogen_free_null"]
    nonfood_rows = _select(active_rows, cohort_type="nonfood_primary")
    food_rows = _select(active_rows, cohort_type="food_only_parity")
    nf_med = _median_finite([row.get("sukhrie_r_asym_over_r_sym") for row in nonfood_rows])
    fd_med = _median_finite([row.get("sukhrie_r_asym_over_r_sym") for row in food_rows])
    finite = [v for v in (nf_med, fd_med) if v is not None]
    unknown_total = sum(int(row.get("sukhrie_sec_unknown") or 0) for row in active_rows)
    return {
        "active_rows": len(active_rows),
        "nonfood_median_r_asym_over_r_sym": nf_med,
        "food_median_r_asym_over_r_sym": fd_med,
        "within_adv088_020_diagnostic": bool(finite) and max(finite) <= 0.20,
        "sukhrie_sec_unknown": unknown_total,
        "pass": len(finite) == 2 and max(finite) <= 0.67 and unknown_total == 0,
    }


def _evaluate_c6_zero_event_screen(rows: list[dict[str, Any]]) -> dict[str, Any]:
    null_rows = _select(rows, cohort_type="pathogen_free_null")
    hulls_covered = sorted({row["hull_label"] for row in null_rows})
    family_events = sum(
        1 for row in null_rows
        if any(row.get(k) is True for k in (
            "stoplight_alert_fired", "stoplight_amber_fired", "stoplight_red_fired",
        ))
    )
    upper95 = one_sided_binomial_upper_bound(family_events, len(null_rows)) if null_rows else None
    return {
        "screen": "zero-event operational screen",
        "language_note": ZERO_EVENT_SCREEN_NOTE,
        "null_voyages": len(null_rows),
        "expected_null_voyages": EXPECTED_NULL_VOYAGES,
        "hulls_covered": hulls_covered,
        "family_events": family_events,
        "family_event_rate_upper95_one_sided_exact": upper95,
        "pass": (
            len(null_rows) == EXPECTED_NULL_VOYAGES
            and len(hulls_covered) == len(HULL_BY_LABEL)
            and family_events == 0
        ),
    }


def _route_share_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    totals = {col: sum(int(row.get(col) or 0) for row in rows) for col in ROUTE_COUNT_COLUMNS}
    grand = sum(totals.values())
    shares = {col: (totals[col] / grand if grand > 0 else 0.0) for col in ROUTE_COUNT_COLUMNS}
    return {
        "total_route_infections": grand,
        "counts": totals,
        "shares": shares,
        "hvac_airborne_zero": totals["route_count_hvac_airborne"] == 0,
    }


def _evaluate_c7_vsp_731(
    arm_cells: list[tuple[int, dict[str, Any]]],
) -> dict[str, Any]:
    total_violations = 0
    invalid_witness_indexes: list[int] = []
    for index, payload in arm_cells:
        row = payload.get("row") or {}
        violations = _parse_nonneg_int(row.get("vsp_731_violations"))
        if violations is None or not _has_valid_vsp_731_audit_witness(
            payload, row, violations,
        ):
            invalid_witness_indexes.append(index)
            continue
        total_violations += violations
    witness_valid = bool(arm_cells) and not invalid_witness_indexes
    return {
        "vsp_731_violations": total_violations,
        "audit_witness_checked_cells": len(arm_cells),
        "audit_witness_invalid_cells": len(invalid_witness_indexes),
        "invalid_witness_indexes": invalid_witness_indexes,
        "audit_witness_valid": witness_valid,
        "pass": witness_valid and total_violations == 0,
    }


def evaluate_gates(cells: dict[int, dict[str, Any]]) -> dict[str, Any]:
    all_rows = _rows(cells)
    rows_by_arm = {
        arm["arm_id"]: _select(all_rows, arm_id=arm["arm_id"])
        for arm in ARMS
    }
    cells_by_arm = {
        arm["arm_id"]: [
            (index, cells[index])
            for index in sorted(cells)
            if (cells[index].get("row") or {}).get("arm_id") == arm["arm_id"]
        ]
        for arm in ARMS
    }
    c3 = _evaluate_c3_family(rows_by_arm)
    arms_out: dict[str, Any] = {}
    for arm in ARMS:
        arm_id = arm["arm_id"]
        rows = rows_by_arm[arm_id]
        nonfood = _select(rows, cohort_type="nonfood_primary")
        food = _select(rows, cohort_type="food_only_parity")
        c1 = _evaluate_c1_fleet_posting(rows)
        c2_fleet = _a5_gate(nonfood, set(FLEET_A5_HULL_LABELS))
        c2_explorer = _a5_gate(nonfood, {EXPLORER_HULL_LABEL})
        c4 = _evaluate_c4_isakbaeva(rows)
        c5 = _evaluate_c5_sukhrie(rows)
        c6 = _evaluate_c6_zero_event_screen(rows)
        c7 = _evaluate_c7_vsp_731(cells_by_arm[arm_id])
        routes_nonfood = _route_share_summary(nonfood)
        food_hulls_covered = sorted({row["hull_label"] for row in food})
        arms_out[arm_id] = {
            "C1_fleet_passenger_posting": c1,
            "C2_a5_fleet": c2_fleet,
            "C2_a5_explorer": c2_explorer,
            "C3_explorer_takeoff": c3[arm_id],
            "C4_isakbaeva_cabinmate_sar": c4,
            "C5_sukhrie": c5,
            "C6_pathogen_free_null": c6,
            "C7_vsp_731": c7,
            "food_only_parity": {
                "rows": len(food),
                "expected_rows": EXPECTED_FOOD_CELLS,
                "hulls_covered": food_hulls_covered,
                "all_five_hulls_covered": len(food_hulls_covered) == len(HULL_BY_LABEL),
                "missing_cells": c1["food_only_parity_missing_cells"],
                "missing_coordinates": c1["food_only_parity_missing_coordinates"],
                "coverage_complete": c1["food_only_parity_coverage_complete"],
            },
            "route_shares_nonfood": routes_nonfood,
            "all_gates_pass": all([
                c1["pass"],
                c2_fleet["pass"],
                c2_explorer["pass"],
                c3[arm_id]["pass"],
                c4["pass"],
                c5["pass"],
                c6["pass"],
                c7["pass"],
                routes_nonfood["hvac_airborne_zero"],
            ]),
        }
    return {
        "schema": GATE_SCHEMA,
        "campaign_id": CAMPAIGN_ID,
        "n_cells": len(cells),
        "arms": arms_out,
    }


def write_csv(cells: dict[int, dict[str, Any]], output: Path) -> str:
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_SCHEMA_COLUMNS)
        writer.writeheader()
        for index in sorted(cells):
            row = cells[index]["row"]
            writer.writerow({col: _format_value(col, row.get(col)) for col in CSV_SCHEMA_COLUMNS})
    return hashlib.sha256(output.read_bytes()).hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    cells = load_artifacts(args.input_dir)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    csv_sha = write_csv(cells, args.output_dir / "c7_confirmatory_run_summary.csv")
    gates = evaluate_gates(cells)
    gates["summary_csv_sha256"] = csv_sha
    out_json = args.output_dir / "c7_confirmatory_gates.json"
    out_json.write_text(json.dumps(gates, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE {out_json} ({len(cells)} cells, csv_sha256={csv_sha[:12]})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

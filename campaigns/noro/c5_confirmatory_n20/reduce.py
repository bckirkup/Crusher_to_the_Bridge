#!/usr/bin/env python3
"""Reduce bounded n=20 confirmatory cell artifacts into CSV and frozen gate tables."""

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
    CELL_SCHEMA,
    EXPEDITION_HULL_LABEL,
    EXPLORER_HULL_LABEL,
    FLEET_A5_HULL_LABELS,
    HULL_BY_LABEL,
    ISAKBAEVA_HULL_LABEL,
    MATRIX,
    MEGA_HULL_LABEL,
    SCHEMA_COLUMNS,
    run_id_for_cell,
)
from scipy.stats import beta, binom  # noqa: E402

from telemetry_buffer.observation_model.score_anchors import (  # noqa: E402
    clopper_pearson_ci,
    passes_vsp_passenger_posting_rule,
)

GATE_SCHEMA = "crusher/c5-confirmatory-n20-gate-evaluation/v1"
A5_MIN = 2.5
A5_MAX = 4.5
EXPLORER_TAKEOFF_P0 = 0.25
ALPHA = 0.05
ZERO_EVENT_SCREEN_NOTE = (
    "C6 is a zero-event operational screen: 0/40 family events is required, "
    "but 40 null voyages do not statistically prove FWER < 1%."
)

FLOAT6_COLUMNS = {
    "pax_reported_ar", "crew_reported_ar", "a2_onboard_presentation",
    "a3_runtime", "resolved_a2_clinical_fraction", "a5_posted", "a5_raw",
    "cabinmate_sar_strict_temporal", "cabinmate_sar_any_additional",
    "sukhrie_r_sym", "sukhrie_r_asym", "sukhrie_r_asym_over_r_sym",
}
PLAIN_FLOAT_COLUMNS = {"dose_adjustment", "dining_rotation_probability", "prevalence_scale"}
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
    for path in sorted(input_dir.rglob("c5_cell_*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        index = int(payload["matrix_index"])
        if index in cells:
            raise ValueError(f"duplicate matrix index {index}: {path}")
        cells[index] = payload
    return cells


def _parse_nonneg_int(value: Any) -> int | None:
    """Parse a strictly non-negative integer; reject None, bool, blank, NaN, fractions, and negatives."""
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
    payload: dict[str, Any],
    row: dict[str, Any],
    violations: int,
    *,
    require_frozen_epochs: bool = True,
) -> bool:
    audit = (payload.get("diagnostics") or {}).get("vsp_731_audit") or {}
    audit_epochs = _parse_nonneg_int(audit.get("audit_epochs"))
    audit_violations = _parse_nonneg_int(audit.get("violations"))
    num_epochs = _parse_nonneg_int(row.get("num_epochs"))
    hull = HULL_BY_LABEL.get(str(row.get("hull_label") or "")) or {}
    frozen_epochs = _parse_nonneg_int(hull.get("epochs"))
    epochs_ok = (
        frozen_epochs is not None and num_epochs == frozen_epochs
        if require_frozen_epochs
        else num_epochs is not None
    )
    return (
        audit_epochs is not None
        and audit_violations is not None
        and num_epochs is not None
        and epochs_ok
        and audit_epochs == num_epochs
        and audit_violations == violations
    )


def _coordinate_errors(index: int, payload: dict[str, Any]) -> list[str]:
    errors = []
    row = payload.get("row") or {}
    design = MATRIX[index]
    expected_coordinate = {
        "cohort_type": design["cohort_type"],
        "seed": int(design["seed"]),
        "arm_id": design["arm"]["arm_id"],
        "hull_label": design["hull"]["hull_label"],
    }
    if payload.get("cell") != expected_coordinate:
        errors.append(f"index {index} artifact coordinate mismatch")
    expected_run_id = run_id_for_cell(design)
    if row.get("run_id") != expected_run_id:
        errors.append(f"index {index} run_id mismatch")
    for key, value in expected_coordinate.items():
        row_key = "arm_id" if key == "arm_id" else key
        if row.get(row_key) != value:
            errors.append(f"index {index} row {key} mismatch")
    return errors


def validate_complete(cells: dict[int, dict[str, Any]], expected: int = len(MATRIX)) -> list[str]:
    errors = []
    if len(cells) != expected:
        errors.append(f"expected exactly {expected} cell artifacts, found {len(cells)}")
    missing = sorted(set(range(expected)) - set(cells))
    if missing:
        errors.append(f"missing matrix indexes: {missing[:20]}{'...' if len(missing) > 20 else ''}")
    extra_indexes = sorted(set(cells) - set(range(expected)))
    if extra_indexes:
        errors.append(f"unexpected matrix indexes: {extra_indexes[:20]}")
    expected_ids = {run_id_for_cell(cell) for cell in MATRIX[:expected]}
    seen_ids = set()
    for index, payload in sorted(cells.items()):
        if index >= expected:
            continue
        if payload.get("schema") != CELL_SCHEMA:
            errors.append(f"index {index} wrong cell schema {payload.get('schema')!r}")
        row = payload.get("row") or {}
        if row.get("run_id") is not None:
            seen_ids.add(str(row.get("run_id")))
        absent = [col for col in SCHEMA_COLUMNS if col not in row]
        if absent:
            errors.append(f"index {index} missing row columns {absent}")
        unexpected = [col for col in row if col not in SCHEMA_COLUMNS]
        if unexpected:
            errors.append(f"index {index} unexpected row columns {unexpected}")
        errors.extend(_coordinate_errors(index, payload))
        if row.get("recon_ok") is not True:
            errors.append(f"index {index} recon_ok is not true")
        if row.get("day5_cabinmate_or_scored") is not False:
            errors.append(f"index {index} day5_cabinmate_or_scored is not false")
        vsp_731 = _parse_nonneg_int(row.get("vsp_731_violations"))
        if vsp_731 is None:
            errors.append(f"index {index} vsp_731_violations missing or invalid")
        elif not _has_valid_vsp_731_audit_witness(payload, row, vsp_731):
            errors.append(f"index {index} missing or incomplete vsp_731_audit witness")
    extra_ids = sorted(seen_ids - expected_ids)
    absent_ids = sorted(expected_ids - seen_ids)
    if extra_ids:
        errors.append(f"unexpected run ids: {extra_ids[:10]}")
    if absent_ids:
        errors.append(f"absent run ids: {absent_ids[:10]}")
    return errors


def write_csv(cells: dict[int, dict[str, Any]], output: Path) -> str:
    fieldnames = list(SCHEMA_COLUMNS)
    rows = []
    for index in range(len(MATRIX)):
        row = cells[index]["row"]
        rows.append({col: _format_value(col, row.get(col)) for col in fieldnames})
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    return hashlib.sha256(output.read_bytes()).hexdigest()


def _rows(cells: dict[int, dict[str, Any]]) -> list[dict[str, Any]]:
    return [cells[index]["row"] for index in sorted(cells)]


def _select(rows: list[dict[str, Any]], **criteria: Any) -> list[dict[str, Any]]:
    return [
        row for row in rows
        if all(row.get(key) == value for key, value in criteria.items())
    ]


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
    return passes_vsp_passenger_posting_rule(
        {"reported_case_attack_rate_passenger": pax_ar},
    )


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


def _a5_gate(rows: list[dict[str, Any]], hulls: set[str]) -> dict[str, Any]:
    """Evaluate C2 A5_posted strictly on passenger-posted rows using robust median gating."""
    hull_rows = [row for row in rows if row["hull_label"] in hulls]
    crew_only_excluded = sum(
        1 for row in hull_rows
        if row.get("vsp_posted") is True and not _pax_driven(row)
    )
    pax_posted_rows = [row for row in hull_rows if _pax_driven(row)]
    a5_values = [
        val for row in pax_posted_rows
        if (val := _row_a5_value(row)) is not None
    ]
    median_a5 = _median_finite(a5_values)
    return {
        "estimator": "median",
        "posted_rows": len(a5_values),
        "crew_only_excluded": crew_only_excluded,
        "median_a5_posted": median_a5,
        "pooled_a5_posted": _pooled_a5_ratio(pax_posted_rows),
        "mean_a5_posted": _mean_finite(a5_values),
        "pass": median_a5 is not None and A5_MIN <= median_a5 <= A5_MAX,
    }


def exact_binomial_upper_tail(x: int, n: int, p0: float) -> float:
    """Exact one-sided binomial upper tail ``P_p0(X >= x)``."""
    if n <= 0 or x < 0 or x > n or not 0.0 <= p0 <= 1.0:
        raise ValueError(f"invalid exact binomial inputs x={x}, n={n}, p0={p0}")
    return float(binom.sf(x - 1, n, p0))


def one_sided_binomial_upper_bound(x: int, n: int, confidence: float = 0.95) -> float:
    """Exact one-sided Clopper-Pearson upper confidence bound for a binomial rate."""
    if n <= 0 or x < 0 or x > n or not 0.0 < confidence < 1.0:
        raise ValueError(f"invalid upper-bound inputs x={x}, n={n}, confidence={confidence}")
    if x == n:
        return 1.0
    return float(beta.ppf(confidence, x + 1, n - x))


def holm_adjust(p_values: dict[str, float]) -> dict[str, float]:
    """Holm-adjust a named family of p-values."""
    if not p_values:
        return {}
    family_size = len(p_values)
    adjusted: dict[str, float] = {}
    running_max = 0.0
    ordered = sorted(p_values.items(), key=lambda item: (item[1], item[0]))
    for rank, (name, p_value) in enumerate(ordered, start=1):
        if not 0.0 <= p_value <= 1.0:
            raise ValueError(f"p-value outside [0, 1] for {name}: {p_value}")
        candidate = min(1.0, (family_size - rank + 1) * float(p_value))
        running_max = max(running_max, candidate)
        adjusted[name] = running_max
    return adjusted


def _evaluate_c1_mega_posting(rows: list[dict[str, Any]]) -> dict[str, Any]:
    nonfood_rows = _select(rows, cohort_type="nonfood_primary")
    mega_rows = _select(nonfood_rows, hull_label=MEGA_HULL_LABEL)
    posted_rows = [row for row in mega_rows if row.get("vsp_posted") is True]
    pax_driven_count = sum(1 for row in posted_rows if _pax_driven(row))
    crew_only_count = len(posted_rows) - pax_driven_count

    fleet_hulls = sorted(HULL_BY_LABEL)
    per_hull_leaks: dict[str, int] = {}
    for hull_label in fleet_hulls:
        hull_posted = [
            row for row in _select(nonfood_rows, hull_label=hull_label)
            if row.get("vsp_posted") is True
        ]
        hull_pax = sum(1 for row in hull_posted if _pax_driven(row))
        per_hull_leaks[hull_label] = len(hull_posted) - hull_pax
    fleet_crew_only_leaks = sum(per_hull_leaks.values())

    return {
        "hull": MEGA_HULL_LABEL,
        "rows": len(mega_rows),
        "posted_rows": len(posted_rows),
        "passenger_driven_postings": pax_driven_count,
        "crew_only_posting_leaks": crew_only_count,
        "fleet_hulls_checked": fleet_hulls,
        "per_hull_crew_only_posting_leaks": per_hull_leaks,
        "fleet_crew_only_posting_leaks": fleet_crew_only_leaks,
        "pass": pax_driven_count > 0 and crew_only_count == 0 and fleet_crew_only_leaks == 0,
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
            "expected_n": 20,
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
        "pooled_cabinmate_sar_strict_temporal_diagnostic": pooled_sar,
        "day5_cabinmate_or_scored": False,
        "pass": median_sar is not None and 0.10 <= median_sar <= 0.35,
    }


def _secondary_edge_accounting(rows: list[dict[str, Any]]) -> dict[str, Any]:
    missing_rows = 0
    rows_with_gap = 0
    total_gap = 0
    for row in rows:
        values = [
            _parse_nonneg_int(row.get("sukhrie_sec_sym")),
            _parse_nonneg_int(row.get("sukhrie_sec_asym_only")),
            _parse_nonneg_int(row.get("sukhrie_sec_incubating_source")),
            _parse_nonneg_int(row.get("sukhrie_sec_unknown")),
            _parse_nonneg_int(row.get("sukhrie_total_human_secondaries")),
        ]
        if any(value is None for value in values):
            missing_rows += 1
            continue
        sym, asym, incubating, unknown, total = (int(value) for value in values)
        gap = total - (sym + asym + incubating + unknown)
        total_gap += abs(gap)
        rows_with_gap += int(gap != 0)
    return {
        "missing_rows": missing_rows,
        "rows_with_accounting_gap": rows_with_gap,
        "absolute_accounting_gap": total_gap,
        "conserved": missing_rows == 0 and rows_with_gap == 0,
    }


def _evaluate_c5_sukhrie(rows: list[dict[str, Any]]) -> dict[str, Any]:
    active_rows = [row for row in rows if row["cohort_type"] != "pathogen_free_null"]
    nonfood_rows = _select(active_rows, cohort_type="nonfood_primary")
    food_rows = _select(active_rows, cohort_type="food_only_parity")
    nonfood_median_ratio = _median_finite([
        row.get("sukhrie_r_asym_over_r_sym") for row in nonfood_rows
    ])
    food_median_ratio = _median_finite([
        row.get("sukhrie_r_asym_over_r_sym") for row in food_rows
    ])
    finite_ratios = [
        value for value in (nonfood_median_ratio, food_median_ratio)
        if value is not None
    ]
    ratios_measurable = len(finite_ratios) == 2
    unknown_total = sum(int(row.get("sukhrie_sec_unknown") or 0) for row in active_rows)
    incubating_present_rows = sum(
        1 for row in active_rows if row.get("sukhrie_sec_incubating_source") is not None
    )
    accounting = _secondary_edge_accounting(active_rows)
    return {
        "active_rows": len(active_rows),
        "nonfood_median_r_asym_over_r_sym": nonfood_median_ratio,
        "food_median_r_asym_over_r_sym": food_median_ratio,
        "cohort_ratios_measurable": ratios_measurable,
        "sukhrie_sec_unknown": unknown_total,
        "incubating_source_present_rows": incubating_present_rows,
        "incubating_source_applicable_rows": len(active_rows),
        "secondary_edge_accounting": accounting,
        "raw_a2_onboard_presentation_median": _median_finite([
            row.get("a2_onboard_presentation") for row in active_rows
        ]),
        "resolved_a2_clinical_fraction_median": _median_finite([
            row.get("resolved_a2_clinical_fraction") for row in active_rows
        ]),
        "pass": (
            ratios_measurable
            and max(finite_ratios) <= 0.67
            and unknown_total == 0
            and accounting["conserved"]
            and incubating_present_rows == len(active_rows)
        ),
    }


def _evaluate_c6_zero_event_screen(rows: list[dict[str, Any]]) -> dict[str, Any]:
    null_rows = _select(rows, cohort_type="pathogen_free_null")
    family_events = sum(
        1 for row in null_rows
        if any(row.get(key) is True for key in (
            "stoplight_alert_fired", "stoplight_amber_fired", "stoplight_red_fired",
        ))
    )
    upper95 = one_sided_binomial_upper_bound(family_events, len(null_rows)) if null_rows else None
    return {
        "screen": "zero-event operational screen",
        "language_note": ZERO_EVENT_SCREEN_NOTE,
        "null_voyages": len(null_rows),
        "expected_null_voyages": 40,
        "family_events": family_events,
        "family_event_definition": (
            "any of stoplight_alert_fired, stoplight_amber_fired, or stoplight_red_fired"
        ),
        "alert_voyages": _bool_count(null_rows, "stoplight_alert_fired"),
        "amber_voyages": _bool_count(null_rows, "stoplight_amber_fired"),
        "red_voyages": _bool_count(null_rows, "stoplight_red_fired"),
        "family_event_rate_upper95_one_sided_exact": upper95,
        "pass": len(null_rows) == 40 and family_events == 0,
    }


def _evaluate_c7_vsp_731(arm_cells: dict[int, dict[str, Any]]) -> dict[str, Any]:
    rows = []
    invalid_witness_rows = 0
    rows_with_violations = 0
    total_violations = 0
    strategies = set()
    for payload in arm_cells.values():
        row = payload.get("row") or {}
        rows.append(row)
        strategies.add(str(row.get("surveillance_strategy") or ""))
        violations = _parse_nonneg_int(row.get("vsp_731_violations"))
        valid = violations is not None and _has_valid_vsp_731_audit_witness(payload, row, violations)
        invalid_witness_rows += int(not valid)
        if violations:
            rows_with_violations += 1
            total_violations += int(violations)
    return {
        "rows": len(rows),
        "valid_live_audit_rows": len(rows) - invalid_witness_rows,
        "invalid_live_audit_rows": invalid_witness_rows,
        "rows_with_violations": rows_with_violations,
        "vsp_731_violations": total_violations,
        "surveillance_strategies": sorted(strategies),
        "pass": (
            bool(rows)
            and invalid_witness_rows == 0
            and total_violations == 0
            and all(strategies)
        ),
    }


def _evaluate_c8_galley(rows: list[dict[str, Any]]) -> dict[str, Any]:
    deliveries = sum(int(row.get("galley_crew_cabin_deliveries") or 0) for row in rows)
    cleanups = sum(int(row.get("galley_crew_emesis_cleanups") or 0) for row in rows)
    return {
        "galley_crew_cabin_deliveries": deliveries,
        "galley_crew_emesis_cleanups": cleanups,
        "pass": deliveries == 0 and cleanups == 0,
    }


def _route_share_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    counts = {
        column: sum(int(row.get(column) or 0) for row in rows)
        for column in ROUTE_COUNT_COLUMNS
    }
    total = sum(counts.values())
    shares = {
        column: (count / total if total else None)
        for column, count in counts.items()
    }
    return {
        "dominant_route_counts": counts,
        "dominant_route_shares": shares,
        "total_dominant_route_assignments": total,
        "flush_aerosol_count": counts["route_count_flush_aerosol"],
        "flush_aerosol_share": shares["route_count_flush_aerosol"],
    }


def _food_only_diagnostics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    food_rows = _select(rows, cohort_type="food_only_parity", hull_label=MEGA_HULL_LABEL)
    return {
        "hull": MEGA_HULL_LABEL,
        "rows": len(food_rows),
        "expected_rows": 8,
        "mega_posting_count": _bool_count(food_rows, "vsp_posted"),
        "mega_posting_fraction": (
            _bool_count(food_rows, "vsp_posted") / len(food_rows) if food_rows else None
        ),
        "route_share_decomposition": _route_share_summary(food_rows),
        "r_sym_median": _median_finite([row.get("sukhrie_r_sym") for row in food_rows]),
        "r_asym_median": _median_finite([row.get("sukhrie_r_asym") for row in food_rows]),
        "r_asym_over_r_sym_median": _median_finite([
            row.get("sukhrie_r_asym_over_r_sym") for row in food_rows
        ]),
        "a3_runtime_median": _median_finite([row.get("a3_runtime") for row in food_rows]),
        "a3_runtime_mean": _mean_finite([row.get("a3_runtime") for row in food_rows]),
        "selection": "diagnostic_only_not_a_gate",
    }


def _expedition_diagnostics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    expedition_rows = _select(rows, cohort_type="nonfood_primary", hull_label=EXPEDITION_HULL_LABEL)
    posted_rows = [row for row in expedition_rows if row.get("vsp_posted") is True]
    pax_posted_rows = [row for row in expedition_rows if _pax_driven(row)]
    a5_values = [
        val for row in pax_posted_rows
        if (val := _row_a5_value(row)) is not None
    ]
    return {
        "hull": EXPEDITION_HULL_LABEL,
        "provenance_badge": "Fleet Expedition Reference",
        "selection": "diagnostic_only_not_in_legacy_fleet_gate_and_not_used_for_arm_selection",
        "rows": len(expedition_rows),
        "posted_rows": len(posted_rows),
        "passenger_driven_postings": sum(1 for row in posted_rows if _pax_driven(row)),
        "crew_only_posting_leaks": sum(1 for row in posted_rows if not _pax_driven(row)),
        "epidemic_took_off_count": _bool_count(expedition_rows, "epidemic_took_off"),
        "epidemic_took_off_fraction": (
            _bool_count(expedition_rows, "epidemic_took_off") / len(expedition_rows)
            if expedition_rows else None
        ),
        "passenger_posted_rows_for_a5": len(a5_values),
        "median_a5_posted": _median_finite(a5_values),
        "pooled_a5_posted": _pooled_a5_ratio(pax_posted_rows),
        "mean_a5_posted": _mean_finite(a5_values),
    }


def _arm_cells(cells: dict[int, dict[str, Any]], arm_id: str) -> dict[int, dict[str, Any]]:
    return {
        index: payload for index, payload in cells.items()
        if (payload.get("row") or {}).get("arm_id") == arm_id
    }


def _scientific_gates(
    rows: list[dict[str, Any]], c3_gate: dict[str, Any],
) -> dict[str, Any]:
    nonfood_rows = _select(rows, cohort_type="nonfood_primary")
    return {
        "c1_mega_nonfood_vsp_posting": _evaluate_c1_mega_posting(rows),
        "c2_a5_fleet_passenger_median": _a5_gate(nonfood_rows, set(FLEET_A5_HULL_LABELS)),
        "c2_a5_explorer_passenger_median": _a5_gate(nonfood_rows, {EXPLORER_HULL_LABEL}),
        "c3_explorer_nonfood_takeoff_exact": c3_gate,
        "c4_isakbaeva_strict_temporal_cabinmate_sar": _evaluate_c4_isakbaeva(rows),
        "c5_sukhrie_conservation_and_ratio": _evaluate_c5_sukhrie(rows),
    }


def _safety_gates(rows: list[dict[str, Any]], arm_cells: dict[int, dict[str, Any]]) -> dict[str, Any]:
    return {
        "c6_pathogen_free_stoplight_zero_event_screen": _evaluate_c6_zero_event_screen(rows),
        "c7_vsp_731_live_audit": _evaluate_c7_vsp_731(arm_cells),
        "c8_galley_crew_segregation": _evaluate_c8_galley(rows),
    }


def evaluate_gates(cells: dict[int, dict[str, Any]]) -> dict[str, Any]:
    rows = _rows(cells)
    rows_by_arm = {
        arm["arm_id"]: _select(rows, arm_id=arm["arm_id"])
        for arm in ARMS
    }
    c3_family = _evaluate_c3_family(rows_by_arm)
    arms_out: dict[str, Any] = {}
    for arm in ARMS:
        arm_id = arm["arm_id"]
        arm_rows = rows_by_arm[arm_id]
        own_cells = _arm_cells(cells, arm_id)
        scientific = _scientific_gates(arm_rows, c3_family[arm_id])
        safety = _safety_gates(arm_rows, own_cells)
        all_scientific = all(gate["pass"] for gate in scientific.values())
        all_safety = all(gate["pass"] for gate in safety.values())
        arms_out[arm_id] = {
            "rows": len(arm_rows),
            "scientific": scientific,
            "safety": safety,
            "diagnostics": {
                "food_only_parity": _food_only_diagnostics(arm_rows),
                "expedition_reference": _expedition_diagnostics(arm_rows),
            },
            "all_scientific_pass": all_scientific,
            "all_safety_pass": all_safety,
            "all_eight_pass": all_scientific and all_safety,
        }
    return {
        "arms": arms_out,
        "c6_language_note": ZERO_EVENT_SCREEN_NOTE,
    }


def _arm_hull_table(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    table = []
    for arm in ARMS:
        arm_id = arm["arm_id"]
        for hull in sorted({row["hull_label"] for row in rows}):
            selected = _select(rows, arm_id=arm_id, hull_label=hull, cohort_type="nonfood_primary")
            table.append({
                "arm_id": arm_id,
                "hull_label": hull,
                "rows": len(selected),
                "posted_rows": _bool_count(selected, "vsp_posted"),
                "epidemic_took_off_count": _bool_count(selected, "epidemic_took_off"),
                "median_a5_posted": _median_finite([row.get("a5_posted") for row in selected]),
                "pooled_a5_posted": _pooled_a5_ratio([
                    row for row in selected if _pax_driven(row)
                ]),
            })
    return table


def reduce(input_dir: Path, output_dir: Path) -> dict[str, Any]:
    cells = load_artifacts(input_dir)
    errors = validate_complete(cells)
    if errors:
        raise ValueError("incomplete or invalid campaign artifacts: " + "; ".join(errors[:10]))
    csv_path = output_dir / "run_summary.csv"
    csv_sha = write_csv(cells, csv_path)
    rows = _rows(cells)
    payload = {
        "schema": GATE_SCHEMA,
        "campaign": CAMPAIGN_ID,
        "matrix_cells": len(MATRIX),
        "csv": {
            "path": str(csv_path),
            "sha256": csv_sha,
        },
        "gates": evaluate_gates(cells),
        "arm_hull_table": _arm_hull_table(rows),
    }
    json_path = output_dir / "gate_evaluation.json"
    json_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return payload


def validate_sample(
    cells: dict[int, dict[str, Any]],
    expected: int = len(MATRIX),
) -> list[str]:
    """Validate a non-empty smoke-sample subset without requiring full matrix coverage."""
    if not cells:
        return ["expected at least 1 cell artifact in smoke-sample mode, found 0"]
    errors: list[str] = []
    for index, payload in sorted(cells.items()):
        if not (0 <= index < expected):
            errors.append(f"matrix index {index} outside valid range 0..{expected - 1}")
            continue
        if payload.get("schema") != CELL_SCHEMA:
            errors.append(f"index {index} wrong cell schema {payload.get('schema')!r}")
        row = payload.get("row") or {}
        absent = [col for col in SCHEMA_COLUMNS if col not in row]
        if absent:
            errors.append(f"index {index} missing row columns {absent}")
        unexpected = [col for col in row if col not in SCHEMA_COLUMNS]
        if unexpected:
            errors.append(f"index {index} unexpected row columns {unexpected}")
        errors.extend(_coordinate_errors(index, payload))
        if row.get("recon_ok") is not True:
            errors.append(f"index {index} recon_ok is not true")
        if row.get("day5_cabinmate_or_scored") is not False:
            errors.append(f"index {index} day5_cabinmate_or_scored is not false")
        vsp_731 = _parse_nonneg_int(row.get("vsp_731_violations"))
        if vsp_731 is None:
            errors.append(f"index {index} vsp_731_violations missing or invalid")
        elif not _has_valid_vsp_731_audit_witness(
            payload, row, vsp_731, require_frozen_epochs=False,
        ):
            errors.append(f"index {index} missing or incomplete vsp_731_audit witness")
    return errors


def reduce_smoke_sample(input_dir: Path, output_dir: Path) -> dict[str, Any]:
    """Validate dry-run smoke-sample cell artifacts and emit a smoke receipt."""
    cells = load_artifacts(input_dir)
    errors = validate_sample(cells)
    if errors:
        raise ValueError("invalid smoke-sample campaign artifacts: " + "; ".join(errors[:10]))
    rows = _rows(cells)
    sampled_nonfood = _select(rows, cohort_type="nonfood_primary")
    sampled_hulls = sorted({str(row.get("hull_label")) for row in sampled_nonfood})
    per_hull_smoke_leaks = {
        hl: sum(
            1
            for row in _select(sampled_nonfood, hull_label=hl)
            if row.get("vsp_posted") is True and not _pax_driven(row)
        )
        for hl in sampled_hulls
    }
    smoke_c1_leaks = sum(per_hull_smoke_leaks.values())
    output_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema": GATE_SCHEMA,
        "mode": "smoke_sample",
        "campaign": CAMPAIGN_ID,
        "valid": True,
        "sample_cells": len(cells),
        "matrix_cells_total": len(MATRIX),
        "matrix_indexes": sorted(cells),
        "arms_present": sorted({str(row.get("arm_id")) for row in rows}),
        "hulls_present": sorted({str(row.get("hull_label")) for row in rows}),
        "all_recon_ok": all(row.get("recon_ok") is True for row in rows),
        "c1_smoke_sample": {
            "coverage_scope": "smoke_sample",
            "sample_rows_checked": len(sampled_nonfood),
            "hulls_sampled": sampled_hulls,
            "per_hull_crew_only_posting_leaks": per_hull_smoke_leaks,
            "crew_only_posting_leaks": smoke_c1_leaks,
        },
    }
    json_path = output_dir / "smoke_sample_receipt.json"
    json_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return payload


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument(
        "--smoke-sample",
        action="store_true",
        help="validate a dry-run smoke-sample subset without requiring full matrix completeness",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.smoke_sample:
        payload = reduce_smoke_sample(args.input_dir, args.output_dir)
        print(json.dumps({
            "schema": payload["schema"],
            "mode": payload["mode"],
            "sample_cells": payload["sample_cells"],
            "valid": payload["valid"],
        }))
        return 0
    payload = reduce(args.input_dir, args.output_dir)
    print(json.dumps({
        "schema": payload["schema"],
        "matrix_cells": payload["matrix_cells"],
        "csv_sha256": payload["csv"]["sha256"],
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

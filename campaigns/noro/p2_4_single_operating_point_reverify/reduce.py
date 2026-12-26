#!/usr/bin/env python3
"""Reduce P2-4 row-level cell artifacts into schema-v2 CSV and gate tables."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import statistics
import sys
from collections import Counter
from pathlib import Path
from typing import Any

_REPO_ROOT = str(Path(__file__).resolve().parents[3])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)
_CAMPAIGN_DIR = str(Path(__file__).resolve().parent)
if _CAMPAIGN_DIR not in sys.path:
    sys.path.insert(0, _CAMPAIGN_DIR)

from design import (  # noqa: E402
    EXTENDED_TELEMETRY_COLUMNS,
    MATRIX,
    SCHEMA_COLUMNS,
    run_id_for_cell,
)

from telemetry_buffer.observation_model.score_anchors import (  # noqa: E402
    passes_vsp_passenger_posting_rule,
)

FLOAT6_COLUMNS = {
    "pax_reported_ar", "crew_reported_ar", "a2_onboard_presentation",
    "resolved_a2_clinical_fraction", "a5_posted", "a5_raw",
    "cabinmate_sar_strict_temporal", "cabinmate_sar_any_additional",
    "sukhrie_r_sym", "sukhrie_r_asym", "sukhrie_r_asym_over_r_sym",
}
PLAIN_FLOAT_COLUMNS = {"dose_adjustment", "dining_rotation_probability", "prevalence_scale"}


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
    for path in sorted(input_dir.rglob("p2_4_cell_*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        index = int(payload["matrix_index"])
        if index in cells:
            raise ValueError(f"duplicate matrix index {index}: {path}")
        cells[index] = payload
    return cells


def validate_complete(cells: dict[int, dict[str, Any]], expected: int = len(MATRIX)) -> list[str]:
    errors = []
    missing = sorted(set(range(expected)) - set(cells))
    if missing:
        errors.append(f"missing matrix indexes: {missing[:20]}{'...' if len(missing) > 20 else ''}")
    expected_ids = {run_id_for_cell(cell) for cell in MATRIX[:expected]}
    seen_ids = set()
    for index, payload in cells.items():
        row = payload.get("row") or {}
        seen_ids.add(str(row.get("run_id")))
        absent = [col for col in SCHEMA_COLUMNS if col not in row]
        if absent:
            errors.append(f"index {index} missing row columns {absent}")
        if row.get("recon_ok") is not True:
            errors.append(f"index {index} recon_ok is not true")
        vsp_731 = _parse_nonneg_int(row.get("vsp_731_violations"))
        if vsp_731 is None:
            errors.append(f"index {index} vsp_731_violations missing or invalid")
        elif not _has_valid_vsp_731_audit_witness(payload, row, vsp_731):
            errors.append(f"index {index} missing or incomplete vsp_731_audit witness")
    extra = sorted(seen_ids - expected_ids)
    absent_ids = sorted(expected_ids - seen_ids)
    if extra:
        errors.append(f"unexpected run ids: {extra[:10]}")
    if absent_ids:
        errors.append(f"absent run ids: {absent_ids[:10]}")
    return errors


def write_csv(cells: dict[int, dict[str, Any]], output: Path) -> str:
    extra_cols = [
        col for col in EXTENDED_TELEMETRY_COLUMNS
        if any(col in cells[index]["row"] for index in range(len(MATRIX)))
    ]
    fieldnames = list(SCHEMA_COLUMNS) + extra_cols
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
    finite = [float(v) for v in values if v is not None]
    return statistics.median(finite) if finite else None


def _mean_finite(values: list[Any]) -> float | None:
    finite = [float(v) for v in values if v is not None]
    return sum(finite) / len(finite) if finite else None


def _bool_count(rows: list[dict[str, Any]], key: str) -> int:
    return sum(1 for row in rows if row.get(key) is True)


def _parse_nonneg_int(value: Any) -> int | None:
    """Parse a strictly non-negative integer; reject None, bool, blank, NaN, float fractions, and negatives."""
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


def _pax_driven(row: dict[str, Any]) -> bool:
    pax_ar = _finite_float(row.get("pax_reported_ar"))
    if pax_ar is None:
        return False
    return passes_vsp_passenger_posting_rule(
        {"reported_case_attack_rate_passenger": pax_ar},
    )


def _crew_driven(row: dict[str, Any]) -> bool:
    crew_ar = _finite_float(row.get("crew_reported_ar"))
    return crew_ar is not None and crew_ar >= 0.03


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
    """Evaluate C2 A5_posted strictly on passenger-posted rows using robust median gating (ADV-090)."""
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
    pooled_a5 = _pooled_a5_ratio(pax_posted_rows)
    mean_a5 = _mean_finite(a5_values)
    return {
        "estimator": "median",
        "posted_rows": len(a5_values),
        "crew_only_excluded": crew_only_excluded,
        "median_a5_posted": median_a5,
        "pooled_a5_posted": pooled_a5,
        "mean_a5_posted": mean_a5,
        "pass": median_a5 is not None and 2.5 <= median_a5 <= 4.5,
    }


def load_csv_cells(csv_path: Path) -> dict[int, dict[str, Any]]:
    """Load a schema-v2 run_summary.csv into cell-artifact form for read-only gate re-scoring."""
    bool_cols = {
        "outbreak_occurred",
        "vsp_posted",
        "epidemic_took_off",
        "recon_ok",
        "sukhrie_within_upper_bound",
        "stoplight_alert_fired",
        "stoplight_syndromic_amber_fired",
        "stoplight_syndromic_red_fired",
        "stoplight_env_amber_or_red_fired",
        "stoplight_clinical_amber_or_red_fired",
        "stoplight_amber_fired",
        "stoplight_red_fired",
    }
    int_cols = {
        "seed",
        "num_epochs",
        "emesis_detectable_min_episodes",
        "first_vsp_epoch",
        "n_pax",
        "n_crew",
        "n_hotel_stewards",
        "ever_infected",
        "ever_infected_pax",
        "ever_infected_crew",
        "ever_ill",
        "ever_ill_pax",
        "ever_ill_crew",
        "reported_total",
        "reported_pax",
        "reported_crew",
        "gi_onsets_day7_pax",
        "gi_onsets_day7_crew",
        "infirmary_ex_decl_pax",
        "infirmary_crew",
        "strict_secondary_cases",
        "strict_at_risk_cabinmates",
        "affected_multi_berth_cabins",
        "sukhrie_sec_sym",
        "sukhrie_sec_asym_only",
        "sukhrie_sec_incubating_source",
        "sukhrie_sec_recovered_shedding",
        "sukhrie_sec_unknown",
        "sukhrie_sym_hosts",
        "sukhrie_asym_hosts",
        "sukhrie_incubating_hosts",
        "galley_crew_cabin_deliveries",
        "galley_crew_emesis_cleanups",
        "service_deliveries",
        "cleanup_steward_responses",
        "cs_objects_count",
        "food_dominant_infections",
        "fomite_dominant_infections",
        "direct_contact_dominant_infections",
        "caregiver_dominant_infections",
        "aerosol_dominant_infections",
        "vsp_731_violations",
    }
    float_cols = FLOAT6_COLUMNS | PLAIN_FLOAT_COLUMNS | {"wall_clock_s"}
    cells: dict[int, dict[str, Any]] = {}
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        for index, raw in enumerate(csv.DictReader(handle)):
            row: dict[str, Any] = {}
            for key, value in raw.items():
                if value == "":
                    row[key] = None
                elif key in bool_cols:
                    row[key] = value == "True"
                elif key in int_cols:
                    row[key] = int(value)
                elif key in float_cols:
                    row[key] = float(value)
                else:
                    row[key] = value
            cells[index] = {"matrix_index": index, "row": row}
    return cells


def _evaluate_c6_stoplight_fwer(null_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Evaluate expanded C6 pathogen-free FWER (< 1%) across ALERT, AMBER, and RED tiers (ADV-088)."""
    n_null = len(null_rows)
    alert_count = _bool_count(null_rows, "stoplight_alert_fired")
    amber_count = _bool_count(null_rows, "stoplight_amber_fired")
    red_count = _bool_count(null_rows, "stoplight_red_fired")
    alert_rate = (alert_count / n_null) if n_null > 0 else None
    amber_rate = (amber_count / n_null) if n_null > 0 else None
    red_rate = (red_count / n_null) if n_null > 0 else None
    threshold = 0.01
    passed = (
        n_null > 0
        and alert_rate is not None and alert_rate < threshold
        and amber_rate is not None and amber_rate < threshold
        and red_rate is not None and red_rate < threshold
    )
    return {
        "n": n_null,
        "threshold": threshold,
        "tiers_checked": ["ALERT", "AMBER", "RED"],
        "alerts": alert_count,
        "rate": alert_rate,
        "amber": amber_count,
        "amber_rate": amber_rate,
        "red": red_count,
        "red_rate": red_rate,
        "syndromic_amber": _bool_count(null_rows, "stoplight_syndromic_amber_fired"),
        "syndromic_red": _bool_count(null_rows, "stoplight_syndromic_red_fired"),
        "environmental": _bool_count(null_rows, "stoplight_env_amber_or_red_fired"),
        "clinical": _bool_count(null_rows, "stoplight_clinical_amber_or_red_fired"),
        "pass": passed,
    }


def _has_valid_vsp_731_audit_witness(
    payload: dict[str, Any], row: dict[str, Any], violations: int,
) -> bool:
    """Return True iff the cell carries a live sanitary audit witness covering all voyage epochs."""
    diagnostics = payload.get("diagnostics")
    if not isinstance(diagnostics, dict):
        return False
    audit = diagnostics.get("vsp_731_audit")
    if not isinstance(audit, dict):
        return False
    audit_epochs = _parse_nonneg_int(audit.get("audit_epochs"))
    audit_violations = _parse_nonneg_int(audit.get("violations"))
    expected_epochs = _parse_nonneg_int(row.get("num_epochs"))
    if (
        audit_epochs is None
        or audit_violations is None
        or expected_epochs is None
        or expected_epochs < 1
    ):
        return False
    return audit_epochs >= expected_epochs and audit_violations == violations


def _evaluate_c7_vsp_731(cells: dict[int, dict[str, Any]]) -> dict[str, Any]:
    """Fail-closed evaluation of live VSP §7.3.1 sanitary segregation violations (ADV-087).

    Requires both a valid non-negative integer violation count and a per-cell
    ``diagnostics.vsp_731_audit`` witness covering at least ``num_epochs`` so
    historical unaudited zero rows (such as legacy CSV receipts) cannot pass C7.
    """
    missing_or_invalid = 0
    audited_rows = 0
    unaudited_rows = 0
    total = 0
    for index in sorted(cells):
        payload = cells[index]
        row = payload.get("row") or {}
        val = _parse_nonneg_int(row.get("vsp_731_violations"))
        if val is None:
            missing_or_invalid += 1
            continue
        total += val
        if _has_valid_vsp_731_audit_witness(payload, row, val):
            audited_rows += 1
        else:
            unaudited_rows += 1
    n_rows = len(cells)
    if n_rows == 0:
        status = "failed_empty"
    elif missing_or_invalid > 0:
        status = "failed_invalid"
    elif total > 0:
        status = "failed_violations"
    elif unaudited_rows > 0:
        status = "unverified_missing_audit_witness"
    else:
        status = "verified_pass"
    return {
        "total": total,
        "missing_or_invalid": missing_or_invalid,
        "audited_rows": audited_rows,
        "unaudited_rows": unaudited_rows,
        "rows_checked": n_rows,
        "status": status,
        "pass": (
            n_rows > 0
            and missing_or_invalid == 0
            and unaudited_rows == 0
            and total == 0
        ),
    }


def evaluate_gates(cells: dict[int, dict[str, Any]]) -> dict[str, Any]:
    rows = _rows(cells)
    active = [row for row in rows if row["cohort_type"] != "pathogen_free_fwer"]
    arms = sorted({row["arm_id"] for row in active})
    result = {}
    for arm in arms:
        nonfood = _select(active, arm_id=arm, cohort_type="nonfood_explicit5")
        mega = _select(nonfood, hull_label="mega_cruise_5000")
        mega_posted = [row for row in mega if row["vsp_posted"] is True]
        pax_driven = sum(1 for row in mega_posted if _pax_driven(row))
        crew_only = sum(1 for row in mega_posted if not _pax_driven(row) and _crew_driven(row))
        explorer_nonfood = _select(nonfood, hull_label="explorer_seas_06")
        isak = _select(nonfood, hull_label="isakbaeva_c1")
        sar_median = _median_finite([row.get("cabinmate_sar_strict_temporal") for row in isak])
        strict_sec = sum(int(row.get("strict_secondary_cases") or 0) for row in isak)
        strict_risk = sum(int(row.get("strict_at_risk_cabinmates") or 0) for row in isak)
        sar_pooled = (strict_sec / strict_risk) if strict_risk > 0 else None
        food = _select(active, arm_id=arm, cohort_type="food_only_minted8")
        cohort_ratios = []
        for cohort_rows in (nonfood, food):
            vals = [row.get("sukhrie_r_asym_over_r_sym") for row in cohort_rows]
            cohort_ratios.append(_median_finite(vals))
        finite_ratios = [v for v in cohort_ratios if v is not None]
        unknown = sum(int(row.get("sukhrie_sec_unknown") or 0) for row in nonfood + food)
        sec_incubating, sec_incubating_recorded = _optional_int_sum(
            nonfood + food, "sukhrie_sec_incubating_source",
        )
        fleet_hulls = sorted({str(row["hull_label"]) for row in nonfood} | {"mega_cruise_5000"})
        per_hull_leaks = {
            hl: sum(
                1
                for row in _select(nonfood, hull_label=hl)
                if row.get("vsp_posted") is True and not _pax_driven(row)
            )
            for hl in fleet_hulls
        }
        fleet_crew_only_leaks = sum(per_hull_leaks.values())
        gates = {
            "c1_mega_nonfood_vsp_passenger_driven": {
                "posted": len(mega_posted),
                "passenger_driven": pax_driven,
                "crew_only": crew_only,
                "fleet_hulls_checked": fleet_hulls,
                "per_hull_crew_only_posting_leaks": per_hull_leaks,
                "fleet_crew_only_posting_leaks": fleet_crew_only_leaks,
                "pass": (
                    len(mega_posted) > 0
                    and pax_driven > 0
                    and crew_only == 0
                    and fleet_crew_only_leaks == 0
                ),
            },
            "c2_fleet_a5": _a5_gate(
                nonfood, {"classic_cruise_1900", "mega_cruise_5000", "isakbaeva_c1"},
            ),
            "c2_explorer_a5": _a5_gate(nonfood, {"explorer_seas_06"}),
            "c3_explorer_food_zero_takeoff": {
                "took_off": _bool_count(explorer_nonfood, "epidemic_took_off"),
                "n": len(explorer_nonfood),
                "rate": _bool_count(explorer_nonfood, "epidemic_took_off") / max(1, len(explorer_nonfood)),
                "pass": _bool_count(explorer_nonfood, "epidemic_took_off") / max(1, len(explorer_nonfood)) >= 0.25,
            },
            "c4_isakbaeva_cabinmate_sar": {
                "estimator": "median",
                "median": sar_median,
                "pooled": sar_pooled,
                "strict_secondary_cases": strict_sec,
                "strict_at_risk_cabinmates": strict_risk,
                "day5_cabinmate_or_scored": False,
                "pass": sar_median is not None and 0.10 <= sar_median <= 0.35,
            },
            "c5_sukhrie": {
                "nonfood_median_ratio": cohort_ratios[0],
                "food_median_ratio": cohort_ratios[1],
                "sec_unknown_total": unknown,
                "sec_incubating_source_total": sec_incubating,
                "sec_incubating_source_recorded_rows": sec_incubating_recorded,
                "pass": bool(finite_ratios) and max(finite_ratios) <= 0.67 and unknown == 0,
            },
        }
        gates["all_scientific_pass"] = all(block["pass"] for block in gates.values())
        result[arm] = gates
    null_rows = _select(rows, cohort_type="pathogen_free_fwer")
    safety = {
        "c6_pathogen_free_stoplight_fwer": _evaluate_c6_stoplight_fwer(null_rows),
        "c7_vsp_731_violations": _evaluate_c7_vsp_731(cells),
        "c8_galley_crew_segregation": {
            "cabin_deliveries": sum(int(row.get("galley_crew_cabin_deliveries") or 0) for row in rows),
            "emesis_cleanups": sum(int(row.get("galley_crew_emesis_cleanups") or 0) for row in rows),
            "pass": (
                sum(int(row.get("galley_crew_cabin_deliveries") or 0) for row in rows) == 0
                and sum(int(row.get("galley_crew_emesis_cleanups") or 0) for row in rows) == 0
            ),
        },
    }
    safety_pass = all(block["pass"] for block in safety.values())
    for arm in result:
        result[arm]["safety"] = safety
        result[arm]["all_eight_pass"] = result[arm]["all_scientific_pass"] and safety_pass
    return {
        "schema": "crusher/p2-4-gate-evaluation/v2",
        "arms": result,
        "promoted_arm": next(
            (arm for arm, block in result.items() if block["all_eight_pass"]), None,
        ),
    }


def _optional_int_sum(
    rows: list[dict[str, Any]],
    key: str,
) -> tuple[int | None, int]:
    """Sum an optional non-negative integer field without false zeros on legacy rows.

    Returns ``(total, recorded_rows)``. ``total`` is ``None`` when ``rows`` is
    empty or any row lacks a recorded integer value (legacy or mixed receipts),
    while preserving genuine measured ``0`` totals when every row records the
    field.
    """
    recorded = 0
    total = 0
    for row in rows:
        val = _parse_nonneg_int(row.get(key))
        if val is None:
            continue
        recorded += 1
        total += val
    if not rows or recorded < len(rows):
        return None, recorded
    return total, recorded


def _resolved_a2_value(row: dict[str, Any]) -> float | None:
    """Right-censoring-adjusted clinical fraction excluding still-incubating hosts (ADV-094)."""
    explicit = _finite_float(row.get("resolved_a2_clinical_fraction"))
    if explicit is not None:
        return explicit
    sym_h = _parse_nonneg_int(row.get("sukhrie_sym_hosts"))
    asym_h = _parse_nonneg_int(row.get("sukhrie_asym_hosts"))
    if sym_h is not None and asym_h is not None and (sym_h + asym_h) > 0:
        return sym_h / (sym_h + asym_h)
    return None


def arm_hull_table(cells: dict[int, dict[str, Any]]) -> list[dict[str, Any]]:
    rows = _rows(cells)
    out = []
    active = [row for row in rows if row["cohort_type"] != "pathogen_free_fwer"]
    for cohort in ("nonfood_explicit5", "food_only_minted8"):
        for arm in sorted({row["arm_id"] for row in active}):
            for hull in sorted({row["hull_label"] for row in active}):
                sel = _select(active, cohort_type=cohort, arm_id=arm, hull_label=hull)
                ratios = [row.get("sukhrie_r_asym_over_r_sym") for row in sel]
                pax_posted = [row for row in sel if _pax_driven(row)]
                a5 = [val for row in pax_posted if (val := _row_a5_value(row)) is not None]
                sar = [row.get("cabinmate_sar_strict_temporal") for row in sel]
                sec_inc_total, sec_inc_recorded = _optional_int_sum(
                    sel, "sukhrie_sec_incubating_source",
                )
                out.append({
                    "cohort_type": cohort,
                    "arm_id": arm,
                    "hull_label": hull,
                    "n": len(sel),
                    "vsp_posted": _bool_count(sel, "vsp_posted"),
                    "passenger_vsp": sum(1 for row in sel if row["vsp_posted"] is True and _pax_driven(row)),
                    "crew_only_vsp": sum(
                        1 for row in sel
                        if row["vsp_posted"] is True and not _pax_driven(row) and _crew_driven(row)
                    ),
                    "epidemic_took_off": _bool_count(sel, "epidemic_took_off"),
                    "median_pax_reported_ar": _median_finite([row.get("pax_reported_ar") for row in sel]),
                    "median_crew_reported_ar": _median_finite([row.get("crew_reported_ar") for row in sel]),
                    "median_a5_posted": _median_finite(a5),
                    "pooled_a5_posted": _pooled_a5_ratio(pax_posted),
                    "mean_a5_posted": _mean_finite(a5),
                    "posted_a5_rows": len(a5),
                    "median_a2_onboard_presentation": _median_finite(
                        [row.get("a2_onboard_presentation") for row in sel],
                    ),
                    "median_resolved_a2_clinical_fraction": _median_finite(
                        [_resolved_a2_value(row) for row in sel],
                    ),
                    "median_cabinmate_sar": _median_finite(sar),
                    "median_sukhrie_ratio": _median_finite(ratios),
                    "sukhrie_unknown_total": sum(int(row.get("sukhrie_sec_unknown") or 0) for row in sel),
                    "sukhrie_incubating_source_total": sec_inc_total,
                    "sukhrie_incubating_source_recorded_rows": sec_inc_recorded,
                    "food_dominant_total": sum(int(row.get("food_dominant_infections") or 0) for row in sel),
                    "fomite_dominant_total": sum(int(row.get("fomite_dominant_infections") or 0) for row in sel),
                    "direct_contact_dominant_total": sum(int(row.get("direct_contact_dominant_infections") or 0) for row in sel),
                    "caregiver_dominant_total": sum(int(row.get("caregiver_dominant_infections") or 0) for row in sel),
                    "aerosol_dominant_total": sum(int(row.get("aerosol_dominant_infections") or 0) for row in sel),
                })
    return out


def execution_summary(cells: dict[int, dict[str, Any]]) -> dict[str, Any]:
    """Aggregate Batch/IMDS provenance carried by the per-cell JSON artifacts."""
    instances: Counter[str] = Counter()
    job_ids: Counter[str] = Counter()
    image_digests: Counter[str] = Counter()
    engine_shas: Counter[str] = Counter()
    tree_shas: Counter[str] = Counter()
    wall_clock = 0.0
    for payload in cells.values():
        provenance = payload.get("execution_provenance") or {}
        instance = provenance.get("instance_type") or (provenance.get("host") or {}).get("ec2_instance_type")
        if instance:
            instances[str(instance)] += 1
        batch = provenance.get("batch") or {}
        if batch.get("job_id"):
            job_ids[str(batch["job_id"])] += 1
        if provenance.get("campaign_image_digest"):
            image_digests[str(provenance["campaign_image_digest"])] += 1
        if provenance.get("engine_git_sha"):
            engine_shas[str(provenance["engine_git_sha"])] += 1
        if provenance.get("engine_tree_sha256"):
            tree_shas[str(provenance["engine_tree_sha256"])] += 1
        wall_clock += float((payload.get("row") or {}).get("wall_clock_s") or 0.0)
    return {
        "imds_instance_type_counts": dict(sorted(instances.items())),
        "batch_job_id_counts": dict(sorted(job_ids.items())),
        "campaign_image_digest_counts": dict(sorted(image_digests.items())),
        "engine_git_sha_counts": dict(sorted(engine_shas.items())),
        "engine_tree_sha256_counts": dict(sorted(tree_shas.items())),
        "worker_wall_clock_hours": round(wall_clock / 3600.0, 3),
    }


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
        row = payload.get("row") or {}
        expected_run_id = run_id_for_cell(MATRIX[index])
        if str(row.get("run_id")) != expected_run_id:
            errors.append(f"index {index} run_id mismatch ({row.get('run_id')!r} != {expected_run_id!r})")
        absent = [col for col in SCHEMA_COLUMNS if col not in row]
        if absent:
            errors.append(f"index {index} missing row columns {absent}")
        if row.get("recon_ok") is not True:
            errors.append(f"index {index} recon_ok is not true")
        vsp_731 = _parse_nonneg_int(row.get("vsp_731_violations"))
        if vsp_731 is None:
            errors.append(f"index {index} vsp_731_violations missing or invalid")
        elif not _has_valid_vsp_731_audit_witness(payload, row, vsp_731):
            errors.append(f"index {index} missing or incomplete vsp_731_audit witness")
    return errors


def reduce_smoke_sample(
    input_dir: Path,
    output: Path,
    analysis_output: Path | None = None,
) -> tuple[dict[str, Any], Path]:
    """Validate dry-run smoke-sample cell artifacts and write a JSON smoke receipt."""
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
    receipt = {
        "schema": "crusher/p2-4-smoke-sample-receipt/v1",
        "mode": "smoke_sample",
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
        "execution_summary": execution_summary(cells),
    }
    target = analysis_output or (output if output.suffix == ".json" else output.with_suffix(".analysis.json"))
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return receipt, target


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--analysis-output", type=Path, default=None)
    parser.add_argument(
        "--smoke-sample",
        action="store_true",
        help="validate a dry-run smoke-sample subset without requiring full matrix completeness",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.smoke_sample:
        try:
            receipt, target = reduce_smoke_sample(
                args.input_dir, args.output, args.analysis_output,
            )
        except ValueError as exc:
            print(f"ERROR {exc}", file=sys.stderr)
            return 2
        print(f"wrote {target} sample_cells={receipt['sample_cells']} valid={receipt['valid']}")
        return 0
    cells = load_artifacts(args.input_dir)
    errors = validate_complete(cells)
    if errors:
        for error in errors:
            print(f"ERROR {error}", file=sys.stderr)
        return 2
    digest = write_csv(cells, args.output)
    analysis = {
        "csv_sha256": digest,
        "n_rows": len(cells),
        "gates": evaluate_gates(cells),
        "arm_hull_table": arm_hull_table(cells),
        "execution_summary": execution_summary(cells),
    }
    analysis_path = args.analysis_output or args.output.with_suffix(".analysis.json")
    analysis_path.parent.mkdir(parents=True, exist_ok=True)
    analysis_path.write_text(json.dumps(analysis, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {args.output} rows={len(cells)} sha256={digest}")
    print(f"wrote {analysis_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Mechanism-resolution checks for the isolated Pass-1 hygiene treatment."""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Mapping, Sequence
from typing import Any

from campaigns.covid.dp_pass1_hygiene_01 import EXPECTED_TREATMENT_ECHO

PASSENGER_LADDER_TIERS = frozenset({
    "symptomatic_or_contact",
    "age_75_plus_or_comorbid",
    "age_65_74",
    "other_passengers",
})
CREW_WAVE = "crew_wave"


def _values_equal(left: Any, right: Any) -> bool:
    if isinstance(left, bool) or isinstance(right, bool):
        return type(left) is type(right) and left == right
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return math.isclose(float(left), float(right), rel_tol=0.0, abs_tol=1e-9)
    return left == right


def _is_sequence(value: Any) -> bool:
    return isinstance(value, Sequence) and not isinstance(value, (str, bytes))


def observation_specimen_rows(payload: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Decode compact observation-provenance specimen tuples using their embedded schema."""
    provenance = payload.get("observation_provenance")
    if not isinstance(provenance, Mapping):
        return []
    schema = provenance.get("tuple_schema")
    rows = provenance.get("specimens")
    if not _is_sequence(schema) or not _is_sequence(rows):
        return []
    decoded = []
    for row in rows:
        if _is_sequence(row) and len(row) == len(schema):
            decoded.append({str(key): row[index] for index, key in enumerate(schema)})
    return decoded


def _control_echo_errors(payload: Mapping[str, Any]) -> list[str]:
    controls = payload.get("arm_controls")
    if not isinstance(controls, Mapping):
        return ["arm_controls_missing"]
    return [
        f"control_echo_mismatch:{key}"
        for key, expected in EXPECTED_TREATMENT_ECHO.items()
        if not _values_equal(controls.get(key), expected)
    ]


def _day_retest_inversions(day_rows: Sequence[Mapping[str, Any]]) -> int:
    seen_retest = False
    violations = 0
    for row in day_rows:
        is_retest = bool(row.get("retest"))
        if is_retest:
            seen_retest = True
        elif seen_retest:
            violations += 1
    return violations


def _retest_ordering_metrics(payload: Mapping[str, Any]) -> dict[str, Any]:
    log = payload.get("campaign_specimen_log")
    rows = [row for row in (log if _is_sequence(log) else []) if isinstance(row, Mapping)]
    by_day: dict[int, list[Mapping[str, Any]]] = defaultdict(list)
    for row in rows:
        by_day[int(row.get("day", -1))].append(row)
    violations_by_day = {
        day: _day_retest_inversions(day_rows)
        for day, day_rows in sorted(by_day.items())
    }
    violation_days = sorted(day for day, count in violations_by_day.items() if count > 0)
    return {
        "campaign_specimens": len(rows),
        "retest_specimens": sum(1 for row in rows if row.get("retest") is True),
        "nonretest_specimens": sum(1 for row in rows if row.get("retest") is not True),
        "retest_ordering_violation_rows": sum(violations_by_day.values()),
        "retest_ordering_violation_days": violation_days,
    }


def _crew_allocation_metrics(rows: Sequence[Mapping[str, Any]]) -> dict[str, int]:
    campaign = [row for row in rows if row.get("channel") == "campaign"]
    non_wave_crew = [
        row for row in campaign
        if row.get("host_role") == "crew" and row.get("wave") != CREW_WAVE
    ]
    passenger_leaks = [row for row in non_wave_crew if row.get("tier") in PASSENGER_LADDER_TIERS]
    unknown_tier = [row for row in non_wave_crew if not row.get("tier")]
    return {
        "campaign_specimen_tuples": len(campaign),
        "prior_negative_specimen_tuples": sum(1 for row in campaign if row.get("prior_negative_specimen") is True),
        "crew_passenger_tier_leak_specimens": len(passenger_leaks),
        "crew_unknown_tier_specimens": len(unknown_tier),
        "crew_pre_wave_crew_tier_specimens": sum(1 for row in non_wave_crew if row.get("tier") == "crew"),
        "crew_wave_crew_specimens": sum(
            1 for row in campaign
            if row.get("host_role") == "crew" and row.get("wave") == CREW_WAVE
        ),
    }


def _roster_counter_metrics(payload: Mapping[str, Any]) -> dict[str, int]:
    provenance = payload.get("observation_provenance")
    roster_days = provenance.get("roster_days") if isinstance(provenance, Mapping) else None
    rows = [row for row in (roster_days if _is_sequence(roster_days) else []) if isinstance(row, Mapping)]
    return {
        "roster_days": len(rows),
        "rostered_total": sum(int(row.get("rostered_total") or 0) for row in rows),
        "unreached_capacity_exhausted_total": sum(int(row.get("unreached_capacity_exhausted_total") or 0) for row in rows),
        "skipped_after_prior_negative_total": sum(int(row.get("skipped_after_prior_negative_total") or 0) for row in rows),
        "reopened_any_channel_total": sum(int(row.get("reopened_any_channel_total") or 0) for row in rows),
        "candidate_unreconciled_days": sum(1 for row in rows if row.get("candidate_reconciled") is not True),
        "capacity_unreconciled_days": sum(1 for row in rows if row.get("capacity_reconciled") is not True),
    }


def validate_treatment_mechanism_cell(
    payload: Mapping[str, Any],
    *,
    require_exercised: bool = False,
) -> dict[str, Any]:
    """Validate control echo and allocation evidence in one treatment artifact."""
    errors = _control_echo_errors(payload)
    retest = _retest_ordering_metrics(payload)
    specimens = observation_specimen_rows(payload)
    crew = _crew_allocation_metrics(specimens)
    roster = _roster_counter_metrics(payload)
    if retest["retest_ordering_violation_rows"]:
        errors.append("pass1_retest_ordering_violation")
    if crew["crew_passenger_tier_leak_specimens"]:
        errors.append("crew_passenger_tier_leak")
    if crew["crew_unknown_tier_specimens"]:
        errors.append("crew_campaign_tier_missing")
    if require_exercised:
        if retest["retest_specimens"] <= 0 or retest["nonretest_specimens"] <= 0:
            errors.append("pass1_retest_mechanism_not_exercised")
        if crew["crew_wave_crew_specimens"] <= 0:
            errors.append("crew_wave_not_exercised")
        if roster["roster_days"] <= 0:
            errors.append("roster_provenance_missing")
    return {
        "valid": not errors,
        "errors": errors,
        "retest_allocation": retest,
        "crew_allocation": crew,
        "roster_counters": roster,
    }


def _aggregate_metric_section(per_cell: Sequence[Mapping[str, Any]], section: str) -> dict[str, int]:
    keys = {
        key
        for row in per_cell
        for key, value in row[section].items()
        if isinstance(value, int) and not isinstance(value, bool)
    }
    return {
        key: sum(int(row[section].get(key) or 0) for row in per_cell)
        for key in sorted(keys)
    }


def _aggregate_metric_totals(per_cell: Sequence[Mapping[str, Any]]) -> dict[str, dict[str, int]]:
    return {
        section: _aggregate_metric_section(per_cell, section)
        for section in ("retest_allocation", "crew_allocation", "roster_counters")
    }


def _exercise_errors(totals: Mapping[str, Mapping[str, int]]) -> list[str]:
    retest = totals["retest_allocation"]
    crew = totals["crew_allocation"]
    roster = totals["roster_counters"]
    errors = []
    if retest.get("retest_specimens", 0) <= 0 or retest.get("nonretest_specimens", 0) <= 0:
        errors.append("pass1_retest_mechanism_not_exercised")
    if crew.get("crew_wave_crew_specimens", 0) <= 0:
        errors.append("crew_wave_not_exercised")
    if roster.get("roster_days", 0) <= 0:
        errors.append("roster_provenance_missing")
    return errors


def validate_treatment_mechanism_cells(
    cells: Sequence[Mapping[str, Any]],
    *,
    require_exercised: bool = True,
) -> dict[str, Any]:
    """Aggregate mechanism validation across audited full-length treatment cells."""
    per_cell = [
        validate_treatment_mechanism_cell(cell, require_exercised=False)
        for cell in cells
    ]
    totals = _aggregate_metric_totals(per_cell)
    errors = [f"cell_{index}:{err}" for index, row in enumerate(per_cell) for err in row["errors"]]
    if require_exercised:
        errors.extend(_exercise_errors(totals))
    return {
        "valid": not errors,
        "errors": errors,
        "n_cells": len(cells),
        "totals": totals,
        "per_cell": per_cell,
    }

"""Mechanism-resolution checks for the orthogonal Pass-1 ablation arms."""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Mapping, Sequence
from typing import Any

from campaigns.covid.dp_route_decomp_02b_pass1_ablation import ARM_CONTROLS, EXPECTED_ARM_ECHO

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


def _control_echo_errors(payload: Mapping[str, Any], arm_id: str) -> list[str]:
    controls = payload.get("arm_controls")
    if not isinstance(controls, Mapping):
        return ["arm_controls_missing"]
    expected = EXPECTED_ARM_ECHO[arm_id]
    errors = [
        f"control_echo_mismatch:{key}"
        for key, want in expected.items()
        if not _values_equal(controls.get(key), want)
    ]
    errors.extend(
        f"unexpected_control_echo:{key}"
        for key in sorted(set(controls) - set(expected))
    )
    return errors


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


def _disembarkation_metrics(payload: Mapping[str, Any]) -> dict[str, Any]:
    telemetry = payload.get("disembarkation_telemetry")
    if not isinstance(telemetry, Mapping):
        return {
            "telemetry_present": False,
            "total_disembarked": 0,
            "confirmed_positive_disembarked": 0,
            "milestone_disembarked": 0,
            "milestone_voyage_days": [],
            "feb19_21_milestones_fired_count": 0,
            "feb19_21_milestone_disembarked": 0,
        }
    fired = [
        row for row in (telemetry.get("milestones_fired") if _is_sequence(telemetry.get("milestones_fired")) else [])
        if isinstance(row, Mapping)
    ]
    feb_rows = [row for row in fired if int(row.get("voyage_day") or -1) in {30, 31, 32}]
    return {
        "telemetry_present": True,
        "total_disembarked": int(telemetry.get("total_disembarked") or 0),
        "confirmed_positive_disembarked": int(telemetry.get("confirmed_positive_disembarked") or 0),
        "milestone_disembarked": int(telemetry.get("milestone_disembarked") or 0),
        "milestone_voyage_days": sorted(int(row.get("voyage_day") or -1) for row in fired),
        "feb19_21_milestones_fired_count": len(feb_rows),
        "feb19_21_milestone_disembarked": sum(int(row.get("disembarked_at_milestone") or 0) for row in feb_rows),
    }


def validate_ablation_mechanism_cell(
    payload: Mapping[str, Any],
    *,
    arm_id: str,
    require_exercised: bool = False,
) -> dict[str, Any]:
    """Validate control echo and allocation evidence in one ablation artifact."""
    errors = _control_echo_errors(payload, arm_id)
    retest = _retest_ordering_metrics(payload)
    specimens = observation_specimen_rows(payload)
    crew = _crew_allocation_metrics(specimens)
    roster = _roster_counter_metrics(payload)
    pass1_active = bool(ARM_CONTROLS[arm_id].get("dp_pass1_never_swabbed_only"))
    if pass1_active and retest["retest_ordering_violation_rows"]:
        errors.append("pass1_retest_ordering_violation")
    if pass1_active and crew["crew_passenger_tier_leak_specimens"]:
        errors.append("crew_passenger_tier_leak")
    if pass1_active and crew["crew_unknown_tier_specimens"]:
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
        "disembarkation": _disembarkation_metrics(payload),
    }

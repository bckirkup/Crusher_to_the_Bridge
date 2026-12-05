#!/usr/bin/env python3
"""Frozen factorial reduction for DP-UNION-02-ELIG-EXPAND-01."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path
from statistics import median
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from campaigns.covid.dp_union_02_elig_expand_01 import validate as validation_gate  # noqa: E402
from campaigns.covid.dp_union_02_reach_01 import readout as reach_readout  # noqa: E402
from crusher_labs.canonical_json import strict_json_loads  # noqa: E402
from crusher_labs.specimen_provenance import UNREPORTED_CAPACITY_DAY  # noqa: E402

READOUT_ID = "DP-UNION-02-ELIG-EXPAND-01"
FROZEN_THETA = 1000000000.0
FROZEN_SEEDS = [20200208, 20200213, 20200302, 20200320, 20200321]
ARM_IDS = list(validation_gate.ARM_IDS)
REPLICA_CPU_FAMILY = {0: "c6i", 1: "c7i", 2: "c7a"}
CPU_COMPUTE_ENVIRONMENT = dict(validation_gate.CPU_ENVIRONMENT)
CPU_JOB_QUEUE = dict(validation_gate.CPU_QUEUE)
CPU_INSTANCE = dict(validation_gate.CPU_INSTANCE)
CPU_MARKER = dict(validation_gate.CPU_MARKER)
PRIMARY_DAY_MAX = 31
FINAL_ONBOARD_DAY_MAX = 34
MATERIALITY = Fraction(1, 10)
ARTIFACT_SIZE_GATE_BYTES = 20 * 1024 * 1024
CELL_RE = re.compile(
    r"cell_t1e9_s(?P<seed>20\d{6})_r(?P<replica>[012])_"
    r"(?P<cpu>c6i|c7i|c7a)_(?P<arm>record_control|elig_all_pubcap|"
    r"pubtier_cap_ceiling|elig_all_cap_ceiling)\.json$",
)
VALIDATION_RE = re.compile(
    r"validation_t1e9_s20200208_(?P<cpu>c6i|c7i|c7a)_report\.json$",
)
FAILURE_CLASSES = (
    "ok", "infrastructure_retry_then_ok", "oom", "timeout", "worker_error",
    "artifact_missing", "artifact_identity_failure", "wrong_or_unverified_stratum",
    "trajectory_divergence", "control_oracle_mismatch", "reconciliation_invalid",
    "other_infrastructure_failure",
)


def _failure_class(failures: list[str]) -> str:
    if not failures:
        return "ok"
    text = "\n".join(failures)
    if "artifact_missing" in text:
        return "artifact_missing"
    if "worker_error" in text or "worker_returncode" in text:
        return "worker_error"
    if "oom" in text.lower() or "outofmemory" in text.lower():
        return "oom"
    if "timeout" in text.lower():
        return "timeout"
    if "trajectory_divergence" in text or "physical_trajectory_mismatch" in text:
        return "trajectory_divergence"
    if "control_oracle" in text:
        return "control_oracle_mismatch"
    if "wrong_or_unverified_stratum" in text or "cpu_" in text or "invalid_cell_in_stratum" in text:
        return "wrong_or_unverified_stratum"
    if (
        "artifact_identity_failure" in text
        or "duplicate_cell_identity" in text
        or "seed_not_frozen" in text
    ):
        return "artifact_identity_failure"
    if (
        "reconciliation" in text
        or "artifact_not_strict_json" in text
        or "artifact_not_compact_json" in text
        or "artifact_over_20mib" in text
    ):
        return "reconciliation_invalid"
    return "other_infrastructure_failure"


CONTRASTS = {
    "operational_eligibility_effect": ("elig_all_pubcap", "record_control"),
    "capacity_only_effect": ("pubtier_cap_ceiling", "record_control"),
    "eligibility_when_capacity_nonbinding": ("elig_all_cap_ceiling", "pubtier_cap_ceiling"),
    "joint_effect": ("elig_all_cap_ceiling", "record_control"),
    "capacity_attenuation_of_expanded_eligibility": ("elig_all_cap_ceiling", "elig_all_pubcap"),
}


def _theta_label() -> str:
    return "t1e9"


def _expected_identity(seed: int, replica: int, arm_id: str) -> str:
    cpu = REPLICA_CPU_FAMILY[replica]
    return f"{_theta_label()}/s{seed}/r{replica}/{cpu}/{arm_id}"


def _expected_identities() -> list[str]:
    return [
        _expected_identity(seed, replica, arm_id)
        for seed in FROZEN_SEEDS
        for replica in sorted(REPLICA_CPU_FAMILY)
        for arm_id in ARM_IDS
    ]


def _path_identity(path: Path) -> str | None:
    match = CELL_RE.search(path.name)
    if not match:
        return None
    return (
        f"{_theta_label()}/s{match.group('seed')}/r{match.group('replica')}/"
        f"{match.group('cpu')}/{match.group('arm')}"
    )


def _records(payload: dict[str, Any]) -> list[dict[str, Any]]:
    return reach_readout._specimen_records(payload)


def _host_days(payload: dict[str, Any]) -> list[dict[str, Any]]:
    return reach_readout._host_day_records(payload)


def _infected_hosts(payload: dict[str, Any]) -> dict[int, dict[str, Any]]:
    return reach_readout._infected_hosts(payload)


def _starved_control_ids(control: dict[str, Any]) -> list[int]:
    return list(reach_readout._direct_waterfall(control)["starved_host_ids"])


def _specimen_index(rows: list[dict[str, Any]]) -> dict[str, Any]:
    campaign_by_host: dict[int, list[dict[str, Any]]] = defaultdict(list)
    positive_hosts = {"campaign": set(), "passive": set(), "any": set()}
    first_positive: dict[int, dict[str, Any]] = {}
    for row in rows:
        try:
            host_id = int(row["host_id"])
            day = int(row["simulated_day"])
        except (KeyError, TypeError, ValueError):
            continue
        if row.get("channel") == "campaign" and day <= PRIMARY_DAY_MAX:
            campaign_by_host[host_id].append(row)
        if row.get("assay_positive") is True and day <= PRIMARY_DAY_MAX:
            positive_hosts["any"].add(host_id)
            positive_hosts["campaign" if row.get("channel") == "campaign" else "passive"].add(host_id)
            current = first_positive.get(host_id)
            if current is None or day < int(current["simulated_day"]):
                first_positive[host_id] = row
    return {
        "campaign_by_host": campaign_by_host,
        "positive_hosts": positive_hosts,
        "first_positive": first_positive,
    }


def _infected_campaign_rows_indexed(
    index: dict[str, Any], host_id: int, day_max: int = PRIMARY_DAY_MAX,
) -> list[dict[str, Any]]:
    return [
        row for row in index["campaign_by_host"].get(host_id, [])
        if int(row["simulated_day"]) <= day_max
        and row.get("infection_status") == "infected"
    ]


def _campaign_rows(
    rows: list[dict[str, Any]], host_id: int, day_max: int = PRIMARY_DAY_MAX,
) -> list[dict[str, Any]]:
    return [
        row for row in rows
        if int(row["host_id"]) == host_id
        and row.get("channel") == "campaign"
        and int(row["simulated_day"]) <= day_max
    ]


def _infected_campaign_rows(
    rows: list[dict[str, Any]], host_id: int, day_max: int = PRIMARY_DAY_MAX,
) -> list[dict[str, Any]]:
    return [
        row for row in _campaign_rows(rows, host_id, day_max)
        if row.get("infection_status") == "infected"
    ]


def _positive_infected_campaign_rows(
    rows: list[dict[str, Any]], host_id: int, day_max: int = PRIMARY_DAY_MAX,
) -> list[dict[str, Any]]:
    return [
        row for row in _infected_campaign_rows(rows, host_id, day_max)
        if row.get("assay_positive") is True
    ]


def _share_fraction(count: int, total: int) -> Fraction | None:
    return Fraction(count, total) if total else None


def _float_or_none(value: Fraction | float | None) -> float | None:
    return None if value is None else float(value)


def _age_band(age: Any) -> str:
    if not isinstance(age, int) or age < 0:
        return "unknown"
    if age <= 3:
        return "0-3"
    if age <= 7:
        return "4-7"
    if age <= 13:
        return "8-13"
    return "14+"


def _sensitivity_band(value: Any) -> str:
    if not isinstance(value, (int, float)):
        return "unknown"
    if value < 0.5:
        return "<0.5"
    if value < 0.8:
        return "0.5-<0.8"
    return ">=0.8"


def _false_negative_details(rows: list[dict[str, Any]]) -> dict[str, Any]:
    first = min(rows, key=lambda row: int(row["simulated_day"]))
    age = first.get("days_since_infection_at_draw")
    sensitivity = first.get("declared_assay_sensitivity_at_age")
    return {
        "infected_campaign_specimens": len(rows),
        "first_infection_age_at_draw": age,
        "first_declared_assay_sensitivity_at_age": sensitivity,
        "first_infection_age_band": _age_band(age),
        "first_declared_sensitivity_band": _sensitivity_band(sensitivity),
    }


def _first_opportunity_distribution(
    payload: dict[str, Any], target_ids: list[int],
) -> dict[str, Any]:
    rows = _host_days(payload)
    rows_by_host: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        try:
            rows_by_host[int(row["host_id"])].append(row)
        except (KeyError, TypeError, ValueError):
            continue
    hosts = _infected_hosts(payload)
    counts: Counter[str] = Counter()
    per_host = {}
    for host_id in target_ids:
        acquisition_epoch = int(hosts[host_id]["acquisition_epoch"])
        host_rows = [
            row for row in rows_by_host.get(host_id, [])
            if int(row["infection_acquisition_epoch"]) == acquisition_epoch
            and int(row["simulated_day"]) <= PRIMARY_DAY_MAX
        ]
        reported = [
            row for row in host_rows if row.get("disposition") != UNREPORTED_CAPACITY_DAY
        ]
        if reported:
            first = min(reported, key=lambda row: int(row["simulated_day"]))
            state = str(first["disposition"])
        elif host_rows:
            state = "unreported_capacity_only"
        else:
            state = "no_scheduled_campaign_infected_day"
        counts[state] += 1
        per_host[str(host_id)] = state
    total = len(target_ids)
    return {
        "counts": dict(sorted(counts.items())),
        "shares": {
            key: _float_or_none(_share_fraction(value, total))
            for key, value in sorted(counts.items())
        },
        "host_states": per_host,
    }


def _cohort_roster_disposition_summary(
    payload: dict[str, Any], target_ids: list[int],
) -> dict[str, Any]:
    """Cohort-specific roster dispositions through day 31."""
    rows = _host_days(payload)
    rows_by_host: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        try:
            rows_by_host[int(row["host_id"])].append(row)
        except (KeyError, TypeError, ValueError):
            continue
    hosts = _infected_hosts(payload)
    host_day_counts: Counter[str] = Counter()
    hosts_ever: dict[str, set[int]] = defaultdict(set)
    first_reported: Counter[str] = Counter()
    last_reported: Counter[str] = Counter()
    for host_id in target_ids:
        acquisition_epoch = int(hosts[host_id]["acquisition_epoch"])
        host_rows = [
            row for row in rows_by_host.get(host_id, [])
            if int(row["infection_acquisition_epoch"]) == acquisition_epoch
            and int(row["simulated_day"]) <= PRIMARY_DAY_MAX
        ]
        for row in host_rows:
            disposition = str(row["disposition"])
            host_day_counts[disposition] += 1
            hosts_ever[disposition].add(host_id)
        reported = [
            row for row in host_rows if row.get("disposition") != UNREPORTED_CAPACITY_DAY
        ]
        if reported:
            ordered = sorted(reported, key=lambda row: int(row["simulated_day"]))
            first_reported[str(ordered[0]["disposition"])] += 1
            last_reported[str(ordered[-1]["disposition"])] += 1
    return {
        "host_day_counts": dict(sorted(host_day_counts.items())),
        "distinct_hosts_ever": {
            key: len(hosts_ever[key]) for key in sorted(hosts_ever)
        },
        "distinct_hosts_first_reported": dict(sorted(first_reported.items())),
        "distinct_hosts_last_reported": dict(sorted(last_reported.items())),
    }


def _specimen_count_shifts(rows: list[dict[str, Any]]) -> dict[str, Any]:
    dimensions = {
        "tier": Counter(), "wave": Counter(), "indication": Counter(),
        "retest_status": Counter(), "infection_status": Counter(), "host_role": Counter(),
    }
    for row in rows:
        dimensions["tier"][str(row.get("tier") or "")] += 1
        dimensions["wave"][str(row.get("wave") or "")] += 1
        dimensions["indication"][str(row.get("indication") or "")] += 1
        dimensions["retest_status"][
            "retest_after_negative" if row.get("prior_negative_specimen") else "first_specimen"
        ] += 1
        dimensions["infection_status"][str(row.get("infection_status") or "")] += 1
        dimensions["host_role"][str(row.get("host_role") or "")] += 1
    return {
        name: dict(sorted(counter.items())) for name, counter in dimensions.items()
    }


def _specimen_volume_counts(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def through(day_max: int) -> dict[str, int]:
        window = [row for row in rows if int(row["simulated_day"]) <= day_max]
        return {
            "campaign_specimens": len([row for row in window if row.get("channel") == "campaign"]),
            "passive_specimens": len([row for row in window if row.get("channel") != "campaign"]),
            "total_specimens": len(window),
            "retest_specimens": len([row for row in window if row.get("prior_negative_specimen") is True]),
        }

    return {
        "through_day31": through(PRIMARY_DAY_MAX),
        "through_final_onboard_day": through(FINAL_ONBOARD_DAY_MAX),
    }


def _positive_unit_counts(rows: list[dict[str, Any]], day_max: int) -> dict[str, Any]:
    window = [row for row in rows if int(row["simulated_day"]) <= day_max]
    positive = [row for row in window if row.get("assay_positive") is True]

    def units(selected: list[dict[str, Any]]) -> dict[str, int]:
        return {
            "positive_specimens": len(selected),
            "distinct_positive_hosts": len({int(row["host_id"]) for row in selected}),
        }

    first_positive_by_host: dict[int, dict[str, Any]] = {}
    for row in sorted(positive, key=lambda item: (int(item["host_id"]), int(item["simulated_day"]))):
        first_positive_by_host.setdefault(int(row["host_id"]), row)
    return {
        "campaign": units([row for row in positive if row.get("channel") == "campaign"]),
        "passive": units([row for row in positive if row.get("channel") != "campaign"]),
        "total": units(positive),
        "retest": units([row for row in positive if row.get("prior_negative_specimen") is True]),
        "first_specimen": units([
            row for row in positive if row.get("prior_negative_specimen") is not True
        ]),
        "first_positive_specimen": units(list(first_positive_by_host.values())),
    }


def _roster_day_summary(payload: dict[str, Any]) -> list[dict[str, Any]]:
    rows = (payload.get("observation_provenance") or {}).get("roster_days") or []
    keys = (
        "day", "wave", "declared_capacity", "capacity_nonbinding",
        "candidate_total", "rostered_total", "unreached_capacity_exhausted_total",
        "unreached_capacity_exhausted_infected", "unreached_capacity_exhausted_uninfected",
        "unspent_capacity", "capacity_reconciled", "candidate_reconciled",
    )
    return [
        {key: row.get(key) for key in keys if key in row}
        for row in rows
    ]


def reduce_arm_payload(
    payload: dict[str, Any], target_ids: list[int],
) -> dict[str, Any]:
    """Reduce one arm for the fixed control-defined starved cohort."""
    rows = _records(payload)
    specimen_index = _specimen_index(rows)
    target = len(target_ids)
    receipt_hosts = []
    capture_hosts = []
    false_negative_details = []
    age_band_counts: Counter[str] = Counter()
    sensitivity_band_counts: Counter[str] = Counter()
    joint_band_counts: Counter[str] = Counter()
    for host_id in target_ids:
        infected = _infected_campaign_rows_indexed(specimen_index, host_id)
        positive = [row for row in infected if row.get("assay_positive") is True]
        if infected:
            receipt_hosts.append(host_id)
        if positive:
            capture_hosts.append(host_id)
        elif infected:
            detail = _false_negative_details(infected)
            detail["host_id"] = host_id
            false_negative_details.append(detail)
            age_band_counts[str(detail["first_infection_age_band"])] += 1
            sensitivity_band_counts[str(detail["first_declared_sensitivity_band"])] += 1
            joint = (
                f"age:{detail['first_infection_age_band']}|"
                f"sensitivity:{detail['first_declared_sensitivity_band']}"
            )
            joint_band_counts[joint] += 1
    receipt_count = len(receipt_hosts)
    capture_count = len(capture_hosts)
    false_negative_count = len(false_negative_details)
    specimen_channel = payload.get("specimen_channel") or {}
    return {
        "target_cohort_size": target,
        "receipt": {
            "count": receipt_count,
            "share": _float_or_none(_share_fraction(receipt_count, target)),
            "host_ids": receipt_hosts,
        },
        "capture": {
            "count": capture_count,
            "share": _float_or_none(_share_fraction(capture_count, target)),
            "host_ids": capture_hosts,
        },
        "false_negative_conversion": {
            "receiving_hosts": len(receipt_hosts),
            "no_positive_count": false_negative_count,
            "no_positive_share_of_receiving": _float_or_none(
                _share_fraction(false_negative_count, len(receipt_hosts)),
            ),
            "details": false_negative_details,
            "first_infection_age_band_counts": dict(sorted(age_band_counts.items())),
            "first_declared_sensitivity_band_counts": dict(sorted(sensitivity_band_counts.items())),
            "joint_age_sensitivity_band_counts": dict(sorted(joint_band_counts.items())),
        },
        "first_opportunity_dispositions": _first_opportunity_distribution(payload, target_ids),
        "starved_cohort_roster_dispositions": _cohort_roster_disposition_summary(
            payload, target_ids,
        ),
        "roster_days": _roster_day_summary(payload),
        "specimen_count_shifts": _specimen_count_shifts(rows),
        "positive_unit_counts": {
            "through_day31": _positive_unit_counts(rows, PRIMARY_DAY_MAX),
            "through_final_onboard_day": _positive_unit_counts(rows, FINAL_ONBOARD_DAY_MAX),
        },
        "specimen_volume_counts": _specimen_volume_counts(rows),
        "dynamic_observation_feedback": {
            "recorded_onsets_by_severity": payload.get("recorded_onsets_by_severity"),
            "onset_curve_total": sum(
                int(value) for value in ((payload.get("onset_curve") or {}).get("total_by_day") or {}).values()
            ) if isinstance((payload.get("onset_curve") or {}).get("total_by_day"), dict) else None,
            "campaign_confirmed": specimen_channel.get("campaign_confirmed"),
            "campaign_confirmed_retests": specimen_channel.get("campaign_confirmed_retests"),
            "campaign_specimen_retests": specimen_channel.get("campaign_specimen_retests"),
            "specimen_volumes": _specimen_volume_counts(rows),
        },
        "secondary_diagnostics": {
            "dp_union_t3": (payload.get("dp_union") or {}).get("t3"),
            "dp_union_onboard_table": (payload.get("dp_union") or {}).get("onboard_table"),
            "day31_positive_specimen_count": _positive_unit_counts(rows, PRIMARY_DAY_MAX)["total"]["positive_specimens"],
            "lab_confirmed_total": payload.get("lab_confirmed_total"),
            "campaign_specimens": specimen_channel.get("campaign_specimens"),
            "campaign_specimen_retests": specimen_channel.get("campaign_specimen_retests"),
            "campaign_confirmed": specimen_channel.get("campaign_confirmed"),
            "recorded_onsets_by_severity": payload.get("recorded_onsets_by_severity"),
            "onset_curve_total": sum(
                int(value) for value in ((payload.get("onset_curve") or {}).get("total_by_day") or {}).values()
            ) if isinstance((payload.get("onset_curve") or {}).get("total_by_day"), dict) else None,
        },
    }


def _first_positive_by_host(rows: list[dict[str, Any]], host_ids: set[int]) -> dict[int, dict[str, Any]]:
    index = _specimen_index(rows)
    return {
        host_id: index["first_positive"][host_id]
        for host_id in host_ids if host_id in index["first_positive"]
    }


def _positive_hosts(rows: list[dict[str, Any]], channel: str | None) -> set[int]:
    return {
        int(row["host_id"]) for row in rows
        if row.get("assay_positive") is True
        and int(row["simulated_day"]) <= PRIMARY_DAY_MAX
        and (channel is None or (row.get("channel") == "campaign") == (channel == "campaign"))
    }


def _displacement_feedback(control: dict[str, Any], arm: dict[str, Any], target_ids: list[int]) -> dict[str, Any]:
    control_rows = _records(control)
    arm_rows = _records(arm)
    arm_index = _specimen_index(arm_rows)
    arm_campaign_positive = set(arm_index["positive_hosts"]["campaign"])
    target = set(target_ids)
    control_campaign_positive = _positive_hosts(control_rows, "campaign") - target
    split = {"still_campaign_positive": 0, "no_infected_campaign_specimen": 0, "infected_specimen_assay_negative": 0}
    for host_id in sorted(control_campaign_positive):
        if host_id in arm_campaign_positive:
            split["still_campaign_positive"] += 1
        elif _infected_campaign_rows_indexed(arm_index, host_id):
            split["infected_specimen_assay_negative"] += 1
        else:
            split["no_infected_campaign_specimen"] += 1
    control_passive_positive = _positive_hosts(control_rows, "passive")
    control_first = _first_positive_by_host(control_rows, control_passive_positive)
    arm_first = _first_positive_by_host(arm_rows, control_passive_positive)
    channel_or_day_changed = 0
    lost_positive = 0
    for host_id, control_row in control_first.items():
        arm_row = arm_first.get(host_id)
        if arm_row is None:
            lost_positive += 1
        elif (
            arm_row.get("channel") != control_row.get("channel")
            or int(arm_row["simulated_day"]) != int(control_row["simulated_day"])
        ):
            channel_or_day_changed += 1
    return {
        "control_campaign_positive_hosts_outside_target": len(control_campaign_positive),
        "control_campaign_positive_not_positive_in_arm": split,
        "control_passive_positive_hosts": len(control_passive_positive),
        "first_positive_channel_or_day_changed": channel_or_day_changed,
        "first_positive_lost_in_arm": lost_positive,
    }


def _confirmation_timing_shift(control: dict[str, Any], arm: dict[str, Any]) -> dict[str, Any]:
    control_rows = _records(control)
    arm_rows = _records(arm)
    control_hosts = _positive_hosts(control_rows, None)
    arm_hosts = _positive_hosts(arm_rows, None)
    shared = control_hosts & arm_hosts
    control_first = _first_positive_by_host(control_rows, shared)
    arm_first = _first_positive_by_host(arm_rows, shared)
    shifts = []
    channel_changes = 0
    for host_id in sorted(shared):
        before = control_first[host_id]
        after = arm_first[host_id]
        day_shift = int(after["simulated_day"]) - int(before["simulated_day"])
        shifts.append(day_shift)
        if after.get("channel") != before.get("channel"):
            channel_changes += 1
    return {
        "hosts_positive_in_control": len(control_hosts),
        "hosts_positive_in_arm": len(arm_hosts),
        "hosts_positive_in_both": len(shared),
        "hosts_positive_only_control": len(control_hosts - arm_hosts),
        "hosts_positive_only_arm": len(arm_hosts - control_hosts),
        "first_positive_channel_changes_among_shared": channel_changes,
        "day_shifts_among_shared": {
            "earlier_count": len([value for value in shifts if value < 0]),
            "same_day_count": len([value for value in shifts if value == 0]),
            "later_count": len([value for value in shifts if value > 0]),
            "median_day_shift": median(shifts) if shifts else None,
            "min_day_shift": min(shifts) if shifts else None,
            "max_day_shift": max(shifts) if shifts else None,
        },
    }


def reduce_stratum(payloads: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Reduce one valid four-arm seed/replica/CPU stratum."""
    control = payloads["record_control"]
    target_ids = _starved_control_ids(control)
    arms = {
        arm_id: reduce_arm_payload(payloads[arm_id], target_ids)
        for arm_id in ARM_IDS
    }
    capture_shares = {
        arm_id: Fraction(
            int(arms[arm_id]["capture"]["count"]), len(target_ids),
        ) if target_ids else None
        for arm_id in ARM_IDS
    }
    contrasts = {}
    for name, (left, right) in CONTRASTS.items():
        value = None
        if capture_shares[left] is not None and capture_shares[right] is not None:
            value = capture_shares[left] - capture_shares[right]
        contrasts[name] = {
            "value": _float_or_none(value),
            "fraction": str(value) if value is not None else None,
            "left_arm": left,
            "right_arm": right,
        }
    displacement = {
        arm_id: _displacement_feedback(control, payloads[arm_id], target_ids)
        for arm_id in ARM_IDS[1:]
    }
    confirmation_timing_shifts = {
        arm_id: _confirmation_timing_shift(control, payloads[arm_id])
        for arm_id in ARM_IDS[1:]
    }
    return {
        "target_cohort": {
            "size": len(target_ids),
            "host_ids": target_ids,
            "definition": "record_control direct starved cohort through day 31",
        },
        "arms": arms,
        "capture_contrasts": contrasts,
        "displacement_feedback": displacement,
        "confirmation_timing_shifts": confirmation_timing_shifts,
    }


def _vote(value: float | None) -> str:
    if value is None:
        return "invalid"
    exact = Fraction(str(value))
    if exact >= MATERIALITY:
        return "positive_material"
    if exact <= -MATERIALITY:
        return "negative_material"
    return "subthreshold"


def _cpu_failures(payload: dict[str, Any], replica: int, cpu: str) -> list[str]:
    execution = payload.get("execution_provenance") or {}
    batch = execution.get("batch") or {}
    failures = []
    exact_ce = batch.get("compute_environment") == CPU_COMPUTE_ENVIRONMENT[cpu]
    checks = {
        "replica_index": execution.get("replica_index") == replica,
        "expected_cpu_family": execution.get("expected_cpu_family") == cpu,
        "cpu_model": CPU_MARKER[cpu] in str(execution.get("cpu_model")),
        "instance_type": execution.get("instance_type") == CPU_INSTANCE[cpu],
        "compute_environment": exact_ce,
        "job_queue": batch.get("job_queue") == CPU_JOB_QUEUE[cpu],
    }
    failures.extend(name for name, ok in checks.items() if not ok)
    return failures


def _cell_row(path: Path) -> dict[str, Any]:
    raw = path.read_bytes()
    failures = []
    identity = _path_identity(path)
    if identity is None:
        failures.append("artifact_identity_failure")
    try:
        payload = strict_json_loads(raw)
    except ValueError:
        return {
            "artifact": str(path), "artifact_sha256": hashlib.sha256(raw).hexdigest(),
            "artifact_bytes": len(raw), "identity": identity, "payload": None,
            "failure_class": "artifact_identity_failure",
            "reconciliation": {"passed": False, "failures": ["artifact_not_strict_json"]},
        }
    if len(raw) > ARTIFACT_SIZE_GATE_BYTES:
        failures.append("artifact_over_20mib")
    compact = json.dumps(payload, separators=(",", ":")).encode("utf-8") + b"\n"
    if raw != compact:
        failures.append("artifact_not_compact_json")
    match = CELL_RE.search(path.name)
    seed = int(match.group("seed")) if match else None
    replica = int(match.group("replica")) if match else None
    cpu = str(match.group("cpu")) if match else None
    arm_id = str(match.group("arm")) if match else None
    if seed not in FROZEN_SEEDS:
        failures.append("seed_not_frozen")
    if replica not in REPLICA_CPU_FAMILY or REPLICA_CPU_FAMILY.get(replica) != cpu:
        failures.append("wrong_or_unverified_stratum")
    reduced = reach_readout.reduce_cell_payload(payload)
    failures.extend(reduced["reconciliation"]["failures"])
    if arm_id in validation_gate.ARM_MODES:
        failures.extend(validation_gate._validate_intervention_one(arm_id or "", payload))
    else:
        failures.append("artifact_identity_failure")
    if cpu:
        failures.extend(
            f"cpu_{name}_mismatch"
            for name in _cpu_failures(payload, replica if replica is not None else -1, cpu)
        )
    if arm_id == "record_control" and reduced["direct_minus_obs_attrib_residual"] != 0:
        failures.append("control_oracle_reconciliation_mismatch")
    failure_class = _failure_class(failures)
    return {
        "artifact": str(path),
        "artifact_sha256": hashlib.sha256(raw).hexdigest(),
        "artifact_bytes": len(raw),
        "identity": identity,
        "seed": seed,
        "replica_index": replica,
        "cpu_family": cpu,
        "arm_id": arm_id,
        "payload": payload,
        "cpu_model": (payload.get("execution_provenance") or {}).get("cpu_model"),
        "batch_job_id": ((payload.get("execution_provenance") or {}).get("batch") or {}).get("job_id"),
        "batch_job_attempt": ((payload.get("execution_provenance") or {}).get("batch") or {}).get("job_attempt"),
        "canonical_stripped_sha256": hashlib.sha256(
            validation_gate.canonical_json_bytes(
                validation_gate._normalize_control(payload, candidate=True),
            ),
        ).hexdigest() if arm_id == "record_control" else None,
        "failure_class": failure_class,
        "reconciliation": {"passed": not failures, "failures": sorted(set(failures))},
    }


def _identity_audit(rows: list[dict[str, Any]]) -> dict[str, Any]:
    observed = [row["identity"] for row in rows if row.get("identity")]
    counts = Counter(observed)
    expected = set(_expected_identities())
    return {
        "expected_cell_count": len(expected),
        "observed_cell_count": len(rows),
        "missing_cell_identities": sorted(expected - set(observed)),
        "unexpected_cell_identities": sorted(set(observed) - expected),
        "duplicate_cell_identities": sorted(key for key, count in counts.items() if count > 1),
        "identity_reconciled": (
            len(rows) == len(expected) and set(observed) == expected
            and all(count == 1 for count in counts.values())
        ),
    }


def _stratum_rows(rows: list[dict[str, Any]]) -> dict[tuple[int, int], list[dict[str, Any]]]:
    grouped: dict[tuple[int, int], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        if row.get("seed") is not None and row.get("replica_index") is not None:
            grouped[(int(row["seed"]), int(row["replica_index"]))].append(row)
    return grouped


def _validate_strata(rows: list[dict[str, Any]]) -> tuple[dict[tuple[int, int], dict[str, Any]], set[tuple[int, int]]]:
    strata = {}
    invalid = set()
    for key, group in _stratum_rows(rows).items():
        arms = {row.get("arm_id"): row for row in group}
        failures = []
        if set(arms) != set(ARM_IDS):
            failures.append("wrong_or_unverified_stratum")
        elif all(row["reconciliation"]["passed"] for row in arms.values()):
            equality = validation_gate._validate_physical_equality({
                arm_id: row["payload"] for arm_id, row in arms.items()
            })
            failures.extend(equality["failures"])
            if failures:
                failures = ["trajectory_divergence" if "physical" in f else f for f in failures]
        else:
            failures.append("invalid_cell_in_stratum")
        if failures:
            invalid.add(key)
        strata[key] = {"rows": arms, "valid": not failures, "failures": sorted(set(failures))}
    return strata, invalid


def _seed_reduction(seed: int, strata: dict[tuple[int, int], dict[str, Any]]) -> dict[str, Any]:
    replicas = []
    for replica in sorted(REPLICA_CPU_FAMILY):
        key = (seed, replica)
        if key not in strata or not strata[key]["valid"]:
            continue
        rows = strata[key]["rows"]
        reduction = reduce_stratum({arm: row["payload"] for arm, row in rows.items()})
        replicas.append({
            "replica_index": replica,
            "cpu_family": REPLICA_CPU_FAMILY[replica],
            "cpu_model": rows["record_control"].get("cpu_model"),
            "stratum": reduction,
        })
    complete = len(replicas) == 3
    scalar = {}
    for contrast in CONTRASTS:
        values = [
            Fraction(str(item["stratum"]["capture_contrasts"][contrast]["value"]))
            for item in replicas
            if item["stratum"]["capture_contrasts"][contrast]["value"] is not None
        ]
        scalar[contrast] = {
            "replica_values": [float(value) for value in values],
            "replicate_median": float(median(values)) if values else None,
            "votes": [_vote(float(value)) for value in values],
        }
    receipt_values = [
        Fraction(str(item["stratum"]["arms"]["elig_all_pubcap"]["receipt"]["share"]))
        for item in replicas
        if item["stratum"]["arms"]["elig_all_pubcap"]["receipt"]["share"] is not None
    ]
    scalar["operational_receipt"] = {
        "replica_values": [float(value) for value in receipt_values],
        "replicate_median": float(median(receipt_values)) if receipt_values else None,
    }
    return {
        "seed": seed,
        "complete": complete,
        "valid_replica_count": len(replicas),
        "replicas": replicas,
        "scalar_endpoints": scalar,
    }


def _robust_positive(seed: dict[str, Any], contrast: str) -> bool:
    votes = []
    cpu_models = []
    for item in seed["replicas"]:
        value = item["stratum"]["capture_contrasts"][contrast]["value"]
        vote = _vote(value)
        votes.append(vote)
        if vote == "positive_material":
            cpu_models.append(str(item.get("cpu_model")))
    return (
        seed["complete"]
        and votes.count("positive_material") >= 2
        and len(set(cpu_models)) >= 2
    )


def _across_seed_scalar_summary(seeds: dict[int, dict[str, Any]]) -> dict[str, Any]:
    complete = [seeds[seed] for seed in FROZEN_SEEDS if seed in seeds and seeds[seed]["complete"]]
    fields = ["operational_receipt", *CONTRASTS]
    summary = {}
    for field in fields:
        individual = {
            str(seed["seed"]): seed["scalar_endpoints"][field]["replicate_median"]
            for seed in complete
        }
        values = [value for value in individual.values() if value is not None]
        summary[field] = {
            "individual_seed_replicate_medians": individual,
            "median": float(median(values)) if values else None,
            "minimum": min(values) if values else None,
            "maximum": max(values) if values else None,
            "complete_seed_count": len(values),
        }
    return summary


def _classification(seeds: dict[int, dict[str, Any]]) -> dict[str, Any]:
    complete = [seeds[seed] for seed in FROZEN_SEEDS if seed in seeds and seeds[seed]["complete"]]
    measurement_complete = len(complete) == len(FROZEN_SEEDS)

    def medians(field: str) -> float | None:
        values = [seed["scalar_endpoints"][field]["replicate_median"] for seed in complete]
        values = [value for value in values if value is not None]
        return float(median(values)) if values else None

    operational_med = medians("operational_eligibility_effect")
    nonbinding_med = medians("eligibility_when_capacity_nonbinding")
    attenuation_med = medians("capacity_attenuation_of_expanded_eligibility")
    receipt_med = medians("operational_receipt")
    robust_operational = sum(_robust_positive(seed, "operational_eligibility_effect") for seed in complete)
    robust_nonbinding = sum(_robust_positive(seed, "eligibility_when_capacity_nonbinding") for seed in complete)
    if not measurement_complete:
        label = "inconclusive_or_incomplete"
    elif (
        operational_med is not None and operational_med >= float(MATERIALITY)
        and robust_operational >= 4
    ):
        label = "material_operational_capture"
    elif (
        nonbinding_med is not None and nonbinding_med >= float(MATERIALITY)
        and robust_nonbinding >= 4
        and attenuation_med is not None and attenuation_med >= float(MATERIALITY)
    ):
        label = "capacity_masked_eligibility"
    elif (
        receipt_med is not None and receipt_med >= float(MATERIALITY)
        and operational_med is not None and operational_med < float(MATERIALITY)
    ):
        label = "assay_or_window_limited_after_receipt"
    else:
        label = "no_material_eligibility_capture"
    return {
        "measurement_complete": measurement_complete,
        "complete_seed_count": len(complete),
        "classification": label,
        "median_operational_eligibility_effect": operational_med,
        "median_eligibility_when_capacity_nonbinding": nonbinding_med,
        "median_capacity_attenuation_of_expanded_eligibility": attenuation_med,
        "median_operational_receipt": receipt_med,
        "robust_positive_seed_counts": {
            "operational_eligibility_effect": robust_operational,
            "eligibility_when_capacity_nonbinding": robust_nonbinding,
        },
        "across_seed_scalar_summary": _across_seed_scalar_summary(seeds),
    }


def _validation_summary(paths: list[Path]) -> dict[str, Any]:
    reports = []
    for path in sorted(paths):
        raw = path.read_bytes()
        try:
            report = strict_json_loads(raw)
        except ValueError:
            report = {"all_gates_passed": False, "parse_failure": True}
        reports.append({
            "artifact": str(path),
            "sha256": hashlib.sha256(raw).hexdigest(),
            "bytes": len(raw),
            "cpu_family": report.get("cpu_family"),
            "all_gates_passed": report.get("all_gates_passed"),
            "gates": report.get("gates"),
        })
    return {
        "reports": reports,
        "complete_cpu_family_set": {r.get("cpu_family") for r in reports} == {"c6i", "c7i", "c7a"},
        "all_gates_passed": bool(reports) and all(r.get("all_gates_passed") is True for r in reports),
    }


def reduce_cells(paths: list[Path], validation_paths: list[Path] | None = None) -> dict[str, Any]:
    """Reduce exactly the frozen 60 measurement cells without substitution."""
    rows = [_cell_row(path) for path in paths]
    identity = _identity_audit(rows)
    counts = Counter(row.get("identity") for row in rows)
    for row in rows:
        if row.get("identity") and counts[row.get("identity")] != 1:
            failures = set(row["reconciliation"]["failures"])
            failures.add("duplicate_cell_identity")
            row["reconciliation"] = {"passed": False, "failures": sorted(failures)}
            row["failure_class"] = _failure_class(row["reconciliation"]["failures"])
    strata, invalid_strata = _validate_strata(rows)
    for key in invalid_strata:
        for row in strata[key]["rows"].values():
            failures = set(row["reconciliation"]["failures"])
            failures.update(strata[key]["failures"])
            row["reconciliation"] = {"passed": False, "failures": sorted(failures)}
            row["failure_class"] = _failure_class(row["reconciliation"]["failures"])
    valid_rows = [row for row in rows if row["reconciliation"]["passed"]]
    valid_strata = {
        key: value for key, value in strata.items()
        if value["valid"] and all(
            row["reconciliation"]["passed"] for row in value["rows"].values()
        )
    }
    seeds = {}
    for seed in FROZEN_SEEDS:
        seed_strata = {key: value for key, value in valid_strata.items() if key[0] == seed}
        seeds[seed] = _seed_reduction(seed, seed_strata)
    validation = _validation_summary(validation_paths or [])
    ordered_digests = [
        row["artifact_sha256"] for row in sorted(rows, key=lambda item: str(item["artifact"]))
    ]
    ordered_checksum = hashlib.sha256("".join(ordered_digests).encode("ascii")).hexdigest() if ordered_digests else None
    measurement_rows = [
        {key: value for key, value in row.items() if key != "payload"}
        for row in rows
    ]
    failure_by_identity = {
        str(row.get("identity") or row["artifact"]): {
            "failure_class": row.get("failure_class") or _failure_class(
                row["reconciliation"]["failures"],
            ),
            "failures": row["reconciliation"]["failures"],
        }
        for row in rows
    }
    for missing in identity["missing_cell_identities"]:
        failure_by_identity[missing] = {
            "failure_class": "artifact_missing",
            "failures": ["artifact_missing"],
        }
    failure_class_counts = dict(sorted(Counter(
        value["failure_class"] for value in failure_by_identity.values()
    ).items()))
    return {
        "readout_id": READOUT_ID,
        "frozen_theta": FROZEN_THETA,
        "frozen_seeds": FROZEN_SEEDS,
        "arm_ids": ARM_IDS,
        "materiality_threshold": float(MATERIALITY),
        "ordered_artifact_checksum": ordered_checksum,
        "ordered_artifact_checksum_definition": (
            "sha256 of ASCII concatenated lowercase per-artifact sha256 digests "
            "in lexicographic artifact-path order"
        ),
        "cell_count": len(rows),
        "valid_cell_count": len(valid_rows),
        "invalid_cells": [
            {
                "artifact": row["artifact"], "identity": row.get("identity"),
                "failures": row["reconciliation"]["failures"],
            }
            for row in rows if not row["reconciliation"]["passed"]
        ],
        "artifact_identity": identity,
        "failure_classification": {
            "classes": list(FAILURE_CLASSES),
            "counts": failure_class_counts,
            "by_cell_identity": dict(sorted(failure_by_identity.items())),
        },
        "measurement_artifact_inventory": [
            {
                "artifact": row["artifact"], "sha256": row["artifact_sha256"],
                "bytes": row["artifact_bytes"], "seed": row.get("seed"),
                "replica_index": row.get("replica_index"),
                "cpu_family": row.get("cpu_family"), "arm_id": row.get("arm_id"),
                "batch_job_id": row.get("batch_job_id"),
                "batch_job_attempt": row.get("batch_job_attempt"),
            }
            for row in sorted(rows, key=lambda item: str(item["artifact"]))
        ],
        "validation_artifact_inventory": validation["reports"],
        "validation": validation,
        "strata": {
            f"s{seed}_r{replica}_{REPLICA_CPU_FAMILY[replica]}": {
                "valid": value["valid"], "failures": value["failures"],
            }
            for (seed, replica), value in sorted(strata.items())
        },
        "seeds": {str(seed): seeds[seed] for seed in FROZEN_SEEDS},
        "measurement_cells": measurement_rows,
        "evidence_boundary": {
            "measured": "artifact counts, schemas, CPU evidence, equality manifests, and frozen endpoint arithmetic independently recomputed from downloaded artifacts",
            "inferred": "the frozen deterministic label assigned only after the completeness and validity gates",
            "hypothesis": "no biological or historical mechanism claim; counterfactual arms are within-model observation-only contrasts",
        },
        **_classification(seeds),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("artifacts", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    cell_paths = sorted(args.artifacts.rglob("cell_t*_s*_r*_*.json"))
    validation_paths = sorted(args.artifacts.rglob("validation_t*_s*_report.json"))
    reduction = reduce_cells(cell_paths, validation_paths)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(reduction, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE {args.out} cells={reduction['cell_count']} valid={reduction['valid_cell_count']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

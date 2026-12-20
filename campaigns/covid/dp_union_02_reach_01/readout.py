"""Frozen reach-attribution reduction for DP-UNION-02-REACH-01."""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path
from statistics import median
from typing import Any

from campaigns.covid.dp_union_02_obs_attrib_01 import readout as obs_base
from campaigns.covid.dp_union_02_obs_attrib_02 import readout as obs_cpu
from crusher_labs.specimen_provenance import (
    INFECTED_HOST_TUPLE_SCHEMA,
    INFECTED_ROSTER_HOST_DAY_TUPLE_SCHEMA,
    INFECTED_ROSTER_HOST_DAY_TUPLE_SCHEMA_V1,
    SUPPORTED_INFECTED_ROSTER_HOST_DAY_SCHEMAS,
    UNREPORTED_CAPACITY_DAY,
)

READOUT_ID = "DP-UNION-02-REACH-01"
FROZEN_THETA = 1000000000.0
FROZEN_SEEDS = list(obs_base.FROZEN_SEEDS)
REPLICA_CPU_FAMILY = dict(obs_cpu.REPLICA_CPU_FAMILY)
CPU_COMPUTE_ENVIRONMENT = dict(obs_cpu.CPU_COMPUTE_ENVIRONMENT)
CPU_JOB_QUEUE = dict(obs_cpu.CPU_JOB_QUEUE)
PRIMARY_DAY_MAX = 31
POST_WINDOW_DAYS = (32, 33, 34)
MATERIALITY = 0.10
ARTIFACT_SIZE_GATE_BYTES = 20 * 1024 * 1024
FIRST_CATEGORIES = [
    "no_scheduled_campaign_infected_day",
    "unreported_capacity_only",
    "never_rostered",
    "skipped_after_prior_negative",
    "unreached_capacity_exhausted",
]
REPORTED_DISPOSITIONS = [
    "never_rostered",
    "barred_after_confirmation",
    "skipped_after_prior_negative",
    "unreached_capacity_exhausted",
    "rostered",
]
PRIMARY_REPORTED_STATES = [
    "never_rostered",
    "skipped_after_prior_negative",
    "unreached_capacity_exhausted",
]
CONTRAST_STATES = ["never_rostered", "unreached_capacity_exhausted"]
INVALID_FIRST_STATES = {"rostered", "barred_after_confirmation"}
RETEST_CHANNELS = ["none", "indication", "sweep", "both"]
HOST_DAY_INFECTION_STATUSES = {"infected", "recovered_pcr_detectable"}


def _theta_label(theta: Any) -> str:
    return obs_cpu._theta_label(theta)


def _identity(seed: int, replica: int) -> str:
    family = REPLICA_CPU_FAMILY[replica]
    return f"t{_theta_label(FROZEN_THETA)}/s{seed}/r{replica}/{family}"


def _expected_identities() -> list[str]:
    return [
        _identity(seed, replica)
        for seed in FROZEN_SEEDS
        for replica in sorted(REPLICA_CPU_FAMILY)
    ]


def _share(count: int, total: int) -> float | None:
    return count / total if total else None


def _shares(counts: dict[str, int], total: int) -> dict[str, float | None]:
    return {key: _share(int(counts.get(key, 0)), total) for key in counts}


def _counter_payload(counter: Counter) -> dict[str, int]:
    return {str(key): int(counter[key]) for key in sorted(counter, key=str)}


def _median(values: list[float]) -> float | None:
    return float(median(values)) if values else None


def _schema_rows(payload: dict[str, Any], key: str) -> tuple[list[str], list[list[Any]]]:
    reach = payload.get("reach_provenance") or {}
    return list(reach.get(key) or []), list(reach.get(key.replace("tuple_schema", "rows")) or [])


def _reach_parts(payload: dict[str, Any]) -> tuple[dict[str, Any], list[str], list[list[Any]], list[str], list[list[Any]]]:
    reach = payload.get("reach_provenance") or {}
    host_schema = list(reach.get("infected_host_tuple_schema") or [])
    host_rows = list(reach.get("infected_hosts") or [])
    day_schema = list(reach.get("infected_roster_host_day_tuple_schema") or [])
    day_rows = list(reach.get("infected_roster_host_days") or [])
    return reach, host_schema, host_rows, day_schema, day_rows


def _records(schema: list[str], rows: list[list[Any]], frozen: list[str]) -> list[dict[str, Any]]:
    if schema != frozen:
        return []
    return [
        dict(zip(schema, row, strict=True))
        for row in rows
        if len(row) == len(schema)
    ]


def _infected_hosts(payload: dict[str, Any]) -> dict[int, dict[str, Any]]:
    _reach, schema, rows, _day_schema, _day_rows = _reach_parts(payload)
    hosts: dict[int, dict[str, Any]] = {}
    for record in _records(schema, rows, INFECTED_HOST_TUPLE_SCHEMA):
        try:
            hosts[int(record["host_id"])] = record
        except (TypeError, ValueError):
            continue
    return hosts


def _host_day_records_from(
    schema: list[str], rows: list[list[Any]],
) -> list[dict[str, Any]]:
    if schema not in SUPPORTED_INFECTED_ROSTER_HOST_DAY_SCHEMAS:
        return []
    is_v1 = schema == INFECTED_ROSTER_HOST_DAY_TUPLE_SCHEMA_V1
    decoded: list[dict[str, Any]] = []
    for row in rows:
        if len(row) != len(schema):
            continue
        record = dict(zip(schema, row, strict=True))
        if is_v1:
            record.setdefault("infection_status", "infected")
            record.setdefault("roster_semantics_version", "1.0.0")
        decoded.append(record)
    return decoded


def _host_day_records(payload: dict[str, Any]) -> list[dict[str, Any]]:
    _reach, _host_schema, _host_rows, schema, rows = _reach_parts(payload)
    return _host_day_records_from(schema, rows)


def _specimen_records(payload: dict[str, Any]) -> list[dict[str, Any]]:
    schema, rows = obs_base._provenance_rows(payload)
    if schema != obs_base.SPECIMEN_TUPLE_SCHEMA:
        return []
    return [
        dict(zip(schema, row, strict=True))
        for row in rows
        if len(row) == len(schema)
    ]


def _direct_waterfall(payload: dict[str, Any]) -> dict[str, Any]:
    """Direct first-non-seeded host waterfall and the frozen starved cohort."""
    hosts = _infected_hosts(payload)
    specimens = _specimen_records(payload)
    specimens_by_host: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for row in specimens:
        try:
            specimens_by_host[int(row["host_id"])].append(row)
        except (TypeError, ValueError):
            continue
    counts = {
        "campaign_positive": 0,
        "passive_preempted": 0,
        "assay_false_negative": 0,
        "capacity_or_eligibility_starved": 0,
    }
    starved: list[int] = []
    through_day = {
        host_id: record for host_id, record in hosts.items()
        if isinstance(record.get("acquisition_day"), int)
        and int(record["acquisition_day"]) <= PRIMARY_DAY_MAX
    }
    for host_id in sorted(through_day):
        rows = [
            row for row in specimens_by_host.get(host_id, [])
            if int(row["simulated_day"]) <= PRIMARY_DAY_MAX
        ]
        positive = [row for row in rows if row.get("assay_positive") is True]
        campaign_positive = [
            row for row in positive if row.get("channel") == "campaign"
        ]
        infected_campaign = [
            row for row in rows
            if row.get("channel") == "campaign"
            and str(row.get("infection_status") or "").lower() == "infected"
        ]
        if campaign_positive:
            counts["campaign_positive"] += 1
        elif positive:
            counts["passive_preempted"] += 1
        elif infected_campaign:
            counts["assay_false_negative"] += 1
        else:
            counts["capacity_or_eligibility_starved"] += 1
            starved.append(host_id)
    return {
        "counts": counts,
        "through_day31_first_nonseeded_infections": len(through_day),
        "post_window_first_nonseeded_infections": len(hosts) - len(through_day),
        "starved_host_ids": starved,
    }


def _validate_infected_hosts(payload: dict[str, Any]) -> list[str]:
    _reach, schema, rows, _day_schema, _day_rows = _reach_parts(payload)
    failures: list[str] = []
    if schema != INFECTED_HOST_TUPLE_SCHEMA:
        return ["infected_host_tuple_schema_not_frozen"]
    if any(len(row) != len(schema) for row in rows):
        failures.append("infected_host_tuple_width_mismatch")
    records = _records(schema, rows, INFECTED_HOST_TUPLE_SCHEMA)
    if len(records) != len(rows):
        return sorted(set(failures))
    ids = [record.get("host_id") for record in records]
    if len(ids) != len(set(ids)):
        failures.append("duplicate_infected_host_acquisition_row")
    if any(any(record.get(name) is None for name in schema) for record in records):
        failures.append("infected_host_null_required_field")
    if any(int(record["acquisition_day"]) < 0 for record in records):
        failures.append("negative_first_acquisition_day")
    by_day = Counter(int(record["acquisition_day"]) for record in records)
    expected = {
        int(day): int(count)
        for day, count in ((payload.get("acquisition_curve") or {}).get("total_by_day") or {}).items()
    }
    if dict(by_day) != expected:
        failures.append("infected_host_acquisition_curve_mismatch")
    return sorted(set(failures))


def _validate_host_days(payload: dict[str, Any]) -> list[str]:
    _reach, _host_schema, _host_rows, schema, rows = _reach_parts(payload)
    failures: list[str] = []
    if schema not in SUPPORTED_INFECTED_ROSTER_HOST_DAY_SCHEMAS:
        return ["infected_roster_host_day_tuple_schema_not_frozen"]
    if any(len(row) != len(schema) for row in rows):
        failures.append("infected_roster_host_day_tuple_width_mismatch")
    records = _host_day_records_from(schema, rows)
    if len(records) != len(rows):
        return sorted(set(failures))
    is_v2 = schema == INFECTED_ROSTER_HOST_DAY_TUPLE_SCHEMA
    required = [name for name in schema if name not in {"wave", "selected_tier_or_empty"}]
    keys: Counter[tuple[Any, Any, Any]] = Counter()
    host_day_acquisitions: dict[tuple[Any, Any], set[Any]] = defaultdict(set)
    for record in records:
        if any(record.get(name) is None for name in required):
            failures.append("infected_roster_host_day_null_required_field")
        if record.get("disposition") not in {UNREPORTED_CAPACITY_DAY, *REPORTED_DISPOSITIONS}:
            failures.append("disposition_vocabulary_mismatch")
        if record.get("retest_reopen_channel") not in RETEST_CHANNELS:
            failures.append("retest_channel_vocabulary_mismatch")
        if is_v2 and str(record.get("infection_status") or "").lower() not in HOST_DAY_INFECTION_STATUSES:
            failures.append("infection_status_vocabulary_mismatch")
        key = (
            record.get("simulated_day"),
            record.get("host_id"),
            record.get("infection_acquisition_epoch"),
        )
        keys[key] += 1
        host_day_acquisitions[(record.get("simulated_day"), record.get("host_id"))].add(
            record.get("infection_acquisition_epoch"),
        )
        age = record.get("days_since_infection_at_roster")
        if not isinstance(age, int) or age < 0:
            failures.append("impossible_negative_infection_age")
    if any(count > 1 for count in keys.values()):
        failures.append("duplicate_host_day_acquisition_row")
    if any(len(values) > 1 for values in host_day_acquisitions.values()):
        failures.append("overlapping_same_host_same_day_infection_attribution")
    failures.extend(_positive_capacity_reconciliation(payload, records, check_recovered=is_v2))
    return sorted(set(failures))


def _day_dispositions_match(
    aggregate: dict[str, Any],
    inf_counts: Counter,
    rec_counts: Counter,
    *,
    check_recovered: bool,
) -> bool:
    for disposition in REPORTED_DISPOSITIONS:
        if int(inf_counts.get(disposition, 0)) != int(aggregate.get(f"{disposition}_infected") or 0):
            return False
        if check_recovered and int(rec_counts.get(disposition, 0)) != int(
            aggregate.get(f"{disposition}_recovered_pcr_detectable") or 0,
        ):
            return False
    return True


def _positive_capacity_reconciliation(
    payload: dict[str, Any],
    records: list[dict[str, Any]],
    *,
    check_recovered: bool = False,
) -> list[str]:
    """Exact host-row counts against aggregate infected and recovered-detectable counters."""
    failures: list[str] = []
    roster_days = {
        int(day["day"]): day
        for day in ((payload.get("observation_provenance") or {}).get("roster_days") or [])
        if isinstance(day.get("day"), int)
    }
    infected_by_day: dict[int, Counter] = defaultdict(Counter)
    recovered_by_day: dict[int, Counter] = defaultdict(Counter)
    for record in records:
        disposition = record.get("disposition")
        if disposition == UNREPORTED_CAPACITY_DAY:
            continue
        status = str(record.get("infection_status") or "infected").lower()
        target = recovered_by_day if status == "recovered_pcr_detectable" else infected_by_day
        target[int(record["simulated_day"])][str(disposition)] += 1
    all_days = sorted(set(roster_days) | set(infected_by_day) | set(recovered_by_day))
    for day in all_days:
        aggregate = roster_days.get(day)
        if aggregate is None:
            failures.append(f"positive_capacity_rows_without_aggregate_day_{day}")
            continue
        if not _day_dispositions_match(
            aggregate,
            infected_by_day.get(day, Counter()),
            recovered_by_day.get(day, Counter()),
            check_recovered=check_recovered,
        ):
            failures.append(f"positive_capacity_host_day_count_mismatch_day_{day}")
    return failures


def _reach_reconciliation(payload: dict[str, Any]) -> dict[str, Any]:
    failures = _validate_infected_hosts(payload) + _validate_host_days(payload)
    return {"passed": not failures, "failures": sorted(set(failures))}


def _host_rows_through_day(
    host_id: int,
    acquisition_epoch: int,
    rows: list[dict[str, Any]],
    day_max: int = PRIMARY_DAY_MAX,
) -> list[dict[str, Any]]:
    matched = [
        row for row in rows
        if row.get("host_id") == host_id
        and row.get("infection_acquisition_epoch") == acquisition_epoch
        and int(row.get("simulated_day") or 0) <= day_max
    ]
    return sorted(matched, key=lambda row: int(row["simulated_day"]))


def _classify_starved_hosts(
    starved_ids: list[int],
    hosts: dict[int, dict[str, Any]],
    rows: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[str]]:
    classified: list[dict[str, Any]] = []
    failures: list[str] = []
    for host_id in starved_ids:
        host = hosts[host_id]
        acquisition_epoch = int(host["acquisition_epoch"])
        host_rows = _host_rows_through_day(host_id, acquisition_epoch, rows)
        reported = [
            row for row in host_rows
            if row.get("disposition") != UNREPORTED_CAPACITY_DAY
        ]
        first = reported[0] if reported else None
        if not host_rows:
            group = "no_scheduled_campaign_infected_day"
            category = group
        elif first is None:
            group = "unreported_capacity_only"
            category = group
        else:
            group = "reported_capacity_exposed"
            category = str(first["disposition"])
            if category in INVALID_FIRST_STATES:
                failures.append(f"direct_starved_first_opportunity_{category}")
        first_day = int(first["simulated_day"]) if first is not None else None
        flagged = bool(
            first_day is not None
            and any(
                row.get("disposition") == UNREPORTED_CAPACITY_DAY
                and int(row["simulated_day"]) < first_day
                for row in host_rows
            )
        )
        classified.append({
            "host_id": host_id,
            "host": host,
            "rows": host_rows,
            "reported_rows": reported,
            "group": group,
            "category": category,
            "first_row": first,
            "first_day": first_day,
            "unreported_gap_before_first_reported": flagged,
        })
    return classified, sorted(set(failures))


def _first_distribution(classified: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(classified)
    counts = {key: 0 for key in FIRST_CATEGORIES}
    counts.update(Counter(record["category"] for record in classified))
    counts = {key: int(counts.get(key, 0)) for key in FIRST_CATEGORIES}
    exposed = [record for record in classified if record["group"] == "reported_capacity_exposed"]
    conditional_counts = {key: 0 for key in PRIMARY_REPORTED_STATES}
    conditional_counts.update(Counter(record["category"] for record in exposed))
    conditional_counts = {
        key: int(conditional_counts.get(key, 0)) for key in PRIMARY_REPORTED_STATES
    }
    return {
        "starved_total": total,
        "unconditional_counts": counts,
        "unconditional_shares": _shares(counts, total),
        "reported_capacity_exposed_count": len(exposed),
        "reported_conditional_counts": conditional_counts,
        "reported_conditional_shares": _shares(conditional_counts, len(exposed)),
    }


def _contrast(first: dict[str, Any]) -> dict[str, Any]:
    shares = first["reported_conditional_shares"]
    counts = first["reported_conditional_counts"]
    capacity = shares.get("unreached_capacity_exhausted")
    never = shares.get("never_rostered")
    exposed = int(first.get("reported_capacity_exposed_count") or 0)
    difference = int(counts.get("unreached_capacity_exhausted") or 0) - int(
        counts.get("never_rostered") or 0,
    )
    delta = float(Fraction(difference, exposed)) if exposed else None
    if not exposed:
        vote = "undefined_no_reported_capacity_exposed"
    elif 10 * difference >= exposed:
        vote = "capacity"
    elif 10 * difference <= -exposed:
        vote = "eligibility"
    else:
        vote = "no-material-separation"
    return {
        "capacity_exhausted_share": capacity,
        "never_rostered_share": never,
        "delta": delta,
        "vote": vote,
    }


def _opportunity_distributions(classified: list[dict[str, Any]]) -> dict[str, Any]:
    exposed = [r for r in classified if r["group"] == "reported_capacity_exposed"]
    last_counts = Counter(
        str((r["reported_rows"][-1] if r["reported_rows"] else {}).get("disposition"))
        for r in exposed
    )
    any_rows = {
        state: sum(
            1 for r in exposed
            if any(row.get("disposition") == state for row in r["reported_rows"])
        )
        for state in REPORTED_DISPOSITIONS
    }
    return {
        "last_reported_opportunity_counts": _counter_payload(last_counts),
        "last_reported_opportunity_shares": _shares(dict(last_counts), len(exposed)),
        "any_reported_opportunity_counts": _counter_payload(Counter(any_rows)),
        "any_reported_opportunity_shares_of_reported_exposed": _shares(any_rows, len(exposed)),
    }


def _histogram(values: list[int]) -> dict[str, int]:
    return _counter_payload(Counter(values))


def _secondary_diagnostics(
    payload: dict[str, Any],
    classified: list[dict[str, Any]],
    all_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    reported_all_days = [
        row for row in all_rows
        if row.get("disposition") != UNREPORTED_CAPACITY_DAY
    ]
    unreported31 = [
        row for row in all_rows
        if int(row.get("simulated_day") or 0) <= PRIMARY_DAY_MAX
        and row.get("disposition") == UNREPORTED_CAPACITY_DAY
    ]
    post_rows = [
        row for row in all_rows
        if int(row.get("simulated_day") or 0) in POST_WINDOW_DAYS
    ]
    starved_ids = {record["host_id"] for record in classified}
    starved_post = [row for row in post_rows if row.get("host_id") in starved_ids]
    first_ages = [
        int(record["first_row"]["days_since_infection_at_roster"])
        for record in classified
        if record.get("first_row") is not None
    ]
    specimens = _specimen_records(payload)
    passive31 = {
        int(row["host_id"]) for row in specimens
        if int(row.get("host_id") if row.get("host_id") is not None else -1) in starved_ids
        and row.get("channel") == "passive"
        and str(row.get("infection_status") or "").lower() == "infected"
        and int(row.get("simulated_day") or 0) <= PRIMARY_DAY_MAX
    }
    passive_post = {
        int(row["host_id"]) for row in specimens
        if int(row.get("host_id") if row.get("host_id") is not None else -1) in starved_ids
        and row.get("channel") == "passive"
        and str(row.get("infection_status") or "").lower() == "infected"
        and int(row.get("simulated_day") or 0) in POST_WINDOW_DAYS
    }
    role_counts = Counter(str(r["host"].get("host_role")) for r in classified)
    age_band_counts = Counter(str(r["host"].get("host_age_band")) for r in classified)
    acquisition_counts = Counter(str(r["host"].get("acquisition_day")) for r in classified)
    retest_counts = Counter(
        str((r.get("first_row") or {}).get("retest_reopen_channel"))
        for r in classified if r.get("first_row") is not None
    )
    day_counts: dict[str, Counter] = defaultdict(Counter)
    wave_counts: dict[str, Counter] = defaultdict(Counter)
    for row in reported_all_days:
        day_counts[str(row["simulated_day"])][str(row["disposition"])] += 1
        wave_counts[str(row.get("wave") or "")][str(row["disposition"])] += 1
    return {
        "all_infected_host_day_dispositions_reported_capacity_days": {
            "counts": _counter_payload(Counter(str(r["disposition"]) for r in reported_all_days)),
            "shares": _shares(
                dict(Counter(str(r["disposition"]) for r in reported_all_days)),
                len(reported_all_days),
            ),
            "row_count": len(reported_all_days),
        },
        "unreported_capacity_host_days_through_day31": len(unreported31),
        "opportunity_orderings": _opportunity_distributions(classified),
        "days_since_infection_at_first_reported_opportunity_histogram": _histogram(first_ages),
        "post_window_day32_34": {
            "starved_hosts_rostered_while_infected": len({
                row["host_id"] for row in starved_post if row.get("disposition") == "rostered"
            }),
            "starved_hosts_crew_wave_rostered_while_infected": len({
                row["host_id"] for row in starved_post
                if row.get("disposition") == "rostered" and row.get("wave") == "crew_wave"
            }),
            "host_day_rows": len(starved_post),
        },
        "passive_specimen_receipt_while_infected": {
            "starved_hosts_through_day31": len(passive31),
            "starved_hosts_day32_34": len(passive_post),
        },
        "starved_counts_by_role": _counter_payload(role_counts),
        "starved_shares_by_role": _shares(dict(role_counts), len(classified)),
        "starved_counts_by_age_band": _counter_payload(age_band_counts),
        "starved_shares_by_age_band": _shares(dict(age_band_counts), len(classified)),
        "starved_counts_by_acquisition_day": _counter_payload(acquisition_counts),
        "starved_shares_by_acquisition_day": _shares(dict(acquisition_counts), len(classified)),
        "first_reported_opportunity_counts_by_retest_channel": _counter_payload(retest_counts),
        "first_reported_opportunity_shares_by_retest_channel": _shares(
            dict(retest_counts), sum(retest_counts.values()),
        ),
        "reported_host_day_dispositions_by_roster_day": {
            day: {
                "counts": _counter_payload(counts),
                "shares_within_day": _shares(dict(counts), sum(counts.values())),
            }
            for day, counts in sorted(day_counts.items(), key=lambda item: int(item[0]))
        },
        "reported_host_day_dispositions_by_wave": {
            wave: {
                "counts": _counter_payload(counts),
                "shares_within_wave": _shares(dict(counts), sum(counts.values())),
            }
            for wave, counts in sorted(wave_counts.items())
        },
        "perfect_assay_diagnostic_bounds": dict(
            obs_base.waterfall(payload).get("diagnostic_bounds") or {},
        ),
    }


def reduce_cell_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Reduce one artifact into the frozen cell-level reach quantities."""
    direct = _direct_waterfall(payload)
    hosts = _infected_hosts(payload)
    day_rows = [
        row for row in _host_day_records(payload)
        if str(row.get("infection_status") or "infected").lower() == "infected"
    ]
    classified, first_failures = _classify_starved_hosts(
        direct["starved_host_ids"], hosts, day_rows,
    )
    first = _first_distribution(classified)
    unflagged = [
        record for record in classified
        if not record["unreported_gap_before_first_reported"]
    ]
    flagged = [
        record for record in classified
        if record["unreported_gap_before_first_reported"]
    ]
    contrast = _contrast(first)
    obs_row = obs_base.waterfall(payload)
    obs_residual = int(obs_row["counts"]["capacity_or_eligibility_starved"])
    reach_reconciliation = _reach_reconciliation(payload)
    failures = set(reach_reconciliation["failures"])
    failures.update(obs_row["reconciliation"]["failures"])
    failures.update(first_failures)
    execution = payload.get("execution_provenance") or {}
    return {
        "theta": float((payload.get("dp_union") or {}).get("theta")),
        "seed": int((payload.get("dp_union") or {}).get("seed")),
        "replica_index": execution.get("replica_index"),
        "cpu_model": execution.get("cpu_model"),
        "instance_type": execution.get("instance_type"),
        "batch": execution.get("batch") or {},
        "direct_waterfall": {
            "counts": direct["counts"],
            "through_day31_first_nonseeded_infections": direct["through_day31_first_nonseeded_infections"],
            "direct_starved_count": len(direct["starved_host_ids"]),
        },
        "obs_attrib_residual_starved_count": obs_residual,
        "direct_minus_obs_attrib_residual": len(direct["starved_host_ids"]) - obs_residual,
        "first_opportunity": first,
        "unreported_gap_before_first_reported": {
            "flagged_count": len(flagged),
            "unflagged_count": len(unflagged),
            "including_flagged": first,
            "excluding_flagged": _first_distribution(unflagged),
            "flagged_only": _first_distribution(flagged),
            "paired_contrast_including_flagged": contrast,
            "paired_contrast_excluding_flagged": _contrast(
                _first_distribution(unflagged),
            ),
        },
        "paired_contrast": contrast,
        "secondary": _secondary_diagnostics(payload, classified, day_rows),
        "reconciliation": {"passed": not failures, "failures": sorted(failures)},
    }


def _augmented_row(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    row = reduce_cell_payload(payload)
    row["artifact"] = str(path)
    row["artifact_bytes"] = path.stat().st_size
    row["artifact_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    placement, expected, observed = obs_cpu._placement_failures(path, row, payload)
    failures = set(row["reconciliation"]["failures"]) | set(placement)
    if row.get("theta") != FROZEN_THETA:
        failures.add("theta_not_frozen")
    if row.get("seed") not in FROZEN_SEEDS:
        failures.add("seed_not_frozen")
    row["reconciliation"] = {"passed": not failures, "failures": sorted(failures)}
    row["cpu_family_expected"] = expected
    row["cpu_family_observed"] = observed
    row["canonical_stripped_sha256"] = obs_cpu._canonical_stripped_sha256(payload)
    return row


def _cell_identity(row: dict[str, Any]) -> str | None:
    replica = row.get("replica_index")
    if not isinstance(replica, int) or replica not in REPLICA_CPU_FAMILY:
        return None
    try:
        return _identity(int(row["seed"]), replica)
    except (TypeError, ValueError):
        return None


def _identity_audit(rows: list[dict[str, Any]]) -> dict[str, Any]:
    observed = [identity for identity in (_cell_identity(row) for row in rows) if identity]
    counts = Counter(observed)
    expected = set(_expected_identities())
    return {
        "expected_cell_count": len(expected),
        "observed_cell_count": len(rows),
        "missing_cell_identities": sorted(expected - set(observed)),
        "unexpected_cell_identities": sorted(set(observed) - expected),
        "duplicate_cell_identities": sorted(key for key, count in counts.items() if count > 1),
        "identity_reconciled": len(rows) == len(expected) and set(observed) == expected and all(count == 1 for count in counts.values()),
    }


def _seed_largest_unconditional(replicates: list[dict[str, Any]]) -> str | None:
    pooled = Counter()
    for row in replicates:
        pooled.update(row["first_opportunity"]["unconditional_counts"])
    if not pooled:
        return None
    highest = max(pooled.values())
    winners = sorted(key for key, count in pooled.items() if count == highest)
    return winners[0] if len(winners) == 1 else None


def _reduce_seed(rows: list[dict[str, Any]]) -> dict[str, Any]:
    rows = sorted(rows, key=lambda row: int(row["replica_index"]))
    indices = [int(row["replica_index"]) for row in rows]
    complete = indices == [0, 1, 2]
    deltas = [row["paired_contrast"]["delta"] for row in rows]
    votes = [row["paired_contrast"]["vote"] for row in rows]
    counted = Counter(vote for vote in votes if vote in {"capacity", "eligibility", "no-material-separation"})
    direction = "unstable"
    if counted:
        candidate, count = counted.most_common(1)[0]
        direction = candidate if count >= 2 else "unstable"
    seed_delta = _median([float(delta) for delta in deltas if delta is not None])
    hashes = {
        str(row.get("cpu_family_expected")): row.get("canonical_stripped_sha256")
        for row in rows
    }
    return {
        "replicates": rows,
        "replica_indices": indices,
        "complete_replica_set": complete,
        "deltas": deltas,
        "replicate_median_delta": seed_delta,
        "votes": votes,
        "direction": direction if complete else "invalid_incomplete_replica_set",
        "vote_valid": complete,
        "largest_unconditional_category_pooled_replicas": _seed_largest_unconditional(rows),
        "canonical_stripped_sha256_by_cpu_family": hashes,
        "canonical_distinct_hash_count": len({value for value in hashes.values() if value}),
        "canonical_bit_identical_across_replicas": len(rows) == 3 and len({value for value in hashes.values() if value}) == 1,
    }


def _classification(seeds: dict[str, dict[str, Any]]) -> dict[str, Any]:
    complete = [seed for seed in seeds.values() if seed["complete_replica_set"]]
    measurement_complete = len(complete) == len(FROZEN_SEEDS) and sorted(map(int, seeds)) == FROZEN_SEEDS
    directions = [seed["direction"] for seed in complete]
    seed_deltas = [
        float(seed["replicate_median_delta"]) for seed in complete
        if seed["replicate_median_delta"] is not None
    ]
    median_delta = _median(seed_deltas)
    median_abs_delta = _median([abs(value) for value in seed_deltas])
    if not measurement_complete:
        label = "measurement incomplete"
    elif directions.count("capacity") >= 4 and (median_delta or 0.0) >= MATERIALITY:
        label = "capacity"
    elif directions.count("eligibility") >= 4 and (median_delta or 0.0) <= -MATERIALITY:
        label = "eligibility"
    elif (
        directions.count("no-material-separation") >= 4
        and median_abs_delta is not None
        and median_abs_delta < MATERIALITY
    ):
        label = "no-material-separation"
    else:
        label = "inconclusive"
    largest_counts = Counter(
        seed["largest_unconditional_category_pooled_replicas"]
        for seed in complete
        if seed["largest_unconditional_category_pooled_replicas"]
    )
    return {
        "measurement_complete": measurement_complete,
        "complete_seed_count": len(complete),
        "direction_seed_votes": dict(Counter(directions)),
        "median_per_seed_replicate_median_delta": median_delta,
        "median_absolute_per_seed_delta": median_abs_delta,
        "classification": label,
        "largest_unconditional_category_seed_counts": dict(largest_counts),
        "independent_largest_categories_at_least_4_of_5": sorted(
            key for key, count in largest_counts.items() if count >= 4
        ),
    }


def _invalid_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "artifact": row["artifact"],
            "theta": row["theta"],
            "seed": row["seed"],
            "replica_index": row["replica_index"],
            "cpu_family_expected": row.get("cpu_family_expected"),
            "cpu_family_observed": row.get("cpu_family_observed"),
            "failures": row["reconciliation"]["failures"],
        }
        for row in rows if not row["reconciliation"]["passed"]
    ]


def _validation_summary(paths: list[Path]) -> dict[str, Any]:
    reports = []
    for path in sorted(paths):
        report = json.loads(path.read_text(encoding="utf-8"))
        reports.append({
            "artifact": str(path),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "cpu_family": report.get("cpu_family"),
            "artifacts_equal": report.get("artifacts_equal"),
            "differing_top_level_keys": report.get("differing_top_level_keys"),
            "reach_provenance": report.get("reach_provenance"),
            "instrumented_artifact_bytes": report.get("instrumented_artifact_bytes"),
            "instrumented_execution_provenance": report.get("instrumented_execution_provenance"),
        })
    required = {"c6i", "c7i", "c7a"}
    return {
        "reports": reports,
        "required_cpu_families": sorted(required),
        "complete_cpu_family_set": {str(r.get("cpu_family")) for r in reports} == required,
        "all_equal": bool(reports) and all(r.get("artifacts_equal") is True for r in reports),
        "all_reach_nonempty": bool(reports) and all(
            (r.get("reach_provenance") or {}).get("infected_roster_host_day_rows", 0) > 0
            for r in reports
        ),
        "all_within_compactness_gate": bool(reports) and all(
            int(r.get("instrumented_artifact_bytes") or ARTIFACT_SIZE_GATE_BYTES + 1) <= ARTIFACT_SIZE_GATE_BYTES
            for r in reports
        ),
    }


def reduce_cells(paths: list[Path], validation_paths: list[Path] | None = None) -> dict[str, Any]:
    """Reduce exactly the frozen 15 reach cells without substitution."""
    rows = [_augmented_row(path) for path in paths]
    validation = _validation_summary(validation_paths or [])
    validation_field_change = any(
        report.get("artifacts_equal") is not True
        or bool(report.get("differing_top_level_keys"))
        for report in validation["reports"]
    )
    if validation_field_change:
        for row in rows:
            failures = set(row["reconciliation"]["failures"])
            failures.add("validation_non_instrumentation_artifact_field_changed")
            row["reconciliation"] = {"passed": False, "failures": sorted(failures)}
    identities = [_cell_identity(row) for row in rows]
    counts = Counter(identity for identity in identities if identity)
    expected = set(_expected_identities())
    valid_rows = [
        row for row, identity in zip(rows, identities, strict=True)
        if row["reconciliation"]["passed"]
        and identity in expected
        and counts[identity] == 1
    ]
    grouped: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for row in valid_rows:
        grouped[int(row["seed"])].append(row)
    seeds = {str(seed): _reduce_seed(grouped[seed]) for seed in sorted(grouped)}
    classification = _classification(seeds)
    ordered_digests = [
        str(row["artifact_sha256"])
        for row in sorted(rows, key=lambda item: str(item["artifact"]))
    ]
    ordered_checksum = hashlib.sha256(
        "".join(ordered_digests).encode("ascii"),
    ).hexdigest() if ordered_digests else None
    return {
        "readout_id": READOUT_ID,
        "frozen_theta": FROZEN_THETA,
        "frozen_seeds": FROZEN_SEEDS,
        "materiality_threshold": MATERIALITY,
        "ordered_artifact_checksum": ordered_checksum,
        "ordered_artifact_checksum_definition": (
            "sha256 of ASCII concatenated lowercase per-artifact sha256 digests "
            "in lexicographic artifact-path order"
        ),
        "cell_count": len(rows),
        "valid_cell_count": len(valid_rows),
        "invalid_cells": _invalid_rows(rows),
        "artifact_identity": _identity_audit(rows),
        "cpu_family_assignment": {str(k): v for k, v in sorted(REPLICA_CPU_FAMILY.items())},
        "cpu_family_summary": {
            family: {
                "assigned_replica_index": replica,
                "compute_environment": CPU_COMPUTE_ENVIRONMENT[family],
                "job_queue": CPU_JOB_QUEUE[family],
                "cell_count": sum(1 for row in rows if row.get("cpu_family_expected") == family),
                "valid_cell_count": sum(1 for row in valid_rows if row.get("cpu_family_expected") == family),
                "cpu_models": sorted({str(row.get("cpu_model")) for row in rows if row.get("cpu_family_expected") == family and row.get("cpu_model")}),
                "instance_types": sorted({str(row.get("instance_type")) for row in rows if row.get("cpu_family_expected") == family and row.get("instance_type")}),
            }
            for replica, family in sorted(REPLICA_CPU_FAMILY.items())
        },
        "seeds": seeds,
        **classification,
        "validation": validation,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("artifacts", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    cell_paths = sorted(args.artifacts.rglob("cell_t*_s*_r*_*.json"))
    validation_paths = sorted(args.artifacts.rglob("validation_t*_s*_*.json"))
    reduction = reduce_cells(cell_paths, validation_paths)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(reduction, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE {args.out} cells={reduction['cell_count']} valid={reduction['valid_cell_count']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

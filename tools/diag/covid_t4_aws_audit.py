#!/usr/bin/env python3
"""Read-only AWS-artifact audit for the frozen Day-31 Mizumoto T4 shortfall.

This tool consumes archived COVID campaign cell JSONs once, extracts only compact
specimen/testing/clinical-state summaries, and writes machine-readable aggregate
evidence.  It intentionally has no write path into ``crusher_labs/``, ``engines/``,
``data/``, or campaign execution receipts.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import multiprocessing as mp
import statistics
import subprocess
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from campaigns.covid.dp_union_04.readout import (  # noqa: E402
    _extract_ex_index_capture_counts,
    _is_founder,
    _seeded_agent_ids,
)

MIZUMOTO_THROUGH_DAY = 31
T4_TARGET_BAND = (0.44, 0.50)
CREW_WAVE = "crew_wave"
CLINICAL_SEVERITIES = {"mild", "moderate", "severe_critical"}
FORBIDDEN_TOKENS = (
    b"covid.H5",
    b"covid.T3",
    b"gm_blind_val_02",
    b"GM-BLIND-VAL-02",
)
PUBLISHED_MIZUMOTO_DAILY_TESTS = {
    16: 31,
    17: 71,
    18: 171,
    19: 6,
    20: 57,
    21: 103,
    23: 53,
    24: 221,
    26: 217,
    27: 289,
    28: 504,
    29: 681,
    30: 607,
    31: 52,
}
PUBLISHED_CREW_WAVE_TESTS_DAY34 = 831

COUNTER_KEYS = (
    "clinical_miz_positive",
    "clinical_miz_positive_retest",
    "clinical_miz_positive_nonretest",
    "severity_clinical_miz_positive",
    "clinical_all_positive",
    "severity_miz_positive",
    "severity_unique_miz_positive",
    "severity_infected_eligible",
    "presentation_infected_eligible_day31",
    "severity_confirmed_eligible",
    "severity_confirmed_eligible_day31",
    "age_infected_eligible",
    "age_severity_infected_eligible",
    "age_severity_confirmed_eligible",
    "age_severity_confirmed_eligible_day31",
    "age_severity_unique_miz_positive",
    "age_confirmed_eligible",
    "age_confirmed_eligible_day31",
    "role_infected_eligible",
    "role_confirmed_eligible",
    "role_confirmed_eligible_day31",
    "positive_days_since_infection_hist",
    "positive_acquisition_day_hist",
    "positive_specimen_day_hist",
    "selection_dispositions",
    "selection_reopen_channels",
    "selection_selected_reopen_channels",
    "retest_specimen_reopen_channels",
    "positive_retest_reopen_channels",
    "positive_retest_clinical_channels",
    "selection_infected_tiers",
    "infection_status_specimens",
    "infection_status_positive",
    "recorded_onsets_by_severity",
    "onset_recording_channel_counts",
    "firewall_token_hits",
)

SCALAR_METRICS = (
    "infections_total",
    "capture_serial_icc",
    "t4_asymptomatic_share",
    "t4_positive_specimens",
    "t4_currently_asymptomatic",
    "t4_currently_symptomatic",
    "t4_unique_positive_agents",
    "t4_duplicate_positive_specimens",
    "t4_positive_retests",
    "t4_first_positive_retests",
    "t4_positive_retest_true",
    "t4_positive_retest_false",
    "t4_asymptomatic_positive_retest_true",
    "t4_asymptomatic_positive_retest_false",
    "t4_asymptomatic_share_retest_true",
    "t4_asymptomatic_share_retest_false",
    "t4_asymptomatic_share_excluding_positive_retests",
    "t4_retest_specimens",
    "t4_negative_retest_specimens",
    "mizumoto_specimens",
    "positive_specimens_all",
    "positive_specimens_post31",
    "positive_specimens_post31_asymptomatic",
    "all_positive_currently_asymptomatic",
    "all_positive_asymptomatic_share",
    "post31_positive_asymptomatic_share",
    "positive_days_since_infection_mean",
    "positive_acquisition_day_mean",
    "positive_specimen_day_mean",
    "crew_wave_positive_specimens",
    "published_capacity_pre31",
    "rostered_pre31",
    "unspent_pre31",
    "active_clinical_miz_positive",
    "subclinical_miz_positive",
    "true_never_symptomatic_miz_positive",
    "recorded_onsets_total",
    "active_clinical_positive_without_dated_onset_lower_bound",
)

CONTRAST_SPECS = {
    "arm_1a_vs_arm_0": ("arm_1a_subclinical", "arm_0_control", (5620.0, 10000.0), "ashore"),
    "arm_2_vs_arm_0": ("arm_2_ct_pcr_tail", "arm_0_control", (5620.0, 10000.0), "ashore"),
    "arm_2_3_vs_arm_3": ("arm_2_3_agnostic", "arm_3_puhach_corr", (1000.0, 1780.0, 3160.0), "ashore"),
    "arm_1a_2_3_vs_arm_2_3": ("arm_1a_2_3_agnostic", "arm_2_3_agnostic", (1000.0, 1780.0, 3160.0), "ashore"),
    "arm_1a_1b_2_3_vs_arm_1a_2_3": (
        "arm_1a_1b_2_3_full",
        "arm_1a_2_3_agnostic",
        (1000.0, 1780.0, 3160.0),
        "ashore",
    ),
}

CONTRAST_METRICS = (
    ("t4_share", ("t4_asymptomatic_share",)),
    ("capture_serial_icc", ("capture_serial_icc",)),
    ("t4_positive_specimens", ("t4_positive_specimens",)),
    ("t4_asymptomatic_positive_specimens", ("t4_currently_asymptomatic",)),
    ("active_clinical_positive_specimens", ("active_clinical_miz_positive",)),
    ("subclinical_positive_specimens", ("subclinical_miz_positive",)),
    ("true_never_symptomatic_positive_specimens", ("true_never_symptomatic_miz_positive",)),
    ("post_clinical_pcr_tail_positive_specimens", ("clinical_miz_positive", "post_clinical_pcr_tail")),
    ("preonset_clinical_positive_specimens", ("clinical_miz_positive", "preonset_clinical")),
    ("preonset_subclinical_positive_specimens", ("clinical_miz_positive", "preonset_subclinical")),
    ("positive_days_since_infection_mean", ("positive_days_since_infection_mean",)),
    ("positive_acquisition_day_mean", ("positive_acquisition_day_mean",)),
    ("retest_specimens_pre31", ("t4_retest_specimens",)),
    ("positive_retests_pre31", ("t4_positive_retests",)),
    ("symptomatic_or_contact_specimens_pre31", ("tiers", "symptomatic_or_contact", "total")),
    ("age_75_plus_or_comorbid_specimens_pre31", ("tiers", "age_75_plus_or_comorbid", "total")),
    ("age_65_74_specimens_pre31", ("tiers", "age_65_74", "total")),
    ("other_passengers_specimens_pre31", ("tiers", "other_passengers", "total")),
    ("crew_tier_specimens_pre31", ("tiers", "crew", "total")),
)


def _clean_counter(counter: Mapping[str, Any]) -> dict[str, Any]:
    return {str(key): value for key, value in sorted(counter.items(), key=lambda item: str(item[0]))}


def _inc(counter: Counter[str], key: Any, amount: int = 1) -> None:
    counter[str(key)] += int(amount)


def _median(values: Iterable[float | int | None]) -> float | None:
    finite = [float(value) for value in values if value is not None and math.isfinite(float(value))]
    return float(statistics.median(finite)) if finite else None


def _mean(values: Iterable[float | int | None]) -> float | None:
    finite = [float(value) for value in values if value is not None and math.isfinite(float(value))]
    return float(statistics.fmean(finite)) if finite else None


def _wave(row: Mapping[str, Any]) -> str:
    return str(row.get("wave") or "")


def _is_mizumoto_row(row: Mapping[str, Any]) -> bool:
    day = row.get("day")
    return (
        day is not None
        and int(day) <= MIZUMOTO_THROUGH_DAY
        and _wave(row).strip().lower() != CREW_WAVE
    )


def classify_specimen_state(
    row: Mapping[str, Any],
    eventual_severity: str | None = None,
) -> str:
    """Classify one positive specimen into specimen-time clinical states.

    ``eventual_severity`` is the end-of-run infection severity from
    ``funnel_hosts``. It is required because a specimen taken before onset can
    predate the runtime severity assignment and otherwise look identical to a
    true never-symptomatic infection in the specimen row.
    """
    peak = str(eventual_severity or row.get("symptom_severity_peak") or "").strip().lower()
    currently_clinical = bool(row.get("currently_symptomatic_at_specimen", False))
    currently_any = bool(row.get("currently_any_symptom_at_specimen", False))
    ever_clinical = bool(row.get("ever_symptomatic_by_specimen", False))
    subclinical_at_swab = bool(row.get("subclinical_at_specimen", False))
    if currently_clinical:
        return "active_clinical"
    if ever_clinical:
        return "post_clinical_pcr_tail"
    if subclinical_at_swab:
        return "active_subclinical" if currently_any else "post_or_cleared_subclinical"
    if peak == "asymptomatic":
        return "true_never_symptomatic"
    if peak == "subclinical":
        return "preonset_subclinical"
    if peak in CLINICAL_SEVERITIES:
        return "preonset_clinical"
    return "unclassified"


def _tuple_dicts(
    section: Mapping[str, Any],
    schema_key: str,
    rows_key: str,
) -> Iterable[dict[str, Any]]:
    schema = section.get(schema_key)
    rows = section.get(rows_key)
    if not isinstance(schema, list) or not isinstance(rows, list):
        return ()
    return (dict(zip(schema, row, strict=False)) for row in rows if isinstance(row, list))


def _init_nested() -> defaultdict[str, Counter[str]]:
    return defaultdict(Counter)


def _cell_meta(cell: Mapping[str, Any]) -> dict[str, Any]:
    meta = cell.get("cell") if isinstance(cell.get("cell"), Mapping) else {}
    return {
        "seed": int(meta.get("seed") or cell.get("seed") or 0),
        "theta": float(meta.get("theta") or cell.get("theta") or 0.0),
        "arm_id": str(meta.get("arm_id") or cell.get("arm_id") or ""),
        "stratum": str(meta.get("prestratified_kagoshima_stratum") or "ashore"),
    }


def _summarize_specimen_log(
    cell: Mapping[str, Any],
    day: defaultdict[str, Counter[str]],
    day_roles: defaultdict[str, Counter[str]],
    waves: defaultdict[str, Counter[str]],
    roles: defaultdict[str, Counter[str]],
) -> dict[str, Any]:
    rows = cell.get("campaign_specimen_log")
    if not isinstance(rows, list):
        rows = []
    counters = {key: Counter() for key in COUNTER_KEYS}
    miz_positive_counts: Counter[str] = Counter()
    cabin_rows = cell.get("cabin_roster") if isinstance(cell.get("cabin_roster"), list) else []
    age_by_agent = {
        int(row["agent_id"]): str(row.get("age_band") or "unknown")
        for row in cabin_rows
        if isinstance(row, Mapping) and row.get("agent_id") is not None
    }
    funnel_hosts = cell.get("funnel_hosts") if isinstance(cell.get("funnel_hosts"), Mapping) else {}
    first_positive: dict[str, Mapping[str, Any]] = {}
    positive_log_rows: dict[tuple[int, int], Mapping[str, Any]] = {}
    metrics: dict[str, Any] = {
        "mizumoto_specimens": 0,
        "t4_positive_specimens": 0,
        "t4_currently_symptomatic": 0,
        "t4_positive_retests": 0,
        "t4_positive_retest_true": 0,
        "t4_positive_retest_false": 0,
        "t4_asymptomatic_positive_retest_true": 0,
        "t4_asymptomatic_positive_retest_false": 0,
        "t4_retest_specimens": 0,
        "t4_negative_retest_specimens": 0,
        "positive_specimens_all": 0,
        "positive_specimens_post31": 0,
        "positive_specimens_post31_asymptomatic": 0,
        "all_positive_currently_asymptomatic": 0,
        "crew_wave_positive_specimens": 0,
        "crew_wave_positive_pre31_violations": 0,
    }
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        row_day = int(row.get("day") or -1)
        day_key = str(row_day)
        wave = _wave(row) or "unclassified"
        role = str(row.get("role") or "unknown")
        positive = bool(row.get("positive"))
        retest = bool(row.get("retest"))
        role_day_key = f"{day_key}|{role}"
        _inc(day[day_key], "specimens")
        _inc(day_roles[role_day_key], "specimens")
        _inc(waves[wave], "specimens")
        _inc(roles[role], "specimens")
        miz = _is_mizumoto_row(row)
        if miz:
            metrics["mizumoto_specimens"] += 1
            metrics["t4_retest_specimens"] += int(retest)
            metrics["t4_negative_retest_specimens"] += int(retest and not positive)
        if not positive:
            continue
        agent_key = str(row.get("agent_id"))
        first_positive.setdefault(agent_key, row)
        metrics["positive_specimens_all"] += 1
        metrics["positive_specimens_post31"] += int(row_day > MIZUMOTO_THROUGH_DAY)
        metrics["crew_wave_positive_specimens"] += int(wave.lower() == CREW_WAVE)
        metrics["crew_wave_positive_pre31_violations"] += int(
            wave.lower() == CREW_WAVE and row_day <= MIZUMOTO_THROUGH_DAY,
        )
        _inc(day[day_key], "positive")
        _inc(day_roles[role_day_key], "positive")
        _inc(waves[wave], "positive")
        _inc(roles[role], "positive")
        funnel_row = funnel_hosts.get(agent_key) if isinstance(funnel_hosts, Mapping) else None
        if isinstance(funnel_row, Mapping):
            eventual_severity = str(
                funnel_row.get("symptom_severity_peak") or "undetermined_or_not_yet_presenting"
            )
        else:
            eventual_severity = str(row.get("symptom_severity_peak") or "")
        state = classify_specimen_state(row, eventual_severity or None)
        if row.get("agent_id") is not None:
            audited_row = dict(row)
            audited_row["_audit_clinical_state"] = state
            positive_log_rows[(int(row["agent_id"]), row_day)] = audited_row
        _inc(counters["clinical_all_positive"], state)
        currently_symptomatic = bool(row.get("currently_symptomatic_at_specimen", False))
        metrics["all_positive_currently_asymptomatic"] += int(not currently_symptomatic)
        metrics["positive_specimens_post31_asymptomatic"] += int(
            row_day > MIZUMOTO_THROUGH_DAY and not currently_symptomatic,
        )
        if not currently_symptomatic:
            _inc(day[day_key], "asymptomatic_positive")
            _inc(day_roles[role_day_key], "asymptomatic_positive")
            _inc(waves[wave], "asymptomatic_positive")
            _inc(roles[role], "asymptomatic_positive")
        else:
            _inc(day[day_key], "symptomatic_positive")
            _inc(day_roles[role_day_key], "symptomatic_positive")
            _inc(waves[wave], "symptomatic_positive")
            _inc(roles[role], "symptomatic_positive")
        if not miz:
            continue
        metrics["t4_positive_specimens"] += 1
        metrics["t4_currently_symptomatic"] += int(currently_symptomatic)
        metrics["t4_positive_retests"] += int(retest)
        metrics["t4_positive_retest_true"] += int(retest)
        metrics["t4_positive_retest_false"] += int(not retest)
        metrics["t4_asymptomatic_positive_retest_true"] += int(retest and not currently_symptomatic)
        metrics["t4_asymptomatic_positive_retest_false"] += int(not retest and not currently_symptomatic)
        _inc(miz_positive_counts, agent_key)
        severity_key = str(eventual_severity or "undetermined_or_not_yet_presenting")
        _inc(counters["clinical_miz_positive"], state)
        _inc(counters["clinical_miz_positive_retest" if retest else "clinical_miz_positive_nonretest"], state)
        _inc(counters["severity_clinical_miz_positive"], f"{severity_key}|{state}")
        _inc(counters["severity_miz_positive"], severity_key)
    duplicate_positive = sum(count - 1 for count in miz_positive_counts.values())
    first_rows = [row for row in first_positive.values() if _is_mizumoto_row(row)]
    first_asym = sum(not bool(row.get("currently_symptomatic_at_specimen", False)) for row in first_rows)
    for row in first_rows:
        funnel_row = funnel_hosts.get(str(row.get("agent_id"))) if isinstance(funnel_hosts, Mapping) else None
        if isinstance(funnel_row, Mapping):
            severity_key = str(
                funnel_row.get("symptom_severity_peak") or "undetermined_or_not_yet_presenting"
            )
        else:
            severity_key = str(row.get("symptom_severity_peak") or "undetermined_or_not_yet_presenting")
        age_key = age_by_agent.get(int(row["agent_id"]) if row.get("agent_id") is not None else -1, "unknown")
        _inc(counters["severity_unique_miz_positive"], severity_key)
        _inc(counters["age_severity_unique_miz_positive"], f"{age_key}|{severity_key}")
    metrics.update({
        "t4_unique_positive_agents": len(first_rows),
        "t4_duplicate_positive_specimens": duplicate_positive,
        "t4_unique_currently_asymptomatic": first_asym,
        "t4_unique_asymptomatic_share": (first_asym / len(first_rows)) if first_rows else None,
        "t4_first_positive_retests": sum(bool(row.get("retest")) for row in first_rows),
        "positive_log_rows": positive_log_rows,
    })
    return {"metrics": metrics, "counters": counters}


def _summarize_observation(
    cell: Mapping[str, Any],
    counters: dict[str, Counter[str]],
    tiers: defaultdict[str, Counter[str]],
    positive_log_rows: Mapping[tuple[int, int], Mapping[str, Any]],
    selected_channels: Mapping[tuple[int, int], str] | None = None,
) -> dict[str, Any]:
    observation = cell.get("observation_provenance")
    if not isinstance(observation, Mapping):
        return {}
    metrics: dict[str, Any] = {
        "observation_positive_rows": 0,
        "observation_positive_log_mismatches": 0,
        "prior_negative_specimens_pre31": 0,
        "prior_negative_positive_pre31": 0,
    }
    first_positive_hosts: set[int] = set()
    for row in _tuple_dicts(observation, "tuple_schema", "specimens"):
        day = int(row.get("simulated_day") or -1)
        tier = str(row.get("tier") or "unclassified")
        positive = bool(row.get("assay_positive"))
        host_id = row.get("host_id")
        wave = str(row.get("wave") or "")
        pre31 = day <= MIZUMOTO_THROUGH_DAY and wave.lower() != CREW_WAVE
        if pre31:
            _inc(tiers[tier], "total")
            _inc(counters["infection_status_specimens"], str(row.get("infection_status") or "unknown"))
            metrics["prior_negative_specimens_pre31"] += int(bool(row.get("prior_negative_specimen")))
            if bool(row.get("prior_negative_specimen")) and host_id is not None:
                channel = (selected_channels or {}).get((int(host_id), day), "unrecorded")
                _inc(counters["retest_specimen_reopen_channels"], channel)
        if not positive:
            continue
        metrics["observation_positive_rows"] += 1
        log_row = positive_log_rows.get((int(host_id), day)) if host_id is not None else None
        if host_id is None or log_row is None:
            metrics["observation_positive_log_mismatches"] += 1
        if pre31:
            _inc(tiers[tier], "positive")
            if log_row is not None and bool(log_row.get("currently_symptomatic_at_specimen", False)):
                _inc(tiers[tier], "symptomatic_positive")
            elif log_row is not None:
                _inc(tiers[tier], "asymptomatic_positive")
            _inc(counters["infection_status_positive"], str(row.get("infection_status") or "unknown"))
            if bool(row.get("prior_negative_specimen")) and host_id is not None:
                channel = (selected_channels or {}).get((int(host_id), day), "unrecorded")
                _inc(counters["positive_retest_reopen_channels"], channel)
                if log_row is not None:
                    state = str(log_row.get("_audit_clinical_state") or classify_specimen_state(log_row))
                    _inc(counters["positive_retest_clinical_channels"], f"{channel}|{state}")
            metrics["prior_negative_positive_pre31"] += int(bool(row.get("prior_negative_specimen")))
        if pre31 and host_id is not None and int(host_id) not in first_positive_hosts:
            first_positive_hosts.add(int(host_id))
            dsi = row.get("days_since_infection_at_draw")
            acq = row.get("infection_acquisition_day_or_uninfected")
            if dsi is not None:
                _inc(counters["positive_days_since_infection_hist"], int(dsi))
            if isinstance(acq, int):
                _inc(counters["positive_acquisition_day_hist"], int(acq))
            _inc(counters["positive_specimen_day_hist"], day)
    roster_days = observation.get("roster_days")
    declared_pre31 = 0
    rostered_pre31 = 0
    unspent_pre31 = 0
    declared_day34 = 0
    rostered_day34 = 0
    unspent_day34 = 0
    if isinstance(roster_days, list):
        for row in roster_days:
            if not isinstance(row, Mapping):
                continue
            day = int(row.get("day") or -1)
            declared = int(row.get("declared_capacity") or 0)
            rostered = int(row.get("rostered_total") or 0)
            unspent = int(row.get("unspent_capacity") or 0)
            if day <= MIZUMOTO_THROUGH_DAY:
                declared_pre31 += declared
                rostered_pre31 += rostered
                unspent_pre31 += unspent
            if day == 34:
                declared_day34 += declared
                rostered_day34 += rostered
                unspent_day34 += unspent
    metrics.update({
        "published_capacity_pre31": declared_pre31,
        "rostered_pre31": rostered_pre31,
        "unspent_pre31": unspent_pre31,
        "published_capacity_day34": declared_day34,
        "rostered_day34": rostered_day34,
        "unspent_day34": unspent_day34,
    })
    return metrics


def _summarize_reach(cell: Mapping[str, Any], counters: dict[str, Counter[str]]) -> dict[tuple[int, int], str]:
    reach = cell.get("reach_provenance")
    if not isinstance(reach, Mapping):
        return {}
    selected_channels: dict[tuple[int, int], str] = {}
    for row in _tuple_dicts(reach, "infected_roster_host_day_tuple_schema", "infected_roster_host_days"):
        _inc(counters["selection_dispositions"], str(row.get("disposition") or "unknown"))
        _inc(counters["selection_reopen_channels"], str(row.get("retest_reopen_channel") or "unknown"))
        tier = str(row.get("selected_tier_or_empty") or "")
        if tier:
            channel = str(row.get("retest_reopen_channel") or "unknown")
            _inc(counters["selection_infected_tiers"], tier)
            _inc(counters["selection_selected_reopen_channels"], channel)
            if row.get("host_id") is not None and row.get("simulated_day") is not None:
                selected_channels[(int(row["host_id"]), int(row["simulated_day"]))] = channel
    return selected_channels


def _summarize_funnel(cell: Mapping[str, Any], counters: dict[str, Counter[str]]) -> None:
    hosts = cell.get("funnel_hosts")
    if not isinstance(hosts, Mapping):
        return
    roster = cell.get("cabin_roster") if isinstance(cell.get("cabin_roster"), list) else []
    roster_by_id = {
        int(row["agent_id"]): row
        for row in roster
        if isinstance(row, Mapping) and row.get("agent_id") is not None
    }
    seeded_ids = _seeded_agent_ids(cell)
    for aid, row in hosts.items():
        if not isinstance(row, Mapping) or row.get("infection_day") is None:
            continue
        if str(aid) in seeded_ids or bool(row.get("is_seed", False)):
            continue
        infection_day = int(row["infection_day"])
        if not 0 <= infection_day <= 29:
            continue
        severity = str(row.get("symptom_severity_peak") or "undetermined_or_not_yet_presenting")
        roster_row = roster_by_id.get(int(aid), {})
        age = str(roster_row.get("age_band") or "unknown")
        role = str(row.get("role") or roster_row.get("role") or "unknown")
        _inc(counters["severity_infected_eligible"], severity)
        if severity == "asymptomatic":
            presentation_state = "true_never_symptomatic"
        elif severity in CLINICAL_SEVERITIES or severity == "subclinical":
            presented_day = row.get("presented_day")
            timing = (
                "onset_by_day31"
                if presented_day is not None and int(presented_day) <= MIZUMOTO_THROUGH_DAY
                else "no_onset_by_day31"
            )
            presentation_state = f"{severity}_{timing}"
        else:
            presentation_state = "undetermined_or_not_yet_presenting"
        _inc(counters["presentation_infected_eligible_day31"], presentation_state)
        _inc(counters["age_infected_eligible"], age)
        _inc(counters["age_severity_infected_eligible"], f"{age}|{severity}")
        _inc(counters["role_infected_eligible"], role)
        if row.get("confirmed_day") is not None:
            _inc(counters["severity_confirmed_eligible"], severity)
            _inc(counters["age_confirmed_eligible"], age)
            _inc(counters["age_severity_confirmed_eligible"], f"{age}|{severity}")
            _inc(counters["role_confirmed_eligible"], role)
            if int(row["confirmed_day"]) <= MIZUMOTO_THROUGH_DAY:
                _inc(counters["severity_confirmed_eligible_day31"], severity)
                _inc(counters["age_confirmed_eligible_day31"], age)
                _inc(counters["age_severity_confirmed_eligible_day31"], f"{age}|{severity}")
                _inc(counters["role_confirmed_eligible_day31"], role)


def summarize_artifact(path: str | Path, campaign: str) -> dict[str, Any]:
    """Extract one compact, JSON-serializable audit summary from one raw cell artifact."""
    artifact_path = Path(path)
    raw = artifact_path.read_bytes()
    forbidden = Counter()
    for token in FORBIDDEN_TOKENS:
        count = raw.count(token)
        if count:
            _inc(forbidden, token.decode("utf-8"), count)
    cell = json.loads(raw)
    meta = _cell_meta(cell)
    day: defaultdict[str, Counter[str]] = _init_nested()
    day_roles: defaultdict[str, Counter[str]] = _init_nested()
    waves: defaultdict[str, Counter[str]] = _init_nested()
    roles: defaultdict[str, Counter[str]] = _init_nested()
    tiers: defaultdict[str, Counter[str]] = _init_nested()
    specimen = _summarize_specimen_log(cell, day, day_roles, waves, roles)
    metrics = dict(specimen["metrics"])
    counters = specimen["counters"]
    counters["firewall_token_hits"].update(forbidden)
    positive_log_rows = metrics.pop("positive_log_rows")
    selected_channels = _summarize_reach(cell, counters)
    metrics.update(_summarize_observation(cell, counters, tiers, positive_log_rows, selected_channels))
    _summarize_funnel(cell, counters)
    recorded_onsets = cell.get("recorded_onsets_by_severity")
    recorded_total = 0
    if isinstance(recorded_onsets, Mapping):
        for severity, count in recorded_onsets.items():
            amount = int(count or 0)
            recorded_total += amount
            _inc(counters["recorded_onsets_by_severity"], severity, amount)
    _inc(
        counters["onset_recording_channel_counts"],
        json.dumps(cell.get("onset_recording"), sort_keys=True, separators=(",", ":")),
    )
    metrics["recorded_onsets_total"] = recorded_total
    capture_counts = _extract_ex_index_capture_counts(cell)
    capture = (capture_counts[0] / capture_counts[1]) if capture_counts and capture_counts[1] else None
    positive = int(metrics.get("t4_positive_specimens", 0))
    symptomatic = int(metrics.get("t4_currently_symptomatic", 0))
    asymptomatic = positive - symptomatic
    artifact_t4 = cell.get("mizumoto_day31_t4")
    artifact_counts_match = False
    if isinstance(artifact_t4, Mapping):
        artifact_counts_match = (
            int(artifact_t4.get("positive_specimens", -1)) == positive
            and int(artifact_t4.get("currently_symptomatic", -1)) == symptomatic
            and int(artifact_t4.get("currently_asymptomatic", -1)) == asymptomatic
        )
    retest_true = int(metrics.get("t4_positive_retest_true", 0))
    retest_false = int(metrics.get("t4_positive_retest_false", 0))
    asym_retest_true = int(metrics.get("t4_asymptomatic_positive_retest_true", 0))
    asym_retest_false = int(metrics.get("t4_asymptomatic_positive_retest_false", 0))
    positive_retests = int(metrics.get("t4_positive_retests", 0))
    asym_positive_retests = asym_retest_true
    all_positive = int(metrics.get("positive_specimens_all", 0))
    all_asym = int(metrics.get("all_positive_currently_asymptomatic", 0))
    post_positive = int(metrics.get("positive_specimens_post31", 0))
    post_asym = int(metrics.get("positive_specimens_post31_asymptomatic", 0))

    def hist_mean(counter: Mapping[str, int]) -> float | None:
        total = sum(int(value) for value in counter.values())
        if not total:
            return None
        return sum(float(key) * int(value) for key, value in counter.items()) / total

    metrics.update({
        "t4_asymptomatic_share_retest_true": (asym_retest_true / retest_true) if retest_true else None,
        "t4_asymptomatic_share_retest_false": (asym_retest_false / retest_false) if retest_false else None,
        "t4_asymptomatic_share_excluding_positive_retests": (
            (asymptomatic - asym_positive_retests) / (positive - positive_retests)
            if positive - positive_retests else None
        ),
        "all_positive_asymptomatic_share": (all_asym / all_positive) if all_positive else None,
        "post31_positive_asymptomatic_share": (post_asym / post_positive) if post_positive else None,
        "positive_days_since_infection_mean": hist_mean(counters["positive_days_since_infection_hist"]),
        "positive_acquisition_day_mean": hist_mean(counters["positive_acquisition_day_hist"]),
        "positive_specimen_day_mean": hist_mean(counters["positive_specimen_day_hist"]),
    })
    active_clinical = counters["clinical_miz_positive"].get("active_clinical", 0)
    metrics["active_clinical_positive_without_dated_onset_lower_bound"] = max(
        0,
        active_clinical - recorded_total,
    )
    subclinical = sum(
        counters["clinical_miz_positive"].get(key, 0)
        for key in ("active_subclinical", "post_or_cleared_subclinical", "preonset_subclinical")
    )
    true_never = counters["clinical_miz_positive"].get("true_never_symptomatic", 0)
    summary = {
        "campaign": campaign,
        "artifact_path": str(artifact_path),
        "artifact_name": artifact_path.name,
        "artifact_sha256": hashlib.sha256(raw).hexdigest(),
        "artifact_bytes": len(raw),
        **meta,
        "is_founder": _is_founder(cell),
        "infections_total": int(cell.get("infections_total") or 0),
        "capture_ex_index_confirmed": capture_counts[0] if capture_counts else None,
        "capture_ex_index_eligible": capture_counts[1] if capture_counts else None,
        "capture_serial_icc": capture,
        "t4_currently_asymptomatic": asymptomatic,
        "t4_asymptomatic_share": (asymptomatic / positive) if positive else None,
        "t4_artifact_counts_match": artifact_counts_match,
        "active_clinical_miz_positive": active_clinical,
        "subclinical_miz_positive": subclinical,
        "true_never_symptomatic_miz_positive": true_never,
        "days": {key: _clean_counter(value) for key, value in day.items()},
        "day_roles": {key: _clean_counter(value) for key, value in day_roles.items()},
        "waves": {key: _clean_counter(value) for key, value in waves.items()},
        "roles": {key: _clean_counter(value) for key, value in roles.items()},
        "tiers": {key: _clean_counter(value) for key, value in tiers.items()},
    }
    summary.update({key: value for key, value in metrics.items() if key != "positive_log_rows"})
    for key in COUNTER_KEYS:
        summary[key] = _clean_counter(counters[key])
    return summary


def _summarize_artifact_task(task: tuple[str, str]) -> dict[str, Any]:
    path, campaign = task
    return summarize_artifact(path, campaign)


def collect_artifact_summaries(
    roots: Mapping[str, str | Path],
    *,
    workers: int = 1,
) -> list[dict[str, Any]]:
    tasks: list[tuple[str, str]] = []
    for campaign, root in roots.items():
        for path in sorted(Path(root).glob("*/*.json")):
            tasks.append((str(path), campaign))
    if workers <= 1:
        return [summarize_artifact(path, campaign) for path, campaign in tasks]
    with mp.Pool(processes=workers) as pool:
        return list(pool.imap_unordered(_summarize_artifact_task, tasks, chunksize=1))


def _group_key(summary: Mapping[str, Any]) -> tuple[str, str, float, str]:
    return (
        str(summary["campaign"]),
        str(summary["arm_id"]),
        float(summary["theta"]),
        str(summary["stratum"]),
    )


def _nested_add(target: dict[str, Counter[str]], source: Mapping[str, Mapping[str, int]]) -> None:
    for key, metrics in source.items():
        for metric, value in metrics.items():
            _inc(target[key], metric, int(value))


def _counter_from_rows(rows: Iterable[Mapping[str, Any]], key: str) -> Counter[str]:
    out: Counter[str] = Counter()
    for row in rows:
        for counter_key, value in row.get(key, {}).items():
            _inc(out, counter_key, int(value))
    return out


def _scalar_stats(rows: list[Mapping[str, Any]], metric: str) -> dict[str, Any]:
    values = [row.get(metric) for row in rows]
    finite = [float(value) for value in values if value is not None and math.isfinite(float(value))]
    return {
        "mean": _mean(values),
        "median": _median(values),
        "sum": float(sum(finite)) if finite else 0.0,
        "n_nonnull": len(finite),
    }


def _ratio_counts(counter: Mapping[str, int]) -> dict[str, float | None]:
    total = sum(int(value) for value in counter.values())
    return {
        str(key): (int(value) / total if total else None)
        for key, value in counter.items()
    }


def aggregate_group(rows: list[Mapping[str, Any]]) -> dict[str, Any]:
    """Aggregate compact cell summaries for one campaign/arm/theta/stratum cohort."""
    founders = [row for row in rows if row.get("is_founder")]
    scopes = {"all_cells": rows, "founder_cells": founders}
    out: dict[str, Any] = {"n_cells": len(rows), "n_founder_cells": len(founders)}
    for scope_name, scope_rows in scopes.items():
        positive = sum(int(row.get("t4_positive_specimens") or 0) for row in scope_rows)
        symptomatic = sum(int(row.get("t4_currently_symptomatic") or 0) for row in scope_rows)
        asymptomatic = positive - symptomatic
        scope: dict[str, Any] = {
            "n_rows": len(scope_rows),
            "t4_pooled_positive_specimens": positive,
            "t4_pooled_currently_symptomatic": symptomatic,
            "t4_pooled_currently_asymptomatic": asymptomatic,
            "t4_pooled_asymptomatic_share": (asymptomatic / positive) if positive else None,
            "scalars": {metric: _scalar_stats(scope_rows, metric) for metric in SCALAR_METRICS},
            "counters": {},
            "days": {},
            "day_roles": {},
            "waves": {},
            "roles": {},
            "tiers": {},
        }
        for key in COUNTER_KEYS:
            scope["counters"][key] = _clean_counter(_counter_from_rows(scope_rows, key))
        for nested_key in ("days", "day_roles", "waves", "roles", "tiers"):
            merged: defaultdict[str, Counter[str]] = _init_nested()
            for row in scope_rows:
                _nested_add(merged, row.get(nested_key, {}))
            scope[nested_key] = {key: _clean_counter(value) for key, value in merged.items()}
        clinical = Counter({key: int(value) for key, value in scope["counters"]["clinical_miz_positive"].items()})
        recorded_total = sum(int(row.get("recorded_onsets_total") or 0) for row in scope_rows)
        active_clinical_total = int(clinical.get("active_clinical", 0))
        no_dated_onset_lower_bound = sum(
            int(row.get("active_clinical_positive_without_dated_onset_lower_bound") or 0)
            for row in scope_rows
        )
        scope["recorded_onset_instrument_gap"] = {
            "recorded_onsets_total": recorded_total,
            "active_clinical_positive_pre31": active_clinical_total,
            "min_active_clinical_positive_without_dated_onset": no_dated_onset_lower_bound,
            "lower_bound_share_of_active_clinical_positive": (
                no_dated_onset_lower_bound / active_clinical_total if active_clinical_total else None
            ),
            "lower_bound_share_of_t4_positive_specimens": (
                no_dated_onset_lower_bound / positive if positive else None
            ),
            "recorded_onsets_are_upper_bound_note": (
                "recorded_onsets_by_severity is end-of-run mass across all confirmations; "
                "using it as total possible overlap with pre-Day-31 T4 positives makes the "
                "no-dated-onset count conservative"
            ),
        }
        severity_infected = Counter({key: int(value) for key, value in scope["counters"]["severity_infected_eligible"].items()})
        severity_confirmed = Counter({key: int(value) for key, value in scope["counters"]["severity_confirmed_eligible"].items()})
        scope["clinical_positive_shares"] = _ratio_counts(clinical)
        severity_confirmed_day31 = Counter({
            key: int(value) for key, value in scope["counters"]["severity_confirmed_eligible_day31"].items()
        })
        scope["severity_capture_rates"] = {
            severity: (
                int(severity_confirmed.get(severity, 0)) / int(severity_infected[severity])
                if int(severity_infected.get(severity, 0)) else None
            )
            for severity in sorted(severity_infected)
        }
        scope["severity_capture_rates_day31"] = {
            severity: (
                int(severity_confirmed_day31.get(severity, 0)) / int(severity_infected[severity])
                if int(severity_infected.get(severity, 0)) else None
            )
            for severity in sorted(severity_infected)
        }
        for family in ("age", "role"):
            infected = Counter({key: int(value) for key, value in scope["counters"][f"{family}_infected_eligible"].items()})
            confirmed = Counter({key: int(value) for key, value in scope["counters"][f"{family}_confirmed_eligible"].items()})
            confirmed_day31 = Counter({
                key: int(value) for key, value in scope["counters"][f"{family}_confirmed_eligible_day31"].items()
            })
            scope[f"{family}_capture_rates"] = {
                key: (int(confirmed.get(key, 0)) / int(infected[key]) if int(infected.get(key, 0)) else None)
                for key in sorted(infected)
            }
            scope[f"{family}_capture_rates_day31"] = {
                key: (int(confirmed_day31.get(key, 0)) / int(infected[key]) if int(infected.get(key, 0)) else None)
                for key in sorted(infected)
            }
        out[scope_name] = scope
    return out


def aggregate_cohorts(summaries: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    grouped: defaultdict[tuple[str, str, float, str], list[Mapping[str, Any]]] = defaultdict(list)
    for row in summaries:
        grouped[_group_key(row)].append(row)
    cohorts = {}
    for key, rows in sorted(grouped.items()):
        campaign, arm, theta, stratum = key
        label = f"{campaign}/{arm}/t{int(theta)}/{stratum}"
        cohort = aggregate_group(rows)
        cohort.update({"campaign": campaign, "arm_id": arm, "theta": theta, "stratum": stratum})
        cohorts[label] = cohort
    return cohorts


def _metric_at_path(row: Mapping[str, Any], path: tuple[str, ...]) -> float | None:
    value: Any = row
    missing_counter_is_zero = path[0] in COUNTER_KEYS or path[0] == "tiers"
    for part in path:
        if not isinstance(value, Mapping):
            return 0.0 if missing_counter_is_zero else None
        if part not in value and missing_counter_is_zero:
            return 0.0
        value = value.get(part)
    if value is None:
        return 0.0 if missing_counter_is_zero else None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _delta_summary(values: list[float]) -> dict[str, Any]:
    return {
        "n": len(values),
        "mean_delta": _mean(values),
        "median_delta": _median(values),
        "n_positive": sum(value > 0 for value in values),
        "n_negative": sum(value < 0 for value in values),
        "n_zero": sum(value == 0 for value in values),
    }


def paired_factorial_deltas(summaries: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """Compute paired same-seed v7 mechanism deltas for predeclared factorial contrasts."""
    indexed = {
        (row["arm_id"], float(row["theta"]), row["stratum"], int(row["seed"])): row
        for row in summaries
        if row.get("campaign") == "v7"
    }
    out: dict[str, Any] = {}
    for contrast_id, (treatment, reference, thetas, stratum) in CONTRAST_SPECS.items():
        contrast: dict[str, Any] = {
            "treatment_arm": treatment,
            "reference_arm": reference,
            "stratum": stratum,
            "by_theta": {},
            "pooled": {},
        }
        pooled: dict[str, list[float]] = {name: [] for name, _path in CONTRAST_METRICS}
        for theta in thetas:
            seeds = sorted(
                seed
                for (arm, th, st, seed) in indexed
                if arm == treatment and th == theta and st == stratum
                and (reference, th, st, seed) in indexed
            )
            metric_deltas: dict[str, list[float]] = {name: [] for name, _path in CONTRAST_METRICS}
            for seed in seeds:
                treat = indexed[(treatment, theta, stratum, seed)]
                ref = indexed[(reference, theta, stratum, seed)]
                for name, path in CONTRAST_METRICS:
                    tv = _metric_at_path(treat, path)
                    rv = _metric_at_path(ref, path)
                    if tv is not None and rv is not None:
                        metric_deltas[name].append(tv - rv)
            by_theta = {
                "theta": theta,
                "n_paired_seeds": len(seeds),
                "metrics": {name: _delta_summary(vals) for name, vals in metric_deltas.items()},
            }
            contrast["by_theta"][str(int(theta))] = by_theta
            for name, vals in metric_deltas.items():
                pooled[name].extend(vals)
        contrast["pooled"] = {name: _delta_summary(vals) for name, vals in pooled.items()}
        out[contrast_id] = contrast
    return out


def validate_output_path(repo: str | Path, output: str | Path) -> Path:
    """Return the resolved output path, failing closed on prohibited write scopes."""
    repo_path = Path(repo).resolve()
    output_path = Path(output).resolve()
    prohibited = (
        "crusher_labs",
        "engines",
        "data",
        "campaigns/covid",
        "campaigns/norovirus",
        "docs/norovirus",
    )
    try:
        relative = output_path.relative_to(repo_path)
    except ValueError:
        return output_path
    rel = relative.as_posix()
    if any(rel == scope or rel.startswith(f"{scope}/") for scope in prohibited):
        raise ValueError(f"audit output path is inside read-only scope: {rel}")
    return output_path


def prohibited_scope_status(repo: str | Path) -> dict[str, Any]:
    """Record whether prohibited runtime/campaign scopes have uncommitted edits."""
    scopes = [
        "crusher_labs",
        "engines",
        "data",
        "campaigns/covid",
        "campaigns/norovirus",
        "docs/norovirus",
    ]
    result = subprocess.run(
        ["git", "status", "--porcelain", "--", *scopes],
        cwd=repo,
        text=True,
        capture_output=True,
        check=True,
    )
    lines = [line for line in result.stdout.splitlines() if line.strip()]
    return {"clean": not lines, "uncommitted_entries": lines}


def validate_hashes(
    summaries: Iterable[Mapping[str, Any]],
    receipt_paths: Mapping[str, str | Path],
) -> dict[str, Any]:
    """Compare observed local artifact hashes with already-committed execution receipts."""
    rows = list(summaries)
    by_key = {(str(row["campaign"]), str(row["artifact_name"])): row for row in rows}
    out: dict[str, Any] = {}
    for campaign, path in receipt_paths.items():
        receipt = json.loads(Path(path).read_text(encoding="utf-8"))
        records = receipt.get("cell_records") or []
        campaign_names = [str(row["artifact_name"]) for row in rows if row.get("campaign") == campaign]
        name_counts = Counter(campaign_names)
        duplicate_local = sorted(name for name, count in name_counts.items() if count > 1)
        receipt_names = {str(record.get("artifact_name")) for record in records}
        unexpected_local = sorted(set(name_counts) - receipt_names)
        checked = 0
        matched = 0
        byte_matched = 0
        missing_local = []
        for record in records:
            name = str(record.get("artifact_name"))
            row = by_key.get((str(campaign), name))
            if row is None:
                missing_local.append(name)
                continue
            checked += 1
            matched += int(row.get("artifact_sha256") == record.get("artifact_sha256"))
            byte_matched += int(row.get("artifact_bytes") == record.get("artifact_bytes"))
        observed_rows = sorted(
            (row["artifact_name"], row["artifact_sha256"], int(row["artifact_bytes"]))
            for row in rows
            if row.get("campaign") == campaign
        )
        material = "".join(
            f"{name}\t{sha}\t{size}\n" for name, sha, size in observed_rows
        ).encode("utf-8")
        exact_inventory = bool(
            receipt.get("valid")
            and records
            and checked == len(records)
            and matched == len(records)
            and byte_matched == len(records)
            and not missing_local
            and not unexpected_local
            and not duplicate_local
        )
        out[campaign] = {
            "receipt_path": str(path),
            "observed_artifact_count": len(observed_rows),
            "observed_artifact_fingerprint_sha256": hashlib.sha256(material).hexdigest(),
            "receipt_valid": bool(receipt.get("valid")),
            "receipt_cells": len(records),
            "local_cells_checked": checked,
            "sha256_matched": matched,
            "bytes_matched": byte_matched,
            "missing_local_count": len(missing_local),
            "missing_local_examples": missing_local[:10],
            "unexpected_local_count": len(unexpected_local),
            "unexpected_local_examples": unexpected_local[:10],
            "duplicate_local_count": len(duplicate_local),
            "duplicate_local_examples": duplicate_local[:10],
            "exact_inventory": bool(exact_inventory),
            "campaign_image_digest": receipt.get("campaign_image_digest"),
            "campaign_engine_git_sha": receipt.get("campaign_engine_git_sha"),
            "campaign_engine_tree_sha256": receipt.get("campaign_engine_tree_sha256"),
        }
    return out


def s3_inventory(bucket: str, prefix: str, profile: str | None = None) -> dict[str, Any]:
    """Read-only S3 inventory fingerprint; no object mutation or download."""
    try:
        import boto3
    except ImportError as exc:  # pragma: no cover - environment guard
        return {"available": False, "error": str(exc), "prefix": prefix}
    session = boto3.Session(profile_name=profile) if profile else boto3.Session()
    client = session.client("s3")
    paginator = client.get_paginator("list_objects_v2")
    rows = []
    total_bytes = 0
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        for obj in page.get("Contents", []):
            key = str(obj["Key"])
            size = int(obj["Size"])
            etag = str(obj.get("ETag", "")).strip('"')
            rows.append((key, size, etag))
            total_bytes += size
    rows.sort()
    material = "".join(f"{key}\t{size}\t{etag}\n" for key, size, etag in rows).encode("utf-8")
    return {
        "available": True,
        "bucket": bucket,
        "prefix": prefix,
        "object_count": len(rows),
        "total_bytes": total_bytes,
        "inventory_fingerprint_sha256": hashlib.sha256(material).hexdigest(),
    }


def contract_fidelity(summaries: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    rows = list(summaries)
    capacity_mismatches = []
    for row in rows:
        expected = sum(PUBLISHED_MIZUMOTO_DAILY_TESTS.values())
        if int(row.get("published_capacity_pre31") or 0) != expected:
            capacity_mismatches.append(row["artifact_name"])
    firewall_hits = Counter()
    for row in rows:
        for token, count in row.get("firewall_token_hits", {}).items():
            if token != "_none":
                _inc(firewall_hits, token, int(count))
    return {
        "cells": len(rows),
        "t4_payload_count_mismatches": sum(not row.get("t4_artifact_counts_match") for row in rows),
        "observation_positive_log_mismatches": sum(int(row.get("observation_positive_log_mismatches") or 0) for row in rows),
        "crew_wave_positive_pre31_violations": sum(int(row.get("crew_wave_positive_pre31_violations") or 0) for row in rows),
        "published_capacity_pre31_expected": sum(PUBLISHED_MIZUMOTO_DAILY_TESTS.values()),
        "published_capacity_pre31_mismatch_cells": len(capacity_mismatches),
        "published_capacity_pre31_mismatch_examples": capacity_mismatches[:10],
        "published_crew_wave_tests_day34": PUBLISHED_CREW_WAVE_TESTS_DAY34,
        "firewall_token_hits": _clean_counter(firewall_hits),
    }


def _git_sha(repo: Path) -> str:
    return subprocess.check_output(
        ["git", "rev-parse", "HEAD"],
        cwd=repo,
        text=True,
    ).strip()


def build_audit(args: argparse.Namespace) -> dict[str, Any]:
    roots = {"theta_bracket": args.theta_root, "v7": args.v7_root}
    summaries = collect_artifact_summaries(roots, workers=args.workers)
    receipt_paths = {
        "theta_bracket": args.theta_receipt,
        "v7": args.v7_receipt,
    }
    hash_validation = validate_hashes(summaries, receipt_paths)
    invalid_campaigns = sorted(
        campaign for campaign, result in hash_validation.items() if not result["exact_inventory"]
    )
    if invalid_campaigns:
        details = {
            campaign: {
                "receipt_cells": hash_validation[campaign]["receipt_cells"],
                "observed_artifact_count": hash_validation[campaign]["observed_artifact_count"],
                "missing_local_count": hash_validation[campaign]["missing_local_count"],
                "unexpected_local_count": hash_validation[campaign]["unexpected_local_count"],
                "duplicate_local_count": hash_validation[campaign]["duplicate_local_count"],
                "sha256_matched": hash_validation[campaign]["sha256_matched"],
                "bytes_matched": hash_validation[campaign]["bytes_matched"],
            }
            for campaign in invalid_campaigns
        }
        raise RuntimeError(
            "local artifact mirrors do not exactly match committed receipts; "
            f"refusing to write audit evidence: {details}"
        )
    aws = {}
    if not args.no_aws:
        aws = {
            "theta_bracket": s3_inventory(args.bucket, args.theta_prefix, args.aws_profile),
            "v7": s3_inventory(args.bucket, args.v7_prefix, args.aws_profile),
        }
    return {
        "schema": "crusher/covid-t4-aws-artifact-audit/v1",
        "created_at_utc": datetime.now(UTC).isoformat(),
        "git_sha": _git_sha(Path(args.repo)),
        "mode": "read_only_archived_artifact_audit",
        "no_new_simulations": True,
        "inputs": {
            "theta_bracket_root": str(args.theta_root),
            "v7_root": str(args.v7_root),
            "theta_receipt": str(args.theta_receipt),
            "v7_receipt": str(args.v7_receipt),
        },
        "artifact_counts": dict(Counter(row["campaign"] for row in summaries)),
        "hash_validation": hash_validation,
        "aws_inventory": aws,
        "contract_fidelity": contract_fidelity(summaries),
        "prohibited_scope_status": prohibited_scope_status(args.repo),
        "cohorts": aggregate_cohorts(summaries),
        "paired_factorial_deltas": paired_factorial_deltas(summaries),
        "firewall": {
            "held_out_targets_scored": False,
            "theta_selection_performed": False,
            "runtime_or_epidemiology_files_modified": False,
            "forbidden_tokens_searched": [token.decode("utf-8") for token in FORBIDDEN_TOKENS],
        },
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=".")
    parser.add_argument("--theta-root", default="/home/ubuntu/theta_execution/full_cells")
    parser.add_argument("--v7-root", default="/home/ubuntu/v7_execution/full_cells")
    parser.add_argument(
        "--theta-receipt",
        default="campaigns/covid/dp_route_decomp_02b_theta_bracket/receipts/provenance_audit_1920.json",
    )
    parser.add_argument(
        "--v7-receipt",
        default="campaigns/covid/dp_route_decomp_02b_v7/receipts/provenance_audit_1600.json",
    )
    parser.add_argument("--bucket", default="crusherbucket-994254241749-us-east-1-an")
    parser.add_argument("--theta-prefix", default="campaign/covid_dp_route_decomp_02b_theta_bracket/")
    parser.add_argument("--v7-prefix", default="campaign/covid_dp_route_decomp_02b_v7/")
    parser.add_argument("--aws-profile", default="picard")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--no-aws", action="store_true")
    parser.add_argument("--output", required=True)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    audit = build_audit(args)
    output = validate_output_path(args.repo, args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(audit, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {output} ({len(audit['cohorts'])} cohorts)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

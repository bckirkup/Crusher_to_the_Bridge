"""Compact Stage-2C observation diagnostics for DP union cell artifacts.

The block is read-only: it aggregates specimen rows the observation layer
already wrote and cabin-placement rows observed after each epoch. It never
feeds back into transmission, eligibility, or assay draws.
"""
from __future__ import annotations

from typing import Any

from engines.symptom_withdrawal import SymptomWithdrawal
from engines.voyage_itinerary import agent_is_departed

DAYTIME_START_HOUR = 8
DAYTIME_END_HOUR = 20
NIGHTTIME_START_HOUR = 22
NIGHTTIME_END_HOUR = 6
QUARANTINE_START_DAY = 16
QUARANTINE_END_DAY = 30
T4_THROUGH_DAY = 31
PRE_DAY5_BURN_END_DAY = 4
SOC_TIER = "symptomatic_or_contact"
ISOLATED_IN_QUARTERS = "Isolated_In_Quarters"


def _share(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def _period(hour: int) -> str | None:
    if DAYTIME_START_HOUR <= hour < DAYTIME_END_HOUR:
        return "day"
    if hour >= NIGHTTIME_START_HOUR or hour < NIGHTTIME_END_HOUR:
        return "night"
    return None


def _window(day: int) -> str | None:
    if day < QUARANTINE_START_DAY:
        return "pre_quarantine"
    if day <= QUARANTINE_END_DAY:
        return "quarantine"
    return None


class CabinOccupancyLedger:
    """Cabin occupancy by role, quarantine window, symptoms, and day/night."""

    def __init__(self) -> None:
        self.counts: dict[tuple[str, str, str, str], list[int]] = {}
        self.withdrawal_telemetry: dict[str, Any] = {}

    def observe(self, sim: Any, work: Any) -> None:
        """Aggregate one post-placement epoch without retaining agent state."""
        day = sim.clock.day_index(int(work.epoch))
        hour = sim.clock.hour_of_day(int(work.epoch))
        period = _period(hour)
        window = _window(day)
        controller = getattr(sim.engine, "_symptom_withdrawal", None)
        if controller is not None:
            self.withdrawal_telemetry = dict(controller.telemetry)
        if period is None or window is None:
            return
        isolated_ids = set(getattr(sim.engine, "isolated_ids", ()) or ())
        quarantined_ids = set(getattr(sim.engine, "quarantined_ids", ()) or ())
        for agent in sim.engine.agents:
            if agent_is_departed(agent):
                continue
            role = str(getattr(agent, "role", ""))
            if role not in {"passenger", "crew"}:
                continue
            symptomatic = (
                SymptomWithdrawal.active_symptom_severity(agent) is not None
            )
            state = "symptomatic" if symptomatic else "non_symptomatic"
            key = (role, window, state, period)
            # [total, at_cabin_all, voluntary_home, formal_quarantined_home, formal_isolated]
            bucket = self.counts.setdefault(key, [0, 0, 0, 0, 0])
            bucket[0] += 1
            location = str(getattr(agent, "current_location", ""))
            aid = getattr(agent, "agent_id", None)
            if location == ISOLATED_IN_QUARTERS:
                bucket[1] += 1
                bucket[4] += 1
            elif location == str(getattr(agent, "home_zone", "")):
                bucket[1] += 1
                if aid in isolated_ids or aid in quarantined_ids:
                    bucket[3] += 1
                else:
                    bucket[2] += 1

    def as_dict(self) -> dict[str, Any]:
        rows = {}
        for (role, window, state, period), counts in sorted(
            self.counts.items(),
        ):
            total, at_home, voluntary, quarantined_home, formal_iso = counts
            rows[f"{role}_{window}_{state}_{period}"] = {
                "host_epochs": total,
                "cabin_host_epochs": at_home,
                "cabin_share": _share(at_home, total),
                "voluntary_cabin_host_epochs": voluntary,
                "voluntary_cabin_share": _share(voluntary, total),
                "formal_quarantined_home_epochs": quarantined_home,
                "formal_quarantined_home_share": _share(quarantined_home, total),
                "formal_isolated_epochs": formal_iso,
                "formal_isolated_share": _share(formal_iso, total),
            }
        return {
            "definition": {
                "daytime_hours": "08:00 <= hour_of_day < 20:00",
                "nighttime_hours": "hour_of_day >= 22:00 or hour_of_day < 06:00",
                "at_cabin": (
                    "voluntary_cabin_host_epochs + "
                    "formal_quarantined_home_epochs + formal_isolated_epochs"
                ),
                "voluntary_cabin": (
                    "current_location == home_zone and agent not in "
                    "isolated_ids or quarantined_ids"
                ),
                "formal_quarantined_home": (
                    "current_location == home_zone and agent in "
                    "quarantined_ids or isolated_ids"
                ),
                "formal_isolated": "current_location == Isolated_In_Quarters",
                "denominator": "non-departed host-epochs in the bucket",
            },
            "withdrawal_telemetry": dict(self.withdrawal_telemetry),
            "buckets": rows,
        }


def onset_direction_block(observables: dict[str, Any]) -> dict[str, Any]:
    """covid.T2 direction diagnostic; it is reported, never scored."""
    passenger_before = int(observables.get("passenger_onsets_before") or 0)
    passenger_after = int(observables.get("passenger_onsets_after") or 0)
    crew_before = int(observables.get("crew_onsets_before") or 0)
    crew_after = int(observables.get("crew_onsets_after") or 0)
    return {
        "passenger_onsets_before": passenger_before,
        "passenger_onsets_after": passenger_after,
        "crew_onsets_before": crew_before,
        "crew_onsets_after": crew_after,
        "passenger_decrease": passenger_after < passenger_before,
        "crew_persist": crew_after > 0,
        "definitions": {
            "passenger_decrease": "passenger_onsets_after < passenger_onsets_before",
            "crew_persist": "crew_onsets_after > 0",
        },
    }


def t4_block(
    log: list[dict[str, Any]], through_day: int = T4_THROUGH_DAY,
) -> dict[str, Any]:
    """Both symptom definitions among positive campaign specimens."""
    positive = [
        entry for entry in log
        if entry.get("positive") and int(entry.get("day", -1)) <= through_day
    ]
    ever = sum(1 for entry in positive if entry.get("ever_symptomatic_by_specimen"))
    current = sum(
        1 for entry in positive if entry.get("currently_symptomatic_at_specimen")
    )
    total = len(positive)
    return {
        "through_day_index": through_day,
        "positive_specimens": total,
        "ever_symptomatic_by_specimen": {
            "symptomatic": ever,
            "asymptomatic_share": _share(total - ever, total),
        },
        "currently_symptomatic_at_specimen": {
            "symptomatic": current,
            "asymptomatic_share": _share(total - current, total),
        },
    }


def retest_churn_block(log: list[dict[str, Any]]) -> dict[str, Any]:
    """Retest shares pre-wave and on days 23-31, as frozen for Stage-2C."""
    rows = {
        "pre_wave": [
            entry for entry in log
            if int(entry.get("day", -1)) <= 31
        ],
        "days_23_31": [
            entry for entry in log
            if 23 <= int(entry.get("day", -1)) <= 31
        ],
    }
    out = {}
    for name, entries in rows.items():
        retests = sum(1 for entry in entries if entry.get("retest"))
        positives_retested = sum(
            1 for entry in entries if entry.get("retest") and entry.get("positive")
        )
        out[name] = {
            "specimens": len(entries),
            "retests": retests,
            "retest_share": _share(retests, len(entries)),
            "positive_retests": positives_retested,
        }
    return out


def non_soc_share_block(provenance: dict[str, Any] | None) -> dict[str, Any]:
    """Share of capacity-counted pre-wave specimens outside the SoC tier."""
    if provenance is None:
        return {
            "available": False,
            "pre_wave": {"specimens": 0, "non_soc": 0, "non_soc_share": None},
        }
    schema = list(provenance.get("tuple_schema") or [])
    index = {name: i for i, name in enumerate(schema)}
    rows = []
    for row in provenance.get("specimens") or []:
        if row[index["channel"]] != "campaign":
            continue
        if not row[index["counted_in_published_capacity"]]:
            continue
        if int(row[index["simulated_day"]]) > 31:
            continue
        rows.append(row)
    non_soc = sum(1 for row in rows if row[index["tier"]] != SOC_TIER)
    return {
        "available": True,
        "soc_tier": SOC_TIER,
        "pre_wave": {
            "specimens": len(rows),
            "non_soc": non_soc,
            "non_soc_share": _share(non_soc, len(rows)),
        },
    }


def pre_day5_burn_block(total_by_day: dict[str, int]) -> dict[str, Any]:
    """Secondary acquisition mass on voyage days 0-4, before the Hong Kong day ends."""
    by_day = {int(day): int(count) for day, count in total_by_day.items()}
    early = sum(
        count for day, count in by_day.items() if day <= PRE_DAY5_BURN_END_DAY
    )
    total = sum(by_day.values())
    return {
        "through_day_index": PRE_DAY5_BURN_END_DAY,
        "acquisitions": early,
        "voyage_acquisitions": total,
        "share_of_voyage_acquisitions": _share(early, total),
    }


def training_diagnostics(
    run: dict[str, Any], occupancy: CabinOccupancyLedger | None,
) -> dict[str, Any]:
    """The compact per-cell diagnostic block retained after raw echoes drop."""
    log = run.get("campaign_specimen_log") or []
    observables = run.get("observables") or {}
    recorded = int(observables.get("recorded_onsets") or 0)
    before = int(observables.get("onsets_before_split_day") or 0)
    return {
        "covid_t1": {
            "recorded_onsets": recorded,
            "before_share": _share(before, recorded),
        },
        "covid_t2": onset_direction_block(observables),
        "covid_t4": t4_block(log),
        "retest_churn": retest_churn_block(log),
        "non_soc_share": non_soc_share_block(run.get("observation_provenance")),
        "pre_day5_burn": pre_day5_burn_block(
            (run.get("acquisition_curve") or {}).get("total_by_day") or {},
        ),
        "adv014_cabin_occupancy": (
            occupancy.as_dict() if occupancy is not None else None
        ),
    }

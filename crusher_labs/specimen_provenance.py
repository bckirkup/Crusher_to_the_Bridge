"""Compact specimen and roster provenance for observation attribution.

The structures here are read-only measurements of the observation process:
they are serialized echoes of specimens and roster decisions that the engine
already made. Nothing in this module draws random numbers or feeds back into
eligibility, transmission, or assay behaviour.
"""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

from engines.voyage_itinerary import agent_is_departed

SPECIMEN_TUPLE_SCHEMA = [
    "simulated_day",
    "channel",
    "wave",
    "tier",
    "indication",
    "host_id",
    "host_role",
    "infection_acquisition_day_or_uninfected",
    "days_since_infection_at_draw",
    "declared_assay_sensitivity_at_age",
    "assay_positive",
    "already_laboratory_confirmed",
    "prior_negative_specimen",
    "counted_in_published_capacity",
    "infection_status",
]

_DISPOSITIONS = (
    "never_rostered",
    "barred_after_confirmation",
    "skipped_after_prior_negative",
    "unreached_capacity_exhausted",
    "rostered",
)


def infection_day(
    infection: Mapping[str, Any], clock: Any, draw_epoch: int | None = None,
) -> int | str:
    """The infection acquisition day, or the explicit uninfected state."""
    if not infection:
        return "uninfected"
    epoch = infection.get("infection_epoch")
    if epoch is None and draw_epoch is not None and infection.get("time_infected") is not None:
        epoch = int(draw_epoch) - int(infection["time_infected"])
    if epoch is None:
        return "uninfected"
    return int(math.floor(clock.days_elapsed(int(epoch))))


def days_since_infection(infection: Mapping[str, Any], clock: Any) -> int | None:
    """Whole days since infection at the draw; null for an uninfected host."""
    if not infection or infection.get("time_infected") is None:
        return None
    return int(math.floor(clock.days_elapsed(int(infection["time_infected"]))))


def assay_sensitivity_at_age(
    model: Mapping[str, Any], infection: Mapping[str, Any], clock: Any,
    age_days: int | None = None,
) -> float:
    """Declared assay sensitivity at infection age, without an assay draw."""
    curve = [float(value) for value in model.get("sensitivity_by_day") or []]
    if not curve:
        return float(model.get("sensitivity", 1.0))
    if age_days is None:
        age_days = days_since_infection(infection, clock) or 0
    return float(curve[min(max(int(age_days), 0), len(curve) - 1)])


def specimen_tuple(
    *,
    day: int,
    channel: str,
    wave: str,
    tier: str,
    indication: str,
    host_id: int,
    host_role: str,
    infection: Mapping[str, Any],
    clock: Any,
    sensitivity: float | None,
    positive: bool,
    already_confirmed: bool,
    prior_negative: bool,
    counted_in_capacity: bool,
    draw_epoch: int | None = None,
    acquisition_epoch: int | None = None,
) -> list[Any]:
    """One compact specimen tuple in ``SPECIMEN_TUPLE_SCHEMA`` order."""
    status = str(infection.get("status") or "uninfected").lower()
    if acquisition_epoch is not None:
        acquired_day: int | str = int(
            math.floor(clock.days_elapsed(int(acquisition_epoch))),
        )
    else:
        acquired_day = infection_day(infection, clock, draw_epoch)
    if acquisition_epoch is not None and draw_epoch is not None:
        age_days: int | None = int(
            math.floor(clock.days_elapsed(int(draw_epoch) - int(acquisition_epoch))),
        )
    else:
        age_days = days_since_infection(infection, clock)
    return [
        int(day),
        str(channel),
        str(wave or ""),
        str(tier or ""),
        str(indication or ""),
        int(host_id),
        str(host_role),
        acquired_day,
        age_days,
        sensitivity,
        bool(positive),
        bool(already_confirmed),
        bool(prior_negative),
        bool(counted_in_capacity),
        status,
    ]


def _split_infected(
    ids: set[int], infected_ids: set[int],
) -> dict[str, int]:
    return {
        "infected": len(ids & infected_ids),
        "uninfected": len(ids - infected_ids),
    }


def _union_nested(mapping: Mapping[str, Sequence[int]]) -> set[int]:
    return {
        int(aid)
        for members in mapping.values()
        for aid in members
    }


def roster_day_counters(
    *,
    agents: Sequence[Mapping[str, Any]],
    pathogen_id: str,
    day: int,
    wave: str,
    capacity: int,
    tier_members: Mapping[str, Sequence[int]],
    reopened_by_tier: Mapping[str, Sequence[int]],
    indication_reopened_by_tier: Mapping[str, Sequence[int]],
    sweep_reopened_by_tier: Mapping[str, Sequence[int]],
    roster: Sequence[int],
    confirmed_ids: set[int],
    already_sampled: set[int],
) -> dict[str, Any]:
    """Host-disposition and capacity counters for one published roster day.

    Dispositions are mutually exclusive and cover every non-departed host:
    a host matches no tier, is barred by confirmation, is skipped with a
    prior negative, is rostered, or remains uncaptured only because capacity
    was exhausted. Reopened-negative counts are overlapping diagnostics and
    therefore sit outside that disjoint identity. Capacity is interpreted as
    distinct specimens: duplicate roster entries collapse under
    COVID-ROSTER-UNIQUE-01 rather than spending additional capacity.
    """
    aboard: dict[int, Mapping[str, Any]] = {
        int(agent["agent_id"]): agent
        for agent in agents
        if not agent_is_departed(agent)
    }
    infected_ids = {
        aid for aid, agent in aboard.items()
        if ((agent.get("pathogen_infections") or {}).get(pathogen_id) or {})
        .get("status") == "INFECTED"
    }
    candidates = _union_nested(tier_members)
    confirmed = {int(aid) for aid in confirmed_ids} & candidates
    negative_prior = {
        int(aid) for aid in already_sampled
    } & candidates - confirmed
    reopened = _union_nested(reopened_by_tier) & candidates
    rostered = {int(aid) for aid in roster} & candidates
    distinct_specimens = len({int(aid) for aid in roster})
    disjoint = {
        "never_rostered": set(aboard) - candidates,
        "barred_after_confirmation": confirmed,
        "skipped_after_prior_negative": negative_prior - reopened,
        "rostered": rostered,
    }
    accounted = set().union(*disjoint.values())
    unreached = candidates - accounted
    disjoint["unreached_capacity_exhausted"] = unreached

    payload: dict[str, Any] = {
        "day": int(day),
        "wave": str(wave or ""),
        "declared_capacity": int(capacity),
        "host_total": len(aboard),
        "candidate_total": len(candidates),
        "rostered_total": len(rostered),
        "unspent_capacity": int(capacity) - distinct_specimens,
    }
    for name in _DISPOSITIONS:
        for state, count in _split_infected(
            disjoint[name], infected_ids,
        ).items():
            payload[f"{name}_{state}"] = count
        payload[f"{name}_total"] = len(disjoint[name])

    indication_reopened = _union_nested(indication_reopened_by_tier) & candidates
    sweep_reopened = _union_nested(sweep_reopened_by_tier) & candidates
    payload.update({
        "reopened_by_retest_tier_total": len(sweep_reopened),
        "reopened_by_indication_total": len(indication_reopened),
        "reopened_any_channel_total": len(reopened),
        "candidate_disposition_total": sum(
            len(disjoint[name]) for name in _DISPOSITIONS
        ),
    })
    payload["candidate_reconciled"] = (
        payload["candidate_disposition_total"] == len(aboard)
        and not (set(rostered) - candidates)
    )
    payload["capacity_reconciled"] = (
        distinct_specimens <= int(capacity)
        and (not unreached or distinct_specimens == int(capacity))
        and payload["unspent_capacity"] >= 0
    )
    return payload

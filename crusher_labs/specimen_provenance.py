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

INFECTED_HOST_TUPLE_SCHEMA = [
    "host_id",
    "host_role",
    "host_age_band",
    "acquisition_day",
    "acquisition_epoch",
]

INFECTED_ROSTER_HOST_DAY_TUPLE_SCHEMA = [
    "simulated_day",
    "wave",
    "host_id",
    "host_role",
    "infection_acquisition_epoch",
    "infection_episode",
    "days_since_infection_at_roster",
    "disposition",
    "selected_tier_or_empty",
    "retest_reopen_channel",
    "prior_negative_specimen",
    "already_laboratory_confirmed",
]

UNREPORTED_CAPACITY_DAY = "unreported_capacity_day"
REACH_DISPOSITIONS = (UNREPORTED_CAPACITY_DAY, *_DISPOSITIONS)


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


def _disposition_inputs(
    *,
    tier_members: Mapping[str, Sequence[int]],
    reopened_by_tier: Mapping[str, Sequence[int]],
    roster: Sequence[int],
    confirmed_ids: set[int],
    already_sampled: set[int],
) -> dict[str, set[int]]:
    """The mutually exclusive positive-capacity roster partition, by host."""
    candidates = _union_nested(tier_members)
    confirmed = {int(aid) for aid in confirmed_ids} & candidates
    negative_prior = {
        int(aid) for aid in already_sampled
    } & candidates - confirmed
    reopened = _union_nested(reopened_by_tier) & candidates
    rostered = {int(aid) for aid in roster} & candidates
    disjoint = {
        "barred_after_confirmation": confirmed,
        "skipped_after_prior_negative": negative_prior - reopened,
        "rostered": rostered,
    }
    accounted = set().union(*disjoint.values())
    disjoint["unreached_capacity_exhausted"] = candidates - accounted
    return disjoint


def _reopen_channel(
    aid: int,
    indication_reopened_by_tier: Mapping[str, Sequence[int]],
    sweep_reopened_by_tier: Mapping[str, Sequence[int]],
) -> str:
    """The overlapping retest channel(s) reaching one host, as a label."""
    indication = aid in _union_nested(indication_reopened_by_tier)
    sweep = aid in _union_nested(sweep_reopened_by_tier)
    if indication and sweep:
        return "both"
    if indication:
        return "indication"
    if sweep:
        return "sweep"
    return "none"


def _absolute_acquisition_epoch(
    infection: Mapping[str, Any], evaluation_epoch: int,
) -> int | None:
    """The current infection episode's absolute acquisition epoch, if known."""
    epoch = infection.get("infection_epoch")
    if epoch is not None:
        return int(epoch)
    elapsed = infection.get("time_infected")
    if elapsed is None:
        return None
    return int(evaluation_epoch) - int(elapsed)


def infected_roster_host_day_rows(
    *,
    agents: Sequence[Mapping[str, Any]],
    pathogen_id: str,
    day: int,
    wave: str,
    evaluation_epoch: int,
    clock: Any,
    unreported_capacity: bool,
    tier_members: Mapping[str, Sequence[int]] | None = None,
    reopened_by_tier: Mapping[str, Sequence[int]] | None = None,
    indication_reopened_by_tier: Mapping[str, Sequence[int]] | None = None,
    sweep_reopened_by_tier: Mapping[str, Sequence[int]] | None = None,
    roster: Sequence[int] = (),
    confirmed_ids: set[int] | None = None,
    already_sampled: set[int] | None = None,
    selected_tiers: Mapping[int, str] | None = None,
) -> list[list[Any]]:
    """Compact per-infected-host roster rows for one scheduled campaign day.

    This is a serialization-facing read of the same inputs the aggregate
    counters consume. It does not nominate, sample, draw, or alter engine
    state. On an unreported-capacity date every aboard infected host is the
    explicit record-gap state; no ladder inference is made for that date.
    """
    tier_members = tier_members or {}
    reopened_by_tier = reopened_by_tier or {}
    indication_reopened_by_tier = indication_reopened_by_tier or {}
    sweep_reopened_by_tier = sweep_reopened_by_tier or {}
    roster = list(roster)
    confirmed_ids = {int(aid) for aid in (confirmed_ids or set())}
    already_sampled = {int(aid) for aid in (already_sampled or set())}
    selected_tiers = selected_tiers or {}
    candidates = _union_nested(tier_members)
    dispositions = (
        {}
        if unreported_capacity
        else _disposition_inputs(
            tier_members=tier_members,
            reopened_by_tier=reopened_by_tier,
            roster=roster,
            confirmed_ids=confirmed_ids,
            already_sampled=already_sampled,
        )
    )
    rows: list[list[Any]] = []
    for agent in agents:
        if agent_is_departed(agent):
            continue
        aid = int(agent["agent_id"])
        infection = (agent.get("pathogen_infections") or {}).get(
            pathogen_id, {},
        ) or {}
        if str(infection.get("status") or "").upper() != "INFECTED":
            continue
        acquisition_epoch = _absolute_acquisition_epoch(infection, evaluation_epoch)
        if unreported_capacity:
            disposition = UNREPORTED_CAPACITY_DAY
        elif aid not in candidates:
            disposition = "never_rostered"
        else:
            disposition = next(
                name for name, members in dispositions.items() if aid in members
            )
        days_since = None
        if acquisition_epoch is not None:
            days_since = int(math.floor(clock.days_elapsed(
                int(evaluation_epoch) - int(acquisition_epoch),
            )))
        rows.append([
            int(day),
            str(wave or ""),
            aid,
            "crew" if str(agent.get("role") or "").lower() == "crew" or (
                str(agent.get("role") or "").lower() != "passenger"
                and str(agent.get("agent_class") or "").lower().startswith("crew")
            ) else "passenger",
            acquisition_epoch,
            int(infection.get("episode") or 1),
            days_since,
            disposition,
            str(selected_tiers.get(aid) or "") if aid in roster else "",
            _reopen_channel(
                aid, indication_reopened_by_tier, sweep_reopened_by_tier,
            ),
            aid in already_sampled and aid not in confirmed_ids,
            aid in confirmed_ids,
        ])
    return rows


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

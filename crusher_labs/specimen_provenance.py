"""Compact specimen and roster provenance for observation attribution.

The structures here are read-only measurements of the observation process:
they are serialized echoes of specimens and roster decisions that the engine
already made. Nothing in this module draws random numbers or feeds back into
eligibility, transmission, or assay behaviour.
"""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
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

ROSTER_SEMANTICS_VERSION = "2.0.0"

INFECTED_ROSTER_HOST_DAY_TUPLE_SCHEMA_V1 = [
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

INFECTED_ROSTER_HOST_DAY_TUPLE_SCHEMA = [
    *INFECTED_ROSTER_HOST_DAY_TUPLE_SCHEMA_V1,
    "infection_status",
    "roster_semantics_version",
]

SUPPORTED_INFECTED_ROSTER_HOST_DAY_SCHEMAS = (
    INFECTED_ROSTER_HOST_DAY_TUPLE_SCHEMA_V1,
    INFECTED_ROSTER_HOST_DAY_TUPLE_SCHEMA,
)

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


# ADV-119 / Arm 2: Smooth post-Day-21 URT RNA clearance tail anchored to
# Cevik et al. 2020 (mean 17.0 d post-onset -> ~22.8 d post-infection) and
# Fontana et al. 2020 (median 18.4 d post-onset -> ~24.2 d post-infection).
# Half-life post-Day-21 is midpoint(22.8, 24.2) - 21.0 = 2.5 d (tau = 3.6067 d),
# yielding max single-day step drop 0.0823 (<0.15) and s(35) = 0.0070 (<0.02).
CEVIK_MEAN_URT_RNA_DAYS: float = 22.8
FONTANA_MEDIAN_URT_RNA_DAYS: float = 24.2
POST_DAY21_RNA_HALF_LIFE_DAYS: float = (
    0.5 * (CEVIK_MEAN_URT_RNA_DAYS + FONTANA_MEDIAN_URT_RNA_DAYS) - 21.0
)
POST_DAY21_RNA_TAU_DAYS: float = POST_DAY21_RNA_HALF_LIFE_DAYS / math.log(2.0)
POST_DAY21_RNA_CUTOFF_DAYS: int = 35


def evaluate_assay_sensitivity(
    model: Mapping[str, Any],
    age_days: int,
    *,
    post_day21_rna_clearance_tail: bool | None = None,
) -> float:
    """Evaluate assay sensitivity at whole *age_days* with optional post-Day-21 tail."""
    curve = [float(value) for value in model.get("sensitivity_by_day") or []]
    if not curve:
        return float(model.get("sensitivity", 1.0))
    day = int(age_days)
    max_days = model.get("detectable_duration_days")
    tail_enabled = (
        bool(model.get("post_day21_rna_clearance_tail", False))
        if post_day21_rna_clearance_tail is None
        else bool(post_day21_rna_clearance_tail)
    )
    if tail_enabled:
        anchor = (
            int(round(float(max_days)))
            if max_days is not None
            else (len(curve) - 1)
        )
        if day <= anchor:
            return float(curve[min(max(day, 0), len(curve) - 1)])
        if day > POST_DAY21_RNA_CUTOFF_DAYS:
            return 0.0
        anchor_val = float(curve[min(max(anchor, 0), len(curve) - 1)])
        return anchor_val * math.exp(-float(day - anchor) / POST_DAY21_RNA_TAU_DAYS)
    if max_days is not None and day > float(max_days):
        return 0.0
    return float(curve[min(max(day, 0), len(curve) - 1)])


def assay_sensitivity_at_age(
    model: Mapping[str, Any], infection: Mapping[str, Any], clock: Any,
    age_days: int | None = None,
    *,
    post_day21_rna_clearance_tail: bool | None = None,
) -> float:
    """Declared assay sensitivity at infection age, without an assay draw."""
    curve = [float(value) for value in model.get("sensitivity_by_day") or []]
    if not curve:
        return float(model.get("sensitivity", 1.0))
    if age_days is None:
        age_days = days_since_infection(infection, clock) or 0
    return evaluate_assay_sensitivity(
        model,
        int(age_days),
        post_day21_rna_clearance_tail=post_day21_rna_clearance_tail,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class SpecimenSource:
    """Where and why a specimen was drawn."""

    day: int
    channel: str
    wave: str
    tier: str
    indication: str


def specimen_tuple(
    *,
    source: SpecimenSource | None = None,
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
    **source_fields: Any,
) -> list[Any]:
    """One compact specimen tuple in ``SPECIMEN_TUPLE_SCHEMA`` order."""
    if source is None:
        source = SpecimenSource(**source_fields)
    elif source_fields:
        raise TypeError("Pass either source or individual source fields")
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
        int(source.day),
        str(source.channel),
        str(source.wave or ""),
        str(source.tier or ""),
        str(source.indication or ""),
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


def _elapsed_days_for_recovered(
    infection: Mapping[str, Any],
    clock: Any | None,
    evaluation_epoch: int | None,
    *,
    memoized_epoch: int | None = None,
) -> int | None:
    """Whole elapsed days since acquisition for a RECOVERED host."""
    recorded_elapsed = max(0, int(infection.get("time_infected") or 0))
    acq = infection.get("acquisition_epoch")
    if acq is None:
        acq = infection.get("infection_epoch")
    if acq is None:
        acq = memoized_epoch
    if evaluation_epoch is not None and acq is not None:
        elapsed_epochs = max(recorded_elapsed, int(evaluation_epoch) - int(acq))
    elif infection.get("time_infected") is not None:
        elapsed_epochs = recorded_elapsed
    else:
        return None
    if clock is None:
        return None
    if hasattr(clock, "day_index"):
        return int(clock.day_index(elapsed_epochs))
    return int(math.floor(clock.days_elapsed(elapsed_epochs)))


def _is_recovered_pcr_detectable(
    infection: Mapping[str, Any],
    *,
    molecular_model: Mapping[str, Any] | None,
    clock: Any | None,
    evaluation_epoch: int | None,
    memoized_epoch: int | None = None,
) -> bool:
    """Whether a RECOVERED host remains within the decoupled PCR detection window."""
    if molecular_model is None:
        return True
    if not (molecular_model.get("sensitivity_by_day") or []):
        return False
    age_days = _elapsed_days_for_recovered(
        infection, clock, evaluation_epoch, memoized_epoch=memoized_epoch,
    )
    if age_days is None:
        return False
    return assay_sensitivity_at_age(
        molecular_model, infection, clock, age_days=age_days,
    ) > 0.0


def _partition_host_states(
    ids: set[int],
    infected_ids: set[int],
    recovered_detectable_ids: set[int],
    recovered_undetectable_ids: set[int] | None = None,
) -> dict[str, int]:
    """Mutually exclusive host-state partition (ADV-063).

    Guarantees active infected, recovered PCR-detectable, recovered
    undetectable (post-cutoff), and uninfected counts are pairwise disjoint
    and sum identically to ``len(ids)``.
    """
    active = ids & infected_ids
    rec_det = (ids & recovered_detectable_ids) - active
    rec_undet = (
        (ids & recovered_undetectable_ids) - active - rec_det
        if recovered_undetectable_ids
        else set()
    )
    uninfected = ids - active - rec_det - rec_undet
    return {
        "infected": len(active),
        "recovered_pcr_detectable": len(rec_det),
        "recovered_undetectable": len(rec_undet),
        "uninfected": len(uninfected),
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
    infection: Mapping[str, Any],
    evaluation_epoch: int,
    *,
    memoized_epoch: int | None = None,
) -> int | None:
    """The current infection episode's absolute acquisition epoch, if known."""
    epoch = infection.get("acquisition_epoch")
    if epoch is None:
        epoch = infection.get("infection_epoch")
    if epoch is None:
        epoch = memoized_epoch
    if epoch is not None:
        return int(epoch)
    elapsed = infection.get("time_infected")
    if elapsed is None:
        return None
    return int(evaluation_epoch) - int(elapsed)


@dataclass(frozen=True, slots=True)
class InfectedRosterHostDayRequest:
    """Inputs for one read-only infected-roster host-day serialization."""

    agents: Sequence[Mapping[str, Any]]
    pathogen_id: str
    day: int
    wave: str
    evaluation_epoch: int
    clock: Any
    unreported_capacity: bool
    tier_members: Mapping[str, Sequence[int]] | None = field(default_factory=dict)
    reopened_by_tier: Mapping[str, Sequence[int]] | None = field(default_factory=dict)
    indication_reopened_by_tier: Mapping[str, Sequence[int]] | None = field(
        default_factory=dict,
    )
    sweep_reopened_by_tier: Mapping[str, Sequence[int]] | None = field(
        default_factory=dict,
    )
    roster: Sequence[int] = field(default_factory=list)
    confirmed_ids: set[int] | None = field(default_factory=set)
    already_sampled: set[int] | None = field(default_factory=set)
    selected_tiers: Mapping[int, str] | None = field(default_factory=dict)
    molecular_model: Mapping[str, Any] | None = None
    acquisition_epochs: Mapping[int, int] | None = None


@dataclass(frozen=True, slots=True)
class _RosterHostDayState:
    request: InfectedRosterHostDayRequest
    roster: list[int]
    confirmed_ids: set[int]
    already_sampled: set[int]
    selected_tiers: Mapping[int, str]
    indication_reopened_by_tier: Mapping[str, Sequence[int]]
    sweep_reopened_by_tier: Mapping[str, Sequence[int]]
    candidates: set[int]
    dispositions: dict[str, set[int]]


def _roster_host_day_state(
    request: InfectedRosterHostDayRequest,
) -> _RosterHostDayState:
    """Normalize the serialization inputs without changing their meaning."""
    tier_members = request.tier_members or {}
    reopened_by_tier = request.reopened_by_tier or {}
    roster = list(request.roster)
    confirmed_ids = {int(aid) for aid in (request.confirmed_ids or set())}
    already_sampled = {int(aid) for aid in (request.already_sampled or set())}
    dispositions = (
        {}
        if request.unreported_capacity
        else _disposition_inputs(
            tier_members=tier_members,
            reopened_by_tier=reopened_by_tier,
            roster=roster,
            confirmed_ids=confirmed_ids,
            already_sampled=already_sampled,
        )
    )
    return _RosterHostDayState(
        request=request,
        roster=roster,
        confirmed_ids=confirmed_ids,
        already_sampled=already_sampled,
        selected_tiers=request.selected_tiers or {},
        indication_reopened_by_tier=request.indication_reopened_by_tier or {},
        sweep_reopened_by_tier=request.sweep_reopened_by_tier or {},
        candidates=_union_nested(tier_members),
        dispositions=dispositions,
    )


def _active_infection(
    agent: Mapping[str, Any],
    pathogen_id: str,
    *,
    include_recovered: bool = False,
) -> Mapping[str, Any] | None:
    """The current (or optionally recovered-detectable) infection for an aboard host."""
    if agent_is_departed(agent):
        return None
    infection = (agent.get("pathogen_infections") or {}).get(
        pathogen_id, {},
    ) or {}
    allowed = {"INFECTED", "RECOVERED"} if include_recovered else {"INFECTED"}
    if str(infection.get("status") or "").upper() not in allowed:
        return None
    return infection


def _host_disposition(
    aid: int,
    state: _RosterHostDayState,
) -> str:
    if state.request.unreported_capacity:
        return UNREPORTED_CAPACITY_DAY
    if aid not in state.candidates:
        return "never_rostered"
    return next(
        name for name, members in state.dispositions.items() if aid in members
    )


def _host_role_label(agent: Mapping[str, Any]) -> str:
    role = str(agent.get("role") or "").lower()
    agent_class = str(agent.get("agent_class") or "").lower()
    if role == "crew" or (
        role != "passenger" and agent_class.startswith("crew")
    ):
        return "crew"
    return "passenger"


def _days_since_infection_at_roster(
    clock: Any,
    evaluation_epoch: int,
    acquisition_epoch: int | None,
) -> int | None:
    if acquisition_epoch is None:
        return None
    return int(math.floor(clock.days_elapsed(
        int(evaluation_epoch) - int(acquisition_epoch),
    )))


def _infected_host_row(
    agent: Mapping[str, Any],
    infection: Mapping[str, Any],
    state: _RosterHostDayState,
) -> list[Any]:
    """One schema-ordered row; every value is copied from existing state."""
    request = state.request
    aid = int(agent["agent_id"])
    memoized = (request.acquisition_epochs or {}).get(aid)
    acquisition_epoch = _absolute_acquisition_epoch(
        infection, request.evaluation_epoch, memoized_epoch=memoized,
    )
    days_since = _days_since_infection_at_roster(
        request.clock, request.evaluation_epoch, acquisition_epoch,
    )
    return [
        int(request.day),
        str(request.wave or ""),
        aid,
        _host_role_label(agent),
        acquisition_epoch,
        int(infection.get("episode") or 1),
        days_since,
        _host_disposition(aid, state),
        str(state.selected_tiers.get(aid) or "") if aid in state.roster else "",
        _reopen_channel(
            aid,
            state.indication_reopened_by_tier,
            state.sweep_reopened_by_tier,
        ),
        aid in state.already_sampled and aid not in state.confirmed_ids,
        aid in state.confirmed_ids,
        (
            "recovered_pcr_detectable"
            if str(infection.get("status") or "").upper() == "RECOVERED"
            else "infected"
        ),
        ROSTER_SEMANTICS_VERSION,
    ]


def infected_roster_host_day_rows(
    request: InfectedRosterHostDayRequest,
) -> list[list[Any]]:
    """Compact per-infected/recovered-detectable host roster rows for one day.

    This is a serialization-facing read of the same inputs the aggregate
    counters consume. It does not nominate, sample, draw, or alter engine
    state. Both active infected and PCR-detectable recovered hosts are emitted
    verbatim with explicit ``infection_status`` and ``roster_semantics_version``
    (ADV-063). Recovered hosts past ``detectable_duration_days`` (or on
    profiles without a day-indexed PCR curve) are excluded when
    ``molecular_model`` is supplied so emitted rows match
    ``roster_day_counters``. On an unreported-capacity date every aboard host
    is the explicit record-gap state; no ladder inference is made for that date.
    """
    state = _roster_host_day_state(request)
    acq_map = request.acquisition_epochs or {}
    rows: list[list[Any]] = []
    for agent in request.agents:
        infection = _active_infection(
            agent, request.pathogen_id, include_recovered=True,
        )
        if infection is None:
            continue
        if str(infection.get("status") or "").upper() == "RECOVERED":
            aid = int(agent["agent_id"])
            if not _is_recovered_pcr_detectable(
                infection,
                molecular_model=request.molecular_model,
                clock=request.clock,
                evaluation_epoch=request.evaluation_epoch,
                memoized_epoch=acq_map.get(aid),
            ):
                continue
        rows.append(_infected_host_row(agent, infection, state))
    return rows


def _split_recovered_hosts(
    aboard: Mapping[int, Mapping[str, Any]],
    pathogen_id: str,
    recovered_ids: set[int],
    *,
    molecular_model: Mapping[str, Any] | None,
    clock: Any | None,
    evaluation_epoch: int | None,
    acquisition_epochs: Mapping[int, int] | None,
) -> tuple[set[int], set[int]]:
    """Split RECOVERED hosts into PCR-detectable vs post-cutoff undetectable."""
    if molecular_model is None:
        return set(recovered_ids), set()
    acq_map = acquisition_epochs or {}
    detectable: set[int] = set()
    undetectable: set[int] = set()
    for aid in recovered_ids:
        infection = (aboard[aid].get("pathogen_infections") or {}).get(
            pathogen_id, {},
        ) or {}
        if _is_recovered_pcr_detectable(
            infection,
            molecular_model=molecular_model,
            clock=clock,
            evaluation_epoch=evaluation_epoch,
            memoized_epoch=acq_map.get(aid),
        ):
            detectable.add(aid)
        else:
            undetectable.add(aid)
    return detectable, undetectable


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
    capacity_nonbinding: bool = False,
    molecular_model: Mapping[str, Any] | None = None,
    evaluation_epoch: int | None = None,
    clock: Any | None = None,
    acquisition_epochs: Mapping[int, int] | None = None,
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
    infected_ids = _hosts_with_status(aboard, pathogen_id, "INFECTED")
    all_recovered_ids = _hosts_with_status(aboard, pathogen_id, "RECOVERED") - infected_ids
    recovered_detectable_ids, recovered_undetectable_ids = _split_recovered_hosts(
        aboard,
        pathogen_id,
        all_recovered_ids,
        molecular_model=molecular_model,
        clock=clock,
        evaluation_epoch=evaluation_epoch,
        acquisition_epochs=acquisition_epochs,
    )
    uninfected_ids = set(aboard) - infected_ids - all_recovered_ids
    candidates = _union_nested(tier_members)
    reopened = _union_nested(reopened_by_tier) & candidates
    distinct_specimens = len({int(aid) for aid in roster})
    disjoint = _disposition_inputs(
        tier_members=tier_members, reopened_by_tier=reopened_by_tier,
        roster=roster, confirmed_ids=confirmed_ids, already_sampled=already_sampled,
    )
    disjoint["never_rostered"] = set(aboard) - candidates
    rostered = disjoint["rostered"]
    unreached = disjoint["unreached_capacity_exhausted"]

    payload: dict[str, Any] = {
        "day": int(day),
        "wave": str(wave or ""),
        "roster_semantics_version": ROSTER_SEMANTICS_VERSION,
        "declared_capacity": int(capacity),
        "host_total": len(aboard),
        "candidate_total": len(candidates),
        "rostered_total": len(rostered),
        "unspent_capacity": (
            None if capacity_nonbinding else int(capacity) - distinct_specimens
        ),
    }
    if capacity_nonbinding:
        payload["capacity_nonbinding"] = True
    payload["active_infected_host_total"] = len(infected_ids)
    payload["recovered_pcr_detectable_host_total"] = len(recovered_detectable_ids)
    payload["recovered_undetectable_host_total"] = len(recovered_undetectable_ids)
    payload["recovered_host_total"] = len(all_recovered_ids)
    payload["uninfected_host_total"] = len(uninfected_ids)
    dispositions_conserved = True
    for name in _DISPOSITIONS:
        parts = _partition_host_states(
            disjoint[name],
            infected_ids,
            recovered_detectable_ids,
            recovered_undetectable_ids,
        )
        payload[f"{name}_infected"] = parts["infected"]
        payload[f"{name}_recovered_pcr_detectable"] = parts["recovered_pcr_detectable"]
        payload[f"{name}_recovered_undetectable"] = parts["recovered_undetectable"]
        payload[f"{name}_recovered"] = (
            parts["recovered_pcr_detectable"] + parts["recovered_undetectable"]
        )
        payload[f"{name}_uninfected"] = parts["uninfected"]
        payload[f"{name}_total"] = len(disjoint[name])
        if sum(parts.values()) != len(disjoint[name]):
            dispositions_conserved = False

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
    payload["partition_conserved"] = (
        dispositions_conserved
        and (
            payload["active_infected_host_total"]
            + payload["recovered_pcr_detectable_host_total"]
            + payload["recovered_undetectable_host_total"]
            + payload["uninfected_host_total"]
            == len(aboard)
        )
    )
    payload["candidate_reconciled"] = (
        payload["candidate_disposition_total"] == len(aboard)
        and payload["partition_conserved"]
        and not (set(rostered) - candidates)
    )
    if capacity_nonbinding:
        payload["capacity_reconciled"] = not unreached
    else:
        payload["capacity_reconciled"] = (
            distinct_specimens <= int(capacity)
            and (not unreached or distinct_specimens == int(capacity))
            and payload["unspent_capacity"] >= 0
        )
    return payload


def _hosts_with_status(
    aboard: Mapping[int, Mapping[str, Any]], pathogen_id: str, status: str,
) -> set[int]:
    return {
        aid for aid, agent in aboard.items()
        if str(((agent.get("pathogen_infections") or {}).get(pathogen_id) or {})
        .get("status") or "").upper() == status
    }

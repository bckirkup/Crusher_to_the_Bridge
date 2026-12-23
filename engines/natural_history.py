"""Host natural history: one owner for the course of an infection.

This module owns the per-pathogen infection record's *timeline* — the
incubation period a host drew, whether and when it presents, how severely,
when the illness ends, and when shedding ends — and the transitions that move
a record along it. The record itself still lives on the agent
(``KorkinAgent.infections`` in ``engines.infection_dynamics_bridge``), which is
where a consumer reads it; what lives here is every write that advances it and
every derived day-valued threshold read off it.

The reason for the seam is documented in
``docs/proposals/defect_resolution_plan.md`` (Track A, item A1): the reads and
the writes used to sit in four modules — the record on ``KorkinAgent``, the
transitions in ``orchestrator_epoch``, the consequences in
``engines.transmission_core``, and a boarding writer in ``engines.initiation``
— with nothing owning *which curve this host is on*. The clock and the curve
came to disagree because the transition that cleared illness and the read that
selected the curve had no common owner.

Nothing here is epidemiological: every constant is read from the pathogen
profile, and the two defaults present (``ONSET_DAY`` and the fallback recovery
day) are the legacy Person.java values that were already in force at the call
sites this module was extracted from.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

import numpy as np

from engines.illness_duration import (
    DRAW_EMPIRICAL_SURVIVAL,
    IllnessDurationModel,
)
from engines.incubation import (
    IncubationHost,
    IncubationModel,
    host_incubation_state,
)
from engines.infection_dynamics_bridge import (
    IllnessStatus,
    InfectionStatus,
    ever_presented,
)
from engines.pharmaceutical_interventions import (
    apply_treatment_at_onset,
    illness_multiplier,
)
from engines.sim_clock import crossed_day_boundary
from engines.strain_state import ImmuneRecord, StrainRegistry
from engines.transmission_core import draw_emesis_schedule, draw_symptom_axes

# Earliest day post-infection symptoms can appear (Person.java: dpi >= 1),
# before any strain-specific incubation modifier. Used only by pathogens
# without an ``incubation`` distribution block.
ONSET_DAY = 1.0

# Illness duration for a profile that declares none, from the same source.
DEFAULT_RECOVERY_DAY = 3

__all__ = [
    "DEFAULT_RECOVERY_DAY",
    "ONSET_DAY",
    "advance_infections",
    "clearance_days",
    "draw_symptom_onset",
    "draw_symptom_severity",
    "ever_presented",
    "host_age_band",
    "illness_duration_days",
    "incubation_days",
    "onset_day",
    "presentation_probability",
    "project_legacy_illness",
    "record_cleared_immunity",
    "record_unlabeled_clearance_immunity",
    "severity_on_day",
    "severity_probabilities",
]


def record_cleared_immunity(
    agent: Any,
    pathogen_id: str,
    cleared: list[str],
    strain_registry: StrainRegistry | None,
    epoch: int,
) -> None:
    """Write an immune record for each lineage that just cleared.

    One record per lineage, not one per infection: a co-infected host resolves
    two exposures and comes out of it with memory of both genotypes, which is
    the whole point of sequencing a mixed infection.
    """
    if strain_registry is None:
        return
    for strain_id in cleared:
        if strain_id not in strain_registry:
            continue
        strain = strain_registry.get(strain_id)
        agent.record_immunity(ImmuneRecord(
            pathogen_id=pathogen_id,
            genotype=strain.genotype,
            strain_id=strain_id,
            epoch=epoch,
            immune_escape=strain.immune_escape,
        ))


def record_unlabeled_clearance_immunity(
    agent: Any,
    pathogen_id: str,
    epoch: int,
) -> None:
    """Write the memory of a resolved exposure no lineage tracked.

    When variant surveillance is off, ``advance_resident_strains`` has no
    lineages to clear and ``record_cleared_immunity`` writes nothing, so a
    resolved infection leaves the host as susceptible as a naive one. The
    genotype-blind record — empty ``genotype`` and ``strain_id``, escape 0 —
    carries exactly the non-specific part of immunity (the refractory window)
    that a cleared infection confers, and is the only record a no-registry run
    can write.
    """
    agent.record_immunity(ImmuneRecord(
        pathogen_id=pathogen_id,
        genotype="",
        strain_id="",
        epoch=epoch,
        immune_escape=0.0,
    ))


def incubation_days(
    agent: IncubationHost,
    pathogen_id: str,
    inf: dict[str, Any],
    profile: dict[str, Any],
    rng: np.random.Generator,
) -> float:
    """This infection's incubation period, drawn once and then remembered.

    Drawn at the first progression step rather than at infection so every entry
    point — seeding, transmission, environmental acquisition — gets a draw, and
    conditioned on the inoculum actually acquired. An infection with no
    inoculum on record (a declared index case, a boarding host) is drawn at
    the reference dose. A pathogen with no ``incubation`` block keeps its
    fixed onset day.
    """
    stored = inf.get("incubation_days")
    if stored is not None:
        return float(stored)
    model = IncubationModel.from_mapping(profile.get("incubation"))
    if model is None:
        drawn = float(profile.get("symptom_onset_day", ONSET_DAY))
    else:
        acquired = float(inf["acquired_particles"])
        drawn = model.sample_days(
            dose=acquired if acquired > 0.0 else None,
            host=host_incubation_state(agent, pathogen_id),
            rng=rng,
        )
    inf["incubation_days"] = drawn
    return drawn


def illness_duration_days(
    inf: dict[str, Any],
    profile: dict[str, Any],
    rng: np.random.Generator,
) -> float | None:
    """This infection's illness duration, drawn once and then remembered.

    Drawn at the first progression step rather than at infection creation, for
    the same reason ``incubation_days`` draws lazily: every entry point —
    seeding, transmission, environmental acquisition, boarding — reaches the
    record through ``advance_infections`` with the run's RNG, and the stamp
    lands before the onset-time pharmaceutical override reads ``recovery_day``
    in the same call, so treatment shortens the host's drawn duration rather
    than the profile constant.

    Returns ``None`` without touching the record or the RNG when the profile
    declares no ``empirical_survival`` draw: an absent block, an explicit
    ``draw: "point"``, or an unstated draw on a block with no survival table
    is exactly the pre-distribution behaviour, including zero stream
    consumption. The ``draw`` key is read straight off the block
    before the model is built, so the shipped default does no table parsing
    per infection per epoch — a malformed table under ``point`` is rejected
    at data-validation time (schema, ``sanity_checker``, ``from_mapping``
    itself), which is where data defects belong.
    """
    stored = inf.get("recovery_day")
    if stored is not None:
        return float(stored)
    block = profile.get("illness_duration")
    if not isinstance(block, Mapping):
        return None
    stated_draw = block.get("draw")
    if (
        stated_draw is not None
        and str(stated_draw) != DRAW_EMPIRICAL_SURVIVAL
    ):
        return None
    if stated_draw is None and block.get("survival") is None:
        # An unstated draw without a table is the point path.
        return None
    drawn = float(IllnessDurationModel.from_mapping(block).sample_days(rng))
    inf["recovery_day"] = drawn
    return drawn


def onset_day(
    agent: IncubationHost,
    pathogen_id: str,
    inf: dict[str, Any],
    profile: dict[str, Any],
    rng: np.random.Generator,
) -> float:
    """Day post-infection this host's symptoms can first appear.

    A strain's incubation modifier shifts the host's own drawn period (negative
    = faster onset), so both halves of the phenotype axis are live for any
    pathogen whose incubation distribution has room below its median.
    """
    drawn = incubation_days(agent, pathogen_id, inf, profile, rng)
    return max(0.0, drawn + float(inf.get("strain_incubation_modifier", 0.0)))


def _require_active_profile_mode(
    profile: dict[str, Any] | None,
    key: str,
    active_value: str,
) -> None:
    """Fail closed if a profile passes a retired or unknown legacy mode."""
    if not profile:
        return
    raw = profile.get(key)
    if raw is None or raw == "":
        return
    mode = str(raw)
    if mode != active_value:
        raise ValueError(
            f"{key}={mode!r} is retired (see git tag pre-legacy-toggle-cleanup); "
            f"only {active_value!r} is supported",
        )


def presentation_probability(
    inf: dict[str, Any],
    prof: dict[str, Any],
    age_band: str = "",
) -> float:
    """Probability of presenting given infection, before the chronic boost.

    ``symptomatic_fraction_by_age_band`` conditions the measured proportion on
    the host's band — an exact-label lookup like the severity ladder, with
    ``symptomatic_fraction`` as the reference a band the profile does not name
    reads. Profiles carrying only ``symptomatic_fraction`` present at that
    measured proportion irrespective of acquisition dose; profiles carrying
    ``illness_probability`` keep the dose-conditional Hill form, which
    ``illness_probability.age_factor_by_age_band`` multiplies per band (a
    factor, not a replacement share — the Hill stays dose-conditional; a band
    the map does not name multiplies 1.0).
    """
    _require_active_profile_mode(prof, "presentation_age_mode", "by_age_band")
    by_band = prof.get("symptomatic_fraction_by_age_band") or {}
    band_value = by_band.get(age_band) if age_band else None
    if band_value is not None:
        return float(band_value)
    fixed = prof.get("symptomatic_fraction")
    if fixed is not None:
        return float(fixed)
    ill_params = prof.get("illness_probability", {})
    eta_p = ill_params.get("eta", 0.508)
    gamma_p = ill_params.get("gamma", 0.095)
    probability = 1.0 - math.pow(
        1.0 + eta_p * inf["acquired_particles"], -gamma_p
    )
    factors = ill_params.get("age_factor_by_age_band") or {}
    factor = factors.get(age_band) if age_band else None
    if factor is not None:
        probability *= float(factor)
    return probability


def draw_symptom_onset(
    agent: Any,
    pid: str,
    inf: dict[str, Any],
    prof: dict[str, Any],
    rng: np.random.Generator,
    _epoch: int = 0,
) -> None:
    """One presentation draw for a host past its incubation period.

    The draw is dose-conditional for a Hill-form profile and dose-independent
    for a profile declaring ``symptomatic_fraction``.
    An imported host carries no acquisition dose, so its record states
    ``will_present`` and that boolean replaces the dose draw: without the seam
    a dose of zero would make every imported host asymptomatic and the
    boarding state axis silently void.

    Vaccination and prophylaxis scale this draw rather than the acquisition
    that preceded it, because that is where their measured effect sits: both
    reduce symptomatic influenza while leaving infection itself largely
    untouched.
    """
    forced = inf.get("will_present")
    if forced is None:
        ill_prob = presentation_probability(
            inf, prof, host_age_band(agent),
        )
        ill_prob = min(1.0, ill_prob + agent.get_chronic_illness_boost(pid))
        ill_prob *= illness_multiplier(agent, pid)
        presents = rng.random() < ill_prob
    else:
        presents = bool(forced)
    if presents:
        inf["illness"] = IllnessStatus.SYMPTOMATIC
        inf["onset_time_infected"] = inf.get("time_infected", 0)
        inf["presented"] = True
        draw_symptom_axes(inf, prof, rng)
        draw_emesis_schedule(agent, pid, prof, rng)
        apply_treatment_at_onset(agent, pid, inf, prof)
        if inf.get("symptom_severity") in (None, "", "asymptomatic"):
            inf["symptom_severity"] = draw_symptom_severity(
                prof, rng, host_age_band(agent),
            )
        inf["symptom_severity_peak"] = inf["symptom_severity"]
        inf["symptom_severity"] = severity_on_day(
            prof, inf["symptom_severity_peak"], 0,
        )
        if agent.illness_status == IllnessStatus.NOT_ILL:
            agent.illness_status = IllnessStatus.SYMPTOMATIC
    else:
        inf["symptom_severity"] = "asymptomatic"


def host_age_band(agent: Any) -> str:
    """The age band label one host carries, or the empty string.

    Every agent the run builds carries ``age_band``; the fallback exists for
    the minimal hosts that exercise the presentation draw alone, and it reads
    the profile's declared reference vector rather than inventing a band.
    """
    try:
        band = agent.age_band
    except AttributeError:
        return ""
    return str(band or "")


def severity_probabilities(
    severity: dict[str, Any],
    age_band: str = "",
    profile: dict[str, Any] | None = None,
) -> list[float]:
    """The five-state distribution one host's age band reads.

    ``base_probabilities_by_age_band`` is an exact-label lookup, as the
    incubation host factors are, and ``base_probabilities`` is the declared
    reference vector a band the profile does not name reads: severity that
    spans orders of magnitude across age cannot be interpolated between two
    labels whose numeric spans the population configs never state.
    """
    _require_active_profile_mode(profile, "severity_age_mode", "by_age_band")
    by_band = severity.get("base_probabilities_by_age_band") or {}
    vector = by_band.get(age_band) if age_band else None
    if vector is None:
        vector = severity.get("base_probabilities") or []
    return [float(value) for value in vector]


def conditional_symptomatic_probabilities(
    profile: dict[str, Any],
    age_band: str = "",
) -> np.ndarray | None:
    """Return four-state conditional symptomatic probabilities for ``age_band`` (ADV-079).

    Precedence:
    1. Native ``conditional_symptomatic_probabilities_by_age_band[age_band]`` when
       declared on ``severity_model`` (eliminates flat ``0.31/0.69`` ISR inflation).
    2. Exact infection-denominated conditional projection against
       ``symptomatic_fraction_by_age_band[age_band]`` when declared:
       ``P(moderate|symp) = moderate_inf / p_symp``,
       ``P(severe_critical|symp) = severe_inf / p_symp``,
       ``P(subclinical|symp) = subclinical_inf / p_symp``,
       ``P(mild|symp) = 1 - (subclinical + moderate + severe_critical) / p_symp``.
    3. Legacy five-state renormalization ``probabilities[1:] / sum(probabilities[1:])``
       for profiles without per-band symptomatic presentation fractions.
    """
    severity = profile.get("severity_model", {})
    states = severity.get("states", [])
    probabilities = severity_probabilities(severity, age_band, profile)
    if len(states) != 5 or len(probabilities) != 5:
        return None
    cond_map = severity.get("conditional_symptomatic_probabilities_by_age_band") or {}
    if age_band and age_band in cond_map:
        vec = np.asarray([float(v) for v in cond_map[age_band]], dtype=float)
        if vec.size == 4 and vec.sum() > 0.0:
            return vec / vec.sum()
    symp_by_band = profile.get("symptomatic_fraction_by_age_band") or {}
    if age_band and age_band in symp_by_band:
        p_symp = float(symp_by_band[age_band])
        sub_inf, mod_inf, sev_inf = probabilities[1], probabilities[3], probabilities[4]
        non_mild_inf = sub_inf + mod_inf + sev_inf
        if p_symp > 0.0 and non_mild_inf <= p_symp:
            cond = np.asarray(
                [
                    sub_inf / p_symp,
                    (p_symp - non_mild_inf) / p_symp,
                    mod_inf / p_symp,
                    sev_inf / p_symp,
                ],
                dtype=float,
            )
            return cond / cond.sum()
    symp = np.asarray(probabilities[1:], dtype=float)
    return symp / symp.sum()


def draw_symptom_severity(
    profile: dict[str, Any],
    rng: np.random.Generator,
    age_band: str = "",
) -> str:
    """Draw one symptomatic state from the age-conditioned severity distribution.

    The state drawn is the **peak** of the course. Where the profile declares a
    trajectory, ``severity_on_day`` reads the day the host is on and returns
    what an observer sees on it, which is at or below this state.

    Uses native age-band conditional probabilities (ADV-079) so that
    ``P(symp | band) * P(state | symp, band)`` recovers exact infection-denominated
    ISR/ICR rates with 0% renormalization inflation.
    Retired ``severity_age_mode: "flat"`` fails closed with ValueError.
    """
    severity = profile.get("severity_model", {})
    states = severity.get("states", [])
    symptomatic_probabilities = conditional_symptomatic_probabilities(profile, age_band)
    if len(states) != 5 or symptomatic_probabilities is None:
        return ""
    symptomatic_states = [str(state) for state in states[1:]]
    return str(rng.choice(symptomatic_states, p=symptomatic_probabilities))


def severity_on_day(
    prof: dict[str, Any],
    peak_severity: str,
    day_index: int,
) -> str:
    """The severity an observer sees on one day of a course peaking at ``peak``.

    ``severity_model.trajectory_ladder_offsets_by_day`` is authored on the
    onset axis, one entry per day, like the shedding curve, and its last entry
    is held for a longer illness. Each entry is a count of rungs below the
    peak, so an absent trajectory holds the peak for the whole illness — the
    single-state behaviour this replaces, and what every shipped profile still
    gets.

    The floor is the mildest symptomatic rung. A host carrying ``SYMPTOMATIC``
    illness is never moved onto the asymptomatic rung: that rung means the host
    never presented, which is what the presentation draw decides and not
    something a day of the course can undo.
    """
    severity = prof.get("severity_model") or {}
    offsets = severity.get("trajectory_ladder_offsets_by_day") or []
    states = [str(state) for state in severity.get("states") or []]
    if not offsets or peak_severity not in states:
        return peak_severity
    peak_index = states.index(peak_severity)
    if peak_index <= 1:
        return peak_severity
    offset = int(offsets[min(max(day_index, 0), len(offsets) - 1)])
    return states[min(peak_index, max(1, peak_index + offset))]


def _advance_severity(
    clock: Any,
    inf: dict[str, Any],
    prof: dict[str, Any],
    epochs_infected: int,
) -> None:
    """Move this epoch's visible severity along the host's own course.

    Read from the peak and the day rather than accumulated from the last
    epoch, so the path does not depend on how finely time is cut and a record
    written before this seam existed still resolves.
    """
    peak = inf.get("symptom_severity_peak")
    onset_time = inf.get("onset_time_infected")
    if not peak or onset_time is None:
        return
    day_index = clock.day_index(max(0, epochs_infected - int(onset_time)))
    inf["symptom_severity"] = severity_on_day(prof, peak, day_index)


def clearance_days(
    agent: Any,
    pid: str,
    inf: dict[str, Any],
    prof: dict[str, Any],
    onset: float,
) -> tuple[float, float]:
    """Illness and shedding clearance days for one infection, both from onset.

    ``recovery_day`` is the illness duration; ``shedding_duration_days`` is the
    infectious period, and a profile that omits it says the two coincide. The
    shedding threshold is never earlier than the illness one, so a host whose
    illness is extended keeps shedding to the end of that illness.

    The infection record is read before the profile, because a chronic shedder
    carries a host-specific infectious period stamped onto the record at
    infection.
    """
    recovery_day = agent.get_chronic_recovery_day(
        pid, inf.get("recovery_day", prof.get("recovery_day", DEFAULT_RECOVERY_DAY)),
    )
    shedding_duration = float(
        inf.get(
            "shedding_duration_days",
            prof.get("shedding_duration_days", recovery_day),
        ),
    )
    return (
        onset + recovery_day,
        onset + max(shedding_duration, float(recovery_day)),
    )


def _clear_emesis_records(agent: Any, pid: str) -> None:
    """Drop the emesis records an ended illness leaves behind."""
    agent.emesis_episode_schedule_by_pathogen.pop(pid, None)
    agent.emesis_titre_gec_per_ml_by_pathogen.pop(pid, None)
    agent.emesis_censored_below_lod_by_pathogen.pop(pid, None)
    agent.emesis_deposition_records_by_pathogen.pop(pid, None)


def advance_infections(
    agent: Any,
    pathogen_profiles: dict[str, dict[str, Any]],
    rng: np.random.Generator,
    strain_registry: StrainRegistry | None = None,
    epoch: int = 0,
) -> None:
    """Advance every open infection on one host by a single epoch."""
    for pid, inf in tuple(agent.infections.items()):
        if inf["status"] != InfectionStatus.INFECTED:
            continue
        _advance_one_infection(
            agent, pid, inf, pathogen_profiles.get(pid, {}),
            rng, strain_registry, epoch,
        )


def _advance_one_infection(
    agent: Any,
    pid: str,
    inf: dict[str, Any],
    prof: dict[str, Any],
    rng: np.random.Generator,
    strain_registry: StrainRegistry | None,
    epoch: int,
) -> None:
    """Advance one host's one open infection: onset, severity, clearance."""
    _require_active_profile_mode(
        prof, "presentation_draw_mode", "once_per_course",
    )
    clock = agent.clock
    if inf["time_infected"] is not None:
        inf["time_infected"] += 1

    # The counter is in epochs; every threshold below is in days.
    epochs_infected = inf["time_infected"] or 0
    days_infected = clock.days_elapsed(epochs_infected)
    # Stamp the drawn illness duration before anything below can read it:
    # draw_symptom_onset applies treatment, which shortens this host's
    # value, and clearance_days reads the record ahead of the profile.
    illness_duration_days(inf, prof, rng)
    onset = onset_day(agent, pid, inf, prof, rng)
    if (
        inf["illness"] == IllnessStatus.NOT_ILL
        and crossed_day_boundary(clock, epochs_infected, onset)
        and not inf.get("presentation_drawn")
    ):
        # The declared presentation probability is a share of courses, spent
        # once at the epoch crossing this host's drawn incubation period.
        inf["presentation_drawn"] = True
        draw_symptom_onset(agent, pid, inf, prof, rng, epoch)
    elif inf["illness"] == IllnessStatus.SYMPTOMATIC:
        _advance_severity(clock, inf, prof, epochs_infected)

    illness_clearance_day, shedding_clearance_day = clearance_days(
        agent, pid, inf, prof, onset,
    )
    if (
        days_infected >= illness_clearance_day
        and inf["illness"] == IllnessStatus.SYMPTOMATIC
    ):
        # Illness ends on its own clock, and the emesis records are part of
        # the illness: convalescent shedding is faecal, not emetic.
        inf["illness"] = IllnessStatus.RECOVERED
        _clear_emesis_records(agent, pid)
    cleared: list[str] = []
    tracked_lineages, clearance_by_strain = _resident_clearance_days(
        agent, pid, prof, onset, shedding_clearance_day,
    )
    residents_left = agent.advance_resident_strains(
        pid, shedding_clearance_day, cleared,
        shedding_clearance_by_strain=clearance_by_strain,
        preserve_primary_course=bool(prof.get("emission_shape")),
    )
    record_cleared_immunity(agent, pid, cleared, strain_registry, epoch)
    last_tracked_lineage_closed = (
        bool(prof.get("emission_shape"))
        and tracked_lineages
        and residents_left == 0
    )
    if (
        days_infected >= shedding_clearance_day and residents_left == 0
    ) or last_tracked_lineage_closed:
        if not cleared:
            record_unlabeled_clearance_immunity(agent, pid, epoch)
        # The hand load has to survive convalescent shedding, so it is
        # dropped with the infection rather than with the illness.
        inf["status"] = InfectionStatus.RECOVERED
        inf["illness"] = IllnessStatus.RECOVERED
        agent.cumulative_exposure.pop(pid, None)
        agent.cumulative_exposure_by_route.pop(pid, None)
        agent.cumulative_supply_exposure.pop(pid, None)
        agent.hand_load_by_pathogen.pop(pid, None)
        agent.hand_source_agent_by_pathogen.pop(pid, None)
        agent.hand_protected_load_by_pathogen.pop(pid, None)
        agent.hand_protected_pending_by_pathogen.pop(pid, None)
        agent.hand_sequester_capacity_by_pathogen.pop(pid, None)
        agent.hand_self_pool_by_pathogen.pop(pid, None)
        _clear_emesis_records(agent, pid)


def _resident_clearance_days(
    agent: Any, pid: str, prof: dict[str, Any], onset: float, shedding_clearance_day: float,
) -> tuple[bool, dict[str, float] | None]:
    # Co-resident lineages clear on their own clocks, so the pathogen-level
    # infection stays open until the last one goes: a strain acquired on
    # day four is still being shed when the primary infection would have
    # ended. A lineage is carried for as long as it is shed, not only for
    # as long as the host is ill.
    clearance_by_strain = None
    tracked_lineages = bool(agent.resident_strains(pid))
    if prof.get("emission_shape"):
        residents = agent.resident_strains(pid)
        duration_after_onset = shedding_clearance_day - onset
        clearance_by_strain = {}
        for strain_id, resident in residents.items():
            primary = resident.primary_course
            strain_onset = onset if primary else agent._resident_virtual_incubation(
                prof, resident,
            )
            clearance_by_strain[strain_id] = strain_onset + duration_after_onset
    return tracked_lineages, clearance_by_strain


def project_legacy_illness(agent: Any) -> None:
    """Rewrite the agent-level illness fields from the per-pathogen records.

    The agent-level fields are a summary channel, not a second state machine:
    every summary, VSP threshold and legacy prevalence series reads them, and
    they used to be updated only on the transitions the fallback happened to
    see. A host re-infected before its last lineage cleared therefore never
    reached agent-level recovery and latched SYMPTOMATIC for the rest of the
    voyage, while the records it shadows kept moving.

    A host with no records keeps whatever the fallback path gave it.
    """
    if not agent.infections:
        return
    active = [
        inf for inf in agent.infections.values()
        if inf["status"] == InfectionStatus.INFECTED
    ]
    if not active:
        if agent.infection_status == InfectionStatus.INFECTED:
            agent.infection_status = InfectionStatus.RECOVERED
            agent.illness_status = IllnessStatus.RECOVERED
        return
    agent.infection_status = InfectionStatus.INFECTED
    agent.time_infected = max(inf["time_infected"] or 0 for inf in active)
    symptomatic = any(
        inf["illness"] == IllnessStatus.SYMPTOMATIC for inf in active
    )
    agent.illness_status = (
        IllnessStatus.SYMPTOMATIC if symptomatic else IllnessStatus.NOT_ILL
    )

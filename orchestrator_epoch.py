"""
orchestrator_epoch.py – Per-epoch simulation step functions
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Each function handles one discrete phase of the epoch loop:
FRED compliance, mid-cruise introductions, infection progression,
observation sampling, quarantine confinement, cost accounting,
and microflora disruption computation.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from crusher_labs.modalities.clinical_strain_typing import specimen_genotype_mixture
from crusher_labs.modalities.long_read_sequencing import (
    SPECIMEN_CLINICAL,
    SPECIMEN_CLINICAL_CULTURE,
    LongReadVerificationRequest,
)
from crusher_labs.modalities.wearable import WearableDataStream
from engines.crew_duty_exclusion import (
    ACTION_EXCLUDED,
    ACTION_REFUSED,
    ACTION_RELEASED,
    CrewDutyExclusionTracker,
)
from engines.infection_dynamics_bridge import (
    DEFAULT_AIRBORNE_HALF_LIFE_HOURS,
    UNSOURCED_AIRBORNE_EMISSION_FRACTION,
    IllnessStatus,
    InfectionStatus,
    KorkinShipEngine,
)
from engines.initiation import (
    apply_explicit_seeds,
    draw_port_call,
    initiation_owned_pathogens,
    preboarding_reportable_ids,
    record_boarding_reports,
)
from engines.natural_history import advance_infections, project_legacy_illness
from engines.sim_clock import SimClock, config_epochs_for_hours
from engines.strain_state import StrainRegistry
from engines.transmission_core import (
    VOMITING_AXIS,
    TransmissionCore,
    has_symptom_axis,
)
from engines.voyage_itinerary import agent_is_departed
from engines.wearable_monitor import WearableMonitor
from orchestrator_types import (
    DEFAULT_AIRBORNE_FRACTION,
    DEFAULT_GRAYWATER_FRACTION,
    DEFAULT_GRAYWATER_PROPAGATION_FACTOR,
    DEFAULT_SURFACE_FRACTION,
    LOCATION_ISOLATED,
    STATUS_ALERT,
    STATUS_CONFIRMED,
    STATUS_LOCKDOWN,
    STATUS_RANK,
    STATUS_SUSPECTED,
    ObservationEngine,
    ObservationResults,
    ProtocolContext,
    SimulationState,
)
from telemetry_buffer.agent_axes import (
    INFECTION_RECOVERED,
    INFECTION_SUSCEPTIBLE,
    PRESENTATION_SEVERE,
    PRESENTATION_SYMPTOMATIC,
    agent_has_symptomatic_presentation,
    agent_is_infected,
    agent_requires_confinement,
    resolve_agent_axes,
)
from telemetry_buffer.fields import (
    AGENT_CABIN_MATE_IDS,
    AGENT_CLASS,
    AGENT_ROLE,
    AGENT_SHEDDING_RATE,
    AGENT_SYMPTOM_PRESENTATION,
    AGENT_WORK_ZONE,
    agent_id,
    zone_pathogen_mass,
)


# All confined IDs (quarantined + isolated) helper
def _all_confined(state: SimulationState) -> set[int]:
    return state.isolated_ids | state.quarantined_ids


def build_wastewater_pathogen_mass(
    zone_names: list[str],
    zone_surface: dict[str, float],
    graywater_frac: float,
    graywater_zones: list[str],
) -> dict[str, float]:
    """Pool graywater pathogen mass from all zones into collection points."""
    per_zone = {
        zname: zone_surface.get(zname, 0.0) * graywater_frac
        for zname in zone_names
    }
    if not graywater_zones:
        return per_zone

    pooled = sum(per_zone.values())
    return dict.fromkeys(graywater_zones, pooled)


def build_wastewater_pathogen_mass_by_id(
    zone_names: list[str],
    pathogen_mass_by_id: dict[str, dict[str, float]] | None,
    graywater_frac: float,
    graywater_zones: list[str],
) -> dict[str, dict[str, float]] | None:
    """Pool per-pathogen graywater mass from all zones into collection points."""
    if not pathogen_mass_by_id:
        return None
    if not graywater_zones:
        return pathogen_mass_by_id

    pooled_by_id: dict[str, dict[str, float]] = {}
    for pid, masses in pathogen_mass_by_id.items():
        pooled = sum(masses.get(zname, 0.0) * graywater_frac for zname in zone_names)
        pooled_by_id[pid] = dict.fromkeys(graywater_zones, pooled)
    return pooled_by_id


# ── Quarantine admission (shared compliance gate) ────────────────────────

def _escort_delay_epochs(syndromic: Any) -> int:
    """Resolved order-to-admission escort latency in epochs.

    Zero restores the instant-admission baseline (the order lands the host
    in ``quarantined_ids`` the same epoch it is written). Mocked/stub
    modalities that fabricate the attribute read as the baseline, not a
    configured delay.
    """
    value = getattr(syndromic, "escort_delay_epochs", 0)
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return 0
    return int(value or 0)


def _defiant_escalation_epochs(syndromic: Any) -> int:
    """Resolved refusal->compelled-confinement hold-out in epochs.

    The shipped bound is 24 h (``fred_behavior.defiant_escalation_hours``).
    Mocked/stub modalities without the attribute read as never-compelled —
    the pre-DEFIANT-ESC-01 absorbing-refusal baseline — so legacy fixtures
    keep their refusal behaviour.
    """
    value = getattr(syndromic, "defiant_escalation_epochs", None)
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return 1 << 30
    return int(value or 0)


def step_escort_admissions(epoch: int, state: SimulationState) -> None:
    """Admit hosts whose escorted arrival lands this epoch.

    Runs at the same end-of-epoch stage that writes confinement orders, so
    a delay of *k* epochs keeps the ordered host mobile -- and emitting at
    its scheduled location -- for exactly *k* transmission epochs after
    the order.
    """
    for aid in sorted(
        aid for aid, due in state.escort_pending.items() if epoch >= due
    ):
        state.escort_pending.pop(aid, None)
        state.quarantine_order_epoch.pop(aid, None)
        state.quarantined_ids.add(aid)
        state.compliance_log.append({
            "epoch": epoch, "agent_id": aid,
            "action": "escorted_admission",
            "compliance_class": state.compliance_class_by_agent.get(aid),
        })


# ── Presenting-sign detection (NORO-DETECT-01) ────────────────────────
#
# A config-declared trigger switches symptomatic confinement from
# model-truth onset to the pathogen profile's declared observable sign
# (observation_model.presenting_sign). One observer pair per wired sign
# name lives here; a pathogen joins the channel by declaration in its
# profile, never by a pathogen-named branch. Hosts whose symptomatic
# infections can never present the declared sign keep the onset-order
# channel.


def _emesis_can_present(
    agent: Any, pathogen_id: str, infection: dict[str, Any],
) -> bool:
    """Whether this infection can still produce an observable emesis.

    The onset-relative schedule is drawn at symptomatic onset and only
    for the vomiting axis; a non-vomiting axis or an empty episode draw
    means no sign ever arrives, so the host must stay on the onset
    channel rather than wait forever. Already-deposited records count
    as can-present.
    """
    if not has_symptom_axis(infection, VOMITING_AXIS):
        return False
    records = getattr(agent, "emesis_deposition_records_by_pathogen", None) or {}
    if records.get(pathogen_id):
        return True
    schedule = getattr(agent, "emesis_episode_schedule_by_pathogen", None) or {}
    return bool(schedule.get(pathogen_id))


def _emesis_first_sign_epoch(agent: Any, pathogen_id: str) -> int | None:
    """The epoch the host's first emesis physically landed, if any has."""
    records = getattr(agent, "emesis_deposition_records_by_pathogen", None) or {}
    epochs = [
        int(rec["epoch"])
        for rec in records.get(pathogen_id) or ()
        if rec.get("epoch") is not None
    ]
    return min(epochs) if epochs else None


# sign name -> (can this infection still produce the sign, epoch the
# first sign physically landed). The schema enum and this registry grow
# together when a new sign is wired.
_SIGN_OBSERVERS: dict[str, tuple[Any, Any]] = {
    "emesis": (_emesis_can_present, _emesis_first_sign_epoch),
}


def _sign_channel_scan_agent(
    agent: Any, sign_by_pathogen: dict[str, str],
) -> tuple[bool, bool, list[int]]:
    """One host's sign-channel status: (gated, onset_channel, sign epochs).

    Each symptomatic infection resolves independently: an infection on a
    pathogen declaring no wired sign, or one that can never present its
    declared sign, puts the host on the onset channel — one such
    infection is enough to order at onset. Otherwise the host is gated
    until the earliest observed sign plus the clinic wait.
    """
    gated = False
    onset_channel = False
    sign_epochs: list[int] = []
    for pid, infection in agent.infections.items():
        if infection.get("illness") != IllnessStatus.SYMPTOMATIC:
            continue
        observers = _SIGN_OBSERVERS.get(sign_by_pathogen.get(pid, ""))
        if observers is None:
            onset_channel = True
            continue
        can_present, first_epoch = observers
        if not can_present(agent, pid, infection):
            onset_channel = True
            continue
        gated = True
        seen = first_epoch(agent, pid)
        if seen is not None:
            sign_epochs.append(seen)
    return gated, onset_channel, sign_epochs


def step_presenting_sign_detection(
    epoch: int,
    engine: KorkinShipEngine,
    state: SimulationState,
    syndromic: Any,
) -> None:
    """Stamp presenting-sign observations and maintain the sign gate.

    Runs once per epoch before the confinement pass, on the engine's own
    infection records — the sign is a physical event (first emesis
    deposited), which the projected order-layer agent dicts do not
    carry. ``sign_gated_ids`` holds hosts whose only symptomatic
    channel is the declared sign; ``presenting_sign_epoch`` latches the
    first observed sign; ``sign_order_due_epoch`` is that epoch plus
    the resolved clinic wait.

    Draws nothing — the RNG stream is untouched.
    """
    wait = int(getattr(syndromic, "clinic_wait_epochs", 0) or 0)
    sign_by_pathogen = (
        getattr(syndromic, "presenting_sign_by_pathogen", None) or {}
    )
    for agent in engine.agents:
        aid = int(agent.agent_id)
        gated, onset_channel, sign_epochs = _sign_channel_scan_agent(
            agent, sign_by_pathogen,
        )
        if onset_channel or not gated:
            state.sign_gated_ids.discard(aid)
            state.sign_order_due_epoch.pop(aid, None)
            continue
        state.sign_gated_ids.add(aid)
        if not sign_epochs:
            state.sign_order_due_epoch.pop(aid, None)
            continue
        if aid not in state.presenting_sign_epoch:
            state.presenting_sign_epoch[aid] = min(sign_epochs)
        state.sign_order_due_epoch[aid] = (
            state.presenting_sign_epoch[aid] + wait
        )


def try_admit_to_quarantine(
    epoch: int,
    aid: int,
    state: SimulationState,
    syndromic: Any,
    *,
    action_ok: str,
    action_refuse: str,
    epochs_since_order: int = 0,
    agent_class: str | None = None,
    is_symptomatic: bool = False,
    detection_channel: str | None = None,
) -> bool:
    """Admit *aid* to quarantine if FRED compliance check passes.

    Returns ``True`` when the agent is added to ``quarantined_ids``,
    ``False`` when they refuse (tracked in ``quarantine_refusers``), are
    already confined / already refusing, or -- under a non-zero escort
    delay -- are queued in ``escort_pending`` and admit when it elapses.
    """
    if aid in _all_confined(state) or aid in state.quarantine_refusers:
        return False
    if aid in state.escort_pending:
        return False
    override = state.agent_behavioral_overrides.get(aid)
    chronic_boost = state.chronic_behavioral_mods.get(
        aid, {},
    ).get("quarantine_compliance_boost", 0.0)
    if syndromic.check_quarantine_compliance(
        aid, epochs_since_order,
        behavioral_override=override,
        chronic_compliance_boost=chronic_boost,
        agent_class=agent_class,
        is_symptomatic=is_symptomatic,
    ):
        # Mirror sticky class onto SimulationState for telemetry
        cls = getattr(syndromic, "_compliance_class", {}).get(aid)
        if cls is not None:
            state.compliance_class_by_agent[aid] = cls
        escort_delay = _escort_delay_epochs(syndromic)
        if escort_delay > 0:
            state.escort_pending[aid] = epoch + escort_delay
            entry = {
                "epoch": epoch, "agent_id": aid,
                "action": "escort_order",
                "compliance_class": cls,
                "escort_due_epoch": epoch + escort_delay,
            }
            if detection_channel is not None:
                entry["detection_channel"] = detection_channel
            state.compliance_log.append(entry)
            return False
        state.quarantined_ids.add(aid)
        entry = {
            "epoch": epoch, "agent_id": aid, "action": action_ok,
            "compliance_class": cls,
        }
        if detection_channel is not None:
            entry["detection_channel"] = detection_channel
        state.compliance_log.append(entry)
        return True
    cls = getattr(syndromic, "_compliance_class", {}).get(aid)
    if cls is not None:
        state.compliance_class_by_agent[aid] = cls
    state.quarantine_refusers.add(aid)
    state.quarantine_order_epoch[aid] = epoch
    entry = {
        "epoch": epoch, "agent_id": aid, "action": action_refuse,
        "compliance_class": cls,
    }
    if detection_channel is not None:
        entry["detection_channel"] = detection_channel
    state.compliance_log.append(entry)
    return False


def step_self_isolation(
    epoch: int,
    agents: list[dict[str, Any]],
    state: SimulationState,
    syndromic: Any,
    scope_role: str,
    epochs_since_offer: int,
) -> int:
    """Voluntary self-isolation under a latched recognition state.

    INFO-SUPPRESS-V1: the shipped FRED sticky classes govern
    participation -- compliant isolate at once, reluctant once the
    declared delay elapses or when symptomatic, defiant never. Unlike a
    confinement ORDER a declined offer leaves no refuser mark:
    declining voluntary isolation is not refusing an order, so the
    symptomatic path keeps working on non-participants. Agents already
    confined, escorted, or refusers of a formal order are left alone.

    Returns the count newly admitted this epoch.
    """
    admitted = 0
    for agent in agents:
        aid = agent_id(agent)
        if (
            aid in _all_confined(state)
            or aid in state.escort_pending
            or aid in state.quarantine_refusers
        ):
            continue
        if scope_role != "all" and agent.get(AGENT_ROLE) != scope_role:
            continue
        if syndromic.check_quarantine_compliance(
            aid, epochs_since_offer,
            behavioral_override=state.agent_behavioral_overrides.get(aid),
            chronic_compliance_boost=state.chronic_behavioral_mods.get(
                aid, {},
            ).get("quarantine_compliance_boost", 0.0),
            agent_class=agent.get(AGENT_CLASS),
            is_symptomatic=agent_requires_confinement(agent),
        ):
            cls = getattr(syndromic, "_compliance_class", {}).get(aid)
            if cls is not None:
                state.compliance_class_by_agent[aid] = cls
            state.quarantined_ids.add(aid)
            state.info_suppression_admitted_ids.add(aid)
            state.compliance_log.append({
                "epoch": epoch, "agent_id": aid,
                "action": "self_isolation",
                "compliance_class": cls,
            })
            admitted += 1
    return admitted


# ── VSP state synchronization ────────────────────────────────────────────

def sync_vsp_isolation(
    epoch: int,
    engine: KorkinShipEngine,
    state: SimulationState,
    syndromic: Any,
) -> None:
    """Sync VSP-triggered quarantine from the engine back to SimulationState.

    Dead path in-tree: no non-test call site invokes this — every engine is
    constructed with ``vsp_isolation=False`` (see ``orchestrator_init``), so
    ``engine.step()`` never self-quarantines. Kept as the labelled pair of
    that dormant policy channel; removal candidate alongside it.

    The Korkin engine's ``step()`` may independently quarantine agents via the
    VSP 3% threshold.  Those IDs must be merged into SimulationState so that
    downstream functions (telemetry, confinement, recording) see a consistent
    set.  VSP confinement is quarantine (confined to quarters, still
    HVAC-connected), not true isolation.

    Compliance is checked before admission; agents who refuse stay out of
    ``state.quarantined_ids`` and are removed from ``engine.quarantined_ids``
    so the two sets stay aligned.
    """
    vsp_new = engine.quarantined_ids - _all_confined(state)
    for aid in sorted(vsp_new):
        admitted = try_admit_to_quarantine(
            epoch, aid, state, syndromic,
            action_ok="vsp_quarantine",
            action_refuse="refused_vsp_quarantine",
        )
        if not admitted and aid not in state.quarantined_ids:
            engine.quarantined_ids.discard(aid)


# ── FRED compliance ──────────────────────────────────────────────────────

def _fred_admit_delayed_compliance(
    epoch: int,
    aid: int,
    epochs_since: int,
    state: SimulationState,
    syndromic: Any,
) -> None:
    state.quarantine_refusers.discard(aid)
    cls = getattr(syndromic, "_compliance_class", {}).get(aid)
    if cls is not None:
        state.compliance_class_by_agent[aid] = cls
    state.compliance_log.append({
        "epoch": epoch, "agent_id": aid,
        "action": "delayed_compliance",
        "delay": epochs_since,
        "compliance_class": cls,
    })
    escort_delay = _escort_delay_epochs(syndromic)
    if escort_delay > 0:
        state.escort_pending[aid] = epoch + escort_delay
    else:
        state.quarantined_ids.add(aid)


def _fred_maybe_enforce_defiant(
    epoch: int,
    aid: int,
    epochs_since: int,
    state: SimulationState,
    syndromic: Any,
) -> None:
    cls = getattr(syndromic, "_compliance_class", {}).get(aid)
    if (
        cls == "defiant"
        and epochs_since >= _defiant_escalation_epochs(syndromic)
    ):
        # DEFIANT-ESC-01: authority compels confinement after the
        # declared hold-out window — a permanently-free refuser is
        # untenable aboard a closed hull.
        _admit_enforced(epoch, aid, state, syndromic)


def step_fred_compliance(
    epoch: int,
    state: SimulationState,
    syndromic: Any,
    agents: list[dict[str, Any]] | None = None,
) -> None:
    """Re-check reluctant/defiant agents for delayed quarantine compliance."""
    agent_by_id = {
        agent_id(a): a for a in (agents or [])
    }
    for aid in tuple(state.quarantine_refusers):
        epochs_since = epoch - state.quarantine_order_epoch.get(aid, epoch)
        chronic_boost = state.chronic_behavioral_mods.get(
            aid, {},
        ).get("quarantine_compliance_boost", 0.0)
        agent = agent_by_id.get(aid, {})
        if syndromic.check_quarantine_compliance(
            aid, epochs_since,
            chronic_compliance_boost=chronic_boost,
            agent_class=agent.get("agent_class"),
            is_symptomatic=agent_requires_confinement(agent) if agent else False,
        ):
            _fred_admit_delayed_compliance(
                epoch, aid, epochs_since, state, syndromic,
            )
            continue
        _fred_maybe_enforce_defiant(
            epoch, aid, epochs_since, state, syndromic,
        )


# ── Mid-cruise pathogen introductions ────────────────────────────────────

def _run_port_call_initiation(
    plan: Any,
    engine: KorkinShipEngine,
    epoch: int,
    rng: np.random.Generator,
    pathogen_profiles: dict[str, dict[str, Any]],
    state: Any | None,
) -> frozenset[str]:
    """Run one port call's initiation channels; return the owned pathogen ids."""
    apply_explicit_seeds(plan, engine, epoch, rng, pathogen_profiles)
    reports = draw_port_call(plan, engine, epoch, pathogen_profiles)
    record_boarding_reports(engine, reports)
    if state is not None:
        # A pathogen boarding at a later port call can still declare a
        # crew reportable case; keep preboarding declarations separate from
        # onboard incident ever_reported_ids (ADV-062 / ADV-043).
        state.preboarding_declared_ids.update(
            preboarding_reportable_ids(engine),
        )
    return initiation_owned_pathogens(plan)


def _seed_scheduled_introduction(
    engine: KorkinShipEngine,
    pid: str,
    prof: dict[str, Any],
    epoch: int,
    rng: np.random.Generator,
) -> None:
    """Seed one profile's stated index case at its introduction_epoch."""
    n_init = prof.get("initial_infected", 1) or 0
    candidates = [
        a for a in engine.agents
        if not a.immune
        and not a.is_infected_with(pid)
        and a.infection_status != InfectionStatus.RECOVERED
        and a.current_location != LOCATION_ISOLATED
    ]
    if not candidates:
        return
    chosen = rng.choice(
        candidates,
        size=min(n_init, len(candidates)),
        replace=False,
    )
    # The profile field is days post infection; the record is epochs.
    epochs_infected = int(round(engine.clock.epochs_for_days(
        float(prof.get("initial_time_infected", 0)),
    )))
    for agent in chosen:
        agent.infect_with_pathogen(
            pid, 1e4, epoch,
            time_infected=epochs_infected, rng=rng, profile=prof,
        )


def step_mid_cruise_introductions(
    epoch: int,
    engine: KorkinShipEngine,
    pathogen_profiles: dict[str, dict[str, Any]],
    rng: np.random.Generator,
    state: Any | None = None,
) -> None:
    """Introduce new pathogens at their scheduled introduction_epoch.

    A pathogen initiation owns arrives by its own channel at this port call —
    a boarding draw over the embarking population, or a stated seed — and is
    skipped by the legacy stated-count introduction below. A null
    ``initial_infected`` states no fiat index case.
    """
    if not pathogen_profiles:
        return
    plan = getattr(engine, "initiation_plan", None)
    owned: frozenset[str] = frozenset()
    if plan is not None and not plan.legacy:
        owned = _run_port_call_initiation(
            plan, engine, epoch, rng, pathogen_profiles, state,
        )
    for pid, prof in pathogen_profiles.items():
        if pid in owned:
            continue
        intro_epoch = prof.get("introduction_epoch", 0)
        if intro_epoch == epoch and epoch > 0:
            _seed_scheduled_introduction(engine, pid, prof, epoch, rng)


def _shore_pathogen_id(
    epoch_state: Any,
    pathogen_profiles: dict[str, dict[str, Any]],
) -> str | None:
    requested = str(getattr(epoch_state, "shore_pathogen", "") or "")
    if requested:
        profile = pathogen_profiles.get(requested)
        if profile is None or profile.get("hazard_substance"):
            return None
        return requested
    candidates = [
        pid for pid, prof in pathogen_profiles.items()
        if not (prof or {}).get("hazard_substance")
    ]
    return min(candidates) if candidates else None


def _shore_draw_eligible(agent: Any, pid: str) -> bool:
    """Whether an agent can be drawn for a shore-excursion introduction."""
    if not getattr(agent, "ashore", False):
        return False
    if agent_is_departed(agent):
        # A departed passenger can still be marked ashore by the
        # port-call draw; it is not a shore-excursion draw target.
        return False
    return not (
        agent.immune
        or agent.is_infected_with(pid)
        or agent.infection_status == InfectionStatus.RECOVERED
    )


def step_shore_introductions(
    epoch: int,
    engine: KorkinShipEngine,
    pathogen_profiles: dict[str, dict[str, Any]],
    rng: np.random.Generator,
    epoch_state: Any | None,
) -> list[dict[str, Any]]:
    """Draw port introductions over the agents ashore this epoch.

    ``shore_infection_probability`` is a per-epoch-ashore hazard, not a
    per-port-call one, so a longer shore excursion carries proportionally more
    risk — the same person-hours denominator the sentinel estimator uses.

    Returns the ground-truth introduction records. Consumes no RNG and returns
    an empty list unless ``voyage.shore_exposure.enabled`` is set, so runs with
    the gate off stay bit-identical.
    """
    if epoch_state is None or not getattr(epoch_state, "shore_exposure_enabled", False):
        return []
    prob = float(getattr(epoch_state, "shore_infection_probability", 0.0) or 0.0)
    if prob <= 0.0:
        return []
    pid = _shore_pathogen_id(epoch_state, pathogen_profiles)
    if pid is None:
        return []
    prof = pathogen_profiles[pid]
    port = str(getattr(epoch_state, "port", "") or "")
    introduced: list[dict[str, Any]] = []
    for agent in engine.agents:
        if not _shore_draw_eligible(agent, pid):
            continue
        if rng.random() >= prob:
            continue
        agent.infect_with_pathogen(pid, 1e4, epoch, rng=rng, profile=prof)
        introduced.append({
            "epoch": epoch,
            "agent_id": int(agent.agent_id),
            "port": port,
            "pathogen": pid,
        })
    return introduced


# ── Infection progression ────────────────────────────────────────────────

def _airborne_emission_fraction(profile: dict[str, Any]) -> float:
    """Continuous airborne fraction for a pathogen profile.

    The share of the emission an arm already computes that stays in zone air,
    so it is dimensionless only where the arm's level is a measured release
    rate rather than a specimen titre. ``surface_deposition_fraction`` is the
    deprecated alias for the same key. It never fed a surface pool: the fomite
    reservoir is filled by the emesis and faecal-release paths in
    ``TransmissionCore`` instead. An ``emesis_conditioned`` arm receives its
    airborne emission per event from ``TransmissionCore`` rather than through
    continuous shedding.
    """
    if profile.get("airborne_emission_mode") == "emesis_conditioned":
        return 0.0
    for key in ("airborne_emission_fraction", "surface_deposition_fraction"):
        if key in profile:
            return float(profile[key] or 0.0)
    return UNSOURCED_AIRBORNE_EMISSION_FRACTION


def _credit_event_aerosol(
    masses: dict[str, float],
    confinement_core: TransmissionCore,
    drained: dict[str, float],
) -> None:
    """Credit drained event-aerosol mass to the active airborne pool."""
    for zone_name, mass in drained.items():
        parent = confinement_core.compartment_parent(zone_name)
        if parent not in masses:
            continue
        is_compartment = confinement_core._is_cabin_compartment(zone_name)
        target = zone_name if is_compartment else parent
        if is_compartment:
            masses.setdefault(target, 0.0)
        masses[target] += mass


def _deposit_agent_emission(
    agent: Any,
    pid: str,
    prof: dict[str, Any],
    masses: dict[str, float],
    dep_frac: float,
    confinement_core: TransmissionCore | None,
) -> None:
    """Deposit one agent's continuous shedding into the zone mass pool."""
    sv = agent.get_pathogen_shedding(pid, prof)
    if sv <= 0:
        return
    loc = agent.current_location
    if loc not in masses:
        return
    emission_factor = (
        confinement_core.confinement_emission_factor(agent)
        if confinement_core is not None
        else 1.0
    )
    target = (
        confinement_core.airborne_deposit_key(agent, loc)
        if confinement_core is not None
        else loc
    )
    masses.setdefault(target, 0.0)
    masses[target] += sv * dep_frac * emission_factor


def _accumulate_pathogen_zone_mass(
    engine: KorkinShipEngine,
    pid: str,
    prof: dict[str, Any],
    clock: SimClock,
    confinement_core: TransmissionCore | None,
) -> None:
    """Age one pathogen's zone pool, deposit this epoch's emission, drain.

    Mass conservation (ADV-017): when the short-range droplet route partitions
    a continuous profile's airborne emission into near-field plume + room
    far-field share, only the far-field share enters the room/HVAC transport
    reservoir so local near-field + transported far-field never exceed the
    profile's declared ``airborne_emission_fraction`` (<= 1.0).
    """
    dep_frac = _airborne_emission_fraction(prof)
    if (
        dep_frac > 0.0
        and confinement_core is not None
        and confinement_core._near_field_admits(prof)
    ):
        dep_frac *= confinement_core.droplet_field_split.far_field_share
    survival = clock.survival_from_half_life(
        float(
            prof.get(
                "airborne_half_life_hours", DEFAULT_AIRBORNE_HALF_LIFE_HOURS,
            ),
        ),
    )
    masses = engine.get_pathogen_zone_mass(pid)
    for zone_name in masses:
        masses[zone_name] *= survival
    standing_before_deposit = dict(masses)
    for agent in engine.agents:
        _deposit_agent_emission(
            agent, pid, prof, masses, dep_frac, confinement_core,
        )
    if confinement_core is not None:
        epoch_deposits = {
            zone_name: max(0.0, masses[zone_name] - standing_before_deposit.get(zone_name, 0.0))
            for zone_name in masses
            if masses[zone_name] > standing_before_deposit.get(zone_name, 0.0)
        }
        confinement_core.set_epoch_airborne_deposits(pid, epoch_deposits)
        # Sanitary HVAC is exhaust-only, so a head venue normally has
        # nothing downstream to transport to; the drains exist for
        # parity and for cabin-compartment venues, whose mass is credited
        # to the emitting stateroom pool.
        _credit_event_aerosol(masses, confinement_core, confinement_core.drain_emesis_aerosol(pid))
        _credit_event_aerosol(masses, confinement_core, confinement_core.drain_flush_aerosol(pid))
    engine.set_pathogen_zone_mass(pid, masses)


def _advance_blackwater_tank(
    engine: KorkinShipEngine,
    confinement_core: TransmissionCore | None,
    clock: SimClock,
) -> None:
    """Discharge the blackwater tank at the epoch boundary."""
    tank = (
        confinement_core.blackwater_tank
        if confinement_core is not None
        else None
    )
    if tank is None:
        return
    if tank.complement == 0:
        tank.complement = len(engine.agents)
    tank.advance_epoch(clock.hours_per_epoch, clock.day_fraction_per_epoch)


def step_infection_progression(
    engine: KorkinShipEngine,
    pathogen_profiles: dict[str, dict[str, Any]],
    strain_registry: StrainRegistry | None = None,
    epoch: int = 0,
    confinement_core: TransmissionCore | None = None,
) -> None:
    """Advance multi-pathogen infection, illness, recovery, and mass accumulation.

    ``strain_registry`` is the transmission core's registry when variant
    surveillance is on, read here (before the epoch's collection) so a clearing
    lineage can leave the host an immune record of its genotype.
    """
    if not pathogen_profiles:
        return

    for agent in engine.agents:
        advance_infections(
            agent,
            pathogen_profiles,
            engine.rng,
            strain_registry,
            epoch,
        )

        project_legacy_illness(agent)

        agent.update_microflora_disruption(pathogen_profiles)

    # Per-pathogen mass accumulation, aged before this epoch's deposit so the
    # reservoir the HVAC pathway reads holds current rather than cumulative
    # emission. External CONTAM transport only moves the aggregate array, so the
    # per-pathogen pools have to be aged here on either transport path.
    clock = getattr(engine, "clock", None)
    if not isinstance(clock, SimClock):
        clock = SimClock()
    for pid, prof in pathogen_profiles.items():
        _accumulate_pathogen_zone_mass(
            engine, pid, prof, clock, confinement_core,
        )

    # The blackwater tank discharges at the same epoch boundary as the
    # aerosol drains: this epoch's credited mass is in the tank, so the
    # assay (which runs in run_observation_sampling) reads the
    # post-discharge concentration.
    _advance_blackwater_tank(engine, confinement_core, clock)


# ── Chronic disease severity escalation ──────────────────────────────────

def apply_chronic_severity_escalation(
    agents: list[dict[str, Any]],
    engine: KorkinShipEngine,
    rng: np.random.Generator,
) -> None:
    """Escalate symptomatic chronic-disease agents to SEVERE presentation.

    For each symptomatic agent with chronic diseases, the severity
    multiplier determines the probability of escalation:
    ``P(severe) = clamp(severity_mult - 1.0, 0, 1)``.
    """
    for agent_dict in agents:
        pres = agent_dict.get(AGENT_SYMPTOM_PRESENTATION, "")
        if pres != PRESENTATION_SYMPTOMATIC:
            continue
        aid = agent_id(agent_dict)
        korkin_agent = None
        if aid < len(engine.agents):
            korkin_agent = engine.agents[aid]
        if korkin_agent is None or not korkin_agent.has_chronic_disease:
            continue
        max_sev = 1.0
        for pid in korkin_agent.active_pathogen_ids:
            sev = korkin_agent.get_chronic_severity_multiplier(pid)
            max_sev = max(max_sev, sev)
        escalation_prob = min(1.0, max(0.0, max_sev - 1.0))
        clock = getattr(engine, "clock", None)
        if not isinstance(clock, SimClock):
            clock = SimClock()
        escalation_prob = clock.probability_per_epoch(escalation_prob)
        if escalation_prob > 0 and rng.random() < escalation_prob:
            agent_dict[AGENT_SYMPTOM_PRESENTATION] = PRESENTATION_SEVERE


# ── Observation sampling ─────────────────────────────────────────────────

def _run_clinical_panel(
    obs: ObservationEngine,
    sick_call_agents: list[dict[str, Any]],
) -> tuple[
    dict[int, dict[str, Any]],
    dict[int, dict[str, Any]],
    dict[int, dict[str, Any]],
]:
    if not sick_call_agents:
        return {}, {}, {}
    from crusher_labs.clinical_correlation import run_correlated_clinical_panel

    return run_correlated_clinical_panel(
        obs, sick_call_agents, obs.clinical_correlation,
    )


def _submit_observation_queue(
    queue: Any,
    epoch: int,
    air_results: dict[str, dict[str, Any]],
    swab_results: dict[str, dict[str, Any]],
    ww_results: dict[str, dict[str, Any]],
    clin_rdt_results: dict[int, dict[str, Any]],
    clin_qpcr_results: dict[int, dict[str, Any]],
    clin_microbio_results: dict[int, dict[str, Any]],
) -> None:
    from crusher_labs.instrument_turnaround import (
        INSTRUMENT_AIR,
        INSTRUMENT_MICROBIO,
        INSTRUMENT_QPCR,
        INSTRUMENT_RDT,
        INSTRUMENT_SWAB,
        INSTRUMENT_WW,
    )

    queue.submit_dict(INSTRUMENT_AIR, air_results, epoch)
    queue.submit_dict(INSTRUMENT_SWAB, swab_results, epoch)
    queue.submit_dict(INSTRUMENT_WW, ww_results, epoch)
    queue.submit_dict(INSTRUMENT_RDT, clin_rdt_results, epoch)
    queue.submit_dict(INSTRUMENT_QPCR, clin_qpcr_results, epoch)
    queue.submit_dict(INSTRUMENT_MICROBIO, clin_microbio_results, epoch)


def clinical_genotype_mixtures(
    requests: list[LongReadVerificationRequest],
    engine: KorkinShipEngine | None,
    strain_registry: StrainRegistry | None,
    pathogen_profiles: dict[str, dict[str, Any]],
) -> dict[str, dict[str, dict[str, float]]]:
    """True genotype composition of each clinical specimen being sequenced.

    Empty without strain tracking, which is what keeps a run with no
    ``strain_evolution`` block pathogen-level: an assay cannot type lineages
    the biology never minted. Keyed by ``collection_key`` (the agent id) so the
    lab layer never has to know how a host stores its resident strains.
    """
    if engine is None or strain_registry is None or not pathogen_profiles:
        return {}
    clinical = (SPECIMEN_CLINICAL, SPECIMEN_CLINICAL_CULTURE)
    mixtures: dict[str, dict[str, dict[str, float]]] = {}
    for req in requests:
        if req.specimen_source not in clinical:
            continue
        key = str(req.collection_key)
        agent = _agent_by_id(engine, key)
        if agent is None:
            continue
        specimen = {
            str(pid): mixture
            for pid, profile in pathogen_profiles.items()
            if (
                mixture := specimen_genotype_mixture(
                    agent, str(pid), profile, strain_registry,
                )
            )
        }
        if specimen:
            mixtures[key] = specimen
    return mixtures


def _agent_by_id(engine: KorkinShipEngine, collection_key: str) -> Any | None:
    """Resolve a clinical collection key to the host it was drawn from.

    Keys come from the escalation layer as free-form strings, and an
    environmental or pooled specimen has no host at all, so a key that is not
    an agent id yields ``None`` rather than a wrong host's lineages.
    """
    if not collection_key.isdigit():
        return None
    agent_id = int(collection_key)
    for agent in engine.agents:
        if agent.agent_id == agent_id:
            return agent
    return None


@dataclass(frozen=True)
class ClinicalLabResults:
    """The per-epoch specimen results a long-read escalation request reads."""

    ww_results: dict[str, dict[str, Any]]
    swab_results: dict[str, dict[str, Any]]
    clin_rdt_results: dict[int, dict[str, Any]]
    clin_qpcr_results: dict[int, dict[str, Any]]
    clin_microbio_results: dict[int, dict[str, Any]]


def _run_long_read_escalation(
    obs: ObservationEngine,
    queue: Any,
    cfg: dict[str, Any],
    epoch: int,
    spaces: dict[str, dict[str, Any]],
    agents: list[dict[str, Any]],
    pathogen_profiles: dict[str, dict[str, Any]],
    labs: ClinicalLabResults,
    engine: KorkinShipEngine | None = None,
    strain_registry: StrainRegistry | None = None,
) -> tuple[dict[str, dict[str, Any]], int]:
    from crusher_labs.instrument_turnaround import INSTRUMENT_LONG_READ
    from crusher_labs.long_read_escalation import collect_long_read_escalation_requests

    long_read_results: dict[str, dict[str, Any]] = {}
    long_read_ordered_count = 0
    if obs.long_read is None:
        return long_read_results, long_read_ordered_count

    requests = collect_long_read_escalation_requests(
        cfg,
        ww_results=labs.ww_results,
        swab_results=labs.swab_results,
        clin_rdt_results=labs.clin_rdt_results,
        clin_qpcr_results=labs.clin_qpcr_results,
        clin_microbio_results=labs.clin_microbio_results,
    )
    if not requests:
        return long_read_results, long_read_ordered_count

    raw_lr = obs.long_read.run_requests(
        requests,
        epoch=epoch,
        spaces=spaces,
        agents=agents,
        pathogen_profiles=pathogen_profiles,
        genotype_mixtures_by_key=clinical_genotype_mixtures(
            requests, engine, strain_registry, pathogen_profiles,
        ),
    )
    for req_id, payload in raw_lr.items():
        queue.submit(INSTRUMENT_LONG_READ, req_id, payload, epoch)
        long_read_ordered_count += 1
    released = queue.release(epoch)
    long_read_results = released.get(INSTRUMENT_LONG_READ, {})
    return long_read_results, long_read_ordered_count


@dataclass(frozen=True)
class ZoneContext:
    """Zone geometry, microflora shifts, and traffic flags for one epoch."""

    zone_names: list[str]
    zone_volumes: dict[str, float]
    zone_microflora_shifts: dict[str, dict[str, float]]
    high_traffic: list[str]


def _turnaround_queue(obs: ObservationEngine) -> Any:
    """The engine's turnaround queue, or an empty-registry stand-in."""
    queue = obs.turnaround
    if queue is None:
        from crusher_labs.instrument_turnaround import (
            InstrumentTurnaroundQueue,
            InstrumentTurnaroundRegistry,
        )

        queue = InstrumentTurnaroundQueue(InstrumentTurnaroundRegistry({"instruments": {}}))
    return queue


def _split_zone_mass_pools(
    spaces: dict[str, dict[str, Any]],
    airborne_frac: float,
    surface_frac: float,
) -> tuple[dict[str, float], dict[str, float]]:
    """Split each zone's pathogen mass into airborne and surface pools."""
    zone_airborne: dict[str, float] = {}
    zone_surface: dict[str, float] = {}
    for zname, zdata in spaces.items():
        total_mass = zone_pathogen_mass(zdata)
        zone_airborne[zname] = total_mass * airborne_frac
        zone_surface[zname] = total_mass * surface_frac
    return zone_airborne, zone_surface


def _swab_surface_pool_density(
    obs: ObservationEngine,
    zones: ZoneContext,
    tx_core: TransmissionCore,
    pathogen_profiles: dict[str, dict[str, Any]],
    fred_compliance: float,
    swab_targets: list[str] | None,
) -> dict[str, Any]:
    """Swab the real deposited pool as a per-cm² density."""
    # zone_surface_mass pools every cabin compartment under its
    # corridor block, so a stateroom emesis deposit is swabbable;
    # the compartments' hardware is part of the block's touchable
    # field, so zone_high_touch_area_cm2 is still the denominator.
    surface_copies_by_pid = {
        pid: tx_core.all_zone_surface_masses(zones.zone_names, pid)
        for pid in pathogen_profiles
    }
    zone_surface_copies = {
        zname: sum(
            masses.get(zname, 0.0)
            for masses in surface_copies_by_pid.values()
        )
        for zname in zones.zone_names
    }
    zone_high_touch = {
        zname: tx_core.zone_high_touch_area_cm2(zname)
        for zname in zones.zone_names
    }
    # Declared mapping: a sanitary-class zone's touchable surface is
    # toilet-seat hardware; everything else is non-porous hard surface
    # (docs/norovirus/environmental_observation_v1.md §2).
    surface_classes = {
        zname: (
            "toilet_seat"
            if tx_core.zone_types.get(zname) == "Sanitary"
            else "nonporous_hard"
        )
        for zname in zones.zone_names
    }
    return obs.surface_swab.swab_surface_zones(
        zone_surface_copies,
        zone_high_touch,
        fred_compliance,
        target_zones=swab_targets,
        surface_classes=surface_classes,
        copies_by_pathogen=surface_copies_by_pid,
    )


def _run_surface_swab_sampling(
    obs: ObservationEngine,
    cfg: dict[str, Any],
    zones: ZoneContext,
    zone_surface: dict[str, float],
    trigger_status: str,
    tx_core: TransmissionCore | None,
    pathogen_profiles: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Swab by trigger status: ALERT/SUSPECTED → high-traffic zones;
    CONFIRMED/LOCKDOWN → all zones."""
    fred_compliance = cfg.get("fred_behavior", {}).get("quarantine_compliance", 0.85)
    swab_targets = None
    rank = STATUS_RANK.get(trigger_status, 0)
    if rank >= STATUS_RANK[STATUS_CONFIRMED]:
        swab_targets = zones.zone_names
    elif rank >= STATUS_RANK[STATUS_ALERT]:
        swab_targets = zones.high_traffic
    # observation.surface_swab_source: "surface_pool_density" (default,
    # the real deposited pool as a per-cm² density — the repaired
    # channel) or "airborne_fraction" (labelled pre-change baseline:
    # legacy synthetic 0.4 of the airborne pool).
    swab_source = cfg.get("observation", {}).get(
        "surface_swab_source", "surface_pool_density"
    )
    if swab_source == "surface_pool_density" and tx_core is not None:
        return _swab_surface_pool_density(
            obs, zones, tx_core, pathogen_profiles, fred_compliance, swab_targets,
        )
    return obs.surface_swab.swab_zones(
        zone_surface, fred_compliance, target_zones=swab_targets,
    )


def _run_wastewater_sequencing(
    obs: ObservationEngine,
    cfg: dict[str, Any],
    zones: ZoneContext,
    zone_surface: dict[str, float],
    engine: KorkinShipEngine,
    pathogen_profiles: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Pool graywater mass into the wastewater instrument's zones."""
    mf_cfg = cfg.get("microflora", {})
    graywater_frac = mf_cfg.get(
        # deprecated alias: ``greywater_fraction`` (British spelling)
        "graywater_fraction",
        mf_cfg.get("greywater_fraction", DEFAULT_GRAYWATER_FRACTION),
    )
    ww_microflora: dict[str, dict[str, float]] = {}
    for zname, mf_data in zones.zone_microflora_shifts.items():
        ww_microflora[zname] = mf_data
    ww_per_pathogen = (
        {pid: engine.get_pathogen_zone_mass(pid) for pid in pathogen_profiles}
        if pathogen_profiles else None
    )
    from orchestrator_init import resolve_graywater_zones

    ww_target_zones = resolve_graywater_zones(cfg, zones.zone_names)
    ww_pathogen_mass = build_wastewater_pathogen_mass(
        zones.zone_names, zone_surface, graywater_frac, ww_target_zones,
    )
    ww_per_pathogen = build_wastewater_pathogen_mass_by_id(
        zones.zone_names, ww_per_pathogen, graywater_frac, ww_target_zones,
    )
    return obs.wastewater_seq.sample_all_zones(
        ww_pathogen_mass, ww_microflora,
        pathogen_mass_by_id=ww_per_pathogen,
        wastewater_zones=ww_target_zones,
    )


def _run_holding_tank_assay(
    obs: ObservationEngine,
    cfg: dict[str, Any],
    tx_core: TransmissionCore | None,
) -> dict[str, Any] | None:
    """The holding-tank assay is a different instrument on a different
    stream (the blackwater tank, post-discharge); it is not submitted to
    the turnaround queue in v1 — it has no declared TAT entry."""
    if not (
        cfg.get("observation", {}).get(
            "wastewater_assay_mode", "holding_tank"
        )
        == "holding_tank"
        and obs.wastewater_assay is not None
        and tx_core is not None
        and tx_core.blackwater_tank is not None
    ):
        return None
    tank = tx_core.blackwater_tank
    return obs.wastewater_assay.assay(
        tank.volume_l, dict(tank.copies_by_pathogen),
    )


def _run_chemical_sensors(
    obs: ObservationEngine,
    engine: KorkinShipEngine,
    tx_core: TransmissionCore | None,
    zones: ZoneContext,
) -> dict[str, dict[str, Any]]:
    """Read declared chemical sensors against the substance pools (spec §8b).

    Air reads summed substance mass across the environmental reservoir,
    aerosol pools and the shared zone mass; surface reads the surface
    pool's mass per cm² of high-touch area. Read-only — sampling moves
    no mass.
    """
    sensors = getattr(obs, "chemical_sensors", None) or {}
    if not sensors or tx_core is None:
        return {}
    from engines.environmental_hazards import (
        hazard_air_zone_masses,
        hazard_surface_densities,
    )

    out: dict[str, dict[str, Any]] = {}
    for pid, modality in sensors.items():
        entry: dict[str, Any] = {}
        air = modality.get("air")
        if air is not None:
            entry["air"] = air.sample_all_zones(
                hazard_air_zone_masses(
                    tx_core, engine, pid, zones.zone_names,
                ),
                zones.zone_volumes,
            )
        surface = modality.get("surface")
        if surface is not None:
            entry["surface"] = surface.sample_all_zones(
                hazard_surface_densities(tx_core, pid, zones.zone_names),
            )
        if entry:
            out[pid] = entry
    return out


def _log_observation_epoch(
    obs: ObservationEngine,
    epoch: int,
    results: ObservationResults,
    agents: list[dict[str, Any]],
) -> None:
    """Write one epoch's instrument results to the lab notebook."""
    if not obs.lab_notebook_enabled:
        return
    if results.chemical:
        obs.notebook.log_chemical_sensor(epoch, results.chemical)
    obs.notebook.log_air_sniffer(epoch, results.air)
    obs.notebook.log_surface_swab(epoch, results.swab)
    obs.notebook.log_wastewater_seq(epoch, results.ww)
    obs.notebook.log_clinical_rdt(epoch, results.clin_rdt)
    obs.notebook.log_clinical_qpcr(epoch, results.clin_qpcr)
    obs.notebook.log_clinical_microbiology(epoch, results.clin_microbio)
    obs.notebook.log_agent_summary(epoch, agents)
    if results.long_read:
        obs.notebook.log_long_read_verification(epoch, results.long_read)


def run_observation_sampling(
    epoch: int,
    obs: ObservationEngine,
    agents: list[dict[str, Any]],
    spaces: dict[str, dict[str, Any]],
    zones: ZoneContext,
    trigger_status: str,
    syn_result: dict[str, Any],
    engine: KorkinShipEngine,
    pathogen_profiles: dict[str, dict[str, Any]],
    cfg: dict[str, Any],
    strain_registry: StrainRegistry | None = None,
    tx_core: TransmissionCore | None = None,
) -> ObservationResults:
    """Run all six observation instruments for a single epoch.

    Delivered results respect instrument turnaround; stoplights use delivered only.
    """
    if not cfg.get("observation", {}).get("enabled", True):
        return ObservationResults()

    from crusher_labs.instrument_turnaround import (
        merge_released_into_observation,
    )

    queue = _turnaround_queue(obs)

    mf_cfg = cfg.get("microflora", {})
    zone_airborne, zone_surface = _split_zone_mass_pools(
        spaces,
        mf_cfg.get("airborne_fraction", DEFAULT_AIRBORNE_FRACTION),
        mf_cfg.get("surface_fraction", DEFAULT_SURFACE_FRACTION),
    )

    air_results = obs.air_sniffer.sample_all_zones(
        zone_airborne, zones.zone_volumes,
    )

    swab_results = _run_surface_swab_sampling(
        obs, cfg, zones, zone_surface, trigger_status, tx_core,
        pathogen_profiles,
    )
    ww_results = _run_wastewater_sequencing(
        obs, cfg, zones, zone_surface, engine, pathogen_profiles,
    )
    wastewater_ht_result = _run_holding_tank_assay(obs, cfg, tx_core)
    chemical_results = _run_chemical_sensors(obs, engine, tx_core, zones)

    sick_call_agents = [
        a for a in agents
        if agent_id(a) in syn_result.get("sick_call_agents", [])
    ]
    clin_rdt_results, clin_qpcr_results, clin_microbio_results = (
        _run_clinical_panel(obs, sick_call_agents)
    )
    screened_ids = set(syn_result.get("crew_screening_ids") or ())
    if screened_ids:
        for aid, rdt_res in clin_rdt_results.items():
            if isinstance(rdt_res, dict):
                rdt_res["crew_screening"] = aid in screened_ids

    if queue is not None:
        _submit_observation_queue(
            queue, epoch, air_results, swab_results, ww_results,
            clin_rdt_results, clin_qpcr_results, clin_microbio_results,
        )

    released = queue.release(epoch) if queue is not None else {}
    (
        air_results,
        swab_results,
        ww_results,
        clin_rdt_results,
        clin_qpcr_results,
        clin_microbio_results,
        long_read_results,
    ) = merge_released_into_observation(released)

    long_read_ordered_count = 0
    if queue is not None:
        long_read_results, long_read_ordered_count = _run_long_read_escalation(
            obs, queue, cfg, epoch, spaces, agents, pathogen_profiles,
            ClinicalLabResults(
                ww_results=ww_results,
                swab_results=swab_results,
                clin_rdt_results=clin_rdt_results,
                clin_qpcr_results=clin_qpcr_results,
                clin_microbio_results=clin_microbio_results,
            ),
            engine=engine,
            strain_registry=strain_registry,
        )

    results = ObservationResults(
        air=air_results,
        swab=swab_results,
        ww=ww_results,
        clin_rdt=clin_rdt_results,
        clin_qpcr=clin_qpcr_results,
        clin_microbio=clin_microbio_results,
        long_read=long_read_results,
        long_read_ordered_count=long_read_ordered_count,
        wastewater_ht=wastewater_ht_result,
        chemical=chemical_results,
    )
    _log_observation_epoch(obs, epoch, results, agents)
    return results


# ── Quarantine confinement ───────────────────────────────────────────────

def _confinement_orders(
    merged_mods: dict[str, Any],
    active_mods: list[dict[str, Any]] | None,
) -> list[tuple[str | None, dict[str, Any]]]:
    """The (protocol_id, modifiers) pairs an epoch's confinement comes from.

    With per-protocol ``active_mods`` each order carries its own
    ``exempt_classes``; without them (legacy callers) the merged modifiers
    stand in as one anonymous order, preserving the union behaviour.
    """
    if active_mods is not None:
        return [
            (e.get("protocol_id"), e["modifiers"]) for e in active_mods
        ]
    return [(None, merged_mods)]


def _exempt_fraction_draw(
    agents: list[dict[str, Any]],
    fractions: dict[str, Any],
    order_key: str,
    run_seed: int | None,
    *,
    essential_zones: frozenset[str] | None = None,
    denominator_mode: str = "eligible",
) -> dict[str, list[int]]:
    """The sticky exempt-subset draw of an ``exempt_fraction`` order (CW-02 / ADV-069 / ADV-084).

    Exact-count without replacement drawn on a dedicated stream seeded
    ``[run_seed, digest(order_key)]`` from essential-zone-eligible crew:
    - ``denominator_mode="eligible"`` (archived DP-UNION-01/02/03 default):
      ``k = int(f * len(eligible) + 0.5)``.
    - ``denominator_mode="class_roster"`` (Cycle 5 ADV-084 ``SOP-017-DEDDEPT``):
      ``target_k = int(f * len(class_members) + 0.5)``, capped by ``len(eligible)``
      so ``exempt_work_zones × exempt_fraction`` never double-thins the roster while
      still guaranteeing zero crew remain active on closed/non-essential zones.
    """
    digest = sum(
        (i + 1) * ord(ch) for i, ch in enumerate(f"exempt_fraction:{order_key}")
    )
    rng = np.random.default_rng([int(run_seed or 0), digest])
    drawn: dict[str, list[int]] = {}
    use_class_roster = str(denominator_mode).strip().lower() == "class_roster"
    for cls in sorted(fractions):
        class_members = [a for a in agents if a.get(AGENT_CLASS, "") == cls]
        eligible = sorted(
            agent_id(a)
            for a in class_members
            if essential_zones is None or a.get(AGENT_WORK_ZONE) in essential_zones
        )
        denom = len(class_members) if use_class_roster else len(eligible)
        target_k = int(float(fractions[cls]) * denom + 0.5)
        k = min(len(eligible), target_k)
        picked = rng.choice(eligible, size=k, replace=False) if k else []
        drawn[cls] = sorted(int(a) for a in picked)
    return drawn


def _resolved_order_work_zones(
    agents: list[dict[str, Any]],
    mods: dict[str, Any],
    zone_types: dict[str, str] | None,
    zones: list[dict[str, Any]] | None = None,
) -> frozenset[str] | None:
    """Resolve literal and semantic work-zone exemptions for one order (ADV-018)."""
    raw_zones = mods.get("exempt_work_zones") or ()
    raw_types = mods.get("exempt_work_zone_types") or ()
    raw_funcs = mods.get("exempt_work_zone_functions") or ()
    if not raw_zones and not raw_types and not raw_funcs:
        return None
    has_semantic = bool(raw_types or raw_funcs) or any(
        str(z).lower().startswith(("type:", "function:", "role:", "tag:"))
        for z in raw_zones
    )
    if not has_semantic:
        return frozenset(str(z) for z in raw_zones)
    from crusher_labs.protocol_engine import resolve_exempt_work_zones

    inferred_zones = {
        str(a.get(AGENT_WORK_ZONE))
        for a in agents
        if a.get(AGENT_WORK_ZONE)
    }
    merged_types = dict.fromkeys(inferred_zones, "")
    if zone_types:
        merged_types.update(zone_types)
    resolved, _unmatched = resolve_exempt_work_zones(
        raw_zones,
        zones=zones,
        zone_types=merged_types,
        extra_zone_types=raw_types,
        extra_zone_functions=raw_funcs,
    )
    return resolved


def _order_exempt_ids(
    agents: list[dict[str, Any]],
    mods: dict[str, Any],
    state: SimulationState,
    order_key: str,
    run_seed: int | None,
    zone_types: dict[str, str] | None = None,
    zones: list[dict[str, Any]] | None = None,
) -> set[int] | None:
    """Resolved exempt-id set for one confinement order (CW-02 / ADV-018).

    Returns ``None`` when the order declares neither work-zone selectors
    (``exempt_work_zones``, ``exempt_work_zone_types``,
    ``exempt_work_zone_functions``) nor ``exempt_fraction`` — the caller then
    applies the legacy class-membership gate.
    """
    essential = _resolved_order_work_zones(agents, mods, zone_types, zones=zones)
    fractions = mods.get("exempt_fraction") or {}
    if essential is None and not fractions:
        return None
    exempt_classes = set(mods.get("exempt_classes", []))
    classes = {agent_id(a): a.get(AGENT_CLASS, "") for a in agents}
    ids = {aid for aid, cls in classes.items() if cls in exempt_classes}
    if essential is not None:
        work_zones = {agent_id(a): a.get(AGENT_WORK_ZONE) for a in agents}
        ids = {aid for aid in ids if work_zones.get(aid) in essential}
    if fractions:
        drawn = state.exempt_fraction_draws.get(order_key)
        if drawn is None:
            drawn = _exempt_fraction_draw(
                agents, fractions, order_key, run_seed,
                essential_zones=essential,
                denominator_mode=str(mods.get("exempt_fraction_denominator") or "eligible"),
            )
            state.exempt_fraction_draws[order_key] = drawn
        drawn_ids = {aid for picked in drawn.values() for aid in picked}
        ids = {
            aid
            for aid in ids
            if classes.get(aid, "") not in fractions or aid in drawn_ids
        }
    return ids


def resolve_confinement_exempt_ids(
    agents: list[dict[str, Any]],
    merged_mods: dict[str, Any],
    state: SimulationState,
    active_mods: list[dict[str, Any]] | None = None,
    run_seed: int | None = None,
    zone_types: dict[str, str] | None = None,
    zones: list[dict[str, Any]] | None = None,
) -> frozenset[int] | None:
    """Resolve the exact agent IDs exempt from active whole-body confinement (ADV-084).

    Mirrors ``step_quarantine_confinement``'s per-order intersection semantics so
    downstream subsystems such as ``apply_crew_berthing`` partition working vs.
    confined crew on the exact same realized exempt set (including sticky
    ``exempt_fraction`` draws). Returns ``None`` when no whole-body confinement
    order is active.
    """
    orders = _confinement_orders(merged_mods, active_mods)
    whole_body = [
        (pid, mods) for pid, mods in orders
        if mods.get("confine_all_to_quarters", False)
    ]
    if not whole_body:
        return None
    per_order: list[set[int]] = []
    for pid, mods in whole_body:
        resolved = _order_exempt_ids(
            agents, mods, state, pid or "<order>", run_seed,
            zone_types=zone_types,
            zones=zones,
        )
        if resolved is None:
            exempt_classes = set(mods.get("exempt_classes", []))
            resolved = {
                agent_id(a)
                for a in agents
                if a.get(AGENT_CLASS, "") in exempt_classes
            }
        per_order.append(resolved)
    return frozenset(set.intersection(*per_order))


def step_quarantine_confinement(
    epoch: int,
    agents: list[dict[str, Any]],
    merged_mods: dict[str, Any],
    trigger_status: str,
    state: SimulationState,
    syndromic: Any,
    active_mods: list[dict[str, Any]] | None = None,
    run_seed: int | None = None,
    zone_types: dict[str, str] | None = None,
    zones: list[dict[str, Any]] | None = None,
) -> None:
    """Apply quarantine confinement from escalation level and/or SOP orders.

    Exemptions never cross protocol boundaries: an agent is confined when
    ANY active order confines it under THAT order's own ``exempt_classes``.
    The escalation-status path has no owning protocol and keeps the merged
    exemption set.

    Escalation-level scope (outbreak response architecture):
    - ALERT: symptomatic individuals
    - SUSPECTED: symptomatic + clinically confirmed cases
    - CONFIRMED: symptomatic + confirmed + cabin-mate contacts
    - LOCKDOWN: all non-exempt agents
    """
    # Escorted arrivals land at this stage regardless of which orders are
    # active now: an escort already dispatched completes on schedule.
    step_escort_admissions(epoch, state)

    orders = _confinement_orders(merged_mods, active_mods)
    merged_exempt: set[str] = set(merged_mods.get("exempt_classes", []))

    # Whole-body orders supersede symptomatic confinement; enforced orders
    # run first so an agent covered by both is admitted under enforcement.
    whole_body = [
        (pid, mods) for pid, mods in orders
        if mods.get("confine_all_to_quarters", False)
    ]
    if whole_body:
        whole_body.sort(
            key=lambda item: not item[1].get("confinement_enforced", False),
        )
        for pid, mods in whole_body:
            confine_all_agents(
                epoch, agents, state, syndromic,
                set(mods.get("exempt_classes", [])),
                enforced=bool(mods.get("confinement_enforced", False)),
                exempt_ids=_order_exempt_ids(
                    agents, mods, state, pid or "<order>", run_seed,
                    zone_types=zone_types,
                    zones=zones,
                ),
            )
        return

    if trigger_status == STATUS_LOCKDOWN:
        confine_all_agents(
            epoch, agents, state, syndromic, merged_exempt,
            enforced=False,
            exempt_ids=_order_exempt_ids(
                agents, merged_mods, state, "<merged>", run_seed,
                zone_types=zone_types,
                zones=zones,
            ),
        )
        return

    # Symptomatic confinement: once per symptomatic order with that order's
    # exemptions, plus once for the status-driven path (ALERT+), which has
    # no owning protocol and keeps the merged set.
    status_driven = STATUS_RANK.get(trigger_status, 0) >= STATUS_RANK[STATUS_ALERT]
    symptomatic_orders = [
        (pid, mods) for pid, mods in orders
        if mods.get("confine_symptomatic_to_quarters", False)
    ]
    if not symptomatic_orders and not status_driven:
        return
    include_confirmed = STATUS_RANK.get(trigger_status, 0) >= STATUS_RANK[
        STATUS_SUSPECTED
    ]
    include_contacts = trigger_status == STATUS_CONFIRMED
    for pid, mods in symptomatic_orders:
        confine_agents(
            epoch, agents, state, syndromic,
            include_shedding=False,
            exempt_classes=set(mods.get("exempt_classes", [])),
            confirmed_ids=(
                state.cumulative_confirmed_case_ids if include_confirmed else None
            ),
            include_cabin_contacts=include_contacts,
            exempt_ids=_order_exempt_ids(
                agents, mods, state, pid or "<order>", run_seed,
                zone_types=zone_types,
                zones=zones,
            ),
        )
    if status_driven:
        confine_agents(
            epoch, agents, state, syndromic,
            include_shedding=False,
            exempt_classes=merged_exempt,
            confirmed_ids=(
                state.cumulative_confirmed_case_ids if include_confirmed else None
            ),
            include_cabin_contacts=include_contacts,
            exempt_ids=_order_exempt_ids(
                agents, merged_mods, state, "<merged>", run_seed,
                zone_types=zone_types,
                zones=zones,
            ),
        )


def _cabin_contact_ids(
    agents: list[dict[str, Any]],
    confirmed: set[int],
) -> set[int]:
    """Cabin-mate ids of confirmed or symptomatic agents."""
    contact_ids: set[int] = set()
    for agent in agents:
        aid = agent_id(agent)
        if aid in confirmed or agent_requires_confinement(agent):
            mates = agent.get(AGENT_CABIN_MATE_IDS) or ()
            contact_ids.update(int(m) for m in mates)
    return contact_ids


def _admit_flagged_to_quarantine(
    epoch: int,
    agent: dict[str, Any],
    state: SimulationState,
    syndromic: Any,
    include_shedding: bool,
    confirmed: set[int],
    contact_ids: set[int],
) -> None:
    """Admit one non-exempt agent when any confinement flag applies."""
    aid = agent_id(agent)
    is_symptomatic = agent_requires_confinement(agent)
    # detection_channel names what released the symptomatic flag on the
    # log entry: "onset" for the model-truth channel, "sign" once the
    # declared presenting sign has been observed and the clinic wait has
    # elapsed, absent when a non-symptomatic flag (confirmed case,
    # cabin contact, shedding) carried the order.
    detection_channel = "onset" if is_symptomatic else None
    if is_symptomatic and aid in state.sign_gated_ids:
        due = state.sign_order_due_epoch.get(aid)
        if due is None or epoch < due:
            # Sign not yet observed (or the clinic wait still running):
            # the symptomatic flag is not yet observable on this host.
            is_symptomatic = False
            detection_channel = None
        else:
            detection_channel = "sign"
    is_shedding = include_shedding and agent.get(AGENT_SHEDDING_RATE, 0.0) > 0.0
    is_confirmed = aid in confirmed
    is_contact = aid in contact_ids
    if not (is_symptomatic or is_shedding or is_confirmed or is_contact):
        return
    try_admit_to_quarantine(
        epoch, aid, state, syndromic,
        action_ok="immediate_compliance",
        action_refuse="refused_quarantine",
        agent_class=agent.get(AGENT_CLASS),
        is_symptomatic=is_symptomatic,
        detection_channel=detection_channel,
    )


def confine_agents(
    epoch: int,
    agents: list[dict[str, Any]],
    state: SimulationState,
    syndromic: Any,
    include_shedding: bool,
    exempt_classes: set[str] | None = None,
    confirmed_ids: set[int] | None = None,
    include_cabin_contacts: bool = False,
    exempt_ids: set[int] | None = None,
) -> None:
    """Confine symptomatic (and optionally confirmed/contact) agents to quarters.

    Agents whose ``agent_class`` is in *exempt_classes* are skipped. When an
    order supplies *exempt_ids* (the CW-02 zone/fraction gates) resolved
    membership replaces the class check entirely.
    """
    _exempt = exempt_classes or set()
    _confirmed = confirmed_ids or set()
    contact_ids = (
        _cabin_contact_ids(agents, _confirmed) if include_cabin_contacts else set()
    )

    for agent in agents:
        if exempt_ids is not None:
            if agent_id(agent) in exempt_ids:
                continue
        elif agent.get(AGENT_CLASS, "") in _exempt:
            continue
        _admit_flagged_to_quarantine(
            epoch, agent, state, syndromic,
            include_shedding, _confirmed, contact_ids,
        )


def _admit_enforced(
    epoch: int,
    aid: int,
    state: SimulationState,
    syndromic: Any,
) -> bool:
    """Admit one agent under an authority-enforced confinement order."""
    if aid in _all_confined(state):
        return False
    cls = getattr(syndromic, "_compliance_class", {}).get(aid)
    if cls is not None:
        state.compliance_class_by_agent[aid] = cls
    state.quarantine_refusers.discard(aid)
    state.quarantine_order_epoch.pop(aid, None)
    state.escort_pending.pop(aid, None)
    state.quarantined_ids.add(aid)
    state.compliance_log.append({
        "epoch": epoch, "agent_id": aid,
        "action": "enforced_confinement",
        "compliance_class": cls,
    })
    return True


def confine_all_agents(
    epoch: int,
    agents: list[dict[str, Any]],
    state: SimulationState,
    syndromic: Any,
    exempt_classes: set[str] | None = None,
    *,
    enforced: bool = False,
    exempt_ids: set[int] | None = None,
) -> None:
    """Confine ALL non-exempt agents to quarters.

    Agents whose ``agent_class`` is in *exempt_classes* are skipped. When an
    order supplies *exempt_ids* (the CW-02 zone/fraction gates) resolved
    membership replaces the class check entirely. Enforced orders bypass
    the voluntary FRED compliance draw.
    """
    _exempt = exempt_classes or set()
    for agent in agents:
        aid = agent_id(agent)
        if exempt_ids is not None:
            if aid in exempt_ids:
                continue
        elif agent.get(AGENT_CLASS, "") in _exempt:
            continue
        if enforced:
            _admit_enforced(epoch, aid, state, syndromic)
            continue
        try_admit_to_quarantine(
            epoch, aid, state, syndromic,
            action_ok="general_confinement",
            action_refuse="refused_general_confinement",
            agent_class=agent.get(AGENT_CLASS),
            is_symptomatic=agent_requires_confinement(agent),
        )


def step_crew_duty_exclusion(
    epoch: int,
    agents: list[dict[str, Any]],
    state: SimulationState,
    clock: SimClock,
    tracker: CrewDutyExclusionTracker | None,
) -> None:
    """VSP's standing duty exclusion for crew meeting the AGE case definition.

    Unlike ``step_quarantine_confinement`` this is not gated on escalation
    status: the regulation applies from the first identified case, which is
    the whole of its difference from SOP-008. It removes a crew member the
    ship has already identified (``ever_reported_ids``) and holds them off
    duty until symptom-free for the manual's duration — 48 h for food
    employees, 24 h otherwise — then returns them to work.

    Passengers are never touched here: the manual only advises isolation of
    them, and folding them in would be an unsourced widening of the rule.
    """
    if tracker is None or not tracker.enabled:
        return

    # The AGE case definition is clinical, so presentation decides it here;
    # ``agent_requires_confinement`` would also catch a quarantine refuser,
    # who is not a case.
    still_symptomatic = {
        agent_id(agent)
        for agent in agents
        if agent_has_symptomatic_presentation(agent)
    }
    tracker.note_symptoms(epoch, still_symptomatic & tracker.excluded_ids)

    for agent in agents:
        aid = agent_id(agent)
        if aid not in tracker.crew_ids or aid in tracker.excluded_ids:
            continue
        identified = (
            aid in state.ever_reported_ids
            or aid in state.preboarding_declared_ids
        )
        if aid not in still_symptomatic or not identified:
            continue
        _admit_to_duty_exclusion(epoch, aid, state, tracker)

    _release_cleared_crew(epoch, state, clock, tracker)


def _admit_to_duty_exclusion(
    epoch: int,
    aid: int,
    state: SimulationState,
    tracker: CrewDutyExclusionTracker,
) -> None:
    """Take one identified crew case off duty, subject to the compliance arm."""
    if not tracker.complies(aid):
        state.compliance_log.append({
            "epoch": epoch, "agent_id": aid, "action": ACTION_REFUSED,
            "compliance_class": None,
        })
        return
    tracker.excluded_ids.add(aid)
    tracker.note_symptoms(epoch, (aid,))
    state.quarantined_ids.add(aid)
    state.quarantine_refusers.discard(aid)
    state.escort_pending.pop(aid, None)
    state.compliance_log.append({
        "epoch": epoch, "agent_id": aid, "action": ACTION_EXCLUDED,
        "compliance_class": None,
        "food_employee": aid in tracker.food_employee_ids,
    })


def _release_cleared_crew(
    epoch: int,
    state: SimulationState,
    clock: SimClock,
    tracker: CrewDutyExclusionTracker,
) -> None:
    """Return crew to work once the symptom-free clock has run out.

    A crew member the outbreak response is *independently* holding — under a
    lockdown or a counter threshold — stays confined: this rule releases its
    own exclusion, not somebody else's confinement.
    """
    for aid in sorted(tracker.due_for_release(epoch, clock)):
        tracker.excluded_ids.discard(aid)
        tracker.last_symptom_epoch.pop(aid, None)
        if STATUS_RANK.get(state.trigger_status, 0) >= STATUS_RANK[STATUS_ALERT]:
            continue
        state.quarantined_ids.discard(aid)
        state.compliance_log.append({
            "epoch": epoch, "agent_id": aid, "action": ACTION_RELEASED,
            "compliance_class": None,
        })


def step_ppe_fatigue(
    epoch: int,
    agents: list[Any],
    state: SimulationState,
    clock: SimClock,
    tracker: Any | None,
) -> None:
    """PPE wear-fatigue epoch step (ship_function_capacity_spec §7).

    Accrues per-type wear-hours and the declared-source ``fatigue_score`` on
    covered hosts, draws sticky refusal above the declared threshold — a
    refuser's host-level NPI reductions drop out for the rest of the voyage —
    and draws the type-keyed endogenous conditions, whose symptomatic onsets
    land in the exported presentation axis so sick-call, duty exclusion and
    the VSP counters see them with no new machinery.

    With the channel disabled or the registry absent the tracker is inactive
    and this returns before touching a host or consuming a draw.
    """
    if tracker is None or not tracker.active:
        return
    refused, _onsets = tracker.step_epoch(
        epoch, agents, clock.hours_per_epoch,
    )
    for aid in refused:
        state.compliance_log.append({
            "epoch": epoch, "agent_id": aid,
            "action": "refused_ppe_fatigue",
            "compliance_class": None,
        })


_DINING_SERVICE_NAME_TOKENS: dict[str, tuple[str, ...]] = {
    "galley": ("galley",),
    "crew_mess": ("mess",),
    "buffet": ("buffet",),
    "main_dining": ("dining", "mdr"),
    "specialty_dining": ("specialty", "steakhouse", "bistro"),
    "cafe": ("cafe", "coffee", "promenade"),
}


def _zone_matches_service_types(
    zone: dict[str, Any],
    service_types: set[str],
    *,
    has_annotations: bool,
) -> bool:
    z_dst = str(zone.get("dining_service_type") or "").strip().lower()
    if z_dst:
        return z_dst in service_types
    if has_annotations or str(zone.get("type") or "") != "Dining":
        return False
    low = str(zone.get("name") or zone.get("id") or "").lower()
    return any(
        tok in low
        for st in service_types
        for tok in _DINING_SERVICE_NAME_TOKENS.get(st, ())
    )


def resolve_close_zones(
    zones: list[dict[str, Any]],
    *,
    close_zones: list[str] | None = None,
    close_zone_service_types: list[str] | None = None,
) -> list[str]:
    """Resolve explicit and semantic zone closures against the active ship zones.

    Explicit ``close_zones`` fail closed with :class:`ValueError` if any named
    zone is absent from *zones* (eliminating silent no-op closures).
    ``close_zone_service_types`` matches zones by ``dining_service_type``, with
    a deterministic Dining-zone name-token fallback for unannotated hulls.
    """
    zone_names = {str(z.get("name") or z.get("id") or "") for z in zones}
    explicit = [str(z) for z in (close_zones or [])]
    unknown = sorted(set(explicit) - zone_names)
    if unknown:
        raise ValueError(
            f"Protocol close_zones references unknown zone(s) {unknown} not present "
            f"in active hull ({len(zone_names)} zones)"
        )

    resolved: set[str] = set(explicit)
    service_types = {str(st).strip().lower() for st in (close_zone_service_types or []) if st}
    if not service_types:
        return sorted(resolved)

    has_annotations = any(bool(z.get("dining_service_type")) for z in zones)
    for z in zones:
        if _zone_matches_service_types(z, service_types, has_annotations=has_annotations):
            resolved.add(str(z.get("name") or z.get("id") or ""))

    return sorted(resolved)


def apply_zone_closures(
    engine: KorkinShipEngine,
    closed_zones: list[str],
    *,
    close_zone_service_types: list[str] | None = None,
) -> list[str]:
    """SOP-007/SOP-009: resolve closed zones and relocate agents to home zones."""
    resolved = resolve_close_zones(
        getattr(engine, "zones", []) or [],
        close_zones=closed_zones,
        close_zone_service_types=close_zone_service_types,
    )
    closed_set = set(resolved)
    for agent in engine.agents:
        if agent.current_location in closed_set:
            agent.current_location = agent.home_zone
    return resolved


# ── Cost accounting ──────────────────────────────────────────────────────

def step_cost_accounting(
    epoch: int,
    proto_ctx: ProtocolContext,
    air_results: dict,
    swab_results: dict,
    ww_results: dict,
    clin_rdt_results: dict,
    _clin_qpcr_results: dict,
    _clin_microbio_results: dict,
) -> None:
    """Debit baseline surveillance and per-test costs for one epoch."""
    ledger = proto_ctx.cost_ledger
    resource_costs_cfg = proto_ctx.resource_costs_cfg

    baseline_key = (
        "baseline_surveillance_costs_per_day"
        if "baseline_surveillance_costs_per_day" in resource_costs_cfg
        else "baseline_surveillance_costs_per_epoch"
    )
    baseline_costs = dict(resource_costs_cfg.get(baseline_key, {}))
    if baseline_key in resource_costs_cfg:
        baseline_costs["financial_usd"] = proto_ctx.clock.amount_per_epoch(
            baseline_costs.get("financial_usd", 0.0),
        )
        baseline_costs["labor_person_hours"] = proto_ctx.clock.amount_per_epoch(
            baseline_costs.get("labor_person_hours", 0.0),
        )
        baseline_costs["materials"] = {
            item: proto_ctx.clock.amount_per_epoch(amount)
            for item, amount in baseline_costs.get("materials", {}).items()
        }
    ledger.debit_baseline_surveillance(epoch, baseline_costs)

    per_test = resource_costs_cfg.get("per_test_costs", {})
    ledger.debit_per_test(epoch, "air_sniffer_sample", len(air_results), per_test)
    # Observation engine surface swabs are PCR-style (Ct/LOD), not culture.
    ledger.debit_per_test(epoch, "surface_swab_pcr", len(swab_results), per_test)
    # Wastewater instrument is a sequencing grid.
    ledger.debit_per_test(epoch, "wastewater_sequencing_panel", len(ww_results), per_test)
    n_sick = len(clin_rdt_results)
    ledger.debit_per_test(epoch, "clinical_rdt", n_sick, per_test)
    ledger.debit_per_test(epoch, "clinical_qpcr", n_sick, per_test)
    ledger.debit_per_test(epoch, "clinical_microbiology", n_sick, per_test)


def step_operational_impact_accounting(
    epoch: int,
    state: SimulationState,
    agents: list[dict[str, Any]],
    merged_modifiers: dict[str, Any],
    proto_ctx: Any,
    zone_type_by_id: dict[str, str] | None = None,
) -> None:
    """Accumulate operational impact score from confinement and active modifiers."""
    from crusher_labs.cost_ledger import compute_operational_impact

    ledger = proto_ctx.cost_ledger
    active_ids = proto_ctx.protocol_engine.get_active_protocols()
    ois_delta, breakdown = compute_operational_impact(
        agents=agents,
        quarantined_ids=state.quarantined_ids,
        isolated_ids=state.isolated_ids,
        merged_modifiers=merged_modifiers,
        active_protocol_ids=active_ids,
        ois_weights=ledger.ois_weights,
        zone_type_by_id=zone_type_by_id,
    )
    if ois_delta > 0:
        ledger.accumulate_operational_impact(
            epoch,
            ois_delta,
            breakdown=breakdown,
        )


def step_long_read_cost_accounting(
    epoch: int,
    proto_ctx: ProtocolContext,
    long_read_ordered_count: int,
) -> None:
    """Debit long-read verification runs when escalation orders a run (submit epoch)."""
    if long_read_ordered_count <= 0:
        return
    per_test = proto_ctx.resource_costs_cfg.get("per_test_costs", {})
    proto_ctx.cost_ledger.debit_per_test(
        epoch, "long_read_verification", long_read_ordered_count, per_test,
    )


def step_cascade_cost_accounting(
    epoch: int,
    proto_ctx: ProtocolContext,
    cascade_result: dict[str, Any] | None,
) -> None:
    """Debit cascade-ordered diagnostic tests via per_test_costs ledger entries."""
    if not cascade_result:
        return
    per_test = proto_ctx.resource_costs_cfg.get("per_test_costs", {})
    tests_ordered = cascade_result.get("tests_ordered", {})
    if not isinstance(tests_ordered, dict):
        return
    test_counts: dict[str, int] = {}
    for test_keys in tests_ordered.values():
        if not isinstance(test_keys, list):
            continue
        for test_key in test_keys:
            test_counts[test_key] = test_counts.get(str(test_key), 0) + 1
    for test_key, count in test_counts.items():
        if count > 0 and test_key in per_test:
            proto_ctx.cost_ledger.debit_per_test(
                epoch, test_key, count, per_test,
            )


# ── Microflora disruption ───────────────────────────────────────────────

def compute_zone_microflora_shifts(
    agents: list,
    pathogen_profiles: dict[str, dict[str, Any]],
    cfg: dict[str, Any],
) -> dict[str, dict[str, float]]:
    """Compute per-zone microflora disruption shift magnitudes.

    For each zone, aggregate the microflora disruption from all agents
    with active disruption status, producing a dict of
    {zone: {disruption_type: magnitude}}.
    """
    mf_cfg = cfg.get("microflora", {})
    shed_mass = mf_cfg.get("disrupted_shed_mass", 50.0)
    from orchestrator_init import resolve_graywater_zones

    graywater_zones = resolve_graywater_zones(cfg)
    gw_factor = mf_cfg.get(
        "graywater_propagation_factor", DEFAULT_GRAYWATER_PROPAGATION_FACTOR,
    )

    zone_shifts: dict[str, dict[str, float]] = {}

    for agent in agents:
        if agent.microflora_disruption_status <= 0:
            continue
        loc = agent.current_location
        if loc == LOCATION_ISOLATED:
            continue

        for pid in agent.active_pathogen_ids:
            profile = pathogen_profiles.get(pid, {})
            mf = profile.get("microflora_disruption", {})
            if not mf.get("causes_disruption", False):
                continue
            d_type = mf.get("disruption_type", "gastrointestinal")
            mag = agent.microflora_disruption_status * shed_mass / 100.0

            zs = zone_shifts.setdefault(loc, {})
            zs[d_type] = zs.get(d_type, 0.0) + mag

            for gz in graywater_zones:
                gzs = zone_shifts.setdefault(gz, {})
                gzs[d_type] = gzs.get(d_type, 0.0) + mag * gw_factor

    return zone_shifts


# ── Wearable monitoring ──────────────────────────────────────────────────

def step_wearable_monitoring(
    _epoch: int,
    engine: KorkinShipEngine,
    monitor: WearableMonitor | None,
    modality: WearableDataStream | None,
    truth: dict[str, Any],
    pathogen_profiles: dict[str, dict[str, Any]],
) -> dict[str, Any] | None:
    """Generate wearable data and run through the observation modality.

    Returns the modality result dict, or None if wearable monitoring
    is disabled.
    """
    if monitor is None or modality is None:
        return None

    raw_data = monitor.generate_epoch_data(engine.agents, pathogen_profiles)
    result = modality.query_ground_truth(truth, raw_data)
    fleet_cfg = monitor.get_fleet_summary()
    result.setdefault("fleet_summary", {}).update({
        "visibility_breakdown": fleet_cfg.get("visibility_breakdown", {}),
        "device_deployment_counts": fleet_cfg.get("device_deployment_counts", {}),
    })
    return result


# ── Surveillance activation delay (campaign T11) ─────────────────────────

def surveillance_activation_delay_epochs(
    cfg: dict[str, Any] | None,
    clock: SimClock | None = None,
) -> int:
    """Return epochs to suppress syndromic + cascade before activation.

    Reads ``activation_delay_hours`` from ``syndromic`` and/or
    ``diagnostic_cascade`` (campaign T11 sets both to the same value).
    Takes the max so a single-sided override still works. A negative delay
    is refused at the config boundary.
    """
    if not cfg:
        return 0
    syn = cfg.get("syndromic") or {}
    casc = cfg.get("diagnostic_cascade") or {}
    raw = []
    for section in (syn, casc):
        raw.append(config_epochs_for_hours(
            section,
            "activation_delay_hours",
            "activation_delay_epochs",
            clock or SimClock.from_config({}),
        ))
    return max((int(value or 0) for value in raw), default=0)


def surveillance_is_active(
    epoch: int,
    cfg: dict[str, Any] | None,
    clock: SimClock | None = None,
) -> bool:
    """True once the 0-based simulation epoch has cleared the activation delay.

    With ``activation_delay_hours=N``, epochs ``0..N-1`` are silent and
    surveillance begins at epoch ``N``. ``N=0`` means always active.
    """
    return int(epoch) >= surveillance_activation_delay_epochs(cfg, clock)


def inactive_syndromic_result(
    epoch: int,
    *,
    n_agents: int = 0,
) -> dict[str, Any]:
    """Empty sick-call roster used while surveillance activation is delayed."""
    return {
        "modality": "syndromic",
        "epoch": int(epoch),
        "sick_call_agents": [],
        "true_positive_ids": [],
        "noise_ids": [],
        "noise_reasons": [],
        "sick_call_count": 0,
        "total_agents": int(n_agents),
        "first_detection_events": [],
        "episode_detection_telemetry": [],
        "activation_delayed": True,
    }


# ── Diagnostic cascade ───────────────────────────────────────────────────

def _collect_wearable_red_ids(
    wearable_result: dict[str, Any],
    entry_cfg: Any,
) -> list[int]:
    from crusher_labs.cascade_entry import evaluate_wearable_alert

    wearable_red_ids: list[int] = []
    alert_fusion = entry_cfg.wearable_alert_fusion
    for aid_str, data in wearable_result.get("agent_results", {}).items():
        if evaluate_wearable_alert(data, alert_fusion):
            try:
                wearable_red_ids.append(int(aid_str))
            except (ValueError, TypeError):
                # Ignore malformed agent identifiers in optional wearable data.
                pass
    return wearable_red_ids


def step_diagnostic_cascade(
    epoch: int,
    state: SimulationState,
    agents: list[dict[str, Any]],
    syn_result: dict[str, Any],
    wearable_result: dict[str, Any] | None,
    obs: ObservationEngine,
    wearable_monitor: Any | None = None,
    cascade_entry_config: Any | None = None,
    syndromic: Any | None = None,
    *,
    cfg: dict[str, Any] | None = None,
    clock: SimClock | None = None,
) -> dict[str, Any] | None:
    """Run one epoch of the diagnostic cascade engine.

    Feeds sick-call and wearable RED alerts into the cascade, which
    manages per-agent tier progression and sequential test ordering.
    Agents whose cascade reaches confinement tiers are admitted via the
    shared quarantine compliance gate.  Returns the cascade epoch result
    dict, or None if the cascade is disabled or still inside an
    activation delay.
    """
    cascade = state.cascade_engine
    if cascade is None:
        return None
    if not surveillance_is_active(epoch, cfg, clock):
        return None

    from crusher_labs.cascade_entry import (
        CascadeEntryConfig,
    )
    from crusher_labs.diagnostic_cascade import build_test_runner

    sick_call_ids = list(syn_result.get("sick_call_agents", []))

    entry_cfg = cascade_entry_config
    if entry_cfg is None and cascade is not None:
        entry_cfg = cascade.entry_config
    if entry_cfg is None:
        entry_cfg = CascadeEntryConfig()

    wearable_red_ids: list[int] = []
    if wearable_result:
        wearable_red_ids = _collect_wearable_red_ids(wearable_result, entry_cfg)

    monitored_ids: set[int] = set()
    if wearable_monitor is not None and hasattr(wearable_monitor, "monitored_agents"):
        monitored_ids = set(wearable_monitor.monitored_agents)
    elif wearable_monitor is not None:
        monitored_ids = set()

    test_runner = build_test_runner(obs)

    result = cascade.evaluate_epoch(
        epoch=epoch,
        sick_call_ids=sick_call_ids,
        wearable_red_ids=wearable_red_ids,
        agents=agents,
        test_runner=test_runner,
        monitored_agent_ids=monitored_ids,
    )

    for aid in result.confinements_ordered:
        if syndromic is None:
            raise ValueError(
                "syndromic is required to apply cascade quarantine compliance",
            )
        try_admit_to_quarantine(
            epoch, aid, state, syndromic,
            action_ok="cascade_confinement",
            action_refuse="refused_cascade_confinement",
        )

    return result.to_dict()


def build_cascade_context(
    state: SimulationState,
    cascade_result: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Build cascade context dict for protocol engine gating."""
    cascade = state.cascade_engine
    if cascade is None:
        return None

    unlocked = cascade.get_all_unlocked_sops()
    fleet_sops = cascade_result.get("fleet_sops_unlocked", []) if cascade_result else []

    return {
        "unlocked_sops": unlocked,
        "fleet_sops_unlocked": fleet_sops,
        "tier_distribution": cascade.tier_distribution(),
    }


# ── Infection counters ───────────────────────────────────────────────────

VALID_COUNTER_METRICS = {
    "attack_rate",
    "symptomatic_prevalence",
    "reported_case_rate",
    "infected_count",
    "symptomatic_count",
    "recovered_count",
    "susceptible_count",
}


def _agent_matches_filter(
    agent: dict[str, Any],
    counter_filter: dict[str, Any],
) -> bool:
    """Check whether an agent matches a counter's filter criteria."""
    if not counter_filter:
        return True
    role_group = counter_filter.get("role_group")
    classes = counter_filter.get("classes")

    agent_class = agent.get(AGENT_CLASS, "")
    if role_group and not agent_class.startswith(role_group):
        return False
    if classes and agent_class not in classes:
        return False
    return True


def _symptomatic_prevalence_value(
    group: list[dict[str, Any]],
    pop: int,
) -> float:
    n_symptomatic = sum(
        1 for a in group
        if agent_has_symptomatic_presentation(a)
    )
    return (n_symptomatic / pop) if pop > 0 else 0.0


def _counter_metric_value(
    metric: str,
    group: list[dict[str, Any]],
    pop: int,
    ever_reported_ids: set[int] | None = None,
) -> float:
    """Evaluate a counter metric.

    ``symptomatic_prevalence`` is the canonical instantaneous metric name.
    ``attack_rate`` remains a deprecated alias for the same function so
    existing thresholds and configurations retain identical values.
    """
    if metric in {"symptomatic_prevalence", "attack_rate"}:
        return _symptomatic_prevalence_value(group, pop)
    if metric == "reported_case_rate":
        if pop == 0 or not ever_reported_ids:
            return 0.0
        return sum(
            agent_id(a) in ever_reported_ids for a in group
        ) / pop
    if metric == "infected_count":
        return float(sum(1 for a in group if agent_is_infected(a)))
    if metric == "symptomatic_count":
        return float(sum(
            1 for a in group
            if agent_has_symptomatic_presentation(a)
        ))
    if metric == "recovered_count":
        return float(sum(
            1 for a in group
            if resolve_agent_axes(a)[0] == INFECTION_RECOVERED
        ))
    if metric == "susceptible_count":
        return float(sum(
            1 for a in group
            if resolve_agent_axes(a)[0] == INFECTION_SUSCEPTIBLE
        ))
    return 0.0


def compute_infection_counters(
    agents: list[dict[str, Any]],
    counter_defs: list[dict[str, Any]],
    *,
    ever_reported_ids: set[int] | None = None,
) -> dict[str, dict[str, Any]]:
    """Evaluate all configured infection counters for the current epoch.

    Returns ``{counter_id: {"value": float, "label": str, "exceeded": bool}}``
    where *exceeded* is ``True`` when the value meets or exceeds the
    counter's optional ``threshold``.
    """
    results: dict[str, dict[str, Any]] = {}
    filter_cache: dict[tuple[Any, Any], list[dict[str, Any]]] = {}
    for cdef in counter_defs:
        cid = cdef.get("counter_id", "")
        metric = cdef.get("metric", "infected_count")
        cfilter = cdef.get("filter", {})
        threshold = cdef.get("threshold")
        label = cdef.get("label", cid)

        if not cfilter:
            group = agents
        else:
            rg = cfilter.get("role_group")
            cls_raw = cfilter.get("classes")
            cls_key = frozenset(cls_raw) if cls_raw else None
            fkey = (rg, cls_key)
            group = filter_cache.get(fkey)
            if group is None:
                group = [a for a in agents if _agent_matches_filter(a, cfilter)]
                filter_cache[fkey] = group
        pop = len(group)
        value = _counter_metric_value(
            metric, group, pop, ever_reported_ids,
        )

        exceeded = threshold is not None and value >= threshold
        entry: dict[str, Any] = {
            "value": round(value, 6),
            "label": label,
            "population": pop,
        }
        if threshold is not None:
            entry["threshold"] = threshold
            entry["exceeded"] = exceeded
        results[cid] = entry

    return results


def step_counter_thresholds(
    epoch: int,
    agents: list[dict[str, Any]],
    counter_results: dict[str, dict[str, Any]],
    counter_defs: list[dict[str, Any]],
    state: SimulationState,
    syndromic: Any,
    *,
    confinement_enabled: bool = True,
) -> None:
    """Apply confinement actions for counters that exceed their thresholds.

    Replaces the legacy engine-internal VSP whole-population check with
    configurable, per-group counter thresholds.

    When *confinement_enabled* is false (``ship_graph.counter_confinement_enabled``),
    counters may still be logged by the caller but no confine actions run.
    """
    for cdef in counter_defs:
        cid = cdef.get("counter_id", "")
        on_exceed = cdef.get("on_exceed", "log_only")
        result = counter_results.get(cid, {})
        if not result.get("exceeded", False):
            continue
        result["newly_confined"] = 0
        if not confinement_enabled:
            continue
        if on_exceed == "confine_symptomatic":
            exempt = set(cdef.get("exempt_classes", []))
            quarantined_before = set(state.quarantined_ids)
            confine_agents(
                epoch, agents, state, syndromic,
                include_shedding=False, exempt_classes=exempt,
            )
            result["newly_confined"] = len(
                state.quarantined_ids - quarantined_before,
            )

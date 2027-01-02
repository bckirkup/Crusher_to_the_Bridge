"""
engines.infection_dynamics_bridge
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Python bridge to the Korkin Lab ``infection-dynamics`` ABM.

Faithfully re-implements the core mathematical structures from the Java
source (``NorwalkVirus/Source/CruiseShipModel/``) so that the orchestrator
can initialise the real agent graph at t=0 and advance it each epoch.

Key parameters extracted from the Java source
----------------------------------------------
- **Person.java**: Norwalk shedding curves (log10 copies/g stool, days 0-14),
  dose-response infection probability P(inf) = 1 - (1+dose/β)^{-α},
  illness probability P(ill) = 1 - (1+η·dose)^{-γ}.
- **Agent.java**: 24-hour behavior schedule (Sleep/Meal/Free/Work),
  spatial node assignments (home, dining, free, work, boarding).
- **Ship.java**: Population structure (1888 passengers + 814 crew),
  zone types (Room, Dining, Free, Boarding), containment flags
  (vspIsolation, selfIsolation, diningRestricted).
- **Passenger.java / StrucCrew.java**: Role-specific behavior schedules.
- **Compartmental-models**: SEIQR parameters (R0=2.1, σ=0.20, γ=0.091).

The R source's stratified S-E-I-Q-R compartmental structure
(``SEIQR-SCM-diamond.Rmd``: Euler-multinomial transitions, λ = R_eff·γ·(I_own/N_own
+ mixpc·I_other/N_other), quarantine compartment with qfrac/qrate) is **not**
implemented here and is superseded by design: this bridge replaces it with
agent-based transmission over zone colocation. The SEIQR constants below are
retained as calibration reference only — they are inputs the ABM's emergent
dynamics are compared against, not rates the engine integrates.

The bridge outputs agent states compatible with ``telemetry_buffer.schema``.
"""

from __future__ import annotations

import math
import re
import zlib
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Iterable, Mapping

import numpy as np

from engines.rhythm_layer import RhythmLayer
from engines.sim_clock import LEGACY_CLOCK, SimClock, crossed_day_boundary
from engines.strain_state import ImmuneRecord, Phenotype
from engines.symptom_withdrawal import SymptomWithdrawal
from telemetry_buffer.agent_axes import (
    COMPLIANCE_COMPLIANT,
    INFECTION_IMMUNE,
    INFECTION_INFECTED,
    INFECTION_RECOVERED,
    INFECTION_SUSCEPTIBLE,
    PRESENTATION_ASYMPTOMATIC,
    PRESENTATION_SYMPTOMATIC,
)

# ── Korkin Lab parameters (from Person.java) ─────────────────────────────

# RT-PCR shedding values: log10(copies per gram of stool), indexed by day
# post-onset.
# Source: "Norwalk Virus Shedding after Experimental Human Infection" Fig 1C/E.
SYMPTOMATIC_SHEDDING = [7.75, 9.0, 11.0, 11.0, 11.0, 10.0, 10.0, 9.5, 9.0, 9.0, 8.0, 8.0, 8.0, 8.0, 8.0]
ASYMPTOMATIC_SHEDDING = [7.75, 9.5, 10.5, 10.0, 9.0, 8.0, 7.75, 7.75, 7.75, 7.75, 7.75, 7.75, 7.75, 7.75, 7.75]
# Preferred physical interpretation: -log10 grams of stool released to the
# environment per epoch. Keep the old name as a compatibility alias.
ENVIRONMENTAL_FAECAL_RELEASE_LOG10_G_PER_EPOCH = 4.0
DOSE_ADJUSTMENT = ENVIRONMENTAL_FAECAL_RELEASE_LOG10_G_PER_EPOCH

# Hand-route absolute load, and the faecal peak it was measured alongside.
# Hand rinses from 6 experimentally infected GI.1 (Norwalk) subjects, 18/71
# samples positive, mean 3.86 log10 genome-equivalent copies per hand.
# Liu et al. 2013, Appl Environ Microbiol 79:7875. Grade B. Origin: Ab.
HAND_LOAD_LOG10_GEC = 3.86
# The faecal-curve peak the hand load is read against, so the hand route
# tracks the curve instead of pinning one absolute load for every genogroup.
# Not a measurement of the hand route: it is the GI.1 peak of the shipped
# curve, and their difference (-7.14 log10 g of stool per hand) is a derived
# bridge no study has measured. Class X (convention). Origin: Sec.
HAND_LOAD_REFERENCE_PEAK_LOG10 = 11.0
# Between-host dispersion in hand carriage: the probability that one host's
# defecation event leaves virus on that host's hands. Liu's 71 hand rinses are
# not a common rate -- per-subject positives are 2/8, 12/22, 0/12, 0/9, 2/8
# and 2/12, which rejects homogeneity (exact Monte Carlo p = 0.021;
# beta-binomial against pooled binomial, LRT p = 0.0022, ICC 0.185), and two
# of the six infected hosts were never hand-positive at all. Maximum-
# likelihood beta-binomial fit to those six counts, drawn once per host per
# infection. Liu et al. 2013, Appl Environ Microbiol 79:7875, Table 3.
# Grade B for the quantity and the dispersion; the setting is GI.1 challenge
# volunteers, not a cruise. Origin: Cx -- derived from the tabulated counts,
# not a value the paper states. It is a property of the sourcing dataset and
# was not chosen against any model output.
HAND_CARRIAGE_PROPENSITY_BETA = (0.911, 3.489)


def environmental_release_log10_per_day(
    profile: dict[str, Any] | None,
) -> float:
    """Normalizer from the shedding curve's assay unit to released material.

    Key precedence is matrix-neutral first: a respiratory profile releases
    exhaled aerosol, not grams of stool, so it declares
    ``environmental_release_log10_per_day`` and the two enteric names
    remain as aliases for the profiles that measured stool. The returned
    offset applies to a daily amount; the caller converts the resulting
    emission to the epoch through ``SimClock.amount_per_epoch``.
    """
    values = profile or {}
    for key in (
        "environmental_release_log10_per_day",
        "environmental_faecal_release_log10_g_per_epoch",
        "dose_adjustment",
    ):
        if key in values:
            return float(values[key])
    return float(ENVIRONMENTAL_FAECAL_RELEASE_LOG10_G_PER_EPOCH)


def environmental_faecal_release_log10_g_per_epoch(
    profile: dict[str, Any] | None,
) -> float:
    """Enteric-named alias retained for existing call sites."""
    return environmental_release_log10_per_day(profile)

# Dose-response coefficients: "Norwalk virus: How infectious is it?" Table III.
ALPHA = 0.111
BETA = 32.81
ETA = 0.508
GAMMA = 0.095

# Population parameters (from Ship.java)
DEFAULT_NUM_PASSENGERS = 1888
DEFAULT_NUM_CREW = 814
IMMUNE_RATIO = 0.2

ROLE_PASSENGER = "passenger"
ROLE_CREW = "crew"

# Legacy berthing stock per role: (name markers to prefer, markers whose
# presence in the zone list switches the draw to the preferred pool).
_LEGACY_HOME_MARKERS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    ROLE_PASSENGER: (("Pax_", "Passenger", "Berthing"), ("Pax_", "Passenger")),
    ROLE_CREW: (("Crew_Corridor", "Crew", "Berthing"), ("Crew_Corridor", "Crew")),
}

# Containment threshold (from Agent.java)
VSP_THRESHOLD_FRACTION = 0.03
VSP_RULE_REPORTED_PASSENGER_CASES = "reported_passenger_cases"
VSP_RULE_INSTANT_PREVALENCE = "instant_prevalence"

# Recovery threshold (from Person.java)
RECOVERY_DAY = 3

# Virtual symptom-onset day used by the legacy fallback path
ONSET_DAY = 1

# Environmental deposition: fraction of shedding that deposits on surfaces
# (ViralParticle.java: particles survive 86400 steps = 1 day). Unsourced
# (class I, register 3.4): no study reports a deposited share of shedding.
# Legacy paths only — a profiled arm deposits through the emesis and
# faecal-release paths instead.
SURFACE_DEPOSITION_FRACTION = 1e-4

# Airborne share of emission for a continuous arm that declares none. The same
# unsourced 1e-4, inherited by the norovirus arm before the field was
# redefined; measured fine shares are [0.76, 0.92] (tranche 27), three to four
# orders away. No active profile reads this: both continuous arms declare
# airborne_emission_fraction and the norovirus arm is emesis-conditioned.
UNSOURCED_AIRBORNE_EMISSION_FRACTION = 1e-4

# Aerosol half-life fallback for the pathogen-agnostic zone-mass path.
# van Doremalen et al., NEJM 2020;382:1564 (SARS-CoV-2 aerosol half-life).
DEFAULT_AIRBORNE_HALF_LIFE_HOURS = 1.1

# SEIQR compartmental parameters (from compartmental-models/SEIQR-SCM-diamond.Rmd)
SEIQR_R0 = 2.1
SEIQR_BETA = 0.19
SEIQR_SIGMA = 0.20
SEIQR_GAMMA_RATE = 0.091
SEIQR_INCUBATION_DAYS = 5
SEIQR_INFECTIOUS_DAYS = 11


# ── Immunity at embarkation ──────────────────────────────────────────────

@dataclass
class _ImmunePool:
    """A share of a named population drawn immune, one host at a time.

    The draw is sequential and without replacement: the pool holds how many
    immune hosts it still owes and how many hosts it has left to offer them
    to, so the share it delivers is exact rather than binomial.
    """

    remaining: int
    hosts_left: int

    def draw(self, rng: np.random.Generator) -> bool:
        """Whether the next host of this pool boards immune."""
        immune = False
        if (
            self.remaining > 0
            and self.hosts_left > 0
            and rng.random() < self.remaining / self.hosts_left
        ):
            immune = True
            self.remaining -= 1
        self.hosts_left -= 1
        return immune


class _ImmunityAtEmbarkation:
    """Who boards already immune, over the whole complement or by role.

    The shipped model is one role-blind pool: a single fraction of the
    complement, so a crew member and a passenger board immune at the same
    rate. That is a statement about prior exposure, and prior exposure is the
    one thing the two roles demonstrably do not share -- a crew member sails
    for years where a passenger sails for a week (IMMUNE-ROLE-01).

    Role stratification is therefore a second pool rather than a scaled first
    one, and it is off unless a run declares a crew fraction: with one pool
    the draws are the shipped run's, host for host.

    What this does *not* represent, and what the engine has no term for at
    all: immunity carried from one voyage to the next. Every voyage re-draws
    from the declared fraction, so the fraction is immunity *at embarkation*
    and the carried state remains a structural gap
    (docs/literature/consensus_tranche_34_crew_immunity.md).
    """

    WHOLE_COMPLEMENT = "*"

    def __init__(self, pools: dict[str, _ImmunePool]) -> None:
        self._pools = pools

    @classmethod
    def role_blind(cls, complement: int, fraction: float) -> _ImmunityAtEmbarkation:
        """One pool over the whole complement, the shipped behaviour."""
        return cls({
            cls.WHOLE_COMPLEMENT: _ImmunePool(
                int(complement * fraction), complement,
            ),
        })

    @classmethod
    def by_role(
        cls,
        *,
        passengers: int,
        crew: int,
        passenger_fraction: float,
        crew_fraction: float,
    ) -> _ImmunityAtEmbarkation:
        """One pool per role, each with its own declared fraction."""
        return cls({
            ROLE_PASSENGER: _ImmunePool(
                int(passengers * passenger_fraction), passengers,
            ),
            ROLE_CREW: _ImmunePool(int(crew * crew_fraction), crew),
        })

    def draw(self, role_group: str, rng: np.random.Generator) -> bool:
        """Whether the next host of *role_group* boards immune."""
        pool = self._pools.get(role_group)
        if pool is None:
            pool = self._pools.get(self.WHOLE_COMPLEMENT)
        if pool is None:
            raise ValueError(
                f"role-stratified immunity has no pool for role {role_group!r}: "
                f"declared pools are {sorted(self._pools)}",
            )
        return pool.draw(rng)


def _validated_immune_fraction(value: float | None) -> float | None:
    """A per-person probability of boarding immune, or ``None`` for unset."""
    if value is None:
        return None
    fraction = float(value)
    if not math.isfinite(fraction) or not 0.0 <= fraction <= 1.0:
        raise ValueError(
            f"crew_immune_ratio must be a finite fraction in [0, 1], got {value!r}",
        )
    return fraction


# ── Enumerations ─────────────────────────────────────────────────────────

class InfectionStatus(Enum):
    SUSCEPTIBLE = 0
    INFECTED = 1
    RECOVERED = 2
    DEAD = 3
    IMMUNE = 4


class IllnessStatus(Enum):
    NOT_ILL = 0
    SYMPTOMATIC = 1
    RECOVERED = 2


# ── Zone definitions (from Ship.java room/dining/free types) ─────────────

DEFAULT_ZONES = [
    {"name": "Berthing_Passenger", "type": "Room",    "capacity": "high"},
    {"name": "Berthing_Crew",     "type": "Room",    "capacity": "medium"},
    {"name": "Mess_Hall",         "type": "Dining",  "capacity": "high"},
    {"name": "Galley",            "type": "Dining",  "capacity": "high"},
    {"name": "Bridge",            "type": "Free",    "capacity": "low"},
    {"name": "Engine_Room",       "type": "Free",    "capacity": "medium"},
    {"name": "MedBay",            "type": "Free",    "capacity": "low"},
    {"name": "Recreation",        "type": "Free",    "capacity": "medium"},
]

DEFAULT_FOOD_CONTAMINATION_MULTIPLIER: dict[str, float] = {
    "buffet": 3.0,
    "mdr": 1.0,
    "specialty": 0.5,
    "crew_mess": 1.0,
    "galley": 0.5,
}

DEFAULT_AGENT_BEHAVIOR: dict[str, Any] = {
    "dining_rotation_probability": 0.0,
    "free_zone_rotation_probability": 0.0,
    "dining_meal_weights": {
        "breakfast": {"buffet": 0.6, "mdr": 0.3, "specialty": 0.1},
        "lunch": {"buffet": 0.5, "mdr": 0.3, "specialty": 0.2},
        "dinner": {"buffet": 0.2, "mdr": 0.5, "specialty": 0.3},
    },
    # Per-agent schedule phase jitter, in hours — Person.java draws
    # ``randomness = U(-1, 1)`` once per agent. 0 disables the draw.
    "schedule_jitter_hours": 1.0,
}


def _jitter_for_role(agent_behavior: dict[str, Any], role_group: str) -> float:
    """The spawn-time phase-jitter half-range for one role.

    ``schedule_jitter_hours`` is a scalar shared by all agents, or a
    ``{"passenger": x, "crew": y}`` map — the Java source draws ±2h for
    passengers (Passenger.java) and ±1h for crew (StrucCrew.java).
    """
    jitter = agent_behavior.get("schedule_jitter_hours", 0.0)
    if isinstance(jitter, dict):
        return float(jitter.get(role_group, 0.0))
    return float(jitter)

# Dining venues by side of the crew/passenger line. Cruise crew eat in the
# crew mess (the mechanism the outbreak record credits for the crew attack-rate
# deficit: segregated crew sleeping, dining and boarding areas); passengers eat
# in the passenger venues and never in a galley or crew mess.
CREW_DINING_SERVICE_TYPES = frozenset({"crew_mess"})
PASSENGER_DINING_SERVICE_TYPES = frozenset({"mdr", "buffet", "specialty"})

# Dining service whose diners hold one table for the meal, so the table and
# not the room is the group they meet. Cruise lines publish exactly this for
# the main and specialty rooms: traditional dining seats a guest at "a
# consistent table" for the voyage, at one of the line's declared table sizes
# (Carnival, "Table Sizes": tables for 2, 4, 6, 8 and 10; Royal Caribbean's
# traditional seating: an assigned table and waiter each night). A buffet is
# excluded: its diners take a tray to whatever seat is free, which is the
# venue-wide draw the model already makes. A crew mess is excluded too, on the
# accounts sourced in tranche 35 that describe it as self-service at open
# tables across successive short sittings. Documentary evidence, Grade C.
SEATED_PARTY_DINING_SERVICE_TYPES = frozenset({"mdr", "specialty"})

# Carnival "Table Sizes" 2–10 is the only published table geometry, Grade C,
# so buffet and mess tables reuse DEFAULT_DINING_TABLE_SIZE. The deal per meal
# is the documentary "take a tray to whatever seat is free", with the booking
# kept together as it arrives together.
PER_MEAL_TABLE_DINING_SERVICE_TYPES = frozenset({"buffet", "crew_mess"})
DEPARTMENT_TABLE_DINING_SERVICE_TYPES = frozenset({"crew_mess"})

# Diners per table where a seated venue declares no ``dining_table_size``.
# The published cruise range is 2–10 with round tables at 6–10 (Carnival,
# "Table Sizes"); nothing publishes the distribution over that range, so this
# is the range's interior declared as one value and left as a structural sweep
# axis, not a measurement. Documentary interval, Grade C.
DEFAULT_DINING_TABLE_SIZE = 6


def resolve_dining_service_type(zone: dict[str, Any]) -> str:
    """A Dining zone's declared service type, or the one its name implies."""
    stype = str(zone.get("dining_service_type") or "")
    if stype:
        return stype
    name = str(zone.get("name") or zone.get("id") or "").lower()
    if "galley" in name:
        return "galley"
    if "mess" in name:
        return "crew_mess"
    if any(x in name for x in ("buffet", "lido", "windjammer", "grill", "cafe")):
        return "buffet"
    if "spec" in name:
        return "specialty"
    return "mdr"


def seated_diners_in_booking_order(
    diners: list[KorkinAgent],
) -> list[KorkinAgent]:
    """Return diners with each cabin's occupants kept contiguous."""
    by_id = {a.agent_id: a for a in diners}
    ordered: list[KorkinAgent] = []
    seen: set[int] = set()
    for agent in sorted(diners, key=lambda a: a.agent_id):
        if agent.agent_id in seen:
            continue
        # One booking is a travelling party where parties exist
        # (a multi-cabin family still dines together); cabin-mates remain
        # the grouping for crews and runs without the party deal.
        booking = [
            agent.agent_id,
            *sorted(agent.party_member_ids or agent.cabin_mate_ids),
        ]
        for member_id in booking:
            member = by_id.get(member_id)
            if member is not None and member_id not in seen:
                seen.add(member_id)
                ordered.append(member)
    return ordered


# Passenger leisure access. No zone record on any platform carries an access
# field, so crew-only machinery and service spaces are identified from tokens
# their own name, deck and description already use. Interim measure; the
# durable fix is proposed in docs/proposals/zone_access_attribute_spec.md.
NON_LEISURE_ZONE_TOKENS = (
    "engine", "machinery", "waste", "laundry", "stores", "provision",
    "galley", "bridge", "navigation", "technical",
)


def is_leisure_accessible(zone: dict[str, Any]) -> bool:
    """Return whether a zone is suitable for passenger leisure access."""
    text = " ".join(
        str(zone.get(field, ""))
        for field in ("name", "deck", "description")
    ).lower()
    return not any(token in text for token in NON_LEISURE_ZONE_TOKENS)


def weighted_zone_choice(
    catalog: list[dict[str, Any]], rng: np.random.Generator,
) -> str | None:
    """Draw a zone with probability proportional to its capacity."""
    if not catalog:
        return None
    labels: list[str] = []
    weights: list[float] = []
    for entry in catalog:
        cap = entry.get("max_occupancy")
        try:
            capacity = float(cap) if cap is not None else 100.0
        except (TypeError, ValueError):
            capacity = 100.0
        labels.append(str(entry["name"]))
        weights.append(max(capacity, 1.0))
    total = sum(weights)
    probs = [weight / total for weight in weights]
    return str(rng.choice(labels, p=probs))


# Crew behavior schedule meal tokens (shared across class schedules)
MEAL_BREAKFAST = "Meal:Breakfast"
MEAL_LUNCH = "Meal:Lunch"
MEAL_DINNER = "Meal:Dinner"

# Passenger 24-hour behavior schedule (from Passenger.java)
PASSENGER_SCHEDULE = [
    "Sleep", "Sleep", "Sleep", "Sleep", "Sleep", "Sleep",
    "Sleep", "Sleep", "Sleep",
    MEAL_BREAKFAST, MEAL_BREAKFAST,
    "Free",
    MEAL_LUNCH, MEAL_LUNCH,
    "Free", "Free", "Free", "Free",
    MEAL_DINNER, MEAL_DINNER,
    "Free", "Free", "Free", "Free",
]

# Structured crew 24-hour behavior schedule (from StrucCrew.java)
CREW_SCHEDULE = [
    "Work", "Sleep", "Sleep", "Sleep", "Sleep", "Sleep",
    "Sleep", "Sleep",
    MEAL_BREAKFAST,
    "Work", "Work", "Work", "Work",
    MEAL_LUNCH,
    "Work", "Work", "Work", "Work", "Work",
    MEAL_DINNER,
    "Work", "Work", "Work", "Work",
]

# ── Extended agent class schedules ───────────────────────────────────────

# Medical crew: duty station = MedBay; on-call overnight
MEDICAL_CREW_SCHEDULE = [
    "Work", "Work", "Sleep", "Sleep", "Sleep", "Sleep",
    "Sleep", "Sleep",
    MEAL_BREAKFAST,
    "Work", "Work", "Work", "Work",
    MEAL_LUNCH,
    "Work", "Work", "Work", "Work", "Work",
    MEAL_DINNER,
    "Work", "Work", "Free", "Work",
]

# Engineering crew: watch-standing day, heavy work hours
ENGINEERING_CREW_SCHEDULE = [
    "Work", "Work", "Work", "Work", "Sleep", "Sleep",
    "Sleep", "Sleep",
    MEAL_BREAKFAST,
    "Work", "Work", "Work", "Work",
    MEAL_LUNCH,
    "Work", "Work", "Work", "Free",
    MEAL_DINNER,
    "Work", "Work", "Work", "Sleep", "Sleep",
]

# Galley crew: early starts for meal prep, split shifts
GALLEY_CREW_SCHEDULE = [
    "Sleep", "Sleep", "Sleep", "Sleep", "Sleep",
    "Work", "Work", "Work",
    "Work",
    "Work", "Work", "Free", "Free",
    "Work",
    "Work", "Free", "Free", "Work", "Work",
    "Work",
    "Work", "Sleep", "Sleep", "Sleep",
]

# Elderly passenger: more rest, fewer free circulation hours
PASSENGER_ELDERLY_SCHEDULE = [
    "Sleep", "Sleep", "Sleep", "Sleep", "Sleep", "Sleep",
    "Sleep", "Sleep", "Sleep",
    MEAL_BREAKFAST, MEAL_BREAKFAST,
    "Free",
    MEAL_LUNCH, MEAL_LUNCH,
    "Sleep", "Free", "Free", "Free",
    MEAL_DINNER, MEAL_DINNER,
    "Free", "Sleep", "Sleep", "Sleep",
]

# Family passenger: includes Kids_Club activity blocks
PASSENGER_FAMILY_SCHEDULE = [
    "Sleep", "Sleep", "Sleep", "Sleep", "Sleep", "Sleep",
    "Sleep", "Sleep", "Sleep",
    MEAL_BREAKFAST, MEAL_BREAKFAST,
    "Free",
    MEAL_LUNCH, MEAL_LUNCH,
    "Free", "Free", "Free", "Free",
    MEAL_DINNER, MEAL_DINNER,
    "Free", "Free", "Free", "Sleep",
]

# Crew minority ("night watch") 24-hour schedule — the StrucCrew.java
# ``workOrSleep <= numStrucCrew/20`` branch: a small share of crew invert
# the overnight pattern (Sleep at 0 and 20–23, Work through 1–7). Meals stay
# at mess hours for every crew member. The Java lottery rolls one integer in
# [0, crew_count) per crew member; ``roll <= count/20`` rides the night
# watch and ``roll == 0`` sleeps through hour 1 as well (the audit's
# 1.8c minority schedule).
CREW_NIGHT_WATCH_SCHEDULE = [
    "Sleep", "Work", "Work", "Work", "Work", "Work",
    "Work", "Work",
    MEAL_BREAKFAST,
    "Work", "Work", "Work", "Work",
    MEAL_LUNCH,
    "Work", "Work", "Work", "Work", "Work",
    MEAL_DINNER,
    "Sleep", "Sleep", "Sleep", "Sleep",
]

# Java parity: the minority branch fires for ``workOrSleep <= N/20``.
NIGHT_WATCH_DIVISOR = 20

# Meal-block token prefix shared by every schedule above.
MEAL_PREFIX = "Meal"


def rotate_watch_schedule(
    schedule: list[str], section: int, sections: int,
) -> list[str]:
    """The schedule as watch section ``section`` of ``sections``.

    A watchbill rotates the day's Work/Sleep/Free tokens by one share of the
    non-meal hours per section; ``Meal:*`` tokens stay pinned at their mess
    hours, as they are in the Java source where meals are universal. The
    rotation is over non-meal *positions*, so every variant keeps the
    template's token multiset and a section's work block lands in a different
    part of the day (section 0 is the template unchanged).
    """
    if sections <= 1:
        return list(schedule)
    non_meal = [
        h for h in range(len(schedule))
        if not str(schedule[h]).startswith(MEAL_PREFIX)
    ]
    if not non_meal:
        return list(schedule)
    shift = len(non_meal) * section // sections
    out = list(schedule)
    for i, h in enumerate(non_meal):
        out[h] = schedule[non_meal[(i - shift) % len(non_meal)]]
    return out


def _schedule_spec(cls_cfg: dict[str, Any]) -> dict[str, Any]:
    """The class's ``schedule`` block as a dict; list/str forms normalize."""
    spec = cls_cfg.get("schedule")
    if isinstance(spec, dict):
        return spec
    if isinstance(spec, list):
        return {"tokens": spec}
    if isinstance(spec, str):
        return {"template": spec}
    return {}


def _schedule_template(cls_cfg: dict[str, Any], role_group: str) -> list[str]:
    """The class's base schedule: inline tokens, named template, or defaults.

    Lookup order: ``schedule.tokens`` > ``schedule.template`` (a
    CLASS_SCHEDULES key) > ``class_id`` in CLASS_SCHEDULES > the role's
    generic schedule.
    """
    spec = _schedule_spec(cls_cfg)
    tokens = spec.get("tokens")
    if tokens:
        return list(tokens)
    default = CREW_SCHEDULE if role_group == ROLE_CREW else PASSENGER_SCHEDULE
    template = spec.get("template")
    if template:
        return list(CLASS_SCHEDULES.get(str(template), default))
    return list(CLASS_SCHEDULES.get(
        str(cls_cfg.get("class_id", "")), default,
    ))


def stagger_meal_seating(
    schedule: list[str], seating: int, seatings: int,
) -> list[str]:
    """The schedule as cohort ``seating`` of ``seatings`` successive sittings.

    A meal block of ``L`` hours served in ``S`` sittings is cut into
    seat-turns of ``max(L // S, 1)`` hours; cohort ``k`` sits for the
    ``k``-th turn, so at any hour one cohort is in the room and the venue's
    service window is the template block (extended only when the turns do
    not fit inside it). A turn that lands outside the block swaps places
    with the activity it displaces; vacated hours inside the block become
    ``Free``. With one sitting the schedule is unchanged. Hours wrap around
    the 24-hour day.
    """
    if seatings <= 1:
        return list(schedule)
    n = len(schedule)
    out = list(schedule)
    hour = 0
    while hour < n:
        activity = schedule[hour]
        if not activity.startswith(MEAL_PREFIX):
            hour += 1
            continue
        end = hour
        while end < n and schedule[end] == activity:
            end += 1
        block = set(range(hour, end))
        turn = max((end - hour) // seatings, 1)
        landing = [(hour + seating * turn + o) % n for o in range(turn)]
        displaced = [schedule[t] for t in landing if t not in block]
        for h in sorted(block - set(landing)):
            out[h] = displaced.pop(0) if displaced else "Free"
        for t in landing:
            out[t] = activity
        hour = end
    return out


# Lookup table: class_id → default schedule
CLASS_SCHEDULES: dict[str, list[str]] = {
    "passenger_general": PASSENGER_SCHEDULE,
    "passenger_family": PASSENGER_FAMILY_SCHEDULE,
    "passenger_elderly": PASSENGER_ELDERLY_SCHEDULE,
    "crew_general": CREW_SCHEDULE,
    "Hotel_Steward": CREW_SCHEDULE,
    "crew_medical": MEDICAL_CREW_SCHEDULE,
    "crew_engineering": ENGINEERING_CREW_SCHEDULE,
    "crew_galley": GALLEY_CREW_SCHEDULE,
    "crew_bridge": CREW_SCHEDULE,
}

# Default gender distribution
DEFAULT_GENDER_DISTRIBUTION: dict[str, float] = {
    "male": 0.50,
    "female": 0.50,
}


# ── Dose-response functions (from Person.java) ──────────────────────────

def infection_probability(dose: float) -> float:
    """P(inf) = 1 - (1 + dose/β)^{-α}.  (Person.java line 166)"""
    if dose <= 0:
        return 0.0
    return 1.0 - math.pow(1.0 + dose / BETA, -ALPHA)


def illness_probability(
    dose: float,
    eta: float = ETA,
    gamma: float = GAMMA,
) -> float:
    """P(ill) = 1 - (1 + η·dose)^{-γ}.  (Person.java line 193)"""
    if dose <= 0:
        return 0.0
    return 1.0 - math.pow(1.0 + eta * dose, -gamma)


def shedding_value(day_post_onset: int, is_symptomatic: bool) -> float:
    """Compute shedding as 10^(log10_rate - doseAdjustment).

    Curves are indexed from symptom onset. Clamps to the last day if the
    requested index is past the shedding curve length.
    (Person.java lines 321-332)
    """
    curve = SYMPTOMATIC_SHEDDING if is_symptomatic else ASYMPTOMATIC_SHEDDING
    idx = min(max(day_post_onset, 0), len(curve) - 1)
    return max(1.0, math.pow(10, curve[idx] - DOSE_ADJUSTMENT))


def ever_presented(inf: dict[str, Any]) -> bool:
    """Whether this infection ever presented symptomatically.

    The curve a host emits on is fixed at presentation, not re-chosen each
    epoch: a host whose illness has ended while it is still shedding reads the
    tail of the curve it started on, instead of switching onto the
    asymptomatic curve mid-course. The onset and illness clauses keep records
    built by paths that never set the flag on their original curve.
    """
    return (
        bool(inf.get("presented"))
        or inf.get("onset_time_infected") is not None
        or inf.get("illness") == IllnessStatus.SYMPTOMATIC
    )


def earliest_shed_epoch(
    inf: dict[str, Any], infection_epoch: int, presymptomatic_epochs: int,
    clock: Any, min_latent_epochs: int = 0,
) -> int | None:
    """First epoch this host could emit anything.

    Shedding opens ``presymptomatic_shedding_days`` before onset, bounded below
    by the acquisition epoch plus any declared post-infection eclipse/latent
    floor ``min_latent_epochs`` — a host cannot emit before it is infected or
    before intracellular replication reaches detectable respiratory shedding.
    """
    onset = inf.get("onset_time_infected")
    incubation = inf.get("incubation_days")
    if onset is not None:
        start = int(infection_epoch) + int(onset) - presymptomatic_epochs
    elif incubation is not None:
        start = (
            int(infection_epoch)
            + int(round(clock.epochs_for_days(float(incubation))))
            - presymptomatic_epochs
        )
    else:
        return None
    floor = int(infection_epoch) + max(0, int(min_latent_epochs))
    return max(floor, start)


def _passes_latent_floor(
    epochs_infected: int,
    profile: dict[str, Any],
    clock: SimClock,
) -> bool:
    """Return whether infection age has cleared any declared eclipse floor."""
    min_latent_days = float(profile.get("min_latent_days", 0.0))
    if min_latent_days <= 0.0:
        return True
    days_infected = clock.days_elapsed(epochs_infected)
    return days_infected >= min_latent_days


# ADV-121 / ADV-059: Externally sourced Puhach et al. 2022 (Nature Medicine
# 28:1491) viable-to-RNA sublinear scaling exponent (gamma = 0.2403 compresses
# Zhou's 122.857143x exhaled-RNA burst ratio to 3.1768x viable burst with
# non_burst_baseline = 0.9061x) and Gaussian-copula within-host correlation.
PUHACH_2022_VIABLE_EXPONENT: float = 0.2403
PUHACH_WITHIN_HOST_CORRELATION: float = 0.5


def _effective_burst_ratio(burst: Mapping[str, Any]) -> float:
    """Effective burst-to-baseline ratio after optional Puhach sublinear scaling."""
    ratio = float(burst["burst_to_baseline_ratio"])
    if not math.isfinite(ratio) or ratio <= 0.0:
        raise ValueError(
            f"burst_to_baseline_ratio must be finite and > 0, got {burst.get('burst_to_baseline_ratio')!r}",
        )
    gamma = float(burst.get("puhach_viable_exponent", 1.0))
    if not math.isfinite(gamma) or gamma < 0.0:
        raise ValueError(
            f"puhach_viable_exponent must be finite and >= 0, got {burst.get('puhach_viable_exponent')!r}",
        )
    return ratio if math.isclose(gamma, 1.0, rel_tol=0.0, abs_tol=1e-12) else (ratio ** gamma)


def resolve_viable_burst_summary(shape: Mapping[str, Any] | None) -> dict[str, Any]:
    """Return resolved episodic-burst and within-host-correlation parameters (ADV-121)."""
    if not isinstance(shape, Mapping):
        return {
            "has_episodic_burst": False,
            "within_host_correlation": 0.0,
        }
    corr = float(shape.get("within_host_correlation", 0.0) or 0.0)
    burst = shape.get("episodic_burst")
    if not isinstance(burst, Mapping) or not burst:
        return {
            "has_episodic_burst": False,
            "within_host_correlation": corr,
        }
    prob = float(burst["burst_probability"])
    raw_ratio = float(burst["burst_to_baseline_ratio"])
    gamma = float(burst.get("puhach_viable_exponent", 1.0))
    eff_ratio = _effective_burst_ratio(burst)
    baseline = 1.0 / (prob * eff_ratio + (1.0 - prob))
    peak = eff_ratio * baseline
    return {
        "has_episodic_burst": True,
        "burst_probability": prob,
        "raw_burst_to_baseline_ratio": raw_ratio,
        "puhach_viable_exponent": gamma,
        "effective_burst_to_baseline_ratio": eff_ratio,
        "non_burst_baseline": baseline,
        "burst_peak_multiplier": peak,
        "expected_burst_multiplier": prob * peak + (1.0 - prob) * baseline,
        "within_host_correlation": corr,
        "max_viable_day": burst.get("max_viable_day"),
    }


def episodic_burst_multiplier(
    shape: dict[str, Any],
    burst_uniform: float,
    day: int | None = None,
) -> float:
    """Mean-normalized per-positive-day episodic burst multiplier (ADV-059).

    When ``max_viable_day`` is declared on ``episodic_burst``, days strictly
    beyond that viable cutoff receive multiplier 1.0 (0.0% super-bursts on
    non-viable tail days) while preserving ``E[B] == 1.0000`` on every day.
    """
    burst = shape.get("episodic_burst")
    if not burst:
        return 1.0
    max_viable_day = burst.get("max_viable_day")
    if day is not None and max_viable_day is not None and int(day) > int(max_viable_day):
        return 1.0
    prob = float(burst["burst_probability"])
    ratio = _effective_burst_ratio(burst)
    baseline = 1.0 / (prob * ratio + (1.0 - prob))
    return (ratio * baseline) if burst_uniform < prob else baseline


DEFAULT_SHEDDING_MULTIPLIER_CAP_SIGMA: float = 2.5


def _clipped_lognormal_mean(sigma_log10: float, cap_sigma: float) -> float:
    """Exact arithmetic expectation of 10**(sigma_log10 * clip(Z, -c, c))."""
    if sigma_log10 <= 0.0:
        return 1.0
    a = sigma_log10 * math.log(10.0)
    if cap_sigma <= 0.0:
        return math.exp(0.5 * a * a)
    c = float(cap_sigma)
    inv_sqrt2 = 1.0 / math.sqrt(2.0)
    # Interior integral: exp(a^2/2) * (Phi(c - a) - Phi(-c - a))
    interior = math.exp(0.5 * a * a) * 0.5 * (
        math.erfc((a - c) * inv_sqrt2) - math.erfc((a + c) * inv_sqrt2)
    )
    tail_prob = 0.5 * math.erfc(c * inv_sqrt2)
    return interior + math.exp(a * c) * tail_prob + math.exp(-a * c) * tail_prob


def expected_shedding_multiplier(profile: dict[str, Any]) -> float:
    """Analytical E[M] of the host shedding multiplier for one pathogen profile."""
    variance = float(profile.get("shedding_variance_log10", 0.0))
    if variance > 0.0:
        # Mean-normalized clipped lognormal: E[M] == 1.0 by construction.
        return 1.0
    shape = profile.get("emission_shape")
    if isinstance(shape, dict) and shape.get("episodic_burst"):
        burst = shape["episodic_burst"]
        prob = float(burst["burst_probability"])
        ratio = _effective_burst_ratio(burst)
        baseline = 1.0 / (prob * ratio + (1.0 - prob))
        return prob * (ratio * baseline) + (1.0 - prob) * baseline
    return 1.0


def _draw_shedding_multiplier_entropy(
    rng: np.random.Generator,
    profile: dict[str, Any],
) -> tuple[float, float | None]:
    """Draw a mean-normalized, physically capped host shedding multiplier (ADV-044)."""
    variance = float(profile.get("shedding_variance_log10", 0.0))
    if variance > 0:
        z_raw = float(rng.normal(0.0, 1.0))
        cap_sigma = float(
            profile.get(
                "shedding_multiplier_cap_sigma",
                DEFAULT_SHEDDING_MULTIPLIER_CAP_SIGMA,
            ),
        )
        z_eff = max(-cap_sigma, min(cap_sigma, z_raw)) if cap_sigma > 0.0 else z_raw
        entropy = z_eff * variance
        mean_norm = _clipped_lognormal_mean(variance, cap_sigma)
        return (10.0**entropy) / mean_norm, entropy
    if profile.get("emission_shape"):
        # Preserve the single per-infection RNG draw used to seed the
        # zero-inflated occurrence and episodic-burst sequences without
        # imposing a persistent whole-course host multiplier.
        return 1.0, float(rng.random())
    return 1.0, None


def _initial_emission_shape_seed(
    rng: np.random.Generator | None,
    profile: dict[str, Any],
    pathogen_id: str,
    agent_id: int,
    epoch: int,
    time_infected: int,
    shedding_entropy: float | None,
) -> int | None:
    """Seed episodic shape occurrence without another simulation-RNG draw."""
    if rng is None or not profile.get("emission_shape"):
        return None
    if shedding_entropy is None:
        return None
    material = (
        f"{shedding_entropy!r}:{pathogen_id}:{agent_id}:"
        f"{epoch}:{time_infected}"
    )
    return zlib.crc32(material.encode("utf-8"))


def _draw_uniform_series(
    rng: np.random.Generator,
    n_rows: int,
    correlation: float,
) -> list[float]:
    """Draw ``n_rows`` Uniform(0,1) variates with optional Gaussian-copula correlation."""
    corr_val = float(correlation)
    if not math.isfinite(corr_val) or corr_val < 0.0 or corr_val > 1.0:
        raise ValueError(
            f"within_host_correlation must be finite and in [0.0, 1.0], got {correlation!r}",
        )
    if corr_val <= 0.0:
        return rng.random(n_rows).tolist()
    rho = min(corr_val, 0.999)
    z_host = float(rng.standard_normal())
    eps = rng.standard_normal(n_rows)
    w_host = math.sqrt(rho)
    w_day = math.sqrt(1.0 - rho)
    inv_sqrt2 = 1.0 / math.sqrt(2.0)
    return [
        0.5 * math.erfc(-(w_host * z_host + w_day * float(e)) * inv_sqrt2)
        for e in eps
    ]


def _write_emission_shape_state(
    infection: dict[str, Any],
    profile: dict[str, Any],
    emission_shape_seed: int | None,
) -> None:
    """Store the seeded daily occurrence and episodic-burst sequences (ADV-067)."""
    if emission_shape_seed is None:
        return
    infection["emission_shape_seed"] = emission_shape_seed
    shape = profile.get("emission_shape") or {}
    n_rows = len(shape.get("daily") or ())
    correlation = float(shape.get("within_host_correlation", 0.0) or 0.0)
    shape_rng = np.random.default_rng(emission_shape_seed)
    infection["emission_shape_occurrence"] = _draw_uniform_series(
        shape_rng, n_rows, correlation,
    )
    infection["emission_shape_burst"] = _draw_uniform_series(
        shape_rng, n_rows, correlation,
    )


def draw_shedding_multiplier(
    rng: np.random.Generator,
    profile: dict[str, Any],
) -> float:
    """Draw this infection's persistent host shedding multiplier.

    ``shedding_variance_log10`` is the σ of the normal in log10 space; median
    multiplier is 1.0. σ=0 (or absent) yields exactly 1.0.
    """
    return _draw_shedding_multiplier_entropy(rng, profile)[0]


# ── Co-resident strains ──────────────────────────────────────────────────

@dataclass
class StrainInfection:
    """One lineage residing in one host's infection of one pathogen.

    Same-pathogen co-infection needs a per-lineage clock and inoculum: a strain
    acquired on day four is at the start of its own shedding curve inside a host
    whose infection is four days old, and it clears on its own schedule.
    """

    strain_id: str
    time_infected: int
    acquired_particles: float
    acquired_particles_by_route: dict[str, float] = field(default_factory=dict)
    shedding_multiplier: float = 1.0
    incubation_modifier: float = 0.0
    infection_epoch: int = 0
    primary_course: bool = False
    emission_shape_occurrence: list[float] | None = None
    emission_shape_burst: list[float] | None = None


# ── Agent class ──────────────────────────────────────────────────────────

class KorkinAgent:
    """Single agent in the Korkin Lab infection-dynamics model.

    Attributes mirror the Java ``Person`` + ``Agent`` classes:
    - infection_status, illness_status, immune
    - shedding, acquired_particles, time_infected (epoch)
    - role (passenger/crew), home_zone, schedule
    - current_location (zone name)

    Multi-pathogen extensions:
    - infections: dict keyed by pathogen_id tracking per-pathogen state
    - susceptibility_multiplier: dict keyed by pathogen_id → scalar
    - secretor_negative_by_pathogen: dict keyed by pathogen_id → bool
    - microflora_disruption_status: scalar [0.0..1.0] indicating
      compromised native microbiome
    """

    __slots__ = (
        "agent_id", "role", "agent_class", "gender", "immune", "embarkation_immune_by_pathogen",
        "infection_status", "illness_status",
        "time_infected", "acquired_particles",
        "home_zone", "dining_zone", "work_zone", "free_zone",
        "current_location", "current_activity", "dwell_epochs", "schedule",
        "phase_jitter", "watch_section", "night_watch", "berth_group",
        # Ship-function crew-sustenance channel: accumulated deficit from
        # degraded crew-served functions, read by the wear-fatigue arm.
        "sustenance_deficit",
        # Multi-pathogen extensions
        "infections", "susceptibility_multiplier",
        "secretor_negative_by_pathogen",
        "dose_response_susceptibility",
        "frailty_multiplier", "cumulative_exposure",
        "cumulative_exposure_by_route", "cumulative_supply_exposure",
        "hand_load_by_pathogen", "hand_strain_by_pathogen",
        "hand_source_agent_by_pathogen",
        "hand_inactivation_rate_by_pathogen",
        "hand_carriage_propensity_by_pathogen",
        "hand_practice_by_pathogen", "hand_wet_transfer_by_pathogen",
        "hand_protected_load_by_pathogen", "hand_self_pool_by_pathogen",
        "hand_protected_pending_by_pathogen",
        "hand_sequester_capacity_by_pathogen",
        "emesis_episode_schedule_by_pathogen",
        "emesis_titre_gec_per_ml_by_pathogen",
        "emesis_censored_below_lod_by_pathogen",
        "emesis_deposition_records_by_pathogen",
        "microflora_disruption_status",
        # Chronic disease extensions
        "chronic_disease_ids", "chronic_pathogen_mods",
        "chronic_wearable_response_scale",
        # Chronic norovirus shedding: per-pathogen duration for hosts drawn as
        # chronic shedders at initialization
        "chronic_shedding_duration_by_pathogen",
        # What the manifest gave this host: vaccination and antiviral status
        "pharma_by_pathogen",
        # What the operator's non-pharmaceutical measures do to this host's
        # incoming dose, by route, and which measures reached it
        "dose_reduction_multipliers", "npi_measures",
        "shedding_multiplier", "cabin_mate_ids", "ashore", "meal_seating",
        "dining_party_ids", "dining_table_index", "departure_epoch",
        "party_id", "party_member_ids", "caregiver_report_due_epoch",
        # Variant surveillance: genotype standing immunity was raised against
        "prior_genotypes", "immune_history",
        # Host biology read by the incubation distribution
        "age_band", "immunocompromised",
        # Shared epoch/day conversion; every day-valued comparison goes through it
        "clock",
        # SHIP-RHYTHM-02: None = rhythm layer off (baseline emesis path);
        # bool = post-prandial hazard-window flag for the current epoch.
        "_rhythm_post_prandial", "_rhythm_confinement_overrode",
        # PPE wear-fatigue channel (ship_function_capacity_spec §7): wear
        # hours per declared type, the declared-source fatigue accumulator,
        # the §5 repair-labor hook, and the endogenous-condition record.
        "ppe_wear_hours_by_type", "fatigue_score", "ppe_dexterity_impairment",
        "ppe_condition_ids", "ppe_fatigue_refused", "ppe_symptomatic_active",
        # Environmental-hazard arm (spec §8): presentation flag and the
        # per-hazard first-crossing epoch record.
        "hazard_symptomatic_active", "hazard_onset_epochs",
        "_cached_sorted_cabin_mates", "_cached_sorted_dining_party",
    )

    def __init__(
        self,
        agent_id: int,
        role: str,
        immune: bool,
        home_zone: str,
        dining_zone: str,
        work_zone: str,
        free_zone: str,
        schedule: list[str],
        agent_class: str = "",
        gender: str = "unknown",
    ) -> None:
        self.agent_id = agent_id
        self.role = role
        self.agent_class = agent_class or role
        self.gender = gender
        self.immune = immune
        # Pathogen-scoped embarkation immunity (ADV-147): entries override the
        # legacy scalar ``self.immune`` for the named pathogen so disabling or
        # clearing embarkation immunity on one pathogen never bleeds onto any
        # co-circulating pathogen.
        self.embarkation_immune_by_pathogen: dict[str, bool] = {}
        self.infection_status = InfectionStatus.IMMUNE if immune else InfectionStatus.SUSCEPTIBLE
        self.illness_status = IllnessStatus.NOT_ILL
        # Host biology conditioning the incubation draw. Populated by the
        # population builders that know it; neutral (no effect) when they don't.
        self.age_band: str = ""
        self.immunocompromised: bool = False
        self.time_infected: int | None = None
        self.acquired_particles: float = 0.0
        # One shared instance per run, assigned by the engine. Legacy by default
        # so an agent built outside a simulation behaves as it always did.
        self.clock: SimClock = LEGACY_CLOCK
        self.home_zone = home_zone
        self.dining_zone = dining_zone
        self.work_zone = work_zone
        self.free_zone = free_zone
        self.current_location = home_zone
        # The schedule token that placed this agent at ``current_location``,
        # recorded by the engine at placement so that anything reading the
        # agent's activity reads the hour it was placed for, not an hour it
        # re-derives from an epoch counter of its own. Empty until placed.
        self.current_activity: str = ""
        # Whole epochs this agent has already spent in the same place doing
        # the same thing before the current one: 0 on arrival, so a visit's
        # dwell time is ``dwell_epochs`` epochs at the start of an epoch.
        self.dwell_epochs: int = 0
        self.schedule = list(schedule)
        # Which of the dining venue's successive cohorts this agent eats with.
        self.meal_seating: int = 0
        # Persistent per-agent schedule phase offset in hours — the Java
        # ``randomness`` field, drawn once at spawn rather than per epoch.
        # Applied to the schedule lookup under every clock mode.
        self.phase_jitter: float = 0.0
        # Which of the class's watch sections this agent stands (0 when the
        # class runs no watchbill).
        self.watch_section: int = 0
        # Whether this agent rides the Java minority night-watch schedule.
        self.night_watch: bool = False
        # Which berthing pool this agent draws cabin-mates from; defaults to
        # its own class, so undeclared groups behave exactly as before.
        self.berth_group: str = ""
        # Accumulated hunger/dehydration from degraded crew-served functions
        # (ship_functions crew_sustenance feedback): an input register the
        # wear-fatigue accumulator reads. Untouched at 0.0.
        self.sustenance_deficit: float = 0.0

        # Multi-pathogen co-infection tracking:
        # {pathogen_id: {"status": InfectionStatus, "illness": IllnessStatus,
        #   "time_infected": int|None, "acquired_particles": float}}
        self.infections: dict[str, dict[str, Any]] = {}

        # Per-pathogen susceptibility scaling (higher = more vulnerable)
        self.susceptibility_multiplier: dict[str, float] = {}
        # Whether this host drew the secretor-negative (FUT2) phenotype, per
        # pathogen. Kept explicit so host genetics stay inspectable rather than
        # being implicit in a susceptibility float.
        self.secretor_negative_by_pathogen: dict[str, bool] = {}
        # Persistent beta-Poisson host mixing variable, drawn lazily per pathogen.
        self.dose_response_susceptibility: dict[str, float] = {}
        # Declared continuous frailty multiplier on the infection hazard,
        # drawn lazily per pathogen on the engine's dedicated frailty
        # stream (FRAILTY-V1); empty under shipped behaviour.
        self.frailty_multiplier: dict[str, float] = {}
        # Effective dose accumulated during the current infection challenge.
        self.cumulative_exposure: dict[str, float] = {}
        # Effective dose accumulated by route during the current challenge.
        self.cumulative_exposure_by_route: dict[str, dict[str, float]] = {}
        # Effective dose credited by supply-chain common-source pans
        # during the current challenge (a subset of cumulative_exposure;
        # feeds the "supply_chain" channel of reported_cases_by_channel).
        self.cumulative_supply_exposure: dict[str, float] = {}
        # Copies carried on each hand, keyed by pathogen.
        self.hand_load_by_pathogen: dict[str, float] = {}
        # Lineage of the hand load when it did not come from this host's own
        # shedding (fomite/hand-contact pickup). Single-id bookkeeping for the
        # carrier-redeposit arm; mixtures resolve to UNRESOLVED_STRAIN.
        self.hand_strain_by_pathogen: dict[str, str] = {}
        # Originating infected host id for passive hand-carried mass.
        self.hand_source_agent_by_pathogen: dict[str, int] = {}
        # Per-host/pathogen hand inactivation draws, sampled lazily.
        self.hand_inactivation_rate_by_pathogen: dict[str, float] = {}
        # Per-host/pathogen hand-carriage propensity, drawn once per infection.
        self.hand_carriage_propensity_by_pathogen: dict[str, float] = {}
        # Per-host/pathogen hygiene-practice traits (wash compliance, routine
        # washes/day, self-contact ticks/h), drawn lazily under the
        # hygiene_cycle reservoir arm.
        self.hand_practice_by_pathogen: dict[str, dict[str, float]] = {}
        # Per-epoch wet/dry deposit-side transfer blend under hygiene_cycle.
        self.hand_wet_transfer_by_pathogen: dict[str, float] = {}
        # Wash-resistant compartment under hygiene_cycle: copies sequestered
        # in sites washes cannot reach (subungual folds, creases). The
        # recorded hand_load is accessible + protected.
        self.hand_protected_load_by_pathogen: dict[str, float] = {}
        # Queued sequester draws settling into the protected compartment
        # over the per-infection timescale (McNeil 2001 day-scale
        # accretion); not yet rinse-visible.
        self.hand_protected_pending_by_pathogen: dict[str, float] = {}
        # Per-(host, pathogen) protected-compartment capacity under
        # hand_sequester_fill=any_load (EXTERNAL-SEQUESTER): the total
        # room the compartment offers externally acquired load, drawn
        # lazily from the shipped sequester band.
        self.hand_sequester_capacity_by_pathogen: dict[str, float] = {}
        # Mass this host deposited on its own environment (own cabin
        # compartment / home zone), feeding the routine self-contact ticks.
        self.hand_self_pool_by_pathogen: dict[str, float] = {}
        # Elapsed days since onset, drawn once for each symptomatic illness.
        self.emesis_episode_schedule_by_pathogen: dict[str, list[float]] = {}
        # Per-illness emesis titre (GEC/mL) drawn once with the schedule, and
        # whether the illness sits below the assay LOD -- a censored interval,
        # not a zero.
        self.emesis_titre_gec_per_ml_by_pathogen: dict[str, float] = {}
        self.emesis_censored_below_lod_by_pathogen: dict[str, bool] = {}
        self.emesis_deposition_records_by_pathogen: dict[
            str, list[dict[str, Any]]
        ] = {}

        # Microflora disruption scalar [0.0 = healthy, 1.0 = fully disrupted]
        self.microflora_disruption_status: float = 0.0

        # Chronic disease state (static, assigned at initialization)
        self.chronic_disease_ids: list[str] = []
        # Resolved per-pathogen modifiers from chronic diseases:
        # {pathogen_id: {"susceptibility_multiplier", "severity_multiplier",
        #   "recovery_day_extension", "illness_probability_boost"}}
        self.chronic_pathogen_mods: dict[str, dict[str, float]] = {}
        # Aggregate wearable infection response scale from chronic diseases
        self.chronic_wearable_response_scale: float = 1.0
        # Chronic shedding duration in days from onset, per pathogen, assigned
        # at initialization to immunocompromised hosts drawn as chronic
        # shedders. Empty for every other host.
        self.chronic_shedding_duration_by_pathogen: dict[str, float] = {}
        # Per-pathogen vaccination and antiviral status drawn from the
        # manifest at initialization. Kept off susceptibility_multiplier's
        # books as a record so a run can report who was covered, not only
        # what their susceptibility ended up being.
        self.pharma_by_pathogen: dict[str, dict[str, Any]] = {}
        # Empty means no measure reaches this host, so every route's dose
        # arrives unreduced; see engines/non_pharmaceutical_interventions.py.
        self.dose_reduction_multipliers: dict[str, float] = {}
        self.npi_measures: tuple[str, ...] = ()

        # Legacy single-pathogen shedding host factor (also mirrored on first infection)
        self.shedding_multiplier: float = 1.0
        # Cabin-mate agent IDs sharing the same stateroom (mega_cruise_5000)
        self.cabin_mate_ids: frozenset[int] = frozenset()
        # The other diners seated at this host's table in its own dining venue,
        # empty in a venue whose service is not seated at a fixed table (a
        # buffet) and for anyone with no seat there (staff on shift).
        self.dining_party_ids: frozenset[int] = frozenset()
        self._cached_sorted_cabin_mates: tuple[Any, int, list[int]] | None = None
        self._cached_sorted_dining_party: tuple[Any, int, list[int]] | None = None
        # Which table of its sitting this host is seated at, counted from the
        # order the venue's diners are dealt, and -1 where it has no seat.
        # Declared adjacency, not a distance: consecutive indices are the
        # neighbouring tables the dining record's second ring is measured over.
        self.dining_table_index: int = -1
        # Travelling-party identity: one booking, which may span several
        # contiguous staterooms (multi-cabin families). -1 / empty for crew,
        # who berth as colleagues rather than as a travelling party.
        self.party_id: int = -1
        self.party_member_ids: frozenset[int] = frozenset()
        # NORO-CAREGIVER-01: epoch a caregiver response first drew the
        # report propensity for this illness, else None. Read once by the
        # syndromic pass and cleared.
        self.caregiver_report_due_epoch: int | None = None
        # Voyage layer: passenger ashore during port/disembark windows
        self.ashore: bool = False
        # Epoch the host leaves the ship for the rest of the run; ``None``
        # means aboard for the whole run
        self.departure_epoch: int | None = None
        # SHIP-RHYTHM-02: set each epoch by the rhythm layer when enabled;
        # left None under the labelled baseline so the emesis gate is inert.
        self._rhythm_post_prandial: bool | None = None

        # PPE wear-fatigue channel (ship_function_capacity_spec §7), all
        # inert while ``ppe_fatigue.enabled`` is false: wear-hours accrue per
        # declared registry type only for covered hosts, ``fatigue_score``
        # sums declared per-epoch contributions (PPE wear here, the
        # crew-sustenance deficit when its writer lands — read
        # presence-guarded there, never defined here),
        # ``ppe_dexterity_impairment`` is the share of effective watch-hours
        # lost to manual-work impairment for §5's repair-labor read, and
        # ``ppe_condition_ids`` holds endogenous sequelae already onset.
        self.ppe_wear_hours_by_type: dict[str, float] = {}
        self.fatigue_score: float = 0.0
        self.ppe_dexterity_impairment: float = 0.0
        self.ppe_condition_ids: set[str] = set()
        self.ppe_fatigue_refused: bool = False
        # Endogenous (non-infectious) symptomatic state — an occlusion
        # dermatitis or sinonasal complaint the infection records cannot
        # own. Read alongside illness_status at export only, so the natural
        # history loops can never clear it and the shedding path never
        # mistakes it for a symptomatic infection.
        self.ppe_symptomatic_active: bool = False

        # Environmental-hazard presentation (ship_function_capacity_spec §8):
        # the same endogenous-presentation contract as ppe_symptomatic_active
        # — set by the cumulative-toxicity arm at its threshold crossing,
        # never cleared by the natural-history loops, and never read by the
        # shedding path. hazard_onset_epochs records the first crossing epoch
        # per hazard for audit; a host carries both keys only while a hazard
        # declaration enabled the arm.
        self.hazard_symptomatic_active: bool = False
        self.hazard_onset_epochs: dict[str, int] = {}

        # {pathogen_id: genotype} the agent's pre-existing immunity was raised
        # against; empty unless variant surveillance is on
        self.prior_genotypes: dict[str, str] = {}

        # Every resolved exposure, appended as each lineage clears; empty unless
        # variant surveillance is on
        self.immune_history: list[ImmuneRecord] = []

    @property
    def days_post_infection(self) -> int:
        """Days since infection (0-indexed).  -1 if not infected.

        ``time_infected`` counts epochs; this is that count read in days through
        the run's clock, which is the only place the two units meet.
        """
        if self.time_infected is None:
            return -1
        return self.clock.day_index(self.time_infected)

    def is_embarkation_immune(self, pathogen_id: str | None = None) -> bool:
        """Whether this host carries sterile embarkation immunity to ``pathogen_id``."""
        if (
            pathogen_id is not None
            and pathogen_id in self.embarkation_immune_by_pathogen
        ):
            return bool(self.embarkation_immune_by_pathogen[pathogen_id])
        return bool(self.immune)

    def set_pathogen_embarkation_immunity(
        self, pathogen_id: str, immune: bool,
    ) -> None:
        """Set sterile embarkation immunity for one pathogen without cross-bleed."""
        self.embarkation_immune_by_pathogen[pathogen_id] = bool(immune)

    def clear_pathogen_embarkation_immunity(self, pathogen_id: str) -> None:
        """Clear sterile embarkation immunity for one pathogen only (ADV-147)."""
        self.embarkation_immune_by_pathogen[pathogen_id] = False

    @property
    def is_infected(self) -> bool:
        return self.infection_status == InfectionStatus.INFECTED

    @property
    def is_symptomatic(self) -> bool:
        return self.illness_status == IllnessStatus.SYMPTOMATIC

    @property
    def is_recovered(self) -> bool:
        return self.infection_status == InfectionStatus.RECOVERED

    def has_departed(self, epoch: int) -> bool:
        """Whether the host has left the ship for the rest of the run.

        ``departure_epoch`` is the first epoch the host is no longer aboard;
        ``None`` means the host never departs.
        """
        return self.departure_epoch is not None and epoch >= self.departure_epoch

    @property
    def current_shedding(self) -> float:
        """Active legacy shedding value, with no presymptomatic window.

        The legacy property has no pathogen profile to supply a
        presymptomatic window, so its empty profile intentionally means
        shedding begins at virtual or realized onset.
        """
        if not self.is_infected:
            return 0.0
        if self.time_infected is None:
            return 0.0
        infection = next(iter(self.infections.values()), {})
        days_since_onset, curve_index = self._shedding_age(
            self.time_infected, infection, {}, self.clock,
        )
        if days_since_onset < 0.0:
            return 0.0
        return (
            self.clock.amount_per_epoch(
                shedding_value(curve_index, self.is_symptomatic),
            )
            * self.shedding_multiplier
        )

    def get_location_for_hour(
        self,
        hour: int,
        randomness: float = 0.0,
        *,
        rng: np.random.Generator | None = None,
        dining_catalog: list[dict[str, Any]] | None = None,
        free_catalog: list[dict[str, Any]] | None = None,
        agent_behavior: dict[str, Any] | None = None,
        free_zone_allowed: bool = True,
    ) -> str:
        """Determine where this agent should be at the given hour.

        Mirrors Agent.getProjectedDestination() in the Java source.
        Optional dining/free rotation uses engine RNG + zone catalog.
        """
        activity = self.scheduled_token(hour, randomness)
        if activity == "Sleep":
            return self.home_zone
        if activity.startswith("Meal"):
            return self._resolve_dining_location(
                activity,
                rng=rng,
                dining_catalog=dining_catalog,
                agent_behavior=agent_behavior,
            )
        if activity == "Free":
            return self._resolve_free_location(
                rng=rng,
                free_catalog=free_catalog,
                agent_behavior=agent_behavior,
                free_zone_allowed=free_zone_allowed,
            )
        if activity == "Work":
            return self.work_zone
        return self.home_zone

    def scheduled_token(self, hour: int, randomness: float = 0.0) -> str:
        """The schedule token that governs this agent at *hour* (with jitter)."""
        if not self.schedule:
            return ""
        adjusted_hour = int((hour + randomness + 24.0) % 24.0)
        return str(self.schedule[adjusted_hour % len(self.schedule)])

    def _meal_type_for_activity(self, activity: str) -> str:
        if "Breakfast" in activity:
            return "breakfast"
        if "Lunch" in activity:
            return "lunch"
        if "Dinner" in activity:
            return "dinner"
        return "lunch"

    def _resolve_dining_location(
        self,
        activity: str,
        *,
        rng: np.random.Generator | None,
        dining_catalog: list[dict[str, Any]] | None,
        agent_behavior: dict[str, Any] | None,
    ) -> str:
        behavior = agent_behavior or {}
        meal_preview = self._meal_type_for_activity(activity)
        p_rotate = self._rotation_probability(behavior, meal_preview)
        if (
            rng is None
            or not dining_catalog
            or p_rotate <= 0.0
            or rng.random() >= p_rotate
        ):
            return self.dining_zone

        meal_weights = self._rotation_meal_weights(behavior, meal_preview)
        candidates, weights = self._dining_rotation_candidates(
            dining_catalog, meal_weights,
        )

        if not candidates:
            return self.dining_zone
        total = sum(weights)
        probs = [w / total for w in weights]
        return str(rng.choice(candidates, p=probs))

    def _rotation_probability(
        self,
        behavior: dict[str, Any],
        meal_preview: str,
    ) -> float:
        """Dining rotation propensity, scaled by the voyage demand multiplier."""
        p_rotate = float(behavior.get("dining_rotation_probability", 0.0) or 0.0)
        # Voyage dining-demand multiplier scales rotation propensity (port lunch drop).
        dining_demand = behavior.get("_voyage_dining_multiplier") or {}
        if isinstance(dining_demand, dict) and meal_preview in dining_demand:
            p_rotate *= float(dining_demand[meal_preview])
        elif isinstance(dining_demand, (int, float)):
            p_rotate *= float(dining_demand)
        return p_rotate

    def _rotation_meal_weights(
        self,
        behavior: dict[str, Any],
        meal: str,
    ) -> dict[str, float]:
        """Service-type weights for the meal; crew always keep crew_mess."""
        meal_weights = (behavior.get("dining_meal_weights") or {}).get(meal) or {}
        # Crew prefer crew_mess venues when rotating.
        if self.role == "crew" and not meal_weights:
            meal_weights = {"crew_mess": 1.0}
        elif self.role == "crew":
            meal_weights = {**meal_weights, "crew_mess": max(
                float(meal_weights.get("crew_mess", 0.0)), 0.5,
            )}
        return meal_weights

    def _dining_rotation_candidates(
        self,
        dining_catalog: list[dict[str, Any]],
        meal_weights: dict[str, float],
    ) -> tuple[list[str], list[float]]:
        """Eligible venues on this role's side of the line, capacity-weighted."""
        candidates: list[str] = []
        weights: list[float] = []
        allowed = (
            CREW_DINING_SERVICE_TYPES if self.role == "crew"
            else PASSENGER_DINING_SERVICE_TYPES
        )
        for entry in dining_catalog:
            name = str(entry["name"])
            stype = str(entry.get("service_type") or "mdr")
            if stype not in allowed:
                continue
            cap = entry.get("max_occupancy")
            try:
                capacity = float(cap) if cap is not None else 100.0
            except (TypeError, ValueError):
                capacity = 100.0
            type_w = float(meal_weights.get(stype, 0.0))
            if type_w <= 0.0 and stype not in meal_weights:
                # Unknown service types: small residual weight so rotation works
                type_w = 0.05
            if type_w <= 0.0:
                continue
            candidates.append(name)
            weights.append(max(capacity, 1.0) * type_w)
        return candidates, weights

    def _resolve_free_location(
        self,
        *,
        rng: np.random.Generator | None,
        free_catalog: list[dict[str, Any]] | None,
        agent_behavior: dict[str, Any] | None,
        free_zone_allowed: bool = True,
    ) -> str:
        fallback = self.free_zone
        if not free_zone_allowed and free_catalog:
            fallback = str(free_catalog[self.agent_id % len(free_catalog)]["name"])
        behavior = agent_behavior or {}
        p_rotate = float(behavior.get("free_zone_rotation_probability", 0.0) or 0.0)
        if (
            rng is None
            or not free_catalog
            or p_rotate <= 0.0
            or rng.random() >= p_rotate
        ):
            return fallback
        return weighted_zone_choice(free_catalog, rng) or fallback

    def init_pathogen_susceptibility(
        self, pathogen_id: str, base_susceptibility: float = 1.0,
    ) -> None:
        """Set default susceptibility for a pathogen if not already set."""
        if pathogen_id not in self.susceptibility_multiplier:
            self.susceptibility_multiplier[pathogen_id] = base_susceptibility

    def infect_with_pathogen(
        self,
        pathogen_id: str,
        dose: float,
        epoch: int,
        *,
        time_infected: int = 0,
        rng: np.random.Generator | None = None,
        profile: dict[str, Any] | None = None,
        strain_id: str | None = None,
        strain_phenotype: Phenotype | None = None,
        acquired_particles_by_route: dict[str, float] | None = None,
    ) -> None:
        """Record co-infection for a specific pathogen.

        ``time_infected`` is the infection's age in **epochs** at assignment;
        the day-valued ``initial_time_infected`` profile field is converted
        through the run's clock by the seeding caller. Transmission events use
        the default 0.

        When ``rng`` and ``profile`` are supplied, draws a persistent
        ``shedding_multiplier`` from ``profile['shedding_variance_log10']``.

        ``strain_id`` is the resident strain when variant surveillance is on,
        and ``None`` otherwise; it is the strain actually acquired, since
        mutation is drawn elsewhere. ``strain_phenotype`` caches that strain's
        heritable effects on the infection record, so the epoch loop and the
        shedding read need no registry of their own.
        """
        if time_infected < 0:
            raise ValueError(f"time_infected must be non-negative, got {time_infected}")
        self.emesis_episode_schedule_by_pathogen.pop(pathogen_id, None)
        self.emesis_titre_gec_per_ml_by_pathogen.pop(pathogen_id, None)
        self.emesis_censored_below_lod_by_pathogen.pop(pathogen_id, None)
        self.emesis_deposition_records_by_pathogen.pop(pathogen_id, None)
        self.hand_carriage_propensity_by_pathogen.pop(pathogen_id, None)
        self.hand_practice_by_pathogen.pop(pathogen_id, None)
        self.hand_wet_transfer_by_pathogen.pop(pathogen_id, None)
        self.hand_protected_load_by_pathogen.pop(pathogen_id, None)
        self.hand_protected_pending_by_pathogen.pop(pathogen_id, None)
        self.hand_sequester_capacity_by_pathogen.pop(pathogen_id, None)
        self.hand_self_pool_by_pathogen.pop(pathogen_id, None)
        shedding_mult = 1.0
        shedding_entropy = None
        if rng is not None:
            shedding_mult, shedding_entropy = _draw_shedding_multiplier_entropy(
                rng, profile or {},
            )
        emission_shape_seed = _initial_emission_shape_seed(
            rng, profile or {}, pathogen_id, self.agent_id, epoch,
            time_infected, shedding_entropy,
        )
        prior = self.infections.get(pathogen_id)
        self.infections[pathogen_id] = {
            "status": InfectionStatus.INFECTED,
            "illness": IllnessStatus.NOT_ILL,
            "time_infected": time_infected,
            "acquired_particles": dose,
            "acquired_particles_by_route": dict(acquired_particles_by_route or {}),
            "infection_epoch": epoch,
            # Installation epoch is not acquisition epoch for imported cases:
            # subtract the represented age at assignment so preboarding
            # infections carry a negative absolute acquisition epoch.
            "acquisition_epoch": int(epoch) - int(time_infected),
            "first_infection_epoch": (
                prior.get("first_infection_epoch", prior["infection_epoch"])
                if prior else epoch
            ),
            "episode": prior.get("episode", 1) + 1 if prior else 1,
            "episode_epochs": (
                [*prior.get("episode_epochs", [prior["infection_epoch"]]), epoch]
                if prior else [epoch]
            ),
            "shedding_multiplier": shedding_mult,
        }
        _write_emission_shape_state(
            self.infections[pathogen_id], profile or {}, emission_shape_seed,
        )
        # A chronic shedder carries its own infectious period, so the record
        # states the duration this host will shed for and the clearance seam
        # reads the record before the profile.
        chronic_days = self.get_chronic_shedding_duration(pathogen_id)
        if chronic_days is not None:
            self.infections[pathogen_id]["shedding_duration_days"] = chronic_days
        if strain_id is not None:
            self._write_strain(pathogen_id, strain_id, strain_phenotype)
        # The agent-level fields follow the records: any episode that starts
        # while they show no active infection reopens them, so a second episode
        # is visible in the legacy channel instead of being hidden behind the
        # first one's RECOVERED.
        if self.infection_status != InfectionStatus.INFECTED:
            self.infection_status = InfectionStatus.INFECTED
            self.illness_status = IllnessStatus.NOT_ILL
            self.time_infected = time_infected
            self.acquired_particles = dose
            self.shedding_multiplier = shedding_mult

    def superinfect_with_strain(
        self,
        pathogen_id: str,
        strain_id: str,
        dose: float,
        epoch: int,
        *,
        phenotype: Phenotype | None = None,
        acquired_particles_by_route: dict[str, float] | None = None,
    ) -> bool:
        """Add a co-resident strain to an existing infection of one pathogen.

        The host's illness clock, cumulative dose, and pathogen-level status are
        already running and are left alone: superinfection adds a lineage, it
        does not restart the infection. A strain already resident simply takes
        on the extra inoculum, which is what reinfection by the same lineage
        amounts to. Returns True when a new lineage established.
        """
        residents = self.resident_strains(pathogen_id)
        if not residents:
            return False
        resident = residents.get(strain_id)
        if resident is not None:
            resident.acquired_particles += dose
            return False
        pheno = phenotype or Phenotype()
        residents[strain_id] = StrainInfection(
            strain_id=strain_id,
            time_infected=0,
            acquired_particles=dose,
            acquired_particles_by_route=dict(acquired_particles_by_route or {}),
            shedding_multiplier=pheno.shedding_multiplier,
            incubation_modifier=pheno.incubation_modifier,
            infection_epoch=epoch,
        )
        return True

    def resident_strains(self, pathogen_id: str) -> dict[str, StrainInfection]:
        """Lineages co-residing in an active infection, keyed by strain id.

        Empty for an untracked infection, which is how a consumer tells one
        unnamed infection from one named lineage.
        """
        inf = self.infections.get(pathogen_id)
        if inf is None or inf["status"] != InfectionStatus.INFECTED:
            return {}
        residents = inf.get("strains")
        return residents if isinstance(residents, dict) else {}

    def advance_resident_strains(
        self,
        pathogen_id: str,
        shedding_clearance_day: float,
        cleared: list[str] | None = None,
        shedding_clearance_by_strain: dict[str, float] | None = None,
        preserve_primary_course: bool = False,
    ) -> int:
        """Age each resident lineage by an epoch and clear those done shedding.

        The threshold is the host's total infectious course in days:
        incubation/onset plus the shedding duration, which outlasts the illness
        whenever the profile says it does. The lineage counter is in epochs,
        and the run's clock converts between them. Returns the number still
        resident, so the caller can hold the pathogen-level infection open
        until the last lineage clears. Ids of the lineages that cleared this
        call are appended to ``cleared`` when given, since each one is an
        exposure the host now has immune memory of.
        """
        residents = self.resident_strains(pathogen_id)
        for strain_id, resident in tuple(residents.items()):
            resident.time_infected += 1
            clearance_day = shedding_clearance_day
            if shedding_clearance_by_strain is not None:
                clearance_day = float(
                    shedding_clearance_by_strain.get(
                        strain_id, shedding_clearance_day,
                    ),
                )
            if (
                self.clock.days_elapsed(resident.time_infected)
                >= clearance_day
            ):
                del residents[strain_id]
                if cleared is not None:
                    cleared.append(strain_id)
        if residents:
            self._promote_primary_strain(
                pathogen_id, residents,
                preserve_primary_course=preserve_primary_course,
            )
        return len(residents)

    def _promote_primary_strain(
        self,
        pathogen_id: str,
        residents: dict[str, StrainInfection],
        *,
        preserve_primary_course: bool = False,
    ) -> None:
        """Hand the pathogen-level strain fields to a surviving lineage.

        The primary lineage can clear while a later superinfecting one is still
        resident, and the pathogen-level record has to keep naming something
        that is actually there. The longest-resident survivor takes over.
        """
        inf = self.infections[pathogen_id]
        if inf.get("strain_id") in residents:
            return
        heir = min(residents.values(), key=lambda r: r.infection_epoch)
        inf["strain_id"] = heir.strain_id
        inf["strain_shedding_multiplier"] = heir.shedding_multiplier
        if not preserve_primary_course:
            inf["strain_incubation_modifier"] = heir.incubation_modifier

    def is_infected_with(self, pathogen_id: str) -> bool:
        """Check if agent is infected with a specific pathogen."""
        inf = self.infections.get(pathogen_id)
        if inf is None:
            return False
        return inf["status"] == InfectionStatus.INFECTED

    def record_immunity(self, record: ImmuneRecord) -> None:
        """Remember one resolved exposure.

        A repeat of a genotype already recorded is still appended: exposure count
        and timing are what a serology or reinfection analysis reads, and
        protection is computed over the distinct genotypes anyway.
        """
        self.immune_history.append(record)

    def immune_genotypes(self, pathogen_id: str) -> tuple[str, ...]:
        """Distinct genotypes this host has immune memory of, in first-seen order."""
        seen: dict[str, None] = {}
        for record in self.immune_history:
            if record.pathogen_id == pathogen_id and record.genotype:
                seen.setdefault(record.genotype, None)
        return tuple(seen)

    def strain_id_for(self, pathogen_id: str) -> str | None:
        """Primary strain of an infection, or ``None`` if untracked.

        The primary lineage is the one that started (or now carries) this
        infection; ``resident_strains`` is the co-infection-aware view.
        """
        inf = self.infections.get(pathogen_id)
        if inf is None:
            return None
        strain_id = inf.get("strain_id")
        return None if strain_id is None else str(strain_id)

    def assign_strain(
        self,
        pathogen_id: str,
        strain_id: str,
        phenotype: Phenotype | None = None,
    ) -> None:
        """Attach a strain, and its heritable effects, to an infection record.

        Used for seeded infections, which are created before any strain exists,
        and after a within-host mutation replaces the resident strain.
        """
        if pathogen_id not in self.infections:
            raise KeyError(f"agent {self.agent_id} has no {pathogen_id} infection")
        self._write_strain(pathogen_id, strain_id, phenotype)

    def replace_strain(
        self,
        pathogen_id: str,
        old_strain_id: str,
        new_strain_id: str,
        phenotype: Phenotype | None = None,
    ) -> None:
        """Substitute one resident lineage for its descendant, clock intact.

        A within-host mutation happens inside an infection already under way, so
        the resident's day post-infection and inoculum carry over to the child
        instead of resetting.
        """
        residents = self.resident_strains(pathogen_id)
        resident = residents.pop(old_strain_id, None)
        if resident is None:
            return
        pheno = phenotype or Phenotype()
        residents[new_strain_id] = StrainInfection(
            strain_id=new_strain_id,
            time_infected=resident.time_infected,
            acquired_particles=resident.acquired_particles,
            acquired_particles_by_route=dict(resident.acquired_particles_by_route),
            shedding_multiplier=pheno.shedding_multiplier,
            incubation_modifier=pheno.incubation_modifier,
            infection_epoch=resident.infection_epoch,
            primary_course=resident.primary_course,
        )
        inf = self.infections[pathogen_id]
        if inf.get("strain_id") == old_strain_id:
            inf["strain_id"] = new_strain_id
            inf["strain_shedding_multiplier"] = pheno.shedding_multiplier
            inf["strain_incubation_modifier"] = pheno.incubation_modifier

    def _write_strain(
        self,
        pathogen_id: str,
        strain_id: str,
        phenotype: Phenotype | None,
    ) -> None:
        """Record a strain plus the phenotype axes read outside transmission.

        The pathogen-level fields describe the *primary* lineage — the one whose
        arrival started this infection — since illness onset belongs to the
        infection rather than to whatever superinfects it on day four.
        """
        pheno = phenotype or Phenotype()
        inf = self.infections[pathogen_id]
        inf["strain_id"] = strain_id
        inf["strain_shedding_multiplier"] = pheno.shedding_multiplier
        inf["strain_incubation_modifier"] = pheno.incubation_modifier
        inf["strains"] = {strain_id: StrainInfection(
            strain_id=strain_id,
            time_infected=int(inf["time_infected"] or 0),
            acquired_particles=float(inf["acquired_particles"]),
            acquired_particles_by_route=dict(
                inf.get("acquired_particles_by_route", {}),
            ),
            shedding_multiplier=pheno.shedding_multiplier,
            incubation_modifier=pheno.incubation_modifier,
            infection_epoch=int(inf["infection_epoch"]),
            primary_course=True,
        )}

    def _shedding_curve_point(
        self,
        pathogen_id: str,
        profile: dict[str, Any],
    ) -> tuple[dict[str, Any], list[float], int] | None:
        """(infection record, curve, clamped day index) for a shedding host.

        The shared resolution ``get_pathogen_shedding``,
        ``get_pathogen_hand_target`` and ``get_pathogen_stool_titre_log10``
        all need: the active infection, the symptomatic/asymptomatic
        curve selection, the onset-anchored shedding age, and the
        presymptomatic gate. ``None`` whenever the host is not shedding at
        a curve-resolvable age (no infection, not INFECTED, negative
        duration, or earlier than the presymptomatic window).
        """
        inf = self.infections.get(pathogen_id)
        if inf is None or inf["status"] != InfectionStatus.INFECTED:
            return None
        epochs_infected = inf.get("time_infected")
        if epochs_infected is None or epochs_infected < 0:
            return None
        if not _passes_latent_floor(epochs_infected, profile, self.clock):
            return None
        is_symp = ever_presented(inf)
        curve = profile.get(
            "shedding_curve_log10",
            SYMPTOMATIC_SHEDDING if is_symp else ASYMPTOMATIC_SHEDDING,
        )
        if not is_symp:
            curve = profile.get("asymptomatic_shedding_log10", curve)
        days_since_onset, curve_index = self._shedding_age(
            epochs_infected, inf, profile, self.clock,
        )
        if days_since_onset < -float(
            profile.get("presymptomatic_shedding_days", 0.0),
        ):
            return None
        if days_since_onset < 0.0:
            pre_curve = profile.get("presymptomatic_curve_log10")
            if not is_symp:
                pre_curve = profile.get(
                    "asymptomatic_presymptomatic_curve_log10", pre_curve,
                )
            if isinstance(pre_curve, list) and pre_curve:
                days_before = max(1, -int(math.floor(days_since_onset)))
                pre_idx = min(days_before - 1, len(pre_curve) - 1)
                return inf, pre_curve, pre_idx
        idx = min(max(curve_index, 0), len(curve) - 1)
        return inf, curve, idx

    def _emission_shape_seed(self, pathogen_id: str, inf: dict[str, Any]) -> int:
        """Stable per-infection seed for a zero-inflated emission shape."""
        stored = inf.get("emission_shape_seed")
        if stored is not None:
            return int(stored)
        material = (
            f"{pathogen_id}:{self.agent_id}:"
            f"{inf.get('infection_epoch', 0)}:{inf.get('episode', 1)}"
        )
        return zlib.crc32(material.encode("utf-8"))

    @staticmethod
    def _shape_row_for_age(
        shape: dict[str, Any], days_since_onset: float,
    ) -> tuple[int, dict[str, Any]] | None:
        """The daily shape row containing one onset-relative age."""
        day = math.floor(days_since_onset)
        daily = shape.get("daily")
        if not daily:
            return None
        for index, row in enumerate(daily):
            if int(row.get("day")) == day:
                return (index, row)
        return None

    _draw_uniform_series = staticmethod(_draw_uniform_series)

    @staticmethod
    def _cached_uniform_pair(
        occurrence_rows: Any,
        burst_rows: Any,
        n_rows: int,
    ) -> tuple[list[float], list[float]] | None:
        if (
            isinstance(occurrence_rows, list)
            and len(occurrence_rows) == n_rows
            and isinstance(burst_rows, list)
            and len(burst_rows) == n_rows
        ):
            return occurrence_rows, burst_rows
        return None

    def _shape_daily_uniforms(
        self,
        pathogen_id: str,
        inf: dict[str, Any],
        n_rows: int,
        strain_key: str | None = None,
        correlation: float = 0.0,
        resident: StrainInfection | None = None,
    ) -> tuple[list[float], list[float]]:
        """Seeded daily occurrence and episodic-burst uniforms for one host."""
        base_seed = self._emission_shape_seed(pathogen_id, inf)
        if strain_key is None:
            cached = self._cached_uniform_pair(
                inf.get("emission_shape_occurrence"),
                inf.get("emission_shape_burst"),
                n_rows,
            )
            if cached is not None:
                return cached
            shape_rng = np.random.default_rng(base_seed)
            occurrence_rows = self._draw_uniform_series(shape_rng, n_rows, correlation)
            burst_rows = self._draw_uniform_series(shape_rng, n_rows, correlation)
            inf["emission_shape_occurrence"] = occurrence_rows
            inf["emission_shape_burst"] = burst_rows
            return occurrence_rows, burst_rows
        if resident is not None:
            cached = self._cached_uniform_pair(
                resident.emission_shape_occurrence,
                resident.emission_shape_burst,
                n_rows,
            )
            if cached is not None:
                return cached
        material = f"{base_seed}:{strain_key}".encode("utf-8")
        strain_rng = np.random.default_rng(zlib.crc32(material))
        occurrence_rows = self._draw_uniform_series(strain_rng, n_rows, correlation)
        burst_rows = self._draw_uniform_series(strain_rng, n_rows, correlation)
        if resident is not None:
            resident.emission_shape_occurrence = occurrence_rows
            resident.emission_shape_burst = burst_rows
        return occurrence_rows, burst_rows

    def _shape_positive_mass(
        self,
        pathogen_id: str,
        inf: dict[str, Any],
        shape: dict[str, Any],
        days_since_onset: float,
        strain_key: str | None = None,
        resident: StrainInfection | None = None,
    ) -> float:
        """Conditional-positive mass after daily occurrence and burst draws."""
        row_match = self._shape_row_for_age(shape, days_since_onset)
        if row_match is None:
            return 0.0
        row_index, row = row_match
        probability = float(row.get("detection_probability", 0.0))
        relative_mass = float(row.get("conditional_positive_relative_shape", 0.0))
        if probability <= 0.0 or relative_mass <= 0.0:
            return 0.0
        n_rows = len(shape.get("daily") or ())
        correlation = float(shape.get("within_host_correlation", 0.0))
        occurrence_rows, burst_rows = self._shape_daily_uniforms(
            pathogen_id, inf, n_rows, strain_key, correlation, resident,
        )
        if float(occurrence_rows[row_index]) >= probability:
            return 0.0
        burst_mult = episodic_burst_multiplier(
            shape, float(burst_rows[row_index]), day=int(row.get("day")),
        )
        return relative_mass * burst_mult

    @staticmethod
    def _resident_virtual_incubation(
        profile: dict[str, Any], resident: StrainInfection,
    ) -> float:
        """Declared onset default for a later co-resident lineage."""
        incubation = profile.get("incubation") or {}
        median = float(incubation.get(
            "median_days",
            profile.get("symptom_onset_day", ONSET_DAY),
        ))
        return max(0.0, median + float(resident.incubation_modifier))

    def _resident_active_onset_age(
        self,
        inf: dict[str, Any],
        resident: StrainInfection,
        profile: dict[str, Any],
        presymp_floor: float,
    ) -> float | None:
        """Return onset-relative age when ``resident`` is actively shedding."""
        if not _passes_latent_floor(resident.time_infected, profile, self.clock):
            return None
        primary = resident.primary_course
        if primary and self._primary_awaiting_incubation(inf, profile):
            return None
        clock_inf = inf if primary else {
            "incubation_days": self._resident_virtual_incubation(
                profile, resident,
            ),
        }
        days_since_onset, _curve_index = self._shedding_age(
            resident.time_infected, clock_inf, profile, self.clock,
        )
        if days_since_onset < presymp_floor:
            return None
        return days_since_onset

    @staticmethod
    def _primary_awaiting_incubation(
        inf: dict[str, Any], profile: dict[str, Any],
    ) -> bool:
        return bool(
            profile.get("incubation")
            and inf.get("onset_time_infected") is None
            and inf.get("incubation_days") is None
        )

    def _shape_resident_positive_masses(
        self,
        pathogen_id: str,
        inf: dict[str, Any],
        residents: dict[str, StrainInfection],
        shape: dict[str, Any],
        profile: dict[str, Any],
    ) -> dict[str, float]:
        """Per-lineage positive relative mass under the declared default.

        Co-resident lineages are separate courses for timing, but partition one
        host's emission capacity by inoculum. A later lineage uses the profile's
        median incubation plus its phenotype modifier as its virtual onset.
        """
        presymp_floor = -float(profile.get("presymptomatic_shedding_days", 0.0))
        active: list[tuple[str, StrainInfection, float, bool]] = []
        for sid, resident in residents.items():
            days_since_onset = self._resident_active_onset_age(
                inf, resident, profile, presymp_floor,
            )
            if days_since_onset is not None:
                active.append(
                    (sid, resident, days_since_onset, resident.primary_course),
                )
        if not active:
            return {}
        # Partition emission capacity strictly across post-eclipse active lineages
        # so an eclipse-phase secondary exposure never suppresses primary shedding (ADV-029).
        inocula = {sid: max(res.acquired_particles, 0.0) for sid, res, _, _ in active}
        pool = sum(inocula.values())
        n_active = len(active)
        masses: dict[str, float] = {}
        for sid, resident, days_since_onset, primary in active:
            share = inocula[sid] / pool if pool > 0.0 else 1.0 / n_active
            positive = self._shape_positive_mass(
                pathogen_id,
                inf,
                shape,
                days_since_onset,
                None if primary else sid,
                None if primary else resident,
            )
            masses[sid] = share * positive * resident.shedding_multiplier
        return masses

    def _zero_inflated_shape_emission(
        self,
        pathogen_id: str,
        profile: dict[str, Any],
    ) -> float:
        """Emission under an onset-aligned zero-inflated daily shape."""
        inf = self.infections.get(pathogen_id)
        if inf is None or inf["status"] != InfectionStatus.INFECTED:
            return 0.0
        epochs_infected = inf.get("time_infected")
        if epochs_infected is None or epochs_infected < 0:
            return 0.0
        if not _passes_latent_floor(epochs_infected, profile, self.clock):
            return 0.0
        shape = profile["emission_shape"]
        residents = self.resident_strains(pathogen_id)
        strain_factor = float(inf.get("strain_shedding_multiplier", 1.0))
        if residents:
            resident_masses = self._shape_resident_positive_masses(
                pathogen_id, inf, residents, shape, profile,
            )
            relative_mass = sum(resident_masses.values())
            strain_factor = 1.0
        else:
            if (
                profile.get("incubation")
                and inf.get("onset_time_infected") is None
                and inf.get("incubation_days") is None
            ):
                return 0.0
            days_since_onset, _curve_index = self._shedding_age(
                epochs_infected, inf, profile, self.clock,
            )
            if days_since_onset < -float(
                profile.get("presymptomatic_shedding_days", 0.0),
            ):
                return 0.0
            relative_mass = self._shape_positive_mass(
                pathogen_id, inf, shape, days_since_onset,
            )
        if relative_mass <= 0.0:
            return 0.0
        peak_positive = math.pow(
            10.0, float(shape["peak_positive_log10_copies_per_day"]),
        )
        return self.clock.amount_per_epoch(
            peak_positive
            * relative_mass
            * float(inf.get("shedding_multiplier", 1.0))
            * strain_factor
        )

    def get_pathogen_shedding(self, pathogen_id: str, profile: dict) -> float:
        """Shedding value for a specific pathogen based on its profile."""
        if profile.get("emission_shape"):
            return self._zero_inflated_shape_emission(pathogen_id, profile)
        point = self._shedding_curve_point(pathogen_id, profile)
        if point is None:
            # A pre-gate host cannot be emitting residents either: each
            # resident's curve is acquisition-anchored, so it is younger
            # than the host's and is gated inside ``_resident_emissions``.
            return 0.0
        inf, curve, idx = point
        adj = environmental_release_log10_per_day(profile)
        host_mult = inf.get("shedding_multiplier", 1.0)
        residents = self.resident_strains(pathogen_id)
        if residents:
            # Each lineage starts its own onset-anchored curve at acquisition;
            # the host-level illness clock remains on the primary infection.
            return host_mult * sum(
                self._resident_emissions(
                    residents, curve, adj, self.clock, profile,
                ).values(),
            )
        # Host factor (per-agent log-normal draw) and strain factor (heritable)
        # compose multiplicatively and are kept apart so a high shedder stays
        # attributable to the host or to the lineage, not to both at once.
        return self.clock.amount_per_epoch(
            math.pow(10, curve[idx] - adj)
            * host_mult
            * inf.get("strain_shedding_multiplier", 1.0),
        )

    def get_pathogen_stool_titre_log10(
        self,
        pathogen_id: str,
        profile: dict[str, Any],
    ) -> float | None:
        """Current shedding titre in log10 copies/g, or ``None``.

        The flush route's emission needs the titre of the stool itself:
        ``get_pathogen_shedding`` divides the curve by
        ``environmental_release_log10_per_day`` (the grams smeared to the
        environment per epoch), which is a different physical mass from
        the ~107 g bowl deposit and must NOT be applied here. Host and
        strain multipliers are left to the caller, as in the flush
        formula.
        """
        point = self._shedding_curve_point(pathogen_id, profile)
        if point is None:
            return None
        _inf, curve, idx = point
        return float(curve[idx])

    def get_pathogen_hand_target(
        self,
        pathogen_id: str,
        profile: dict[str, Any],
    ) -> float:
        """Return the measured stool-linked target load for one hand."""
        point = self._shedding_curve_point(pathogen_id, profile)
        if point is None:
            return 0.0
        inf, curve, idx = point
        return (
            math.pow(10.0, HAND_LOAD_LOG10_GEC)
            * math.pow(10.0, curve[idx] - HAND_LOAD_REFERENCE_PEAK_LOG10)
            * float(inf.get("shedding_multiplier", 1.0))
        )

    def strain_shedding_shares(
        self, pathogen_id: str, profile: dict,
    ) -> dict[str, float]:
        """Fraction of this host's emission owed to each resident lineage.

        Empty when nothing is co-resident, so callers can keep their
        single-strain path. Shares are what attributes an onward transmission to
        one of the lineages a co-infected host is carrying.
        """
        residents = self.resident_strains(pathogen_id)
        if len(residents) < 2:
            return {}
        inf = self.infections[pathogen_id]
        if profile.get("emission_shape"):
            masses = self._shape_resident_positive_masses(
                pathogen_id, inf, residents,
                profile["emission_shape"], profile,
            )
            total_mass = sum(masses.values())
            if total_mass <= 0.0:
                return {}
            return {
                sid: value / total_mass
                for sid, value in masses.items()
                if value > 0.0
            }
        is_symp = ever_presented(inf)
        curve = profile.get(
            "shedding_curve_log10",
            SYMPTOMATIC_SHEDDING if is_symp else ASYMPTOMATIC_SHEDDING,
        )
        if not is_symp:
            curve = profile.get("asymptomatic_shedding_log10", curve)
        adj = environmental_release_log10_per_day(profile)
        emissions = self._resident_emissions(
            residents, curve, adj, self.clock, profile,
        )
        total = sum(emissions.values())
        if total <= 0.0:
            return {}
        return {sid: value / total for sid, value in emissions.items()}

    @staticmethod
    def _resident_emissions(
        residents: dict[str, StrainInfection],
        curve: list[float],
        adj: float,
        clock: SimClock,
        profile: dict,
    ) -> dict[str, float]:
        """Emission of each co-resident lineage, before the host factor.

        Lineages partition one host's shedding capacity in proportion to the
        inoculum that established them — co-infection redistributes emission
        rather than multiplying it, so two strains in one host do not out-shed
        the same host carrying one. Each is read on its own acquisition-
        anchored onset curve and scaled by its heritable factor, which is what
        lets a fitter or
        later-arriving strain take over the mix.
        """
        presymp_floor = -float(profile.get("presymptomatic_shedding_days", 0.0))
        active: list[tuple[str, StrainInfection, int]] = []
        for sid, resident in residents.items():
            if not _passes_latent_floor(resident.time_infected, profile, clock):
                continue
            days_since_onset, curve_index = KorkinAgent._shedding_age(
                resident.time_infected, {}, profile, clock,
            )
            if days_since_onset < presymp_floor:
                continue
            active.append((sid, resident, curve_index))
        if not active:
            return {}
        # Partition emission capacity strictly across post-eclipse active lineages (ADV-029).
        inocula = {sid: max(res.acquired_particles, 0.0) for sid, res, _ in active}
        pool = sum(inocula.values())
        n_active = len(active)
        emissions: dict[str, float] = {}
        for sid, resident, curve_index in active:
            share = inocula[sid] / pool if pool > 0.0 else 1.0 / n_active
            idx = min(max(curve_index, 0), len(curve) - 1)
            emissions[sid] = (
                clock.amount_per_epoch(
                    share
                    * math.pow(10, curve[idx] - adj)
                    * resident.shedding_multiplier,
                )
            )
        return emissions

    @staticmethod
    def _shedding_age(
        epochs_infected: int,
        inf: dict[str, Any],
        profile: dict,
        clock: SimClock,
    ) -> tuple[float, int]:
        """Return elapsed days since onset and the day-curve index.

        Shedding curves are authored on the onset axis.  A realized onset is
        preferred; an unpresented infection uses its drawn incubation as a
        virtual onset, and legacy profiles use their configured onset day.
        """
        onset_time = inf.get("onset_time_infected")
        if onset_time is not None:
            elapsed_epochs = epochs_infected - int(onset_time)
            allow_negative = bool(
                profile.get("emission_shape")
                or profile.get("presymptomatic_curve_log10")
            )
            if not allow_negative:
                elapsed_epochs = max(0, elapsed_epochs)
            days_since_onset = clock.days_elapsed(elapsed_epochs)
            if elapsed_epochs < 0:
                return days_since_onset, int(math.floor(days_since_onset))
            return days_since_onset, clock.day_index(elapsed_epochs)
        incubation_days = inf.get("incubation_days")
        if incubation_days is not None:
            days_since_onset = clock.days_elapsed(epochs_infected) - float(
                incubation_days,
            )
            return days_since_onset, math.floor(days_since_onset)
        onset_day = float(profile.get("symptom_onset_day", ONSET_DAY))
        days_since_onset = clock.days_elapsed(epochs_infected) - onset_day
        return (
            days_since_onset,
            math.floor(days_since_onset),
        )

    def update_microflora_disruption(self, pathogen_profiles: dict) -> None:
        """Recompute microflora_disruption_status from all active infections."""
        max_disruption = 0.0
        for pid, inf in self.infections.items():
            if inf["status"] != InfectionStatus.INFECTED:
                continue
            profile = pathogen_profiles.get(pid, {})
            mf = profile.get("microflora_disruption", {})
            if mf.get("causes_disruption", False):
                mag = mf.get("disruption_magnitude", 0.5)
                max_disruption = max(max_disruption, mag)
        self.microflora_disruption_status = max_disruption

    @property
    def active_pathogen_ids(self) -> list[str]:
        """List of pathogen IDs this agent is actively infected with."""
        return [
            pid for pid, inf in self.infections.items()
            if inf["status"] == InfectionStatus.INFECTED
        ]

    def apply_chronic_disease(
        self,
        disease_id: str,
        pathogen_modifiers: dict[str, dict[str, float]],
        wearable_response_scale: float = 1.0,
    ) -> None:
        """Register a chronic disease and merge its per-pathogen modifiers."""
        if disease_id in self.chronic_disease_ids:
            return
        self.chronic_disease_ids.append(disease_id)
        for pid, mods in pathogen_modifiers.items():
            if pid not in self.chronic_pathogen_mods:
                self.chronic_pathogen_mods[pid] = dict(mods)
            else:
                existing = self.chronic_pathogen_mods[pid]
                existing["susceptibility_multiplier"] = (
                    existing.get("susceptibility_multiplier", 1.0)
                    * mods.get("susceptibility_multiplier", 1.0)
                )
                existing["severity_multiplier"] = max(
                    existing.get("severity_multiplier", 1.0),
                    mods.get("severity_multiplier", 1.0),
                )
                existing["recovery_day_extension"] = (
                    existing.get("recovery_day_extension", 0)
                    + mods.get("recovery_day_extension", 0)
                )
                existing["illness_probability_boost"] = min(
                    0.5,
                    existing.get("illness_probability_boost", 0.0)
                    + mods.get("illness_probability_boost", 0.0),
                )
        self.chronic_wearable_response_scale = max(
            self.chronic_wearable_response_scale, wearable_response_scale,
        )

    def get_chronic_recovery_day(
        self, pathogen_id: str, base_recovery_day: int,
    ) -> int:
        """Return recovery day adjusted for chronic disease extensions."""
        mods = self.chronic_pathogen_mods.get(
            pathogen_id, self.chronic_pathogen_mods.get("default", {}),
        )
        return base_recovery_day + int(mods.get("recovery_day_extension", 0))

    def get_chronic_illness_boost(self, pathogen_id: str) -> float:
        """Return additive illness probability boost from chronic diseases."""
        mods = self.chronic_pathogen_mods.get(
            pathogen_id, self.chronic_pathogen_mods.get("default", {}),
        )
        return float(mods.get("illness_probability_boost", 0.0))

    def get_chronic_severity_multiplier(self, pathogen_id: str) -> float:
        """Return severity multiplier from chronic diseases."""
        mods = self.chronic_pathogen_mods.get(
            pathogen_id, self.chronic_pathogen_mods.get("default", {}),
        )
        return float(mods.get("severity_multiplier", 1.0))

    def set_chronic_shedding_duration(
        self, pathogen_id: str, days: float,
    ) -> None:
        """Record this host's chronic shedding duration in days from onset."""
        self.chronic_shedding_duration_by_pathogen[pathogen_id] = float(days)

    def get_chronic_shedding_duration(self, pathogen_id: str) -> float | None:
        """Return the host's chronic shedding duration, or None if not chronic.

        A chronic shedder's infectious period is a host property assigned at
        initialization, so it overrides the profile's population shedding
        duration for this host alone.
        """
        return self.chronic_shedding_duration_by_pathogen.get(pathogen_id)

    @property
    def has_chronic_disease(self) -> bool:
        return len(self.chronic_disease_ids) > 0

    def _symptom_onset_epochs(self, inf: dict[str, Any]) -> int | None:
        """Epochs elapsed since the stamped onset, or ``None`` if unknown."""
        time_infected = inf.get("time_infected")
        onset_time = inf.get("onset_time_infected")
        if time_infected is None or onset_time is None:
            return None
        return max(0, int(time_infected) - int(onset_time))

    def _symptom_days(self, inf: dict[str, Any]) -> int | None:
        """Return 1-based symptom days, or ``None`` when onset is unknown.

        This differs from the 0-based ``days_post_infection`` value, so the
        fields must not be compared as an ordering invariant.
        """
        elapsed = self._symptom_onset_epochs(inf)
        if elapsed is None:
            return None
        return self.clock.day_index(elapsed) + 1

    def to_schema_dict(self) -> dict[str, Any]:
        """Export agent state in telemetry_buffer.schema format."""

        # ``ppe_symptomatic_active`` is an endogenous presentation — the host
        # presents symptomatic without carrying an infection, so sick-call,
        # duty exclusion and the VSP counters see it through the same axis
        # (ship_function_capacity_spec §7.4). It cannot move any existing
        # read: nothing sets it unless the fatigue channel is enabled.
        presenting = (
            self.is_symptomatic
            or self.ppe_symptomatic_active
            or self.hazard_symptomatic_active
        )
        symptom_presentation = (
            PRESENTATION_SYMPTOMATIC if presenting else PRESENTATION_ASYMPTOMATIC
        )
        if self.infection_status == InfectionStatus.INFECTED:
            infection_state = INFECTION_INFECTED
        elif self.is_recovered:
            infection_state = INFECTION_RECOVERED
        elif self.immune:
            infection_state = INFECTION_IMMUNE
        else:
            infection_state = INFECTION_SUSCEPTIBLE

        # Multi-pathogen infection summary
        pathogen_states = {}
        for pid, inf in self.infections.items():
            base_recovery_day = inf.get("recovery_day")
            pathogen_states[pid] = {
                "pathogen_id": pid,
                "status": inf["status"].name,
                "illness": inf["illness"].name,
                "time_infected": inf["time_infected"],
                "infection_epoch": inf.get("infection_epoch"),
                "acquisition_epoch": inf.get("acquisition_epoch"),
                "episode": inf.get("episode"),
                "days_post_infection": (
                    None if inf["time_infected"] is None
                    else self.clock.day_index(inf["time_infected"])
                ),
                "days_since_symptom_onset": self._symptom_days(inf),
                "epochs_since_symptom_onset": self._symptom_onset_epochs(inf),
                "symptom_severity": inf.get("symptom_severity", ""),
                # AGE reporting uses the same window as illness clearance.
                "recovery_day_base": base_recovery_day,
                "recovery_day": (
                    None if base_recovery_day is None
                    else self.get_chronic_recovery_day(pid, base_recovery_day)
                ),
            }
            # ADV-154 / ADV-136: export onset/virtual-onset and viral-load copula
            # fields when present so ct_coupled_probit indexes the true swab day.
            for opt_key in (
                "incubation_days",
                "onset_time_infected",
                "emission_shape_occurrence",
                "emission_shape_seed",
                "shedding_multiplier",
            ):
                if opt_key in inf and inf[opt_key] is not None:
                    pathogen_states[pid][opt_key] = inf[opt_key]

        result = {
            "agent_id": self.agent_id,
            "infection_state": infection_state,
            "symptom_presentation": symptom_presentation,
            "compliance_status": COMPLIANCE_COMPLIANT,
            "shedding_rate": float(self.current_shedding),
            "location": self.current_location,
            "role": self.role,
            "agent_class": self.agent_class,
            "gender": self.gender,
            "age_band": self.age_band,
            "days_post_infection": self.days_post_infection if self.is_infected else None,
            "pathogen_infections": pathogen_states,
            "susceptibility_multiplier": dict(self.susceptibility_multiplier),
            "microflora_disruption": float(self.microflora_disruption_status),
        }
        self._export_optional_state(result)
        return result

    def _cached_sorted_ids(self, cache_attr: str, values: Any) -> list[int]:
        cached = getattr(self, cache_attr, None)
        if cached is None or cached[0] is not values or cached[1] != len(values):
            sorted_vals = sorted(values)
            setattr(self, cache_attr, (values, len(values), sorted_vals))
        else:
            sorted_vals = cached[2]
        return sorted_vals.copy()

    def _export_optional_state(self, result: dict[str, Any]) -> None:
        """Attach optional agent-state fields to the schema dict in place."""
        if self.chronic_disease_ids:
            result["chronic_disease_ids"] = list(self.chronic_disease_ids)
        if self.cabin_mate_ids:
            result["cabin_mate_ids"] = self._cached_sorted_ids(
                "_cached_sorted_cabin_mates", self.cabin_mate_ids,
            )
        if self.watch_section:
            result["watch_section"] = self.watch_section
        if self.night_watch:
            result["night_watch"] = True
        if self.dining_party_ids:
            result["dining_party_ids"] = self._cached_sorted_ids(
                "_cached_sorted_dining_party", self.dining_party_ids,
            )
        if self.dining_table_index >= 0:
            result["dining_table_index"] = self.dining_table_index
        if self.party_id >= 0:
            result["party_id"] = self.party_id
        if self.caregiver_report_due_epoch is not None:
            result["caregiver_report_due_epoch"] = (
                self.caregiver_report_due_epoch
            )
        if self.work_zone:
            result["work_zone"] = self.work_zone


# ── Ship simulation engine ──────────────────────────────────────────────

def _merged_agent_behavior(
    agent_behavior: dict[str, Any] | None,
) -> dict[str, Any]:
    """Default behavior overlaid with the config's, meal weights deep-merged."""
    behavior = dict(DEFAULT_AGENT_BEHAVIOR)
    if agent_behavior:
        behavior.update({
            k: v for k, v in agent_behavior.items()
            if k != "dining_meal_weights"
        })
        if "dining_meal_weights" in agent_behavior:
            merged_meals = dict(DEFAULT_AGENT_BEHAVIOR["dining_meal_weights"])
            for meal, weights in (agent_behavior["dining_meal_weights"] or {}).items():
                merged_meals[meal] = {
                    **(merged_meals.get(meal) or {}),
                    **(weights or {}),
                }
            behavior["dining_meal_weights"] = merged_meals
    return behavior


_MINOR_LEISURE_BANDS: frozenset[str] = frozenset({"0-4", "5-17", "child"})
_TEEN_LEISURE_BANDS: frozenset[str] = frozenset({"5-17"})
_ADULT_LEISURE_ROLES: frozenset[str] = frozenset({
    "casino", "nightclub", "adults_retreat", "bars_lounges",
})
_ADULT_ZONE_NAME_TOKENS: tuple[str, ...] = (
    "casino", "nightclub", "solarium", "sanctuary", "cigar",
)
_BAR_ZONE_RE = re.compile(r"(?:^|[^a-z])bars?(?:$|[^a-z])", re.IGNORECASE)
_ADULT_DESC_RE = re.compile(
    r"adults?-only|nightclub|casino|cigar lounge|\bbar\b", re.IGNORECASE,
)
_NON_ALCOHOL_BAR_RE = re.compile(r"ice[- ]cream|coffee|snack|salad", re.IGNORECASE)
_TEEN_ZONE_RE = re.compile(r"(?:^|[^a-zA-Z])teen|Teen")
_KIDS_ZONE_RE = re.compile(
    r"(?:^|_)kids(?:$|_|club)|youth|adventureocean", re.IGNORECASE,
)


def _iter_passenger_catalog_events(catalog: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    """Flatten passenger-eligible events across a rhythm catalog's day templates."""
    events: list[Mapping[str, Any]] = []
    for tmpl in (catalog.get("baseline_day_templates") or {}).values():
        for ev in tmpl.get("events") or []:
            elig = ev.get("eligible") or {}
            if "passenger" in (elig.get("role_groups") or []):
                events.append(ev)
    return events


def _rhythm_adult_only_roles(catalog: Mapping[str, Any]) -> set[str]:
    """Venue roles that appear only in minor-excluding events in a rhythm catalog."""
    role_all_ages: set[str] = set()
    role_adult_only: set[str] = set()
    for ev in _iter_passenger_catalog_events(catalog):
        elig = ev.get("eligible") or {}
        excluded = set(elig.get("exclude_age_bands") or [])
        roles = set(ev.get("venue_roles") or [])
        if _MINOR_LEISURE_BANDS.issubset(excluded):
            role_adult_only |= roles
        elif not (elig.get("age_bands") or []):
            role_all_ages |= roles
    return _ADULT_LEISURE_ROLES | (role_adult_only - role_all_ages)


def _classify_zone_by_name_desc(zone: Mapping[str, Any]) -> str:
    """Fallback age-restriction class for a Free zone from its declared name/description."""
    ztype = zone.get("type")
    if ztype not in (None, "", "Free"):
        return "all_ages"
    name = str(zone.get("name") or "")
    desc = str(zone.get("description") or "")
    nl = name.lower()
    if _TEEN_ZONE_RE.search(name):
        return "teen_only"
    if _KIDS_ZONE_RE.search(nl):
        return "kids_only"
    desc_adult = bool(
        _ADULT_DESC_RE.search(desc) and not _NON_ALCOHOL_BAR_RE.search(desc),
    )
    if (
        any(tok in nl for tok in _ADULT_ZONE_NAME_TOKENS)
        or nl.endswith("bar")
        or _BAR_ZONE_RE.search(name)
        or desc_adult
    ):
        return "adult_only"
    return "all_ages"


def _rules_from_rhythm_catalog(catalog: Mapping[str, Any]) -> dict[str, str]:
    """Extract zone age-restriction rules from a rhythm catalog's ``venue_map``."""
    vmap = catalog.get("venue_map") or {}
    rules: dict[str, str] = {
        str(zname): "adult_only"
        for role in _rhythm_adult_only_roles(catalog)
        for zname in (vmap.get(role) or [])
    }
    for zname in vmap.get("kids_venue") or []:
        zstr = str(zname)
        rules[zstr] = "teen_only" if _TEEN_ZONE_RE.search(zstr) else "kids_only"
    for zname in vmap.get("kids_club") or []:
        rules[str(zname)] = "kids_only"
    for zname in vmap.get("teen_zone") or []:
        rules[str(zname)] = "teen_only"
    return rules


def _leisure_zone_age_rules_from(
    zones: list[dict[str, Any]],
    rhythm: RhythmLayer | None = None,
) -> dict[str, str]:
    """Map each Free leisure zone name to its age-restriction rule.

    Rules: ``"adult_only"`` (18+ only; excludes minors), ``"kids_only"``
    (minors only: ``0-4``, ``5-17``, ``child``), ``"teen_only"`` (``5-17``
    only; excludes ``0-4`` toddlers and adults), or ``"all_ages"``.
    Combines active rhythm catalog venue-role annotations with zone-name and
    description fallbacks so uncommitted leisure placement enforces the same
    age gates across all hulls.
    """
    catalog = getattr(rhythm, "catalog", None) if rhythm is not None else None
    rules = _rules_from_rhythm_catalog(catalog) if isinstance(catalog, Mapping) else {}
    for z in zones:
        if z.get("type") != "Free":
            continue
        zname = str(z.get("name") or "")
        if zname and zname not in rules:
            rules[zname] = _classify_zone_by_name_desc(z)
    return rules


def leisure_zone_allowed_for_age_band(
    zone_name: str,
    age_band: str,
    zone_age_rules: Mapping[str, str],
) -> bool:
    """Return True if an agent with ``age_band`` may occupy ``zone_name`` for leisure."""
    band = str(age_band or "")
    if not band:
        return True
    rule = zone_age_rules.get(str(zone_name), "all_ages")
    if rule == "adult_only":
        return band not in _MINOR_LEISURE_BANDS
    if rule == "kids_only":
        return band in _MINOR_LEISURE_BANDS
    if rule == "teen_only":
        return band in _TEEN_LEISURE_BANDS
    return True


def _leisure_catalog_from(zones: list[dict[str, str]]) -> list[dict[str, Any]]:
    """Free zones open to leisure access; every Free zone when none qualify."""
    catalog: list[dict[str, Any]] = [
        {"name": z["name"], "max_occupancy": z.get("max_occupancy")}
        for z in zones
        if z.get("type") == "Free" and is_leisure_accessible(z)
    ]
    if not catalog:
        catalog = [
            {"name": z["name"], "max_occupancy": z.get("max_occupancy")}
            for z in zones
            if z.get("type") == "Free"
        ]
    return catalog


def _dining_catalog_from(zones: list[dict[str, str]]) -> list[dict[str, Any]]:
    """Dining venue catalog entries resolved from the zone declarations."""
    catalog: list[dict[str, Any]] = []
    for z in zones:
        if z.get("type") != "Dining":
            continue
        stype = resolve_dining_service_type(z)
        catalog.append({
            "name": z["name"],
            "service_type": stype,
            "max_occupancy": z.get("max_occupancy"),
            "meal_seatings": max(int(z.get("meal_seatings") or 1), 1),
            "food_contamination_multiplier": z.get(
                "food_contamination_multiplier",
            ),
        })
    return catalog


def _berth_pool_cabin_size(
    zone_name: str,
    berth_group: str,
    first_class: str,
    meta: dict[str, Any],
) -> int | None:
    """Occupants per cabin for one berthing pool (CREW-BERTH-01).

    Mirrors ``orchestrator_init._group_cabin_size`` /
    ``default_cabin_size`` — duplicated here because that module
    imports this one. ``cabin_size_by_class`` names classes or berth
    groups; ``hot_bunk_ratio`` multiplies occupancy.
    """
    by_class = meta.get("cabin_size_by_class") or {}
    declared = by_class.get(
        berth_group, by_class.get(first_class, meta.get("cabin_size")),
    )
    if declared is not None:
        cabin_size = int(declared)
    elif meta.get("type") != "Cabin_Corridor":
        return None
    elif zone_name.startswith(("Crew_", "CC_", "OC_")):
        cabin_size = 3 if zone_name.startswith(("Crew_", "CC_")) else 1
    elif zone_name.startswith("FC_"):
        cabin_size = 4
    else:
        cabin_size = 2
    if cabin_size < 1:
        return None
    return cabin_size * max(int(meta.get("hot_bunk_ratio") or 1), 1)


def _stagger_crew_meal_slots(sched: list, offset: int, seat: int) -> None:
    """Move Meal tokens onto sitting ``seat`` within one copied schedule."""
    for i, tok in enumerate(sched):
        if not str(tok).startswith("Meal"):
            continue
        target = i - offset + seat
        if (
            0 <= target < len(sched)
            and not str(sched[target]).startswith("Meal")
        ):
            sched[target], sched[i] = sched[i], sched[target]


def _split_berth_anchors(members, moved):
    """Original-cabin anchors (min id, still in the pool) vs everyone else."""
    orig: dict[frozenset[int], list] = {}
    for agent in members:
        key = frozenset(set(agent.cabin_mate_ids) | {int(agent.agent_id)})
        orig.setdefault(key, []).append(agent)
    anchors: list = []
    free: list = []
    for ids, group in orig.items():
        orig_min = min(ids)
        for agent in group:
            if (
                int(agent.agent_id) == orig_min
                and int(agent.agent_id) not in moved
            ):
                anchors.append(agent)
            else:
                free.append(agent)
    return anchors, free


def _pull_into_cabin(cabin, pool_free, cabin_size, predicate) -> None:
    """Append matching free members, mutating ``pool_free`` in iteration order."""
    for member in pool_free:
        if len(cabin) >= cabin_size:
            break
        if predicate(member):
            cabin.append(member)
            pool_free.remove(member)


def _cabins_for_status(pool_anchors, pool_free, cabin_size):
    """Status-pure cabins: original mates, then higher ids, then leftovers."""
    new_cabins: list = []
    anchored_cabins: list = []
    for anch in pool_anchors:
        cabin = [anch]
        orig_ids = set(anch.cabin_mate_ids)
        _pull_into_cabin(
            cabin, pool_free, cabin_size,
            lambda member, ids=orig_ids: int(member.agent_id) in ids,
        )
        _pull_into_cabin(
            cabin, pool_free, cabin_size,
            lambda member, anchor=anch: int(member.agent_id) > int(anchor.agent_id),
        )
        _pull_into_cabin(
            cabin, pool_free, cabin_size, lambda _member: True,
        )
        new_cabins.append(cabin)
        anchored_cabins.append(cabin)
    for start in range(0, len(pool_free), cabin_size):
        new_cabins.append(pool_free[start : start + cabin_size])
    return new_cabins, anchored_cabins


def _tally_redealt_cabins(wit, new_cabins, anchored_cabins, working) -> None:
    """Write cabin-mate ids and the pool's witness counters."""
    wit["pools_redealt"] += 1
    wit["cabins_formed"] += len(new_cabins)
    anchored = {id(cabin) for cabin in anchored_cabins}
    for cabin in new_cabins:
        ids = {int(agent.agent_id) for agent in cabin}
        for agent in cabin:
            agent.cabin_mate_ids = frozenset(ids - {int(agent.agent_id)})
        if len(cabin) == 1:
            wit["single_occupancy"] += 1
        if (
            id(cabin) in anchored
            and min(ids) == int(cabin[0].agent_id)
        ):
            wit["keys_preserved"] += 1
        statuses = {agent_id in working for agent_id in ids}
        if len(statuses) > 1:
            wit["mixed_status_cabins"] += 1


def _split_posted_work_blocks(sched, pods: int, pod: int):
    """Return ``(new_schedule, work_hours_removed)`` for one posted agent."""
    new_sched = list(sched)
    removed = 0
    index = 0
    while index < len(sched):
        if sched[index] != "Work":
            index += 1
            continue
        end = index
        while end < len(sched) and sched[end] == "Work":
            end += 1
        turn = max(1, -(-(end - index) // pods))
        start = index + pod * turn
        keep_end = min(end, index + (pod + 1) * turn)
        for slot in range(index, end):
            if not start <= slot < keep_end:
                new_sched[slot] = "Rest"
                removed += 1
        index = end
    return new_sched, removed


class KorkinShipEngine:
    """Python bridge to the Korkin Lab infection-dynamics ABM.

    Initialises the agent graph from the real model parameters and advances the
    simulation one epoch at a time. How much natural history an epoch buys is
    the ``clock``'s business, not this class's: see ``engines.sim_clock``.
    """

    def __init__(
        self,
        num_passengers: int = DEFAULT_NUM_PASSENGERS,
        num_crew: int = DEFAULT_NUM_CREW,
        initial_infected: int = 1,
        zones: list[dict[str, str]] | None = None,
        immune_ratio: float = IMMUNE_RATIO,
        crew_immune_ratio: float | None = None,
        vsp_isolation: bool = True,
        seed: int = 42,
        agent_classes: list[dict[str, Any]] | None = None,
        gender_distribution: dict[str, float] | None = None,
        agent_behavior: dict[str, Any] | None = None,
        clock: SimClock | None = None,
        vsp_trigger_rule: str = VSP_RULE_REPORTED_PASSENGER_CASES,
        embarkation_open_hour: int | None = None,
    ) -> None:
        if vsp_trigger_rule not in {
            VSP_RULE_REPORTED_PASSENGER_CASES,
            VSP_RULE_INSTANT_PREVALENCE,
        }:
            raise ValueError(f"Unknown VSP trigger rule: {vsp_trigger_rule!r}")
        self.rng = np.random.default_rng(seed)
        self.clock = clock or LEGACY_CLOCK
        self.zones = zones or DEFAULT_ZONES
        self.num_passengers = num_passengers
        self.num_crew = num_crew
        self.initial_infected = initial_infected
        self.immune_ratio = immune_ratio
        # IMMUNE-ROLE-01. ``None`` is one role-blind pool, the shipped model;
        # a stated fraction gives crew their own pool and leaves passengers on
        # ``immune_ratio``. It is immunity at embarkation either way: nothing
        # carries between voyages.
        self.crew_immune_ratio = _validated_immune_fraction(crew_immune_ratio)
        self.vsp_isolation = vsp_isolation
        self.vsp_trigger_rule = vsp_trigger_rule
        self._agent_classes = agent_classes
        self._gender_distribution = gender_distribution or DEFAULT_GENDER_DISTRIBUTION
        self.vsp_threshold_fraction: float = VSP_THRESHOLD_FRACTION
        self.vsp_reported_case_fraction: float = 0.0
        # Running maximum over the voyage, kept next to the live value so a
        # screen can read the crossing without replaying telemetry.
        self.vsp_reported_case_fraction_max: float = 0.0
        # Agent ids the explicit-seed channel actually infected, in apply
        # order, so a run can name the host the scenario calls its index.
        self.explicit_seed_agent_ids: list[int] = []
        self.agent_behavior = _merged_agent_behavior(agent_behavior)
        # INFO-SUPPRESS-V1: venue ids cancelled by a recognition-keyed
        # info event (one-shot; cancelled venues never reopen).
        self.closed_venue_ids: set[str] = set()
        # Per-epoch voyage EpochState (set by orchestrator when effects active)
        self.voyage_epoch_state: Any = None
        # ADV-036: Day-0 hour when passenger embarkation opens (prior hours
        # hold passengers off-ship in LOCATION_NOT_YET_BOARDED).
        self.embarkation_open_hour: int | None = (
            int(embarkation_open_hour)
            if embarkation_open_hour is not None
            else None
        )

        self._dining_zones = [z["name"] for z in self.zones if z["type"] == "Dining"]
        self._free_zones = [z["name"] for z in self.zones if z["type"] == "Free"]
        self._leisure_catalog = _leisure_catalog_from(self.zones)
        self._leisure_zone_age_rules = _leisure_zone_age_rules_from(self.zones)
        self._room_zones = [
            z["name"] for z in self.zones
            if z["type"] in ("Room", "Cabin_Corridor")
        ]
        self._crew_corridor_by_work_zone: dict[tuple[str, str], str] = {}
        self._all_zone_names = [z["name"] for z in self.zones]
        self._dining_catalog = _dining_catalog_from(self.zones)
        self._meal_seatings_by_zone: dict[str, int] = {
            str(e["name"]): int(e["meal_seatings"]) for e in self._dining_catalog
        }
        self._diners_dealt_by_zone: dict[str, int] = dict.fromkeys(
            self._meal_seatings_by_zone, 0,
        )
        self._crew_dining_catalog = self._dining_catalog_for(CREW_DINING_SERVICE_TYPES)
        self._passenger_dining_catalog = self._dining_catalog_for(
            PASSENGER_DINING_SERVICE_TYPES,
        )
        # CREW-MESS-01: the order-window crew meal-service directive,
        # written by ``apply_crew_meal_service`` while a confinement order
        # carries the ``crew_meal_service`` modifier. A declared policy
        # surface — it draws no RNG on any stream.
        self._crew_meal_directive: dict[str, Any] | None = None
        self._crew_mess_zone_names: frozenset[str] = frozenset(
            str(e["name"]) for e in self._crew_dining_catalog
        )
        self._crew_mess_zone_caps: dict[str, int] = {}
        self._crew_meal_zone_counts: dict[str, int] = {}
        self._crew_meal_count_epoch: int = -1
        self._crew_meal_diverted: int = 0
        self._crew_meal_active_epochs: int = 0
        self._crew_meal_staggered_rewrites: int = 0
        self._crew_meal_last_directive: dict[str, Any] | None = None
        self._saved_crew_schedules: dict[int, tuple[list[str], int]] = {}
        # CREW-BERTH-01: the order-window crew berthing + work-cohort
        # directives, written by ``apply_crew_berthing`` /
        # ``apply_crew_work_cohorts`` while a confinement order carries
        # the ``crew_berthing`` / ``crew_work_cohorts`` modifiers. Both
        # are declared, fully deterministic mechanisms — they draw no
        # RNG on any stream.
        self._crew_berthing_key: tuple[Any, ...] | None = None
        self._crew_berthing_last_directive: dict[str, Any] | None = None
        self._saved_crew_berths: dict[int, tuple[Any, frozenset[int]]] = {}
        self._crew_berth_witness: dict[str, Any] = {
            "applied_epoch": None,
            "restored_epoch": None,
            "working_count": 0,
            "confined_count": 0,
            "pools_redealt": 0,
            "cabins_formed": 0,
            "single_occupancy": 0,
            "keys_preserved": 0,
            "mixed_status_cabins": 0,
            "relocated_to_work_zones": 0,
            "relocated_out": 0,
        }
        self._crew_cohorts_key: tuple[Any, ...] | None = None
        self._crew_cohorts_last_directive: dict[str, Any] | None = None
        self._saved_crew_cohort_schedules: dict[int, list[str]] = {}
        self._crew_cohort_witness: dict[str, Any] = {
            "applied_epoch": None,
            "restored_epoch": None,
            "agents_split": 0,
            "work_hours_removed": 0,
        }

        self.agents: list[KorkinAgent] = []
        # Initialization is the state at elapsed-hour epoch 0. The first step
        # simulates that interval rather than advancing past it; later steps
        # advance the zero-based elapsed-hour index ShipSimulation records.
        self.epoch: int = 0
        self._has_stepped: bool = False
        self.vsp_triggered: bool = False
        self.isolated_ids: set[int] = set()
        self.quarantined_ids: set[int] = set()
        # CAREGIVER-V1 reallocate arm: caregiver_id -> host cabin zone,
        # pushed each epoch by ShipSimulation from tx_core's designation
        # state. A tending caregiver's schedule draw is replaced by the
        # host's cabin — the tending hours are the venue hours forgone.
        self.caregiver_tending_zones: dict[int, str] = {}

        self._zone_pathogen_mass: dict[str, float] = {z["name"]: 0.0 for z in self.zones}
        # Multi-pathogen mass pools: {pathogen_id: {zone_name: float}}
        self._multi_pathogen_mass: dict[str, dict[str, float]] = {}
        self.last_epoch_airborne_deposits: dict[str, float] = {}
        self._external_transport: bool = False
        self._external_transmission: bool = False
        self.duty_zone_silent_fallback_count: int = 0
        self.duty_zone_fallbacks: list[dict[str, str]] = []

        # SHIP-RHYTHM-02: schedule-conditioned co-presence layer
        # (docs/rhythm/rhythm_spec.md). ``rhythm.enabled: false`` (or a
        # platform with no event catalog, or the legacy clock) leaves this
        # None and every branch below untouched — the labelled baseline.
        # Active SOP names are pushed per epoch by the orchestrating sim.
        self.active_sop_names: list[str] = []
        self.active_sop_ids: list[str] = []
        self._rhythm: RhythmLayer | None = None
        self._symptom_withdrawal: SymptomWithdrawal | None = None
        self._seed = seed

        self._validate_semantic_duty_zones()
        self._initialize_agents()

    def attach_symptom_withdrawal(
        self,
        withdrawal_config: dict[str, Any] | None,
        *,
        pathogen_profiles: Mapping[str, Any] | None = None,
    ) -> None:
        """Attach ADV-014 independently of any rhythm catalog or flag."""
        self._symptom_withdrawal = SymptomWithdrawal(
            withdrawal_config,
            seed=self._seed,
            pathogen_profiles=pathogen_profiles,
        )

    def attach_rhythm(
        self,
        rhythm_config: dict[str, Any] | None,
        platform_id: str,
    ) -> None:
        """Opt-in attach for SHIP-RHYTHM-02; never attaching leaves the
        labelled baseline (``_rhythm`` stays None, zero draws consumed)."""
        self._rhythm = RhythmLayer.from_platform(
            platform_id,
            self.zones,
            seed=self._seed,
            clock=self.clock,
            config=rhythm_config,
            symptom_withdrawal=self._symptom_withdrawal,
        )
        self._leisure_zone_age_rules = _leisure_zone_age_rules_from(
            self.zones, self._rhythm,
        )

    def _is_free_zone_allowed(self, agent: KorkinAgent, zone_name: str) -> bool:
        """Return True if ``zone_name`` is age-eligible for ``agent`` during Free hours."""
        return leisure_zone_allowed_for_age_band(
            zone_name,
            getattr(agent, "age_band", ""),
            self._leisure_zone_age_rules,
        )

    def leisure_catalog_for_agent(self, agent: KorkinAgent) -> list[dict[str, Any]]:
        """Age-eligible slice of ``_leisure_catalog`` for uncommitted Free placement."""
        band = str(getattr(agent, "age_band", "") or "")
        if not band:
            return self._leisure_catalog
        eligible = [
            entry for entry in self._leisure_catalog
            if leisure_zone_allowed_for_age_band(
                entry["name"], band, self._leisure_zone_age_rules,
            )
        ]
        return eligible or self._leisure_catalog

    def enforce_age_restricted_free_zones(self) -> int:
        """Re-resolve disallowed ``agent.free_zone`` assignments after ``age_band`` is stamped.

        Uses a dedicated local RNG seeded from ``self._seed`` so the main engine
        RNG stream is untouched. Unprofiled agents (empty ``age_band``) are left
        untouched. Returns the number of agents reassigned.
        """
        reassigned = 0
        local_rng = np.random.default_rng(self._seed ^ 0x41474546)
        for agent in self.agents:
            band = str(getattr(agent, "age_band", "") or "")
            if not band or self._is_free_zone_allowed(agent, agent.free_zone):
                continue
            eligible = self.leisure_catalog_for_agent(agent)
            replacement = weighted_zone_choice(eligible, local_rng)
            if replacement:
                agent.free_zone = replacement
                reassigned += 1
        return reassigned

    def _assign_gender(self) -> str:
        """Sample a gender string from the configured distribution."""
        labels = list(self._gender_distribution.keys())
        weights = [self._gender_distribution[g] for g in labels]
        total = sum(weights)
        if total <= 0:
            return "unknown"
        probs = [w / total for w in weights]
        return str(self.rng.choice(labels, p=probs))

    def _dining_catalog_for(self, service_types: frozenset[str]) -> list[dict[str, Any]]:
        """Dining venues of the given service types, or every non-galley venue."""
        venues = [
            e for e in self._dining_catalog if e["service_type"] in service_types
        ]
        if not venues:
            venues = [
                e for e in self._dining_catalog if e["service_type"] != "galley"
            ]
        return venues or list(self._dining_catalog)

    def _draw_dining_zone(self, role_group: str) -> str:
        """A fixed meal venue on the role's side of the crew/passenger line.

        Crew eat in the crew mess and passengers in the passenger venues, so
        the two roles never share a dining room as diners; a crew member
        *working* a passenger venue still does so through its work zone.
        Venues are drawn by declared capacity, as leisure venues are.
        """
        catalog = (
            self._crew_dining_catalog if role_group == "crew"
            else self._passenger_dining_catalog
        )
        return weighted_zone_choice(catalog, self.rng) or "unknown"

    def cancel_venues(self, zone_names: Iterable[str]) -> set[str]:
        """Cancel the declared venues for the rest of the voyage.

        INFO-SUPPRESS-V1: a cancelled venue leaves every venue catalog
        (so no rotation draw can pick it), each agent assigned it as a
        fixed dining/free venue is re-pointed home (meals and leisure in
        quarters), and occupants currently standing in one relocate
        home. One-shot at the info event -- cancelled venues never
        reopen. Returns the venue ids actually cancelled.
        """
        closed = {str(z) for z in zone_names}
        if not closed:
            return set()
        venue_names = {
            row["name"]
            for catalog in (
                self._dining_catalog,
                self._crew_dining_catalog,
                self._passenger_dining_catalog,
                self._leisure_catalog,
            )
            for row in catalog
        }
        matched = closed & venue_names
        self.closed_venue_ids |= matched
        self._dining_catalog = [
            e for e in self._dining_catalog if e["name"] not in closed
        ]
        self._crew_dining_catalog = [
            e for e in self._crew_dining_catalog if e["name"] not in closed
        ]
        self._passenger_dining_catalog = [
            e for e in self._passenger_dining_catalog if e["name"] not in closed
        ]
        self._leisure_catalog = [
            e for e in self._leisure_catalog if e["name"] not in closed
        ]
        for agent in self.agents:
            if agent.dining_zone in closed:
                agent.dining_zone = agent.home_zone
            if agent.free_zone in closed:
                agent.free_zone = agent.home_zone
            if agent.current_location in closed:
                agent.current_location = agent.home_zone
        return matched

    def _seated_schedule(
        self, template: list[str], dining_zone: str,
    ) -> tuple[list[str], int]:
        """The template as the next cohort dealt at the venue.

        Diners are dealt to a venue's sittings in rotation, as a fixed seating
        plan does, so no sitting holds more than ``ceil(assigned / seatings)``
        diners and the hourly room count is bounded, not merely expected.
        """
        seatings = self._meal_seatings_by_zone.get(dining_zone, 1)
        if seatings <= 1:
            return list(template), 0
        dealt = self._diners_dealt_by_zone.get(dining_zone, 0)
        self._diners_dealt_by_zone[dining_zone] = dealt + 1
        seating = dealt % seatings
        return stagger_meal_seating(list(template), seating, seatings), seating

    def _resolve_zone(self, preference: str, fallback_zones: list[str]) -> str:
        """Pick an exact zone ID when present, else a substring match or fallback."""
        lower = preference.lower()
        exact = [z for z in fallback_zones if z.lower() == lower]
        if exact:
            return str(self.rng.choice(exact))
        matches = [z for z in fallback_zones if lower in z.lower()]
        if matches:
            return str(self.rng.choice(matches))
        if fallback_zones:
            return str(self.rng.choice(fallback_zones))
        return "unknown"

    _SEMANTIC_DUTY_PREFIXES: tuple[str, ...] = (
        "function:", "type:", "role:", "tag:",
    )

    def _resolve_semantic_duty_candidates(self, preference: str) -> list[str]:
        """Resolve a semantic ``duty_zone`` selector to sorted hull zone IDs."""
        from crusher_labs.protocol_engine import resolve_exempt_work_zones

        lower = preference.strip().lower()
        matched, _ = resolve_exempt_work_zones([preference], self.zones)
        if not matched and lower == "function:cabin_passenger":
            matched, _ = resolve_exempt_work_zones(
                ["function:crew_service"], self.zones,
            )
            if not matched:
                matched, _ = resolve_exempt_work_zones(
                    ["function:cabin"], self.zones,
                )
        elif not matched and lower == "function:medical_clinic":
            matched, _ = resolve_exempt_work_zones(
                ["function:medical"], self.zones,
            )
        return sorted(matched)

    def _validate_semantic_duty_zones(self) -> None:
        """Fail closed at init when a configured semantic duty selector misses."""
        if not self._agent_classes:
            return
        for cls_cfg in self._agent_classes:
            pref = str(cls_cfg.get("duty_zone") or "").strip()
            if not pref.lower().startswith(self._SEMANTIC_DUTY_PREFIXES):
                continue
            if not self._resolve_semantic_duty_candidates(pref):
                class_id = cls_cfg.get("class_id", "unknown")
                raise ValueError(
                    f"agent_classes.{class_id}.duty_zone={pref!r} matched 0 zones "
                    f"on hull ({len(self.zones)} zones available); semantic duty_zone "
                    "selectors must resolve without silent fallback (ADV-160)"
                )

    def _resolve_duty_zone(self, preference: str) -> str:
        """Resolve a duty pin against every zone, including semantic selectors.

        Semantic ``function:<category>`` / ``type:<zone_type>`` selectors
        validate fail-closed against hull metadata (ADV-160 / ADV-078).
        Legacy literal substring pins that fail to match record a silent
        fallback in ``duty_zone_silent_fallback_count`` before falling back.
        """
        lower = preference.strip().lower()
        if lower.startswith(self._SEMANTIC_DUTY_PREFIXES):
            candidates = self._resolve_semantic_duty_candidates(preference)
            if not candidates:
                raise ValueError(
                    f"duty_zone selector {preference!r} matched 0 zones on hull "
                    "(ADV-160 fail-closed semantic resolution)"
                )
            return str(self.rng.choice(candidates))
        exact = [z for z in self._all_zone_names if z.lower() == lower]
        if exact:
            return str(self.rng.choice(exact))
        matches = [z for z in self._all_zone_names if lower in z.lower()]
        if matches:
            return str(self.rng.choice(matches))
        resolved = self._resolve_zone(preference, self._free_zones + self._dining_zones)
        self.duty_zone_silent_fallback_count += 1
        self.duty_zone_fallbacks.append(
            {"preference": preference, "resolved": resolved},
        )
        return resolved

    def _resolve_crew_home(self, preference: str, work_zone: str) -> str:
        """Berth crew by department and declared berthing block.

        Crew cabins sit near the workplace and roommates are drawn from the
        same department and shift, so crew members sharing both *work_zone*
        and a berth preference share a corridor. Distinct classes that share
        a duty station but declare different berthing blocks retain those
        blocks. Work-zone/berth pairs are dealt onto the matching corridors
        round-robin in order of first appearance, which keeps corridor loads
        balanced without any department being split. Falls back to the
        preference draw when no corridor matches.
        """
        lower = preference.lower()
        matches = sorted(
            z for z in self._room_zones if z.lower() == lower
        ) or sorted(
            z for z in self._room_zones if lower in z.lower()
        )
        if not matches:
            return self._resolve_zone(preference, self._room_zones)
        key = (work_zone, preference)
        corridor = self._crew_corridor_by_work_zone.get(key)
        if corridor is None:
            corridor = matches[len(self._crew_corridor_by_work_zone) % len(matches)]
            self._crew_corridor_by_work_zone[key] = corridor
        return corridor

    def _initialize_agents(self) -> None:
        """Create the full agent population.

        When ``agent_classes`` are provided (from config), agents are
        distributed across the defined classes.  Otherwise falls back to
        the legacy two-class (passenger / crew) split.
        """
        infected_remaining = self.initial_infected
        agent_id = 0

        if self._agent_classes:
            agent_id = self._initialize_agents_from_classes(
                agent_id, infected_remaining,
            )
        else:
            agent_id = self._initialize_agents_legacy(
                agent_id,
                self._immunity_by_role(self.num_passengers, self.num_crew),
                infected_remaining,
            )

        for agent in self.agents:
            agent.clock = self.clock

    @property
    def _seed_infection_epochs(self) -> int:
        """Epochs of infection age an index case is seeded with.

        Index cases start one day into the fallback onset clock, at the head
        of the shedding curve, which is one epoch only when an epoch is a day.
        """
        return max(1, int(round(self.clock.epochs_for_days(1.0))))

    def _immunity_by_role(
        self, passengers: int, crew: int,
    ) -> _ImmunityAtEmbarkation:
        """The immunity draw this run boards with, given its role counts.

        One pool over the complement unless a crew fraction is declared, so a
        run that declares none consumes the RNG exactly as before.
        """
        if self.crew_immune_ratio is None:
            return _ImmunityAtEmbarkation.role_blind(
                passengers + crew, self.immune_ratio,
            )
        return _ImmunityAtEmbarkation.by_role(
            passengers=passengers,
            crew=crew,
            passenger_fraction=self.immune_ratio,
            crew_fraction=self.crew_immune_ratio,
        )

    def _allocate_class_counts(
        self,
        total: int,
    ) -> list[tuple[dict[str, Any], int]]:
        """Head count per configured agent class.

        A class may declare a ``count`` instead of a ``fraction``, which is
        what a replayed historical population needs: a published 2,666/1,045
        split is a pair of counts, and rounding it through fractions moves a
        person between roles. Fractions still allocate by proportion with the
        remainder going to the first class, so a generic config is unchanged.
        """
        declared = [cls_cfg.get("count") for cls_cfg in self._agent_classes]
        if all(value is not None for value in declared):
            counts: list[tuple[dict[str, Any], int]] = [
                (cls_cfg, int(value))
                for cls_cfg, value in zip(self._agent_classes, declared, strict=True)
            ]
            allocated = sum(count for _, count in counts)
            if allocated != total:
                raise ValueError(
                    f"agent_classes counts total {allocated} but the population "
                    f"is {total}",
                )
            return counts

        return self._allocate_fraction_counts(total)

    @staticmethod
    def _largest_remainder_counts(total: int, weights: list[float]) -> list[int]:
        """Distribute ``total`` across ``weights`` via largest remainder without round()."""
        if not weights:
            return []
        weight_sum = sum(weights)
        if weight_sum <= 0.0:
            out = [0] * len(weights)
            out[0] = total
            return out
        raw = [total * (w / weight_sum) for w in weights]
        floors = [int(x) for x in raw]
        remainder = total - sum(floors)
        if remainder > 0:
            order = sorted(
                range(len(weights)),
                key=lambda idx: (floors[idx] - raw[idx], idx),
            )
            for idx in order[:remainder]:
                floors[idx] += 1
        return floors

    def _allocate_fraction_counts(
        self,
        total: int,
    ) -> list[tuple[dict[str, Any], int]]:
        """Allocate role-group totals first so subclass splits preserve role berths."""
        if not self._agent_classes:
            return []
        groups: dict[str, list[int]] = {}
        for idx, cls_cfg in enumerate(self._agent_classes):
            role = str(cls_cfg.get("role_group", ROLE_CREW))
            groups.setdefault(role, []).append(idx)
        role_keys = list(groups)
        role_weights = [
            sum(float(self._agent_classes[i].get("fraction", 0.0)) for i in groups[role])
            for role in role_keys
        ]
        role_totals = self._largest_remainder_counts(total, role_weights)
        per_idx = [0] * len(self._agent_classes)
        for role, role_total in zip(role_keys, role_totals, strict=True):
            indices = groups[role]
            member_weights = [
                float(self._agent_classes[i].get("fraction", 0.0)) for i in indices
            ]
            member_counts = self._largest_remainder_counts(role_total, member_weights)
            for idx, count in zip(indices, member_counts, strict=True):
                per_idx[idx] = count
        return [
            (cls_cfg, per_idx[idx])
            for idx, cls_cfg in enumerate(self._agent_classes)
        ]

    def _initialize_agents_from_classes(
        self,
        start_id: int,
        infected_remaining: int,
    ) -> int:
        """Create agents distributed across configured agent classes."""
        total = self.num_passengers + self.num_crew
        agent_id = start_id

        class_counts = self._allocate_class_counts(total)
        # The role counts a role-stratified pool is a share of are the classes'
        # own, not the engine's arguments: a class allocation rounds, and a
        # fraction of a count that is not the one being filled is not that
        # fraction.
        by_role: dict[str, int] = {}
        for cls_cfg, count in class_counts:
            role = str(cls_cfg.get("role_group", ROLE_CREW))
            by_role[role] = by_role.get(role, 0) + count
        immunity = self._immunity_by_role(
            by_role.get(ROLE_PASSENGER, 0), by_role.get(ROLE_CREW, 0),
        )

        for cls_cfg, count in class_counts:
            agent_id, infected_remaining = self._spawn_class_agents(
                cls_cfg, count, agent_id, immunity, infected_remaining,
            )

        return agent_id

    def _spawn_class_agents(
        self,
        cls_cfg: dict[str, Any],
        count: int,
        agent_id: int,
        immunity: _ImmunityAtEmbarkation,
        infected_remaining: int,
    ) -> tuple[int, int]:
        class_id = cls_cfg.get("class_id", "crew_general")
        role_group = cls_cfg.get("role_group", ROLE_CREW)
        spec = _schedule_spec(cls_cfg)
        template = _schedule_template(cls_cfg, role_group)
        # Watchbill: the class's agents are dealt across ``watch_sections``
        # phase-rotated variants of its base schedule, exactly as diners are
        # dealt across a venue's seatings. One section is no rotation.
        sections = max(int(spec.get("watch_sections", 1) or 1), 1)
        variants = [
            rotate_watch_schedule(template, section, sections)
            for section in range(sections)
        ]
        night_fraction = float(spec.get("night_watch_fraction", 0.0) or 0.0)
        berth_group = str(cls_cfg.get("berth_group") or class_id)
        jitter = _jitter_for_role(self.agent_behavior, role_group)

        for i in range(count):
            immune = immunity.draw(role_group, self.rng)
            dining, work, home, free = self._resolve_class_zones(cls_cfg, role_group)
            section = i % sections
            watch_template, night = self._night_watch_draw(
                role_group, night_fraction, count, variants[section],
            )
            schedule, seating = self._seated_schedule(watch_template, dining)

            agent = KorkinAgent(
                agent_id=agent_id, role=role_group, immune=immune,
                home_zone=home, dining_zone=dining,
                work_zone=work, free_zone=free,
                schedule=schedule,
                agent_class=class_id, gender=self._assign_gender(),
            )
            agent.meal_seating = seating
            agent.watch_section = section
            agent.night_watch = night
            agent.berth_group = berth_group
            if jitter > 0.0:
                agent.phase_jitter = float(self.rng.uniform(-jitter, jitter))

            if not immune and infected_remaining > 0:
                self._seed_initial_infection(agent, self.rng)
                infected_remaining -= 1

            self.agents.append(agent)
            agent_id += 1

        return agent_id, infected_remaining

    def _resolve_class_zones(
        self, cls_cfg: dict[str, Any], role_group: str,
    ) -> tuple[str, str, str, str]:
        """Draw a class-spawned agent's dining, work, home, and free zones."""
        dining = self._draw_dining_zone(role_group)
        duty_zone = cls_cfg.get("duty_zone", "")
        home_pref = cls_cfg.get("home_zone_preference", "Berthing")
        free_pref = cls_cfg.get("free_zone_preference", "")
        if duty_zone:
            work = self._resolve_duty_zone(duty_zone)
        elif role_group == "crew":
            work = str(self.rng.choice(self._free_zones + self._dining_zones))
        else:
            work = str(self.rng.choice(self._free_zones))
        home = (
            self._resolve_crew_home(home_pref, work)
            if role_group == "crew"
            else self._resolve_zone(home_pref, self._room_zones)
        )
        free = (
            self._resolve_zone(free_pref, self._free_zones)
            if free_pref
            else weighted_zone_choice(self._leisure_catalog, self.rng) or "unknown"
        )
        return dining, work, home, free

    def _night_watch_draw(
        self,
        role_group: str,
        night_fraction: float,
        count: int,
        template: list[str],
    ) -> tuple[list[str], bool]:
        """Bernoulli-deal the night-watch schedule to crew, as StrucCrew.java."""
        if (
            role_group != ROLE_CREW
            or night_fraction <= 0.0
            or self.rng.random() >= night_fraction
        ):
            return template, False
        watch = list(CREW_NIGHT_WATCH_SCHEDULE)
        # Java: the single deepest lottery number (workOrSleep == 0) sleeps
        # through hour 1 as well — one crew member per class in expectation.
        if self.rng.random() < 1.0 / max(night_fraction * count, 1.0):
            watch[1] = "Sleep"
        return watch, True

    def _seed_initial_infection(
        self, agent: KorkinAgent, rng: np.random.Generator,
    ) -> None:
        agent.infection_status = InfectionStatus.INFECTED
        agent.time_infected = self._seed_infection_epochs
        agent.acquired_particles = math.pow(
            10, SYMPTOMATIC_SHEDDING[1] - DOSE_ADJUSTMENT,
        )
        ill_prob = illness_probability(agent.acquired_particles)
        if rng.random() < ill_prob:
            agent.illness_status = IllnessStatus.SYMPTOMATIC

    def _initialize_agents_legacy(
        self,
        start_id: int,
        immunity: _ImmunityAtEmbarkation,
        infected_remaining: int,
    ) -> int:
        """Legacy two-class (passenger/crew) initialization."""
        agent_id = start_id

        # Passengers
        for _ in range(self.num_passengers):
            agent, infected_remaining = self._spawn_legacy_agent(
                agent_id, ROLE_PASSENGER, immunity, infected_remaining,
            )
            self.agents.append(agent)
            agent_id += 1

        # Crew
        for _ in range(self.num_crew):
            agent, infected_remaining = self._spawn_legacy_agent(
                agent_id, ROLE_CREW, immunity, infected_remaining,
            )
            self.agents.append(agent)
            agent_id += 1

        return agent_id

    def _legacy_home_zone(self, role: str) -> str:
        """A room zone drawn from the role's berthing stock when present."""
        markers, required = _LEGACY_HOME_MARKERS[role]
        preferred = [
            z for z in self._room_zones
            if any(marker in z for marker in markers)
        ]
        if any(
            marker in z
            for z in self._room_zones
            for marker in required
        ):
            return self.rng.choice(preferred)
        return self.rng.choice(self._room_zones)

    def _spawn_legacy_agent(
        self,
        agent_id: int,
        role: str,
        immunity: _ImmunityAtEmbarkation,
        infected_remaining: int,
    ) -> tuple[KorkinAgent, int]:
        """Build one legacy-class agent; seed it when infections remain.

        The RNG call order is the contract: immunity, home, dining, free,
        work, gender, the crew night-watch lottery, the schedule and phase
        jitter, then the illness draw when seeded.
        """
        immune = immunity.draw(role, self.rng)
        home = self._legacy_home_zone(role)
        dining = self._draw_dining_zone(role)
        free = weighted_zone_choice(self._leisure_catalog, self.rng) or "unknown"
        work = self.rng.choice(
            self._free_zones
            if role == ROLE_PASSENGER
            else self._free_zones + self._dining_zones
        )
        gender = self._assign_gender()

        template = (
            PASSENGER_SCHEDULE if role == ROLE_PASSENGER else CREW_SCHEDULE
        )
        night = False
        if role == ROLE_CREW:
            # StrucCrew.java: one workOrSleep draw per crew member; the
            # minority (roll <= numStrucCrew/20) rides the night watch, and
            # roll == 0 sleeps through hour 1 too.
            roll = int(self.rng.integers(0, max(self.num_crew, 1)))
            if roll <= self.num_crew // NIGHT_WATCH_DIVISOR:
                template = list(CREW_NIGHT_WATCH_SCHEDULE)
                if roll == 0:
                    template[1] = "Sleep"
                night = True
        schedule, seating = self._seated_schedule(template, dining)

        agent = KorkinAgent(
            agent_id=agent_id, role=role, immune=immune,
            home_zone=home, dining_zone=dining,
            work_zone=work, free_zone=free, schedule=schedule,
            agent_class=f"{role}_general", gender=gender,
        )
        agent.meal_seating = seating
        agent.night_watch = night
        jitter = _jitter_for_role(self.agent_behavior, role)
        if jitter > 0.0:
            agent.phase_jitter = float(self.rng.uniform(-jitter, jitter))

        if not immune and infected_remaining > 0:
            self._seed_initial_infection(agent, self.rng)
            infected_remaining -= 1

        return agent, infected_remaining

    def _advance_illness_and_recovery(self) -> None:
        """Age every infection one epoch, then present and recover on days.

        ``time_infected`` is an epoch count; ``ONSET_DAY`` and ``RECOVERY_DAY``
        are days, with recovery measured from onset, so the total course is
        incubation plus ``RECOVERY_DAY``. The clock is the only thing that
        relates those units. The illness draw fires once per day of natural
        history rather than once per epoch, so a finer grid does not hand a
        host more chances to present.

        A host carrying per-pathogen records has its natural history owned by
        those records, not by this fallback: they hold the drawn incubation
        period, the profile's own dose response and recovery day, and the
        strain's modifiers. Only the epoch counter is advanced for such a host,
        since the shedding read and the payload still read it.
        """
        for agent in self.agents:
            if not agent.is_infected:
                continue
            if agent.time_infected is not None:
                agent.time_infected += 1
            if agent.infections:
                continue
            self._draw_fallback_onset(agent)

        self._recover_fallback_agents()

    def _recover_fallback_agents(self) -> None:
        for agent in self.agents:
            if agent.infections:
                continue
            if (
                agent.is_infected
                and agent.days_post_infection >= ONSET_DAY + RECOVERY_DAY
            ):
                agent.infection_status = InfectionStatus.RECOVERED
                agent.illness_status = IllnessStatus.RECOVERED
                agent.hand_load_by_pathogen.clear()
                agent.hand_strain_by_pathogen.clear()
                agent.hand_source_agent_by_pathogen.clear()
                agent.hand_protected_load_by_pathogen.clear()
                agent.hand_protected_pending_by_pathogen.clear()
                agent.hand_sequester_capacity_by_pathogen.clear()
                agent.hand_self_pool_by_pathogen.clear()

    def _draw_fallback_onset(self, agent: KorkinAgent) -> None:
        """Present a host that has no per-pathogen record, on the fixed day."""
        if agent.illness_status != IllnessStatus.NOT_ILL:
            return
        if not crossed_day_boundary(self.clock, agent.time_infected or 0, ONSET_DAY):
            return
        ill_prob = illness_probability(agent.acquired_particles)
        if self.rng.random() < ill_prob:
            agent.illness_status = IllnessStatus.SYMPTOMATIC

    def _record_dwell(
        self,
        placed_before: dict[int, tuple[str, str]],
    ) -> None:
        """Count how long each agent has been where it now is, doing what it does.

        An agent placed by the same token in the same location as last epoch
        has dwelt one epoch longer; any change of either starts a new visit at
        zero. Read by ``TransmissionCore`` for the dwell-saturating contact
        draw (CONTACT-ARCH-02).
        """
        for agent in self.agents:
            now = (agent.current_activity, agent.current_location)
            if placed_before.get(agent.agent_id) == now:
                agent.dwell_epochs += 1
            else:
                agent.dwell_epochs = 0

    def _withdrawal_day(self) -> int:
        """The 1-based ship-day key ADV-014 memoizes its daily draw under."""
        if self._rhythm is not None and int(self._rhythm.dealt_day) > 0:
            return int(self._rhythm.dealt_day)
        return self.clock.day_index(self.epoch) + 1

    def _cancel_withdrawn_meal(
        self,
        agent: KorkinAgent,
        hour: int,
        would_be_location: str,
    ) -> None:
        """Cancel the post-meal window when withdrawal skips a committed meal."""
        rhythm = self._rhythm
        if rhythm is None or str(would_be_location) == str(agent.home_zone):
            return
        commitment = rhythm.winning_commitment_for_hour(agent, hour)
        if commitment is None or not commitment.is_meal:
            return
        rhythm.cancel_post_prandial(agent.agent_id, commitment)
        agent._rhythm_post_prandial = rhythm.is_post_prandial(
            agent.agent_id, hour,
        )

    def _apply_symptom_withdrawal(
        self,
        agent: KorkinAgent,
        hour: int,
        location: str,
        *,
        is_duty_override: bool | None = None,
    ) -> str:
        """Apply engine-owned voluntary withdrawal to one ordinary placement."""
        controller = self._symptom_withdrawal
        if controller is None or not controller.enabled:
            return location
        if is_duty_override is not None:
            is_duty = bool(is_duty_override)
        else:
            token = str(getattr(agent, "current_activity", "") or "")
            if self._rhythm is not None:
                is_duty = self._rhythm.is_duty_context(agent, hour, token)
            else:
                is_duty = (
                    token == "Work" and str(getattr(agent, "role", "")) == "crew"
                )
        if not controller.is_withdrawn(
            agent,
            is_duty=is_duty,
            day=self._withdrawal_day(),
        ):
            return location
        home = str(agent.home_zone)
        if str(location) != home:
            controller.note_redirect()
            self._cancel_withdrawn_meal(agent, hour, str(location))
        return home

    def _finalize_ordinary_placement(
        self,
        agent: KorkinAgent,
        hour: int,
        location: str,
    ) -> str:
        """Resolve voluntary withdrawal before mess capacity, then note meal attendance."""
        withdrawn_loc = self._apply_symptom_withdrawal(agent, hour, location)
        final_loc = self._crew_meal_redirect(agent, withdrawn_loc)
        if self._rhythm is not None and str(final_loc) != str(agent.home_zone):
            self._rhythm.note_meal_attended(agent, hour)
        return final_loc

    def _apply_withdrawal_ashore(self, agents: list[KorkinAgent]) -> None:
        """Keep voluntarily withdrawn hosts from going ashore today."""
        controller = self._symptom_withdrawal
        if controller is None or not controller.enabled:
            return
        rhythm = self._rhythm
        day_overrides = (
            rhythm.port_call_agent_overrides.get(rhythm.dealt_day) or {}
            if rhythm is not None
            else {}
        )
        day = self._withdrawal_day()
        for agent in agents:
            if not getattr(agent, "ashore", False):
                continue
            if day_overrides.get(agent.agent_id) is True:
                continue
            if controller.is_withdrawn(agent, is_duty=False, day=day):
                agent.ashore = False

    def _deal_and_ashore(
        self,
        voyage_state: Any,
        hour: int,
        apply_ashore_and_embarkation: Any,
    ) -> bool:
        """Rhythm day-dealing plus ashore placement; returns True when the
        embarkation template already covers the surge draw this day."""
        rhythm = self._rhythm
        if rhythm is not None:
            # Deal the day template at the first epoch of each ship day. The
            # voyage state's day_type is "sea_day" unless the platform's
            # itinerary activates richer types; the SOP set the sim pushed
            # selects the §4.6 decay variant.
            voyage_day = (
                int(getattr(voyage_state, "voyage_day", 0) or 0)
                if voyage_state is not None
                else self.clock.day_index(self.epoch) + 1
            )
            day_type = str(getattr(voyage_state, "day_type", "") or "sea_day")
            if rhythm.dealt_day != voyage_day:
                rhythm.deal_day(
                    self.agents,
                    day_type,
                    set(self.active_sop_names),
                    voyage_day,
                    excursion_window=getattr(voyage_state, "excursion_window_minutes", None),
                    sop_ids=set(self.active_sop_ids),
                )
        if voyage_state is None:
            return False
        ashore_owned = rhythm is not None and rhythm.apply_ashore(
            self.agents, voyage_state, hour,
        )
        if not ashore_owned:
            apply_ashore_and_embarkation(
                self.agents,
                voyage_state,
                rng=self.rng,
                dining_catalog=self._dining_catalog,
            )
        if voyage_state.day_type == "port_day":
            self._apply_withdrawal_ashore(self.agents)
        # The embarkation template's own flow/surge events replace the
        # legacy buffet surge draw when the rhythm layer dealt the day.
        return (
            rhythm is not None
            and voyage_state.day_type == "embarkation"
            and rhythm.embarkation_covered
        )

    def step(self, *, export: bool = True) -> dict[str, Any]:
        """Advance the simulation by one epoch.

        Performs, in order:
        1. Update agent locations based on hour-of-day schedules
        2. Infection transmission (proximity-based, zone-colocation)
        3. Illness progression (incubation → symptomatic)
        4. Recovery check
        5. VSP isolation check
        6. Zone pathogen mass accumulation from shedders
        7. Export full state as telemetry schema payload

        Returns the ground-truth payload dict.
        """
        if self._has_stepped:
            self.epoch += 1
        else:
            self._has_stepped = True

        # The legacy clock intentionally retains its historical midday lookup.
        hour = self.clock.hour_of_day(self.epoch)

        from engines.voyage_itinerary import (
            LOCATION_ASHORE,
            LOCATION_DEPARTED,
            LOCATION_NOT_YET_BOARDED,
            apply_ashore_and_embarkation,
            apply_embarkation_surge_locations,
        )

        voyage_state = self.voyage_epoch_state
        suppress_surge = self._deal_and_ashore(
            voyage_state, hour, apply_ashore_and_embarkation,
        )
        behavior = self._voyage_behavior(voyage_state)

        # 1. Update agent locations. The token is recorded beside the location
        # so a downstream reader of "what is this agent doing" sees the token
        # that placed it, on the same hour, whatever epoch counter it holds.
        placed_before = {
            agent.agent_id: (agent.current_activity, agent.current_location)
            for agent in self.agents
        }
        for agent in self.agents:
            self._place_agent(
                agent,
                hour,
                behavior,
                LOCATION_ASHORE,
                LOCATION_DEPARTED,
                LOCATION_NOT_YET_BOARDED,
            )

        if voyage_state is not None and not suppress_surge:
            surged = apply_embarkation_surge_locations(
                self.agents,
                voyage_state,
                rng=self.rng,
                dining_catalog=self._dining_catalog,
            )
            for agent in surged:
                agent.current_location = self._apply_symptom_withdrawal(
                    agent, hour, agent.current_location,
                )
        self._record_dwell(placed_before)

        # 2. Infection transmission
        # When TransmissionCore is active (_external_transmission=True),
        # this step is skipped — the orchestrator calls TransmissionCore
        # which handles all four pathways (direct, droplet, HVAC, fomite).
        if not self._external_transmission:
            self._native_transmission(LOCATION_ASHORE)

        # 3-4. Illness progression and recovery, both on the day scale
        self._advance_illness_and_recovery()

        # 5. VSP quarantine check
        self._check_vsp_trigger()

        # 6. Zone pathogen mass: decay then new deposits from shedders
        self._decay_and_deposit_pathogen_mass()

        # 7. Export payload
        if not export:
            return {}
        return self._export_payload()

    def _voyage_behavior(self, voyage_state: Any) -> dict[str, Any]:
        """Agent behavior with the voyage dining multiplier attached or removed."""
        if voyage_state is None:
            return self.agent_behavior
        behavior = dict(self.agent_behavior)
        if getattr(voyage_state, "effects_active", False):
            behavior["_voyage_dining_multiplier"] = dict(
                voyage_state.dining_multiplier or {},
            )
        else:
            behavior.pop("_voyage_dining_multiplier", None)
        return behavior

    def _is_pre_embarkation_passenger(
        self, agent: KorkinAgent, hour: int,
    ) -> bool:
        """Whether passenger has not yet boarded on Day 0 (ADV-036)."""
        open_hour = self.embarkation_open_hour
        return (
            open_hour is not None
            and self.clock.day_index(self.epoch) == 0
            and hour < open_hour
            and getattr(agent, "role", "") == "passenger"
        )

    def _place_quarantined_agent(self, agent: KorkinAgent, hour: int) -> None:
        """Place a quarantined host on an authorized outing or in quarters."""
        # DP-REPLAY-ENVIRON-01 / ADV-055: an authorized outing — a staggered
        # common-deck exercise slot or a crew service route — is only
        # available to non-symptomatic confined hosts.
        if (
            self._rhythm is not None
            and SymptomWithdrawal.active_symptom_severity(agent) is None
        ):
            outing = self._rhythm.outing_zone_for(agent, hour)
            if outing is not None:
                agent.current_location = outing
                return
        agent.current_location = agent.home_zone
        agent._rhythm_confinement_overrode = True

    def _place_agent(
        self,
        agent: KorkinAgent,
        hour: int,
        behavior: dict[str, Any],
        ashore_location: str,
        departed_location: str,
        not_yet_boarded_location: str = "Not_Yet_Boarded",
    ) -> None:
        """Place one agent for the epoch's hour under its schedule token.

        Departed, ashore, isolated and quarantined agents hold fixed
        locations; everyone else draws the legacy jitter and resolves the
        schedule token's location.
        """
        if self._rhythm is not None:
            # Post-prandial flag for the emesis hazard gate; set before the
            # early-return branches so confined hosts carry it too.
            agent._rhythm_post_prandial = self._rhythm.is_post_prandial(
                agent.agent_id, hour,
            )
        agent.current_activity = agent.scheduled_token(hour)
        agent._rhythm_confinement_overrode = False
        if agent.has_departed(self.epoch):
            agent.current_location = departed_location
            return
        if self._is_pre_embarkation_passenger(agent, hour):
            agent.current_location = not_yet_boarded_location
            return
        if getattr(agent, "ashore", False):
            agent.current_location = ashore_location
            return
        if agent.agent_id in self.isolated_ids:
            agent.current_location = "Isolated_In_Quarters"
            agent._rhythm_confinement_overrode = True
            return
        if agent.agent_id in self.quarantined_ids:
            self._place_quarantined_agent(agent, hour)
            return
        tending_zone = self.caregiver_tending_zones.get(agent.agent_id)
        if tending_zone is not None:
            # CAREGIVER-V1 / ADV-055: a designated caregiver's tending epoch
            # relocates them to the host's cabin unless voluntary symptom
            # withdrawal keeps them in their own home cabin.
            agent.current_location = self._apply_symptom_withdrawal(
                agent,
                hour,
                tending_zone,
                is_duty_override=(str(getattr(agent, "role", "")) == "crew"),
            )
            return
        # The per-agent phase jitter drawn at spawn — Java's ``randomness``
        # field — applies under every clock mode.
        randomness = agent.phase_jitter
        agent.current_activity = agent.scheduled_token(hour, randomness)
        if self._rhythm is not None:
            # Committed events own their occupants; uncommitted epochs fall
            # back to the schedule-token draw unchanged.
            location = self._rhythm.location_for(
                agent, hour, agent.current_activity,
            )
            if location is not None:
                agent.current_location = self._finalize_ordinary_placement(
                    agent, hour, location,
                )
                return
        fallback = agent.get_location_for_hour(
            hour,
            randomness,
            rng=self.rng,
            dining_catalog=self._dining_catalog,
            free_catalog=self.leisure_catalog_for_agent(agent),
            agent_behavior=behavior,
            free_zone_allowed=self._is_free_zone_allowed(agent, agent.free_zone),
        )
        agent.current_location = self._finalize_ordinary_placement(
            agent, hour, fallback,
        )

    def set_crew_meal_directive(self, block: dict[str, Any] | None) -> None:
        """CREW-MESS-01: apply or clear the crew meal-service directive.

        Called every epoch by ``apply_crew_meal_service`` with the merged
        ``crew_meal_service`` modifier block (None when no active order
        carries one). A rising ``staggered`` edge rewrites crew Meal-token
        positions; the falling edge restores them verbatim. ``boxed`` and
        ``capacity`` act per placement through ``_crew_meal_redirect``.
        """
        prev = self._crew_meal_directive
        if block == prev:
            if block is not None:
                self._crew_meal_active_epochs += 1
            return
        if isinstance(prev, dict) and prev.get("mode") == "staggered":
            self._crew_meal_stagger_restore()
        self._crew_meal_directive = dict(block) if isinstance(block, dict) else None
        self._crew_meal_zone_counts = {}
        if self._crew_meal_directive is None:
            return
        self._crew_meal_last_directive = dict(self._crew_meal_directive)
        self._crew_meal_active_epochs += 1
        mode = self._crew_meal_directive.get("mode")
        if mode == "staggered":
            self._crew_meal_stagger_apply(
                int(self._crew_meal_directive.get("seatings", 1))
            )
        elif mode == "capacity":
            frac = float(
                self._crew_meal_directive.get("occupancy_fraction", 1.0)
            )
            self._crew_mess_zone_caps = {
                str(e["name"]): int(
                    round(frac * float(e.get("max_occupancy") or 0.0))
                )
                for e in self._crew_dining_catalog
            }

    def _crew_meal_redirect(self, agent: KorkinAgent, location: str) -> str:
        """CREW-MESS-01 order-window diner redirect.

        While the directive rides the order, a crew placement resolving
        into a crew-mess zone is rerouted to the agent's cabin — boxed is
        unconditional, capacity admits diners up to the declared fraction
        of the zone's rated occupancy and boxes the overflow. Mess-posted
        staff (``work_zone`` == the zone) keep their posting: the kitchen
        still produces the boxes. ``staggered`` moves the Meal tokens
        upstream and needs no redirect. Draws no RNG.
        """
        directive = self._crew_meal_directive
        if directive is None:
            return location
        if getattr(agent, "role", "") != "crew":
            return location
        if location not in self._crew_mess_zone_names:
            return location
        if str(getattr(agent, "work_zone", "")) == location:
            return location
        self._tick_crew_meal_epoch()
        mode = str(directive.get("mode") or "")
        if mode == "capacity":
            cap = self._crew_mess_zone_caps.get(location, 0)
            used = self._crew_meal_zone_counts.get(location, 0)
            if used < cap:
                self._crew_meal_zone_counts[location] = used + 1
                return location
        if mode in ("boxed", "capacity"):
            self._crew_meal_diverted += 1
            return agent.home_zone
        return location

    def _tick_crew_meal_epoch(self) -> None:
        """Reset the capacity-mode per-(zone, epoch) diner counters."""
        if self._crew_meal_count_epoch != self.epoch:
            self._crew_meal_count_epoch = self.epoch
            self._crew_meal_zone_counts = {}

    def _crew_meal_stagger_apply(self, seatings: int) -> None:
        """Spread each crew agent's Meal tokens across ``seatings`` sittings.

        Position swaps inside ``agent.schedule``: the token at its dealt
        position moves to sitting ``agent_id % seatings`` hours past the
        meal block's base, displacing whatever held that slot. Crew meal
        blocks sit >=5 h apart so sittings <=4 never collide; agents
        already on sitting 0 keep their dealt position. Deterministic —
        draws no RNG. The original schedule and dealt ``meal_seating``
        are saved for the falling-edge restore.
        """
        if self._saved_crew_schedules or seatings < 2:
            return
        for agent in self.agents:
            if str(getattr(agent, "role", "")) != "crew":
                continue
            sched = list(getattr(agent, "schedule", None) or [])
            if not sched:
                continue
            offset = int(getattr(agent, "meal_seating", 0) or 0)
            seat = int(agent.agent_id) % seatings
            if seat == 0:
                continue
            _stagger_crew_meal_slots(sched, offset, seat)
            self._saved_crew_schedules[int(agent.agent_id)] = (
                list(agent.schedule), int(getattr(agent, "meal_seating", 0) or 0),
            )
            agent.schedule = sched
            agent.meal_seating = seat
            self._crew_meal_staggered_rewrites += 1

    def _crew_meal_stagger_restore(self) -> None:
        """Restore crew schedules saved at the staggered rising edge."""
        for agent in self.agents:
            saved = self._saved_crew_schedules.get(int(agent.agent_id))
            if saved is None:
                continue
            agent.schedule, agent.meal_seating = list(saved[0]), saved[1]
        self._saved_crew_schedules = {}

    def crew_meal_service_witness(self) -> dict[str, Any]:
        """The per-cell directive echo read into ``crew_window``.

        Mode/params echo the last directive the order carried — the
        live directive is None again by readout time on any run that
        outlasts the order window. ``diner_redirects`` tallies boxed and
        capacity diversions; ``staggered_rewrites`` tallies the crew
        schedules the staggered edge moved (both zero on an open cell).
        """
        directive = self._crew_meal_last_directive or {}
        return {
            "mode": directive.get("mode"),
            "params": {
                k: v for k, v in directive.items() if k != "mode"
            },
            "active_epochs": int(self._crew_meal_active_epochs),
            "diner_redirects": int(self._crew_meal_diverted),
            "staggered_rewrites": int(self._crew_meal_staggered_rewrites),
            "schedules_held": len(self._saved_crew_schedules),
        }

    # ------------------------------------------------------------------
    # CREW-BERTH-01: crew berthing cohorts + essential-service shift pods
    # ------------------------------------------------------------------

    def set_crew_berthing(
        self,
        block: dict[str, Any] | None,
        *,
        exempt_classes: frozenset[str],
        exempt_work_zones: frozenset[str],
        exempt_ids: frozenset[int] | None = None,
    ) -> bool:
        """CREW-BERTH-01 / ADV-084: apply or clear the crew berthing directive.

        Called every epoch by ``apply_crew_berthing`` with the merged
        ``crew_berthing`` block plus the order's *declared* exempt sets and,
        when ``exempt_fraction`` or multi-order intersections apply, the
        resolved ``exempt_ids`` set so berthing cohorts match the exact
        working/confined partition. Returns True when the roster's berths
        changed this call — rising edge, mode swap, or falling-edge restore —
        so the caller can rebuild the berth registry on the transmission core.
        Draws no RNG on any stream.
        """
        resolved_ids = (
            frozenset(int(aid) for aid in exempt_ids)
            if exempt_ids is not None
            else None
        )
        key = (
            repr(sorted(block.items())) if isinstance(block, dict) else None,
            frozenset(exempt_classes),
            frozenset(exempt_work_zones),
            resolved_ids,
        )
        if key == self._crew_berthing_key:
            return False
        changed = False
        if self._saved_crew_berths:
            self._crew_berth_restore()
            changed = True
        self._crew_berthing_key = key
        if not isinstance(block, dict):
            return changed
        self._crew_berthing_last_directive = dict(block)
        self._crew_berth_apply(
            block, exempt_classes, exempt_work_zones, exempt_ids=resolved_ids,
        )
        self._crew_berth_witness["applied_epoch"] = self.epoch
        self._crew_berth_witness["restored_epoch"] = None
        return True

    def _crew_berth_apply(
        self,
        block: dict[str, Any],
        exempt_classes: frozenset[str],
        exempt_work_zones: frozenset[str],
        *,
        exempt_ids: frozenset[int] | None = None,
    ) -> None:
        """Re-deal crew cabins status-pure on the resolved exempt set.

        When ``exempt_ids`` is supplied (ADV-084 reconciliation with
        ``exempt_fraction`` and multi-order confinement), ``working`` is the
        exact crew subset in ``exempt_ids``; otherwise ``working`` is the
        crew posted to ``exempt_classes ∩ exempt_work_zones``. Every other
        crew member is confined for the partition. ``rezone`` first swaps
        working crew into the declared ``berth_zones`` and their confined
        occupants into the vacated berths. Cabins then re-deal within each
        ``(home_zone, berth_group)`` pool, anchor-preserving: an unchanged
        pool-side cabin keeps its minimum-id member and so its compartment
        key (and its accumulated pool history).
        """
        resolved_exempt_zones = exempt_work_zones
        if exempt_work_zones and any(
            str(z).lower().startswith(("type:", "function:", "role:", "tag:"))
            for z in exempt_work_zones
        ):
            from crusher_labs.protocol_engine import resolve_exempt_work_zones

            resolved_exempt_zones, _ = resolve_exempt_work_zones(
                exempt_work_zones, self.zones,
            )
        crew = [
            a for a in self.agents if str(getattr(a, "role", "")) == "crew"
        ]
        if exempt_ids is not None:
            working = {
                int(a.agent_id)
                for a in crew
                if int(a.agent_id) in exempt_ids
            }
        else:
            working = {
                int(a.agent_id)
                for a in crew
                if str(getattr(a, "agent_class", "")) in exempt_classes
                and (
                    not resolved_exempt_zones
                    or str(getattr(a, "work_zone", "")) in resolved_exempt_zones
                )
            }
        self._crew_berth_witness["working_count"] = len(working)
        self._crew_berth_witness["confined_count"] = len(crew) - len(working)
        moved: set[int] = set()
        zone_meta = {str(z["name"]): z for z in self.zones}
        self._saved_crew_berths = {
            int(a.agent_id): (getattr(a, "home_zone", None), a.cabin_mate_ids)
            for a in crew
        }
        if str(block.get("mode") or "") == "rezone":
            moved = self._crew_berth_rezone(crew, working, block, zone_meta)
        pools: dict[tuple[str, str], list[KorkinAgent]] = {}
        for a in crew:
            pools.setdefault(
                (
                    str(getattr(a, "home_zone", "") or ""),
                    str(getattr(a, "berth_group", "") or a.agent_class),
                ),
                [],
            ).append(a)
        for (zone_name, berth_group), members in sorted(pools.items()):
            cabin_size = _berth_pool_cabin_size(
                zone_name, berth_group,
                str(members[0].agent_class), zone_meta.get(zone_name) or {},
            )
            if cabin_size is None or cabin_size < 2:
                continue
            self._crew_berth_redeal_pool(
                members, working, moved, cabin_size,
            )

    def _crew_berth_rezone(
        self,
        crew: list[KorkinAgent],
        working: set[int],
        block: dict[str, Any],
        zone_meta: dict[str, Any],
    ) -> set[int]:
        """Swap working crew into the declared ``berth_zones`` block.

        Confined occupants of the block take the berths the working
        crew vacate, dealt round-robin by ascending id over the crew
        corridors outside the block. Returns the relocated id set.
        """
        berth_zones = [
            str(z) for z in (block.get("berth_zones") or [])
            if str(z) in zone_meta
        ]
        if not berth_zones:
            return set()
        dest = set(berth_zones)
        others = sorted({
            str(a.home_zone)
            for a in crew
            if a.home_zone and str(a.home_zone) not in dest
        })
        if not others:
            return set()
        moved: set[int] = set()
        movers_in = sorted(
            (
                a for a in crew
                if int(a.agent_id) in working
                and str(a.home_zone) not in dest
            ),
            key=lambda a: int(a.agent_id),
        )
        movers_out = sorted(
            (
                a for a in crew
                if int(a.agent_id) not in working
                and str(a.home_zone) in dest
            ),
            key=lambda a: int(a.agent_id),
        )
        for i, a in enumerate(movers_in):
            a.home_zone = berth_zones[i % len(berth_zones)]
            moved.add(int(a.agent_id))
        for i, a in enumerate(movers_out):
            a.home_zone = others[i % len(others)]
            moved.add(int(a.agent_id))
        self._crew_berth_witness["relocated_to_work_zones"] = len(movers_in)
        self._crew_berth_witness["relocated_out"] = len(movers_out)
        return moved

    def _crew_berth_redeal_pool(
        self,
        members: list[KorkinAgent],
        working: set[int],
        moved: set[int],
        cabin_size: int,
    ) -> None:
        """Deal one pool's cabins status-pure, anchors first.

        Each original cabin's minimum-id member that stayed in the pool
        anchors its stateroom (the ``zone|min`` compartment key — and
        the pool history filed under it — survives). Original mates of
        matching status stay put; remaining same-status free members
        prefer partners above their anchor so the key is preserved;
        leftovers form new staterooms by ascending id; unmatched
        anchors hold single occupancy.
        """
        anchors, free = _split_berth_anchors(members, moved)
        anchors.sort(key=lambda a: int(a.agent_id))
        free.sort(key=lambda a: int(a.agent_id))
        by_status: dict[bool, tuple[list[KorkinAgent], list[KorkinAgent]]] = {
            True: ([], []),
            False: ([], []),
        }
        for agent in anchors:
            by_status[int(agent.agent_id) in working][0].append(agent)
        for agent in free:
            by_status[int(agent.agent_id) in working][1].append(agent)
        new_cabins: list[list[KorkinAgent]] = []
        anchored_cabins: list[list[KorkinAgent]] = []
        for status in (True, False):
            pool_anchors, pool_free = by_status[status]
            cabins, anchored = _cabins_for_status(
                pool_anchors, pool_free, cabin_size,
            )
            new_cabins.extend(cabins)
            anchored_cabins.extend(anchored)
        _tally_redealt_cabins(
            self._crew_berth_witness, new_cabins, anchored_cabins, working,
        )

    def _crew_berth_restore(self) -> None:
        """Restore home zones + cabin mates saved at the rising edge."""
        saved = self._saved_crew_berths
        for a in self.agents:
            orig = saved.get(int(a.agent_id))
            if orig is None:
                continue
            a.home_zone = orig[0]
            a.cabin_mate_ids = orig[1]
        self._saved_crew_berths = {}
        self._crew_berth_witness["restored_epoch"] = self.epoch

    def crew_berthing_witness(self) -> dict[str, Any]:
        """The per-cell berthing-directive echo read into ``crew_window``."""
        directive = self._crew_berthing_last_directive or {}
        out = {
            "mode": directive.get("mode"),
            "params": {
                k: v for k, v in directive.items() if k != "mode"
            },
            "berths_held": len(self._saved_crew_berths),
        }
        out.update(self._crew_berth_witness)
        return out

    def set_crew_work_cohorts(
        self,
        block: dict[str, Any] | None,
        *,
        zones: frozenset[str],
    ) -> bool:
        """CREW-BERTH-01: apply or clear the work-cohort directive.

        ``shift_split`` performs rising-edge schedule surgery on crew
        posted to ``zones`` (resolved by ``apply_crew_work_cohorts`` to
        the order's exempt_work_zones when the block omits them): each
        contiguous Work block splits into ``pods`` consecutive turns of
        which an agent keeps only turn ``agent_id % pods``; the rest
        read ``"Rest"`` — an unrecognized token that resolves to
        ``home_zone`` unconditionally (off-watch, draws nothing).
        Schedules restore verbatim at the falling edge. Returns True on
        a rising or falling edge.
        """
        key = (
            repr(sorted(block.items())) if isinstance(block, dict) else None,
            frozenset(zones),
        )
        if key == self._crew_cohorts_key:
            return False
        changed = False
        if self._saved_crew_cohort_schedules:
            self._crew_cohorts_restore()
            changed = True
        self._crew_cohorts_key = key
        if not isinstance(block, dict):
            return changed
        self._crew_cohorts_last_directive = dict(block)
        if str(block.get("mode") or "") == "shift_split":
            self._crew_cohorts_split(
                max(int(block.get("pods") or 2), 1), set(zones),
            )
            self._crew_cohort_witness["applied_epoch"] = self.epoch
            self._crew_cohort_witness["restored_epoch"] = None
        return changed or bool(self._saved_crew_cohort_schedules)

    def _crew_cohorts_split(self, pods: int, zones: set[str]) -> None:
        """Split posted crew Work blocks into ``pods`` pod turns."""
        wit = self._crew_cohort_witness
        for agent in self.agents:
            if (
                str(getattr(agent, "role", "")) != "crew"
                or str(getattr(agent, "work_zone", "")) not in zones
            ):
                continue
            sched = list(getattr(agent, "schedule", None) or [])
            if not sched:
                continue
            pod = int(agent.agent_id) % pods
            new_sched, removed = _split_posted_work_blocks(sched, pods, pod)
            if removed:
                self._saved_crew_cohort_schedules[int(agent.agent_id)] = sched
                agent.schedule = new_sched
                wit["agents_split"] += 1
                wit["work_hours_removed"] += removed

    def _crew_cohorts_restore(self) -> None:
        """Restore crew schedules saved at the cohort rising edge."""
        saved = self._saved_crew_cohort_schedules
        for a in self.agents:
            orig = saved.get(int(a.agent_id))
            if orig is not None:
                a.schedule = list(orig)
        self._saved_crew_cohort_schedules = {}
        self._crew_cohort_witness["restored_epoch"] = self.epoch

    def crew_work_cohorts_witness(self) -> dict[str, Any]:
        """The per-cell work-cohort echo read into ``crew_window``."""
        directive = self._crew_cohorts_last_directive or {}
        out = {
            "mode": directive.get("mode"),
            "params": {
                k: v for k, v in directive.items() if k != "mode"
            },
            "schedules_held": len(self._saved_crew_cohort_schedules),
        }
        out.update(self._crew_cohort_witness)
        return out

    def _decay_and_deposit_pathogen_mass(self) -> None:
        """Legacy airborne decay, then shedders' surface/aerosol deposits."""
        # NOTE: Decay is now handled externally by the CONTAM transport
        # engine (py_contam_bridge) when available.  If no transport engine
        # is configured, the orchestrator falls back to the legacy flat
        # fallback airborne survival when external transport is disabled.
        if not self._external_transport:
            for zname in self._all_zone_names:
                self._zone_pathogen_mass[zname] *= (
                    self.clock.survival_from_half_life(
                        DEFAULT_AIRBORNE_HALF_LIFE_HOURS,
                    )
                )

        deposits: dict[str, float] = {}
        for agent in self.agents:
            if agent.is_infected and agent.current_shedding > 0:
                loc = agent.current_location
                if loc in self._zone_pathogen_mass:
                    deposited = agent.current_shedding * SURFACE_DEPOSITION_FRACTION
                    self._zone_pathogen_mass[loc] += deposited
                    deposits[loc] = deposits.get(loc, 0.0) + deposited
        self.last_epoch_airborne_deposits = deposits

    def _native_transmission(self, ashore_location: str) -> None:
        """Legacy monolithic transmission used when TransmissionCore is off.

        Groups agents by current zone and runs the per-zone contact draw for
        every zone except quarantine and ashore.
        """
        zone_occupants: dict[str, list[KorkinAgent]] = {z: [] for z in self._all_zone_names}
        zone_occupants["Isolated_In_Quarters"] = []
        zone_occupants[ashore_location] = []
        for agent in self.agents:
            loc = agent.current_location
            if loc in zone_occupants:
                zone_occupants[loc].append(agent)

        for zone_name, occupants in zone_occupants.items():
            if zone_name in ("Isolated_In_Quarters", ashore_location):
                continue
            self._native_transmission_in_zone(occupants)

    def _native_transmission_in_zone(self, occupants: list[KorkinAgent]) -> None:
        """Draw native-path infections among one zone's occupants."""
        shedders = [a for a in occupants if a.is_infected and a.current_shedding > 0]
        susceptible = [a for a in occupants
                       if a.infection_status == InfectionStatus.SUSCEPTIBLE]

        if not shedders or not susceptible:
            return

        total_shedding = sum(s.current_shedding for s in shedders)

        avg_r_pool = [1, 2, 1, 2, 1, 1, 1, 2, 1, 1, 1, 2]
        for target in susceptible:
            r0_draw = int(self.rng.choice(avg_r_pool))
            contact_shedding = total_shedding / max(len(occupants), 1) * r0_draw
            inf_prob = infection_probability(contact_shedding)
            if self.rng.random() < inf_prob:
                target.infection_status = InfectionStatus.INFECTED
                target.illness_status = IllnessStatus.NOT_ILL
                target.time_infected = 0
                target.acquired_particles = contact_shedding

    def _check_vsp_trigger(self) -> None:
        """Apply the VSP trigger and quarantine symptomatic agents.

        The reported-case fraction is cumulative reported passenger cases
        divided by the passenger complement, as specified by equation
        ``vsp-trigger`` in ``docs/reports/05_vsp.tex``.  It is one epoch stale
        by construction because sick calls for epoch *t* are generated in the
        surveillance phase after biology; that reporting lag is realistic.
        The default is reported passenger cases because the instantaneous
        prevalence form is unreachable at hourly resolution.
        """
        if self.vsp_trigger_rule == VSP_RULE_REPORTED_PASSENGER_CASES:
            threshold_reached = (
                self.vsp_reported_case_fraction >= self.vsp_threshold_fraction
            )
        else:
            total_pop = sum(1 for a in self.agents if not a.has_departed(self.epoch))
            total_ill = sum(
                1
                for a in self.agents
                if a.is_symptomatic and not a.has_departed(self.epoch)
            )
            vsp_threshold = int(self.vsp_threshold_fraction * total_pop)
            threshold_reached = total_ill >= vsp_threshold
        if self.vsp_isolation and threshold_reached and not self.vsp_triggered:
            self.vsp_triggered = True

        if self.vsp_triggered:
            confined = self.isolated_ids | self.quarantined_ids
            for agent in self.agents:
                if agent.is_symptomatic and agent.agent_id not in confined:
                    self.quarantined_ids.add(agent.agent_id)

    def _export_payload(self) -> dict[str, Any]:
        """Build the telemetry schema payload from current state."""
        agents_out = [a.to_schema_dict() for a in self.agents]
        spaces_out = {}
        for zone in self.zones:
            zname = zone["name"]
            per_pathogen = {}
            for pid, masses in self._multi_pathogen_mass.items():
                per_pathogen[pid] = float(masses.get(zname, 0.0))
            spaces_out[zname] = {
                "pathogen_mass": float(self._zone_pathogen_mass.get(zname, 0.0)),
                "pathogen_mass_by_id": per_pathogen,
                "microbiome_id": f"profile_{zname.lower()}",
            }
        return {
            "epoch": self.epoch,
            "agents": agents_out,
            "spaces": spaces_out,
            "vsp_triggered": self.vsp_triggered,
            "vsp_reported_case_fraction": self.vsp_reported_case_fraction,
        }

    @property
    def zone_pathogen_mass(self) -> dict[str, float]:
        """Read/write access to per-zone pathogen mass for CONTAM transport.

        Returns the aggregate (summed) mass across all pathogens.
        """
        return self._zone_pathogen_mass

    @zone_pathogen_mass.setter
    def zone_pathogen_mass(self, value: dict[str, float]) -> None:
        self._zone_pathogen_mass = value

    @property
    def multi_pathogen_mass(self) -> dict[str, dict[str, float]]:
        """Per-pathogen mass pools: {pathogen_id: {zone: mass}}."""
        return self._multi_pathogen_mass

    @multi_pathogen_mass.setter
    def multi_pathogen_mass(self, value: dict[str, dict[str, float]]) -> None:
        self._multi_pathogen_mass = value

    def initialize_pathogen(self, pathogen_id: str) -> None:
        """Set up zero-mass pools for a new pathogen across all zones."""
        self._multi_pathogen_mass[pathogen_id] = {
            z["name"]: 0.0 for z in self.zones
        }

    def get_pathogen_zone_mass(self, pathogen_id: str) -> dict[str, float]:
        """Get per-zone mass for a specific pathogen."""
        return self._multi_pathogen_mass.get(pathogen_id, {})

    def set_pathogen_zone_mass(
        self, pathogen_id: str, masses: dict[str, float],
    ) -> None:
        """Update per-zone mass for a specific pathogen."""
        self._multi_pathogen_mass[pathogen_id] = masses
        # Recompute aggregate
        self._recompute_aggregate_mass()

    def _recompute_aggregate_mass(self) -> None:
        """Recompute the aggregate zone_pathogen_mass from all pathogens."""
        agg: dict[str, float] = {z["name"]: 0.0 for z in self.zones}
        for pid, masses in self._multi_pathogen_mass.items():
            for zname, mass in masses.items():
                agg[zname] = agg.get(zname, 0.0) + mass
        self._zone_pathogen_mass = agg

    def enable_external_transport(self) -> None:
        """Disable internal flat decay — transport handled externally."""
        self._external_transport = True

    def enable_external_transmission(self) -> None:
        """Disable internal monolithic transmission — handled by TransmissionCore."""
        self._external_transmission = True

    def get_summary(self) -> dict[str, Any]:
        """Return a summary of the current population state."""
        total = len(self.agents)
        susceptible = sum(1 for a in self.agents if a.infection_status == InfectionStatus.SUSCEPTIBLE)
        infected = sum(1 for a in self.agents if a.is_infected)
        symptomatic = sum(1 for a in self.agents if a.is_symptomatic)
        recovered = sum(1 for a in self.agents if a.is_recovered)
        immune = sum(1 for a in self.agents if a.immune)
        isolated = len(self.isolated_ids)
        quarantined = len(self.quarantined_ids)

        # Agent class breakdown
        class_counts: dict[str, int] = {}
        for a in self.agents:
            class_counts[a.agent_class] = class_counts.get(a.agent_class, 0) + 1

        # Gender breakdown
        gender_counts: dict[str, int] = {}
        for a in self.agents:
            gender_counts[a.gender] = gender_counts.get(a.gender, 0) + 1

        return {
            "epoch": self.epoch,
            "total": total,
            "susceptible": susceptible,
            "infected": infected,
            "symptomatic": symptomatic,
            "recovered": recovered,
            "immune": immune,
            "isolated": isolated,
            "quarantined": quarantined,
            "vsp_triggered": self.vsp_triggered,
            "vsp_reported_case_fraction": self.vsp_reported_case_fraction,
            "agent_classes": class_counts,
            "gender_distribution": gender_counts,
        }

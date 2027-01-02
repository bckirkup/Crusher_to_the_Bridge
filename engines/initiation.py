"""Initiation: how a voyage starts with infection already aboard.

Two mechanisms, deliberately not one. **Boarding** is a prevalence: each
host in the full role complement is drawn with the measured per-person
probability of arriving already shedding, and because it is a prevalence the
host arrives somewhere
inside its own course, so its infection age has to be drawn rather than set to
zero. **Explicit seeds** are the scenario override: a stated number of index
cases at a stated epoch, additive with boarding by construction.

Boarding has two draw modes, because independent per-person draws are the
wrong shape for a pathogen nobody carries in the embarkation population. A
rare import — Andes virus, Ebola — arrives as one travelling party that was
exposed together at a common source: either no such party is aboard, or a
whole cabin group of them is. ``mode: party`` draws that all-or-nothing
cluster; ``mode: prevalence`` draws the independent Binomial that an endemic
community prevalence licenses. Rescaling the independent draw cannot produce a
clustered import, which is the archetype recorded in
``.agents/skills/model-parameter-provenance/SKILL.md``: a well-mixed pool
standing in for a small number of concentrated events.

With no ``initiation`` block in the config the plan is ``legacy`` and every
caller runs the paths it ran before, consuming exactly the draws it consumed
before. See ``docs/proposals/initiation_engine_spec.md`` for the design and
for what each configured coordinate means.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from typing import Any

import numpy as np

from engines.illness_duration import (
    DRAW_EMPIRICAL_SURVIVAL,
    IllnessDurationModel,
)
from engines.infection_dynamics_bridge import (
    IllnessStatus,
    InfectionStatus,
    resolve_dining_service_type,
)
from engines.natural_history import (
    DEFAULT_RECOVERY_DAY,
    draw_symptom_severity,
    host_age_band,
    incubation_days,
    severity_on_day,
)
from engines.transmission_core import (
    draw_emesis_schedule,
    draw_symptom_axes,
)

# Attempts allowed for the state draw before a host is left uninfected, used
# when the drawn state's window is empty for this host's own duration.
_STATE_MAX_DRAWS = 8

ROLE_PASSENGER = "passenger"
ROLE_CREW = "crew"
_ROLES = (ROLE_PASSENGER, ROLE_CREW)

STATE_NEVER_SYMPTOMATIC = "never_symptomatic"
STATE_PRESYMPTOMATIC = "presymptomatic"
STATE_CONVALESCENT = "convalescent"
# A host drawn from the RNA-positive prevalence whose age lands beyond the
# model-representable shedding window. It remains positive in the measurement
# that supplied prevalence, but sits outside the authored curve, so the engine
# can represent it only as non-shedding. This is a representability boundary,
# not an epidemiological clearance claim.
STATE_CLEARED = "cleared"
# Party mode only: infected at the common exposure, not yet shedding. A
# prevalent sample never contains it (a prevalence is of hosts shedding), and a
# party that has already had a case in it does not board, so it replaces the
# convalescent state there.
STATE_INCUBATING = "incubating"
# Ill at embarkation: a host caught inside its illness by the renewal
# partition, drawn by the symptomatic stream rather than the state split.
# Unlike ``cleared`` it holds an infection record and counts as an
# infectious introduction in ``drawn_by_role``.
STATE_SYMPTOMATIC = "symptomatic"
_STATES = (
    STATE_NEVER_SYMPTOMATIC, STATE_PRESYMPTOMATIC, STATE_CONVALESCENT,
    STATE_CLEARED, STATE_INCUBATING, STATE_SYMPTOMATIC,
)
# A declared host the pre-boarding assessment turns back: it never boards,
# holds no infection record, and is counted in the report's own
# ``screened_out`` tally rather than in ``composition`` (it was never part of
# the cohort the prevalence measurement describes) or ``drawn_by_role``.
STATE_SCREENED_OUT = "screened_out"

# The two boarding draw modes. Which one a pathogen uses is a claim about the
# embarkation population, not a tuning choice: a prevalence needs a measured
# per-person carriage rate to exist, and a rare import has none.
BOARDING_MODE_PREVALENCE = "prevalence"
BOARDING_MODE_PARTY = "party"
_BOARDING_MODES = (BOARDING_MODE_PREVALENCE, BOARDING_MODE_PARTY)

AGE_DRAW_ENGINE_WINDOW = "engine_window"
AGE_DRAW_STATIONARY_DETECTABLE = "stationary_detectable"
_AGE_DRAW_MODES = (AGE_DRAW_ENGINE_WINDOW, AGE_DRAW_STATIONARY_DETECTABLE)

RATE_MODE_SCREENING_PREVALENCE = "screening_prevalence"
RATE_MODE_RENEWAL = "renewal"
_RATE_MODES = (RATE_MODE_SCREENING_PREVALENCE, RATE_MODE_RENEWAL)

MODE_LEGACY = "legacy"
MODE_NONE = "none"
MODE_BOARDING = "boarding"
MODE_SEEDS = "seeds"
MODE_BOARDING_AND_SEEDS = "boarding+seeds"

# The artifact key always exists, so downstream analysis can tell a
# prevalence-based run from a legacy one without re-deriving it.
LEGACY_MANIFEST: dict[str, Any] = {"mode": MODE_LEGACY}

_ASYMPTOMATIC_SEVERITY = "asymptomatic"


@dataclass(frozen=True)
class BoardingParty:
    """One clustered import: a travelling party exposed at a common source.

    ``probability`` is per voyage, not per person — the chance that any such
    party embarks at all — and ``size`` is how many of it are infected when one
    does. The two are separate because they answer different questions and the
    literature supports them differently: whether an imported case sails is a
    route and season property, how large its travelling group is is not.
    """

    probability: float
    size: int
    role: str


@dataclass(frozen=True)
class PreboardingRoleSpec:
    """One role's pre-boarding assessment coordinates.

    ``declaration_compliance`` is the probability an eligible host declares
    a current symptom at all; ``recall_halflife_days`` lets that probability
    decay in days since onset, ``None`` being perfect recall;
    ``denial_probability`` is the chance a declared host is denied boarding.
    All three are operational sweep coordinates, not measurements: no point
    is licensed, and the corners (``compliance`` 0, ``denial_probability`` 0)
    are the no-screen boundary.
    """

    enabled: bool
    declaration_compliance: float
    recall_halflife_days: float | None
    reportable: bool
    denial_probability: float


@dataclass(frozen=True)
class PreboardingAssessment:
    """The VSP 4.1.1.2 pre-boarding symptom assessment for one pathogen.

    A boarder whose symptom onset falls inside ``lookback_days`` of
    embarkation is eligible for the declaration screen; a host with no onset
    yet is not, because the clause is onset-indexed. A declared crew case is
    a reportable AGE case at epoch 0 when ``reportable`` holds; a declared
    host of either role is denied boarding at ``denial_probability``. The
    reportable clause is crew-only: the manual's three-day reportable case
    definition covers crew, so a passenger ``reportable`` is a load error at
    resolution.
    """

    lookback_days: float
    crew: PreboardingRoleSpec
    passenger: PreboardingRoleSpec

    def for_role(self, role: str) -> PreboardingRoleSpec:
        """The role's own block."""
        return self.crew if role == ROLE_CREW else self.passenger


@dataclass(frozen=True)
class BoardingSpec:
    """One pathogen's boarding channel, as configured."""

    pathogen_id: str
    passenger_prevalence: float
    crew_prevalence: float
    never_symptomatic_fraction: float
    presymptomatic_share_of_presenting: float
    age_draw: str = AGE_DRAW_STATIONARY_DETECTABLE
    rate_mode: str = RATE_MODE_RENEWAL
    detectable_duration_days: float | None = None
    party: BoardingParty | None = None
    epoch: int = 0
    # Symptomatic-stream arm (renewal only): ``passenger_prevalence`` and
    # ``crew_prevalence`` then carry the asymptomatic share p_asym, and these
    # carry the symptomatic share p_sym of the same total prevalence.
    symptomatic_stream: bool = True
    symptomatic_passenger_prevalence: float = 0.0
    symptomatic_crew_prevalence: float = 0.0
    mean_illness_duration_days: float | None = None
    # The VSP 4.1.1.2 three-day pre-boarding assessment; ``None`` when the
    # block is absent, which consumes exactly the draws the pre-arm code did.
    preboarding: PreboardingAssessment | None = None
    non_operating_zero_crew_renewal_founders: bool = False

    @property
    def mode(self) -> str:
        """Which draw this pathogen boards by."""
        if self.party is None:
            return BOARDING_MODE_PREVALENCE
        return BOARDING_MODE_PARTY


@dataclass(frozen=True)
class ExplicitSeed:
    """One scenario-stated introduction."""

    pathogen_id: str
    count: int
    role: str | None
    epoch: int
    infection_age_days: float
    dose: float | None
    strain_id: str | None
    departure_day: float | None = None
    departure_hour_of_day: float | None = None
    onset_day: float | None = None
    placement_dining_service_type: str | None = None


@dataclass(frozen=True)
class InitiationPlan:
    """The resolved initiation configuration for one run."""

    boarding: tuple[BoardingSpec, ...]
    seeds: tuple[ExplicitSeed, ...]
    legacy: bool


@dataclass(frozen=True)
class BoardingReport:
    """What one pathogen's boarding draw actually produced.

    ``drawn_by_role`` counts infectious introductions only: a ``cleared``
    host is part of the drawn RNA-positive cohort and is counted in
    ``composition``, but holds no infection record and cannot infect anyone,
    so it is not an introduction and stays out of ``drawn_by_role``.
    """

    pathogen_id: str
    drawn_by_role: dict[str, int]
    composition: dict[str, int]
    # The pre-boarding assessment's manifest payload (per-role eligible,
    # declared, screened_out, preboarding_reportable plus the effective
    # coordinates) when the arm ran, and the ids the crew clause makes
    # reportable at epoch 0. ``screened_out`` stays off ``composition``:
    # a denied host was never aboard.
    preboarding: dict[str, Any] | None = None
    preboarding_reportable_ids: tuple[int, ...] = ()
    count_stream_witness: dict[str, Any] | None = None
    host_draw_witness: tuple[dict[str, Any], ...] = ()
    cleared_reconciliation: dict[str, Any] | None = None
    non_operating_zero_crew_renewal_founders: bool = False


# ── Configuration resolution ─────────────────────────────────────────────

def initiation_configured(cfg: dict[str, Any] | None) -> bool:
    """Whether this run declares an ``initiation`` block at all.

    Callers that must decide before the pathogen profiles are loaded — the
    engine's own pathogen-unaware index case — read this rather than resolving
    the plan.
    """
    return isinstance(cfg, dict) and cfg.get("initiation") is not None


def _fraction(value: Any, location: str, requirement: str) -> float:
    """Read one [0, 1] coordinate, naming the config key and the requirement."""
    if value is None:
        raise ValueError(f"{location} is unset: {requirement}")
    number = float(value)
    if not 0.0 <= number <= 1.0:
        raise ValueError(
            f"{location} = {number!r} is outside [0, 1]: {requirement}",
        )
    return number


def _known_pathogen(
    pathogen_id: str,
    location: str,
    pathogen_profiles: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    if pathogen_id not in pathogen_profiles:
        raise ValueError(
            f"{location} names pathogen {pathogen_id!r}, which is absent from "
            f"the loaded profiles {sorted(pathogen_profiles)}",
        )
    return pathogen_profiles[pathogen_id]


def _refuse_legacy_index_case(
    pathogen_id: str,
    location: str,
    profile: dict[str, Any],
    mechanism: str,
) -> None:
    """Refuse an initiation mechanism layered over ``profile.initial_infected``.

    Ownership is per pathogen, and an owned pathogen is dropped from legacy
    seeding: leaving the profile field set would make the run's index-case
    count silently the initiation block's rather than the profile's, so a
    sweep over ``initial_infected`` would move a label and nothing else.
    """
    if profile.get("initial_infected") is None:
        return
    raise ValueError(
        f"{location} {mechanism} while the {pathogen_id} profile carries "
        f"initial_infected={profile['initial_infected']!r}: initiation owns "
        f"{pathogen_id}, so that profile field would be ignored rather than "
        "honoured, and the resulting incidence would be attributable to "
        "neither. Null the profile field, or leave initiation without this "
        "pathogen",
    )


def _resolve_mode(block: dict[str, Any], location: str) -> str:
    """Which draw mode this block asks for, defaulting to the prevalence."""
    mode = str(block.get("mode") or BOARDING_MODE_PREVALENCE)
    if mode not in _BOARDING_MODES:
        raise ValueError(
            f"{location}.mode = {mode!r} is not one of "
            f"{list(_BOARDING_MODES)}: a boarding draw is either an "
            "independent per-person prevalence or one clustered party",
        )
    return mode


def _resolve_party(block: dict[str, Any], location: str) -> BoardingParty:
    """The ``party`` coordinates, refusing a prevalence alongside them.

    A block carrying both would be two mechanisms for one import, and the
    resulting count would be attributable to neither.
    """
    if block.get("prevalence"):
        raise ValueError(
            f"{location} is in party mode and also carries a prevalence: a "
            "clustered import and an independent per-person draw are "
            "alternative mechanisms, so keep one of them",
        )
    party = block.get("party") or {}
    size = int(party.get("size", 0) or 0)
    if size < 1:
        raise ValueError(
            f"{location}.party.size = {size} is below one: a party that "
            "boards has at least one infected member, and no party aboard "
            "is what party.probability expresses",
        )
    role = str(party.get("role") or ROLE_PASSENGER)
    if role not in _ROLES:
        raise ValueError(
            f"{location}.party.role = {role!r} is neither "
            f"{ROLE_PASSENGER!r} nor {ROLE_CREW!r}, and agent roles carry no "
            "other value",
        )
    return BoardingParty(
        probability=_fraction(
            party.get("probability"),
            f"{location}.party.probability",
            "it is the per-voyage chance that such a party embarks at all, "
            "so it is not defaulted from a per-person prevalence",
        ),
        size=size,
        role=role,
    )


def _resolve_prevalence(
    block: dict[str, Any], location: str,
) -> tuple[float, float]:
    """The two per-role boarding prevalences."""
    prevalence = block.get("prevalence") or {}
    requirement = "a boarding prevalence is a per-person probability"
    return (
        _fraction(
            prevalence.get(ROLE_PASSENGER),
            f"{location}.prevalence.passenger",
            requirement,
        ),
        _fraction(
            prevalence.get(ROLE_CREW),
            f"{location}.prevalence.crew",
            requirement,
        ),
    )


def _resolve_rate_mode(block: dict[str, Any], location: str) -> str:
    """Select screening prevalence or the incidence-duration renewal identity.

    Unstated, the mode is inferred from which input block the profile
    carries — ``renewal`` selects renewal, ``prevalence`` selects
    screening. An explicit ``rate_mode`` wins and must match the block
    present: the downstream resolvers reject a renewal selection over a
    prevalence block and vice versa.
    """
    stated = block.get("rate_mode")
    if stated is None:
        rate_mode = (
            RATE_MODE_RENEWAL if block.get("renewal") is not None
            else RATE_MODE_SCREENING_PREVALENCE
        )
    else:
        rate_mode = str(stated)
    if rate_mode not in _RATE_MODES:
        raise ValueError(
            f"{location}.rate_mode = {rate_mode!r} is not one of "
            f"{list(_RATE_MODES)}",
        )
    return rate_mode


def _resolve_age_draw(
    block: dict[str, Any], location: str, detectable_known: bool,
) -> str:
    """Select today's authored window or a stationary detectable window.

    Unstated, the stationary draw over the detectable window is the
    default where the profile carries the window it is stationary over;
    a profile with no detectable duration anywhere stays on the
    historical ``engine_window``, which is also selectable explicitly.
    """
    age_draw = str(block.get("age_draw") or (
        AGE_DRAW_STATIONARY_DETECTABLE if detectable_known
        else AGE_DRAW_ENGINE_WINDOW
    ))
    if age_draw not in _AGE_DRAW_MODES:
        raise ValueError(
            f"{location}.age_draw = {age_draw!r} is not one of "
            f"{list(_AGE_DRAW_MODES)}",
        )
    return age_draw


def _resolve_renewal(
    block: dict[str, Any], location: str, never: float,
) -> tuple[float, float, float]:
    """Derive role prevalences from community incidence and detectability."""
    if block.get("prevalence") is not None:
        raise ValueError(
            f"{location} is in renewal mode and also carries a prevalence: "
            "two mechanisms for one rate make the resulting count "
            "attributable to neither",
        )
    incidence = _renewal_incidence(block, location)
    renewal = block.get("renewal") or {}
    detectable = renewal.get("detectable_duration_days")
    if detectable is None:
        raise ValueError(
            f"{location}.renewal.detectable_duration_days is unset: renewal "
            "requires a mean detectable duration in days",
        )
    detectable_days = float(detectable)
    if detectable_days < 0.0:
        raise ValueError(
            f"{location}.renewal.detectable_duration_days = {detectable_days} "
            "is negative",
        )
    presenting = 1.0 - never
    if presenting <= 0.0:
        raise ValueError(
            f"{location}.state_split.never_symptomatic_fraction = {never} "
            "leaves no presenting fraction for renewal incidence",
        )
    derived = tuple(
        _fraction(
            (float(incidence[role]) / 1000.0) / presenting
            * (detectable_days / 365.25),
            f"{location}.derived_prevalence.{role}",
            "renewal-derived prevalence must remain in [0, 1]",
        )
        for role in _ROLES
    )
    return derived[0], derived[1], detectable_days


def _parse_zero_crew_renewal_ablation(
    block: dict[str, Any], location: str,
) -> bool:
    raw = block.get("non_operating_zero_crew_renewal_founders", False)
    if not isinstance(raw, bool):
        raise ValueError(
            f"{location}.non_operating_zero_crew_renewal_founders must be a "
            f"boolean, got {type(raw).__name__}",
        )
    return raw


def _renewal_incidence(
    block: dict[str, Any], location: str,
) -> dict[str, float]:
    """The per-role case-incidence rates a renewal block declares."""
    renewal = block.get("renewal") or {}
    incidence = renewal.get("case_incidence_per_1000_py") or {}
    missing = [role for role in _ROLES if incidence.get(role) is None]
    if missing:
        raise ValueError(
            f"{location}.renewal.case_incidence_per_1000_py is missing "
            f"{', '.join(missing)}",
        )
    out = {role: float(incidence[role]) for role in _ROLES}
    if _parse_zero_crew_renewal_ablation(block, location):
        out[ROLE_CREW] = 0.0
    return out


_SYMPTOMATIC_STREAM_KEYS = frozenset({"enabled", "notes"})


def _mean_illness_duration_days(profile: dict[str, Any]) -> float:
    """E[T] for the symptomatic-stream partition, from the profile.

    Under ``illness_duration.draw: empirical_survival`` the mean of the
    authored survival table; under ``point`` or an absent block the point
    ``recovery_day``. It is a population quantity, so the per-host chronic
    recovery adjustment does not enter it.
    """
    model = IllnessDurationModel.from_mapping(
        profile.get("illness_duration"),
    )
    if model is not None and model.draw == DRAW_EMPIRICAL_SURVIVAL:
        return model.mean_days()
    return float(profile.get("recovery_day", DEFAULT_RECOVERY_DAY))


def _resolve_symptomatic_stream(
    block: dict[str, Any],
    location: str,
    profile: dict[str, Any],
    rate_mode: str,
    party: BoardingParty | None,
    passenger_total: float,
    crew_total: float,
) -> tuple[bool, float, float, float | None]:
    """Partition each role's renewal prevalence into ill and not-ill shares.

    The identity is the derivation of record in
    ``docs/norovirus/symptomatic_boarding_stream.md``: of the D detectable
    days an infection contributes, the ill ones number T for a presenting
    host, so p_sym = (I/1000)·(E[T]/365.25) — case incidence times illness
    duration, the never-symptomatic correction cancelling — and
    p_asym = p_total − p_sym. The two streams draw the same total the
    renewal arm already draws; this is a partition, not an addition.
    """
    raw = block.get("symptomatic_stream")
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise ValueError(
            f"{location}.symptomatic_stream must be a mapping, got "
            f"{type(raw).__name__}",
        )
    unknown = sorted(set(raw) - _SYMPTOMATIC_STREAM_KEYS)
    if unknown:
        raise ValueError(
            f"{location}.symptomatic_stream has unknown keys: {unknown}",
        )
    if not raw.get("enabled", rate_mode == RATE_MODE_RENEWAL):
        return False, 0.0, 0.0, None
    if party is not None:
        raise ValueError(
            f"{location}.symptomatic_stream cannot be combined with party "
            "mode: a party sets its own cluster size and its incubating "
            "state replaces convalescent, so there is no illness-day "
            "partition to draw it from",
        )
    if rate_mode != RATE_MODE_RENEWAL:
        raise ValueError(
            f"{location}.symptomatic_stream requires rate_mode "
            f"{RATE_MODE_RENEWAL!r}: the screening_prevalence series is a "
            "measured asymptomatic-carriage rate with no illness-day "
            "decomposition, so no partition of it exists and a second "
            "stream on top of it would double-count",
        )
    incidence = _renewal_incidence(block, location)
    mean_days = _mean_illness_duration_days(profile)
    sym = {
        role: (incidence[role] / 1000.0) * (mean_days / 365.25)
        for role in _ROLES
    }
    totals = {ROLE_PASSENGER: passenger_total, ROLE_CREW: crew_total}
    if any(totals[role] - sym[role] < 0.0 for role in _ROLES):
        raise ValueError(
            f"{location}.symptomatic_stream derives p_sym = "
            f"{sym[ROLE_PASSENGER]} passenger / {sym[ROLE_CREW]} crew above "
            "the renewal totals: a mean illness duration longer than the "
            "detectable duration makes the partition invalid",
        )
    return True, sym[ROLE_PASSENGER], sym[ROLE_CREW], mean_days


_PREBOARDING_KEYS = frozenset({
    "lookback_days", "crew", "passenger", "notes",
})
_PREBOARDING_ROLE_KEYS = frozenset({
    "enabled", "declaration_compliance", "recall_halflife_days",
    "reportable", "denial_probability",
})
# The sourced coordinate: VSP 2018 Operations Manual 4.1.1.2 (manual p. 31 /
# PDF p. 60) indexes the reportable window to three days before boarding.
_PREBOARDING_DEFAULT_LOOKBACK_DAYS = 3.0
# Role defaults when a key is unstated: the crew declaration is the clause
# the manual actually writes, so the reference block declares at full
# compliance and reports; the passenger side is industry practice VSP is
# silent on, so its block defaults to the no-screen corner.
# The arm a renewal-mode block gets when ``preboarding_assessment`` is
# unstated: the sourced crew clause, declared and reportable, no denial.
# Everything else is the role defaults (crew compliance 1.0, null
# halflife; passenger disabled at the no-screen corner).
_PREBOARDING_REFERENCE_BLOCK: dict[str, Any] = {
    "lookback_days": _PREBOARDING_DEFAULT_LOOKBACK_DAYS,
    "crew": {"enabled": True},
    "passenger": {"enabled": False},
}
_PREBOARDING_ROLE_DEFAULTS: dict[str, dict[str, Any]] = {
    ROLE_CREW: {
        "declaration_compliance": 1.0,
        "reportable": True,
    },
    ROLE_PASSENGER: {
        "declaration_compliance": 0.0,
        "reportable": False,
    },
}


def _resolve_preboarding_role(
    raw: Any, role: str, location: str,
) -> PreboardingRoleSpec:
    """One role's ``preboarding_assessment`` sub-block, defaults applied."""
    role_location = f"{location}.{role}"
    defaults = _PREBOARDING_ROLE_DEFAULTS[role]
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise ValueError(
            f"{role_location} must be a mapping, got {type(raw).__name__}",
        )
    unknown = sorted(set(raw) - _PREBOARDING_ROLE_KEYS)
    if unknown:
        raise ValueError(
            f"{role_location} has unknown keys: {unknown}; the admissible "
            f"keys are {sorted(_PREBOARDING_ROLE_KEYS)}",
        )
    compliance = _fraction(
        raw.get(
            "declaration_compliance", defaults["declaration_compliance"],
        ),
        f"{role_location}.declaration_compliance",
        "it is the probability an eligible host declares; there is no "
        "licensed point, and 0 is the admissible no-screen corner",
    )
    halflife = raw.get("recall_halflife_days")
    if halflife is not None:
        halflife = float(halflife)
        if halflife <= 0.0:
            raise ValueError(
                f"{role_location}.recall_halflife_days = {halflife!r} must "
                "be positive; null states perfect recall, a non-positive "
                "halflife is no decay model",
            )
    reportable = bool(
        raw.get("reportable", defaults["reportable"]),
    )
    if reportable and role == ROLE_PASSENGER:
        raise ValueError(
            f"{role_location}.reportable = true names a reportable case the "
            "case definition does not license: the VSP 4.1.1.2 three-day "
            "reportable AGE clause is crew-only",
        )
    denial = _fraction(
        raw.get("denial_probability", 0.0),
        f"{role_location}.denial_probability",
        "it is the probability a declared host is denied boarding; VSP is "
        "silent on denial, so 0 is the admissible corner and any positive "
        "value is a stated industry-practice arm",
    )
    return PreboardingRoleSpec(
        enabled=bool(raw.get("enabled", False)),
        declaration_compliance=compliance,
        recall_halflife_days=halflife,
        reportable=reportable,
        denial_probability=denial,
    )


def _resolve_preboarding(
    block: dict[str, Any], location: str, rate_mode: str,
) -> PreboardingAssessment | None:
    """The ``preboarding_assessment`` block, or ``None`` when unstated.

    Under renewal mode an unstated block resolves to the reference arm —
    the sourced crew clause at full compliance, no denial — because a
    renewal cohort carries the symptomatic stream the clause reads.
    Under screening prevalence an unstated block stays ``None``: that arm
    has no symptomatic stream to assess and remains bit-identical to the
    historical draw. An explicit block always wins; a block whose roles
    are both ``enabled: false`` resolves but also draws nothing. The
    declaration form is c * 2 ** (-a / h) in days since onset ``a``; the
    derivation of record is ``docs/norovirus/preboarding_assessment.md``.
    """
    raw = block.get("preboarding_assessment")
    if raw is None:
        if rate_mode != RATE_MODE_RENEWAL:
            return None
        raw = _PREBOARDING_REFERENCE_BLOCK
    assessment_location = f"{location}.preboarding_assessment"
    if not isinstance(raw, dict):
        raise ValueError(
            f"{assessment_location} must be a mapping, got "
            f"{type(raw).__name__}",
        )
    unknown = sorted(set(raw) - _PREBOARDING_KEYS)
    if unknown:
        raise ValueError(
            f"{assessment_location} has unknown keys: {unknown}; the "
            f"admissible keys are {sorted(_PREBOARDING_KEYS)}",
        )
    lookback = float(
        raw.get("lookback_days", _PREBOARDING_DEFAULT_LOOKBACK_DAYS),
    )
    if lookback < 0.0:
        raise ValueError(
            f"{assessment_location}.lookback_days = {lookback!r} is "
            "negative; the window counts days of onset back from boarding",
        )
    return PreboardingAssessment(
        lookback_days=lookback,
        crew=_resolve_preboarding_role(
            raw.get(ROLE_CREW), ROLE_CREW, assessment_location,
        ),
        passenger=_resolve_preboarding_role(
            raw.get(ROLE_PASSENGER), ROLE_PASSENGER, assessment_location,
        ),
    )


def _resolve_epoch(
    block: dict[str, Any], profile: dict[str, Any], location: str,
) -> int:
    """Which port call this cohort embarks at, the sailing port by default.

    A staged bundle introduces its pathogens at successive port calls, and
    that schedule is the profile's ``introduction_epoch``: it survives the
    migration off the fiat index case, because *when* a pathogen arrives and
    *how many* arrive are different claims. A block may state its own epoch to
    override the profile's.
    """
    stated = block.get("epoch")
    epoch = int(
        profile.get("introduction_epoch", 0) or 0 if stated is None
        else stated,
    )
    if epoch < 0:
        raise ValueError(
            f"{location}.epoch = {epoch} is negative, and the voyage has no "
            "port call before it sails",
        )
    return epoch


def _resolve_boarding_spec(
    pathogen_id: str,
    block: dict[str, Any],
    pathogen_profiles: dict[str, dict[str, Any]],
) -> BoardingSpec:
    """One ``initiation.boarding.<pathogen>`` block, fully validated."""
    location = f"initiation.boarding.{pathogen_id}"
    profile = _known_pathogen(pathogen_id, location, pathogen_profiles)
    _refuse_legacy_index_case(pathogen_id, location, profile, "is enabled")
    split = block.get("state_split") or {}
    never = _fraction(
        split.get("never_symptomatic_fraction"),
        f"{location}.state_split.never_symptomatic_fraction",
        "no value for it is licensed in "
        "docs/parameter_provenance_register.md, so enabling boarding "
        "requires setting it explicitly rather than defaulting it",
    )
    rate_mode = _resolve_rate_mode(block, location)
    party = (
        _resolve_party(block, location)
        if _resolve_mode(block, location) == BOARDING_MODE_PARTY
        else None
    )
    if party is not None:
        if rate_mode == RATE_MODE_RENEWAL:
            raise ValueError(
                f"{location}.rate_mode = {rate_mode!r} is an import-rate "
                "mechanism and cannot be combined with party mode, "
                "which sets its own cluster size",
            )
        passenger, crew = 0.0, 0.0
        detectable_days = None
    elif rate_mode == RATE_MODE_RENEWAL:
        passenger, crew, detectable_days = _resolve_renewal(
            block, location, never,
        )
    else:
        passenger, crew = _resolve_prevalence(block, location)
        detectable_days = None
    age_draw = _resolve_age_draw(
        block, location,
        detectable_known=(
            detectable_days is not None
            or profile.get("detectable_duration_days") is not None
        ),
    )
    if (
        detectable_days is None
        and age_draw == AGE_DRAW_STATIONARY_DETECTABLE
    ):
        detectable = profile.get("detectable_duration_days")
        if detectable is None:
            raise ValueError(
                f"{location} asks for stationary_detectable ages while the "
                f"{pathogen_id} profile carries no "
                "detectable_duration_days: a stationary draw needs the "
                "measurement window it is stationary over; supply it or "
                f"state age_draw: {AGE_DRAW_ENGINE_WINDOW!r} explicitly",
            )
        detectable_days = float(detectable)
    (
        symptomatic_stream,
        symptomatic_passenger,
        symptomatic_crew,
        mean_illness_days,
    ) = _resolve_symptomatic_stream(
        block, location, profile, rate_mode, party, passenger, crew,
    )
    if symptomatic_stream:
        # The streams are a partition of one total: the symptomatic share is
        # drawn by its own draw and the asymptomatic draw keeps the rest, so
        # enabling the stream cannot grow the cohort.
        passenger -= symptomatic_passenger
        crew -= symptomatic_crew
    return BoardingSpec(
        pathogen_id=pathogen_id,
        passenger_prevalence=passenger,
        crew_prevalence=crew,
        never_symptomatic_fraction=never,
        presymptomatic_share_of_presenting=_fraction(
            split.get("presymptomatic_share_of_presenting"),
            f"{location}.state_split.presymptomatic_share_of_presenting",
            "it is a share of the imported hosts that do present",
        ),
        age_draw=age_draw,
        rate_mode=rate_mode,
        detectable_duration_days=detectable_days,
        party=party,
        epoch=_resolve_epoch(block, profile, location),
        symptomatic_stream=symptomatic_stream,
        symptomatic_passenger_prevalence=symptomatic_passenger,
        symptomatic_crew_prevalence=symptomatic_crew,
        mean_illness_duration_days=mean_illness_days,
        preboarding=_resolve_preboarding(block, location, rate_mode),
        non_operating_zero_crew_renewal_founders=_parse_zero_crew_renewal_ablation(
            block, location,
        ),
    )


def _boarding_enabled(block: Any, whole: dict[str, Any]) -> bool:
    """Whether one pathogen's block is on, under the channel's own switch.

    A per-pathogen ``enabled: false`` is the fiat opt-out: the profile bundle
    ships every pathogen's boarding coordinates, and an arm that wants a fiat
    index case for one of them withdraws that one rather than the channel.
    """
    if not whole.get("enabled", False):
        return False
    return bool((block or {}).get("enabled", True))


def _merge_block(base: Any, override: Any) -> Any:
    """Config over profile, one nested mapping level at a time; null erases."""
    if not isinstance(base, dict) or not isinstance(override, dict):
        return override
    merged = dict(base)
    for key, value in override.items():
        merged[key] = _merge_block(base.get(key), value)
    return merged


def profile_boarding_block(profile: dict[str, Any]) -> dict[str, Any] | None:
    """The boarding coordinates a pathogen profile ships, if it ships any.

    The profile is where a pathogen's own defaults live, so that each bundle
    carries the coordinates for exactly the pathogens it loads: a ship-wide
    config cannot name pathogens from a bundle it does not load, and an arm
    that narrows its profiles must not inherit blocks for the ones it dropped.
    """
    block = profile.get("boarding")
    return dict(block) if isinstance(block, dict) else None


def boarding_blocks(
    raw: dict[str, Any],
    pathogen_profiles: dict[str, dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Effective per-pathogen blocks: profile defaults under config overrides.

    Every loaded profile that ships a ``boarding`` block is a candidate, and so
    is every pathogen the config names — a config block over an unloaded
    pathogen stays an error, since nothing would honour it.
    """
    blocks: dict[str, dict[str, Any]] = {}
    for pathogen_id, profile in pathogen_profiles.items():
        shipped = profile_boarding_block(profile)
        if shipped is not None:
            blocks[str(pathogen_id)] = shipped
    for pathogen_id, block in raw.items():
        if pathogen_id == "enabled":
            continue
        merged = _merge_block(blocks.get(str(pathogen_id), {}), block or {})
        if isinstance(block, dict):
            stated = block.get("rate_mode")
            if (
                stated == RATE_MODE_RENEWAL
                and "prevalence" not in block
            ):
                # A profile ships its screening prevalence unconditionally,
                # so a config arm selecting renewal withdraws it here; a
                # config that states both still fails the two-mechanisms
                # check downstream.
                merged.pop("prevalence", None)
            elif (
                stated == RATE_MODE_SCREENING_PREVALENCE
                and "renewal" not in block
            ):
                # Symmetric direction: a profile on the renewal arm keeps
                # its renewal block, which a config arm selecting screening
                # prevalence withdraws the same way.
                merged.pop("renewal", None)
        blocks[str(pathogen_id)] = merged
    return blocks


def _resolve_boarding(
    raw: dict[str, Any],
    pathogen_profiles: dict[str, dict[str, Any]],
) -> tuple[BoardingSpec, ...]:
    """Every enabled pathogen block, profile defaults under config overrides.

    The per-pathogen ``enabled: false`` survives the merge, so an arm can
    withdraw one pathogen's boarding (its fiat opt-out) while the bundle's
    other pathogens keep theirs.
    """
    if not raw.get("enabled", False):
        return ()
    return tuple(
        _resolve_boarding_spec(pathogen_id, block, pathogen_profiles)
        for pathogen_id, block in sorted(boarding_blocks(raw, pathogen_profiles).items())
        if _boarding_enabled(block, raw)
    )


def _resolve_seed(
    index: int,
    raw: dict[str, Any],
    pathogen_profiles: dict[str, dict[str, Any]],
) -> ExplicitSeed:
    location = f"initiation.explicit_seeds[{index}]"
    pathogen_id = str(raw.get("pathogen") or "")
    profile = _known_pathogen(
        pathogen_id, f"{location}.pathogen", pathogen_profiles,
    )
    _refuse_legacy_index_case(
        pathogen_id, location, profile, "seeds that pathogen",
    )
    dose = raw.get("dose")
    strain = raw.get("strain")
    return ExplicitSeed(
        pathogen_id=pathogen_id,
        count=_seed_count(raw, location),
        role=_seed_role(raw, location),
        epoch=int(raw.get("epoch", 0)),
        infection_age_days=_seed_infection_age_days(raw, location),
        dose=None if dose is None else float(dose),
        strain_id=None if strain is None else str(strain),
        departure_day=_seed_departure_day(raw, location),
        departure_hour_of_day=_seed_departure_hour_of_day(raw, location),
        onset_day=_seed_onset_day(raw, location),
        placement_dining_service_type=_seed_placement_service_type(
            raw, location,
        ),
    )


def _seed_count(raw: dict[str, Any], location: str) -> int:
    count = int(raw.get("count", 1))
    if count < 0:
        raise ValueError(
            f"{location}.count = {count} is negative: a seed introduces a "
            "non-negative number of hosts",
        )
    return count


def _seed_role(raw: dict[str, Any], location: str) -> str | None:
    role = raw.get("role")
    if role is not None and str(role) not in _ROLES:
        raise ValueError(
            f"{location}.role = {role!r} is neither {ROLE_PASSENGER!r}, "
            f"{ROLE_CREW!r} nor null, and agent roles carry no other value",
        )
    return None if role is None else str(role)


def _seed_infection_age_days(raw: dict[str, Any], location: str) -> float:
    age_days = float(raw.get("infection_age_days", 0.0) or 0.0)
    if age_days < 0.0:
        raise ValueError(
            f"{location}.infection_age_days = {age_days} is negative: an "
            "infection age is measured forward from acquisition",
        )
    return age_days


def _seed_departure_day(raw: dict[str, Any], location: str) -> float | None:
    departure_day = raw.get("departure_day")
    if departure_day is None:
        return None
    departure_day = float(departure_day)
    if not math.isfinite(departure_day) or departure_day < 0.0:
        raise ValueError(
            f"{location}.departure_day = {departure_day} is not a "
            "finite non-negative day: a host that departs does so on a "
            "declared voyage day, and a host that never does leaves the "
            "key unset",
        )
    return departure_day


def _seed_departure_hour_of_day(
    raw: dict[str, Any], location: str,
) -> float | None:
    """The assumed hour inside the sourced departure day, if declared."""
    hour = raw.get("departure_hour_of_day")
    if hour is None:
        return None
    hour = float(hour)
    if not math.isfinite(hour) or hour < 0.0 or hour >= 24.0:
        raise ValueError(
            f"{location}.departure_hour_of_day = {hour} is not a finite "
            "hour in [0, 24): the day is the sourced calendar coordinate "
            "and the hour is the separate assumed clock coordinate",
        )
    if raw.get("departure_day") is None:
        raise ValueError(
            f"{location}.departure_hour_of_day requires departure_day: "
            "an assumed hour cannot stand apart from its sourced date",
        )
    departure_day = float(raw.get("departure_day"))
    if departure_day != int(departure_day):
        raise ValueError(
            f"{location}.departure_hour_of_day requires an integer "
            "departure_day: keep the sourced day and assumed hour in "
            "separate fields rather than encoding both in one fraction",
        )
    return hour


def _seed_onset_day(raw: dict[str, Any], location: str) -> float | None:
    onset_day = raw.get("onset_day")
    if onset_day is None:
        return None
    onset_day = float(onset_day)
    if not math.isfinite(onset_day):
        raise ValueError(
            f"{location}.onset_day = {onset_day} is not finite: a "
            "declared onset is a voyage day and may be signed (onset "
            "before the seed's own epoch), never nan or infinite",
        )
    return onset_day


def _seed_placement_service_type(
    raw: dict[str, Any], location: str,
) -> str | None:
    placement = raw.get("placement")
    if placement is None:
        return None
    if not isinstance(placement, dict):
        raise ValueError(
            f"{location}.placement must be a mapping, got "
            f"{type(placement).__name__}",
        )
    unknown = set(placement) - {"dining_service_type"}
    if unknown:
        raise ValueError(
            f"{location}.placement keys {sorted(unknown)} are not "
            "placement fields; allowed: ['dining_service_type']",
        )
    service_type = placement.get("dining_service_type")
    if service_type is None:
        return None
    if not isinstance(service_type, str) or not service_type:
        raise ValueError(
            f"{location}.placement.dining_service_type must be a "
            f"non-empty string, got {service_type!r}",
        )
    return service_type


def resolve_initiation_plan(
    cfg: dict[str, Any] | None,
    pathogen_profiles: dict[str, dict[str, Any]],
) -> InitiationPlan:
    """Resolve ``cfg['initiation']`` into a validated plan.

    With no ``initiation`` key the plan is ``legacy`` and every caller keeps
    its present behaviour, down to the draws it consumes. Every other outcome
    is validated eagerly: a misconfigured boarding channel is a load error, not
    a silently defaulted run.
    """
    raw = (cfg or {}).get("initiation")
    if raw is None:
        return InitiationPlan((), (), legacy=True)
    if not isinstance(raw, dict):
        raise ValueError(
            f"initiation must be a mapping, got {type(raw).__name__}",
        )
    boarding = _resolve_boarding(raw.get("boarding") or {}, pathogen_profiles)
    seeds = tuple(
        _resolve_seed(index, seed or {}, pathogen_profiles)
        for index, seed in enumerate(raw.get("explicit_seeds") or ())
    )
    return InitiationPlan(boarding, seeds, legacy=False)


# ── The boarding draw ────────────────────────────────────────────────────

def _eligible(agent: Any, pathogen_id: str, role: str | None = None) -> bool:
    """Whether this host can be given a boarding or seeded infection (ADV-147).

    Aligned with ``_prevalence_boarding_eligible`` so ``prevalence``,
    ``party``, and ``explicit_seeds`` draw over identical role-complement
    denominators (``cross_mode_denominator_parity == 1.000``); pathogen-scoped
    embarkation immunity is overridden on admission rather than shrinking the
    eligible denominator.
    """
    if role is not None and str(getattr(agent, "role", "")) != role:
        return False
    return not (
        agent.is_infected_with(pathogen_id)
        or agent.infection_status == InfectionStatus.RECOVERED
    )


def _prevalence_boarding_eligible(
    agent: Any,
    pathogen_id: str,
    role: str,
) -> bool:
    """Whether this host can realise a population-level prevalent infection.

    Boarding prevalence is measured over the whole role complement, not over
    the model's embarkation-immune compartment. An immune host may therefore
    board already infected; infection overrides that immune state below.
    Active infection and recovery still exclude the host because they are
    states of the same pathogen episode being assigned.
    """
    if str(getattr(agent, "role", "")) != role:
        return False
    return not (
        agent.is_infected_with(pathogen_id)
        or agent.infection_status == InfectionStatus.RECOVERED
    )


def _full_role_counts(agents: list[Any]) -> dict[str, int]:
    """The population-level role denominators for a boarding prevalence draw."""
    return {
        role: sum(1 for agent in agents if str(getattr(agent, "role", "")) == role)
        for role in _ROLES
    }


def _host_duration(
    agent: Any, pathogen_id: str, profile: dict[str, Any],
) -> float:
    """This host's own shedding duration, read as ``clearance_days`` reads it.

    A host property, not a draw. The chronic-shedder branch has already run at
    initialization, over the immunocompromised hosts it is defined on, so a
    chronic host carries its stamped duration here and every other host
    carries the profile's. Nothing in initiation re-draws it: running the
    ``chronic_shedder_fraction`` Bernoulli over boarding hosts would promote a
    share of *immunocompromised hosts* into a share of *all infections*.
    """
    assigned = agent.get_chronic_shedding_duration(pathogen_id)
    if assigned is not None:
        return float(assigned)
    recovery_day = float(profile.get("recovery_day", DEFAULT_RECOVERY_DAY))
    return float(profile.get("shedding_duration_days", recovery_day))


def _host_susceptibility(
    agent: Any, pathogen_id: str, profile: dict[str, Any],
) -> float:
    """Host relative acquisition susceptibility for boarding founder weighting (ADV-147).

    Prevalent founders are sampled from prior incidence, which scales with host
    susceptibility (e.g. FUT2 non-secretors carry 0.20 relative susceptibility
    so their biological incidence share is 0.04 / 0.84 = 4.76%, not 20.0%).
    """
    susc_map = getattr(agent, "susceptibility_multiplier", None)
    base_susc = float(profile.get("base_susceptibility", 1.0) or 1.0)
    if isinstance(susc_map, dict) and pathogen_id in susc_map:
        susc = float(susc_map[pathogen_id])
    else:
        susc = base_susc
    sec_map = getattr(agent, "secretor_negative_by_pathogen", None)
    is_sec_neg = bool(isinstance(sec_map, dict) and sec_map.get(pathogen_id, False))
    if is_sec_neg and "secretor_negative_fraction" in profile:
        rel = float(
            profile.get("secretor_negative_relative_susceptibility", 0.0) or 0.0,
        )
        if abs(susc - base_susc) <= 1e-12 and not math.isclose(
            rel, 1.0, rel_tol=0.0, abs_tol=1e-12,
        ):
            susc = base_susc * rel
    elif is_sec_neg and "innate_nonsusceptible_fraction" in profile:
        if abs(susc - base_susc) <= 1e-12:
            susc = 0.0
    return max(0.0, susc)


def _select_prevalent(
    pool: list[Any],
    count: int,
    pathogen_id: str,
    profile: dict[str, Any],
    rng: np.random.Generator,
) -> Any:
    """Choose which of the eligible hosts board, weighted by susceptibility and episode length.

    A prevalent sample weights hosts by prior acquisition incidence (host
    pathogen susceptibility, ADV-147) multiplied by episode length (chronic
    length bias): a non-secretor with 0.20 relative susceptibility enters at
    0.20x weight per unit shedding duration, landing non-secretor founder share
    at the biological incidence share (4.76% for 20% Se- at 0.20 relative
    susceptibility).
    """
    size = min(count, len(pool))
    weights = np.asarray(
        [
            _host_duration(agent, pathogen_id, profile)
            * _host_susceptibility(agent, pathogen_id, profile)
            for agent in pool
        ],
        dtype=float,
    )
    positive = int((weights > 0.0).sum())
    total = float(weights[weights > 0.0].sum())
    if total <= 0.0 or positive == 0:
        return rng.choice(pool, size=size, replace=False)
    return rng.choice(
        pool, size=min(size, positive), replace=False, p=weights / total,
    )


def _draw_state(spec: BoardingSpec, rng: np.random.Generator) -> str:
    """Draw the boarding state from the two configured split coordinates.

    The presenting-but-not-presymptomatic remainder is convalescent in a
    prevalent sample and still incubating in a travelling party.
    """
    never = spec.never_symptomatic_fraction
    presenting = 1.0 - never
    share = spec.presymptomatic_share_of_presenting
    remainder = (
        STATE_INCUBATING if spec.party is not None else STATE_CONVALESCENT
    )
    states = (STATE_NEVER_SYMPTOMATIC, STATE_PRESYMPTOMATIC, remainder)
    weights = np.asarray(
        [never, presenting * share, presenting * (1.0 - share)], dtype=float,
    )
    total = float(weights.sum())
    if total <= 0.0:
        return STATE_NEVER_SYMPTOMATIC
    return str(rng.choice(states, p=weights / total))


def _state_window(
    state: str,
    incubation_days: float,
    presymptomatic_days: float,
    recovery_day: float,
    duration_days: float,
    age_draw: str = AGE_DRAW_ENGINE_WINDOW,
    detectable_duration_days: float | None = None,
) -> tuple[float, float] | None:
    """The days-since-infection window this state occupies for this host.

    ``None`` when the window is empty — a convalescent host needs a shedding
    duration that outlasts its illness — and the caller then redraws the
    state.

    The convalescent window runs ``recovery_day`` to ``shedding_duration_days``
    and so spans the symptomatic curve's own peak; and in a stationary
    prevalent sample days-since-infection is uniform over the *detectable*
    duration (Atmar 2008: 28 days), not over the model-representable shedding
    duration. Both caveats are quantified in docs/literature/
    consensus_tranche_42_boarding_prevalence_renewal_check.md, finding B.
    """
    shedding_onset = max(0.0, incubation_days - presymptomatic_days)
    low = shedding_onset
    if state == STATE_PRESYMPTOMATIC:
        high = incubation_days
    elif state == STATE_NEVER_SYMPTOMATIC:
        high = incubation_days + duration_days
        if age_draw == AGE_DRAW_STATIONARY_DETECTABLE:
            # Atmar's detectable duration runs from infection while
            # shedding_duration_days is indexed from incubation by the
            # engine's curve; keep that origin mismatch visible rather than
            # silently harmonising the two clocks.
            high = max(high, detectable_duration_days or 0.0)
    elif state == STATE_CONVALESCENT:
        low = incubation_days + recovery_day
        high = incubation_days + duration_days
        if age_draw == AGE_DRAW_STATIONARY_DETECTABLE:
            high = max(high, detectable_duration_days or 0.0)
    elif state == STATE_INCUBATING:
        low, high = 0.0, shedding_onset
    else:
        # STATE_CLEARED is an outcome of the age draw, never an input to a
        # window; any other unrecognised state has no authored window either.
        return None
    if high <= low:
        return None
    return low, high


def _draw_incubation_days(
    agent: Any,
    pathogen_id: str,
    profile: dict[str, Any],
    rng: np.random.Generator,
) -> float:
    """This host's incubation period, through the natural-history owner.

    Drawn against a scratch record and stamped onto the real one by the caller,
    so ``onset_day`` later reads the value the boarding windows were built
    from.
    """
    scratch: dict[str, Any] = {"acquired_particles": 0.0}
    return float(incubation_days(agent, pathogen_id, scratch, profile, rng))


def _write_presentation_history(
    inf: dict[str, Any],
    state: str,
    incubation_days: float,
    clock: Any,
    profile: dict[str, Any],
    rng: np.random.Generator,
    age_band: str = "",
) -> None:
    """Set the presentation history the boarding state implies.

    A boarding host carries no acquisition dose, so ``will_present`` states
    what ``illness_probability`` would otherwise have decided, and the epoch
    loop reads it in place of the dose draw.
    """
    if state in (STATE_PRESYMPTOMATIC, STATE_INCUBATING):
        inf["illness"] = IllnessStatus.NOT_ILL
        inf["will_present"] = True
        return
    if state == STATE_NEVER_SYMPTOMATIC:
        inf["illness"] = IllnessStatus.NOT_ILL
        inf["will_present"] = False
        inf["presented"] = False
        inf["symptom_severity"] = _ASYMPTOMATIC_SEVERITY
        return
    inf["illness"] = IllnessStatus.RECOVERED
    inf["presented"] = True
    inf["will_present"] = True
    inf["onset_time_infected"] = int(
        round(clock.epochs_for_days(incubation_days)),
    )
    # A convalescent boarding host is past its course, so the peak it carries
    # is the state it ends on: the trajectory is not replayed backwards.
    inf["symptom_severity"] = draw_symptom_severity(profile, rng, age_band)
    inf["symptom_severity_peak"] = inf["symptom_severity"]


@dataclass
class _PreboardingTallies:
    """What one cohort's declaration screen saw, per role."""

    eligible: dict[str, int]
    declared: dict[str, int]
    screened_out: dict[str, int]
    reportable: dict[str, set[int]]

    @classmethod
    def empty(cls) -> _PreboardingTallies:
        """Zeroed tallies over both roles."""
        return cls(
            eligible=dict.fromkeys(_ROLES, 0),
            declared=dict.fromkeys(_ROLES, 0),
            screened_out=dict.fromkeys(_ROLES, 0),
            reportable={role: set() for role in _ROLES},
        )

    def payload(self, assessment: PreboardingAssessment) -> dict[str, Any]:
        """The manifest's ``preboarding_assessment`` sub-dict."""
        return {
            "lookback_days": assessment.lookback_days,
            **{
                role: {
                    "enabled": spec.enabled,
                    "declaration_compliance": spec.declaration_compliance,
                    "recall_halflife_days": spec.recall_halflife_days,
                    "reportable": spec.reportable,
                    "denial_probability": spec.denial_probability,
                    "eligible": self.eligible[role],
                    "declared": self.declared[role],
                    "screened_out": self.screened_out[role],
                    "preboarding_reportable": len(self.reportable[role]),
                }
                for role, spec in (
                    (ROLE_PASSENGER, assessment.passenger),
                    (ROLE_CREW, assessment.crew),
                )
            },
        }


def _screen_rng(rng: np.random.Generator) -> np.random.Generator:
    """An independent stream for the declaration/denial screen draws.

    A screen that draws from the shared boarding stream would rebase every
    downstream stochastic decision, so a declaration-compliance sweep would
    move the whole voyage rather than the screen. ``SeedSequence.spawn`` is
    deterministic and consumes nothing from the parent — the same convention
    the engine uses for its sibling streams — so the boarding generator
    consumes exactly the same draws as when the screen is disabled.
    """
    return np.random.default_rng(rng.bit_generator.seed_seq.spawn(1)[0])


def _assess_boarder(
    assessment: PreboardingAssessment,
    tallies: _PreboardingTallies,
    agent: Any,
    role: str,
    onset_age_days: float,
    screen_rng: np.random.Generator,
) -> bool:
    """Whether one onset-aged boarder is admitted past the declaration screen.

    Returns ``False`` for the denied host — which is why the caller invokes
    this before the infection record is written, so a denied host never
    boards and can never be reportable: the denial draw lands first and the
    reportable id is recorded only for a host that sails.
    """
    spec = assessment.for_role(role)
    if (
        not spec.enabled
        or onset_age_days < 0.0
        or onset_age_days > assessment.lookback_days
    ):
        return True
    tallies.eligible[role] += 1
    halflife = spec.recall_halflife_days
    declare_p = spec.declaration_compliance * (
        1.0 if halflife is None else 2.0 ** (-onset_age_days / halflife)
    )
    if screen_rng.random() >= declare_p:
        return True
    tallies.declared[role] += 1
    if screen_rng.random() < spec.denial_probability:
        tallies.screened_out[role] += 1
        return False
    if spec.reportable:
        tallies.reportable[role].add(agent.agent_id)
    return True


def _boarding_infection_overrides_immunity(
    agent: Any, pathogen_id: str | None = None,
) -> None:
    """Clear embarkation immunity for ``pathogen_id`` without cross-pathogen bleed (ADV-147)."""
    if pathogen_id is not None and hasattr(agent, "clear_pathogen_embarkation_immunity"):
        agent.clear_pathogen_embarkation_immunity(pathogen_id)
        return
    scoped = getattr(agent, "embarkation_immune_by_pathogen", None)
    if pathogen_id is not None and isinstance(scoped, dict):
        scoped[pathogen_id] = False
        return
    agent.immune = False


def _is_host_secretor_negative(agent: Any, pathogen_id: str | None = None) -> bool:
    """Resolve pathogen-scoped FUT2 non-secretor status without attribute-name typos (ADV-164)."""
    sec_map = getattr(agent, "secretor_negative_by_pathogen", None)
    if isinstance(sec_map, dict):
        if pathogen_id is not None and pathogen_id in sec_map:
            return bool(sec_map[pathogen_id])
        if pathogen_id is None and sec_map:
            return any(bool(v) for v in sec_map.values())
    return bool(getattr(agent, "secretor_negative", False))


def _host_draw_record(
    *,
    stream: str,
    role: str,
    agent: Any,
    drawn_state: str,
    outcome_state: str,
    incubation_days: float,
    shedding_duration_days: float,
    detectable_duration_days: float | None,
    infection_age_days: float,
    pathogen_id: str | None = None,
) -> dict[str, Any]:
    """Build one seed-free host-level boarding draw realization record (ADV-164)."""
    return {
        "stream": str(stream),
        "role": str(role),
        "agent_id": int(getattr(agent, "agent_id", -1)),
        "agent_class": str(getattr(agent, "agent_class", "") or ""),
        "home_zone": str(getattr(agent, "home_zone", "") or ""),
        "secretor_negative": _is_host_secretor_negative(agent, pathogen_id),
        "drawn_state": str(drawn_state),
        "outcome_state": str(outcome_state),
        "admitted_infectious": outcome_state not in (
            STATE_CLEARED, STATE_SCREENED_OUT,
        ),
        "incubation_days": float(incubation_days),
        "shedding_duration_days": float(shedding_duration_days),
        "detectable_duration_days": (
            float(detectable_duration_days)
            if detectable_duration_days is not None
            else None
        ),
        "infection_age_days": float(infection_age_days),
        "cleared_detectable_tail": outcome_state == STATE_CLEARED,
    }


def _host_draws_sha256(records: tuple[dict[str, Any], ...] | list[dict[str, Any]]) -> str:
    canonical = json.dumps(list(records), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _build_cleared_reconciliation(
    spec: BoardingSpec,
    profile: dict[str, Any],
    records: list[dict[str, Any]],
) -> dict[str, Any]:
    shedding_days = float(
        profile.get(
            "shedding_duration_days",
            profile.get("recovery_day", DEFAULT_RECOVERY_DAY),
        ),
    )
    detectable_days = (
        float(spec.detectable_duration_days)
        if spec.detectable_duration_days is not None
        else float(profile.get("detectable_duration_days", shedding_days))
    )
    admitted = sum(1 for rec in records if rec.get("admitted_infectious"))
    cleared = sum(1 for rec in records if rec.get("cleared_detectable_tail"))
    screened = sum(
        1 for rec in records if rec.get("outcome_state") == STATE_SCREENED_OUT
    )
    return {
        "age_draw": str(spec.age_draw),
        "detectable_duration_days": float(detectable_days),
        "shedding_duration_days": float(shedding_days),
        "post_shedding_detectable_tail_days": float(
            max(0.0, detectable_days - shedding_days),
        ),
        "drawn_total": len(records),
        "admitted_infectious_total": admitted,
        "cleared_post_shedding_total": cleared,
        "screened_out_total": screened,
    }


def _board_one_host(
    spec: BoardingSpec,
    agent: Any,
    profile: dict[str, Any],
    clock: Any,
    rng: np.random.Generator,
    role: str = ROLE_PASSENGER,
    tallies: _PreboardingTallies | None = None,
    screen_rng: np.random.Generator | None = None,
    draw_records: list[dict[str, Any]] | None = None,
    stream: str = "prevalent",
) -> str | None:
    """Give one host a boarding infection; returns its state, or ``None``.

    Duration read, then state, then the age conditional on both: drawing the
    age first and reading the state off the clocks would make the composition
    a silent function of natural-history constants never sourced against a
    prevalent sample.
    """
    pathogen_id = spec.pathogen_id
    duration_days = _host_duration(agent, pathogen_id, profile)
    incubation_days = _draw_incubation_days(agent, pathogen_id, profile, rng)
    recovery_day = float(agent.get_chronic_recovery_day(
        pathogen_id, int(profile.get("recovery_day", DEFAULT_RECOVERY_DAY)),
    ))
    presymptomatic_days = float(
        profile.get("presymptomatic_shedding_days", 0.0) or 0.0,
    )
    detectable_duration_days = spec.detectable_duration_days
    if detectable_duration_days is None:
        # The profile field is optional, like recovery_day: absent means the
        # authored shedding window is also the detectable window, which makes
        # stationary_detectable a no-op and preserves engine_window exactly.
        detectable_duration_days = float(
            profile.get("detectable_duration_days", duration_days),
        )
    window: tuple[float, float] | None = None
    state = STATE_NEVER_SYMPTOMATIC
    for _ in range(_STATE_MAX_DRAWS):
        state = _draw_state(spec, rng)
        window = _state_window(
            state, incubation_days, presymptomatic_days,
            recovery_day, duration_days, spec.age_draw,
            detectable_duration_days,
        )
        if window is not None:
            break
    if window is None:
        return None
    age_days = float(rng.uniform(window[0], window[1]))
    if (
        spec.age_draw == AGE_DRAW_STATIONARY_DETECTABLE
        and age_days > incubation_days + duration_days
    ):
        if draw_records is not None:
            draw_records.append(_host_draw_record(
                stream=stream, role=role, agent=agent,
                drawn_state=state, outcome_state=STATE_CLEARED,
                incubation_days=incubation_days,
                shedding_duration_days=duration_days,
                detectable_duration_days=detectable_duration_days,
                infection_age_days=age_days,
                pathogen_id=pathogen_id,
            ))
        return STATE_CLEARED
    if (
        spec.preboarding is not None
        and tallies is not None
        and state == STATE_CONVALESCENT
        and not _assess_boarder(
            spec.preboarding, tallies, agent, role,
            age_days - incubation_days,
            _screen_rng(rng) if screen_rng is None else screen_rng,
        )
    ):
        if draw_records is not None:
            draw_records.append(_host_draw_record(
                stream=stream, role=role, agent=agent,
                drawn_state=state, outcome_state=STATE_SCREENED_OUT,
                incubation_days=incubation_days,
                shedding_duration_days=duration_days,
                detectable_duration_days=detectable_duration_days,
                infection_age_days=age_days,
                pathogen_id=pathogen_id,
            ))
        return STATE_SCREENED_OUT
    if draw_records is not None:
        draw_records.append(_host_draw_record(
            stream=stream, role=role, agent=agent,
            drawn_state=state, outcome_state=state,
            incubation_days=incubation_days,
            shedding_duration_days=duration_days,
            detectable_duration_days=detectable_duration_days,
            infection_age_days=age_days,
            pathogen_id=pathogen_id,
        ))
    _boarding_infection_overrides_immunity(agent, pathogen_id)
    agent.infect_with_pathogen(
        pathogen_id, 0.0, 0,
        time_infected=int(round(clock.epochs_for_days(age_days))),
        rng=rng, profile=profile,
    )
    inf = agent.infections[pathogen_id]
    inf["incubation_days"] = incubation_days
    inf["boarding_state"] = state
    inf["shedding_duration_days"] = duration_days
    _write_presentation_history(
        inf, state, incubation_days, clock, profile, rng,
        host_age_band(agent),
    )
    if state == STATE_CONVALESCENT:
        # The observable the pre-boarding assessment screens on; only a
        # post-onset boarder has one.
        inf["days_since_onset_at_boarding"] = age_days - incubation_days
    return state


def _board_one_symptomatic_host(
    spec: BoardingSpec,
    agent: Any,
    profile: dict[str, Any],
    clock: Any,
    rng: np.random.Generator,
    role: str = ROLE_PASSENGER,
    tallies: _PreboardingTallies | None = None,
    screen_rng: np.random.Generator | None = None,
    draw_records: list[dict[str, Any]] | None = None,
) -> str:
    """Give one host an in-flight illness; returns ``symptomatic`` or ``cleared``.

    The backward-recurrence construction a prevalent symptomatic sample
    needs: draw the illness length length-biased (a host caught mid-illness
    sits preferentially in a long illness), then its elapsed time
    ``a ~ U(0, T)``. The record is stamped so the ordinary progression seam
    ends the illness ``T - a`` days into the voyage: ``recovery_day`` carries
    the drawn duration, ``onset_time_infected`` places onset ``a`` days
    before boarding, and ``days_since_onset_at_boarding`` is the observable
    the pre-boarding assessment reads.
    """
    pathogen_id = spec.pathogen_id
    duration_days = _host_duration(agent, pathogen_id, profile)
    incubation_days = _draw_incubation_days(agent, pathogen_id, profile, rng)
    model = IllnessDurationModel.from_mapping(
        profile.get("illness_duration"),
    )
    if model is not None and model.draw == DRAW_EMPIRICAL_SURVIVAL:
        drawn = model.sample_length_biased_days(rng)
    else:
        drawn = int(profile.get("recovery_day", DEFAULT_RECOVERY_DAY))
    # The record carries the drawn duration; the chronic extension is applied
    # once by clearance_days at read time, exactly as for the lazy draw, so
    # the window the elapsed time is sampled over is the extended course.
    illness_days = float(
        agent.get_chronic_recovery_day(pathogen_id, drawn),
    )
    elapsed_days = float(rng.uniform(0.0, illness_days))
    if elapsed_days >= duration_days:
        # Beyond the authored shedding window: the same representability
        # boundary the stationary age draw uses.
        if draw_records is not None:
            draw_records.append(_host_draw_record(
                stream="symptomatic", role=role, agent=agent,
                drawn_state=STATE_SYMPTOMATIC, outcome_state=STATE_CLEARED,
                incubation_days=incubation_days,
                shedding_duration_days=duration_days,
                detectable_duration_days=illness_days,
                infection_age_days=incubation_days + elapsed_days,
                pathogen_id=pathogen_id,
            ))
        return STATE_CLEARED
    if (
        spec.preboarding is not None
        and tallies is not None
        and not _assess_boarder(
            spec.preboarding, tallies, agent, role, elapsed_days,
            _screen_rng(rng) if screen_rng is None else screen_rng,
        )
    ):
        if draw_records is not None:
            draw_records.append(_host_draw_record(
                stream="symptomatic", role=role, agent=agent,
                drawn_state=STATE_SYMPTOMATIC, outcome_state=STATE_SCREENED_OUT,
                incubation_days=incubation_days,
                shedding_duration_days=duration_days,
                detectable_duration_days=illness_days,
                infection_age_days=incubation_days + elapsed_days,
                pathogen_id=pathogen_id,
            ))
        return STATE_SCREENED_OUT
    if draw_records is not None:
        draw_records.append(_host_draw_record(
            stream="symptomatic", role=role, agent=agent,
            drawn_state=STATE_SYMPTOMATIC, outcome_state=STATE_SYMPTOMATIC,
            incubation_days=incubation_days,
            shedding_duration_days=duration_days,
            detectable_duration_days=illness_days,
            infection_age_days=incubation_days + elapsed_days,
            pathogen_id=pathogen_id,
        ))
    _boarding_infection_overrides_immunity(agent, pathogen_id)
    agent.infect_with_pathogen(
        pathogen_id, 0.0, 0,
        time_infected=int(
            round(clock.epochs_for_days(incubation_days + elapsed_days)),
        ),
        rng=rng, profile=profile,
    )
    _stamp_symptomatic_history(
        agent, pathogen_id, profile, clock, rng,
        incubation_days=incubation_days,
        duration_days=duration_days,
        recovery_day=drawn,
        elapsed_days=elapsed_days,
        boarding_state=STATE_SYMPTOMATIC,
    )
    return STATE_SYMPTOMATIC


def _stamp_symptomatic_history(
    agent: Any,
    pathogen_id: str,
    profile: dict[str, Any],
    clock: Any,
    rng: np.random.Generator,
    *,
    incubation_days: float,
    duration_days: float,
    recovery_day: float,
    elapsed_days: float,
    boarding_state: str | None,
) -> None:
    """Stamp a host already ``elapsed_days`` into a symptomatic course.

    Shared by the boarding channel's prevalent symptomatic draw and a seed
    declaring an observed onset day (``ExplicitSeed.onset_day``): both need
    the same record shape — onset back-dated to ``incubation_days`` into the
    infection, severity read at the elapsed day rather than the peak, and
    the symptom axes and emesis schedule drawn here because a host that
    boards past onset never passes through ``draw_symptom_onset``.
    ``boarding_state`` is ``None`` for the seed path: a declared index is
    not a drawn boarder, so the boarding channel's marker stays off its
    record.
    """
    inf = agent.infections[pathogen_id]
    inf["incubation_days"] = incubation_days
    if boarding_state is not None:
        inf["boarding_state"] = boarding_state
    inf["shedding_duration_days"] = duration_days
    inf["recovery_day"] = recovery_day
    inf["onset_time_infected"] = int(
        round(clock.epochs_for_days(incubation_days)),
    )
    inf["illness"] = IllnessStatus.SYMPTOMATIC
    inf["presented"] = True
    inf["will_present"] = True
    inf["days_since_onset_at_boarding"] = elapsed_days
    peak = draw_symptom_severity(profile, rng, host_age_band(agent))
    inf["symptom_severity_peak"] = peak
    # Already elapsed_days into the course: the observer sees day int(a),
    # not day 0 and not the peak.
    inf["symptom_severity"] = severity_on_day(profile, peak, int(elapsed_days))
    # A symptomatic arrival never passes through draw_symptom_onset, so its
    # axes and emesis schedule are drawn here — without this it could never
    # vomit, and vomiting is the dominant route.
    draw_symptom_axes(inf, profile, rng)
    draw_emesis_schedule(agent, pathogen_id, profile, rng)
    schedules = getattr(
        agent, "emesis_episode_schedule_by_pathogen", None,
    )
    if schedules is not None and pathogen_id in schedules:
        # Events at or before the elapsed age happened ashore. The host
        # titre is not rescaled: it is a per-illness property, and the ashore
        # episodes' mass was never deposited onboard. Without the drop,
        # _emit_emesis fires every past-due event the first time it looks.
        schedules[pathogen_id] = [
            age for age in schedules[pathogen_id] if age > elapsed_days
        ]
    if agent.illness_status == IllnessStatus.NOT_ILL:
        agent.illness_status = IllnessStatus.SYMPTOMATIC
    # apply_treatment_at_onset is deliberately not called: whatever care the
    # host sought ashore is unmodelled, so its drawn duration is untreated.


BOARDING_STREAM_KEY = 0xB0AD
BOARDING_COUNT_STREAM_SUBKEY = 0xC001


def _pathogen_stream_token(pathogen_id: str) -> int:
    import hashlib

    return int.from_bytes(
        hashlib.sha256(str(pathogen_id).encode("utf-8")).digest()[:4],
        "big",
    )


def boarding_count_rng_for_seed(
    seed: int,
    pathogen_id: str,
    *,
    day: int = 0,
) -> np.random.Generator:
    """Derive the exact zero-epoch Binomial count RNG for ``(seed, pathogen_id, day)``."""
    token = _pathogen_stream_token(pathogen_id)
    spawn_key = (
        (BOARDING_STREAM_KEY, BOARDING_COUNT_STREAM_SUBKEY, token)
        if int(day) == 0
        else (BOARDING_STREAM_KEY, BOARDING_COUNT_STREAM_SUBKEY, token, int(day))
    )
    return np.random.default_rng(
        np.random.SeedSequence(int(seed), spawn_key=spawn_key),
    )


def _boarding_count_rng(
    rng: np.random.Generator,
    pathogen_id: str,
    *,
    day: int = 0,
) -> np.random.Generator:
    """Derive a dedicated count-draw sub-stream from ``rng`` without advancing it."""
    seed_seq = getattr(rng.bit_generator, "seed_seq", None)
    entropy = getattr(seed_seq, "entropy", None)
    if entropy is None:
        return rng
    parent_key = tuple(getattr(seed_seq, "spawn_key", ()) or ())
    token = _pathogen_stream_token(pathogen_id)
    suffix = (
        (BOARDING_COUNT_STREAM_SUBKEY, token)
        if int(day) == 0
        else (BOARDING_COUNT_STREAM_SUBKEY, token, int(day))
    )
    return np.random.default_rng(
        np.random.SeedSequence(entropy, spawn_key=(*parent_key, *suffix)),
    )


def draw_boarding_role_counts(
    count_rng: np.random.Generator,
    *,
    n_by_role: dict[str, int],
    symptomatic_stream: bool,
    sym_prevalence_by_role: dict[str, float],
    asym_prevalence_by_role: dict[str, float],
) -> dict[str, tuple[int, int]]:
    """Draw ``(sym_count, asym_count)`` per role in canonical ``_ROLES`` order."""
    counts: dict[str, tuple[int, int]] = {}
    for role in _ROLES:
        n_eligible = max(0, int(n_by_role.get(role, 0)))
        if n_eligible <= 0:
            counts[role] = (0, 0)
            continue
        sym_count = (
            int(count_rng.binomial(n_eligible, float(sym_prevalence_by_role[role])))
            if symptomatic_stream
            else 0
        )
        asym_pool = max(0, n_eligible - sym_count)
        asym_count = (
            int(count_rng.binomial(asym_pool, float(asym_prevalence_by_role[role])))
            if asym_pool > 0
            else 0
        )
        counts[role] = (sym_count, asym_count)
    return counts


def _draw_symptomatic_role(
    spec: BoardingSpec,
    agents: list[Any],
    profile: dict[str, Any],
    clock: Any,
    rng: np.random.Generator,
    role: str,
    drawn_by_role: dict[str, int],
    composition: dict[str, int],
    tallies: _PreboardingTallies | None = None,
    screen_rng: np.random.Generator | None = None,
    *,
    pre_drawn_count: int | None = None,
    draw_records: list[dict[str, Any]] | None = None,
) -> None:
    """The ill-at-embarkation share of one role's renewal prevalence.

    The Binomial fixes how many; who boards is uniform over the eligible
    pool, because the length bias a prevalent sample needs is already
    carried by the illness-length draw — applying the shedding-duration
    weight ``_select_prevalent`` uses would apply it twice.
    """
    pool = [
        agent for agent in agents
        if _prevalence_boarding_eligible(agent, spec.pathogen_id, role)
    ]
    if not pool:
        return
    if pre_drawn_count is not None:
        count = int(pre_drawn_count)
    else:
        prevalence = (
            spec.symptomatic_passenger_prevalence
            if role == ROLE_PASSENGER
            else spec.symptomatic_crew_prevalence
        )
        count = int(rng.binomial(len(pool), prevalence))
    if count <= 0:
        return
    size = min(count, len(pool))
    weights = np.asarray(
        [_host_susceptibility(agent, spec.pathogen_id, profile) for agent in pool],
        dtype=float,
    )
    positive = int((weights > 0.0).sum())
    total = float(weights[weights > 0.0].sum())
    if total <= 0.0 or positive == 0 or np.allclose(weights, weights[0]):
        chosen = rng.choice(pool, size=size, replace=False)
    else:
        chosen = rng.choice(
            pool, size=min(size, positive), replace=False, p=weights / total,
        )
    for agent in chosen:
        state = _board_one_symptomatic_host(
            spec, agent, profile, clock, rng, role, tallies, screen_rng,
            draw_records=draw_records,
        )
        if state == STATE_SCREENED_OUT:
            continue
        if state != STATE_CLEARED:
            drawn_by_role[role] += 1
        composition[state] += 1


def _party_rank(seed: Any, agent: Any) -> int:
    """How close a host is to the party's first member: cabin, then zone."""
    if agent.agent_id in seed.cabin_mate_ids:
        return 0
    if seed.home_zone is not None and agent.home_zone == seed.home_zone:
        return 1
    return 2


def _susceptibility_weights(
    pool: list[Any],
    pathogen_id: str,
    profile: dict[str, Any],
) -> tuple[np.ndarray, bool]:
    """Return host susceptibility weights and whether weights are non-uniform (ADV-164)."""
    weights = np.asarray(
        [_host_susceptibility(agent, pathogen_id, profile) for agent in pool],
        dtype=float,
    )
    if weights.size == 0:
        return weights, False
    uniform_positive = bool(
        np.all(weights > 0.0)
        and np.allclose(weights, weights[0], rtol=0.0, atol=1e-12)
    )
    return weights, (not uniform_positive and float(weights[weights > 0.0].sum()) > 0.0)


def _select_by_susceptibility(
    pool: list[Any],
    count: int,
    pathogen_id: str,
    profile: dict[str, Any],
    rng: np.random.Generator,
) -> list[Any]:
    """Draw ``count`` hosts without replacement, weighted by host susceptibility (ADV-164).

    When all hosts in ``pool`` carry identical positive susceptibility, falls back
    to uniform ``rng.choice`` without replacement so uniform-susceptibility pathogens
    remain bit-identical.
    """
    if not pool or count <= 0:
        return []
    size = min(count, len(pool))
    weights, non_uniform = _susceptibility_weights(pool, pathogen_id, profile)
    if not non_uniform:
        return list(rng.choice(pool, size=size, replace=False))
    positive_idx = np.flatnonzero(weights > 0.0)
    pos_weights = weights[positive_idx]
    n_pos = min(size, int(positive_idx.size))
    chosen_idx = list(
        rng.choice(
            positive_idx,
            size=n_pos,
            replace=False,
            p=pos_weights / float(pos_weights.sum()),
        ),
    )
    if len(chosen_idx) < size:
        picked = set(chosen_idx)
        rem_idx = [i for i in range(len(pool)) if i not in picked]
        extra = rng.choice(rem_idx, size=size - len(chosen_idx), replace=False)
        chosen_idx.extend(int(i) for i in extra)
    return [pool[int(i)] for i in chosen_idx]


def _select_party(
    pool: list[Any],
    size: int,
    rng: np.random.Generator,
    *,
    pathogen_id: str | None = None,
    profile: dict[str, Any] | None = None,
) -> list[Any]:
    """One travelling party: a first member, then its cabin mates, then its zone.

    The cluster is in *who* boards, not in their natural history: each member
    still draws its own state and infection age below, because a shared
    exposure fixes when the party was infected far less tightly than it fixes
    that they were infected together. When ``pathogen_id`` and ``profile`` are
    provided and host susceptibility varies across ``pool`` (ADV-164), both the
    seed host and companion draws within each proximity tier are weighted by
    host pathogen susceptibility.
    """
    if not pool or size <= 0:
        return []
    if pathogen_id is not None and profile is not None:
        weights, non_uniform = _susceptibility_weights(pool, pathogen_id, profile)
        if non_uniform:
            positive_idx = np.flatnonzero(weights > 0.0)
            pos_weights = weights[positive_idx]
            first_idx = int(
                rng.choice(positive_idx, p=pos_weights / float(pos_weights.sum())),
            )
            first = pool[first_idx]
            selected = [first]
            needed = min(size, len(pool)) - 1
            for rank in (0, 1, 2):
                if needed <= 0:
                    break
                tier = [
                    agent for idx, agent in enumerate(pool)
                    if idx != first_idx and _party_rank(first, agent) == rank
                ]
                if not tier:
                    continue
                picked = _select_by_susceptibility(
                    tier, needed, pathogen_id, profile, rng,
                )
                selected.extend(picked)
                needed -= len(picked)
            return selected
    order = list(rng.permutation(len(pool)))
    first = pool[order[0]]
    rest = [pool[index] for index in order[1:]]
    rest.sort(key=lambda agent: _party_rank(first, agent))
    return [first, *rest[: size - 1]]


def _draw_party_cohort(
    spec: BoardingSpec,
    agents: list[Any],
    profile: dict[str, Any],
    clock: Any,
    rng: np.random.Generator,
) -> BoardingReport:
    """The clustered import: with ``party.probability``, one whole party."""
    party = spec.party
    drawn_by_role = dict.fromkeys(_ROLES, 0)
    composition = dict.fromkeys(_STATES, 0)
    # A party boards its members incubating, never convalescent, so no party
    # host carries an onset age and the declaration screen is a no-op here —
    # it is skipped rather than refused, per the arm's design note.
    tallies = (
        _PreboardingTallies.empty() if spec.preboarding is not None else None
    )
    screen_rng = _screen_rng(rng) if tallies is not None else None
    if party is None or rng.random() >= party.probability:
        return BoardingReport(spec.pathogen_id, drawn_by_role, composition)
    pool = [
        agent for agent in agents
        if _eligible(agent, spec.pathogen_id, party.role)
    ]
    draw_records: list[dict[str, Any]] = []
    for agent in _select_party(
        pool, party.size, rng, pathogen_id=spec.pathogen_id, profile=profile,
    ):
        state = _board_one_host(
            spec, agent, profile, clock, rng, party.role, tallies, screen_rng,
            draw_records=draw_records, stream="party",
        )
        if state is None:
            continue
        if state != STATE_CLEARED:
            drawn_by_role[party.role] += 1
        composition[state] += 1
    return BoardingReport(
        spec.pathogen_id, drawn_by_role, composition,
        host_draw_witness=tuple(draw_records),
        cleared_reconciliation=_build_cleared_reconciliation(
            spec, profile, draw_records,
        ),
    )


def draw_boarding_cohort(
    spec: BoardingSpec,
    agents: list[Any],
    profile: dict[str, Any],
    clock: Any,
    rng: np.random.Generator,
    *,
    day: int = 0,
) -> BoardingReport:
    """Draw one pathogen's boarding cohort over the eligible population.

    In prevalence mode, per role a Binomial over that role's full complement,
    then a duration-weighted, without-replacement choice of who among hosts
    not already infected with or recovered from that pathogen: the measurement
    is a population-level per-person probability, and the two roles carry rates
    that differ by about a factor of four, so they are drawn against their own
    populations. In party mode the draw is the all-or-nothing cluster of
    ``_draw_party_cohort``. ``drawn_by_role`` counts infectious
    introductions; a host drawn into the ``cleared`` boundary state is part
    of the drawn RNA-positive cohort (``composition``) but is not an
    introduction.
    """
    if spec.party is not None:
        return _draw_party_cohort(spec, agents, profile, clock, rng)
    drawn_by_role = dict.fromkeys(_ROLES, 0)
    composition = dict.fromkeys(_STATES, 0)
    tallies = (
        _PreboardingTallies.empty() if spec.preboarding is not None else None
    )
    # One screen stream per cohort draw, spawned off the shared boarding
    # generator: declaration and denial draws land here, not in the stream
    # the state/age draws share, so the boarding draw is unchanged.
    screen_rng = _screen_rng(rng) if tallies is not None else None
    prevalence_by_role = {
        ROLE_PASSENGER: spec.passenger_prevalence,
        ROLE_CREW: spec.crew_prevalence,
    }
    sym_prevalence_by_role = {
        ROLE_PASSENGER: spec.symptomatic_passenger_prevalence,
        ROLE_CREW: spec.symptomatic_crew_prevalence,
    }
    role_complement_counts = _full_role_counts(agents)
    count_rng = _boarding_count_rng(rng, spec.pathogen_id, day=day)
    role_counts = draw_boarding_role_counts(
        count_rng,
        n_by_role=role_complement_counts,
        symptomatic_stream=bool(spec.symptomatic_stream),
        sym_prevalence_by_role=sym_prevalence_by_role,
        asym_prevalence_by_role=prevalence_by_role,
    )
    sym_pax, asym_pax = role_counts[ROLE_PASSENGER]
    sym_crew, asym_crew = role_counts[ROLE_CREW]
    count_witness = {
        "rng_stream_key": hex(BOARDING_STREAM_KEY),
        "rng_count_subkey": hex(BOARDING_COUNT_STREAM_SUBKEY),
        "day": int(day),
        "n_pax": int(role_complement_counts[ROLE_PASSENGER]),
        "n_crew": int(role_complement_counts[ROLE_CREW]),
        "sym_pax": int(sym_pax),
        "asym_pax": int(asym_pax),
        "sym_crew": int(sym_crew),
        "asym_crew": int(asym_crew),
        "sym_total": int(sym_pax + sym_crew),
        "asym_total": int(asym_pax + asym_crew),
        "total_boarded_drawn": int(sym_pax + asym_pax + sym_crew + asym_crew),
    }
    draw_records: list[dict[str, Any]] = []
    for role in _ROLES:
        sym_count, asym_count = role_counts[role]
        _draw_prevalence_role(
            spec, agents, profile, clock, rng, role,
            prevalence_by_role[role], drawn_by_role, composition,
            tallies, screen_rng,
            pre_drawn_counts=(sym_count, asym_count),
            draw_records=draw_records,
        )
    reconciliation = _build_cleared_reconciliation(spec, profile, draw_records)
    if spec.preboarding is None or tallies is None:
        return BoardingReport(
            spec.pathogen_id,
            drawn_by_role,
            composition,
            count_stream_witness=count_witness,
            non_operating_zero_crew_renewal_founders=spec.non_operating_zero_crew_renewal_founders,
            host_draw_witness=tuple(draw_records),
            cleared_reconciliation=reconciliation,
        )
    return BoardingReport(
        spec.pathogen_id, drawn_by_role, composition,
        preboarding=tallies.payload(spec.preboarding),
        preboarding_reportable_ids=tuple(sorted(
            tallies.reportable[ROLE_PASSENGER] | tallies.reportable[ROLE_CREW],
        )),
        count_stream_witness=count_witness,
            non_operating_zero_crew_renewal_founders=spec.non_operating_zero_crew_renewal_founders,
        host_draw_witness=tuple(draw_records),
        cleared_reconciliation=reconciliation,
    )


# ── Explicit seeds ───────────────────────────────────────────────────────

def _draw_prevalence_role(
    spec: BoardingSpec,
    agents: list[Any],
    profile: dict[str, Any],
    clock: Any,
    rng: np.random.Generator,
    role: str,
    prevalence: float,
    drawn_by_role: dict[str, int],
    composition: dict[str, int],
    tallies: Any,
    screen_rng: np.random.Generator | None,
    *,
    pre_drawn_counts: tuple[int, int] | None = None,
    draw_records: list[dict[str, Any]] | None = None,
) -> None:
    """One role's prevalence draw: pool, Binomial count, without-replacement who."""
    if spec.symptomatic_stream:
        # The symptomatic stream draws first; the eligible pool is then
        # rebuilt, so a host now carrying the illness cannot be drawn
        # twice.
        _draw_symptomatic_role(
            spec, agents, profile, clock, rng,
            role, drawn_by_role, composition, tallies, screen_rng,
            pre_drawn_count=(
                pre_drawn_counts[0] if pre_drawn_counts is not None else None
            ),
            draw_records=draw_records,
        )
    pool = [
        agent for agent in agents
        if _prevalence_boarding_eligible(agent, spec.pathogen_id, role)
    ]
    if not pool:
        return
    count = (
        int(pre_drawn_counts[1])
        if pre_drawn_counts is not None
        else int(rng.binomial(len(pool), prevalence))
    )
    if count <= 0:
        return
    chosen = _select_prevalent(
        pool, min(count, len(pool)), spec.pathogen_id, profile, rng,
    )
    for agent in chosen:
        state = _board_one_host(
            spec, agent, profile, clock, rng, role, tallies, screen_rng,
            draw_records=draw_records, stream="prevalent",
        )
        if state is None or state == STATE_SCREENED_OUT:
            continue
        if state != STATE_CLEARED:
            drawn_by_role[role] += 1
        composition[state] += 1


def _seed_pool(seed: ExplicitSeed, engine: Any) -> list[Any]:
    from orchestrator_types import LOCATION_ISOLATED

    pool = [
        agent for agent in engine.agents
        if _eligible(agent, seed.pathogen_id, seed.role)
        and getattr(agent, "current_location", "") != LOCATION_ISOLATED
    ]
    if seed.placement_dining_service_type is not None:
        zone_types = {
            str(z.get("name") or z.get("id") or ""): resolve_dining_service_type(z)
            for z in getattr(engine, "zones", None) or ()
        }

        def placed(agent: Any) -> bool:
            zone = str(getattr(agent, "dining_zone", "") or "")
            service_type = zone_types.get(zone)
            if service_type is None:
                service_type = resolve_dining_service_type({"name": zone})
            return service_type == seed.placement_dining_service_type

        pool = [agent for agent in pool if placed(agent)]
    return pool


def _apply_one_seed(
    seed: ExplicitSeed,
    engine: Any,
    epoch: int,
    rng: np.random.Generator,
    profile: dict[str, Any],
    location: str,
) -> dict[str, Any]:
    """Introduce one seed's hosts and return what it actually did."""
    pool = _seed_pool(seed, engine)
    if seed.placement_dining_service_type is not None and not pool:
        raise ValueError(
            f"{location}.placement.dining_service_type = "
            f"{seed.placement_dining_service_type!r} leaves an empty seed "
            "pool: no eligible host is assigned to a dining venue of that "
            "service type",
        )
    count = min(seed.count, len(pool))
    dose = 0.0 if seed.dose is None else float(seed.dose)
    time_infected = int(
        round(engine.clock.epochs_for_days(seed.infection_age_days)),
    )
    onset_incubation, elapsed_since_onset, departure_epoch = _seed_epoch_fields(
        seed, engine, epoch, location,
        represented_age_days=engine.clock.days_elapsed(time_infected),
    )
    chosen = _select_by_susceptibility(
        pool, count, seed.pathogen_id, profile, rng,
    )
    for agent in chosen:
        agent.departure_epoch = departure_epoch
        _boarding_infection_overrides_immunity(agent, seed.pathogen_id)
        agent.infect_with_pathogen(
            seed.pathogen_id, dose, epoch,
            time_infected=time_infected, rng=rng, profile=profile,
            strain_id=seed.strain_id,
        )
        if seed.dose is None:
            # A stated index case presents by construction rather than by
            # ``illness_probability`` at a fabricated acquisition dose.
            agent.infections[seed.pathogen_id]["will_present"] = True
        if seed.onset_day is not None:
            _stamp_seed_onset(
                agent, seed, profile, engine.clock, rng,
                onset_incubation, elapsed_since_onset, location,
            )
    seeded_ids = [int(a.agent_id) for a in chosen]
    recorded = getattr(engine, "explicit_seed_agent_ids", None)
    if recorded is None:
        recorded = engine.explicit_seed_agent_ids = []
    recorded.extend(seeded_ids)
    return {
        "pathogen": seed.pathogen_id,
        "agent_ids": seeded_ids,
        "epoch": epoch,
        "role": seed.role,
        "requested": seed.count,
        "seeded": int(count),
        "dose": dose,
        "infection_age_days": seed.infection_age_days,
        "strain": seed.strain_id,
        "departure_day": seed.departure_day,
        "departure_hour_of_day": seed.departure_hour_of_day,
        "onset_day": seed.onset_day,
        "susceptibility_weighted": True,
        "secretor_negative_count": sum(
            1 for a in chosen if _is_host_secretor_negative(a, seed.pathogen_id)
        ),
        "placement": (
            {"dining_service_type": seed.placement_dining_service_type}
            if seed.placement_dining_service_type is not None else None
        ),
    }


def _seed_epoch_fields(
    seed: ExplicitSeed,
    engine: Any,
    epoch: int,
    location: str,
    *,
    represented_age_days: float | None = None,
) -> tuple[float | None, float | None, int | None]:
    """(onset incubation, elapsed since onset, departure epoch) — validated."""
    onset_incubation: float | None = None
    elapsed_since_onset: float | None = None
    if seed.onset_day is not None:
        # The record states the onset's voyage day; the implied incubation
        # is a consequence of it, not a draw from the profile.
        seed_day = float(engine.clock.days_elapsed(epoch))
        if represented_age_days is None:
            represented_age_days = float(engine.clock.days_elapsed(
                int(round(engine.clock.epochs_for_days(seed.infection_age_days))),
            ))
        onset_incubation = (
            represented_age_days + seed.onset_day - seed_day
        )
        if onset_incubation <= 0.0:
            raise ValueError(
                f"{location}.onset_day = {seed.onset_day} with "
                f"infection_age_days {seed.infection_age_days} at seed day "
                f"{seed_day}: an onset cannot precede acquisition — "
                f"infection_age_days + onset_day - {seed_day} must be "
                "positive",
            )
        elapsed_since_onset = seed_day - seed.onset_day
    departure_epoch: int | None = None
    if seed.departure_day is not None:
        departure_hour = seed.departure_hour_of_day or 0.0
        departure_epoch = int(math.ceil(
            engine.clock.epochs_for_days(
                seed.departure_day + departure_hour / 24.0,  # clock-exempt: hour-of-day fraction inside the sourced departure day
            ),
        ))
        if departure_epoch < seed.epoch:
            raise ValueError(
                f"initiation seed for {seed.pathogen_id} declares "
                f"departure_day {seed.departure_day} (epoch "
                f"{departure_epoch}) earlier than the seed's own epoch "
                f"{seed.epoch}: a host cannot leave the ship before it "
                "boards",
            )
    return onset_incubation, elapsed_since_onset, departure_epoch


def _stamp_seed_onset(
    agent: Any,
    seed: ExplicitSeed,
    profile: dict[str, Any],
    clock: Any,
    rng: np.random.Generator,
    onset_incubation: float,
    elapsed_since_onset: float,
    location: str,
) -> None:
    """Write the declared onset onto the seeded host's infection record."""
    inf = agent.infections[seed.pathogen_id]
    inf["incubation_days"] = onset_incubation
    inf["will_present"] = True
    if elapsed_since_onset <= 0.0:
        return
    duration_days = _host_duration(agent, seed.pathogen_id, profile)
    if elapsed_since_onset >= duration_days:
        raise ValueError(
            f"{location}.onset_day = {seed.onset_day} leaves "
            f"the seeded host {elapsed_since_onset} days past "
            "onset at its epoch, already past the authored "
            f"shedding window of {duration_days} days: a "
            "declared index cannot arrive cleared",
        )
    _stamp_symptomatic_history(
        agent, seed.pathogen_id, profile, clock, rng,
        incubation_days=onset_incubation,
        duration_days=duration_days,
        # The record carries the unextended duration: the
        # chronic extension is applied once by clearance_days
        # at read time, exactly as for the lazy draw.
        recovery_day=float(
            profile.get("recovery_day", DEFAULT_RECOVERY_DAY),
        ),
        elapsed_days=elapsed_since_onset,
        boarding_state=None,
    )


def apply_explicit_seeds(
    plan: InitiationPlan,
    engine: Any,
    epoch: int,
    rng: np.random.Generator,
    profiles: dict[str, dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Apply every seed scheduled for ``epoch``; records go in the manifest.

    Additive with the boarding draw by construction: a scenario that wants a
    stated index case on top of a drawn cohort writes the seed and gets both,
    and the artifact says so.
    """
    resolved = (
        profiles if profiles is not None
        else getattr(engine, "initiation_profiles", {}) or {}
    )
    records = [
        _apply_one_seed(
            seed, engine, epoch, rng, resolved.get(seed.pathogen_id, {}),
            f"initiation.explicit_seeds[{index}]",
        )
        for index, seed in enumerate(plan.seeds)
        if seed.epoch == epoch
        and claim_arrival(engine, ("seed", index, epoch))
    ]
    manifest = getattr(engine, "initiation_manifest", None)
    if records and isinstance(manifest, dict):
        manifest.setdefault("seeds", []).extend(records)
    return records


# ── Run artifact ─────────────────────────────────────────────────────────

def _initiation_mode(plan: InitiationPlan) -> str:
    """Which mechanisms ran, for the run artifact."""
    if plan.legacy:
        return MODE_LEGACY
    if plan.boarding and plan.seeds:
        return MODE_BOARDING_AND_SEEDS
    if plan.boarding:
        return MODE_BOARDING
    if plan.seeds:
        return MODE_SEEDS
    return MODE_NONE


def claim_arrival(engine: Any, key: tuple[Any, ...]) -> bool:
    """Whether this arrival has not already been applied on this engine.

    An arrival is one event per spec per port call, and it is offered twice at
    the sailing port: initialization draws epoch 0's cohort and applies its
    seeds, and the epoch loop then reaches epoch 0 and offers the same
    schedule again. Without the claim the second offer draws an independent
    cohort over the same eligible population, so the realized boarding
    prevalence is the sum of two Binomials rather than the per-person
    probability the spec states.
    """
    applied = getattr(engine, "initiation_applied", None)
    if applied is None:
        applied = set()
        engine.initiation_applied = applied
    if key in applied:
        return False
    applied.add(key)
    return True


def draw_port_call(
    plan: InitiationPlan,
    engine: Any,
    epoch: int,
    profiles: dict[str, dict[str, Any]],
) -> list[BoardingReport]:
    """Board every pathogen whose port call is this epoch, once.

    Embarkation is not one event: a staged bundle boards its pathogens at
    successive port calls, so each draw belongs to the epoch its own spec
    names rather than to initialization alone. They share the one boarding
    stream held on the engine, so a later call does not rebase the first.
    """
    return [
        draw_boarding_cohort(
            spec, engine.agents, profiles[spec.pathogen_id],
            engine.clock, engine.boarding_rng,
            day=int(epoch),
        )
        for spec in plan.boarding
        if spec.epoch == epoch
        and claim_arrival(engine, ("boarding", spec.pathogen_id, epoch))
    ]


def preboarding_reportable_ids(engine: Any) -> set[int]:
    """The agent ids the pre-boarding assessment made reportable at boarding.

    VSP 4.1.1.2 reportable AGE cases cannot pass through the sick-call
    ladder: ``update_ever_reported_ids`` intersects reports with the
    currently symptomatic roster, and a host whose illness already resolved
    ashore is not on it. The initiation draw records them on the engine and
    callers union them into the live ``ever_reported_ids`` — at state
    construction for the sailing port, and at each later port call in
    ``step_mid_cruise_introductions``. Empty when the arm is off.
    """
    return set(getattr(engine, "preboarding_reportable_ids", ()) or ())


def record_boarding_reports(engine: Any, reports: list[BoardingReport]) -> None:
    """Fold a port call's draws into the manifest already written."""
    manifest = getattr(engine, "initiation_manifest", None)
    if not reports or not isinstance(manifest, dict):
        return
    ids = getattr(engine, "preboarding_reportable_ids", None)
    if ids is None:
        ids = engine.preboarding_reportable_ids = set()
    boarding = manifest.setdefault("boarding", {})
    for report in reports:
        entry = {
            "drawn_by_role": dict(report.drawn_by_role),
            "composition": dict(report.composition),
        }
        if report.preboarding is not None:
            entry["preboarding_assessment"] = report.preboarding
        if report.count_stream_witness is not None:
            entry["count_stream_witness"] = dict(report.count_stream_witness)
        if report.host_draw_witness or report.cleared_reconciliation is not None:
            entry["host_draw_witness"] = [dict(rec) for rec in report.host_draw_witness]
            entry["host_draws_sha256"] = _host_draws_sha256(report.host_draw_witness)
        if report.cleared_reconciliation is not None:
            entry["cleared_reconciliation"] = dict(report.cleared_reconciliation)
        if report.non_operating_zero_crew_renewal_founders:
            entry["non_operating_zero_crew_renewal_founders"] = True
        boarding[report.pathogen_id] = entry
        ids.update(report.preboarding_reportable_ids)


def initiation_owned_pathogens(plan: InitiationPlan) -> frozenset[str]:
    """The pathogens initiation owns, and only those.

    Ownership is per pathogen, not per run: dropping one pathogen's legacy
    introduction because a *different* pathogen has a boarding block would be
    exactly the silent default the spec's §3 forbids. A norovirus boarding
    block therefore leaves the COVID arm's ``introduction_epoch`` firing as
    before, while the pathogens named here are not introduced twice.
    """
    if plan.legacy:
        return frozenset()
    return frozenset(
        [spec.pathogen_id for spec in plan.boarding]
        + [seed.pathogen_id for seed in plan.seeds],
    )


def build_initiation_manifest(
    plan: InitiationPlan,
    reports: list[BoardingReport],
    seed_records: list[dict[str, Any]],
) -> dict[str, Any]:
    """The run artifact's ``initiation`` block.

    Records the mode, the drawn counts by role and pathogen, both configured
    split coordinates, and the realised three-way composition, so downstream
    analysis can tell a prevalence-based run from an explicitly seeded one
    without re-deriving it.
    """
    if plan.legacy:
        return dict(LEGACY_MANIFEST)
    return {
        "mode": _initiation_mode(plan),
        "boarding": {
            report.pathogen_id: {
                "drawn_by_role": dict(report.drawn_by_role),
                "composition": dict(report.composition),
                **(
                    {"preboarding_assessment": report.preboarding}
                    if report.preboarding is not None else {}
                ),
                **(
                    {"count_stream_witness": dict(report.count_stream_witness)}
                    if report.count_stream_witness is not None else {}
                ),
                **(
                    {
                        "host_draw_witness": [
                            dict(rec) for rec in report.host_draw_witness
                        ],
                        "host_draws_sha256": _host_draws_sha256(
                            report.host_draw_witness,
                        ),
                    }
                    if (report.host_draw_witness or report.cleared_reconciliation is not None)
                    else {}
                ),
                **(
                    {"cleared_reconciliation": dict(report.cleared_reconciliation)}
                    if report.cleared_reconciliation is not None else {}
                ),
            }
            for report in reports
        },
        "boarding_mode": {spec.pathogen_id: spec.mode for spec in plan.boarding},
        "boarding_epoch": {
            spec.pathogen_id: spec.epoch for spec in plan.boarding
        },
        "party": {
            spec.pathogen_id: {
                "probability": spec.party.probability,
                "size": spec.party.size,
                "role": spec.party.role,
            }
            for spec in plan.boarding
            if spec.party is not None
        },
        "prevalence": {
            spec.pathogen_id: {
                ROLE_PASSENGER: spec.passenger_prevalence,
                ROLE_CREW: spec.crew_prevalence,
            }
            for spec in plan.boarding
        },
        "state_split": {
            spec.pathogen_id: {
                "never_symptomatic_fraction": spec.never_symptomatic_fraction,
                "presymptomatic_share_of_presenting":
                    spec.presymptomatic_share_of_presenting,
            }
            for spec in plan.boarding
        },
        "seeds": list(seed_records),
    }

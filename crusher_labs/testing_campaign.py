"""
crusher_labs.testing_campaign
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

A published testing campaign, replayed as an observation process.

The difference between this and ``observation_model.active_screening`` is the
one the model-parameter-provenance skill warns about: a per-agent per-day
selection probability is a well-mixed pool, and a testing campaign is not one.
The Diamond Princess quarantine took 31 specimens on 5 February and 681 on 18
February, in a published order of eligibility, and a probability that produces
the same total on average produces neither the daily volume nor the order. A
campaign here is therefore a **finite daily capacity spent down a ranked
roster**, taken from the event record in
``data/observation/covid_testing_campaigns.json``.

What this module does not decide: whether a specimen comes back positive. That
is the assay's business - ``observation_model.assay_sensitivity_by_time_since_infection``
on the pathogen profile, read against the host's own day since infection - so
the campaign schedules observation and the assay resolves it. Nothing here
reads infection truth except through the eligibility rules the record itself
states (a host presenting symptoms was eligible because the ship could see the
symptoms), and no count here is fitted.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import numpy as np

from crusher_labs.canonical_json import canonical_json_sha256
from engines.voyage_itinerary import agent_is_departed
from simulation_utils.paths import REPO_ROOT, load_validated_json, resolve_repo_path
from telemetry_buffer.agent_axes import agent_has_symptomatic_presentation

RULE_SYMPTOMATIC_OR_CONTACT = "symptomatic_or_cabin_contact"
RULE_PASSENGERS_IN_AGE_BANDS = "passengers_in_age_bands"
RULE_REMAINING_PASSENGERS = "remaining_passengers"
RULE_CREW = "crew"
RULE_EVERYONE = "everyone"

#: Tiers a host with an earlier negative specimen may re-enter: the record's
#: step 1 is an indication (symptoms, or a confirmed cabin mate), and an
#: indication arising after a negative is a new reason to swab. The
#: population tiers are a sweep, and a sweep does not return to a host -
#: unless the day itself declares serial testing (``retest_tiers``), the
#: record's re-screening days where the published volume includes re-swabs
#: of hosts already holding a negative.
INDICATION_RULES = frozenset({RULE_SYMPTOMATIC_OR_CONTACT})

RULES = (
    RULE_SYMPTOMATIC_OR_CONTACT,
    RULE_PASSENGERS_IN_AGE_BANDS,
    RULE_REMAINING_PASSENGERS,
    RULE_CREW,
    RULE_EVERYONE,
)

#: Repository default location of the replicated campaigns.
CAMPAIGN_DATA_PATH = "data/observation/covid_testing_campaigns.json"

ELIGIBILITY_MODE_PUBLISHED = "published"
ELIGIBILITY_MODE_EXPANDED = "expanded_all_published_tiers"
ELIGIBILITY_MODES = (ELIGIBILITY_MODE_PUBLISHED, ELIGIBILITY_MODE_EXPANDED)
CAPACITY_MODE_PUBLISHED = "published"
CAPACITY_MODE_NONBINDING = "nonbinding_diagnostic"
CAPACITY_MODES = (CAPACITY_MODE_PUBLISHED, CAPACITY_MODE_NONBINDING)
PUBLISHED_LADDER_TIER_IDS = (
    "symptomatic_or_contact",
    "age_75_plus_or_comorbid",
    "age_65_74",
    "other_passengers",
    "crew",
)
EXPANDED_EARLY_DAY_OFFSETS = frozenset(range(6))
CAMPAIGN_DAY_TUPLE_SCHEMA = [
    "date", "day_offset", "wave_or_empty", "published_tests_or_null",
    "eligibility_mode", "capacity_mode", "capacity_nonbinding",
    "active_tier_ids", "retest_tier_ids",
]
INTERVENTION_SCHEMA_VERSION = "dp_union_02_elig_expand_01_v1"

SUBCLINICAL_PREDICATE_LEGACY = "legacy"
SUBCLINICAL_PREDICATE_CLINICAL_ONLY = "clinical_only"
SUBCLINICAL_PREDICATE_INCLUDE_SUBCLINICAL = "include_subclinical"
SUBCLINICAL_PREDICATE_MODES = (
    SUBCLINICAL_PREDICATE_LEGACY,
    SUBCLINICAL_PREDICATE_CLINICAL_ONLY,
    SUBCLINICAL_PREDICATE_INCLUDE_SUBCLINICAL,
)


def _load_campaign_payload(path: str | Path) -> dict[str, Any]:
    """Read a campaign data file confined to the repository and schema-checked."""
    resolved = resolve_repo_path(REPO_ROOT, str(path))
    return load_validated_json(
        resolved, "testing_campaigns.schema.json", allowed_roots=(REPO_ROOT,),
    )


@dataclass(frozen=True)
class EligibilityTier:
    """One step of a published eligibility ladder."""

    tier_id: str
    rule: str
    age_bands: tuple[str, ...] = ()
    include_comorbid: bool = False

    def __post_init__(self) -> None:
        if self.rule not in RULES:
            raise ValueError(
                f"tier {self.tier_id}: unknown eligibility rule {self.rule!r}",
            )
        if self.rule == RULE_PASSENGERS_IN_AGE_BANDS and not (
            self.age_bands or self.include_comorbid
        ):
            raise ValueError(
                f"tier {self.tier_id}: {RULE_PASSENGERS_IN_AGE_BANDS} needs "
                "age_bands or include_comorbid",
            )


@dataclass(frozen=True)
class CampaignDay:
    """A day of the event record: how many specimens, in which order.

    ``retest_tiers`` names the day's tiers whose published volume includes
    re-swabs of hosts already holding a negative specimen - the record's
    serial-testing days (Diamond Princess's mass re-screen and exit swabs).
    ``wave`` tags a day with a named record phase (e.g. the late crew
    mass-testing wave); a wave-tagged day only runs when the scenario arms
    that wave's name, so the declaration sits in the record while the
    arming is the replica's.
    """

    day_offset: int
    tests: int | None
    tiers: tuple[str, ...]
    date: str = ""
    retest_tiers: tuple[str, ...] = ()
    wave: str = ""

    @property
    def unreported(self) -> bool:
        """True where the record carries no volume for this date.

        Distinguished from a reported zero on purpose: an unreported day is a
        gap in the source, and imputing a count for it would be a fitted
        number wearing a measurement's clothes.
        """
        return self.tests is None

    @property
    def capacity(self) -> int:
        return 0 if self.tests is None else int(self.tests)


def _is_crew(agent: Mapping[str, Any]) -> bool:
    role = str(agent.get("role") or "").lower()
    if role == "crew":
        return True
    if role == "passenger":
        return False
    return str(agent.get("agent_class") or "").lower().startswith("crew")


def _record_is_clinical_symptomatic(rec: Mapping[str, Any]) -> bool:
    """Return True if an infection record is active SYMPTOMATIC and clinically eligible."""
    if str(rec.get("illness") or "").upper() != "SYMPTOMATIC":
        return False
    sev = str(
        rec.get("symptom_severity") or rec.get("symptom_severity_peak") or "",
    ).strip().lower()
    return sev not in ("subclinical", "asymptomatic")


def _target_infection_records(
    infections: Mapping[str, Any],
    pathogen_id: str | None,
) -> list[Any]:
    if pathogen_id and pathogen_id in infections:
        return [infections[pathogen_id]]
    return list(infections.values())


def _is_clinical_symptomatic_agent(
    agent: Mapping[str, Any],
    pathogen_id: str | None,
) -> bool:
    """Clinical-only predicate excluding subclinical/asymptomatic records (Arm 1a)."""
    infections = agent.get("pathogen_infections") or {}
    if isinstance(infections, Mapping) and infections:
        target = _target_infection_records(infections, pathogen_id)
        return any(
            isinstance(rec, Mapping) and _record_is_clinical_symptomatic(rec)
            for rec in target
        )
    if "symptom_presentation" in agent:
        return agent_has_symptomatic_presentation(dict(agent))
    return False


def _is_symptomatic(
    agent: Mapping[str, Any],
    *,
    subclinical_predicate_mode: str = SUBCLINICAL_PREDICATE_LEGACY,
    pathogen_id: str | None = None,
) -> bool:
    """Whether active shipboard symptom triage sees this host as unwell.

    Under ``subclinical_predicate_mode == 'clinical_only'`` (Arm 1a / ADV-120),
    pauci-symptomatic ``subclinical`` hosts are excluded from Step-1 symptom
    triage so triage matches ``syndrome_case_eligibility_by_severity``
    (``[0, 0, 1, 1, 1]``) and Day-31 Mizumoto T4 scoring identically.
    Under ``'legacy'`` or ``'include_subclinical'``, preserves historical
    presentation-axis / active-SYMPTOMATIC triage behavior.
    """
    if subclinical_predicate_mode == SUBCLINICAL_PREDICATE_CLINICAL_ONLY:
        return _is_clinical_symptomatic_agent(agent, pathogen_id)
    if "symptom_presentation" in agent:
        return agent_has_symptomatic_presentation(dict(agent))
    return any(
        isinstance(rec, Mapping)
        and str(rec.get("illness") or "").upper() == "SYMPTOMATIC"
        for rec in (agent.get("pathogen_infections") or {}).values()
    )


def _is_cabin_contact(
    agent: Mapping[str, Any],
    confirmed_ids: set[int],
) -> bool:
    mates = agent.get("cabin_mate_ids") or ()
    return any(int(mate) in confirmed_ids for mate in mates)


@dataclass
class _RosterSelection:
    """Today's ordered selections and their first nominating tiers."""

    taken: set[int]
    remaining: int | None
    roster: list[int] = field(default_factory=list)
    selected_tiers: dict[int, str] = field(default_factory=dict)

    def select(
        self, tier_id: str, eligible: list[int], reopened: set[int],
        rng: np.random.Generator,
    ) -> None:
        if self.remaining == 0:
            return
        members = [
            aid for aid in eligible
            if aid not in self.selected_tiers
            and (aid not in self.taken or aid in reopened)
        ]
        if not members:
            return
        positions = rng.permutation(len(members))[:self.remaining]
        for position in positions:
            aid = members[int(position)]
            self.roster.append(aid)
            self.selected_tiers[aid] = tier_id
        if self.remaining is not None:
            self.remaining -= len(positions)


@dataclass(frozen=True)
class TestingCampaignPolicy:
    """Opt-in Cycle 9 triage and Pass-1 sweep policies (Arm 1a / Arm 1b)."""

    subclinical_predicate_mode: str = SUBCLINICAL_PREDICATE_LEGACY
    dp_pass1_never_swabbed_only: bool = False
    dp_pass1_retest_deferral_only: bool = False
    dp_pass1_crew_tier_exclusion_only: bool = False


class TestingCampaign:
    """A finite, ranked, day-indexed specimen schedule.

    ``start_day`` aligns the record's first day with a simulated day index;
    which simulated day a published date falls on is a scenario's statement,
    not this object's.
    """

    def __init__(
        self,
        campaign_id: str,
        pathogen_id: str,
        source: str,
        evidence_grade: str,
        tiers: Mapping[str, EligibilityTier],
        days: Sequence[CampaignDay],
        *,
        start_day: int = 0,
        notes: str = "",
        waves: Iterable[str] = (),
        eligibility_mode: str = ELIGIBILITY_MODE_PUBLISHED,
        capacity_mode: str = CAPACITY_MODE_PUBLISHED,
        source_path: str = "",
        policy: TestingCampaignPolicy | None = None,
    ) -> None:
        if not campaign_id or not pathogen_id:
            raise ValueError("campaign_id and pathogen_id are required")
        if not source or not evidence_grade:
            raise ValueError(
                f"campaign {campaign_id}: source and evidence_grade are "
                "required at the definition",
            )
        if not days:
            raise ValueError(f"campaign {campaign_id}: no days declared")
        self.campaign_id = str(campaign_id)
        self.pathogen_id = str(pathogen_id)
        self.source = str(source)
        self.evidence_grade = str(evidence_grade)
        self.notes = str(notes)
        self.start_day = int(start_day)
        self.tiers = dict(tiers)
        self._waves = {str(wave) for wave in waves}
        self.eligibility_mode = self._validated_mode(
            eligibility_mode, ELIGIBILITY_MODES, "eligibility_mode",
        )
        self.capacity_mode = self._validated_mode(
            capacity_mode, CAPACITY_MODES, "capacity_mode",
        )
        resolved_policy = policy if policy is not None else TestingCampaignPolicy()
        self.subclinical_predicate_mode = self._validated_mode(
            resolved_policy.subclinical_predicate_mode,
            SUBCLINICAL_PREDICATE_MODES,
            "subclinical_predicate_mode",
        )
        self.dp_pass1_never_swabbed_only = bool(resolved_policy.dp_pass1_never_swabbed_only)
        self.dp_pass1_retest_deferral_only = bool(resolved_policy.dp_pass1_retest_deferral_only)
        self.dp_pass1_crew_tier_exclusion_only = bool(resolved_policy.dp_pass1_crew_tier_exclusion_only)
        self.source_path = str(source_path)
        resolved_days = self._resolve_intervention_days(days)
        self._days: dict[int, CampaignDay] = {}
        for day in resolved_days:
            self._validate_day(day)
            self._days[int(day.day_offset)] = day

    @staticmethod
    def _validated_mode(mode: str, allowed: tuple[str, ...], name: str) -> str:
        value = str(mode)
        if value not in allowed:
            raise ValueError(f"{name} must be one of {allowed}, got {value!r}")
        return value

    def _resolve_intervention_days(
        self,
        days: Sequence[CampaignDay],
    ) -> list[CampaignDay]:
        """Resolve the frozen early-ladder expansion without editing the record."""
        if self.eligibility_mode == ELIGIBILITY_MODE_PUBLISHED:
            return list(days)
        missing = [tier for tier in PUBLISHED_LADDER_TIER_IDS if tier not in self.tiers]
        if missing:
            raise ValueError(
                f"campaign {self.campaign_id}: expanded eligibility requires "
                f"the published ladder tiers; missing {missing}",
            )
        resolved: list[CampaignDay] = []
        for day in days:
            expandable = (
                int(day.day_offset) in EXPANDED_EARLY_DAY_OFFSETS
                and day.tests is not None
                and int(day.tests) > 0
            )
            if not expandable:
                resolved.append(day)
                continue
            if tuple(day.tiers) != PUBLISHED_LADDER_TIER_IDS[:2] or day.retest_tiers:
                raise ValueError(
                    f"campaign {self.campaign_id}: day {day.day_offset} does "
                    "not match the frozen restricted early published ladder",
                )
            resolved.append(replace(day, tiers=PUBLISHED_LADDER_TIER_IDS))
        return resolved

    def _validate_day(self, day: CampaignDay) -> None:
        if int(day.day_offset) in self._days:
            raise ValueError(
                f"campaign {self.campaign_id}: duplicate day_offset "
                f"{day.day_offset}",
            )
        if day.tests is not None and int(day.tests) < 0:
            raise ValueError(
                f"campaign {self.campaign_id}: negative tests on day "
                f"{day.day_offset}",
            )
        unknown = [tier for tier in day.tiers if tier not in self.tiers]
        if unknown:
            raise ValueError(
                f"campaign {self.campaign_id}: day {day.day_offset} names "
                f"undeclared tiers {unknown}",
            )
        stray = [tier for tier in day.retest_tiers if tier not in day.tiers]
        if stray:
            raise ValueError(
                f"campaign {self.campaign_id}: day {day.day_offset} declares "
                f"retest_tiers {stray} not in the day's tier list",
            )

    # ── construction ──────────────────────────────────────────────────────

    @classmethod
    def from_dict(
        cls,
        payload: Mapping[str, Any],
        *,
        start_day: int = 0,
        waves: Iterable[str] = (),
        eligibility_mode: str = ELIGIBILITY_MODE_PUBLISHED,
        capacity_mode: str = CAPACITY_MODE_PUBLISHED,
        source_path: str = "",
        subclinical_predicate_mode: str = SUBCLINICAL_PREDICATE_LEGACY,
        dp_pass1_never_swabbed_only: bool = False,
        dp_pass1_retest_deferral_only: bool = False,
        dp_pass1_crew_tier_exclusion_only: bool = False,
    ) -> "TestingCampaign":
        """Build one campaign from its entry in the campaign data file."""
        tiers = {
            str(tier_id): EligibilityTier(
                tier_id=str(tier_id),
                rule=str(spec.get("rule") or ""),
                age_bands=tuple(str(band) for band in (spec.get("age_bands") or ())),
                include_comorbid=bool(spec.get("include_comorbid")),
            )
            for tier_id, spec in (payload.get("eligibility_tiers") or {}).items()
        }
        days = [
            CampaignDay(
                day_offset=int(entry["day_offset"]),
                tests=None if entry.get("tests") is None else int(entry["tests"]),
                tiers=tuple(str(tier) for tier in (entry.get("tiers") or ())),
                date=str(entry.get("date") or ""),
                retest_tiers=tuple(
                    str(tier) for tier in (entry.get("retest_tiers") or ())
                ),
                wave=str(entry.get("wave") or ""),
            )
            for entry in (payload.get("days") or [])
        ]
        return cls(
            campaign_id=str(payload.get("campaign_id") or ""),
            pathogen_id=str(payload.get("pathogen_id") or ""),
            source=str(payload.get("source") or ""),
            evidence_grade=str(payload.get("evidence_grade") or ""),
            tiers=tiers,
            days=days,
            start_day=start_day,
            notes=str(payload.get("notes") or ""),
            waves=waves,
            eligibility_mode=eligibility_mode,
            capacity_mode=capacity_mode,
            source_path=source_path,
            policy=TestingCampaignPolicy(
                subclinical_predicate_mode=subclinical_predicate_mode,
                dp_pass1_never_swabbed_only=dp_pass1_never_swabbed_only,
                dp_pass1_retest_deferral_only=dp_pass1_retest_deferral_only,
                dp_pass1_crew_tier_exclusion_only=dp_pass1_crew_tier_exclusion_only,
            ),
        )

    @classmethod
    def from_file(
        cls,
        path: str | Path,
        campaign_id: str,
        *,
        start_day: int = 0,
        waves: Iterable[str] = (),
        eligibility_mode: str = ELIGIBILITY_MODE_PUBLISHED,
        capacity_mode: str = CAPACITY_MODE_PUBLISHED,
        subclinical_predicate_mode: str = SUBCLINICAL_PREDICATE_LEGACY,
        dp_pass1_never_swabbed_only: bool = False,
        dp_pass1_retest_deferral_only: bool = False,
        dp_pass1_crew_tier_exclusion_only: bool = False,
    ) -> "TestingCampaign":
        """Load one named campaign from a campaign data file."""
        payload = _load_campaign_payload(path)
        for entry in payload.get("campaigns") or []:
            if str(entry.get("campaign_id")) == str(campaign_id):
                return cls.from_dict(
                    entry,
                    start_day=start_day,
                    waves=waves,
                    eligibility_mode=eligibility_mode,
                    capacity_mode=capacity_mode,
                    source_path=str(path),
                    subclinical_predicate_mode=subclinical_predicate_mode,
                    dp_pass1_never_swabbed_only=dp_pass1_never_swabbed_only,
                    dp_pass1_retest_deferral_only=dp_pass1_retest_deferral_only,
                    dp_pass1_crew_tier_exclusion_only=dp_pass1_crew_tier_exclusion_only,
                )
        raise KeyError(f"campaign {campaign_id!r} not found in {path}")

    # ── schedule ──────────────────────────────────────────────────────────

    @property
    def days(self) -> tuple[CampaignDay, ...]:
        return tuple(self._days[key] for key in sorted(self._days))

    @property
    def declared_waves(self) -> frozenset[str]:
        """Wave names any of the campaign's days carries."""
        return frozenset(
            day.wave for day in self._days.values() if day.wave
        )

    @property
    def total_scheduled_tests(self) -> int:
        """Specimens the record reports across the whole campaign."""
        return sum(day.capacity for day in self._days.values())

    def day_for(self, day_index: int) -> CampaignDay | None:
        """The campaign day active on simulated day *day_index*, if any.

        A wave-tagged day exists only when its wave is armed: the record
        phase is declared in the file, whether the replica ran it is the
        scenario's statement.
        """
        day = self._days.get(int(day_index) - self.start_day)
        if day is None or (day.wave and day.wave not in self._waves):
            return None
        return day

    def capacity_for_day(self, day_index: int) -> int:
        day = self.day_for(day_index)
        return 0 if day is None else day.capacity

    def capacity_nonbinding_on(self, day: CampaignDay) -> bool:
        """Whether the diagnostic capacity bound is lifted on this day."""
        return (
            self.capacity_mode == CAPACITY_MODE_NONBINDING
            and day.tests is not None
            and int(day.tests) > 0
        )

    def campaign_day_rows(self) -> list[list[Any]]:
        """The frozen 19-row resolved campaign provenance rows."""
        return [
            [
                str(day.date),
                int(day.day_offset),
                str(day.wave or ""),
                None if day.tests is None else int(day.tests),
                self.eligibility_mode,
                self.capacity_mode,
                self.capacity_nonbinding_on(day),
                [str(tier) for tier in day.tiers],
                [str(tier) for tier in day.retest_tiers],
            ]
            for day in self.days
        ]

    def _resolved_campaign_object(self) -> dict[str, Any]:
        """The canonical post-arm campaign object whose hash is witnessed."""
        obj: dict[str, Any] = {
            "campaign_id": self.campaign_id,
            "pathogen_id": self.pathogen_id,
            "start_day": self.start_day,
            "armed_waves": sorted(self._waves),
            "eligibility_mode": self.eligibility_mode,
            "capacity_mode": self.capacity_mode,
            "eligibility_tiers": {
                tier_id: {
                    "rule": tier.rule,
                    "age_bands": list(tier.age_bands),
                    "include_comorbid": tier.include_comorbid,
                }
                for tier_id, tier in sorted(self.tiers.items())
            },
            "days": [
                {
                    "date": day.date,
                    "day_offset": day.day_offset,
                    "tests": day.tests,
                    "tiers": list(day.tiers),
                    "retest_tiers": list(day.retest_tiers),
                    "wave": day.wave,
                }
                for day in self.days
            ],
        }
        if self.subclinical_predicate_mode != SUBCLINICAL_PREDICATE_LEGACY:
            obj["subclinical_predicate_mode"] = self.subclinical_predicate_mode
        if self.dp_pass1_never_swabbed_only:
            obj["dp_pass1_never_swabbed_only"] = True
        if self.dp_pass1_retest_deferral_only:
            obj["dp_pass1_retest_deferral_only"] = True
        if self.dp_pass1_crew_tier_exclusion_only:
            obj["dp_pass1_crew_tier_exclusion_only"] = True
        return obj

    def intervention_provenance(self, arm_id: str) -> dict[str, Any]:
        """The frozen intervention audit block for one resolved arm."""
        source_rel = self.source_path or CAMPAIGN_DATA_PATH
        source_path = Path(resolve_repo_path(REPO_ROOT, source_rel))
        control = str(arm_id) == "record_control"
        return {
            "schema_version": INTERVENTION_SCHEMA_VERSION,
            "arm_id": str(arm_id),
            "eligibility_mode": self.eligibility_mode,
            "capacity_mode": self.capacity_mode,
            "counterfactual": not control,
            "historical_record": control,
            "comparator_scope": "within_model_observation_only",
            "campaign_source_sha256": hashlib.sha256(
                source_path.read_bytes(),
            ).hexdigest(),
            "resolved_campaign_sha256": canonical_json_sha256(
                self._resolved_campaign_object(),
            ),
            "campaign_day_tuple_schema": list(CAMPAIGN_DAY_TUPLE_SCHEMA),
            "campaign_day_rows": self.campaign_day_rows(),
        }

    # ── eligibility ───────────────────────────────────────────────────────

    def _tier_members(
        self,
        tier: EligibilityTier,
        agents: Sequence[Mapping[str, Any]],
        confirmed_ids: set[int],
        reported_symptomatic_ids: set[int] | None = None,
    ) -> list[int]:
        members: list[int] = []
        reported = reported_symptomatic_ids or set()
        for agent in agents:
            if agent_is_departed(agent):
                # A host who left the ship is not swabbable.
                continue
            if self._matches(
                tier,
                agent,
                confirmed_ids,
                reported,
                subclinical_predicate_mode=self.subclinical_predicate_mode,
                dp_pass1_crew_tier_exclusion=(
                    self.dp_pass1_never_swabbed_only
                    or self.dp_pass1_crew_tier_exclusion_only
                ),
                pathogen_id=self.pathogen_id,
            ):
                members.append(int(agent["agent_id"]))
        return members

    @staticmethod
    def _matches(
        tier: EligibilityTier,
        agent: Mapping[str, Any],
        confirmed_ids: set[int],
        reported_symptomatic_ids: set[int] | None = None,
        *,
        subclinical_predicate_mode: str = SUBCLINICAL_PREDICATE_LEGACY,
        dp_pass1_crew_tier_exclusion: bool = False,
        pathogen_id: str | None = None,
    ) -> bool:
        if tier.rule == RULE_EVERYONE:
            return True
        if tier.rule == RULE_CREW:
            return _is_crew(agent)
        if dp_pass1_crew_tier_exclusion and _is_crew(agent):
            # Keep crew strictly in crew / crew_wave tiers rather than leaking
            # into pre-wave passenger Step-1 indication queue.
            return False
        if tier.rule == RULE_SYMPTOMATIC_OR_CONTACT:
            reported = reported_symptomatic_ids or set()
            return (
                _is_symptomatic(
                    agent,
                    subclinical_predicate_mode=subclinical_predicate_mode,
                    pathogen_id=pathogen_id,
                )
                or int(agent["agent_id"]) in reported
                or _is_cabin_contact(agent, confirmed_ids)
            )
        if _is_crew(agent):
            return False
        if tier.rule == RULE_REMAINING_PASSENGERS:
            return True
        if tier.include_comorbid and (agent.get("chronic_disease_ids") or ()):
            return True
        return str(agent.get("age_band") or "") in tier.age_bands

    def _evaluate_day_tiers(
        self,
        day: CampaignDay,
        agents: Sequence[Mapping[str, Any]],
        confirmed: set[int],
        indication_reopened: set[int],
        sweep_retests: set[int],
        reported_symptomatic: set[int] | None = None,
    ) -> tuple[
        dict[str, list[int]],
        dict[str, set[int]],
        dict[str, list[int]],
        dict[str, list[int]],
        dict[str, list[int]],
    ]:
        """Resolve per-tier membership and reopened negative pools once."""
        tier_members: dict[str, list[int]] = {}
        reopened_sets: dict[str, set[int]] = {}
        reopened_by_tier: dict[str, list[int]] = {}
        indication_by_tier: dict[str, list[int]] = {}
        sweep_by_tier: dict[str, list[int]] = {}
        reported = reported_symptomatic or set()
        for tier_id in day.tiers:
            tier = self.tiers[tier_id]
            reopened: set[int] = set()
            if tier.rule in INDICATION_RULES:
                reopened |= indication_reopened
            if tier_id in day.retest_tiers:
                reopened |= sweep_retests
            eligible = self._tier_members(tier, agents, confirmed, reported)
            tier_members[tier_id] = eligible
            eligible_set = set(eligible)
            reopened_sets[tier_id] = eligible_set & reopened
            reopened_by_tier[tier_id] = sorted(reopened_sets[tier_id])
            if tier.rule in INDICATION_RULES:
                indication_by_tier[tier_id] = sorted(
                    eligible_set & indication_reopened,
                )
            if tier_id in day.retest_tiers:
                sweep_by_tier[tier_id] = sorted(eligible_set & sweep_retests)
        return (
            tier_members,
            reopened_sets,
            reopened_by_tier,
            indication_by_tier,
            sweep_by_tier,
        )

    def specimen_roster(
        self,
        agents: Sequence[Mapping[str, Any]],
        day_index: int,
        *,
        confirmed_ids: Iterable[int] = (),
        already_sampled: Iterable[int] = (),
        reported_symptomatic_ids: Iterable[int] = (),
        retest_on_indication: Iterable[int] = (),
        retest_on_new_indication: Iterable[int] = (),
        retest_on_sweep: Iterable[int] = (),
        rng: np.random.Generator,
        trace: dict[str, Any] | None = None,
    ) -> list[int]:
        """Hosts this campaign takes a specimen from on *day_index*.

        ADV-002 two-pass allocation down the published eligibility ladder:

        * **Pass 1 (first-pass and new-indication priority):** walks every
          active tier in ``day.tiers`` in published order, drawing never-
          sampled hosts (and, on indication tiers, prior-negative hosts in
          ``retest_on_new_indication`` whose clinical or contact indication
          arose strictly after their last negative specimen). Repeat swabs of
          hosts with unchanged prior-negative status cannot starve unsampled
          hosts waiting in lower tiers.
        * **Pass 2 (retest rollover with remaining capacity):** only when
          capacity remains after Pass 1 exhausts all active tiers does the
          ladder revisit prior-negative hosts reopened by
          ``retest_on_indication`` (on indication tiers) or ``retest_on_sweep``
          (on ``day.retest_tiers``).

        Order *within* a tier is a uniform draw, and every host is nominated
        at most once per campaign day (COVID-ROSTER-UNIQUE-01).
        """
        day = self.day_for(day_index)
        if day is None or day.capacity <= 0:
            return []
        confirmed = {int(aid) for aid in confirmed_ids}
        initially_taken = {int(aid) for aid in already_sampled}
        reported_symptomatic = {int(aid) for aid in reported_symptomatic_ids} - confirmed - initially_taken
        new_indication = {int(aid) for aid in retest_on_new_indication} - confirmed
        indication_reopened = (
            {int(aid) for aid in retest_on_indication} | new_indication
        ) - confirmed
        sweep_retests = {int(aid) for aid in retest_on_sweep} - confirmed
        nonbinding = self.capacity_nonbinding_on(day)
        selection = _RosterSelection(
            initially_taken,
            None if nonbinding else day.capacity,
        )
        (
            tier_members,
            reopened_sets,
            reopened_by_tier,
            indication_reopened_by_tier,
            sweep_reopened_by_tier,
        ) = self._evaluate_day_tiers(
            day,
            agents,
            confirmed,
            indication_reopened,
            sweep_retests,
            reported_symptomatic=reported_symptomatic,
        )
        self._run_two_pass_selection(
            day,
            selection,
            tier_members,
            reopened_sets,
            new_indication,
            rng,
        )
        if trace is not None:
            self._populate_roster_trace(
                trace,
                day=day,
                confirmed=confirmed,
                initially_taken=initially_taken,
                tier_members=tier_members,
                reopened_by_tier=reopened_by_tier,
                indication_reopened_by_tier=indication_reopened_by_tier,
                sweep_reopened_by_tier=sweep_reopened_by_tier,
                selected_tiers=selection.selected_tiers,
                nonbinding=nonbinding,
            )
        return selection.roster

    def _pass1_reopened_for_tier(self, tier_id: str, new_indication: set[int]) -> set[int]:
        """Return Pass-1 reopened hosts for one tier (empty under Arm 1b)."""
        if self.dp_pass1_never_swabbed_only or self.dp_pass1_retest_deferral_only:
            return set()
        if self.tiers[tier_id].rule in INDICATION_RULES:
            return new_indication
        return set()

    def _run_two_pass_selection(
        self,
        day: CampaignDay,
        selection: _RosterSelection,
        tier_members: Mapping[str, list[int]],
        reopened_sets: Mapping[str, set[int]],
        new_indication: set[int],
        rng: np.random.Generator,
    ) -> None:
        # Pass 1: never-sampled hosts across the full active ladder.
        for tier_id in day.tiers:
            if selection.remaining == 0:
                break
            pass1_reopened = self._pass1_reopened_for_tier(tier_id, new_indication)
            selection.select(tier_id, tier_members[tier_id], pass1_reopened, rng)
        # Pass 2: spend only leftover capacity on reopened prior-negatives.
        for tier_id in day.tiers:
            if selection.remaining == 0:
                break
            selection.select(tier_id, tier_members[tier_id], reopened_sets[tier_id], rng)

    @staticmethod
    def _populate_roster_trace(
        trace: dict[str, Any],
        *,
        day: CampaignDay,
        confirmed: set[int],
        initially_taken: set[int],
        tier_members: dict[str, list[int]],
        reopened_by_tier: dict[str, list[int]],
        indication_reopened_by_tier: dict[str, list[int]],
        sweep_reopened_by_tier: dict[str, list[int]],
        selected_tiers: dict[int, str],
        nonbinding: bool,
    ) -> None:
        trace.update({
            "capacity": day.capacity,
            "confirmed_ids": sorted(confirmed),
            "already_sampled": sorted(initially_taken),
            "tier_members": tier_members,
            "reopened_by_tier": reopened_by_tier,
            "indication_reopened_by_tier": indication_reopened_by_tier,
            "sweep_reopened_by_tier": sweep_reopened_by_tier,
            "selected_tiers": selected_tiers,
        })
        if nonbinding:
            trace["capacity_nonbinding"] = True


def load_campaigns(
    path: str | Path = CAMPAIGN_DATA_PATH,
    *,
    start_days: Mapping[str, int] | None = None,
    campaign_ids: Iterable[str] | None = None,
    waves: Iterable[str] | None = None,
    eligibility_mode: str = ELIGIBILITY_MODE_PUBLISHED,
    capacity_mode: str = CAPACITY_MODE_PUBLISHED,
    subclinical_predicate_mode: str = SUBCLINICAL_PREDICATE_LEGACY,
    dp_pass1_never_swabbed_only: bool = False,
    dp_pass1_retest_deferral_only: bool = False,
    dp_pass1_crew_tier_exclusion_only: bool = False,
) -> dict[str, TestingCampaign]:
    """Load campaigns from *path*, keyed by ``campaign_id``.

    ``start_days`` aligns each campaign's first recorded day with a simulated
    day index. A campaign with no entry starts on simulated day 0. ``waves``
    arms the record phases the scenario ran; a wave name no loaded campaign
    declares is a configuration error, not a silent no-op.
    """
    payload = _load_campaign_payload(path)
    wanted = None if campaign_ids is None else {str(cid) for cid in campaign_ids}
    armed_waves = [str(wave) for wave in (waves or ())]
    offsets = dict(start_days or {})
    campaigns: dict[str, TestingCampaign] = {}
    for entry in payload.get("campaigns") or []:
        campaign_id = str(entry.get("campaign_id") or "")
        if wanted is not None and campaign_id not in wanted:
            continue
        campaigns[campaign_id] = TestingCampaign.from_dict(
            entry,
            start_day=int(offsets.get(campaign_id, 0)),
            waves=armed_waves,
            eligibility_mode=eligibility_mode,
            capacity_mode=capacity_mode,
            source_path=str(path),
            subclinical_predicate_mode=subclinical_predicate_mode,
            dp_pass1_never_swabbed_only=dp_pass1_never_swabbed_only,
            dp_pass1_retest_deferral_only=dp_pass1_retest_deferral_only,
            dp_pass1_crew_tier_exclusion_only=dp_pass1_crew_tier_exclusion_only,
        )
    if wanted is not None:
        missing = sorted(wanted - set(campaigns))
        if missing:
            raise KeyError(f"campaigns {missing} not found in {path}")
    declared = set().union(
        *(c.declared_waves for c in campaigns.values())
    ) if campaigns else set()
    undeclared = sorted(set(armed_waves) - declared)
    if undeclared:
        raise ValueError(
            f"waves {undeclared} armed but no loaded campaign in {path} "
            "declares them",
        )
    return campaigns

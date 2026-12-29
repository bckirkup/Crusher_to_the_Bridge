"""Per-person sentinel line list and its exposure denominators.

The ABM's epoch history keeps aggregate counts (and, under ``compact``
retention, nothing per agent at all), so onset epochs and hours ashore do not
survive a run. ``SentinelLedger`` accumulates exactly the per-person fields the
attribution model needs — first symptom epoch, crew status, hours ashore per
port, detection channel, and dominant acquisition route — plus the person-hour
denominators that make a hazard a rate rather than a share (spec §2).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from engines.sim_clock import SimClock
from telemetry_buffer.agent_axes import agent_has_symptomatic_presentation

# Ordered by evidentiary strength: the strongest channel a person ever hit is
# the one reported, since the observation model conditions on it.
CHANNEL_PRIORITY: tuple[str, ...] = ("sick_call", "screening", "cascade", "wearable")
UNREPORTED = "unreported"
# Universal non-reporting tier (ADV-118): pathogen-specific non-reporting tiers
# are derived purely from ``data/pathogens/active_profiles.json`` sick-call
# reporting probabilities and case eligibility without hardcoded pathogen names.
NON_REPORTING_TIERS: frozenset[str] = frozenset({"asymptomatic"})
_ACTIVE_PROFILES_PATH = (
    Path(__file__).resolve().parents[3] / "data" / "pathogens" / "active_profiles.json"
)
_TOKEN_RE = re.compile(r"[a-z0-9]+")
ROLES: tuple[str, ...] = ("passenger", "crew")


@dataclass(frozen=True)
class LineListRecord:
    """One person's sentinel observation."""

    person_id: str
    onset_epoch: int
    crew: bool
    pathogen: str | None
    genotype: str | None
    hours_ashore: dict[str, float]
    reported_via: str
    report_epoch: int | None
    dominant_route: str | None = None
    symptom_tier: str | None = None
    onset_day: float | None = None
    recovery_day: float | None = None
    episode_age_eligible: bool | None = None
    reported_by_caregiver: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Schema-shaped clinical case record."""
        out: dict[str, Any] = {
            "person_id": self.person_id,
            "onset_epoch": self.onset_epoch,
            "crew": self.crew,
            "pathogen": self.pathogen,
            "genotype": self.genotype,
            "hours_ashore": dict(sorted(self.hours_ashore.items())),
            "reported_via": self.reported_via,
            "report_epoch": self.report_epoch,
            "dominant_route": self.dominant_route,
        }
        if self.symptom_tier is not None:
            out["symptom_tier"] = self.symptom_tier
        if self.onset_day is not None:
            out["onset_day"] = round(float(self.onset_day), 6)
        if self.recovery_day is not None:
            out["recovery_day"] = round(float(self.recovery_day), 6)
        if self.episode_age_eligible is not None:
            out["episode_age_eligible"] = bool(self.episode_age_eligible)
        out["reported_by_caregiver"] = bool(self.reported_by_caregiver)
        return out


@dataclass(frozen=True)
class IntroductionRecord:
    """Simulated ground truth: who acquired what, where.

    Not an observation — it exists only for synthetic voyages, where recovery
    of the port hazards can be scored against it. No field dataset has it.
    """

    person_id: str
    epoch: int
    port_id: str
    pathogen: str | None

    def to_dict(self) -> dict[str, Any]:
        """Schema-shaped truth record."""
        return {
            "person_id": self.person_id,
            "epoch": self.epoch,
            "port_id": self.port_id,
            "pathogen": self.pathogen,
        }


@dataclass
class _PortExposure:
    """Person-hours ashore at one port, split by stratum."""

    person_hours_passenger: float = 0.0
    person_hours_crew: float = 0.0
    passengers_ashore: set[int] = field(default_factory=set)
    crew_ashore: set[int] = field(default_factory=set)

    def to_dict(self) -> dict[str, Any]:
        """Schema-shaped exposure denominator."""
        return {
            "person_hours_passenger": round(self.person_hours_passenger, 4),
            "person_hours_crew": round(self.person_hours_crew, 4),
            "n_passengers_ashore": len(self.passengers_ashore),
            "n_crew_ashore": len(self.crew_ashore),
        }


def agent_is_crew(agent: Mapping[str, Any]) -> bool:
    """Crew/passenger split from whichever role field the record carries."""
    role = str(agent.get("role") or "")
    if role:
        return role == "crew"
    return str(agent.get("agent_class") or "").startswith("crew")


def active_pathogen(agent: Mapping[str, Any]) -> str | None:
    """Lowest-sorted pathogen id with an active infection, if any.

    Returns ``None`` for a single-pathogen run or a syndromic-only case, which
    the schema allows: the attribution model treats pathogen as observed-if-
    available rather than required.
    """
    infections = agent.get("pathogen_infections") or {}
    if not isinstance(infections, Mapping):
        return None
    active = [
        str(pid)
        for pid, info in infections.items()
        if isinstance(info, Mapping) and str(info.get("status", "")) == "INFECTED"
    ]
    return min(active, default=None)


def true_onset_epoch(agent: Mapping[str, Any], observed_epoch: int) -> int:
    """Back-date symptom onset from ``epochs_since_symptom_onset`` when present.

    ``SentinelLedger`` first sees a host at the epoch they become symptomatic
    aboard. Boarding draws stamp elapsed illness, so the clinical onset can
    precede embarkation (schema: ``onset_epoch <= 0``). Records without an
    elapsed stamp keep the first-observed epoch.
    """
    infections = agent.get("pathogen_infections") or {}
    elapsed: list[int] = []
    if isinstance(infections, Mapping):
        for info in infections.values():
            if not isinstance(info, Mapping):
                continue
            if str(info.get("illness", "")) != "SYMPTOMATIC":
                continue
            raw = info.get("epochs_since_symptom_onset")
            if raw is None:
                continue
            elapsed.append(int(raw))
    if not elapsed:
        return int(observed_epoch)
    return int(observed_epoch) - max(elapsed)


def active_symptom_tier(agent: Mapping[str, Any]) -> str | None:
    """Return symptom tier/presentation label when explicitly present."""
    explicit = agent.get("symptom_tier")
    if explicit is not None and str(explicit).strip():
        return str(explicit).strip().lower()
    infections = agent.get("pathogen_infections") or {}
    if isinstance(infections, Mapping):
        pid = active_pathogen(agent)
        info = infections.get(pid) if pid is not None else None
        if isinstance(info, Mapping):
            tier = info.get("symptom_tier") or info.get("symptom_severity") or info.get("severity")
            if tier is not None and str(tier).strip():
                return str(tier).strip().lower()
    pres = agent.get("symptom_presentation")
    if pres is not None and str(pres).strip():
        return str(pres).strip().lower()
    return None


def _nonneg_recovery_day(raw: Any) -> float | None:
    if raw is None:
        return None
    val = float(raw)
    return val if val >= 0.0 else None


def _infection_recovery_day(
    infections: Mapping[str, Any],
    pid: str | None,
) -> float | None:
    info = infections.get(pid) if pid is not None else None
    if isinstance(info, Mapping):
        val = _nonneg_recovery_day(info.get("recovery_day"))
        if val is not None:
            return val
    for entry in infections.values():
        if not isinstance(entry, Mapping):
            continue
        if str(entry.get("illness", "")) != "SYMPTOMATIC":
            continue
        val = _nonneg_recovery_day(entry.get("recovery_day"))
        if val is not None:
            return val
    return None


def active_recovery_day(agent: Mapping[str, Any]) -> float | None:
    """Return realized per-episode recovery_day (days) when present (ADV-133)."""
    infections = agent.get("pathogen_infections") or {}
    if isinstance(infections, Mapping):
        found = _infection_recovery_day(infections, active_pathogen(agent))
        if found is not None:
            return found
    return _nonneg_recovery_day(agent.get("recovery_day"))


def _case_role(case: Mapping[str, Any]) -> str:
    return "crew" if bool(case.get("crew")) else "passenger"


def _seq_float(seq: Sequence[Any], idx: int, default: float) -> float:
    return float(seq[idx]) if idx < len(seq) else default


def _tiers_from_pathogen_profile(profile: Mapping[str, Any]) -> frozenset[str]:
    """Derive non-reporting severity tiers from a single pathogen profile."""
    severity = profile.get("severity_model") or {}
    obs = profile.get("observation_model") or {}
    states = severity.get("states") or ()
    if not states:
        return NON_REPORTING_TIERS
    elig = obs.get("syndrome_case_eligibility_by_severity") or ()
    rep_pre = obs.get("reporting_probability_by_severity_pre_recognition") or ()
    rep_post = obs.get("reporting_probability_by_severity_post_recognition") or ()
    tiers: set[str] = set(NON_REPORTING_TIERS)
    for idx, raw_state in enumerate(states):
        state = str(raw_state).strip().lower()
        if not state:
            continue
        e_val = _seq_float(elig, idx, 1.0)
        rep_max = max(_seq_float(rep_pre, idx, 0.0), _seq_float(rep_post, idx, 0.0))
        if e_val <= 0.0 or rep_max <= 0.0:
            tiers.add(state)
    return frozenset(tiers)


def _norm_nonempty(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip().lower()
    return text or None


def _long_tokens(text: str) -> set[str]:
    return {tok for tok in _TOKEN_RE.findall(text) if len(tok) >= 4}


def _config_keys_for_profile(
    entry: Mapping[str, Any],
    fallback_pid: str | None = None,
) -> tuple[set[str], set[str]]:
    """Extract primary IDs and secondary config-derived name tokens for a profile."""
    raw_primary = [entry.get("pathogen_id"), entry.get("id"), fallback_pid]
    aliases = entry.get("aliases")
    if isinstance(aliases, (list, tuple)):
        raw_primary.extend(aliases)
    primary = {norm for raw in raw_primary if (norm := _norm_nonempty(raw)) is not None}
    secondary: set[str] = set()
    norm_name = _norm_nonempty(entry.get("name"))
    if norm_name is not None:
        secondary.add(norm_name)
        secondary.update(_long_tokens(norm_name))
    for pid in primary:
        secondary.update(_long_tokens(pid))
    return primary, secondary


def _iter_profile_entries(raw_doc: Any) -> list[tuple[str | None, Mapping[str, Any]]]:
    if not isinstance(raw_doc, Mapping):
        return []
    entries = raw_doc.get("pathogens")
    if isinstance(entries, list):
        return [(None, entry) for entry in entries if isinstance(entry, Mapping)]
    return [
        (str(pid), entry)
        for pid, entry in raw_doc.items()
        if isinstance(entry, Mapping)
    ]


def _index_pathogen_profiles(raw_doc: Any) -> dict[str, frozenset[str]]:
    """Map config-derived pathogen keys to their non-reporting severity tiers."""
    primary_map: dict[str, frozenset[str]] = {}
    secondary_candidates: dict[str, list[frozenset[str]]] = {}
    for fallback_pid, entry in _iter_profile_entries(raw_doc):
        tiers = _tiers_from_pathogen_profile(entry)
        primary_keys, secondary_keys = _config_keys_for_profile(entry, fallback_pid)
        for key in primary_keys:
            primary_map[key] = tiers
        for key in secondary_keys:
            secondary_candidates.setdefault(key, []).append(tiers)
    out = dict(primary_map)
    for key, tier_list in secondary_candidates.items():
        if key not in out and len(tier_list) == 1:
            out[key] = tier_list[0]
    return out


@lru_cache(maxsize=1)
def _cached_active_profile_non_reporting_tiers() -> dict[str, frozenset[str]]:
    if not _ACTIVE_PROFILES_PATH.is_file():
        return {}
    doc = json.loads(_ACTIVE_PROFILES_PATH.read_text(encoding="utf-8"))
    return _index_pathogen_profiles(doc)


def non_reporting_tiers_for_pathogen(
    pathogen: str | None = None,
    *,
    pathogen_profiles: Mapping[str, Any] | None = None,
) -> frozenset[str]:
    """Return non-reporting severity tiers derived from pathogen sick-call config.

    Severity states with zero case eligibility or zero pre/post sick-call
    reporting probability in ``active_profiles.json`` are marked non-reporting;
    states with positive sick-call reporting probability remain reportable.
    """
    if pathogen is None or not str(pathogen).strip():
        return NON_REPORTING_TIERS
    norm = str(pathogen).strip().lower()
    tier_map = (
        _index_pathogen_profiles(pathogen_profiles)
        if pathogen_profiles is not None
        else _cached_active_profile_non_reporting_tiers()
    )
    return tier_map.get(norm, NON_REPORTING_TIERS)


def _case_is_non_reporting_tier(
    case: Mapping[str, Any],
    *,
    pathogen: str | None = None,
    pathogen_profiles: Mapping[str, Any] | None = None,
) -> bool:
    tier = str(case.get("symptom_tier") or case.get("symptom_presentation") or "").strip().lower()
    if not tier:
        return False
    case_pathogen = case.get("pathogen")
    effective_pathogen = (
        str(case_pathogen)
        if case_pathogen is not None and str(case_pathogen).strip()
        else pathogen
    )
    tiers = non_reporting_tiers_for_pathogen(
        effective_pathogen,
        pathogen_profiles=pathogen_profiles,
    )
    return tier in tiers


def _case_exceeds_max_epoch(raw: Mapping[str, Any], max_epoch: int | None) -> bool:
    if max_epoch is None:
        return False
    if int(raw["onset_epoch"]) > max_epoch:
        return True
    rep = raw.get("report_epoch")
    return rep is not None and int(rep) > max_epoch


def _case_passes_infirmary_filter(
    raw: Mapping[str, Any],
    *,
    exclude_unreported: bool,
    exclude_subclinical: bool,
    require_sick_call: bool,
    max_epoch: int | None,
    pathogen: str | None,
    pathogen_profiles: Mapping[str, Any] | None,
) -> bool:
    channel = str(raw.get("reported_via") or UNREPORTED)
    if exclude_unreported and channel == UNREPORTED:
        return False
    if require_sick_call and channel != "sick_call":
        return False
    if exclude_subclinical and _case_is_non_reporting_tier(
        raw,
        pathogen=pathogen,
        pathogen_profiles=pathogen_profiles,
    ):
        return False
    return not _case_exceeds_max_epoch(raw, max_epoch)


def filter_infirmary_cases(
    cases: Sequence[Mapping[str, Any]],
    *,
    exclude_unreported: bool = True,
    exclude_subclinical: bool = True,
    require_sick_call: bool = True,
    max_epoch: int | None = None,
    pathogen: str | None = None,
    pathogen_profiles: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Filter line-list rows to CDC VSP / infirmary-comparable clinical cases.

    Strictly separates reported infirmary cases from latent onsets:
    - excludes ``reported_via == "unreported"`` (and non-sick-call channels
      such as wearable/cascade when ``require_sick_call=True``);
    - excludes pathogen-configured non-reporting tiers (``"asymptomatic"`` for
      ``norwalk_gi`` so subclinical sick-call reporters are retained per
      ADV-118; ``"asymptomatic"`` and ``"subclinical"`` for pathogens with zero
      subclinical sick-call reporting such as ``sars_cov2_resp``/``influenza_a``);
    - applies optional right-censoring at ``max_epoch`` (e.g., Day-7 morning
      disembarkation at ~175 epochs).
    """
    return [
        dict(raw)
        for raw in cases
        if _case_passes_infirmary_filter(
            raw,
            exclude_unreported=exclude_unreported,
            exclude_subclinical=exclude_subclinical,
            require_sick_call=require_sick_call,
            max_epoch=max_epoch,
            pathogen=pathogen,
            pathogen_profiles=pathogen_profiles,
        )
    ]


def channel_breakdown_from_cases(
    cases: Sequence[Mapping[str, Any]],
) -> dict[str, dict[str, int]]:
    """Count line-list cases by role and reporting channel."""
    all_channels = (*CHANNEL_PRIORITY, UNREPORTED)
    out: dict[str, dict[str, int]] = {
        key: {ch: 0 for ch in all_channels}
        for key in (*ROLES, "total")
    }
    for case in cases:
        role = _case_role(case)
        ch = str(case.get("reported_via") or UNREPORTED)
        if ch not in out[role]:
            out[role][ch] = 0
            out["total"][ch] = 0
        out[role][ch] += 1
        out["total"][ch] += 1
    for key in (*ROLES, "total"):
        out[key]["ll_sick_call"] = out[key]["sick_call"]
        out[key]["ll_total"] = sum(out[key][ch] for ch in all_channels)
    return out


def reconcile_line_list_channels(
    cases: Sequence[Mapping[str, Any]],
    *,
    reported_totals_by_role: Mapping[str, int],
    preboarding_declared_by_role: Mapping[str, int] | None = None,
    strict: bool = False,
) -> dict[str, Any]:
    """Reconcile line-list sick-call counts against onboard infirmary totals.

    Computes ``ll_sick_call - rep_sum`` per role and overall (ADV-042).
    When ``strict=True``, raises ``AssertionError`` if any role fails
    ``ll_sick_call == rep_sum``.
    """
    breakdown = channel_breakdown_from_cases(cases)
    preboard = preboarding_declared_by_role or {}
    per_role: dict[str, dict[str, int | bool]] = {}
    all_ok = True
    for role in ROLES:
        ll_sc = int(breakdown[role]["sick_call"])
        rep_sum = int(reported_totals_by_role.get(role, 0))
        diff = ll_sc - rep_sum
        ok = diff == 0
        all_ok = all_ok and ok
        per_role[role] = {
            "ll_sick_call": ll_sc,
            "ll_screening": int(breakdown[role]["screening"]),
            "ll_cascade": int(breakdown[role]["cascade"]),
            "ll_wearable": int(breakdown[role]["wearable"]),
            "ll_unreported": int(breakdown[role][UNREPORTED]),
            "rep_sum": rep_sum,
            "preboarding_declared_excluded": int(preboard.get(role, 0)),
            "ll_sick_call_minus_rep_sum": diff,
            "reconciled": ok,
        }
    total_ll_sc = sum(int(per_role[r]["ll_sick_call"]) for r in ROLES)
    total_rep = sum(int(per_role[r]["rep_sum"]) for r in ROLES)
    witness = {
        "by_role": per_role,
        "total": {
            "ll_sick_call": total_ll_sc,
            "rep_sum": total_rep,
            "ll_sick_call_minus_rep_sum": total_ll_sc - total_rep,
            "reconciled": all_ok and (total_ll_sc == total_rep),
        },
        "reconciled": all_ok and (total_ll_sc == total_rep),
    }
    if strict and not witness["reconciled"]:
        raise AssertionError(
            "Sentinel line-list sick_call count does not reconcile with "
            f"onboard infirmary rep_sum: {witness}",
        )
    return witness


class SentinelLedger:
    """Accumulate per-person sentinel observations across epochs.

    Retention-independent: it reads the same per-epoch agent records the
    orchestrator already builds, and keeps only one row per person.
    """

    def __init__(self, *, epoch_duration_hours: float = 1.0) -> None:
        self.epoch_duration_hours = float(epoch_duration_hours or 1.0)
        self._clock = SimClock(epoch_duration_hours=self.epoch_duration_hours, mode="hours")
        self.last_epoch = 0
        self._onset: dict[int, int] = {}
        self._crew: dict[int, bool] = {}
        self._pathogen: dict[int, str | None] = {}
        self._hours: dict[int, dict[str, float]] = {}
        self._channel: dict[int, tuple[int, int]] = {}
        self._genotype: dict[int, str] = {}
        self._dominant_route: dict[int, str] = {}
        self._symptom_tier: dict[int, str] = {}
        self._recovery_day: dict[int, float] = {}
        self._episode_age_eligible: dict[int, bool] = {}
        self._reported_by_caregiver: set[int] = set()
        self._exposure: dict[str, _PortExposure] = {}
        self._introductions: list[IntroductionRecord] = []

    def observe_epoch(
        self,
        epoch: int,
        agents: Sequence[Mapping[str, Any]],
        *,
        port_id: str = "",
        ashore_ids: Iterable[int] = (),
        detections: Mapping[str, Iterable[int]] | None = None,
        genotypes: Mapping[int, str] | None = None,
        dominant_routes: Mapping[int, str] | None = None,
        age_eligible_ids: Iterable[int] | None = None,
        age_eligibility_by_agent: Mapping[int, bool] | None = None,
        caregiver_reported_ids: Iterable[int] | None = None,
    ) -> None:
        """Fold one epoch of agent records into the ledger.

        Epochs are clamped to >= 1 the same way ``resolve_epoch_state`` clamps
        them, so a run whose loop starts at 0 still lands on voyage day 1.

        ``genotypes`` are *typed calls delivered this epoch*, not the host's
        true lineage: a line list carries what the assay reported, so a
        miscalled genotype has to be able to reach the attribution model.
        """
        epoch = max(1, int(epoch))
        self.last_epoch = max(self.last_epoch, epoch)
        ashore = {int(a) for a in ashore_ids}
        crew_by_id: dict[int, bool] = {}
        for agent in agents:
            aid, crew = self._observe_agent(agent, epoch)
            crew_by_id[aid] = crew
        if port_id and ashore:
            self._accumulate_ashore(port_id, ashore, crew_by_id)
        self._record_detections(epoch, detections)
        self._record_genotypes(genotypes)
        self._record_dominant_routes(dominant_routes)
        self._record_episode_metadata(
            age_eligible_ids=age_eligible_ids,
            age_eligibility_by_agent=age_eligibility_by_agent,
            caregiver_reported_ids=caregiver_reported_ids,
        )

    def _observe_agent(self, agent: Mapping[str, Any], epoch: int) -> tuple[int, bool]:
        aid = int(agent["agent_id"])
        crew = agent_is_crew(agent)
        self._crew[aid] = crew
        if aid not in self._onset and agent_has_symptomatic_presentation(dict(agent)):
            self._record_agent_onset(aid, agent, epoch)
        if aid in self._onset and aid not in self._recovery_day:
            rec_day = active_recovery_day(agent)
            if rec_day is not None:
                self._recovery_day[aid] = rec_day
        return aid, crew

    def _record_agent_onset(
        self,
        aid: int,
        agent: Mapping[str, Any],
        epoch: int,
    ) -> None:
        self._onset[aid] = true_onset_epoch(agent, epoch)
        self._pathogen[aid] = active_pathogen(agent)
        tier = active_symptom_tier(agent)
        if tier is not None:
            self._symptom_tier[aid] = tier
        inline_route = agent.get("dominant_route")
        route_text = "" if inline_route is None else str(inline_route).strip()
        if route_text:
            self._dominant_route[aid] = route_text

    def _accumulate_ashore(
        self,
        port_id: str,
        ashore: set[int],
        crew_by_id: Mapping[int, bool],
    ) -> None:
        cell = self._exposure.setdefault(port_id, _PortExposure())
        for aid in ashore:
            self._hours.setdefault(aid, {})
            self._hours[aid][port_id] = (
                self._hours[aid].get(port_id, 0.0) + self.epoch_duration_hours
            )
            if crew_by_id.get(aid, self._crew.get(aid, False)):
                cell.person_hours_crew += self.epoch_duration_hours
                cell.crew_ashore.add(aid)
            else:
                cell.person_hours_passenger += self.epoch_duration_hours
                cell.passengers_ashore.add(aid)

    def _record_detections(
        self,
        epoch: int,
        detections: Mapping[str, Iterable[int]] | None,
    ) -> None:
        if not detections:
            return
        for channel, ids in detections.items():
            if channel not in CHANNEL_PRIORITY:
                raise ValueError(f"Unknown detection channel: {channel!r}")
            rank = CHANNEL_PRIORITY.index(channel)
            for raw_id in ids:
                aid = int(raw_id)
                prior = self._channel.get(aid)
                if prior is None or rank < prior[0]:
                    self._channel[aid] = (rank, int(epoch))

    def _record_genotypes(self, genotypes: Mapping[int, str] | None) -> None:
        """Keep each person's first typed genotype call."""
        if not genotypes:
            return
        for raw_id, genotype in genotypes.items():
            label = str(genotype or "").strip()
            if not label:
                continue
            self._genotype.setdefault(int(raw_id), label)

    def _record_dominant_routes(
        self,
        dominant_routes: Mapping[int, str] | None,
    ) -> None:
        """Record each symptomatic agent's dominant establishing route."""
        if not dominant_routes:
            return
        for raw_id, route in dominant_routes.items():
            label = str(route or "").strip()
            if not label:
                continue
            self._dominant_route[int(raw_id)] = label

    def _record_episode_metadata(
        self,
        *,
        age_eligible_ids: Iterable[int] | None,
        age_eligibility_by_agent: Mapping[int, bool] | None,
        caregiver_reported_ids: Iterable[int] | None,
    ) -> None:
        """Persist per-case AGE eligibility and caregiver-report flags (ADV-133)."""
        if age_eligibility_by_agent:
            for raw_id, flag in age_eligibility_by_agent.items():
                aid = int(raw_id)
                if flag or aid not in self._episode_age_eligible:
                    self._episode_age_eligible[aid] = bool(flag)
        if age_eligible_ids:
            for raw_id in age_eligible_ids:
                self._episode_age_eligible[int(raw_id)] = True
        if caregiver_reported_ids:
            for raw_id in caregiver_reported_ids:
                self._reported_by_caregiver.add(int(raw_id))

    def note_introduction(
        self,
        *,
        person_id: str,
        epoch: int,
        port_id: str,
        pathogen: str | None = None,
    ) -> None:
        """Record a port-acquired infection as validation ground truth."""
        self._introductions.append(
            IntroductionRecord(
                person_id=str(person_id),
                epoch=max(1, int(epoch)),
                port_id=str(port_id),
                pathogen=str(pathogen) if pathogen else None,
            ),
        )

    def introductions(self) -> tuple[IntroductionRecord, ...]:
        """Ground-truth introductions in epoch order."""
        return tuple(
            sorted(
                self._introductions,
                key=lambda r: (r.epoch, int(r.person_id)),
            ),
        )

    def records(self) -> tuple[LineListRecord, ...]:
        """Line-list rows for every person with an observed onset."""
        rows: list[LineListRecord] = []
        for aid, onset in self._onset.items():
            channel = self._channel.get(aid)
            reported_via = UNREPORTED if channel is None else CHANNEL_PRIORITY[channel[0]]
            report_epoch = None if channel is None else max(channel[1], onset)
            rows.append(
                LineListRecord(
                    person_id=str(aid),
                    onset_epoch=onset,
                    crew=self._crew.get(aid, False),
                    pathogen=self._pathogen.get(aid),
                    genotype=self._genotype.get(aid),
                    hours_ashore=dict(self._hours.get(aid, {})),
                    reported_via=reported_via,
                    report_epoch=report_epoch,
                    dominant_route=self._dominant_route.get(aid),
                    symptom_tier=self._symptom_tier.get(aid),
                    onset_day=self._clock.days_elapsed(onset),
                    recovery_day=self._recovery_day.get(aid),
                    episode_age_eligible=self._episode_age_eligible.get(aid),
                    reported_by_caregiver=(aid in self._reported_by_caregiver),
                ),
            )
        return tuple(sorted(rows, key=lambda r: (r.onset_epoch, int(r.person_id))))

    def channel_breakdown(self) -> dict[str, dict[str, int]]:
        """Per-role counts across detection channels and unreported rows."""
        return channel_breakdown_from_cases([r.to_dict() for r in self.records()])

    def reconcile_channels(
        self,
        *,
        reported_totals_by_role: Mapping[str, int],
        preboarding_declared_by_role: Mapping[str, int] | None = None,
        strict: bool = False,
    ) -> dict[str, Any]:
        """Reconcile sick-call line-list rows against onboard reported totals."""
        return reconcile_line_list_channels(
            [r.to_dict() for r in self.records()],
            reported_totals_by_role=reported_totals_by_role,
            preboarding_declared_by_role=preboarding_declared_by_role,
            strict=strict,
        )

    def exposure_totals(self) -> dict[str, dict[str, Any]]:
        """Person-hours ashore per port (the hazard denominator)."""
        return {
            port_id: cell.to_dict()
            for port_id, cell in sorted(self._exposure.items())
        }

    def to_payload(
        self,
        *,
        voyage_id: str,
        ship_id: str,
        n_passengers: int = 0,
        n_crew: int = 0,
        platform_class: str | None = None,
        observation_end_epoch: int | None = None,
        wastewater_samples: Sequence[Mapping[str, Any]] = (),
        channel_reconciliation: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Build a ``sentinel_observations.schema.json`` document."""
        cases = [r.to_dict() for r in self.records()]
        payload: dict[str, Any] = {
            "schema_version": "1.0.0",
            "voyage_id": voyage_id,
            "ship_id": ship_id,
            "n_passengers": int(n_passengers),
            "n_crew": int(n_crew),
            "epoch_duration_hours": self.epoch_duration_hours,
            "observation_end_epoch": int(observation_end_epoch or self.last_epoch or 1),
            "clinical_cases": cases,
            "wastewater_samples": [dict(s) for s in wastewater_samples],
            "exposure_totals": self.exposure_totals(),
            "channel_breakdown": channel_breakdown_from_cases(cases),
        }
        if platform_class:
            payload["platform_class"] = platform_class
        if channel_reconciliation is not None:
            payload["channel_reconciliation"] = dict(channel_reconciliation)
        introductions = self.introductions()
        if introductions:
            payload["truth_introductions"] = [r.to_dict() for r in introductions]
        return payload

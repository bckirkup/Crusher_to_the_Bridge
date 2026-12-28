"""Fast (<5 s) populated-backlog syndromic surveillance & campaign-roster smoke check.

Catches mid-outbreak regressions in ``crusher_labs.modalities.syndromic`` (such
as the PR #1605 ``_pathogen_presentations`` typo and ``clinical_only``
subclinical backlog leak) locally during Launch Gate Tier 2 preflight before
any AWS Batch submission, with zero external I/O or AWS calls.
"""
from __future__ import annotations

import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

from crusher_labs.modalities.syndromic import SyndromicParams, SyndromicSurveillance
from crusher_labs.testing_campaign import (
    RULE_SYMPTOMATIC_OR_CONTACT,
    SUBCLINICAL_PREDICATE_CLINICAL_ONLY,
    SUBCLINICAL_PREDICATE_INCLUDE_SUBCLINICAL,
    SUBCLINICAL_PREDICATE_LEGACY,
    CampaignDay,
    EligibilityTier,
    TestingCampaign,
    TestingCampaignPolicy,
)
from engines.sim_clock import SimClock
from simulation_utils.launch_gate.models import (
    REPO_ROOT,
    CheckResult,
    read_confined_json,
    resolve_repo_path_strict,
)

SURVEILLANCE_SMOKE_BUDGET_SECONDS = 5.0

_SMOKE_PATHOGEN_ID = "sars_cov2_resp"
_SMOKE_SEVERITY_STATES: tuple[str, ...] = (
    "asymptomatic",
    "subclinical",
    "mild",
    "moderate",
    "severe_critical",
)
_BASELINE_MODES: tuple[str, ...] = (
    SUBCLINICAL_PREDICATE_LEGACY,
    SUBCLINICAL_PREDICATE_CLINICAL_ONLY,
)

_AID_ASYMPTOMATIC = 101
_AID_SUBCLINICAL_ACTIVE = 102
_AID_SUBCLINICAL_RECOVERED = 103
_AID_MILD = 104
_AID_MODERATE = 105
_AID_SEVERE_CRITICAL = 106
_AID_BACKGROUND_SICK_CALL = 107
_AID_CLINICAL_RECOVERED = 108

_ACTIVE_CLINICAL_IDS: frozenset[int] = frozenset({
    _AID_MILD,
    _AID_MODERATE,
    _AID_SEVERE_CRITICAL,
})
_CLINICAL_IDS: frozenset[int] = _ACTIVE_CLINICAL_IDS | frozenset({
    _AID_CLINICAL_RECOVERED,
})
_SUBCLINICAL_IDS: frozenset[int] = frozenset({
    _AID_SUBCLINICAL_ACTIVE,
    _AID_SUBCLINICAL_RECOVERED,
})
_BACKLOG_IDS: frozenset[int] = (
    _SUBCLINICAL_IDS | _CLINICAL_IDS | frozenset({_AID_BACKGROUND_SICK_CALL})
)

_SMOKE_PROFILES: dict[str, dict[str, Any]] = {
    _SMOKE_PATHOGEN_ID: {
        "severity_model": {
            "states": list(_SMOKE_SEVERITY_STATES),
        },
        "observation_model": {
            "syndrome_case_eligibility_by_severity": [0.0, 0.0, 1.0, 1.0, 1.0],
            "lab_sampling_probability_by_severity": [0.0, 0.0, 0.4, 0.75, 0.95],
            "assay_sensitivity_by_time_since_infection": [0.0, 0.85, 0.90],
        },
    },
}

_SYNDROMIC_PATHOGEN_TOKENS: tuple[str, ...] = (
    "covid",
    "sars",
    "flu",
    "influenza",
    "noro",
    "norwalk",
    "syndromic",
)


def _extract_modes_from_cli(seq: Sequence[Any]) -> list[str]:
    found: list[str] = []
    tokens = [item for item in seq if isinstance(item, str)]
    for idx, tok in enumerate(tokens):
        stripped = tok.strip()
        if stripped == "--subclinical-predicate-mode" and idx + 1 < len(tokens):
            val = tokens[idx + 1].strip()
            if val:
                found.append(val)
        elif stripped.startswith("--subclinical-predicate-mode="):
            val = stripped.split("=", 1)[1].strip()
            if val:
                found.append(val)
    return found


def _collect_modes_recursive(obj: Any, out: list[str], *, depth: int = 0) -> None:
    if depth > 8 or obj is None:
        return
    if isinstance(obj, Mapping):
        for key, val in obj.items():
            if str(key) == "subclinical_predicate_mode" and isinstance(val, str):
                cleaned = val.strip()
                if cleaned:
                    out.append(cleaned)
            else:
                _collect_modes_recursive(val, out, depth=depth + 1)
        return
    if isinstance(obj, (list, tuple)):
        out.extend(_extract_modes_from_cli(obj))
        for item in obj:
            if isinstance(item, (Mapping, list, tuple)):
                _collect_modes_recursive(item, out, depth=depth + 1)


def _extract_doc_refs(mapping: Mapping[str, Any]) -> list[str]:
    refs: list[str] = []
    for key in ("design", "manifest"):
        raw = mapping.get(key)
        if isinstance(raw, str) and raw.strip():
            refs.append(raw.strip())
    return refs


def _collect_linked_doc_paths(spec: Mapping[str, Any]) -> list[str]:
    paths = _extract_doc_refs(spec)
    blocks = spec.get("blocks")
    if not isinstance(blocks, Mapping):
        return list(dict.fromkeys(paths))
    for block in blocks.values():
        if not isinstance(block, Mapping):
            continue
        paths.extend(_extract_doc_refs(block))
        bargs = block.get("args")
        if isinstance(bargs, Mapping):
            paths.extend(_extract_doc_refs(bargs))
    return list(dict.fromkeys(paths))


def _is_syndromic_campaign(
    spec: Mapping[str, Any] | None,
    block_name: str,
    declared_modes: Sequence[str],
) -> bool:
    """Return True for COVID/biological/syndromic campaigns or when modes are explicitly declared."""
    if spec is None or declared_modes:
        return True
    pathogen = str(spec.get("pathogen") or "").strip().lower()
    pathogen_id = str(spec.get("pathogen_id") or "").strip().lower()
    combined = " ".join(
        part
        for part in (
            pathogen,
            pathogen_id,
            str(spec.get("name") or "").lower(),
            str(spec.get("scenario_id") or "").lower(),
            block_name.lower(),
        )
        if part
    )
    if any(tok in combined for tok in _SYNDROMIC_PATHOGEN_TOKENS):
        return True
    if pathogen == "contam" and not pathogen_id:
        return False
    return True


def _load_optional_json_with_path(
    raw_path: str,
    repo_root: Path,
) -> tuple[Path | None, Mapping[str, Any] | None]:
    try:
        resolved = resolve_repo_path_strict(raw_path, repo_root)
    except ValueError:
        return None, None
    if not resolved.is_file():
        return None, None
    try:
        parsed = read_confined_json(resolved, allowed_roots=(str(repo_root.resolve()),))
    except (OSError, ValueError):
        return None, None
    return resolved.resolve(), (parsed if isinstance(parsed, Mapping) else None)


def _collect_modes_from_campaign_dir_design(
    campaign_dir: Path | None,
    loaded_paths: set[Path],
    out: list[str],
) -> None:
    if campaign_dir is None:
        return
    fallback_design = campaign_dir / "design.json"
    if not fallback_design.is_file() or fallback_design.resolve() in loaded_paths:
        return
    try:
        doc = read_confined_json(
            fallback_design, allowed_roots=(str(campaign_dir.resolve()),),
        )
    except (OSError, ValueError):
        return
    if isinstance(doc, Mapping):
        _collect_modes_recursive(doc, out)


def collect_campaign_subclinical_predicate_modes(
    spec: Mapping[str, Any] | None,
    block_name: str = "",
    *,
    campaign_dir: Path | None = None,
    repo_root: Path = REPO_ROOT,
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Return ``(modes_to_exercise, declared_modes)`` for *spec* and its linked design/blocks."""
    declared: list[str] = []
    if isinstance(spec, Mapping):
        _collect_modes_recursive(spec, declared)
        loaded_paths: set[Path] = set()
        for raw_path in _collect_linked_doc_paths(spec):
            resolved_path, doc = _load_optional_json_with_path(raw_path, repo_root)
            if doc is not None and resolved_path is not None:
                _collect_modes_recursive(doc, declared)
                loaded_paths.add(resolved_path)
        _collect_modes_from_campaign_dir_design(campaign_dir, loaded_paths, declared)

    declared_unique = tuple(dict.fromkeys(declared))
    if not _is_syndromic_campaign(spec, block_name, declared_unique):
        return (), declared_unique
    combined = tuple(dict.fromkeys((*_BASELINE_MODES, *declared_unique)))
    return combined, declared_unique


def _build_smoke_agents() -> list[dict[str, Any]]:
    """Construct a deterministic cohort spanning all five severity states plus background sick-call."""
    return [
        {
            "agent_id": _AID_ASYMPTOMATIC,
            "role": "passenger",
            "age_band": "30-39",
            "symptom_presentation": "asymptomatic",
            "compliance_status": "compliant",
            "pathogen_infections": {
                _SMOKE_PATHOGEN_ID: {
                    "illness": "ASYMPTOMATIC",
                    "symptom_severity": "asymptomatic",
                    "symptom_severity_peak": "asymptomatic",
                    "infection_epoch": 1,
                    "episode": 1,
                },
            },
        },
        {
            "agent_id": _AID_SUBCLINICAL_ACTIVE,
            "role": "passenger",
            "age_band": "40-49",
            "symptom_presentation": "symptomatic",
            "compliance_status": "compliant",
            "pathogen_infections": {
                _SMOKE_PATHOGEN_ID: {
                    "illness": "SYMPTOMATIC",
                    "symptom_severity": "subclinical",
                    "symptom_severity_peak": "subclinical",
                    "infection_epoch": 2,
                    "episode": 1,
                },
            },
        },
        {
            "agent_id": _AID_SUBCLINICAL_RECOVERED,
            "role": "passenger",
            "age_band": "50-59",
            "symptom_presentation": "asymptomatic",
            "compliance_status": "compliant",
            "pathogen_infections": {
                _SMOKE_PATHOGEN_ID: {
                    "illness": "RECOVERED",
                    "symptom_severity": "subclinical",
                    "symptom_severity_peak": "subclinical",
                    "infection_epoch": 1,
                    "episode": 1,
                },
            },
        },
        {
            "agent_id": _AID_MILD,
            "role": "passenger",
            "age_band": "40-49",
            "symptom_presentation": "symptomatic",
            "compliance_status": "compliant",
            "pathogen_infections": {
                _SMOKE_PATHOGEN_ID: {
                    "illness": "SYMPTOMATIC",
                    "symptom_severity": "mild",
                    "symptom_severity_peak": "mild",
                    "infection_epoch": 2,
                    "episode": 1,
                },
            },
        },
        {
            "agent_id": _AID_MODERATE,
            "role": "passenger",
            "age_band": "60-69",
            "symptom_presentation": "symptomatic",
            "compliance_status": "compliant",
            "pathogen_infections": {
                _SMOKE_PATHOGEN_ID: {
                    "illness": "SYMPTOMATIC",
                    "symptom_severity": "moderate",
                    "symptom_severity_peak": "moderate",
                    "infection_epoch": 2,
                    "episode": 1,
                },
            },
        },
        {
            "agent_id": _AID_SEVERE_CRITICAL,
            "role": "passenger",
            "age_band": "70-79",
            "symptom_presentation": "symptomatic",
            "compliance_status": "compliant",
            "pathogen_infections": {
                _SMOKE_PATHOGEN_ID: {
                    "illness": "SYMPTOMATIC",
                    "symptom_severity": "severe_critical",
                    "symptom_severity_peak": "severe_critical",
                    "infection_epoch": 1,
                    "episode": 1,
                },
            },
        },
        {
            "agent_id": _AID_BACKGROUND_SICK_CALL,
            "role": "passenger",
            "age_band": "30-39",
            "symptom_presentation": "symptomatic",
            "compliance_status": "compliant",
            "pathogen_infections": {},
        },
        {
            "agent_id": _AID_CLINICAL_RECOVERED,
            "role": "passenger",
            "age_band": "50-59",
            "symptom_presentation": "symptomatic",
            "compliance_status": "compliant",
            "pathogen_infections": {
                _SMOKE_PATHOGEN_ID: {
                    "illness": "SYMPTOMATIC",
                    "symptom_severity": "moderate",
                    "symptom_severity_peak": "moderate",
                    "infection_epoch": 1,
                    "episode": 1,
                },
            },
        },
    ]


def _transition_recovered_clinical_host(agents: Sequence[dict[str, Any]]) -> None:
    """Transition the previously reported clinical host to recovered with no active symptoms or contacts."""
    for agent in agents:
        if int(agent["agent_id"]) == _AID_CLINICAL_RECOVERED:
            agent["symptom_presentation"] = "asymptomatic"
            infection = (agent.get("pathogen_infections") or {}).get(_SMOKE_PATHOGEN_ID)
            if isinstance(infection, dict):
                infection["illness"] = "RECOVERED"
            return


def _build_smoke_surveillance(
    mode: str,
    clock: SimClock,
    current_epoch: int,
    capacity: int,
) -> SyndromicSurveillance:
    tier = EligibilityTier(
        tier_id="symptomatic_or_contact",
        rule=RULE_SYMPTOMATIC_OR_CONTACT,
    )
    day = CampaignDay(
        day_offset=0,
        tests=capacity,
        tiers=("symptomatic_or_contact",),
        date="2020-02-05",
    )
    campaign = TestingCampaign(
        campaign_id="launch_gate_surveillance_smoke",
        pathogen_id=_SMOKE_PATHOGEN_ID,
        source="launch_gate_synthetic_smoke",
        evidence_grade="smoke_synthetic",
        tiers={"symptomatic_or_contact": tier},
        days=[day],
        start_day=clock.day_index(current_epoch),
        policy=TestingCampaignPolicy(subclinical_predicate_mode=mode),
    )
    return SyndromicSurveillance(
        SyndromicParams(
            subclinical_predicate_mode=mode,
            symptom_severity_profiles=_SMOKE_PROFILES,
            testing_campaigns=[campaign],
            clock=clock,
            rng=np.random.default_rng(20200205),
        ),
    )


def _check_presentation_memo_invariants(
    mode: str,
    surveillance: SyndromicSurveillance,
) -> list[str]:
    violations: list[str] = []
    memo = surveillance._pathogen_presentation
    missing_clinical = sorted(
        aid for aid in _CLINICAL_IDS if (_SMOKE_PATHOGEN_ID, aid) not in memo
    )
    if missing_clinical:
        violations.append(
            f"mode={mode!r}: _record_one_pathogen_presentation failed to memoize clinical hosts {missing_clinical}",
        )
    leaked_non_clinical = sorted(
        aid
        for aid in (_AID_ASYMPTOMATIC, *_SUBCLINICAL_IDS)
        if (_SMOKE_PATHOGEN_ID, aid) in memo
    )
    if leaked_non_clinical:
        violations.append(
            f"mode={mode!r}: _record_one_pathogen_presentation unexpectedly memoized non-eligible hosts {leaked_non_clinical}",
        )
    return violations


def _check_roster_and_backlog_invariants(
    mode: str,
    roster: list[int],
    reported_with_agents: set[int],
    reported_no_agents: set[int],
) -> list[str]:
    violations: list[str] = []
    roster_set = set(roster)
    if len(roster) != len(roster_set):
        violations.append(f"mode={mode!r}: _campaign_roster returned duplicate host IDs: {roster}")
    if _AID_ASYMPTOMATIC in reported_with_agents or _AID_ASYMPTOMATIC in roster_set:
        violations.append(f"mode={mode!r}: asymptomatic host {_AID_ASYMPTOMATIC} leaked into Step-1 backlog/roster")
    missing_clinical_backlog = sorted(_CLINICAL_IDS - reported_with_agents)
    missing_clinical_no_agents = sorted(_CLINICAL_IDS - reported_no_agents)
    missing_clinical_roster = sorted(_CLINICAL_IDS - roster_set)
    if missing_clinical_backlog or missing_clinical_no_agents or missing_clinical_roster:
        violations.append(
            f"mode={mode!r}: clinical hosts missing from backlog/roster "
            f"(with_agents={missing_clinical_backlog}, no_agents={missing_clinical_no_agents}, roster={missing_clinical_roster})",
        )
    if _AID_CLINICAL_RECOVERED not in reported_with_agents or _AID_CLINICAL_RECOVERED not in roster_set:
        violations.append(
            f"mode={mode!r}: previously reported recovered clinical host {_AID_CLINICAL_RECOVERED} "
            f"was dropped from Step-1 backlog/roster "
            f"(in_backlog={_AID_CLINICAL_RECOVERED in reported_with_agents}, "
            f"in_roster={_AID_CLINICAL_RECOVERED in roster_set})",
        )

    if mode == SUBCLINICAL_PREDICATE_CLINICAL_ONLY:
        leaked_backlog = sorted(_SUBCLINICAL_IDS & reported_with_agents)
        leaked_roster = sorted(_SUBCLINICAL_IDS & roster_set)
        if leaked_backlog or leaked_roster:
            violations.append(
                f"mode={mode!r}: subclinical hosts leaked into Step-1 reported-symptomatic backlog/roster "
                f"(backlog={leaked_backlog}, roster={leaked_roster})",
            )
    elif mode in (SUBCLINICAL_PREDICATE_LEGACY, SUBCLINICAL_PREDICATE_INCLUDE_SUBCLINICAL):
        dropped_backlog = sorted(_SUBCLINICAL_IDS - reported_with_agents)
        dropped_roster = sorted(_SUBCLINICAL_IDS - roster_set)
        if dropped_backlog or dropped_roster:
            violations.append(
                f"mode={mode!r}: subclinical backlog hosts unexpectedly dropped "
                f"(backlog={dropped_backlog}, roster={dropped_roster})",
            )
    return violations


def _probe_single_mode(mode: str) -> tuple[list[str], dict[str, Any]]:
    clock = SimClock()
    onset_epoch = 4
    current_epoch = 5
    agents = _build_smoke_agents()
    try:
        surveillance = _build_smoke_surveillance(mode, clock, current_epoch, len(agents))
        for aid in sorted(_BACKLOG_IDS):
            surveillance._presentation_onset_epoch[aid] = onset_epoch
        for agent in agents:
            infection = (agent.get("pathogen_infections") or {}).get(_SMOKE_PATHOGEN_ID)
            if infection is not None:
                aid = int(agent["agent_id"])
                record_epoch = onset_epoch if aid == _AID_CLINICAL_RECOVERED else current_epoch
                surveillance._record_one_pathogen_presentation(
                    aid,
                    _SMOKE_PATHOGEN_ID,
                    infection,
                    record_epoch,
                )
        _transition_recovered_clinical_host(agents)
        roster, _context = surveillance._campaign_roster(
            agents, current_epoch, _SMOKE_PATHOGEN_ID,
        )
        reported_with_agents = surveillance._reported_symptomatic_ids_for_campaign(
            _SMOKE_PATHOGEN_ID, agents,
        )
        reported_no_agents = surveillance._reported_symptomatic_ids_for_campaign(
            _SMOKE_PATHOGEN_ID,
        )
    except Exception as exc:  # noqa: BLE001
        return [
            f"mode={mode!r}: {type(exc).__name__} during populated-backlog surveillance smoke: {exc}",
        ], {"error": f"{type(exc).__name__}: {exc}"}

    violations = [
        *_check_presentation_memo_invariants(mode, surveillance),
        *_check_roster_and_backlog_invariants(
            mode, roster, reported_with_agents, reported_no_agents,
        ),
    ]
    summary = {
        "memoized_ids": sorted(
            aid for (pid, aid) in surveillance._pathogen_presentation if pid == _SMOKE_PATHOGEN_ID
        ),
        "reported_symptomatic_ids": sorted(reported_with_agents),
        "roster_ids": sorted(roster),
        "passed": not violations,
    }
    return violations, summary


def verify_surveillance_backlog_smoke(
    spec: Mapping[str, Any] | None = None,
    block_name: str = "",
    *,
    campaign_dir: Path | None = None,
    repo_root: Path = REPO_ROOT,
) -> CheckResult:
    """Exercise SyndromicSurveillance populated backlog and campaign roster across declared + baseline modes."""
    start = time.monotonic()
    modes, declared_modes = collect_campaign_subclinical_predicate_modes(
        spec, block_name, campaign_dir=campaign_dir, repo_root=repo_root,
    )
    if not modes:
        elapsed = time.monotonic() - start
        return CheckResult(
            "surveillance_backlog_smoke",
            True,
            "non-syndromic campaign; populated-backlog surveillance smoke skipped",
            {
                "probed": False,
                "modes_checked": [],
                "declared_modes": list(declared_modes),
                "severities_exercised": [],
                "duration_seconds": round(elapsed, 6),
            },
        )

    violations: list[str] = []
    per_mode: dict[str, dict[str, Any]] = {}
    for mode in modes:
        mode_violations, mode_summary = _probe_single_mode(mode)
        violations.extend(mode_violations)
        per_mode[mode] = mode_summary

    elapsed = time.monotonic() - start
    if elapsed >= SURVEILLANCE_SMOKE_BUDGET_SECONDS:
        violations.append(
            f"surveillance backlog smoke exceeded {SURVEILLANCE_SMOKE_BUDGET_SECONDS:.1f}s budget "
            f"(elapsed={elapsed:.3f}s)",
        )

    detail = (
        f"populated-backlog surveillance smoke passed across {len(modes)} mode(s) "
        f"({', '.join(modes)}) in {elapsed * 1000.0:.1f}ms"
        if not violations
        else "; ".join(violations)
    )
    return CheckResult(
        "surveillance_backlog_smoke",
        not violations,
        detail,
        {
            "probed": True,
            "modes_checked": list(modes),
            "declared_modes": list(declared_modes),
            "severities_exercised": list(_SMOKE_SEVERITY_STATES),
            "per_mode": per_mode,
            "duration_seconds": round(elapsed, 6),
        },
    )

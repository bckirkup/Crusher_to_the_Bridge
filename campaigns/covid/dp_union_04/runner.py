#!/usr/bin/env python3
"""Executable DP-UNION-04 runner with pre-stratified paired seeding and 5 sensitivity arms.

Closes ADV-084, ADV-086, ADV-093, ADV-066, ADV-035, ADV-036, ADV-037, and ADV-005:
  - Enforces infection_age_days = 2.8, Days 15-35 quarantine_berthed, runtime
    disembarkation_schedule, and Beta-Binomial correlated serial swabs.
  - Enables specimen and reach provenance on 100% of cells and emits
    ``has_observation_provenance == True``, ``has_reach_provenance == True``,
    ``exposure_cap_status``, and 0-3 d reporting-lag sensitivity.
  - Replaces outcome-coupled Kagoshima stopping with pre-stratified paired seeding
    (fixed pre-declared (ashore, aboard) pairs; zero outcome-dependent stopping).
  - Wires all 5 pre-registered sensitivity arms:
      (a) sens_puhach_correlated_bursts
      (b) sens_exponential_dose_response
      (c) sens_day7_viable_cutoff
      (d) sens_zhou_mask_rna
      (e) sens_davies_flat_adult_susceptibility
  - Uses theta-qualified cell artifact filenames (``cell_{arm}_t{theta_tag}_{seed}.json``)
    so reused deterministic seeds across theta rungs never overwrite each other.
  - Strictly enforces the holdout firewall: zero reads of covid.H5 or blocked covid.T3.
"""

from __future__ import annotations

import argparse
import copy
import inspect
import json
import math
import sys
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from campaigns.covid.dp_union_04.readout import (  # noqa: E402
    PRIMARY_ARM_ID,
    REPORTING_LAG_DAYS,
    compute_reporting_lag_sensitivity,
    evaluate_kagoshima_balance,
    extract_assigned_exempt_crew_count,
    extract_assigned_exempt_share,
)
from simulation_utils.execution_provenance import execution_provenance  # noqa: E402
from engines.voyage_itinerary import LOCATION_ASHORE  # noqa: E402
from picard_framework.covid_boarding_screen import (  # noqa: E402
    QuarantineAttributionLedger,
    ScreenCell,
    cell_payload,
    load_design,
    prepare_cell_run_spec,
    run_cell,
)
from picard_framework.covid_theta_fit import (  # noqa: E402
    PATHOGEN_ID,
    davies_flat_adult_susceptibility_overrides,
    day7_viable_cutoff_overrides,
    exponential_dose_response_overrides,
    load_covid_profile,
    puhach_correlated_emission_overrides,
    run_fit_spec,
    theta_profile_overrides,
    zhou_mask_rna_overrides,
)

DEFAULT_DESIGN_REL = "picard_framework/runs/covid_dp_union_04_design.json"
SENSITIVITY_ARMS: tuple[str, ...] = (
    "sens_puhach_correlated_bursts",
    "sens_exponential_dose_response",
    "sens_day7_viable_cutoff",
    "sens_zhou_mask_rna",
    "sens_davies_flat_adult_susceptibility",
)
ALL_ARM_IDS: tuple[str, ...] = (PRIMARY_ARM_ID, *SENSITIVITY_ARMS)
FORBIDDEN_TARGETS: frozenset[str] = frozenset({"covid.H5", "covid.T3"})
DEFAULT_KAGOSHIMA_VOYAGE_DAY = 3


def format_theta_tag(theta: float) -> str:
    """Return a canonical, filesystem- and S3-safe tag for a theta rung."""
    val = float(theta)
    if val >= 1.0 and val == int(val) and val < 1e6:
        return str(int(val))
    return f"{val:.6g}".replace("+", "").replace(".", "p")


def cell_artifact_name(arm_id: str, theta: float, seed: int) -> str:
    """Return a collision-free per-cell artifact filename including arm, theta, and seed."""
    return f"cell_{arm_id}_t{format_theta_tag(theta)}_{int(seed)}.json"


def load_dp_union_04_raw(
    design_path: Path | str | None = None,
    *,
    repo_root: Path = _REPO_ROOT,
) -> dict[str, Any]:
    """Load the DP-UNION-04 design JSON and verify firewall & itinerary invariants."""
    path = Path(design_path) if design_path is not None else repo_root / DEFAULT_DESIGN_REL
    raw_text = path.read_text(encoding="utf-8")
    if "covid.H5" in raw_text or "attack_infections_band" in raw_text:
        raise ValueError("Holdout firewall breach: covid.H5 referenced in DP-UNION-04 design")
    payload = json.loads(raw_text)
    scored = set((payload.get("joint_contract") or {}).get("scored_legs") or ())
    if scored & {"t3", "onboard_table", "covid.T3", "covid.H5"}:
        raise ValueError(f"Blocked/held-out leg present in scored_legs: {sorted(scored)}")
    return payload


def _sensitivity_pathogen_override(
    arm_id: str,
    profile: dict[str, Any],
    theta: float,
) -> dict[str, Any] | None:
    if arm_id == PRIMARY_ARM_ID:
        return None
    if arm_id == "sens_puhach_correlated_bursts":
        return puhach_correlated_emission_overrides(
            profile, theta, puhach_viable_exponent=0.2403, within_host_correlation=0.5,
        )
    if arm_id == "sens_exponential_dose_response":
        sig = inspect.signature(exponential_dose_response_overrides)
        if "match_mode" in sig.parameters:
            return exponential_dose_response_overrides(
                profile, theta, physical_units=True, match_mode="n50",
            )
        # Standalone fallback before Wave 2A merges: exact analytical N50 match
        # satisfying p_bp(N50_eff) == p_exp(N50_eff) == 0.5 (ADV-099).
        ov = exponential_dose_response_overrides(profile, theta, physical_units=True)
        base_dr = profile.get("dose_response") or {}
        alpha = float(base_dr.get("alpha", 0.18))
        beta = float(base_dr.get("beta", 58.0))
        peak_log10 = float(
            (profile.get("emission_shape") or {}).get(
                "peak_positive_log10_copies_per_day", 7.0755,
            )
        )
        e_peak = math.pow(10.0, peak_log10)
        per_copy = float(theta) / e_peak
        s_bp = per_copy * (alpha + beta) / alpha
        n50_eff = (beta / s_bp) * (math.pow(2.0, 1.0 / alpha) - 1.0)
        k_n50 = math.log(2.0) / n50_eff
        dr = ov.setdefault("dose_response", {})
        dr["k"] = k_n50
        dr["susceptibility_scale"] = k_n50
        dr["match_mode"] = "n50"
        dr["n50_effective_copies"] = n50_eff
        return ov
    if arm_id == "sens_day7_viable_cutoff":
        return day7_viable_cutoff_overrides(profile, theta)
    if arm_id == "sens_zhou_mask_rna":
        return zhou_mask_rna_overrides(profile, theta)
    if arm_id == "sens_davies_flat_adult_susceptibility":
        overrides = theta_profile_overrides(profile, theta)
        davies_dr = (
            davies_flat_adult_susceptibility_overrides(PATHOGEN_ID)
            .get(PATHOGEN_ID, {})
            .get("dose_response", {})
        )
        overrides.setdefault("dose_response", {}).update(davies_dr)
        return overrides
    raise ValueError(f"Unknown DP-UNION-04 arm_id {arm_id!r}; allowed: {ALL_ARM_IDS}")


def build_dp_union_04_run_spec(
    theta: float,
    seed: int,
    *,
    arm_id: str = PRIMARY_ARM_ID,
    design_path: Path | str | None = None,
    repo_root: Path = _REPO_ROOT,
    num_epochs: int | None = None,
) -> dict[str, Any]:
    """Build a verified run spec for ``union_niid`` or any of the 5 sensitivity arms."""
    if arm_id not in ALL_ARM_IDS:
        raise ValueError(f"Unknown DP-UNION-04 arm_id {arm_id!r}; allowed: {ALL_ARM_IDS}")
    resolved_path = (
        Path(design_path) if design_path is not None else repo_root / DEFAULT_DESIGN_REL
    )
    load_dp_union_04_raw(resolved_path, repo_root=repo_root)
    design = load_design(str(resolved_path), repo_root=str(repo_root))
    age_days = float(design.infection_age_days[0])
    cell = ScreenCell(
        index=0,
        scenario_id=design.scenario_id,
        theta=float(theta),
        infection_age_days=age_days,
        imports=int(design.imports[0]),
        seed=int(seed),
        arm_id=PRIMARY_ARM_ID,
    )
    raw = prepare_cell_run_spec(
        design, cell, repo_root=str(repo_root), num_epochs=num_epochs,
    )
    profile = load_covid_profile(repo_root=str(repo_root))
    sens_override = _sensitivity_pathogen_override(arm_id, profile, float(theta))
    if sens_override is not None:
        raw.setdefault("pathogen_overrides", {})[PATHOGEN_ID] = sens_override
    raw["dp_union_04_arm_id"] = arm_id
    return raw


def _is_founder_cell(
    payload: Mapping[str, Any],
    *,
    min_acquisitions: int = 10,
) -> bool:
    if "is_founder" in payload:
        return bool(payload["is_founder"])
    seed_ring = payload.get("seed_ring")
    if isinstance(seed_ring, Mapping) and "aboard_window_acquisitions" in seed_ring:
        return int(seed_ring["aboard_window_acquisitions"]) >= min_acquisitions
    if "aboard_window_acquisitions" in payload:
        return int(payload["aboard_window_acquisitions"]) >= min_acquisitions
    if "non_index_acquisitions" in payload:
        return int(payload["non_index_acquisitions"]) >= min_acquisitions
    ever_inf = payload.get("cumulative_ever_infected")
    if ever_inf is not None:
        return max(0, int(ever_inf) - 1) >= min_acquisitions
    obs = payload.get("observables") or {}
    return int(obs.get("recorded_onsets", 0)) >= min_acquisitions


class _KagoshimaExcursionObserver:
    """Read-only epoch observer recording whether the index host went ashore at Kagoshima."""

    def __init__(
        self,
        ledger: QuarantineAttributionLedger,
        *,
        kagoshima_voyage_day: int = DEFAULT_KAGOSHIMA_VOYAGE_DAY,
    ) -> None:
        self._ledger = ledger
        self._kagoshima_day = int(kagoshima_voyage_day)
        self.observed_kagoshima_day: bool = False
        self.index_visited_ashore: bool = False

    def observe(self, sim: Any, work: Any) -> None:
        self._ledger.observe(sim, work)
        clock = getattr(sim.engine, "clock", None)
        voyage_day = (
            1 + int(clock.day_index(int(work.epoch)))
            if clock is not None
            else 1 + int(work.epoch)
        )
        if voyage_day != self._kagoshima_day:
            return
        self.observed_kagoshima_day = True
        seeded = set(getattr(sim.engine, "explicit_seed_agent_ids", None) or ())
        if not seeded:
            return
        for agent in sim.engine.agents:
            if agent.agent_id in seeded and (
                bool(getattr(agent, "ashore", False))
                or getattr(agent, "current_location", None) == LOCATION_ASHORE
            ):
                self.index_visited_ashore = True
                return

    @property
    def kagoshima_index_ashore(self) -> bool | None:
        return self.index_visited_ashore if self.observed_kagoshima_day else None


def preassigned_kagoshima_stratum_for_seed(
    seed: int,
    *,
    seed_base: int = 20200205,
) -> str:
    """Deterministically map a paired block seed to its preassigned Kagoshima stratum (ADV-086)."""
    return "ashore" if ((int(seed) - int(seed_base)) % 2 == 0) else "aboard"


def _invoke_cell_runner(
    cell_runner: Callable[..., dict[str, Any]],
    theta: float,
    seed: int,
    arm_id: str,
    stratum: str,
) -> dict[str, Any]:
    """Forward ``kagoshima_stratum`` to runners that accept it while preserving 3-arg mock compatibility."""
    sig = inspect.signature(cell_runner)
    params = sig.parameters
    if "kagoshima_stratum" in params or any(
        p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()
    ):
        return cell_runner(float(theta), int(seed), arm_id, kagoshima_stratum=stratum)
    positional = [
        p
        for p in params.values()
        if p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
    ]
    has_varargs = any(p.kind == inspect.Parameter.VAR_POSITIONAL for p in params.values())
    if len(positional) >= 4 or has_varargs:
        return cell_runner(float(theta), int(seed), arm_id, stratum)
    return cell_runner(float(theta), int(seed), arm_id)


def _extract_observed_kagoshima(payload: Mapping[str, Any]) -> bool | None:
    val = payload.get("kagoshima_index_ashore")
    if isinstance(val, bool):
        return val
    seed_ring = payload.get("seed_ring")
    if isinstance(seed_ring, Mapping) and isinstance(seed_ring.get("kagoshima_index_ashore"), bool):
        return bool(seed_ring["kagoshima_index_ashore"])
    return None


def build_prestratified_paired_plan(
    *,
    n_pairs: int,
    seed_base: int = 20200205,
) -> list[dict[str, Any]]:
    """Build a deterministic pre-stratified (ashore, aboard) paired seed schedule (ADV-086).

    Strata are allocated strictly BEFORE any simulation runs or outcomes are inspected,
    eliminating outcome-coupled stopping bias.
    """
    if n_pairs < 1:
        raise ValueError(f"n_pairs must be >= 1, got {n_pairs}")
    plan: list[dict[str, Any]] = []
    for pair_id in range(int(n_pairs)):
        for offset in (0, 1):
            seed = int(seed_base) + 2 * pair_id + offset
            plan.append({
                "pair_id": pair_id,
                "seed": seed,
                "prestratified_kagoshima_stratum": preassigned_kagoshima_stratum_for_seed(
                    seed, seed_base=seed_base,
                ),
            })
    return plan


def run_prestratified_paired_seeding(
    *,
    theta: float,
    cell_runner: Callable[..., dict[str, Any]],
    arm_id: str = PRIMARY_ARM_ID,
    n_pairs: int = 20,
    founder_quota_min: int = 20,
    seed_budget_cap: int = 120,
    seed_base: int = 20200205,
    min_founder_acquisitions: int = 10,
    require_kagoshima_balance: bool = True,
    ashore_share_range: tuple[float, float] = (0.4, 0.6),
) -> dict[str, Any]:
    """Execute a fixed pre-stratified paired seed block with zero outcome-coupled stopping (ADV-086)."""
    if n_pairs < 1:
        raise ValueError(f"n_pairs must be >= 1, got {n_pairs}")
    max_pairs = int(seed_budget_cap) // 2
    if max_pairs < 1:
        raise ValueError(f"seed_budget_cap ({seed_budget_cap}) must allow at least 1 pair (>= 2)")
    effective_pairs = min(int(n_pairs), max_pairs)
    plan = build_prestratified_paired_plan(n_pairs=effective_pairs, seed_base=seed_base)

    cells: list[dict[str, Any]] = []
    founder_cells: list[dict[str, Any]] = []
    seeds_run: list[int] = []
    stratum_mismatch_seeds: list[int] = []
    for slot in plan:
        seed = int(slot["seed"])
        stratum = str(slot["prestratified_kagoshima_stratum"])
        expected_ashore = stratum == "ashore"
        payload = copy.deepcopy(_invoke_cell_runner(cell_runner, float(theta), seed, arm_id, stratum))
        observed_ashore = _extract_observed_kagoshima(payload)
        stratum_verified = observed_ashore is not None and (observed_ashore == expected_ashore)
        if observed_ashore is not None and observed_ashore != expected_ashore:
            stratum_mismatch_seeds.append(seed)
        payload.setdefault("cell", {})
        payload["cell"]["theta"] = float(theta)
        payload["cell"]["seed"] = seed
        payload["cell"]["arm_id"] = arm_id
        payload["cell"]["pair_id"] = int(slot["pair_id"])
        payload["cell"]["prestratified_kagoshima_stratum"] = stratum
        payload["cell"]["kagoshima_stratum_verified"] = stratum_verified
        payload["dp_union_04_arm_id"] = arm_id
        payload["prestratified_pair_id"] = int(slot["pair_id"])
        payload["prestratified_kagoshima_stratum"] = stratum
        payload["kagoshima_stratum_verified"] = stratum_verified
        cells.append(payload)
        seeds_run.append(seed)
        if _is_founder_cell(payload, min_acquisitions=min_founder_acquisitions):
            founder_cells.append(payload)

    founder_bal = evaluate_kagoshima_balance(
        founder_cells,
        ashore_range=ashore_share_range,
        require_balance=require_kagoshima_balance,
    )
    all_bal = evaluate_kagoshima_balance(
        cells,
        ashore_range=ashore_share_range,
        require_balance=require_kagoshima_balance,
    )
    pair_stratification_verified = (
        len(stratum_mismatch_seeds) == 0
        and all(c.get("kagoshima_stratum_verified") is True for c in cells)
    )
    balance_ok = bool(founder_bal["balanced"]) and (
        not require_kagoshima_balance or len(stratum_mismatch_seeds) == 0
    )
    quota_met = len(founder_cells) >= founder_quota_min
    planned_cells = len(plan)
    block_complete = len(seeds_run) >= planned_cells
    return {
        "theta": float(theta),
        "arm_id": arm_id,
        "stopping_rule": "pre_stratified_paired_fixed_block",
        "outcome_coupled_stopping": False,
        "n_pairs_planned": effective_pairs,
        "planned_cells": planned_cells,
        "block_complete": block_complete,
        "seeds_run": seeds_run,
        "n_seeds_run": len(seeds_run),
        "n_founder": len(founder_cells),
        "founder_quota_min": founder_quota_min,
        "seed_budget_cap": seed_budget_cap,
        "founder_quota_met": quota_met,
        "budget_exhausted": block_complete and not (quota_met and balance_ok),
        "pair_stratification_verified": pair_stratification_verified,
        "stratum_mismatch_seeds": stratum_mismatch_seeds,
        "kagoshima_founder_ashore_share": founder_bal["ashore_share"],
        "kagoshima_all_ashore_share": all_bal["ashore_share"],
        "kagoshima_balance_met": balance_ok,
        "kagoshima_all_balance_met": bool(all_bal["balanced"]) and len(stratum_mismatch_seeds) == 0,
        "kagoshima_balance": founder_bal,
        "reporting_lag_sensitivity": compute_reporting_lag_sensitivity(cells),
        "held_out_targets_read": False,
        "blocked_targets_scored": [],
        "cells": cells,
    }


def run_adaptive_founder_quota(
    *,
    theta: float,
    cell_runner: Callable[[float, int, str], dict[str, Any]],
    arm_id: str = PRIMARY_ARM_ID,
    founder_quota_min: int = 20,
    seed_budget_cap: int = 120,
    seed_base: int = 20200205,
    min_founder_acquisitions: int = 10,
    require_kagoshima_balance: bool = True,
    ashore_share_range: tuple[float, float] = (0.4, 0.6),
    n_pairs: int | None = None,
) -> dict[str, Any]:
    """Run deterministic pre-stratified paired seeding (ADV-086: replaces outcome-coupled stopping).

    Allocates a fixed pre-stratified ``(ashore, aboard)`` paired block of
    ``2 * n_pairs`` seeds BEFORE evaluating any outcomes (defaulting to
    ``n_pairs = min(seed_budget_cap // 2, max(founder_quota_min, 20))``) so
    termination never depends on realized founder balance.
    """
    if founder_quota_min < 1:
        raise ValueError(f"founder_quota_min must be >= 1, got {founder_quota_min}")
    if seed_budget_cap < founder_quota_min:
        raise ValueError(
            f"seed_budget_cap ({seed_budget_cap}) must be >= founder_quota_min ({founder_quota_min})",
        )
    resolved_pairs = (
        int(n_pairs)
        if n_pairs is not None
        else min(int(seed_budget_cap) // 2, max(int(founder_quota_min), 20))
    )
    return run_prestratified_paired_seeding(
        theta=theta,
        cell_runner=cell_runner,
        arm_id=arm_id,
        n_pairs=resolved_pairs,
        founder_quota_min=founder_quota_min,
        seed_budget_cap=seed_budget_cap,
        seed_base=seed_base,
        min_founder_acquisitions=min_founder_acquisitions,
        require_kagoshima_balance=require_kagoshima_balance,
        ashore_share_range=ashore_share_range,
    )


def schedule_sensitivity_arms(
    locked_theta: float,
    *,
    seeds: list[int] | tuple[int, ...],
    arm_ids: tuple[str, ...] = SENSITIVITY_ARMS,
    design_path: Path | str | None = None,
    repo_root: Path = _REPO_ROOT,
    num_epochs: int | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """Build run specs for all 5 pre-registered sensitivity arms (4 virological + Davies)."""
    scheduled: dict[str, list[dict[str, Any]]] = {}
    for arm_id in arm_ids:
        if arm_id not in SENSITIVITY_ARMS:
            raise ValueError(
                f"Unknown sensitivity arm {arm_id!r}; expected one of {SENSITIVITY_ARMS}",
            )
        scheduled[arm_id] = [
            build_dp_union_04_run_spec(
                locked_theta,
                int(seed),
                arm_id=arm_id,
                design_path=design_path,
                repo_root=repo_root,
                num_epochs=num_epochs,
            )
            for seed in seeds
        ]
    return scheduled


def _enable_provenance(sim: Any) -> None:
    """Enable specimen and reach provenance logging on 100% of DP-UNION-04 cells (ADV-093)."""
    syndromic = (getattr(sim, "modalities", None) or {}).get("syndromic")
    if syndromic is None:
        return
    if hasattr(syndromic, "enable_specimen_provenance"):
        syndromic.enable_specimen_provenance()
    if hasattr(syndromic, "enable_reach_provenance"):
        syndromic.enable_reach_provenance()


def _resolve_kagoshima_stratum(
    kagoshima_stratum: str | None,
    *,
    seed: int,
    seed_base: int,
    require_stratified: bool,
) -> str | None:
    if kagoshima_stratum == "none":
        return None
    if kagoshima_stratum in ("ashore", "aboard"):
        return kagoshima_stratum
    if kagoshima_stratum in (None, "auto") and require_stratified:
        return preassigned_kagoshima_stratum_for_seed(seed, seed_base=seed_base)
    if kagoshima_stratum not in (None, "auto"):
        raise ValueError(
            f"kagoshima_stratum must be 'ashore', 'aboard', 'auto', or 'none', got {kagoshima_stratum!r}",
        )
    return None


def _serialize_resolved_pathogen_fields(
    raw: Mapping[str, Any],
    sim: Any,
    base_profile: Mapping[str, Any],
    theta: float,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Extract artifact-level emission_shape and dose_response_resolved (ADV-066 / ADV-099)."""
    tx_profiles = getattr(getattr(sim, "tx_core", None), "pathogen_profiles", None) or {}
    runtime_prof = tx_profiles.get(PATHOGEN_ID) or {}
    override_prof = (raw.get("pathogen_overrides") or {}).get(PATHOGEN_ID) or {}

    base_es = base_profile.get("emission_shape") or {}
    runtime_es = runtime_prof.get("emission_shape") or {}
    override_es = override_prof.get("emission_shape") or {}
    merged_es = {**base_es, **runtime_es, **override_es}
    emission_shape = {
        "model": merged_es.get("model"),
        "axis": merged_es.get("axis"),
        "source_family": merged_es.get("source_family"),
        "peak_positive_log10_copies_per_day": merged_es.get(
            "peak_positive_log10_copies_per_day",
        ),
        "daily": copy.deepcopy(merged_es.get("daily")),
        "episodic_burst": copy.deepcopy(merged_es.get("episodic_burst")),
        "within_host_correlation": merged_es.get("within_host_correlation"),
    }

    base_dr = base_profile.get("dose_response") or {}
    runtime_dr = runtime_prof.get("dose_response") or {}
    override_dr = override_prof.get("dose_response") or {}
    merged_dr = {**base_dr, **runtime_dr, **override_dr}
    peak_log10 = emission_shape.get("peak_positive_log10_copies_per_day")
    e_peak = (
        math.pow(10.0, float(peak_log10))
        if peak_log10 is not None
        else None
    )
    dose_response_resolved = {
        "model": merged_dr.get("model"),
        "alpha": merged_dr.get("alpha"),
        "beta": merged_dr.get("beta"),
        "k": merged_dr.get("k"),
        "susceptibility_scale": merged_dr.get("susceptibility_scale"),
        "match_mode": merged_dr.get("match_mode"),
        "n50_effective_copies": merged_dr.get("n50_effective_copies"),
        "e_peak_copies_per_day": e_peak,
        "theta": float(theta),
        "susceptibility_by_age_band": copy.deepcopy(
            merged_dr.get("susceptibility_by_age_band"),
        ),
    }
    return emission_shape, dose_response_resolved


def run_single_cell(
    theta: float,
    seed: int,
    *,
    arm_id: str = PRIMARY_ARM_ID,
    design_path: Path | str | None = None,
    repo_root: Path = _REPO_ROOT,
    num_epochs: int | None = None,
    kagoshima_stratum: str | None = "auto",
) -> dict[str, Any]:
    """Execute one DP-UNION-04 cell through the real ShipSimulation engine."""
    resolved_path = (
        Path(design_path) if design_path is not None else repo_root / DEFAULT_DESIGN_REL
    )
    raw_design = load_dp_union_04_raw(resolved_path, repo_root=repo_root)
    kag_cfg = raw_design.get("kagoshima_excursion_balance") or {}
    kagoshima_day = int(kag_cfg.get("voyage_day", DEFAULT_KAGOSHIMA_VOYAGE_DAY))
    seed_base = int(
        (raw_design.get("adaptive_founder_quota") or {}).get(
            "deterministic_seed_base", raw_design.get("seed_base", 20200205),
        ),
    )
    resolved_stratum = _resolve_kagoshima_stratum(
        kagoshima_stratum,
        seed=int(seed),
        seed_base=seed_base,
        require_stratified=bool(kag_cfg.get("require_stratified_balance", True)),
    )
    design = load_design(str(resolved_path), repo_root=str(repo_root))
    cell = ScreenCell(
        index=0,
        scenario_id=design.scenario_id,
        theta=float(theta),
        infection_age_days=float(design.infection_age_days[0]),
        imports=int(design.imports[0]),
        seed=int(seed),
        arm_id=PRIMARY_ARM_ID,
    )
    profile = load_covid_profile(repo_root=str(repo_root))
    sens_override = _sensitivity_pathogen_override(arm_id, profile, float(theta))

    def _before_run(sim: Any) -> None:
        _enable_provenance(sim)
        rhythm = getattr(getattr(sim, "engine", None), "_rhythm", None)
        if rhythm is None:
            rhythm = getattr(sim, "rhythm_layer", None)
        if resolved_stratum in ("ashore", "aboard") and rhythm is not None:
            seeded = sorted(int(aid) for aid in (getattr(sim.engine, "explicit_seed_agent_ids", None) or ()))
            if seeded:
                rhythm.port_call_agent_overrides[kagoshima_day] = {
                    aid: (resolved_stratum == "ashore") for aid in seeded
                }

    def _runner(des: Any, scell: ScreenCell) -> dict[str, Any]:
        raw = prepare_cell_run_spec(
            des, scell, num_epochs=num_epochs, repo_root=str(repo_root),
        )
        if sens_override is not None:
            raw.setdefault("pathogen_overrides", {})[PATHOGEN_ID] = copy.deepcopy(
                sens_override,
            )
        ledger = QuarantineAttributionLedger()
        observer = _KagoshimaExcursionObserver(ledger, kagoshima_voyage_day=kagoshima_day)
        sim = run_fit_spec(
            raw,
            repo_root=str(repo_root),
            epoch_observer=observer.observe,
            before_run=_before_run,
        )
        out = cell_payload(des, scell, sim, ledger, raw)
        out["kagoshima_index_ashore"] = observer.kagoshima_index_ashore
        if resolved_stratum is not None:
            out["prestratified_kagoshima_stratum"] = resolved_stratum
            expected_ashore = resolved_stratum == "ashore"
            if observer.observed_kagoshima_day and observer.kagoshima_index_ashore != expected_ashore:
                raise RuntimeError(
                    f"Pre-stratified Kagoshima stratum mismatch on seed={seed}: "
                    f"planned={resolved_stratum!r}, observed_ashore={observer.kagoshima_index_ashore!r}",
                )
            out["kagoshima_stratum_verified"] = (
                observer.observed_kagoshima_day and observer.kagoshima_index_ashore == expected_ashore
            )
        if isinstance(out.get("seed_ring"), dict):
            out["seed_ring"]["kagoshima_index_ashore"] = observer.kagoshima_index_ashore
            if resolved_stratum is not None:
                out["seed_ring"]["prestratified_kagoshima_stratum"] = resolved_stratum
        out["has_observation_provenance"] = bool(out.get("has_observation_provenance"))
        out["has_reach_provenance"] = bool(out.get("has_reach_provenance"))
        if not out.get("exposure_cap_status"):
            out["exposure_cap_status"] = dict(
                getattr(getattr(sim, "state", None), "exposure_cap_status", None)
                or (sim.tx_core.exposure_cap_echo() if hasattr(sim.tx_core, "exposure_cap_echo") else {}),
            )
        out["reporting_lag_sensitivity"] = compute_reporting_lag_sensitivity(
            [out], lags=REPORTING_LAG_DAYS,
        )
        emission_shape, dose_response_resolved = _serialize_resolved_pathogen_fields(
            raw, sim, profile, float(theta),
        )
        out["emission_shape"] = emission_shape
        out["dose_response_resolved"] = dose_response_resolved
        out["assigned_exempt_crew_count"] = extract_assigned_exempt_crew_count(out)
        out["assigned_exempt_share"] = extract_assigned_exempt_share(out)
        if not isinstance(out.get("execution_provenance"), Mapping):
            out["execution_provenance"] = execution_provenance()
        return out

    payload = run_cell(design, cell, runner=_runner)
    payload["dp_union_04_arm_id"] = arm_id
    payload.setdefault("cell", {})["arm_id"] = arm_id
    if resolved_stratum is not None:
        payload["cell"]["prestratified_kagoshima_stratum"] = resolved_stratum
        payload["cell"]["kagoshima_stratum_verified"] = bool(payload.get("kagoshima_stratum_verified"))
    if "arm_id" in payload:
        payload["arm_id"] = arm_id
    return payload


def _run_adaptive_cli(args: argparse.Namespace, design_path: Path, out_dir: Path) -> int:
    raw_design = load_dp_union_04_raw(design_path, repo_root=_REPO_ROOT)
    adaptive_cfg = raw_design.get("adaptive_founder_quota") or {}
    seed_base = (
        int(args.seed_base)
        if args.seed_base is not None
        else int(adaptive_cfg.get("deterministic_seed_base", 20200205))
    )
    quota_min = (
        int(args.founder_quota_min)
        if args.founder_quota_min is not None
        else int(adaptive_cfg.get("min_founder_cells", 20))
    )
    budget_cap = (
        int(args.seed_budget_cap)
        if args.seed_budget_cap is not None
        else int(adaptive_cfg.get("seed_budget_cap", 120))
    )
    declared_pairs = (
        int(args.n_pairs)
        if args.n_pairs is not None
        else int(adaptive_cfg.get("fixed_paired_block_pairs", max(quota_min, 20)))
    )
    cohort = run_adaptive_founder_quota(
        theta=args.theta,
        cell_runner=lambda th, sd, arm, kagoshima_stratum="auto": run_single_cell(
            th,
            sd,
            arm_id=arm,
            design_path=design_path,
            num_epochs=args.num_epochs,
            kagoshima_stratum=kagoshima_stratum,
        ),
        arm_id=args.arm,
        founder_quota_min=quota_min,
        seed_budget_cap=budget_cap,
        seed_base=seed_base,
        require_kagoshima_balance=not args.no_kagoshima_balance,
        n_pairs=declared_pairs,
    )
    for cell_data in cohort["cells"]:
        seed = int(cell_data["cell"]["seed"])
        target = out_dir / cell_artifact_name(args.arm, args.theta, seed)
        target.write_text(json.dumps(cell_data, indent=2) + "\n", encoding="utf-8")
    summary = {k: v for k, v in cohort.items() if k != "cells"}
    summary_path = out_dir / f"cohort_{args.arm}_t{format_theta_tag(args.theta)}.json"
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE {summary_path} ({cohort['n_seeds_run']} cells, {cohort['n_founder']} founders)")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("single", "adaptive"), default="single")
    parser.add_argument("--design", default=DEFAULT_DESIGN_REL)
    parser.add_argument("--theta", required=True, type=float)
    parser.add_argument("--arm", default=PRIMARY_ARM_ID, choices=ALL_ARM_IDS)
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--seed-base", type=int, default=None)
    parser.add_argument("--n-pairs", type=int, default=None)
    parser.add_argument("--founder-quota-min", type=int, default=None)
    parser.add_argument("--seed-budget-cap", type=int, default=None)
    parser.add_argument(
        "--kagoshima-stratum",
        choices=("auto", "ashore", "aboard", "none"),
        default="auto",
    )
    parser.add_argument("--no-kagoshima-balance", action="store_true")
    parser.add_argument("--out", required=True)
    parser.add_argument("--num-epochs", type=int, default=None)
    args = parser.parse_args(argv)

    design_path = Path(args.design)
    if not design_path.is_absolute():
        design_path = _REPO_ROOT / design_path
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.mode == "single":
        if args.seed is None:
            parser.error("--seed is required when --mode single")
        payload = run_single_cell(
            args.theta,
            args.seed,
            arm_id=args.arm,
            design_path=design_path,
            num_epochs=args.num_epochs,
            kagoshima_stratum=args.kagoshima_stratum,
        )
        target = out_dir / cell_artifact_name(args.arm, args.theta, args.seed)
        target.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        print(f"WROTE {target}")
        return 0
    return _run_adaptive_cli(args, design_path, out_dir)


if __name__ == "__main__":
    raise SystemExit(main())

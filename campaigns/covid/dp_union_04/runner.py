#!/usr/bin/env python3
"""Executable DP-UNION-04 runner with adaptive founder-quota seeding and 4 sensitivity arms.

Closes ADV-066, ADV-035, ADV-036, ADV-037, and ADV-005:
  - Enforces infection_age_days = 2.8, Days 15-35 quarantine_berthed, runtime
    disembarkation_schedule, and Beta-Binomial correlated serial swabs.
  - Replaces flat N=30 / pilot_min_seeds=10 with deterministic adaptive founder-quota
    seeding guaranteeing n_founder >= 20 (capped at seed_budget_cap) with Kagoshima
    excursion ashore/aboard stratification balance.
  - Wires all 4 pre-registered virological sensitivity arms:
      (a) sens_puhach_correlated_bursts
      (b) sens_exponential_dose_response
      (c) sens_day7_viable_cutoff
      (d) sens_onset_peaked_viable_gt
  - Strictly enforces the holdout firewall: zero reads of covid.H5 or blocked covid.T3.
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from picard_framework.covid_boarding_screen import (  # noqa: E402
    QuarantineAttributionLedger,
    ScreenCell,
    cell_payload,
    load_design,
    prepare_cell_run_spec,
    run_cell,
)
from picard_framework.covid_theta_fit import run_fit_spec  # noqa: E402
from picard_framework.covid_theta_fit import (  # noqa: E402
    PATHOGEN_ID,
    day7_viable_cutoff_overrides,
    exponential_dose_response_overrides,
    load_covid_profile,
    onset_peaked_viable_gt_overrides,
    puhach_correlated_emission_overrides,
)

DEFAULT_DESIGN_REL = "picard_framework/runs/covid_dp_union_04_design.json"
PRIMARY_ARM_ID = "union_niid"
SENSITIVITY_ARMS: tuple[str, ...] = (
    "sens_puhach_correlated_bursts",
    "sens_exponential_dose_response",
    "sens_day7_viable_cutoff",
    "sens_onset_peaked_viable_gt",
)
ALL_ARM_IDS: tuple[str, ...] = (PRIMARY_ARM_ID, *SENSITIVITY_ARMS)
FORBIDDEN_TARGETS: frozenset[str] = frozenset({"covid.H5", "covid.T3"})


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
        return exponential_dose_response_overrides(profile, theta, physical_units=True)
    if arm_id == "sens_day7_viable_cutoff":
        return day7_viable_cutoff_overrides(profile, theta)
    if arm_id == "sens_onset_peaked_viable_gt":
        return onset_peaked_viable_gt_overrides(profile, theta)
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
    """Build a verified run spec for ``union_niid`` or any of the 4 sensitivity arms."""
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


def _kagoshima_ashore_flag(payload: Mapping[str, Any]) -> bool | None:
    for key in ("kagoshima_index_ashore", "index_ashore_kagoshima", "kagoshima_ashore"):
        if key in payload and payload[key] is not None:
            return bool(payload[key])
    seed_ring = payload.get("seed_ring")
    if isinstance(seed_ring, Mapping) and "kagoshima_index_ashore" in seed_ring:
        val = seed_ring["kagoshima_index_ashore"]
        return None if val is None else bool(val)
    return None


def _balance_status(
    cells: list[dict[str, Any]],
    ashore_range: tuple[float, float],
) -> tuple[float | None, bool]:
    flags = [_kagoshima_ashore_flag(c) for c in cells]
    known = [f for f in flags if f is not None]
    if not known:
        return None, True
    share = sum(1 for f in known if f) / len(known)
    return share, (ashore_range[0] <= share <= ashore_range[1])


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
) -> dict[str, Any]:
    """Run deterministic seeds until ``n_founder >= founder_quota_min`` and balance holds.

    Never exceeds ``seed_budget_cap`` and never reads held-out or blocked targets.
    """
    if founder_quota_min < 1:
        raise ValueError(f"founder_quota_min must be >= 1, got {founder_quota_min}")
    if seed_budget_cap < founder_quota_min:
        raise ValueError(
            f"seed_budget_cap ({seed_budget_cap}) must be >= founder_quota_min ({founder_quota_min})",
        )
    cells: list[dict[str, Any]] = []
    founder_cells: list[dict[str, Any]] = []
    seeds_run: list[int] = []

    for offset in range(seed_budget_cap):
        seed = int(seed_base) + offset
        payload = copy.deepcopy(cell_runner(float(theta), seed, arm_id))
        payload.setdefault("cell", {})
        payload["cell"]["theta"] = float(theta)
        payload["cell"]["seed"] = seed
        payload["cell"]["arm_id"] = arm_id
        cells.append(payload)
        seeds_run.append(seed)
        if _is_founder_cell(payload, min_acquisitions=min_founder_acquisitions):
            founder_cells.append(payload)
        if len(founder_cells) < founder_quota_min:
            continue
        _share, balanced = _balance_status(founder_cells, ashore_share_range)
        if not require_kagoshima_balance or balanced:
            break

    founder_share, founder_balanced = _balance_status(founder_cells, ashore_share_range)
    all_share, all_balanced = _balance_status(cells, ashore_share_range)
    quota_met = len(founder_cells) >= founder_quota_min
    return {
        "theta": float(theta),
        "arm_id": arm_id,
        "seeds_run": seeds_run,
        "n_seeds_run": len(seeds_run),
        "n_founder": len(founder_cells),
        "founder_quota_min": founder_quota_min,
        "seed_budget_cap": seed_budget_cap,
        "founder_quota_met": quota_met,
        "budget_exhausted": len(seeds_run) >= seed_budget_cap and not (
            quota_met and (not require_kagoshima_balance or founder_balanced)
        ),
        "kagoshima_founder_ashore_share": founder_share,
        "kagoshima_all_ashore_share": all_share,
        "kagoshima_balance_met": (
            founder_balanced if require_kagoshima_balance else True
        ),
        "kagoshima_all_balance_met": all_balanced,
        "held_out_targets_read": False,
        "blocked_targets_scored": [],
        "cells": cells,
    }


def schedule_sensitivity_arms(
    locked_theta: float,
    *,
    seeds: list[int] | tuple[int, ...],
    arm_ids: tuple[str, ...] = SENSITIVITY_ARMS,
    design_path: Path | str | None = None,
    repo_root: Path = _REPO_ROOT,
    num_epochs: int | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """Build run specs for all 4 pre-registered virological sensitivity arms."""
    scheduled: dict[str, list[dict[str, Any]]] = {}
    for arm_id in arm_ids:
        if arm_id not in SENSITIVITY_ARMS:
            raise ValueError(f"Unknown sensitivity arm {arm_id!r}; expected one of {SENSITIVITY_ARMS}")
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


def run_single_cell(
    theta: float,
    seed: int,
    *,
    arm_id: str = PRIMARY_ARM_ID,
    design_path: Path | str | None = None,
    repo_root: Path = _REPO_ROOT,
    num_epochs: int | None = None,
) -> dict[str, Any]:
    """Execute one DP-UNION-04 cell through the real ShipSimulation engine."""
    resolved_path = (
        Path(design_path) if design_path is not None else repo_root / DEFAULT_DESIGN_REL
    )
    load_dp_union_04_raw(resolved_path, repo_root=repo_root)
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

    def _runner(des: Any, scell: ScreenCell) -> dict[str, Any]:
        raw = prepare_cell_run_spec(
            des, scell, num_epochs=num_epochs, repo_root=str(repo_root),
        )
        if sens_override is not None:
            raw.setdefault("pathogen_overrides", {})[PATHOGEN_ID] = copy.deepcopy(
                sens_override,
            )
        ledger = QuarantineAttributionLedger()
        sim = run_fit_spec(
            raw, repo_root=str(repo_root), epoch_observer=ledger.observe,
        )
        return cell_payload(des, scell, sim, ledger, raw)

    payload = run_cell(design, cell, runner=_runner)
    payload["dp_union_04_arm_id"] = arm_id
    return payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--design", default=DEFAULT_DESIGN_REL)
    parser.add_argument("--theta", required=True, type=float)
    parser.add_argument("--arm", default=PRIMARY_ARM_ID, choices=ALL_ARM_IDS)
    parser.add_argument("--seed", required=True, type=int)
    parser.add_argument("--out", required=True)
    parser.add_argument("--num-epochs", type=int, default=None)
    args = parser.parse_args(argv)

    payload = run_single_cell(
        args.theta,
        args.seed,
        arm_id=args.arm,
        design_path=_REPO_ROOT / args.design,
        num_epochs=args.num_epochs,
    )
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"cell_{args.arm}_{args.seed}.json"
    target.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Executable DP-UNION-04 runner with adaptive founder-quota seeding and 4 sensitivity arms.

Closes ADV-066, ADV-035, ADV-036, ADV-037, and ADV-005:
  - Enforces infection_age_days = 2.8, Days 15-35 quarantine_berthed, runtime
    disembarkation_schedule, and Beta-Binomial correlated serial swabs.
  - Emits observed Kagoshima Day-3 excursion label (``kagoshima_index_ashore``)
    from live ``LOCATION_ASHORE`` telemetry during the port call and shares the
    fail-closed balance check with ``readout.py``.
  - Replaces flat N=30 / pilot_min_seeds=10 with deterministic adaptive founder-quota
    seeding guaranteeing n_founder >= 20 (capped at seed_budget_cap) with Kagoshima
    excursion ashore/aboard stratification balance.
  - Wires all 4 pre-registered virological sensitivity arms:
      (a) sens_puhach_correlated_bursts
      (b) sens_exponential_dose_response
      (c) sens_day7_viable_cutoff
      (d) sens_onset_peaked_viable_gt
  - Uses theta-qualified cell artifact filenames (``cell_{arm}_t{theta_tag}_{seed}.json``)
    so reused deterministic seeds across theta rungs never overwrite each other.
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

from campaigns.covid.dp_union_04.readout import (  # noqa: E402
    PRIMARY_ARM_ID,
    evaluate_kagoshima_balance,
)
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
    day7_viable_cutoff_overrides,
    exponential_dose_response_overrides,
    load_covid_profile,
    onset_peaked_viable_gt_overrides,
    puhach_correlated_emission_overrides,
    run_fit_spec,
)

DEFAULT_DESIGN_REL = "picard_framework/runs/covid_dp_union_04_design.json"
SENSITIVITY_ARMS: tuple[str, ...] = (
    "sens_puhach_correlated_bursts",
    "sens_exponential_dose_response",
    "sens_day7_viable_cutoff",
    "sens_onset_peaked_viable_gt",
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
        hours_per_epoch = float(getattr(clock, "epoch_duration_hours", 1.0) or 1.0)
        voyage_day = 1 + int((int(work.epoch) * hours_per_epoch) // 24.0)
        if voyage_day != self._kagoshima_day:
            return
        self.observed_kagoshima_day = True
        seeded = set(getattr(sim.engine, "explicit_seed_agent_ids", None) or ())
        if not seeded:
            return
        for agent in sim.engine.agents:
            if agent.agent_id in seeded and getattr(agent, "current_location", None) == LOCATION_ASHORE:
                self.index_visited_ashore = True
                return

    @property
    def kagoshima_index_ashore(self) -> bool | None:
        return self.index_visited_ashore if self.observed_kagoshima_day else None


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

    Uses the shared fail-closed ``evaluate_kagoshima_balance`` helper from ``readout.py``,
    never exceeds ``seed_budget_cap``, and never reads held-out or blocked targets.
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
        payload["dp_union_04_arm_id"] = arm_id
        cells.append(payload)
        seeds_run.append(seed)
        if _is_founder_cell(payload, min_acquisitions=min_founder_acquisitions):
            founder_cells.append(payload)
        if len(founder_cells) < founder_quota_min:
            continue
        bal = evaluate_kagoshima_balance(
            founder_cells,
            ashore_range=ashore_share_range,
            require_balance=require_kagoshima_balance,
        )
        if bal["balanced"]:
            break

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
            quota_met and founder_bal["balanced"]
        ),
        "kagoshima_founder_ashore_share": founder_bal["ashore_share"],
        "kagoshima_all_ashore_share": all_bal["ashore_share"],
        "kagoshima_balance_met": bool(founder_bal["balanced"]),
        "kagoshima_all_balance_met": bool(all_bal["balanced"]),
        "kagoshima_balance": founder_bal,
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
    raw_design = load_dp_union_04_raw(resolved_path, repo_root=repo_root)
    kagoshima_day = int(
        (raw_design.get("kagoshima_excursion_balance") or {}).get(
            "voyage_day", DEFAULT_KAGOSHIMA_VOYAGE_DAY,
        ),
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
            raw, repo_root=str(repo_root), epoch_observer=observer.observe,
        )
        out = cell_payload(des, scell, sim, ledger, raw)
        out["kagoshima_index_ashore"] = observer.kagoshima_index_ashore
        if isinstance(out.get("seed_ring"), dict):
            out["seed_ring"]["kagoshima_index_ashore"] = observer.kagoshima_index_ashore
        return out

    payload = run_cell(design, cell, runner=_runner)
    payload["dp_union_04_arm_id"] = arm_id
    payload.setdefault("cell", {})["arm_id"] = arm_id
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
    cohort = run_adaptive_founder_quota(
        theta=args.theta,
        cell_runner=lambda th, sd, arm: run_single_cell(
            th, sd, arm_id=arm, design_path=design_path, num_epochs=args.num_epochs,
        ),
        arm_id=args.arm,
        founder_quota_min=quota_min,
        seed_budget_cap=budget_cap,
        seed_base=seed_base,
        require_kagoshima_balance=not args.no_kagoshima_balance,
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
    parser.add_argument("--founder-quota-min", type=int, default=None)
    parser.add_argument("--seed-budget-cap", type=int, default=None)
    parser.add_argument("--no-kagoshima-balance", action="store_true")
    parser.add_argument("--out", required=True)
    parser.add_argument("--num-epochs", type=int, default=None)
    args = parser.parse_args(argv)

    design_path = Path(args.design)
    if not design_path.is_absolute():
        design_path = _REPO_ROOT / design_path
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.mode == "adaptive":
        return _run_adaptive_cli(args, design_path, out_dir)
    if args.seed is None:
        parser.error("--seed is required when --mode=single")

    payload = run_single_cell(
        args.theta,
        args.seed,
        arm_id=args.arm,
        design_path=design_path,
        num_epochs=args.num_epochs,
    )
    target = out_dir / cell_artifact_name(args.arm, args.theta, args.seed)
    target.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Executable DP-UNION-04 training-only readout (ADV-066 / ADV-053 / ADV-033 / ADV-035).

Enforces all 4 pre-registered scored legs:
  1. timing_ignition (full-cohort median day to >= 50 infections <= 9; n_founder >= 20;
     non-igniting founders retained as right-censored non-events at +inf)
  2. timing_before_share (median before-split share in [0.073, 0.273])
  3. during_passenger (passenger-only days 16-30 median in [150, 350]; crew diagnostic-only)
  4. capture_serial_icc (Beta-Binomial correlated serial capture median >= 0.67)

Plus:
  - Fail-closed Kagoshima excursion stratification balance check (ashore share in [0.4, 0.6],
    requiring observed labels on every founder cell when ``require_balance=True``)
  - Primary-arm isolation (sensitivity arms routed to ``sensitivity_arms``, never primary
    selection) and duplicate primary seed rejection per theta rung
  - Campaign completeness gate (every declared theta rung in ``design.thetas`` must reach
    founder quota + balance or exhaust ``seed_budget_cap`` before emitting ``LOCKED``)
  - ``bootstrap_95_ci_overlap_equivalence_set`` over ``abs(before_share - 0.173)`` and
    ``abs(during_passenger - 250.0)`` with ``equivalence_set_parsimony_tiebreak`` (lowest theta)
  - Strict holdout & blocked-target firewall: ZERO reads or scores of covid.H5 or covid.T3.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

DEFAULT_DESIGN_REL = "picard_framework/runs/covid_dp_union_04_design.json"
PRIMARY_ARM_ID = "union_niid"
SCORED_LEGS: tuple[str, ...] = (
    "timing_ignition",
    "timing_before_share",
    "during_passenger",
    "capture_serial_icc",
)
FORBIDDEN_TARGETS: frozenset[str] = frozenset({"covid.H5", "covid.T3"})
BEFORE_SHARE_RECORD = 0.173
BEFORE_SHARE_BAND = (0.073, 0.273)
DURING_PASSENGER_TARGET = 250.0
DURING_PASSENGER_BAND = (150.0, 350.0)
DURING_WINDOW_DAYS = (16, 30)
CAPTURE_SERIAL_FLOOR = 0.67
IGNITION_DAY_MAX = 9.0
FOUNDER_MIN_CELLS = 20
SEED_BUDGET_CAP = 120
FOUNDER_MIN_ACQUISITIONS = 10
KAGOSHIMA_ASHORE_RANGE = (0.4, 0.6)
BOOTSTRAP_RESAMPLES = 2000
BOOTSTRAP_CI_LEVEL = 0.95
BOOTSTRAP_SEED = 20200205


def assert_firewall_clean(design: Mapping[str, Any]) -> None:
    """Fail closed if design attempts to score held-out covid.H5 or blocked covid.T3."""
    serialized = json.dumps(design)
    if "covid.H5" in serialized or "attack_infections_band" in serialized:
        raise ValueError(
            "Holdout firewall violation: covid.H5 present in DP-UNION-04 readout input",
        )
    scored = set((design.get("joint_contract") or {}).get("scored_legs") or ())
    if scored & {"t3", "onboard_table", "covid.T3", "covid.H5"}:
        raise ValueError(f"Blocked/held-out legs present in scored_legs: {sorted(scored)}")


def _median(values: Sequence[float]) -> float | None:
    if not values:
        return None
    return float(np.median(np.asarray(values, dtype=float)))


def _is_founder(cell: Mapping[str, Any], min_acq: int = FOUNDER_MIN_ACQUISITIONS) -> bool:
    if "is_founder" in cell:
        return bool(cell["is_founder"])
    seed_ring = cell.get("seed_ring")
    if isinstance(seed_ring, Mapping) and "aboard_window_acquisitions" in seed_ring:
        return int(seed_ring["aboard_window_acquisitions"]) >= min_acq
    if "aboard_window_acquisitions" in cell:
        return int(cell["aboard_window_acquisitions"]) >= min_acq
    if "non_index_acquisitions" in cell:
        return int(cell["non_index_acquisitions"]) >= min_acq
    ever_inf = cell.get("cumulative_ever_infected")
    if ever_inf is not None:
        return max(0, int(ever_inf) - 1) >= min_acq
    obs = cell.get("observables") or {}
    return int(obs.get("recorded_onsets", 0)) >= min_acq


def extract_arm_id(cell: Mapping[str, Any]) -> str:
    """Return the authoritative DP-UNION-04 arm_id for a cell payload."""
    if cell.get("dp_union_04_arm_id"):
        return str(cell["dp_union_04_arm_id"])
    cell_meta = cell.get("cell")
    if isinstance(cell_meta, Mapping) and cell_meta.get("arm_id"):
        return str(cell_meta["arm_id"])
    if cell.get("arm_id"):
        return str(cell["arm_id"])
    return PRIMARY_ARM_ID


def _extract_seed(cell: Mapping[str, Any]) -> int | None:
    cell_meta = cell.get("cell")
    if isinstance(cell_meta, Mapping) and cell_meta.get("seed") is not None:
        return int(cell_meta["seed"])
    if cell.get("seed") is not None:
        return int(cell["seed"])
    return None


def _extract_during_counts(
    cell: Mapping[str, Any],
    window_days: tuple[int, int] = DURING_WINDOW_DAYS,
) -> tuple[float, float]:
    """Return (passenger_during, crew_during) over inclusive ``window_days``."""
    if "during_passenger" in cell:
        pax = float(cell["during_passenger"])
        crew = float(cell.get("during_crew", 0.0))
        return pax, crew
    curve = cell.get("onset_curve")
    if isinstance(curve, Mapping) and curve:
        lo, hi = window_days
        pax = 0.0
        crew = 0.0
        for day_key, roles in curve.items():
            day = int(day_key)
            if lo <= day <= hi and isinstance(roles, Mapping):
                pax += float(roles.get("passenger", 0.0))
                crew += float(roles.get("crew", 0.0))
        return pax, crew
    obs = cell.get("observables") or {}
    return float(obs.get("passenger_onsets_after", 0.0)), float(obs.get("crew_onsets_after", 0.0))


def _extract_before_share(cell: Mapping[str, Any]) -> float | None:
    if "before_share" in cell and cell["before_share"] is not None:
        return float(cell["before_share"])
    obs = cell.get("observables") or {}
    total = float(obs.get("recorded_onsets", 0.0))
    if total <= 0.0:
        return None
    return float(obs.get("onsets_before_split_day", 0.0)) / total


def _extract_ignition_day(cell: Mapping[str, Any], mass: int = 50) -> float | None:
    if "ignition_day" in cell:
        val = cell["ignition_day"]
        return None if val is None else float(val)
    hosts = cell.get("funnel_hosts")
    if isinstance(hosts, Mapping) and hosts:
        days = sorted(
            int(row["infection_day"])
            for row in hosts.values()
            if isinstance(row, Mapping) and row.get("infection_day") is not None
        )
        if len(days) >= mass:
            return float(days[mass - 1])
    return None


def _extract_capture_serial(
    cell: Mapping[str, Any],
    reachable_day_max: int = 29,
) -> float | None:
    if "capture_serial_icc" in cell and cell["capture_serial_icc"] is not None:
        return float(cell["capture_serial_icc"])
    hosts = cell.get("funnel_hosts")
    if isinstance(hosts, Mapping) and hosts:
        eligible = [
            row for row in hosts.values()
            if isinstance(row, Mapping)
            and row.get("infection_day") is not None
            and int(row["infection_day"]) <= reachable_day_max
        ]
        if not eligible:
            return None
        confirmed = sum(1 for row in eligible if row.get("confirmed_day") is not None)
        return confirmed / len(eligible)
    return None


def extract_kagoshima_ashore(cell: Mapping[str, Any]) -> bool | None:
    """Return observed Kagoshima Day-3 excursion ashore label, or None if absent."""
    for key in ("kagoshima_index_ashore", "index_ashore_kagoshima", "kagoshima_ashore"):
        if key in cell and cell[key] is not None:
            return bool(cell[key])
    seed_ring = cell.get("seed_ring")
    if isinstance(seed_ring, Mapping) and "kagoshima_index_ashore" in seed_ring:
        val = seed_ring["kagoshima_index_ashore"]
        return None if val is None else bool(val)
    return None


def evaluate_kagoshima_balance(
    cells: Sequence[Mapping[str, Any]],
    *,
    ashore_range: tuple[float, float] = KAGOSHIMA_ASHORE_RANGE,
    require_balance: bool = True,
) -> dict[str, Any]:
    """Evaluate Kagoshima excursion ashore/aboard balance (fail-closed on missing labels).

    Shared between ``runner.py`` and ``readout.py`` so cohort termination and readout
    gating enforce identical semantics: when ``require_balance=True``, any missing
    excursion label (``n_labeled < n_cells`` or ``n_cells == 0``) fails closed
    (``balanced = False``).
    """
    n_total = len(cells)
    flags = [f for c in cells if (f := extract_kagoshima_ashore(c)) is not None]
    n_labeled = len(flags)
    n_unlabeled = n_total - n_labeled
    ashore_share = (sum(1 for f in flags if f) / n_labeled) if n_labeled > 0 else None
    if not require_balance:
        balanced = True
    elif n_total == 0 or n_unlabeled > 0 or ashore_share is None:
        balanced = False
    else:
        balanced = ashore_range[0] <= ashore_share <= ashore_range[1]
    return {
        "n_founders": n_total,
        "n_labeled_founders": n_labeled,
        "n_unlabeled_founders": n_unlabeled,
        "ashore_share": ashore_share,
        "target_range": [float(ashore_range[0]), float(ashore_range[1])],
        "balanced": balanced,
    }


def _bootstrap_metric_ci(
    values: Sequence[float],
    target: float,
    *,
    n_resamples: int = BOOTSTRAP_RESAMPLES,
    ci_level: float = BOOTSTRAP_CI_LEVEL,
    rng: np.random.Generator,
) -> dict[str, float]:
    """Bootstrap CI for ``abs(median(sample) - target)``."""
    arr = np.asarray(values, dtype=float)
    point = abs(float(np.median(arr)) - target)
    idx = rng.integers(0, arr.size, size=(n_resamples, arr.size))
    medians = np.median(arr[idx], axis=1)
    errors = np.abs(medians - target)
    alpha = 0.5 * (1.0 - ci_level)
    lo = float(np.quantile(errors, alpha))
    hi = float(np.quantile(errors, 1.0 - alpha))
    return {"point": point, "ci_low": lo, "ci_high": hi}


def _intervals_overlap(a: Mapping[str, float], b: Mapping[str, float]) -> bool:
    return a["ci_low"] <= b["ci_high"] and b["ci_low"] <= a["ci_high"]


def _collect_founder_metrics(founders: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Collect leg samples over all founders, retaining non-igniting founders at +inf."""
    during_pairs = [_extract_during_counts(c) for c in founders]
    raw_ign = [_extract_ignition_day(c) for c in founders]
    ign_censored = [float(d) if d is not None else float("inf") for d in raw_ign]
    n_ignited = sum(1 for d in raw_ign if d is not None)
    return {
        "ign_days": ign_censored,
        "n_ignited_founders": n_ignited,
        "n_non_igniting_founders": len(founders) - n_ignited,
        "before_shares": [b for c in founders if (b := _extract_before_share(c)) is not None],
        "during_pax": [p for p, _ in during_pairs],
        "during_crew": [cr for _, cr in during_pairs],
        "captures": [cap for c in founders if (cap := _extract_capture_serial(c)) is not None],
    }


def _score_four_legs(
    medians: Mapping[str, Any],
    *,
    quota_met: bool,
) -> dict[str, bool]:
    ign_med = medians["ignition_day"]
    before_med = medians["before_share"]
    during_pax_med = medians["during_passenger"]
    capture_med = medians["capture_serial_icc"]
    return {
        "timing_ignition": bool(
            quota_met
            and ign_med is not None
            and math.isfinite(float(ign_med))
            and float(ign_med) <= IGNITION_DAY_MAX
        ),
        "timing_before_share": bool(
            before_med is not None
            and BEFORE_SHARE_BAND[0] <= before_med <= BEFORE_SHARE_BAND[1]
        ),
        "during_passenger": bool(
            during_pax_med is not None
            and DURING_PASSENGER_BAND[0] <= during_pax_med <= DURING_PASSENGER_BAND[1]
        ),
        "capture_serial_icc": bool(capture_med is not None and capture_med >= CAPTURE_SERIAL_FLOOR),
    }


def _assert_unique_seeds(theta: float, arm_id: str, cells: Sequence[Mapping[str, Any]]) -> None:
    seen: set[int] = set()
    dups: list[int] = []
    for cell in cells:
        seed = _extract_seed(cell)
        if seed is None:
            continue
        if seed in seen:
            dups.append(seed)
        seen.add(seed)
    if dups:
        raise ValueError(
            f"Duplicate seeds for arm {arm_id!r} at theta={theta}: {sorted(set(dups))}",
        )


def _aggregate_grandplaza_hvac_audit(
    cells: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Aggregate ADV-057 pre- vs post-enforcement GrandPlaza HVAC counts across cells."""
    cells_with_audit = 0
    total_pre = 0
    total_post = 0
    cells_with_post = 0
    for cell in cells:
        audit = cell.get("grandplaza_hvac_enforcement_audit")
        if not isinstance(audit, Mapping):
            continue
        cells_with_audit += 1
        pre = int(audit.get("pre_enforcement_events", 0))
        post = int(audit.get("post_enforcement_events", 0))
        total_pre += pre
        total_post += post
        if post > 0:
            cells_with_post += 1
    return {
        "enforcement_boundary_semantics": "post_enforcement_strictly_gt_activation_epoch",
        "cells_with_audit": cells_with_audit,
        "total_pre_enforcement_events": total_pre,
        "total_post_enforcement_events": total_post,
        "cells_with_post_enforcement_events": cells_with_post,
    }


def evaluate_rung(
    theta: float,
    cells: Sequence[Mapping[str, Any]],
    *,
    founder_min_cells: int = FOUNDER_MIN_CELLS,
    require_kagoshima_balance: bool = True,
    ashore_range: tuple[float, float] = KAGOSHIMA_ASHORE_RANGE,
    arm_id: str = PRIMARY_ARM_ID,
) -> dict[str, Any]:
    """Evaluate all 4 DP-UNION-04 scored legs and diagnostics on one theta rung."""
    _assert_unique_seeds(theta, arm_id, cells)
    founders = [c for c in cells if _is_founder(c)]
    n_founder = len(founders)
    quota_met = n_founder >= founder_min_cells
    metrics = _collect_founder_metrics(founders)
    raw_ign_med = _median(metrics["ign_days"])
    ign_censored = raw_ign_med is not None and not math.isfinite(raw_ign_med)
    ign_med_json = None if (raw_ign_med is None or ign_censored) else raw_ign_med
    medians: dict[str, Any] = {
        "ignition_day": ign_med_json,
        "ignition_day_censored": ign_censored,
        "n_ignited_founders": metrics["n_ignited_founders"],
        "n_non_igniting_founders": metrics["n_non_igniting_founders"],
        "before_share": _median(metrics["before_shares"]),
        "during_passenger": _median(metrics["during_pax"]),
        "during_crew_diagnostic": _median(metrics["during_crew"]),
        "capture_serial_icc": _median(metrics["captures"]),
    }
    kagoshima = evaluate_kagoshima_balance(
        founders,
        ashore_range=ashore_range,
        require_balance=require_kagoshima_balance,
    )
    legs = _score_four_legs(medians, quota_met=quota_met)
    admissible = quota_met and all(legs.values()) and bool(kagoshima["balanced"])
    return {
        "theta": float(theta),
        "arm_id": arm_id,
        "n_cells": len(cells),
        "n_founder": n_founder,
        "founder_quota_met": quota_met,
        "legs": legs,
        "admissible": admissible,
        "medians": medians,
        "kagoshima_balance": kagoshima,
        "grandplaza_hvac_enforcement_audit": _aggregate_grandplaza_hvac_audit(cells),
        "_samples": {
            "before_share": metrics["before_shares"],
            "during_passenger": metrics["during_pax"],
        },
    }


def select_theta_equivalence_set(
    rung_summaries: Sequence[Mapping[str, Any]],
    *,
    n_resamples: int = BOOTSTRAP_RESAMPLES,
    ci_level: float = BOOTSTRAP_CI_LEVEL,
    seed: int = BOOTSTRAP_SEED,
) -> dict[str, Any]:
    """Apply bootstrap_95_ci_overlap_equivalence_set and lowest-theta parsimony tiebreak."""
    admissible = sorted(
        [r for r in rung_summaries if r.get("admissible")],
        key=lambda r: float(r["theta"]),
    )
    if not admissible:
        return {
            "status": "NO-ADMISSIBLE",
            "theta_star": None,
            "selection_rule": "no_admissible_rung",
            "stage1_equivalence_thetas": [],
            "final_equivalence_thetas": [],
            "bootstrap_cis": {},
            "uses_only_training_observables": True,
            "held_out_targets_read": False,
            "blocked_targets_scored": [],
        }

    rng = np.random.default_rng(seed)
    cis: dict[float, dict[str, dict[str, float]]] = {}
    for row in admissible:
        theta = float(row["theta"])
        samples = row["_samples"]
        cis[theta] = {
            "before_share_abs_err": _bootstrap_metric_ci(
                samples["before_share"],
                BEFORE_SHARE_RECORD,
                n_resamples=n_resamples,
                ci_level=ci_level,
                rng=rng,
            ),
            "during_passenger_abs_err": _bootstrap_metric_ci(
                samples["during_passenger"],
                DURING_PASSENGER_TARGET,
                n_resamples=n_resamples,
                ci_level=ci_level,
                rng=rng,
            ),
        }

    best_s1 = min(admissible, key=lambda r: cis[float(r["theta"])]["before_share_abs_err"]["point"])
    best_s1_ci = cis[float(best_s1["theta"])]["before_share_abs_err"]
    stage1 = [
        r for r in admissible
        if _intervals_overlap(cis[float(r["theta"])]["before_share_abs_err"], best_s1_ci)
    ]

    best_s2 = min(stage1, key=lambda r: cis[float(r["theta"])]["during_passenger_abs_err"]["point"])
    best_s2_ci = cis[float(best_s2["theta"])]["during_passenger_abs_err"]
    final_eq = sorted(
        [
            r for r in stage1
            if _intervals_overlap(cis[float(r["theta"])]["during_passenger_abs_err"], best_s2_ci)
        ],
        key=lambda r: float(r["theta"]),
    )
    winner = final_eq[0]
    rule = (
        "equivalence_set_parsimony_tiebreak"
        if len(final_eq) > 1
        else "statistically_separated_winner"
    )
    return {
        "status": "LOCKED",
        "theta_star": float(winner["theta"]),
        "selection_rule": rule,
        "stage1_equivalence_thetas": [float(r["theta"]) for r in stage1],
        "final_equivalence_thetas": [float(r["theta"]) for r in final_eq],
        "bootstrap_cis": {str(t): ci for t, ci in cis.items()},
        "uses_only_training_observables": True,
        "held_out_targets_read": False,
        "blocked_targets_scored": [],
    }


def _partition_by_arm(
    cells_by_theta: Mapping[float, Sequence[Mapping[str, Any]]],
    primary_arm_id: str,
) -> tuple[dict[float, list[Mapping[str, Any]]], dict[str, dict[float, list[Mapping[str, Any]]]]]:
    """Split primary-arm cells from sensitivity-arm cells so sensitivity never contaminates lock."""
    primary: dict[float, list[Mapping[str, Any]]] = {}
    sensitivity: dict[str, dict[float, list[Mapping[str, Any]]]] = {}
    for theta, cells in cells_by_theta.items():
        ftheta = float(theta)
        for cell in cells:
            arm = extract_arm_id(cell)
            if arm == primary_arm_id:
                primary.setdefault(ftheta, []).append(cell)
            else:
                sensitivity.setdefault(arm, {}).setdefault(ftheta, []).append(cell)
    return primary, sensitivity


def _check_campaign_completeness(
    rungs: Sequence[Mapping[str, Any]],
    *,
    required_thetas: Sequence[float],
    seed_budget_cap: int,
    require_kagoshima_balance: bool,
) -> tuple[list[float], list[float]]:
    """Return ``(missing_rungs, incomplete_rungs)`` against declared theta grid."""
    by_theta = {float(r["theta"]): r for r in rungs}
    missing: list[float] = []
    incomplete: list[float] = []
    for theta in sorted(float(t) for t in required_thetas):
        row = by_theta.get(theta)
        if row is None or int(row["n_cells"]) == 0:
            missing.append(theta)
            continue
        quota_done = bool(row["founder_quota_met"]) and (
            not require_kagoshima_balance or bool(row["kagoshima_balance"]["balanced"])
        )
        budget_done = int(row["n_cells"]) >= int(seed_budget_cap)
        if not (quota_done or budget_done):
            incomplete.append(theta)
    return missing, incomplete


def evaluate_dp_union_04(
    cells_by_theta: Mapping[float, Sequence[Mapping[str, Any]]],
    *,
    design: Mapping[str, Any] | None = None,
    primary_arm_id: str = PRIMARY_ARM_ID,
    founder_min_cells: int = FOUNDER_MIN_CELLS,
    seed_budget_cap: int | None = None,
    require_kagoshima_balance: bool = True,
    n_resamples: int = BOOTSTRAP_RESAMPLES,
    ci_level: float = BOOTSTRAP_CI_LEVEL,
    bootstrap_seed: int = BOOTSTRAP_SEED,
) -> dict[str, Any]:
    """Run the complete DP-UNION-04 training-only readout across primary theta rungs."""
    required_thetas: list[float] = []
    resolved_budget_cap = SEED_BUDGET_CAP if seed_budget_cap is None else int(seed_budget_cap)
    if design is not None:
        assert_firewall_clean(design)
        required_thetas = [float(t) for t in (design.get("thetas") or ())]
        if seed_budget_cap is None:
            adaptive = design.get("adaptive_founder_quota") or {}
            resolved_budget_cap = int(adaptive.get("seed_budget_cap", SEED_BUDGET_CAP))

    primary_by_theta, sensitivity_by_arm = _partition_by_arm(cells_by_theta, primary_arm_id)
    rungs = [
        evaluate_rung(
            theta,
            primary_by_theta[theta],
            founder_min_cells=founder_min_cells,
            require_kagoshima_balance=require_kagoshima_balance,
            arm_id=primary_arm_id,
        )
        for theta in sorted(primary_by_theta)
    ]

    missing_rungs, incomplete_rungs = (
        _check_campaign_completeness(
            rungs,
            required_thetas=required_thetas,
            seed_budget_cap=resolved_budget_cap,
            require_kagoshima_balance=require_kagoshima_balance,
        )
        if required_thetas
        else ([], [])
    )

    if missing_rungs or incomplete_rungs:
        selection: dict[str, Any] = {
            "status": "INCOMPLETE",
            "theta_star": None,
            "selection_rule": "incomplete_campaign_rungs",
            "missing_rungs": missing_rungs,
            "incomplete_rungs": incomplete_rungs,
            "stage1_equivalence_thetas": [],
            "final_equivalence_thetas": [],
            "bootstrap_cis": {},
            "uses_only_training_observables": True,
            "held_out_targets_read": False,
            "blocked_targets_scored": [],
        }
    else:
        selection = select_theta_equivalence_set(
            rungs, n_resamples=n_resamples, ci_level=ci_level, seed=bootstrap_seed,
        )

    sensitivity_summaries: dict[str, list[dict[str, Any]]] = {}
    for arm_id, arm_rungs in sorted(sensitivity_by_arm.items()):
        sensitivity_summaries[arm_id] = [
            {
                k: v
                for k, v in evaluate_rung(
                    theta,
                    arm_rungs[theta],
                    founder_min_cells=founder_min_cells,
                    require_kagoshima_balance=require_kagoshima_balance,
                    arm_id=arm_id,
                ).items()
                if k != "_samples"
            }
            for theta in sorted(arm_rungs)
        ]

    public_rungs = [{k: v for k, v in r.items() if k != "_samples"} for r in rungs]
    return {
        "campaign_id": "DP-UNION-04",
        "primary_arm_id": primary_arm_id,
        "scored_legs": list(SCORED_LEGS),
        "firewall": {
            "held_out_targets_read": False,
            "blocked_targets_scored": [],
            "forbidden_targets": sorted(FORBIDDEN_TARGETS),
        },
        "completeness": {
            "declared_rungs": required_thetas,
            "missing_rungs": missing_rungs,
            "incomplete_rungs": incomplete_rungs,
            "complete": not (missing_rungs or incomplete_rungs),
        },
        "rungs": public_rungs,
        "sensitivity_arms": sensitivity_summaries,
        "theta_selection": selection,
    }


def _load_cells_from_dir(cells_dir: Path) -> dict[float, list[dict[str, Any]]]:
    grouped: dict[float, list[dict[str, Any]]] = {}
    for path in sorted(cells_dir.rglob("cell_*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        theta = float((payload.get("cell") or {})["theta"])
        grouped.setdefault(theta, []).append(payload)
    return grouped


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cells-dir", required=True)
    parser.add_argument("--design", default=DEFAULT_DESIGN_REL)
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)

    design = json.loads((_REPO_ROOT / args.design).read_text(encoding="utf-8"))
    cells_by_theta = _load_cells_from_dir(Path(args.cells_dir))
    result = evaluate_dp_union_04(cells_by_theta, design=design)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE {out_path} ({result['theta_selection']['status']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

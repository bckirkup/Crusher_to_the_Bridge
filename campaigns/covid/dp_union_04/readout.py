#!/usr/bin/env python3
"""Executable DP-UNION-04 training-only readout (ADV-066 / ADV-053 / ADV-033 / ADV-035).

Enforces all 4 pre-registered scored legs:
  1. timing_ignition (median day to >= 50 infections <= 9; n_founder >= 20)
  2. timing_before_share (median before-split share in [0.073, 0.273])
  3. during_passenger (passenger-only days 16-30 median in [150, 350]; crew diagnostic-only)
  4. capture_serial_icc (Beta-Binomial correlated serial capture median >= 0.67)

Plus:
  - Kagoshima excursion stratification balance check (ashore share in [0.4, 0.6])
  - bootstrap_95_ci_overlap_equivalence_set over abs(before_share - 0.173) and
    abs(during_passenger - 250.0) with equivalence_set_parsimony_tiebreak (lowest theta)
  - Strict holdout & blocked-target firewall: ZERO reads or scores of covid.H5 or covid.T3.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

DEFAULT_DESIGN_REL = "picard_framework/runs/covid_dp_union_04_design.json"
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
FOUNDER_MIN_ACQUISITIONS = 10
KAGOSHIMA_ASHORE_RANGE = (0.4, 0.6)
BOOTSTRAP_RESAMPLES = 2000
BOOTSTRAP_CI_LEVEL = 0.95
BOOTSTRAP_SEED = 20200205


def assert_firewall_clean(design: Mapping[str, Any]) -> None:
    """Fail closed if design attempts to score held-out covid.H5 or blocked covid.T3."""
    serialized = json.dumps(design)
    if "covid.H5" in serialized or "attack_infections_band" in serialized:
        raise ValueError("Holdout firewall violation: covid.H5 present in DP-UNION-04 readout input")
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
    if "ignition_day" in cell and cell["ignition_day"] is not None:
        return float(cell["ignition_day"])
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


def _extract_kagoshima_ashore(cell: Mapping[str, Any]) -> bool | None:
    for key in ("kagoshima_index_ashore", "index_ashore_kagoshima", "kagoshima_ashore"):
        if key in cell and cell[key] is not None:
            return bool(cell[key])
    seed_ring = cell.get("seed_ring")
    if isinstance(seed_ring, Mapping) and "kagoshima_index_ashore" in seed_ring:
        val = seed_ring["kagoshima_index_ashore"]
        return None if val is None else bool(val)
    return None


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


def _collect_founder_metrics(founders: Sequence[Mapping[str, Any]]) -> dict[str, list[Any]]:
    during_pairs = [_extract_during_counts(c) for c in founders]
    return {
        "ign_days": [d for c in founders if (d := _extract_ignition_day(c)) is not None],
        "before_shares": [b for c in founders if (b := _extract_before_share(c)) is not None],
        "during_pax": [p for p, _ in during_pairs],
        "during_crew": [cr for _, cr in during_pairs],
        "captures": [cap for c in founders if (cap := _extract_capture_serial(c)) is not None],
        "ashore_flags": [f for c in founders if (f := _extract_kagoshima_ashore(c)) is not None],
    }


def _evaluate_kagoshima_balance(
    ashore_flags: Sequence[bool],
    *,
    require_balance: bool,
) -> dict[str, Any]:
    ashore_share = (
        sum(1 for f in ashore_flags if f) / len(ashore_flags)
        if ashore_flags
        else None
    )
    balanced = True
    if require_balance and ashore_share is not None:
        balanced = KAGOSHIMA_ASHORE_RANGE[0] <= ashore_share <= KAGOSHIMA_ASHORE_RANGE[1]
    return {
        "n_labeled_founders": len(ashore_flags),
        "ashore_share": ashore_share,
        "target_range": list(KAGOSHIMA_ASHORE_RANGE),
        "balanced": balanced,
    }


def _score_four_legs(
    medians: Mapping[str, float | None],
    *,
    quota_met: bool,
) -> dict[str, bool]:
    ign_med = medians["ignition_day"]
    before_med = medians["before_share"]
    during_pax_med = medians["during_passenger"]
    capture_med = medians["capture_serial_icc"]
    return {
        "timing_ignition": bool(quota_met and ign_med is not None and ign_med <= IGNITION_DAY_MAX),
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


def evaluate_rung(
    theta: float,
    cells: Sequence[Mapping[str, Any]],
    *,
    founder_min_cells: int = FOUNDER_MIN_CELLS,
    require_kagoshima_balance: bool = True,
) -> dict[str, Any]:
    """Evaluate all 4 DP-UNION-04 scored legs and diagnostics on one theta rung."""
    founders = [c for c in cells if _is_founder(c)]
    n_founder = len(founders)
    quota_met = n_founder >= founder_min_cells
    metrics = _collect_founder_metrics(founders)
    medians = {
        "ignition_day": _median(metrics["ign_days"]),
        "before_share": _median(metrics["before_shares"]),
        "during_passenger": _median(metrics["during_pax"]),
        "during_crew_diagnostic": _median(metrics["during_crew"]),
        "capture_serial_icc": _median(metrics["captures"]),
    }
    kagoshima = _evaluate_kagoshima_balance(
        metrics["ashore_flags"], require_balance=require_kagoshima_balance,
    )
    legs = _score_four_legs(medians, quota_met=quota_met)
    admissible = quota_met and all(legs.values()) and bool(kagoshima["balanced"])
    return {
        "theta": float(theta),
        "n_cells": len(cells),
        "n_founder": n_founder,
        "founder_quota_met": quota_met,
        "legs": legs,
        "admissible": admissible,
        "medians": medians,
        "kagoshima_balance": kagoshima,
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


def evaluate_dp_union_04(
    cells_by_theta: Mapping[float, Sequence[Mapping[str, Any]]],
    *,
    design: Mapping[str, Any] | None = None,
    founder_min_cells: int = FOUNDER_MIN_CELLS,
    require_kagoshima_balance: bool = True,
    n_resamples: int = BOOTSTRAP_RESAMPLES,
    ci_level: float = BOOTSTRAP_CI_LEVEL,
    bootstrap_seed: int = BOOTSTRAP_SEED,
) -> dict[str, Any]:
    """Run the complete DP-UNION-04 training-only readout across theta rungs."""
    if design is not None:
        assert_firewall_clean(design)
    rungs = [
        evaluate_rung(
            theta,
            cells_by_theta[theta],
            founder_min_cells=founder_min_cells,
            require_kagoshima_balance=require_kagoshima_balance,
        )
        for theta in sorted(cells_by_theta)
    ]
    selection = select_theta_equivalence_set(
        rungs, n_resamples=n_resamples, ci_level=ci_level, seed=bootstrap_seed,
    )
    public_rungs = [{k: v for k, v in r.items() if k != "_samples"} for r in rungs]
    return {
        "campaign_id": "DP-UNION-04",
        "scored_legs": list(SCORED_LEGS),
        "firewall": {
            "held_out_targets_read": False,
            "blocked_targets_scored": [],
            "forbidden_targets": sorted(FORBIDDEN_TARGETS),
        },
        "rungs": public_rungs,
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

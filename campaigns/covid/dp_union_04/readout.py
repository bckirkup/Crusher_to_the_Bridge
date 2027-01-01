#!/usr/bin/env python3
"""Executable DP-UNION-04 training-only readout (ADV-084 / ADV-086 / ADV-093 / ADV-066).

Enforces all 4 pre-registered scored legs plus Cycle 5 fail-closed invariants:
  1. timing_ignition (full-cohort median day to >= 50 infections <= 9; n_founder >= 20;
     non-igniting founders retained as right-censored non-events at +inf)
  2. timing_before_share (median before-split share in [0.073, 0.273])
  3. during_passenger (passenger-only days 16-30 median in [150, 350]; crew diagnostic-only)
  4. capture_serial_icc (BANS unweighted all-cell PASS per ADV-086: requires BOTH
     founder-class median capture_serial_icc >= 0.67 AND pooled ex-index founder
     capture_serial_icc >= 0.67; unweighted all-cell mean is diagnostic-only)

Plus:
  - Fail-closed crew exemption range check: realized_exempt_share in [0.20, 0.30]
    (ADV-084; ~210-315 active crew of 1,045, rejecting double-thinned 29-40 regimes)
  - Fail-closed Kagoshima excursion stratification balance check (ashore share in [0.4, 0.6])
  - Primary-arm isolation (sensitivity arms routed to ``sensitivity_arms``, never primary
    selection) and duplicate primary seed rejection per theta rung
  - Campaign completeness gate (every declared theta rung in ``design.thetas`` must reach
    founder quota + balance or exhaust ``seed_budget_cap`` before selection)
  - Full ``bootstrap_95_ci_overlap_equivalence_set`` over ``abs(before_share - 0.173)``
    and ``abs(during_passenger - 250.0)`` (ADV-086: lowest-theta tiebreak REMOVED; emits
    ``status="EQUIVALENCE_SET"`` with ``theta_star=None`` when ``len(final_eq) > 1``,
    and ``status="LOCKED"`` only when a single rung is statistically separated)
  - 0-3 day onset reporting-lag sensitivity (``compute_reporting_lag_sensitivity``)
  - T4 specimen-time asymptomatic/subclinical diagnostic summary and provenance audit
  - Strict holdout & blocked-target firewall: ZERO reads or scores of covid.H5 or covid.T3.
"""

from __future__ import annotations

import argparse
import functools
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

from picard_framework.analysis.generation_time import (  # noqa: E402
    aggregate_cohort_forward_generation_time,
    aggregate_realized_generation_time,
    aggregate_role_stratified_day31,
    is_founder_cell,
)
from simulation_utils.launch_gate.models import (  # noqa: E402
    CLOSED_NONESSENTIAL_ZONE_FUNCTIONS,
)
from simulation_utils.launch_gate.tier2_preflight import (  # noqa: E402
    compute_live_covid_constants,
)

_DAVIES_ADULT_AGE_BANDS: tuple[str, ...] = (
    "18-24",
    "18-34",
    "young_adult",
    "25-34",
    "35-44",
    "35-49",
    "adult",
    "45-54",
    "50-64",
    "middle_aged",
    "55+",
    "65-74",
    "senior",
    "75+",
)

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
DEFAULT_SPLIT_DAY = 17
REPORTING_LAG_DAYS: tuple[int, ...] = (0, 1, 2, 3)
CAPTURE_SERIAL_FLOOR = 0.67
CREW_EXEMPT_SHARE_RANGE = (0.20, 0.30)
T4_CURRENT_ASYMPTOMATIC_SHARE_RANGE = (0.44, 0.50)
T4_THROUGH_DAY = 31
SATURATED_PRE_DAY16_ATTACK_RATE = 0.25
FOUNDER_SATURATION_TAIL_PROB_CEILING = 0.20
REQUIRED_SUBCLINICAL_PREDICATE_MODE = "clinical_only"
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


def _mean(values: Sequence[float]) -> float | None:
    if not values:
        return None
    return float(np.mean(np.asarray(values, dtype=float)))


def _is_founder(cell: Mapping[str, Any], min_acq: int = FOUNDER_MIN_ACQUISITIONS) -> bool:
    return is_founder_cell(cell, min_acq=min_acq)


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


def extract_realized_exempt_share(cell: Mapping[str, Any]) -> float | None:
    """Extract surviving healthy working-crew share at quarantine activation (ADV-084)."""
    if "realized_exempt_share" in cell and cell["realized_exempt_share"] is not None:
        return float(cell["realized_exempt_share"])
    cw = cell.get("crew_window")
    if isinstance(cw, Mapping):
        act = cw.get("at_activation")
        if isinstance(act, Mapping) and act.get("realized_exempt_share") is not None:
            return float(act["realized_exempt_share"])
    return None


def _crew_berthing_witness(cell: Mapping[str, Any]) -> Mapping[str, Any]:
    witness = cell.get("crew_berthing_witness")
    if isinstance(witness, Mapping):
        return witness
    crew_window = cell.get("crew_window")
    if isinstance(crew_window, Mapping):
        witness = crew_window.get("crew_berthing")
        if isinstance(witness, Mapping):
            return witness
    return {}


def _berthing_assignment_active(witness: Mapping[str, Any]) -> bool:
    return bool(
        witness.get("mode") is not None or witness.get("applied_epoch") is not None
    )


def _berthing_count(
    cell: Mapping[str, Any],
    flat_key: str,
    witness_key: str,
) -> int | None:
    if cell.get(flat_key) is not None:
        return int(cell[flat_key])
    witness = _crew_berthing_witness(cell)
    if not _berthing_assignment_active(witness):
        return None
    if witness.get(witness_key) is not None:
        return int(witness[witness_key])
    return None


def extract_crew_total(cell: Mapping[str, Any]) -> int | None:
    """Extract total crew complement without assuming any particular hull."""
    if cell.get("crew_total") is not None:
        return int(cell["crew_total"])
    crew_window = cell.get("crew_window")
    if isinstance(crew_window, Mapping):
        activation = crew_window.get("at_activation")
        if isinstance(activation, Mapping) and activation.get("total_crew") is not None:
            return int(activation["total_crew"])
    working = _berthing_count(cell, "crew_berthing_working_count", "working_count")
    confined = _berthing_count(cell, "crew_berthing_confined_count", "confined_count")
    if working is not None and confined is not None and working + confined > 0:
        return working + confined
    return None


def extract_assigned_exempt_crew_count(cell: Mapping[str, Any]) -> int | None:
    """Extract the deterministic assigned departmental working-cohort count."""
    if cell.get("assigned_exempt_crew_count") is not None:
        return int(cell["assigned_exempt_crew_count"])
    return _berthing_count(cell, "crew_berthing_working_count", "working_count")


def extract_assigned_exempt_share(cell: Mapping[str, Any]) -> float | None:
    """Extract assigned working-cohort share, deriving it fleet-generically when needed."""
    if cell.get("assigned_exempt_share") is not None:
        return float(cell["assigned_exempt_share"])
    assigned = extract_assigned_exempt_crew_count(cell)
    crew_total = extract_crew_total(cell)
    if assigned is None or crew_total in (None, 0):
        return None
    return assigned / crew_total


def extract_crew_berthing_conserved(cell: Mapping[str, Any]) -> bool | None:
    """Extract or derive working+confined conservation for the berthing assignment."""
    if cell.get("crew_berthing_conserved") is not None:
        return bool(cell["crew_berthing_conserved"])
    working = _berthing_count(cell, "crew_berthing_working_count", "working_count")
    confined = _berthing_count(cell, "crew_berthing_confined_count", "confined_count")
    crew_total = extract_crew_total(cell)
    if working is None or confined is None or crew_total in (None, 0):
        return None
    return working + confined == crew_total


def extract_mixed_status_cabins(cell: Mapping[str, Any]) -> int | None:
    """Extract mixed working/confined cabin count from flattened or nested telemetry."""
    if cell.get("mixed_status_cabins") is not None:
        return int(cell["mixed_status_cabins"])
    witness = _crew_berthing_witness(cell)
    if not _berthing_assignment_active(witness):
        return None
    if witness.get("mixed_status_cabins") is not None:
        return int(witness["mixed_status_cabins"])
    return None


def extract_pre_day16_attack_rate(cell: Mapping[str, Any]) -> float | None:
    """Extract pre-Day-16 attack rate used only to identify saturated regimes."""
    if cell.get("pre_day16_attack_rate") is not None:
        return float(cell["pre_day16_attack_rate"])
    infections = cell.get("infections_before_quarantine")
    aboard_total = cell.get("aboard_total")
    if infections is not None and aboard_total not in (None, 0):
        return float(infections) / float(aboard_total)
    return None


def _audit_policy_assignment_cell(
    cell: Mapping[str, Any],
    share_range: tuple[float, float],
) -> dict[str, Any]:
    lo, hi = float(share_range[0]), float(share_range[1])
    missing = False
    share = extract_assigned_exempt_share(cell)
    if share is None:
        missing = True
    conserved = extract_crew_berthing_conserved(cell)
    if conserved is None:
        missing = True
    mixed = extract_mixed_status_cabins(cell)
    if mixed is None:
        missing = True
    return {
        "seed": _extract_seed(cell),
        "share": share,
        "missing": missing,
        "out_of_range": share is not None and not (lo <= share <= hi),
        "unconserved": conserved is False,
        "mixed": mixed,
        "has_mixed": mixed not in (None, 0),
    }


def evaluate_crew_policy_assignment(
    cells: Sequence[Mapping[str, Any]],
    *,
    share_range: tuple[float, float] = CREW_EXEMPT_SHARE_RANGE,
    require_present: bool = True,
) -> dict[str, Any]:
    """Fail-closed SOP-017-DEDDEPT assignment audit across every regime and arm.

    The policy gate is independent of infection-driven depletion: assigned share
    must remain in range, working+confined must conserve the crew complement,
    and no cabin may mix working and confined crew.
    """
    audits = [_audit_policy_assignment_cell(cell, share_range) for cell in cells]
    shares = [audit["share"] for audit in audits if audit["share"] is not None]
    missing_seeds = [audit["seed"] for audit in audits if audit["missing"]]
    out_of_range_seeds = [audit["seed"] for audit in audits if audit["out_of_range"]]
    unconserved_seeds = [audit["seed"] for audit in audits if audit["unconserved"]]
    mixed_status_seeds = [audit["seed"] for audit in audits if audit["has_mixed"]]
    mixed_status_total = sum(audit["mixed"] or 0 for audit in audits)
    violation_count = (
        len(out_of_range_seeds) + len(unconserved_seeds) + len(mixed_status_seeds)
    )
    missing_violation = bool(require_present and (missing_seeds or not cells))
    lo, hi = float(share_range[0]), float(share_range[1])
    return {
        "target_range": [lo, hi],
        "n_cells": len(cells),
        "n_reported": len(shares),
        "n_missing": len(missing_seeds),
        "n_in_range": len(shares) - len(out_of_range_seeds),
        "missing_seeds": missing_seeds,
        "min_share": min(shares) if shares else None,
        "median_share": _median(shares),
        "max_share": max(shares) if shares else None,
        "out_of_range_count": len(out_of_range_seeds),
        "out_of_range_seeds": out_of_range_seeds,
        "crew_berthing_unconserved_count": len(unconserved_seeds),
        "crew_berthing_unconserved_seeds": unconserved_seeds,
        "mixed_status_cabins_total": mixed_status_total,
        "mixed_status_cabin_cell_count": len(mixed_status_seeds),
        "mixed_status_cabin_seeds": mixed_status_seeds,
        "violation_count": violation_count,
        "ok": violation_count == 0 and not missing_violation,
    }


def _collect_realized_exempt_shares(
    cells: Sequence[Mapping[str, Any]],
    share_range: tuple[float, float],
) -> dict[str, Any]:
    lo, hi = float(share_range[0]), float(share_range[1])
    shares: list[float] = []
    missing_seeds: list[int | None] = []
    out_of_range_seeds: list[int | None] = []
    below_range_seeds: list[int | None] = []
    for cell in cells:
        seed = _extract_seed(cell)
        share = extract_realized_exempt_share(cell)
        if share is None:
            missing_seeds.append(seed)
            continue
        shares.append(share)
        if not (lo <= share <= hi):
            out_of_range_seeds.append(seed)
        if share < lo:
            below_range_seeds.append(seed)
    return {
        "shares": shares,
        "missing_seeds": missing_seeds,
        "out_of_range_seeds": out_of_range_seeds,
        "below_range_seeds": below_range_seeds,
    }


def evaluate_crew_activation_health(
    cells: Sequence[Mapping[str, Any]],
    *,
    share_range: tuple[float, float] = CREW_EXEMPT_SHARE_RANGE,
    require_present: bool = True,
    evaluated: bool = True,
    regime: str = "unsaturated",
) -> dict[str, Any]:
    """Evaluate surviving healthy working crew only when the rung is unsaturated."""
    collected = _collect_realized_exempt_shares(cells, share_range)
    shares = collected["shares"]
    missing_violation = bool(
        evaluated and require_present and (collected["missing_seeds"] or not cells)
    )
    out_of_range_count = len(collected["out_of_range_seeds"])
    ok = (not evaluated) or (out_of_range_count == 0 and not missing_violation)
    return {
        "target_range": [float(share_range[0]), float(share_range[1])],
        "regime": regime,
        "evaluated": bool(evaluated),
        "n_cells": len(cells),
        "n_reported": len(shares),
        "n_missing": len(collected["missing_seeds"]),
        "n_in_range": len(shares) - out_of_range_count,
        "missing_seeds": collected["missing_seeds"],
        "min_share": min(shares) if shares else None,
        "median_share": _median(shares),
        "max_share": max(shares) if shares else None,
        "out_of_range_count": out_of_range_count,
        "out_of_range_seeds": collected["out_of_range_seeds"],
        "below_range_count": len(collected["below_range_seeds"]),
        "below_range_seeds": collected["below_range_seeds"],
        "ok": bool(ok),
    }


def evaluate_founder_pre_day16_saturation(
    cells: Sequence[Mapping[str, Any]],
    *,
    ceiling: float = SATURATED_PRE_DAY16_ATTACK_RATE,
    tail_prob_ceiling: float = FOUNDER_SATURATION_TAIL_PROB_CEILING,
) -> dict[str, Any]:
    """Evaluate founder-conditional pre-Day-16 saturation (ADV-152).

    Replaces all-cell median dilution with founder-conditional gating:
      - ``founder_median < 0.25`` AND ``P(pre_day16_ar > 0.25 | founder) <= 0.20``.
    Falls back to all-cell median only when ``n_founder_with_rate == 0`` (e.g.
    extinct-only or non-founder unit fixtures).
    """
    all_rates: list[float] = []
    founder_rates: list[float] = []
    n_founder = 0
    for cell in cells:
        founder = _is_founder(cell)
        n_founder += int(founder)
        rate = extract_pre_day16_attack_rate(cell)
        if rate is None:
            continue
        all_rates.append(rate)
        if founder:
            founder_rates.append(rate)
    all_median = _median(all_rates)
    all_gt_count = sum(1 for r in all_rates if r > ceiling)
    founder_median = _median(founder_rates)
    founder_p75 = float(np.percentile(founder_rates, 75)) if founder_rates else None
    founder_p90 = float(np.percentile(founder_rates, 90)) if founder_rates else None
    founder_gt_count = sum(1 for r in founder_rates if r > ceiling)
    founder_gt_prob = (
        float(founder_gt_count / len(founder_rates)) if founder_rates else None
    )
    if founder_rates:
        median_lt_ceiling: bool | None = bool(founder_median is not None and founder_median < ceiling)
        tail_prob_le_ceiling: bool | None = bool(
            founder_gt_prob is not None and founder_gt_prob <= tail_prob_ceiling
        )
        saturated = not (median_lt_ceiling and tail_prob_le_ceiling)
        gate_basis = "founder_conditional"
    elif all_rates:
        median_lt_ceiling = bool(all_median is not None and all_median < ceiling)
        tail_prob_le_ceiling = True
        saturated = bool(all_median is not None and all_median >= ceiling)
        gate_basis = "all_cell_fallback_no_founders"
    else:
        median_lt_ceiling = None
        tail_prob_le_ceiling = None
        saturated = False
        gate_basis = "no_pre_day16_rates"
    return {
        "ceiling": float(ceiling),
        "tail_prob_ceiling": float(tail_prob_ceiling),
        "gate_basis": gate_basis,
        "gating_rule": (
            f"founder_median < {ceiling} and P(pre_day16_ar > {ceiling} | founder) <= {tail_prob_ceiling}"
        ),
        "n_cells": len(cells),
        "n_cells_with_rate": len(all_rates),
        "n_founder": n_founder,
        "n_founder_with_rate": len(founder_rates),
        "founder_median": founder_median,
        "founder_p75": founder_p75,
        "founder_p90": founder_p90,
        "founder_gt_025_count": founder_gt_count,
        "founder_gt_025_prob": founder_gt_prob,
        "founder_median_lt_025": median_lt_ceiling,
        "founder_tail_prob_le_020": tail_prob_le_ceiling,
        "all_cell_median_diagnostic": all_median,
        "all_cell_gt_025_count_diagnostic": all_gt_count,
        "saturated": bool(saturated),
        "pass": bool(median_lt_ceiling is True and tail_prob_le_ceiling is True),
    }


def _extract_subclinical_predicate_mode(cell: Mapping[str, Any]) -> str | None:
    witness = cell.get("regime1_witness")
    if isinstance(witness, Mapping):
        controls = witness.get("realized_arm_controls")
        if isinstance(controls, Mapping) and controls.get("subclinical_predicate_mode"):
            return str(controls["subclinical_predicate_mode"])
    arm_controls = cell.get("arm_controls")
    if isinstance(arm_controls, Mapping) and arm_controls.get("subclinical_predicate_mode"):
        return str(arm_controls["subclinical_predicate_mode"])
    obs = cell.get("observation_provenance")
    if isinstance(obs, Mapping) and obs.get("subclinical_predicate_mode"):
        return str(obs["subclinical_predicate_mode"])
    cp = cell.get("campaign_parameters")
    if isinstance(cp, Mapping) and cp.get("subclinical_predicate_mode"):
        return str(cp["subclinical_predicate_mode"])
    if cell.get("subclinical_predicate_mode"):
        return str(cell["subclinical_predicate_mode"])
    return None


def evaluate_role_stratified_t4_clinical_only(
    cells: Sequence[Mapping[str, Any]],
    *,
    share_range: tuple[float, float] = T4_CURRENT_ASYMPTOMATIC_SHARE_RANGE,
    through_day: int = T4_THROUGH_DAY,
) -> dict[str, Any]:
    """Enforce role-stratified clinical_only Day-31 T4 reporting (ADV-150 / ADV-135).

    Removes legacy pooled ``in_band: true`` flags, audits that no evaluated cell
    declares retired ``subclinical_predicate_mode == "legacy"``, and reports
    passenger vs. crew Day-31 operational T4 and positivity separately.
    """
    founders = [c for c in cells if _is_founder(c)]
    role_summary = aggregate_role_stratified_day31(founders, through_day=through_day)
    observed_modes = sorted({
        mode
        for c in cells
        if (mode := _extract_subclinical_predicate_mode(c)) is not None
    })
    legacy_count = sum(
        1 for c in cells if _extract_subclinical_predicate_mode(c) == "legacy"
    )
    clinical_only_enforced = legacy_count == 0
    role_subclinical_shares: dict[str, float | None] = {}
    for role in ("passenger", "crew"):
        r_block = role_summary.get(role) or {}
        asym = r_block.get("currently_asymptomatic_total") or 0
        subclin = r_block.get("subclinical_positives_total") or 0
        role_subclinical_shares[role] = (
            float(subclin / asym) if asym > 0 else None
        )
    return {
        "through_day": int(through_day),
        "reference_band_diagnostic_only": [float(share_range[0]), float(share_range[1])],
        "pooled_in_band_removed": True,
        "pooled_diagnostic_only": True,
        "required_subclinical_predicate_mode": REQUIRED_SUBCLINICAL_PREDICATE_MODE,
        "observed_subclinical_predicate_modes": observed_modes,
        "legacy_predicate_cell_count": legacy_count,
        "clinical_only_enforced": clinical_only_enforced,
        "role_stratified_day31": role_summary,
        "subclinical_share_of_t4_numerator_by_role": role_subclinical_shares,
    }


def evaluate_crew_exemption_window(
    cells: Sequence[Mapping[str, Any]],
    *,
    share_range: tuple[float, float] = CREW_EXEMPT_SHARE_RANGE,
    require_present: bool = False,
) -> dict[str, Any]:
    """Separate ADV-084 assignment accounting from activation-time depletion.

    ``assigned_exempt_share`` is the policy assignment gate in every regime.
    ``realized_exempt_share`` is the surviving healthy working cohort at
    quarantine activation and is gated only on unsaturated rungs. On saturated
    rungs, depletion is reported as ``saturated_depletion_diagnostic`` rather
    than conflated with a broken departmental assignment. When presence is
    required, missing regime evidence fails closed because neither regime can
    be established.
    """
    founder_sat = evaluate_founder_pre_day16_saturation(cells)
    attack_rates = [
        rate for cell in cells
        if (rate := extract_pre_day16_attack_rate(cell)) is not None
    ]
    attack_median = _median(attack_rates)
    n_missing_attack_rate = len(cells) - len(attack_rates)
    regime_evidence_missing = bool(n_missing_attack_rate or not cells)
    saturated = bool(
        attack_median is not None and attack_median >= SATURATED_PRE_DAY16_ATTACK_RATE
    )
    regime = "saturated" if saturated else "unsaturated"
    assignment = evaluate_crew_policy_assignment(
        cells,
        share_range=share_range,
        require_present=require_present,
    )
    activation = evaluate_crew_activation_health(
        cells,
        share_range=share_range,
        require_present=require_present,
        evaluated=not saturated,
        regime=regime,
    )
    diagnostic = {
        "active": saturated,
        "meaning": (
            "surviving healthy working crew at quarantine activation; "
            "depletion is not a departmental-assignment failure"
        ),
        "pre_day16_attack_rate_median": attack_median,
        "n_reported": activation["n_reported"],
        "min_share": activation["min_share"],
        "median_share": activation["median_share"],
        "max_share": activation["max_share"],
        "below_range_count": activation["below_range_count"],
        "below_range_seeds": activation["below_range_seeds"],
    }
    return {
        "target_range": [float(share_range[0]), float(share_range[1])],
        "n_cells": len(cells),
        "n_reported": activation["n_reported"],
        "n_missing": activation["n_missing"],
        "min_share": activation["min_share"],
        "median_share": activation["median_share"],
        "max_share": activation["max_share"],
        "out_of_range_count": activation["out_of_range_count"],
        "out_of_range_seeds": activation["out_of_range_seeds"],
        "regime": regime,
        "pre_day16_attack_rate_median": attack_median,
        "founder_pre_day16_attack_rate_median": founder_sat["founder_median"],
        "founder_pre_day16_gt_025_prob": founder_sat["founder_gt_025_prob"],
        "founder_pre_day16_saturation": founder_sat,
        "n_missing_pre_day16_attack_rate": n_missing_attack_rate,
        "regime_evidence_missing": regime_evidence_missing,
        "assignment_gate": assignment,
        "activation_gate": activation,
        "saturated_depletion_diagnostic": diagnostic,
        "ok": bool(
            assignment["ok"]
            and activation["ok"]
            and not (require_present and regime_evidence_missing)
        ),
    }


def assert_crew_exemption_share_in_range(
    cells: Sequence[Mapping[str, Any]],
    *,
    share_range: tuple[float, float] = CREW_EXEMPT_SHARE_RANGE,
    require_present: bool = True,
) -> dict[str, Any]:
    """Raise ValueError fail-closed when either ADV-084 crew gate fails."""
    summary = evaluate_crew_exemption_window(
        cells,
        share_range=share_range,
        require_present=require_present,
    )
    if not summary["ok"]:
        raise ValueError(
            "Crew exemption window failed ADV-084 range check "
            f"{summary['target_range']}: assignment_ok={summary['assignment_gate']['ok']}, "
            f"activation_ok={summary['activation_gate']['ok']}, "
            f"regime={summary['regime']}, realized_out_of_range="
            f"{summary['out_of_range_count']} (min={summary['min_share']}, "
            f"max={summary['max_share']})",
        )
    return summary


def _extract_during_counts(
    cell: Mapping[str, Any],
    window_days: tuple[int, int] = DURING_WINDOW_DAYS,
    *,
    lag_days: int = 0,
) -> tuple[float, float]:
    """Return (passenger_during, crew_during) over inclusive ``window_days``."""
    if lag_days == 0 and "during_passenger" in cell:
        pax = float(cell["during_passenger"])
        crew = float(cell.get("during_crew", 0.0))
        return pax, crew
    curve = cell.get("onset_curve")
    if isinstance(curve, Mapping) and curve:
        lo, hi = window_days
        pax = 0.0
        crew = 0.0
        for day_key, roles in curve.items():
            day = int(day_key) + int(lag_days)
            if lo <= day <= hi and isinstance(roles, Mapping):
                pax += float(roles.get("passenger", 0.0))
                crew += float(roles.get("crew", 0.0))
        return pax, crew
    if lag_days == 0:
        obs = cell.get("observables") or {}
        return float(obs.get("passenger_onsets_after", 0.0)), float(obs.get("crew_onsets_after", 0.0))
    return 0.0, 0.0


def _extract_before_share(
    cell: Mapping[str, Any],
    *,
    split_day: int = DEFAULT_SPLIT_DAY,
    lag_days: int = 0,
) -> float | None:
    if lag_days == 0 and "before_share" in cell and cell["before_share"] is not None:
        return float(cell["before_share"])
    curve = cell.get("onset_curve")
    if isinstance(curve, Mapping) and curve:
        total = 0.0
        before = 0.0
        for day_key, roles in curve.items():
            if not isinstance(roles, Mapping):
                continue
            day = int(day_key) + int(lag_days)
            day_mass = float(roles.get("passenger", 0.0)) + float(roles.get("crew", 0.0))
            total += day_mass
            if day < int(split_day):
                before += day_mass
        if total <= 0.0:
            return None
        return before / total
    if lag_days == 0:
        obs = cell.get("observables") or {}
        total = float(obs.get("recorded_onsets", 0.0))
        if total <= 0.0:
            return None
        return float(obs.get("onsets_before_split_day", 0.0)) / total
    return None


def compute_reporting_lag_sensitivity(
    cells: Sequence[Mapping[str, Any]],
    *,
    split_day: int = DEFAULT_SPLIT_DAY,
    window_days: tuple[int, int] = DURING_WINDOW_DAYS,
    lags: Sequence[int] = REPORTING_LAG_DAYS,
) -> dict[str, dict[str, Any]]:
    """Evaluate 0-3 day onset reporting-lag sensitivity across founder cells (ADV-086).

    Shifts each cell's ``onset_curve`` by ``+lag`` days (0, 1, 2, 3 d) and reports
    median ``before_share``, ``during_passenger``, ``during_crew_diagnostic``, and
    the resulting leg-band membership flags without altering primary lag-0 scoring.
    """
    founders = [c for c in cells if _is_founder(c)]
    curve_founders = [c for c in founders if isinstance(c.get("onset_curve"), Mapping) and c["onset_curve"]]
    out: dict[str, dict[str, Any]] = {}
    for raw_lag in lags:
        lag = int(raw_lag)
        before_vals: list[float] = []
        pax_vals: list[float] = []
        crew_vals: list[float] = []
        source_cells = curve_founders if lag > 0 else founders
        for cell in source_cells:
            b = _extract_before_share(cell, split_day=split_day, lag_days=lag)
            if b is not None:
                before_vals.append(b)
            pax, crew = _extract_during_counts(cell, window_days=window_days, lag_days=lag)
            pax_vals.append(pax)
            crew_vals.append(crew)
        b_med = _median(before_vals)
        p_med = _median(pax_vals)
        c_med = _median(crew_vals)
        out[f"lag_{lag}d"] = {
            "lag_days": lag,
            "n_cells_evaluated": len(source_cells),
            "before_share_median": b_med,
            "before_share_in_band": bool(
                b_med is not None and BEFORE_SHARE_BAND[0] <= b_med <= BEFORE_SHARE_BAND[1]
            ),
            "during_passenger_median": p_med,
            "during_passenger_in_band": bool(
                p_med is not None and DURING_PASSENGER_BAND[0] <= p_med <= DURING_PASSENGER_BAND[1]
            ),
            "during_crew_median": c_med,
        }
    return out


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


def _seeded_agent_ids(cell: Mapping[str, Any]) -> set[str]:
    seeded: set[str] = set()
    seed_ring = cell.get("seed_ring")
    if isinstance(seed_ring, Mapping):
        for host in seed_ring.get("seeded_hosts") or ():
            if isinstance(host, Mapping) and host.get("agent_id") is not None:
                seeded.add(str(host["agent_id"]))
    return seeded


def _extract_ex_index_capture_counts(
    cell: Mapping[str, Any],
    reachable_day_max: int = 29,
) -> tuple[int, int] | None:
    """Return (confirmed_ex_index, eligible_ex_index) counts for pooled ex-index capture."""
    if (
        "capture_ex_index_confirmed" in cell
        and "capture_ex_index_eligible" in cell
        and cell["capture_ex_index_confirmed"] is not None
        and cell["capture_ex_index_eligible"] is not None
    ):
        return int(cell["capture_ex_index_confirmed"]), int(cell["capture_ex_index_eligible"])
    hosts = cell.get("funnel_hosts")
    if isinstance(hosts, Mapping) and hosts:
        seeded_ids = _seeded_agent_ids(cell)
        eligible = [
            row
            for aid, row in hosts.items()
            if isinstance(row, Mapping)
            and str(aid) not in seeded_ids
            and not bool(row.get("is_seed", False))
            and row.get("infection_day") is not None
            and 0 <= int(row["infection_day"]) <= reachable_day_max
        ]
        confirmed = sum(1 for row in eligible if row.get("confirmed_day") is not None)
        return confirmed, len(eligible)
    return None


def _extract_capture_serial(
    cell: Mapping[str, Any],
    reachable_day_max: int = 29,
) -> float | None:
    if "capture_serial_icc" in cell and cell["capture_serial_icc"] is not None:
        return float(cell["capture_serial_icc"])
    counts = _extract_ex_index_capture_counts(cell, reachable_day_max=reachable_day_max)
    if counts is not None and counts[1] > 0:
        return counts[0] / counts[1]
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
    """Evaluate Kagoshima excursion ashore/aboard balance (fail-closed on missing labels)."""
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


def _collect_founder_metrics(
    founders: Sequence[Mapping[str, Any]],
    all_cells: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Collect leg samples over founders, plus pooled ex-index capture and diagnostics."""
    during_pairs = [_extract_during_counts(c) for c in founders]
    raw_ign = [_extract_ignition_day(c) for c in founders]
    ign_censored = [float(d) if d is not None else float("inf") for d in raw_ign]
    n_ignited = sum(1 for d in raw_ign if d is not None)
    founder_captures = [cap for c in founders if (cap := _extract_capture_serial(c)) is not None]
    all_cell_captures = [cap for c in all_cells if (cap := _extract_capture_serial(c)) is not None]

    # Pooled ex-index capture across founder cells (ADV-086):
    # denominator = sum of eligible ex-index infected hosts across founders;
    # prevents extinction-cell inflation from masking founder-class capture failure.
    pooled_confirmed = 0
    pooled_eligible = 0
    explicit_pooled_vals: list[float] = []
    for c in founders:
        counts = _extract_ex_index_capture_counts(c)
        if counts is not None:
            pooled_confirmed += counts[0]
            pooled_eligible += counts[1]
        elif c.get("pooled_capture_serial_icc") is not None:
            explicit_pooled_vals.append(float(c["pooled_capture_serial_icc"]))

    if pooled_eligible > 0:
        pooled_capture: float | None = pooled_confirmed / pooled_eligible
        pooled_source = "founder_ex_index_counts"
    elif explicit_pooled_vals:
        pooled_capture = _median(explicit_pooled_vals)
        pooled_source = "explicit_pooled_field"
    else:
        pooled_capture = _median(founder_captures)
        pooled_source = "founder_median_fallback_no_host_counts"

    return {
        "ign_days": ign_censored,
        "n_ignited_founders": n_ignited,
        "n_non_igniting_founders": len(founders) - n_ignited,
        "before_shares": [b for c in founders if (b := _extract_before_share(c)) is not None],
        "during_pax": [p for p, _ in during_pairs],
        "during_crew": [cr for _, cr in during_pairs],
        "captures": founder_captures,
        "pooled_capture_ex_index": pooled_capture,
        "pooled_capture_ex_index_confirmed": pooled_confirmed,
        "pooled_capture_ex_index_eligible": pooled_eligible,
        "pooled_capture_source": pooled_source,
        "unweighted_all_cell_capture_mean": _mean(all_cell_captures),
    }


def _score_four_legs(
    medians: Mapping[str, Any],
    *,
    quota_met: bool,
) -> dict[str, bool]:
    """Score the 4 legs; capture_serial_icc requires BOTH founder median AND pooled ex-index >= 0.67."""
    ign_med = medians["ignition_day"]
    before_med = medians["before_share"]
    during_pax_med = medians["during_passenger"]
    capture_founder_med = medians["capture_serial_icc"]
    capture_pooled = medians.get("capture_serial_icc_pooled_ex_index")
    capture_pass = bool(
        quota_met
        and capture_founder_med is not None
        and float(capture_founder_med) >= CAPTURE_SERIAL_FLOOR
        and capture_pooled is not None
        and float(capture_pooled) >= CAPTURE_SERIAL_FLOOR
    )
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
        "capture_serial_icc": capture_pass,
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


def _extract_t4_counts_from_specimen_log(
    cell: Mapping[str, Any],
    through_day: int,
) -> tuple[int, int] | None:
    log = cell.get("campaign_specimen_log")
    if not isinstance(log, Sequence) or isinstance(log, (str, bytes)):
        return None
    positive = 0
    symptomatic = 0
    for row in log:
        if not isinstance(row, Mapping) or not row.get("positive"):
            continue
        day = row.get("day")
        if day is not None and int(day) > int(through_day):
            continue
        positive += 1
        if bool(row.get("currently_symptomatic_at_specimen", False)):
            symptomatic += 1
    return positive - symptomatic, positive


def _symptomatic_count(value: Any) -> int | None:
    if isinstance(value, Mapping):
        value = value.get("symptomatic", value.get("count"))
    return None if value is None else int(value)


def _extract_t4_counts(
    cell: Mapping[str, Any],
    through_day: int = T4_THROUGH_DAY,
) -> tuple[int, int] | None:
    """Return ``(currently_asymptomatic_positive, positive)`` specimen counts."""
    log_counts = _extract_t4_counts_from_specimen_log(cell, through_day)
    if log_counts is not None:
        return log_counts
    covid_t4 = cell.get("covid_t4")
    if isinstance(covid_t4, Mapping):
        positive = covid_t4.get("positive_specimens")
        symptomatic = _symptomatic_count(covid_t4.get("currently_symptomatic"))
        if positive is not None and symptomatic is not None:
            positive_int = int(positive)
            return max(positive_int - symptomatic, 0), positive_int
    audit = cell.get("specimen_time_audit")
    if isinstance(audit, Mapping):
        positive = audit.get("positive_specimens_through_day31")
        symptomatic = _symptomatic_count(audit.get("currently_symptomatic_at_specimen"))
        if positive is not None and symptomatic is not None:
            positive_int = int(positive)
            return max(positive_int - symptomatic, 0), positive_int
    return None


def evaluate_t4_founder_class(
    cells: Sequence[Mapping[str, Any]],
    *,
    share_range: tuple[float, float] = T4_CURRENT_ASYMPTOMATIC_SHARE_RANGE,
    through_day: int = T4_THROUGH_DAY,
    primary: bool = True,
) -> dict[str, Any]:
    """Evaluate T4 on founder-class cells with specimen-weighted pooling.

    Both primary statistics must lie inside the unchanged target band. The
    unweighted all-cell moments are diagnostics only, so one- or three-positive
    fizzle cells cannot flip a rung verdict.
    """
    lo, hi = float(share_range[0]), float(share_range[1])
    founder_counts: list[tuple[int, int]] = []
    all_counts: list[tuple[int, int]] = []
    n_founder = 0
    for cell in cells:
        founder = _is_founder(cell)
        n_founder += int(founder)
        counts = _extract_t4_counts(cell, through_day=through_day)
        if counts is None:
            continue
        all_counts.append(counts)
        if founder:
            founder_counts.append(counts)
    founder_shares = [
        asymptomatic / positive
        for asymptomatic, positive in founder_counts
        if positive > 0
    ]
    all_shares = [
        asymptomatic / positive
        for asymptomatic, positive in all_counts
        if positive > 0
    ]
    founder_positive = sum(positive for _, positive in founder_counts)
    founder_asymptomatic = sum(asymptomatic for asymptomatic, _ in founder_counts)
    pooled = (
        founder_asymptomatic / founder_positive if founder_positive > 0 else None
    )
    median = _median(founder_shares)
    in_band = bool(
        median is not None
        and pooled is not None
        and lo <= median <= hi
        and lo <= pooled <= hi
    )
    evaluable = bool(primary and n_founder > 0 and founder_positive > 0)
    founders_only = [cell for cell in cells if _is_founder(cell)]
    return {
        "target_range": [lo, hi],
        "through_day": int(through_day),
        "primary": bool(primary),
        "evaluable": evaluable,
        "pooled_in_band_removed": True,
        "pooled_diagnostic_only": True,
        "founder_class_median": median,
        "founder_class_pooled_specimen_weighted": pooled,
        "n_founder": n_founder,
        "n_founder_with_positive_specimens": len(founder_shares),
        "positive_specimens": founder_positive,
        "positive_specimens_through_day31": founder_positive,
        "all_cell_mean_diagnostic": _mean(all_shares),
        "all_cell_median_diagnostic": _median(all_shares),
        "n_all_cells_with_positive_specimens": len(all_shares),
        "role_stratified_day31": aggregate_role_stratified_day31(
            founders_only, through_day=through_day,
        ),
        "gating_rule": (
            "founder_class_median_and_pooled_specimen_weighted_both_in_"
            f"[{lo},{hi}]"
        ),
        "pass": bool(evaluable and in_band),
    }


def _aggregate_t4_diagnostics(founders: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Summarize NIID specimen-time asymptomatic & subclinical shares across founders (ADV-086)."""
    ever_asymp_shares: list[float] = []
    curr_asymp_shares: list[float] = []
    subclinical_shares: list[float] = []
    for cell in founders:
        log = cell.get("campaign_specimen_log")
        if not isinstance(log, Sequence) or isinstance(log, (str, bytes)):
            continue
        positives = [row for row in log if isinstance(row, Mapping) and row.get("positive")]
        if not positives:
            continue
        n_pos = len(positives)
        ever_asymp = sum(
            1 for r in positives if not bool(r.get("ever_symptomatic_by_specimen", r.get("symptomatic_at_specimen", False)))
        )
        curr_asymp = sum(
            1 for r in positives if not bool(r.get("currently_symptomatic_at_specimen", False))
        )
        subclin = sum(1 for r in positives if bool(r.get("subclinical_at_specimen", False)))
        ever_asymp_shares.append(ever_asymp / n_pos)
        curr_asymp_shares.append(curr_asymp / n_pos)
        subclinical_shares.append(subclin / n_pos)
    return {
        "n_founders_with_specimen_log": len(ever_asymp_shares),
        "asymptomatic_ever_by_specimen_median": _median(ever_asymp_shares),
        "asymptomatic_currently_at_specimen_median": _median(curr_asymp_shares),
        "subclinical_at_specimen_median": _median(subclinical_shares),
    }


def _aggregate_provenance_audit(cells: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Audit observation/reach provenance and exposure_cap_status completeness (ADV-093)."""
    n_obs = sum(
        1 for c in cells
        if bool(c.get("has_observation_provenance")) or isinstance(c.get("observation_provenance"), Mapping)
    )
    n_reach = sum(
        1 for c in cells
        if bool(c.get("has_reach_provenance")) or isinstance(c.get("reach_provenance"), Mapping)
    )
    n_cap = sum(1 for c in cells if isinstance(c.get("exposure_cap_status"), Mapping) and bool(c["exposure_cap_status"]))
    n_total = len(cells)
    return {
        "n_cells": n_total,
        "n_with_observation_provenance": n_obs,
        "n_with_reach_provenance": n_reach,
        "n_with_exposure_cap_status": n_cap,
        "all_provenance_present": bool(n_total > 0 and n_obs == n_total and n_reach == n_total and n_cap == n_total),
    }



@functools.lru_cache(maxsize=8)
def _closed_nonessential_zone_ids(platform_id: str = "diamond_princess") -> frozenset[str]:
    """Return closed nonessential passenger/recreation zone IDs for a platform hull."""
    layout_path = _REPO_ROOT / "data" / "platforms" / platform_id / "spatial_layout.json"
    if not layout_path.is_file():
        return frozenset()
    data = json.loads(layout_path.read_text(encoding="utf-8"))
    zones = data.get("zones") or ()
    return frozenset(
        str(z["id"])
        for z in zones
        if isinstance(z, Mapping)
        and z.get("id")
        and str(z.get("zone_function") or z.get("function") or "").strip().lower() in CLOSED_NONESSENTIAL_ZONE_FUNCTIONS
    )


def _resolve_cell_platform_id(cell: Mapping[str, Any]) -> str:
    meta = cell.get("cell")
    if isinstance(meta, Mapping) and meta.get("platform_id"):
        return str(meta["platform_id"])
    if cell.get("platform_id"):
        return str(cell["platform_id"])
    return "diamond_princess"


def _extract_int_from_containers(
    containers: Sequence[Mapping[str, Any] | None],
    key: str,
) -> int | None:
    for container in containers:
        if isinstance(container, Mapping) and container.get(key) is not None:
            return int(container[key])
    return None


def _extract_float_from_containers(
    containers: Sequence[Mapping[str, Any] | None],
    key: str,
) -> float | None:
    for container in containers:
        if isinstance(container, Mapping) and container.get(key) is not None:
            return float(container[key])
    return None


def _extract_closed_deck_workers(cell: Mapping[str, Any]) -> int | None:
    """Resolve runtime closed-deck working crew count (ADV-060) without fabricating zeros."""
    cw = cell.get("crew_window")
    cw_map = cw if isinstance(cw, Mapping) else {}
    act = cw_map.get("at_activation")
    act_map = act if isinstance(act, Mapping) else {}
    end = cw_map.get("at_end")
    end_map = end if isinstance(end, Mapping) else {}
    berth = cell.get("crew_berthing_witness")
    berth_map = berth if isinstance(berth, Mapping) else {}

    explicit = _extract_int_from_containers(
        (cell, cw_map, act_map, berth_map),
        "closed_deck_workers",
    )
    if explicit is not None:
        return explicit

    posted = act_map.get("working_crew_by_posted_zone")
    if not isinstance(posted, Mapping):
        posted = end_map.get("working_crew_by_posted_zone")
    if not isinstance(posted, Mapping):
        return None
    closed_ids = _closed_nonessential_zone_ids(_resolve_cell_platform_id(cell))
    return sum(int(cnt) for zid, cnt in posted.items() if str(zid) in closed_ids)


def _extract_service_to_host_events(cell: Mapping[str, Any]) -> int | None:
    """Extract during-quarantine ``service_to_host`` transmission count (ADV-060)."""
    for route_key in (
        "during_quarantine_by_route",
        "during_window_by_route",
        "during_by_route",
    ):
        routes = cell.get(route_key)
        if isinstance(routes, Mapping) and routes.get("service_to_host") is not None:
            return int(routes["service_to_host"])
    raw = cell.get("service_to_host")
    if isinstance(raw, Mapping):
        for field in (
            "acquisitions",
            "during_quarantine_acquisitions",
            "events",
            "total_acquisitions",
        ):
            if raw.get(field) is not None:
                return int(raw[field])
        return None
    if raw is not None:
        return int(raw)
    return None


def _summarize_adv078_steward_galley(
    cells: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Summarize ADV-078 Hotel_Steward presence and galley cabin/emesis incursion counts."""
    stewards: list[int] = []
    galley_deliveries: list[int] = []
    galley_cleanups: list[int] = []
    service_deliveries: list[int] = []
    for cell in cells:
        cw = cell.get("crew_window")
        cw_map = cw if isinstance(cw, Mapping) else {}
        st = _extract_int_from_containers((cell, cw_map), "n_hotel_stewards")
        if st is not None:
            stewards.append(st)
        gd = _extract_int_from_containers((cell, cw_map), "galley_crew_cabin_deliveries")
        if gd is not None:
            galley_deliveries.append(gd)
        gc = _extract_int_from_containers((cell, cw_map), "galley_crew_emesis_cleanups")
        if gc is not None:
            galley_cleanups.append(gc)
        sth_raw = cell.get("service_to_host")
        sth_map = sth_raw if isinstance(sth_raw, Mapping) else {}
        sd = _extract_int_from_containers((cw_map, cell, sth_map), "service_deliveries")
        if sd is not None:
            service_deliveries.append(sd)
    has_full = bool(stewards and galley_deliveries and galley_cleanups)
    zero_incursion = (
        bool(min(stewards) > 0 and sum(galley_deliveries) == 0 and sum(galley_cleanups) == 0)
        if has_full
        else None
    )
    return {
        "n_cells": len(cells),
        "n_cells_with_steward_count": len(stewards),
        "n_hotel_stewards_min": min(stewards) if stewards else None,
        "n_hotel_stewards_median": _median([float(x) for x in stewards]),
        "n_hotel_stewards_max": max(stewards) if stewards else None,
        "n_cells_with_galley_deliveries": len(galley_deliveries),
        "galley_crew_cabin_deliveries_total": sum(galley_deliveries) if galley_deliveries else None,
        "galley_crew_cabin_deliveries_max": max(galley_deliveries) if galley_deliveries else None,
        "n_cells_with_galley_cleanups": len(galley_cleanups),
        "galley_crew_emesis_cleanups_total": sum(galley_cleanups) if galley_cleanups else None,
        "galley_crew_emesis_cleanups_max": max(galley_cleanups) if galley_cleanups else None,
        "service_deliveries_total": sum(service_deliveries) if service_deliveries else None,
        "zero_galley_incursion": zero_incursion,
    }


def _summarize_adv060_confinement_service(
    cells: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Summarize ADV-060 closed-deck crew confinement and service_to_host delivery telemetry."""
    closed_workers: list[int] = []
    svc_events: list[int] = []
    dose_delivered: list[float] = []
    dose_credited: list[float] = []
    directions: set[str] = set()
    modes: set[str] = set()
    for cell in cells:
        cdw = _extract_closed_deck_workers(cell)
        if cdw is not None:
            closed_workers.append(cdw)
        sth = _extract_service_to_host_events(cell)
        if sth is not None:
            svc_events.append(sth)
        cw = cell.get("crew_window")
        cw_map = cw if isinstance(cw, Mapping) else {}
        sth_raw = cell.get("service_to_host")
        sth_map = sth_raw if isinstance(sth_raw, Mapping) else {}
        delivered = _extract_float_from_containers(
            (cw_map, sth_map),
            "service_dose_to_host_delivered",
        )
        if delivered is not None:
            dose_delivered.append(delivered)
        credited = _extract_float_from_containers(
            (cw_map, sth_map),
            "service_dose_to_host_credited",
        )
        if credited is not None:
            dose_credited.append(credited)
        if cw_map.get("service_direction"):
            directions.add(str(cw_map["service_direction"]))
        if cw_map.get("service_responder_mode"):
            modes.add(str(cw_map["service_responder_mode"]))
    return {
        "n_cells": len(cells),
        "n_cells_with_closed_deck_audit": len(closed_workers),
        "closed_deck_workers_total": sum(closed_workers) if closed_workers else None,
        "closed_deck_workers_max": max(closed_workers) if closed_workers else None,
        "zero_closed_deck_workers": (sum(closed_workers) == 0) if closed_workers else None,
        "n_cells_with_service_to_host": len(svc_events),
        "service_to_host_total": sum(svc_events) if svc_events else None,
        "service_to_host_median": _median([float(x) for x in svc_events]),
        "service_to_host_max": max(svc_events) if svc_events else None,
        "service_dose_to_host_delivered_total": sum(dose_delivered) if dose_delivered else None,
        "service_dose_to_host_credited_total": sum(dose_credited) if dose_credited else None,
        "service_directions": sorted(directions),
        "service_responder_modes": sorted(modes),
    }


def _extract_transmission_tree(cell: Mapping[str, Any]) -> Sequence[Any] | None:
    for key in ("passive_transmission_tree", "transmission_tree"):
        val = cell.get(key)
        if isinstance(val, Sequence) and not isinstance(val, (str, bytes)):
            return val
    return None


def _summarize_adv036_network_roster(
    cells: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Summarize ADV-036 passive transmission_tree and embarked cabin_roster serialization."""
    tree_lengths: list[int] = []
    resolved_edges = 0
    total_edges = 0
    roster_sizes: list[int] = []
    roster_with_cabin = 0
    roster_total_agents = 0
    for cell in cells:
        tree = _extract_transmission_tree(cell)
        if tree is not None:
            tree_lengths.append(len(tree))
            total_edges += len(tree)
            resolved_edges += sum(
                1
                for edge in tree
                if isinstance(edge, Mapping) and edge.get("source_agent_id") is not None
            )
        roster = cell.get("cabin_roster")
        if isinstance(roster, Sequence) and not isinstance(roster, (str, bytes)):
            roster_sizes.append(len(roster))
            roster_total_agents += len(roster)
            roster_with_cabin += sum(
                1
                for rec in roster
                if isinstance(rec, Mapping) and rec.get("cabin_id") is not None
            )
    n_cells = len(cells)
    non_empty_rosters = sum(1 for sz in roster_sizes if sz > 0)
    return {
        "n_cells": n_cells,
        "n_cells_with_transmission_tree": len(tree_lengths),
        "transmission_tree_edges_total": total_edges if tree_lengths else None,
        "transmission_tree_edges_median": _median([float(x) for x in tree_lengths]),
        "transmission_tree_resolved_source_edges": resolved_edges if tree_lengths else None,
        "transmission_tree_resolved_source_share": (
            (resolved_edges / total_edges) if total_edges > 0 else None
        ),
        "n_cells_with_cabin_roster": len(roster_sizes),
        "n_cells_with_nonempty_cabin_roster": non_empty_rosters,
        "cabin_roster_size_min": min(roster_sizes) if roster_sizes else None,
        "cabin_roster_size_median": _median([float(x) for x in roster_sizes]),
        "cabin_roster_size_max": max(roster_sizes) if roster_sizes else None,
        "cabin_roster_with_cabin_id_share": (
            (roster_with_cabin / roster_total_agents) if roster_total_agents > 0 else None
        ),
        "complete": bool(
            n_cells > 0 and len(tree_lengths) == n_cells and non_empty_rosters == n_cells
        ),
    }


def aggregate_operational_network_telemetry(
    cells: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Aggregate ADV-078, ADV-060, and ADV-036 operational/network telemetry across cells."""
    adv078 = _summarize_adv078_steward_galley(cells)
    adv060 = _summarize_adv060_confinement_service(cells)
    adv036 = _summarize_adv036_network_roster(cells)
    return {
        "n_cells": len(cells),
        "n_hotel_stewards": adv078["n_hotel_stewards_median"],
        "galley_crew_cabin_deliveries": adv078["galley_crew_cabin_deliveries_total"],
        "galley_crew_emesis_cleanups": adv078["galley_crew_emesis_cleanups_total"],
        "closed_deck_workers": adv060["closed_deck_workers_total"],
        "service_to_host": adv060["service_to_host_total"],
        "transmission_tree_edges_total": adv036["transmission_tree_edges_total"],
        "cabin_roster_size_median": adv036["cabin_roster_size_median"],
        "adv078_steward_galley": adv078,
        "adv060_confinement_service": adv060,
        "adv036_network_roster": adv036,
    }


def _extract_attack_rate(cell: Mapping[str, Any]) -> float | None:
    if cell.get("attack_rate") is not None:
        return float(cell["attack_rate"])
    inf = cell.get("infections_total")
    aboard = cell.get("aboard_total")
    if inf is not None and aboard is not None and float(aboard) > 0:
        return float(inf) / float(aboard)
    return None


def _is_extinct_cell(cell: Mapping[str, Any]) -> bool:
    seed_ring = cell.get("seed_ring")
    if isinstance(seed_ring, Mapping) and seed_ring.get("aboard_window_acquisitions") is not None:
        return int(seed_ring["aboard_window_acquisitions"]) <= 0
    if cell.get("aboard_window_acquisitions") is not None:
        return int(cell["aboard_window_acquisitions"]) <= 0
    if cell.get("non_index_acquisitions") is not None:
        return int(cell["non_index_acquisitions"]) <= 0
    if cell.get("infections_total") is not None:
        return int(cell["infections_total"]) <= 0
    return False


def _summarize_effective_susceptibility(
    cells: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Aggregate realized hull E[s_i] and effective_theta metrics across cells (ADV-034)."""
    ship_vals: list[float] = []
    pax_vals: list[float] = []
    crew_vals: list[float] = []
    eff_theta_ship: list[float] = []
    for cell in cells:
        es = cell.get("effective_susceptibility")
        if not isinstance(es, Mapping):
            continue
        if es.get("mean_susceptibility_ship") is not None:
            ship_vals.append(float(es["mean_susceptibility_ship"]))
        if es.get("mean_susceptibility_pax") is not None:
            pax_vals.append(float(es["mean_susceptibility_pax"]))
        if es.get("mean_susceptibility_crew") is not None:
            crew_vals.append(float(es["mean_susceptibility_crew"]))
        if es.get("effective_theta_ship") is not None:
            eff_theta_ship.append(float(es["effective_theta_ship"]))
    return {
        "n_cells_with_effective_susceptibility": len(ship_vals),
        "mean_susceptibility_ship_median": _median(ship_vals),
        "mean_susceptibility_pax_median": _median(pax_vals),
        "mean_susceptibility_crew_median": _median(crew_vals),
        "effective_theta_ship_median": _median(eff_theta_ship),
    }


def summarize_epidemic_outcomes(
    cells: Sequence[Mapping[str, Any]],
    *,
    arm_id: str | None = None,
) -> dict[str, Any]:
    """Summarize full epidemic outcomes and ADV-099 Clause 1 status across cells (ADV-123)."""
    n_cells = len(cells)
    founders = [c for c in cells if _is_founder(c)]
    n_extinct = sum(1 for c in cells if _is_extinct_cell(c))
    non_extinct = bool(n_cells > 0 and n_extinct < n_cells)

    inf_vals = [float(c["infections_total"]) for c in cells if c.get("infections_total") is not None]
    aboard_vals = [float(c["aboard_total"]) for c in cells if c.get("aboard_total") is not None]
    ar_vals = [ar for c in cells if (ar := _extract_attack_rate(c)) is not None]
    pre_d16_vals = [pr for c in cells if (pr := extract_pre_day16_attack_rate(c)) is not None]
    before_inf_vals = [
        float(c["infections_before_quarantine"])
        for c in cells
        if c.get("infections_before_quarantine") is not None
    ]
    lab_vals = [float(c["lab_confirmed_total"]) for c in cells if c.get("lab_confirmed_total") is not None]
    all_captures = [cap for c in cells if (cap := _extract_capture_serial(c)) is not None]

    founder_metrics = _collect_founder_metrics(founders, cells)
    crew_window = evaluate_crew_exemption_window(cells, require_present=False)
    t4_eval = evaluate_t4_founder_class(
        cells,
        primary=crew_window["regime"] == "unsaturated",
    )
    pre_d16_med = _median(pre_d16_vals)
    founder_sat = evaluate_founder_pre_day16_saturation(cells)
    adv099_clause1 = {
        "arm_id": arm_id,
        "pre_day16_attack_rate_threshold": SATURATED_PRE_DAY16_ATTACK_RATE,
        "founder_tail_prob_ceiling": FOUNDER_SATURATION_TAIL_PROB_CEILING,
        "gate_basis": founder_sat["gate_basis"],
        "pre_day16_attack_rate_median": pre_d16_med,
        "founder_pre_day16_attack_rate_median": founder_sat["founder_median"],
        "founder_pre_day16_p75": founder_sat["founder_p75"],
        "founder_pre_day16_p90": founder_sat["founder_p90"],
        "founder_pre_day16_gt_025_prob": founder_sat["founder_gt_025_prob"],
        "pre_day16_ar_lt_25pct": founder_sat["founder_median_lt_025"],
        "founder_tail_prob_le_20pct": founder_sat["founder_tail_prob_le_020"],
        "non_extinct": non_extinct,
        "pass": bool(founder_sat["pass"] and non_extinct),
    }
    return {
        "arm_id": arm_id,
        "n_cells": n_cells,
        "n_founder": len(founders),
        "n_extinct": n_extinct,
        "non_extinct": non_extinct,
        "infections_total_median": _median(inf_vals),
        "infections_total_min": min(inf_vals) if inf_vals else None,
        "infections_total_max": max(inf_vals) if inf_vals else None,
        "infections_total_mean": _mean(inf_vals),
        "aboard_total_median": _median(aboard_vals),
        "attack_rate_median": _median(ar_vals),
        "attack_rate_min": min(ar_vals) if ar_vals else None,
        "attack_rate_max": max(ar_vals) if ar_vals else None,
        "attack_rate_mean": _mean(ar_vals),
        "pre_day16_attack_rate_median": pre_d16_med,
        "pre_day16_attack_rate_min": min(pre_d16_vals) if pre_d16_vals else None,
        "pre_day16_attack_rate_max": max(pre_d16_vals) if pre_d16_vals else None,
        "infections_before_quarantine_median": _median(before_inf_vals),
        "lab_confirmed_total_median": _median(lab_vals),
        "capture_serial_icc_median": _median(all_captures),
        "capture_serial_icc_founder_median": _median(founder_metrics["captures"]),
        "capture_serial_icc_pooled_ex_index": founder_metrics["pooled_capture_ex_index"],
        "t4_founder_class_median": t4_eval["founder_class_median"],
        "t4_founder_class_pooled_specimen_weighted": t4_eval[
            "founder_class_pooled_specimen_weighted"
        ],
        "t4_all_cell_mean_diagnostic": t4_eval["all_cell_mean_diagnostic"],
        "crew_day16_assigned_exempt_share_median": crew_window["assignment_gate"]["median_share"],
        "crew_day16_realized_exempt_share_median": crew_window["median_share"],
        "crew_exemption_regime": crew_window["regime"],
        "crew_exemption_ok": crew_window["ok"],
        "effective_susceptibility": _summarize_effective_susceptibility(cells),
        "founder_pre_day16_saturation": founder_sat,
        "adv099_clause1_check": adv099_clause1,
    }

def evaluate_rung(
    theta: float,
    cells: Sequence[Mapping[str, Any]],
    *,
    founder_min_cells: int = FOUNDER_MIN_CELLS,
    require_kagoshima_balance: bool = True,
    ashore_range: tuple[float, float] = KAGOSHIMA_ASHORE_RANGE,
    require_crew_exemption_window: bool = False,
    crew_exempt_share_range: tuple[float, float] = CREW_EXEMPT_SHARE_RANGE,
    arm_id: str = PRIMARY_ARM_ID,
    require_clinical_only_predicate: bool = True,
) -> dict[str, Any]:
    """Evaluate all 4 DP-UNION-04 scored legs and Cycle 5 fail-closed audits on one theta rung."""
    _assert_unique_seeds(theta, arm_id, cells)
    founders = [c for c in cells if _is_founder(c)]
    n_founder = len(founders)
    quota_met = n_founder >= founder_min_cells
    metrics = _collect_founder_metrics(founders, cells)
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
        "capture_serial_icc_pooled_ex_index": metrics["pooled_capture_ex_index"],
        "capture_serial_icc_pooled_source": metrics["pooled_capture_source"],
        "capture_unweighted_all_cell_diagnostic": metrics["unweighted_all_cell_capture_mean"],
    }
    kagoshima = evaluate_kagoshima_balance(
        founders,
        ashore_range=ashore_range,
        require_balance=require_kagoshima_balance,
    )
    crew_exemption = evaluate_crew_exemption_window(
        cells,
        share_range=crew_exempt_share_range,
        require_present=require_crew_exemption_window,
    )
    founder_saturation = evaluate_founder_pre_day16_saturation(cells)
    role_stratified_t4 = evaluate_role_stratified_t4_clinical_only(cells)
    t4_evaluation = evaluate_t4_founder_class(
        cells,
        primary=(
            crew_exemption["regime"] == "unsaturated"
            and not founder_saturation["saturated"]
        ),
    )
    t4_evaluation["pre_day16_attack_rate_median"] = crew_exemption[
        "pre_day16_attack_rate_median"
    ]
    t4_evaluation["founder_pre_day16_saturation"] = founder_saturation
    legs = _score_four_legs(medians, quota_met=quota_met)
    admissible = (
        quota_met
        and all(legs.values())
        and bool(kagoshima["balanced"])
        and bool(crew_exemption["ok"])
        and not bool(founder_saturation["saturated"])
        and (
            not require_clinical_only_predicate
            or bool(role_stratified_t4["clinical_only_enforced"])
        )
    )
    return {
        "theta": float(theta),
        "arm_id": arm_id,
        "n_cells": len(cells),
        "n_founder": n_founder,
        "founder_quota_met": quota_met,
        "legs": legs,
        "capture_gating_rule": "founder_median_and_pooled_ex_index_both_ge_0.67_unweighted_banned",
        "pooled_in_band_removed": True,
        "pooled_diagnostic_only": True,
        "admissible": admissible,
        "medians": medians,
        "kagoshima_balance": kagoshima,
        "crew_exemption_window": crew_exemption,
        "founder_pre_day16_saturation": founder_saturation,
        "reporting_lag_sensitivity": compute_reporting_lag_sensitivity(cells),
        "t4_evaluation": t4_evaluation,
        "role_stratified_t4_clinical_only": role_stratified_t4,
        "t4_diagnostics": _aggregate_t4_diagnostics(founders),
        "role_stratified_day31": role_stratified_t4["role_stratified_day31"],
        "realized_generation_time_d0_15": aggregate_realized_generation_time(founders),
        "cohort_forward_gt": aggregate_cohort_forward_generation_time(founders),
        "provenance_audit": _aggregate_provenance_audit(cells),
        "grandplaza_hvac_enforcement_audit": _aggregate_grandplaza_hvac_audit(cells),
        "epidemic_outcomes": summarize_epidemic_outcomes(cells, arm_id=arm_id),
        "operational_network_telemetry": aggregate_operational_network_telemetry(cells),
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
    """Emit the full bootstrap 95% CI equivalence set (ADV-086: lowest-theta tiebreak removed).

    Returns ``status="LOCKED"`` with scalar ``theta_star`` ONLY when a single rung
    is statistically separated. When ``len(final_equivalence_thetas) > 1``, returns
    ``status="EQUIVALENCE_SET"`` with ``theta_star=None`` and the complete
    statistically indistinguishable set ``final_equivalence_thetas``.
    """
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
    eq_thetas = [float(r["theta"]) for r in final_eq]
    if len(eq_thetas) == 1:
        status = "LOCKED"
        theta_star: float | None = eq_thetas[0]
        rule = "statistically_separated_winner"
    else:
        status = "EQUIVALENCE_SET"
        theta_star = None
        rule = "bootstrap_95_ci_equivalence_set"
    return {
        "status": status,
        "theta_star": theta_star,
        "selection_rule": rule,
        "stage1_equivalence_thetas": [float(r["theta"]) for r in stage1],
        "final_equivalence_thetas": eq_thetas,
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


def _resolve_planned_block_cells(
    design: Mapping[str, Any] | None,
    *,
    planned_block_cells: int | None,
    resolved_budget_cap: int,
) -> int:
    """Resolve one declared fixed paired-block cell count shared by runner and readout (ADV-086)."""
    if planned_block_cells is not None:
        return int(planned_block_cells)
    if design is not None:
        adaptive = design.get("adaptive_founder_quota") or {}
        if adaptive.get("planned_cells_per_rung") is not None:
            return int(adaptive["planned_cells_per_rung"])
        if adaptive.get("fixed_paired_block_pairs") is not None:
            return 2 * int(adaptive["fixed_paired_block_pairs"])
    return int(resolved_budget_cap)


def _resolve_crew_exemption_policy(
    design: Mapping[str, Any] | None,
    require_crew_exemption_window: bool | None,
) -> tuple[bool, tuple[float, float]]:
    """Resolve fail-closed crew exemption presence and target range from design (ADV-084)."""
    crew_cfg: Mapping[str, Any] = {}
    if design is not None:
        jc = design.get("joint_contract") or {}
        crew_cfg = jc.get("crew_exemption_window") or design.get("crew_exemption_window") or {}
    raw_range = crew_cfg.get("realized_exempt_share_range")
    if isinstance(raw_range, Sequence) and len(raw_range) == 2:
        share_range = (float(raw_range[0]), float(raw_range[1]))
    else:
        share_range = CREW_EXEMPT_SHARE_RANGE
    if require_crew_exemption_window is not None:
        return bool(require_crew_exemption_window), share_range
    if design is not None:
        return bool(crew_cfg.get("fail_closed", True)), share_range
    return False, share_range


def _check_campaign_completeness(
    rungs: Sequence[Mapping[str, Any]],
    *,
    required_thetas: Sequence[float],
    planned_block_cells: int,
    seed_budget_cap: int,
    require_kagoshima_balance: bool,
) -> tuple[list[float], list[float], list[float]]:
    """Return ``(missing_rungs, incomplete_rungs, failed_quota_or_balance_rungs)``.

    Distinguishes a finished fixed paired block (``n_cells >= planned_block_cells``)
    that fails founder quota or excursion balance from an incomplete rung with
    missing cells (``n_cells < planned_block_cells`` and unmet quota/balance).
    """
    by_theta = {float(r["theta"]): r for r in rungs}
    missing: list[float] = []
    incomplete: list[float] = []
    failed_quota_or_balance: list[float] = []
    finish_threshold = min(int(planned_block_cells), int(seed_budget_cap))
    for theta in sorted(float(t) for t in required_thetas):
        row = by_theta.get(theta)
        if row is None or int(row["n_cells"]) == 0:
            missing.append(theta)
            continue
        quota_done = bool(row["founder_quota_met"]) and (
            not require_kagoshima_balance or bool(row["kagoshima_balance"]["balanced"])
        )
        block_done = int(row["n_cells"]) >= finish_threshold
        if not (quota_done or block_done):
            incomplete.append(theta)
        elif block_done and not quota_done:
            failed_quota_or_balance.append(theta)
    return missing, incomplete, failed_quota_or_balance


def _is_adult_susceptibility_flat_unity(susc_map: Mapping[str, Any]) -> bool | None:
    adult_vals = [
        float(susc_map[band])
        for band in _DAVIES_ADULT_AGE_BANDS
        if band in susc_map and susc_map[band] is not None
    ]
    if not adult_vals:
        return None
    return all(abs(v - 1.0) <= 1e-9 for v in adult_vals)


def _extract_puhach_exponent(es: Mapping[str, Any]) -> float | None:
    eb = es.get("episodic_burst")
    if isinstance(eb, Mapping) and eb.get("puhach_viable_exponent") is not None:
        return float(eb["puhach_viable_exponent"])
    if es.get("puhach_viable_exponent") is not None:
        return float(es["puhach_viable_exponent"])
    return None


def _extract_within_host_corr(es: Mapping[str, Any]) -> float | None:
    if es.get("within_host_correlation") is not None:
        return float(es["within_host_correlation"])
    eb = es.get("episodic_burst")
    if isinstance(eb, Mapping) and eb.get("within_host_correlation") is not None:
        return float(eb["within_host_correlation"])
    return None


def _collect_sensitivity_param_audit(
    cells: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Collect Puhach/Davies/exponential parameter values across sensitivity cells (ADV-123)."""
    wh_corrs: set[float] = set()
    puhach_exps: set[float] = set()
    k_vals: set[float] = set()
    n50_vals: set[float] = set()
    susc_profiles: dict[str, dict[str, float]] = {}
    n_with_susc = 0
    for cell in cells:
        es = cell.get("emission_shape")
        if isinstance(es, Mapping):
            corr = _extract_within_host_corr(es)
            if corr is not None:
                wh_corrs.add(corr)
            exp = _extract_puhach_exponent(es)
            if exp is not None:
                puhach_exps.add(exp)
        dr = cell.get("dose_response_resolved") or cell.get("dose_response")
        if isinstance(dr, Mapping):
            if dr.get("k") is not None:
                k_vals.add(float(dr["k"]))
            if dr.get("n50_effective_copies") is not None:
                n50_vals.add(float(dr["n50_effective_copies"]))
            susc = dr.get("susceptibility_by_age_band")
            if isinstance(susc, Mapping) and susc:
                n_with_susc += 1
                canon = {str(k): float(v) for k, v in sorted(susc.items()) if v is not None}
                susc_profiles[json.dumps(canon, sort_keys=True)] = canon
    profile_list = [susc_profiles[k] for k in sorted(susc_profiles)]
    flat_flags = [
        flag
        for prof in profile_list
        if (flag := _is_adult_susceptibility_flat_unity(prof)) is not None
    ]
    return {
        "within_host_correlations": sorted(wh_corrs),
        "puhach_viable_exponents": sorted(puhach_exps),
        "k_values": sorted(k_vals),
        "n50_effective_copies_values": sorted(n50_vals),
        "n_with_susceptibility_by_age_band": n_with_susc,
        "susceptibility_by_age_band_profiles": profile_list,
        "adult_susceptibility_flat_unity": (all(flat_flags) if flat_flags else None),
    }


def audit_sensitivity_arm_evidence(
    cells: Sequence[Mapping[str, Any]],
    *,
    arm_id: str | None = None,
) -> dict[str, Any]:
    """Audit emission/dose serialization, Puhach/Davies params, and epidemic outcomes (ADV-066 / ADV-123)."""
    n_cells = len(cells)
    n_with_emission = 0
    n_with_dose = 0
    source_families: set[str] = set()
    dose_models: set[str] = set()
    match_modes: set[str] = set()
    for cell in cells:
        es = cell.get("emission_shape")
        if isinstance(es, Mapping) and (es.get("daily") or es.get("episodic_burst")):
            n_with_emission += 1
            if es.get("source_family"):
                source_families.add(str(es["source_family"]))
        dr = cell.get("dose_response_resolved") or cell.get("dose_response")
        if isinstance(dr, Mapping) and dr.get("model"):
            n_with_dose += 1
            dose_models.add(str(dr["model"]))
            if dr.get("match_mode"):
                match_modes.add(str(dr["match_mode"]))
    if n_cells > 0 and n_with_emission == n_cells and n_with_dose == n_cells:
        evidence_class = "artifact_level_emission_and_dose_serialization"
    elif n_cells > 0 and n_with_dose == n_cells:
        evidence_class = "artifact_level_dose_only"
    else:
        evidence_class = "incomplete_artifact_serialization"
    param_audit = _collect_sensitivity_param_audit(cells)
    outcomes = summarize_epidemic_outcomes(cells, arm_id=arm_id)
    return {
        "n_cells": n_cells,
        "n_with_emission_shape": n_with_emission,
        "n_with_dose_response_resolved": n_with_dose,
        "source_families": sorted(source_families),
        "dose_models": sorted(dose_models),
        "match_modes": sorted(match_modes),
        "evidence_class": evidence_class,
        **param_audit,
        "epidemic_outcomes": outcomes,
        "adv099_clause1_check": outcomes["adv099_clause1_check"],
        "operational_network_telemetry": aggregate_operational_network_telemetry(cells),
    }


def evaluate_dp_union_04(
    cells_by_theta: Mapping[float, Sequence[Mapping[str, Any]]],
    *,
    design: Mapping[str, Any] | None = None,
    primary_arm_id: str = PRIMARY_ARM_ID,
    founder_min_cells: int = FOUNDER_MIN_CELLS,
    seed_budget_cap: int | None = None,
    planned_block_cells: int | None = None,
    require_kagoshima_balance: bool = True,
    require_crew_exemption_window: bool | None = None,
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
    resolved_planned_cells = _resolve_planned_block_cells(
        design,
        planned_block_cells=planned_block_cells,
        resolved_budget_cap=resolved_budget_cap,
    )
    resolved_require_crew, resolved_crew_range = _resolve_crew_exemption_policy(
        design,
        require_crew_exemption_window,
    )

    primary_by_theta, sensitivity_by_arm = _partition_by_arm(cells_by_theta, primary_arm_id)
    rungs = [
        evaluate_rung(
            theta,
            primary_by_theta[theta],
            founder_min_cells=founder_min_cells,
            require_kagoshima_balance=require_kagoshima_balance,
            require_crew_exemption_window=resolved_require_crew,
            crew_exempt_share_range=resolved_crew_range,
            arm_id=primary_arm_id,
        )
        for theta in sorted(primary_by_theta)
    ]
    finish_threshold = min(resolved_planned_cells, resolved_budget_cap)
    for row in rungs:
        quota_done = bool(row["founder_quota_met"]) and (
            not require_kagoshima_balance or bool(row["kagoshima_balance"]["balanced"])
        )
        row["planned_cells_per_rung"] = resolved_planned_cells
        row["block_complete"] = (int(row["n_cells"]) >= finish_threshold) or quota_done

    missing_rungs, incomplete_rungs, failed_quota_or_balance_rungs = (
        _check_campaign_completeness(
            rungs,
            required_thetas=required_thetas,
            planned_block_cells=resolved_planned_cells,
            seed_budget_cap=resolved_budget_cap,
            require_kagoshima_balance=require_kagoshima_balance,
        )
        if required_thetas
        else ([], [], [])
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
                    require_crew_exemption_window=resolved_require_crew,
                    crew_exempt_share_range=resolved_crew_range,
                    arm_id=arm_id,
                ).items()
                if k != "_samples"
            }
            for theta in sorted(arm_rungs)
        ]

    public_rungs = [{k: v for k, v in r.items() if k != "_samples"} for r in rungs]
    all_evaluated_cells = [
        c for cells_in_rung in cells_by_theta.values() for c in cells_in_rung
    ]
    sensitivity_evidence_audit = {
        arm_id: audit_sensitivity_arm_evidence(
            [c for cells_in_rung in arm_rungs.values() for c in cells_in_rung],
            arm_id=arm_id,
        )
        for arm_id, arm_rungs in sorted(sensitivity_by_arm.items())
    }
    return {
        "campaign_id": "DP-UNION-04",
        "primary_arm_id": primary_arm_id,
        "scored_legs": list(SCORED_LEGS),
        "pooled_in_band_removed": True,
        "pooled_diagnostic_only": True,
        "founder_saturation_gate": {
            "ceiling": SATURATED_PRE_DAY16_ATTACK_RATE,
            "tail_prob_ceiling": FOUNDER_SATURATION_TAIL_PROB_CEILING,
            "rule": "founder_median < 0.25 and P(pre_day16_ar > 0.25 | founder) <= 0.20",
        },
        "constants_evidence": compute_live_covid_constants(),
        "operational_network_telemetry": aggregate_operational_network_telemetry(
            all_evaluated_cells
        ),
        "sensitivity_evidence_audit": sensitivity_evidence_audit,
        "firewall": {
            "held_out_targets_read": False,
            "blocked_targets_scored": [],
            "forbidden_targets": sorted(FORBIDDEN_TARGETS),
        },
        "completeness": {
            "declared_rungs": required_thetas,
            "planned_cells_per_rung": resolved_planned_cells,
            "missing_rungs": missing_rungs,
            "incomplete_rungs": incomplete_rungs,
            "failed_quota_or_balance_rungs": failed_quota_or_balance_rungs,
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

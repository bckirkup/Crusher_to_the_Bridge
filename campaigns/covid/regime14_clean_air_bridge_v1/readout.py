#!/usr/bin/env python3
"""Fail-closed 5-theta response-surface readout for Regime 1.4 COVID clean-air bridge.

Reports per-theta rung diagnostics across ``theta in {1944, 2130, 2320, 2550, 2768}``:
  - Role-stratified ``clinical_only`` Day-31 ``T4`` diagnostics (zero legacy
    pooled ``in_band: true`` flags, zero tautological ``onset_record_linkage``
    bounds) plus 100%-MECE 3-way ``T4`` numerator decomposition.
  - Founder-conditional pre-Day-16 saturation gating
    (``founder_median < 0.25`` and ``P(> 0.25 | founder) <= 0.20``, replacing
    all-cell median dilution).
  - Frozen Core feasibility checks (``before_share <= 0.273``,
    ``during_passenger >= 150``; plus full Core band diagnostics for
    ``before_share in [0.073, 0.273]``, ``during_passenger in [150, 350]``,
    ``capture_serial_icc >= 0.67``, and ``ignition_day <= 9.0``).
  - Realized backward (``d0_15``) and cohort-forward (``d0_5``, ``d6_10``,
    ``gen_1``) GT telemetry, plus CRN-paired adjacent and span ``theta`` slopes.

Strictly exploratory: performs ZERO ``theta`` selection, leaves frozen
``mizumoto_day31_t4`` unchanged, never modifies ``covid_dp_union_04_design.json``,
and accesses NO holdout (``covid.H5``, ``covid.T3``, ``GM-BLIND-VAL-02``).
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from campaigns.covid.dp_union_04.readout import (  # noqa: E402
    BEFORE_SHARE_BAND,
    CAPTURE_SERIAL_FLOOR,
    DURING_PASSENGER_BAND,
    FOUNDER_SATURATION_TAIL_PROB_CEILING,
    IGNITION_DAY_MAX,
    SATURATED_PRE_DAY16_ATTACK_RATE,
    evaluate_founder_pre_day16_saturation,
    evaluate_role_stratified_t4_clinical_only,
)
from campaigns.covid.dp_union_04.readout import (  # noqa: E402
    _extract_ignition_day as _extract_core_ignition_day,
)
from campaigns.covid.regime1_exploratory_v1.readout import (  # noqa: E402
    _cell_seed,
    _finite_scalar,
    _founder_metric_by_seed,
    _load_projected_cell,
    _safe_gt_aggregate,
    _safe_is_founder,
)
from campaigns.covid.regime13_clinical_only_bridge_v1.t4_3way_decomposition import (  # noqa: E402
    reduce_t4_3way,
    score_cell_t4_3way,
)
from campaigns.covid.regime14_clean_air_bridge_v1 import (  # noqa: E402
    BLOCK_SPECS,
    CAMPAIGN_ID,
    CAMPAIGN_NAME,
    CORE_FEASIBILITY_CONTRACT,
    LOCKED_SUBCLINICAL_PREDICATE_MODE,
    SATURATION_CANARY_AGGREGATION_CONTRACT,
    THETA_GRID,
    THETA_SLOPE_PAIRINGS,
)
from campaigns.covid.regime14_clean_air_bridge_v1.validate import (  # noqa: E402
    DEFAULT_REGIME14_CAMPAIGN_REL,
    DEFAULT_REGIME14_DESIGN_REL,
    iter_regime14_cell_artifact_paths,
    validate_directory,
)
from crusher_labs.onset_record_linkage import (  # noqa: E402
    OWNER_DECISION_TABLE_ELIGIBLE_VARIANTS,
)
from picard_framework.analysis.generation_time import (  # noqa: E402
    aggregate_cohort_forward_generation_time,
)

READOUT_SCHEMA = "crusher/covid-regime14-clean-air-bridge-readout/v1"
_SLOPE_ENDPOINTS = (
    "capture_serial_icc",
    "before_share",
    "during_passenger",
    "t4_founder_share",
    "passenger_day31_t4",
    "crew_day31_t4",
)


def _stats(values: Sequence[float]) -> dict[str, Any]:
    clean = [float(v) for v in values if math.isfinite(float(v))]
    if not clean:
        return {"n": 0, "mean": None, "median": None, "min": None, "max": None}
    return {
        "n": len(clean),
        "mean": sum(clean) / len(clean),
        "median": statistics.median(clean),
        "min": min(clean),
        "max": max(clean),
    }


def _extract_ignition_day(cell: Mapping[str, Any]) -> float | None:
    canonical = _extract_core_ignition_day(cell)
    if canonical is not None:
        return canonical
    observables = cell.get("observables")
    if isinstance(observables, Mapping):
        val = observables.get("ignition_day")
        if val is not None and not isinstance(val, bool):
            num = float(val)
            if math.isfinite(num):
                return num
    return None


def evaluate_core_feasibility(cells: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Evaluate frozen Core feasibility gates on founder cells.

    Primary Regime 1.4 feasibility checks:
      - ``before_share_median <= 0.273`` (frozen ``BEFORE_SHARE_BAND[1]``)
      - ``during_passenger_median >= 150.0`` (frozen ``DURING_PASSENGER_BAND[0]``)

    Also reports full frozen Core band diagnostics (``before_share in [0.073, 0.273]``,
    ``during_passenger in [150.0, 350.0]``, ``capture_serial_icc >= 0.67``,
    ``ignition_day <= 9.0``).
    """
    founders = [c for c in cells if _safe_is_founder(c)]
    before_vals = list(_founder_metric_by_seed(cells, "before_share").values())
    during_vals = list(_founder_metric_by_seed(cells, "during_passenger").values())
    capture_vals = list(_founder_metric_by_seed(cells, "capture_serial_icc").values())
    raw_ignition = [_extract_ignition_day(c) for c in founders]
    ignition_vals = [
        float(day) if day is not None else float("inf") for day in raw_ignition
    ]
    n_ignited = sum(1 for day in raw_ignition if day is not None)

    before_stats = _stats(before_vals)
    during_stats = _stats(during_vals)
    capture_stats = _stats(capture_vals)

    before_med = before_stats["median"]
    during_med = during_stats["median"]
    capture_med = capture_stats["median"]
    ignition_med_raw = statistics.median(ignition_vals) if ignition_vals else None
    ignition_censored = bool(
        ignition_med_raw is not None and not math.isfinite(float(ignition_med_raw)),
    )
    ignition_med = (
        None
        if ignition_med_raw is None or ignition_censored
        else float(ignition_med_raw)
    )

    before_le_ceiling = bool(
        before_med is not None and float(before_med) <= float(BEFORE_SHARE_BAND[1]),
    )
    before_in_band = bool(
        before_med is not None
        and float(BEFORE_SHARE_BAND[0]) <= float(before_med) <= float(BEFORE_SHARE_BAND[1]),
    )
    during_ge_floor = bool(
        during_med is not None and float(during_med) >= float(DURING_PASSENGER_BAND[0]),
    )
    during_in_band = bool(
        during_med is not None
        and float(DURING_PASSENGER_BAND[0]) <= float(during_med) <= float(DURING_PASSENGER_BAND[1]),
    )
    capture_ge_floor = bool(
        capture_med is not None and float(capture_med) >= float(CAPTURE_SERIAL_FLOOR),
    )
    ignition_le_max = bool(
        ignition_med is not None and float(ignition_med) <= float(IGNITION_DAY_MAX),
    )
    core_feasibility_pass = bool(before_le_ceiling and during_ge_floor)
    core_full_band_pass = bool(
        before_in_band and during_in_band and capture_ge_floor and ignition_le_max,
    )

    return {
        "n_founders": len(founders),
        "before_share_ceiling": float(BEFORE_SHARE_BAND[1]),
        "before_share_band": [float(BEFORE_SHARE_BAND[0]), float(BEFORE_SHARE_BAND[1])],
        "before_share_median": before_med,
        "before_share_le_0273": before_le_ceiling,
        "before_share_in_band": before_in_band,
        "during_passenger_floor": float(DURING_PASSENGER_BAND[0]),
        "during_passenger_band": [
            float(DURING_PASSENGER_BAND[0]),
            float(DURING_PASSENGER_BAND[1]),
        ],
        "during_passenger_median": during_med,
        "during_passenger_ge_150": during_ge_floor,
        "during_passenger_in_band": during_in_band,
        "capture_serial_floor": float(CAPTURE_SERIAL_FLOOR),
        "capture_serial_icc_median": capture_med,
        "capture_serial_ge_067": capture_ge_floor,
        "ignition_day_max": float(IGNITION_DAY_MAX),
        "ignition_day_median": ignition_med,
        "ignition_day_censored": ignition_censored,
        "n_ignited_founders": n_ignited,
        "n_non_igniting_founders": len(founders) - n_ignited,
        "ignition_day_le_9": ignition_le_max,
        "core_feasibility_pass": core_feasibility_pass,
        "core_full_band_pass": core_full_band_pass,
    }


def _extract_cohort_forward_highlights(fgt: Mapping[str, Any]) -> dict[str, Any]:
    by_cohort = fgt.get("by_source_cohort") if isinstance(fgt.get("by_source_cohort"), Mapping) else {}
    by_gen = (
        fgt.get("by_target_generation")
        if isinstance(fgt.get("by_target_generation"), Mapping)
        else {}
    )
    return {
        "d0_5": by_cohort.get("d0_5"),
        "d6_10": by_cohort.get("d6_10"),
        "gen_1": by_gen.get("gen_1"),
    }


def _load_one_projected_and_t4_3way(
    path: Path,
) -> tuple[dict[str, Any], dict[str, Any]]:
    t4_3way_holder: list[dict[str, Any]] = []

    def _before_projection(cell: dict[str, Any]) -> None:
        t4_3way_holder.append(score_cell_t4_3way(cell))
        cell.pop("onset_record_linkage", None)
        cell.pop("infection_truth", None)

    projected = _load_projected_cell(
        path,
        before_projection=_before_projection,
        derive_missing_summaries=True,
    )
    scored = t4_3way_holder[0] if t4_3way_holder else {}
    return projected, scored


def _load_projected_cells(
    input_dir: Path,
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, list[dict[str, Any]]]]:
    cells_by_block: dict[str, list[dict[str, Any]]] = {}
    t4_3way_by_block: dict[str, list[dict[str, Any]]] = {}
    for path in iter_regime14_cell_artifact_paths(input_dir):
        projected, scored_3way = _load_one_projected_and_t4_3way(path)
        if projected.get("malformed_or_unreadable_artifact") is True:
            continue
        meta = projected.get("cell") if isinstance(projected.get("cell"), Mapping) else {}
        block_id = str(projected.get("block_id") or meta.get("block_id") or "")
        if block_id not in BLOCK_SPECS:
            continue
        cells_by_block.setdefault(block_id, []).append(projected)
        t4_3way_by_block.setdefault(block_id, []).append(scored_3way)
    return cells_by_block, t4_3way_by_block


def _summarize_block(
    block_id: str,
    cells: Sequence[Mapping[str, Any]],
    scored_t4_3way: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    founders = [c for c in cells if _safe_is_founder(c)]
    founder_sat = evaluate_founder_pre_day16_saturation(
        cells,
        ceiling=SATURATED_PRE_DAY16_ATTACK_RATE,
        tail_prob_ceiling=FOUNDER_SATURATION_TAIL_PROB_CEILING,
    )
    core_feas = evaluate_core_feasibility(cells)
    role_t4 = evaluate_role_stratified_t4_clinical_only(cells)
    cohort_fgt = aggregate_cohort_forward_generation_time(founders)
    metrics = {
        endpoint: _stats(list(_founder_metric_by_seed(cells, endpoint).values()))
        for endpoint in _SLOPE_ENDPOINTS
    }
    t4_3way_summary = (
        reduce_t4_3way({block_id: list(scored_t4_3way)})["blocks"].get(block_id)
        if scored_t4_3way
        else None
    )
    founder_sat_pass = bool(founder_sat["pass"])
    core_feas_pass = bool(core_feas["core_feasibility_pass"])
    clinical_only_ok = bool(role_t4["clinical_only_enforced"])
    cycle10_gates_pass = bool(founder_sat_pass and core_feas_pass and clinical_only_ok)
    return {
        "block_id": block_id,
        "theta": float(BLOCK_SPECS[block_id]["theta"]),
        "cells_loaded": len(cells),
        "founders": len(founders),
        "founder_rate": (len(founders) / len(cells)) if cells else None,
        "founder_pre_day16_saturation": founder_sat,
        "core_feasibility": core_feas,
        "role_stratified_t4_clinical_only": role_t4,
        "t4_3way_decomposition": t4_3way_summary,
        "rung_gate_summary": {
            "founder_saturation_pass": founder_sat_pass,
            "before_share_le_0273": bool(core_feas["before_share_le_0273"]),
            "during_passenger_ge_150": bool(core_feas["during_passenger_ge_150"]),
            "core_feasibility_pass": core_feas_pass,
            "clinical_only_enforced": clinical_only_ok,
            "cycle10_gates_pass": cycle10_gates_pass,
        },
        "founder_metrics": metrics,
        "backward_adv138_gt_d0_15": _safe_gt_aggregate(founders),
        "cohort_forward_gt": cohort_fgt,
        "cohort_forward_gt_highlights": _extract_cohort_forward_highlights(cohort_fgt),
    }


def _slope_contrast(
    ref_cells: Sequence[Mapping[str, Any]],
    trt_cells: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    ref_founders = {_cell_seed(c) for c in ref_cells if _safe_is_founder(c)}
    trt_founders = {_cell_seed(c) for c in trt_cells if _safe_is_founder(c)}
    shared_founders = sorted(s for s in (ref_founders & trt_founders) if s is not None)
    endpoints_out: dict[str, Any] = {}
    for endpoint in _SLOPE_ENDPOINTS:
        ref_map = _founder_metric_by_seed(ref_cells, endpoint)
        trt_map = _founder_metric_by_seed(trt_cells, endpoint)
        deltas = [
            trt_map[s] - ref_map[s]
            for s in shared_founders
            if s in ref_map
            and s in trt_map
            and _finite_scalar(ref_map[s]) is not None
            and _finite_scalar(trt_map[s]) is not None
        ]
        endpoints_out[endpoint] = _stats(deltas)
    return {
        "shared_founder_seeds": len(shared_founders),
        "endpoints": endpoints_out,
    }


def reduce_regime14_directory(
    input_dir: Path,
    *,
    campaign_path: Path | str = DEFAULT_REGIME14_CAMPAIGN_REL,
    design_path: Path | str = DEFAULT_REGIME14_DESIGN_REL,
    validation_mode: str | None = None,
    allow_short_epochs: bool = False,
    require_pinned: bool | None = None,
) -> dict[str, Any]:
    """Validate and reduce Regime 1.4 COVID clean-air bridge artifacts."""
    validation = validate_directory(
        input_dir,
        campaign_path=campaign_path,
        design_path=design_path,
        mode=validation_mode,
        allow_short_epochs=allow_short_epochs,
        require_pinned=require_pinned,
    )
    if validation["valid"]:
        cells_by_block, t4_3way_by_block = _load_projected_cells(input_dir)
    else:
        cells_by_block, t4_3way_by_block = {}, {}
    block_summaries = {
        block_id: _summarize_block(
            block_id,
            cells,
            scored_t4_3way=t4_3way_by_block.get(block_id),
        )
        for block_id, cells in sorted(cells_by_block.items())
    }
    slopes: dict[str, Any] = {}
    for slope_id, pairing in THETA_SLOPE_PAIRINGS.items():
        ref_id = str(pairing["reference"])
        trt_id = str(pairing["treatment"])
        if ref_id in cells_by_block and trt_id in cells_by_block:
            slopes[slope_id] = {
                "reference_block": ref_id,
                "treatment_block": trt_id,
                "direction": pairing["direction"],
                **_slope_contrast(cells_by_block[ref_id], cells_by_block[trt_id]),
            }
    feasible_rungs = [
        {
            "block_id": block_id,
            "theta": summary["theta"],
        }
        for block_id, summary in sorted(
            block_summaries.items(),
            key=lambda item: float(item[1]["theta"]),
        )
        if summary["rung_gate_summary"]["cycle10_gates_pass"]
    ]
    return {
        "schema": READOUT_SCHEMA,
        "campaign_id": CAMPAIGN_ID,
        "campaign_name": CAMPAIGN_NAME,
        "locked_subclinical_predicate_mode": LOCKED_SUBCLINICAL_PREDICATE_MODE,
        "theta_grid": list(THETA_GRID),
        "saturation_gate_contract": SATURATION_CANARY_AGGREGATION_CONTRACT,
        "core_feasibility_contract": CORE_FEASIBILITY_CONTRACT,
        "validation": validation,
        "blocks": block_summaries,
        "feasible_rungs_diagnostic": feasible_rungs,
        "paired_theta_slopes": slopes,
        "pooled_in_band_removed": True,
        "pooled_diagnostic_only": True,
        "tautological_onset_record_linkage_bounds_excluded": True,
        "recorded_onset_crosswalk_retired_for_owner_decisions": True,
        "owner_decision_table_crosswalk_variants": list(OWNER_DECISION_TABLE_ELIGIBLE_VARIANTS),
        "t4_governance_note": (
            "Operational mizumoto_day31_t4 remains frozen and unchanged. "
            "Per Cycle 10 ADV-150, legacy pooled in_band flags and tautological "
            "onset_record_linkage crosswalk bounds are excluded. Diagnostics are "
            "reported strictly via role-stratified clinical_only Day-31 T4 and "
            "100%-MECE 3-way T4 numerator decomposition."
        ),
        "firewall": {
            "theta_selection_performed": False,
            "mizumoto_day31_t4_contract_unchanged": True,
            "gm_blind_val_02_sealed": True,
            "held_out_targets_excluded": True,
        },
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", "--cells-dir", dest="input_dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--campaign", default=DEFAULT_REGIME14_CAMPAIGN_REL)
    parser.add_argument("--design", default=DEFAULT_REGIME14_DESIGN_REL)
    parser.add_argument(
        "--mode",
        choices=("operational", "scientific_canary", "full_production", "smoke"),
        default=None,
    )
    parser.add_argument("--allow-short-epochs", action="store_true")
    parser.add_argument("--no-require-pinned", action="store_true")
    parser.add_argument("--smoke-sample", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    require_pinned = False if (args.no_require_pinned or args.smoke_sample) else None
    report = reduce_regime14_directory(
        args.input_dir,
        campaign_path=args.campaign,
        design_path=args.design,
        validation_mode="smoke" if args.smoke_sample else args.mode,
        allow_short_epochs=args.allow_short_epochs or args.smoke_sample,
        require_pinned=require_pinned,
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE {args.out}")
    return 0 if report["validation"]["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

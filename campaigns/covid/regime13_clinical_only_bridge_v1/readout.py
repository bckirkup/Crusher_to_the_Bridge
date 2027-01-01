#!/usr/bin/env python3
"""Fail-closed 3-theta response-surface readout for Regime 1.3 COVID clinical_only bridge.

Reports per-theta founder yields, capture, before_share, during_passenger,
backward ADV-138 GT, cohort-forward GT, role-stratified Day-31 T4, and additive
diagnostic ``recorded_onset_t4_crosswalk_day31`` (strict / inclusive / eventual),
plus CRN-paired slope deltas across ``{1944, 2320, 2768}``.

Strictly exploratory: performs ZERO theta selection, leaves frozen
``mizumoto_day31_t4`` unchanged, and accesses NO holdout (``covid.H5``,
``covid.T3``, ``GM-BLIND-VAL-02``).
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

from campaigns.covid.iteration12_paired_exploratory_v1.onset_linkage_crosswalk import (  # noqa: E402
    reduce_scored_onset_crosswalk,
    score_cell_onset_linkage,
)
from campaigns.covid.regime1_exploratory_v1.readout import (  # noqa: E402
    _cell_seed,
    _finite_scalar,
    _founder_metric_by_seed,
    _load_projected_cell,
    _safe_gt_aggregate,
    _safe_is_founder,
    _safe_role_aggregate,
)
from campaigns.covid.regime1_exploratory_v1.validate import (  # noqa: E402
    SATURATION_PRE_DAY16_AR_CEILING,
    _pre_day16_attack_rate,
)
from campaigns.covid.regime13_clinical_only_bridge_v1 import (  # noqa: E402
    BLOCK_SPECS,
    CAMPAIGN_ID,
    CAMPAIGN_NAME,
    LOCKED_SUBCLINICAL_PREDICATE_MODE,
    THETA_GRID,
    THETA_SLOPE_PAIRINGS,
)
from campaigns.covid.dp_union_04.readout import (  # noqa: E402
    FOUNDER_SATURATION_TAIL_PROB_CEILING,
)
from campaigns.covid.regime13_clinical_only_bridge_v1.validate import (  # noqa: E402
    DEFAULT_REGIME13_CAMPAIGN_REL,
    DEFAULT_REGIME13_DESIGN_REL,
    iter_regime13_cell_artifact_paths,
    validate_directory,
)
from crusher_labs.onset_record_linkage import (  # noqa: E402
    OWNER_DECISION_TABLE_ELIGIBLE_VARIANTS,
)
from picard_framework.analysis.generation_time import (  # noqa: E402
    aggregate_cohort_forward_generation_time,
)

READOUT_SCHEMA = "crusher/covid-regime13-clinical-only-bridge-readout/v1"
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


def _load_one_projected_and_scored(
    path: Path,
    *,
    through_day: int = 31,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    scored_holder: list[dict[str, Any]] = []

    def _before_projection(cell: dict[str, Any]) -> None:
        if isinstance(cell.get("onset_record_linkage"), Mapping):
            scored_holder.append(score_cell_onset_linkage(cell, through_day=through_day))
        cell.pop("onset_record_linkage", None)
        cell.pop("infection_truth", None)

    projected = _load_projected_cell(
        path,
        before_projection=_before_projection,
        derive_missing_summaries=True,
    )
    return projected, (scored_holder[0] if scored_holder else None)


def _load_projected_cells_and_crosswalk(
    input_dir: Path,
    *,
    through_day: int = 31,
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, list[dict[str, Any]]]]:
    cells_by_block: dict[str, list[dict[str, Any]]] = {}
    scored_by_block: dict[str, list[dict[str, Any]]] = {}
    for path in iter_regime13_cell_artifact_paths(input_dir):
        projected, scored = _load_one_projected_and_scored(path, through_day=through_day)
        meta = projected.get("cell") if isinstance(projected.get("cell"), Mapping) else {}
        block_id = str(projected.get("block_id") or meta.get("block_id") or "")
        if block_id not in BLOCK_SPECS:
            continue
        cells_by_block.setdefault(block_id, []).append(projected)
        if scored is not None:
            scored_by_block.setdefault(block_id, []).append(scored)
    return cells_by_block, scored_by_block


def _percentile(values: Sequence[float], q: float) -> float | None:
    clean = sorted(float(v) for v in values if math.isfinite(float(v)))
    if not clean:
        return None
    idx = (len(clean) - 1) * (q / 100.0)
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return clean[lo]
    return clean[lo] + (idx - lo) * (clean[hi] - clean[lo])


def _summarize_block(block_id: str, cells: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    founders = [c for c in cells if _safe_is_founder(c)]
    sat_rates = [r for c in cells if (r := _pre_day16_attack_rate(c)) is not None]
    founder_sat_rates = [r for c in founders if (r := _pre_day16_attack_rate(c)) is not None]
    founder_gt_025 = sum(1 for r in founder_sat_rates if r > SATURATION_PRE_DAY16_AR_CEILING)
    founder_gt_025_prob = (
        float(founder_gt_025 / len(founder_sat_rates)) if founder_sat_rates else None
    )
    founder_sat_median = statistics.median(founder_sat_rates) if founder_sat_rates else None
    founder_sat_pass = (
        bool(
            founder_sat_median is not None
            and founder_sat_median < SATURATION_PRE_DAY16_AR_CEILING
            and founder_gt_025_prob is not None
            and founder_gt_025_prob <= FOUNDER_SATURATION_TAIL_PROB_CEILING
        )
        if founder_sat_rates
        else None
    )
    metrics = {
        endpoint: _stats(list(_founder_metric_by_seed(cells, endpoint).values()))
        for endpoint in _SLOPE_ENDPOINTS
    }
    return {
        "block_id": block_id,
        "theta": float(BLOCK_SPECS[block_id]["theta"]),
        "cells_loaded": len(cells),
        "founders": len(founders),
        "founder_rate": (len(founders) / len(cells)) if cells else None,
        "saturation_pre_day16": {
            **_stats(sat_rates),
            "upper_tail_gt_025_count": sum(
                1 for r in sat_rates if r > SATURATION_PRE_DAY16_AR_CEILING
            ),
            "ceiling": SATURATION_PRE_DAY16_AR_CEILING,
            "founder_n": len(founder_sat_rates),
            "founder_median": founder_sat_median,
            "founder_p75": _percentile(founder_sat_rates, 75.0),
            "founder_p90": _percentile(founder_sat_rates, 90.0),
            "founder_gt_025_count": founder_gt_025,
            "founder_gt_025_prob": founder_gt_025_prob,
            "founder_tail_prob_ceiling": FOUNDER_SATURATION_TAIL_PROB_CEILING,
            "founder_saturation_pass": founder_sat_pass,
        },
        "founder_metrics": metrics,
        "role_stratified_day31": _safe_role_aggregate(founders),
        "backward_adv138_gt_d0_15": _safe_gt_aggregate(founders),
        "cohort_forward_gt": aggregate_cohort_forward_generation_time(founders),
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
            if s in ref_map and s in trt_map
            and _finite_scalar(ref_map[s]) is not None
            and _finite_scalar(trt_map[s]) is not None
        ]
        endpoints_out[endpoint] = _stats(deltas)
    return {
        "shared_founder_seeds": len(shared_founders),
        "endpoints": endpoints_out,
    }


def reduce_regime13_directory(
    input_dir: Path,
    *,
    campaign_path: Path | str = DEFAULT_REGIME13_CAMPAIGN_REL,
    design_path: Path | str = DEFAULT_REGIME13_DESIGN_REL,
    validation_mode: str | None = None,
    allow_short_epochs: bool = False,
    require_pinned: bool | None = None,
) -> dict[str, Any]:
    """Validate and reduce Regime 1.3 COVID bridge artifacts."""
    validation = validate_directory(
        input_dir,
        campaign_path=campaign_path,
        design_path=design_path,
        mode=validation_mode,
        allow_short_epochs=allow_short_epochs,
        require_pinned=require_pinned,
    )
    cells_by_block, scored_crosswalk = _load_projected_cells_and_crosswalk(
        input_dir, through_day=31,
    )
    block_summaries = {
        block_id: _summarize_block(block_id, cells)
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
    crosswalk = (
        reduce_scored_onset_crosswalk(
            scored_crosswalk,
            campaign_id=CAMPAIGN_ID,
            pairings=THETA_SLOPE_PAIRINGS,
            through_day=31,
        )
        if scored_crosswalk
        else None
    )
    return {
        "schema": READOUT_SCHEMA,
        "campaign_id": CAMPAIGN_ID,
        "campaign_name": CAMPAIGN_NAME,
        "locked_subclinical_predicate_mode": LOCKED_SUBCLINICAL_PREDICATE_MODE,
        "theta_grid": list(THETA_GRID),
        "validation": validation,
        "blocks": block_summaries,
        "paired_theta_slopes": slopes,
        "pooled_in_band_removed": True,
        "pooled_diagnostic_only": True,
        "recorded_onset_crosswalk_retired_for_owner_decisions": True,
        "owner_decision_table_crosswalk_variants": list(OWNER_DECISION_TABLE_ELIGIBLE_VARIANTS),
        "diagnostic_onset_linkage_crosswalk": crosswalk,
        "t4_governance_note": (
            "Operational mizumoto_day31_t4 remains frozen and unchanged. "
            "Per ADV-150, legacy recorded-onset crosswalk variants (strict == 1.0000 "
            "tautology; inclusive == eventual report_probability rescaling) are retired "
            "from Owner Regime 2 decision tables. Use role-stratified clinical_only T4 "
            "and 3-way T4 numerator decomposition for Irreducible Model-Limits adjudication."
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
    parser.add_argument("--campaign", default=DEFAULT_REGIME13_CAMPAIGN_REL)
    parser.add_argument("--design", default=DEFAULT_REGIME13_DESIGN_REL)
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
    report = reduce_regime13_directory(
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

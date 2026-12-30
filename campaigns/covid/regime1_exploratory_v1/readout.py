#!/usr/bin/env python3
"""Readout for the Regime 1 Wave 1B COVID exploratory campaign on Diamond Princess."""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from collections import defaultdict
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from campaigns.covid.dp_route_decomp_02b_v7.readout import (  # noqa: E402
    _cell_before_share_lag0d_value,
    _cell_capture_value,
    _cell_during_passenger_value,
    project_cell_for_memory,
)
from campaigns.covid.dp_union_04.readout import (  # noqa: E402
    _extract_t4_counts,
    _is_founder,
)
from campaigns.covid.regime1_exploratory_v1 import (  # noqa: E402
    BLOCK_SPECS,
    BOOTSTRAP_RESAMPLES,
    BOOTSTRAP_SEED,
    BRIDGE_THETAS,
    CAMPAIGN_ID,
    CAMPAIGN_NAME,
)
from campaigns.covid.regime1_exploratory_v1.runner import (  # noqa: E402
    DEFAULT_REGIME1_DESIGN_REL,
    load_regime1_design,
)
from picard_framework.analysis.generation_time import (  # noqa: E402
    aggregate_realized_generation_time,
    aggregate_role_stratified_day31,
    extract_cell_realized_generation_time,
    extract_cell_role_stratified_day31,
)
from simulation_utils.launch_gate.tier2_preflight import compute_live_covid_constants  # noqa: E402

_ZERO_TOL = 1e-12


def _finite(values: Sequence[float | None]) -> list[float]:
    return [float(v) for v in values if v is not None and math.isfinite(float(v))]


def _optional_median(values: Sequence[float]) -> float | None:
    return statistics.median(values) if values else None


def _bootstrap_median_ci(
    values: Sequence[float],
    *,
    n_resamples: int = BOOTSTRAP_RESAMPLES,
    seed: int = BOOTSTRAP_SEED,
) -> dict[str, Any]:
    vals = _finite(values)
    if len(vals) < 2:
        return {
            "n": len(vals),
            "median": statistics.median(vals) if vals else None,
            "mean": statistics.fmean(vals) if vals else None,
            "ci95_low": None,
            "ci95_high": None,
        }
    arr = np.asarray(vals, dtype=float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(arr), size=(int(n_resamples), len(arr)))
    meds = np.median(arr[idx], axis=1)
    return {
        "n": len(vals),
        "median": float(np.median(arr)),
        "mean": float(np.mean(arr)),
        "ci95_low": float(np.quantile(meds, 0.025)),
        "ci95_high": float(np.quantile(meds, 0.975)),
    }


def _t4_share(cell: Mapping[str, Any]) -> float | None:
    counts = _extract_t4_counts(cell, through_day=31)
    if counts is None or counts[1] <= 0:
        return None
    return float(counts[0]) / float(counts[1])


def _role_day31_t4(cell: Mapping[str, Any], role: str) -> float | None:
    rs = cell.get("role_stratified_day31")
    if not isinstance(rs, Mapping):
        rs = extract_cell_role_stratified_day31(cell)
    if not isinstance(rs, Mapping):
        return None
    block = rs.get(role)
    if not isinstance(block, Mapping):
        return None
    val = block.get("t4_asymp_share")
    if val is None:
        return None
    fval = float(val)
    return fval if math.isfinite(fval) else None


def _realized_gt_overall(cell: Mapping[str, Any]) -> float | None:
    gt = cell.get("realized_generation_time_d0_15")
    if not isinstance(gt, Mapping):
        gt = extract_cell_realized_generation_time(cell, include_samples=False)
    overall = gt.get("overall") if isinstance(gt, Mapping) else None
    if not isinstance(overall, Mapping):
        return None
    val = overall.get("mean_days")
    if val is None:
        return None
    fval = float(val)
    return fval if math.isfinite(fval) else None


def _metric_extractor(metric: str):
    mapping = {
        "before_share": _cell_before_share_lag0d_value,
        "during_passenger": _cell_during_passenger_value,
        "capture_serial_icc": _cell_capture_value,
        "t4_founder_share": _t4_share,
        "passenger_day31_t4": lambda c: _role_day31_t4(c, "passenger"),
        "crew_day31_t4": lambda c: _role_day31_t4(c, "crew"),
        "realized_gt_overall_days": _realized_gt_overall,
    }
    return mapping[metric]


_TRACKED_METRICS: tuple[str, ...] = (
    "before_share",
    "during_passenger",
    "capture_serial_icc",
    "t4_founder_share",
    "passenger_day31_t4",
    "crew_day31_t4",
    "realized_gt_overall_days",
)


def _cell_seed(cell: Mapping[str, Any]) -> int | None:
    meta = cell.get("cell") if isinstance(cell.get("cell"), Mapping) else {}
    raw = cell.get("biology_seed", meta.get("biology_seed", meta.get("seed")))
    return int(raw) if raw is not None else None


def _founder_metric_by_seed(cells: Sequence[Mapping[str, Any]], metric: str) -> dict[int, float]:
    fn = _metric_extractor(metric)
    out: dict[int, float] = {}
    for cell in cells:
        if not _is_founder(cell):
            continue
        seed = _cell_seed(cell)
        val = fn(cell)
        if seed is not None and val is not None and math.isfinite(float(val)):
            out[seed] = float(val)
    return out


def _paired_delta_summary(
    cells_a: Sequence[Mapping[str, Any]],
    cells_b: Sequence[Mapping[str, Any]],
    *,
    label_b_minus_a: str,
) -> dict[str, Any]:
    metrics_out: dict[str, Any] = {}
    for metric in _TRACKED_METRICS:
        map_a = _founder_metric_by_seed(cells_a, metric)
        map_b = _founder_metric_by_seed(cells_b, metric)
        common = sorted(set(map_a) & set(map_b))
        deltas = [map_b[s] - map_a[s] for s in common]
        ci = _bootstrap_median_ci(deltas)
        metrics_out[metric] = {
            "n_paired_founders": len(deltas),
            "median_delta": ci["median"],
            "mean_delta": ci["mean"],
            "ci95_low": ci["ci95_low"],
            "ci95_high": ci["ci95_high"],
            "n_positive": sum(1 for x in deltas if x > _ZERO_TOL),
            "n_negative": sum(1 for x in deltas if x < -_ZERO_TOL),
            "n_zero": sum(1 for x in deltas if abs(x) <= _ZERO_TOL),
        }
    return {"contrast": label_b_minus_a, "metrics": metrics_out}


def _crew_disembarked_peak(witness: Mapping[str, Any]) -> int:
    dtel = witness.get("realized_disembarkation_telemetry")
    if not isinstance(dtel, Mapping):
        return 0
    counts = [
        int(rec.get("crew_disembarked_at_milestone", 0))
        for rec in (dtel.get("milestone_records") or [])
        if isinstance(rec, Mapping)
    ]
    return max(counts, default=0)


def _nested_float(witness: Mapping[str, Any], section: str, key: str) -> float | None:
    sub = witness.get(section)
    if not isinstance(sub, Mapping):
        return None
    val = sub.get(key)
    return float(val) if val is not None else None


def _rhythm_is_active(witness: Mapping[str, Any]) -> bool:
    rhy = witness.get("rhythm")
    return isinstance(rhy, Mapping) and bool(rhy.get("rhythm_active"))


def _summarize_witnesses(cells: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    witnesses = [
        w for c in cells if isinstance((w := c.get("regime1_witness")), Mapping)
    ]
    oa_vals = _finite([w.get("realized_oa_fraction_override") for w in witnesses])
    balc_vals = _finite([w.get("realized_balcony_ach") for w in witnesses])
    pax_means = _finite([_nested_float(w, "berthing", "passenger_mean_cabin_size") for w in witnesses])
    crew_means = _finite([_nested_float(w, "berthing", "crew_mean_cabin_size") for w in witnesses])
    return {
        "n_cells_with_witness": len(witnesses),
        "oa_fraction_median": _optional_median(oa_vals),
        "balcony_ach_median": _optional_median(balc_vals),
        "disembarkation_armed_cells": sum(1 for w in witnesses if bool(w.get("realized_disembarkation_armed"))),
        "crew_disembarkation_allowed_any": any(bool(w.get("realized_allow_crew_disembarkation")) for w in witnesses),
        "crew_disembarked_max": max((_crew_disembarked_peak(w) for w in witnesses), default=0),
        "passenger_mean_cabin_size_median": _optional_median(pax_means),
        "crew_mean_cabin_size_median": _optional_median(crew_means),
        "rhythm_active_cells": sum(1 for w in witnesses if _rhythm_is_active(w)),
    }


def _summarize_block(
    block_id: str,
    block_spec: Mapping[str, Any],
    cells: Sequence[Mapping[str, Any]],
    *,
    smoke_sample: bool,
) -> dict[str, Any]:
    founders = [c for c in cells if _is_founder(c)]
    expected = 1 if smoke_sample else len(block_spec.get("seeds") or [])
    metrics_summary = {
        metric: _bootstrap_median_ci(list(_founder_metric_by_seed(cells, metric).values()))
        for metric in _TRACKED_METRICS
    }
    return {
        "block_id": block_id,
        "contrast_id": block_spec["contrast_id"],
        "arm_label": block_spec["arm_label"],
        "theta": float(block_spec["theta"]),
        "occupancy_mode": block_spec["occupancy_mode"],
        "oa_fraction": block_spec["oa_fraction"],
        "balcony_ach": block_spec["balcony_ach"],
        "dp_feb19_21_disembarkation": bool(block_spec["dp_feb19_21_disembarkation"]),
        "cells_present": len(cells),
        "cells_expected": expected,
        "n_founders": len(founders),
        "founder_rate": (len(founders) / len(cells)) if cells else None,
        "founder_metrics": metrics_summary,
        "role_stratified_day31": aggregate_role_stratified_day31(founders),
        "realized_generation_time_d0_15": aggregate_realized_generation_time(founders),
        "witness": _summarize_witnesses(cells),
    }


def _evaluate_ventilation_factorial(
    cells_by_block: Mapping[str, Sequence[Mapping[str, Any]]],
) -> dict[str, Any]:
    b00 = cells_by_block.get("c2_vent_oa02_balc0_t2320", ())
    b04 = cells_by_block.get("c2_vent_oa02_balc4_t2320", ())
    b10 = cells_by_block.get("c2_vent_oa10_balc0_t2320", ())
    b14 = cells_by_block.get("c2_vent_oa10_balc4_t2320", ())
    factorial_effects: dict[str, Any] = {}
    for metric in _TRACKED_METRICS:
        m00 = _founder_metric_by_seed(b00, metric)
        m04 = _founder_metric_by_seed(b04, metric)
        m10 = _founder_metric_by_seed(b10, metric)
        m14 = _founder_metric_by_seed(b14, metric)
        common = sorted(set(m00) & set(m04) & set(m10) & set(m14))
        oa_eff = [0.5 * ((m10[s] - m00[s]) + (m14[s] - m04[s])) for s in common]
        balc_eff = [0.5 * ((m04[s] - m00[s]) + (m14[s] - m10[s])) for s in common]
        inter = [(m14[s] - m10[s]) - (m04[s] - m00[s]) for s in common]
        factorial_effects[metric] = {
            "n_quad_paired_founders": len(common),
            "main_effect_oa_1p0_minus_0p2": _bootstrap_median_ci(oa_eff),
            "main_effect_balcony_4p0_minus_0p0": _bootstrap_median_ci(balc_eff),
            "interaction_oa_x_balcony": _bootstrap_median_ci(inter),
        }
    return {
        "paired_oa_at_balc0": _paired_delta_summary(b00, b10, label_b_minus_a="oa10_balc0_minus_oa02_balc0"),
        "paired_oa_at_balc4": _paired_delta_summary(b04, b14, label_b_minus_a="oa10_balc4_minus_oa02_balc4"),
        "paired_balc_at_oa02": _paired_delta_summary(b00, b04, label_b_minus_a="oa02_balc4_minus_oa02_balc0"),
        "paired_balc_at_oa10": _paired_delta_summary(b10, b14, label_b_minus_a="oa10_balc4_minus_oa10_balc0"),
        "factorial_decomposition": factorial_effects,
    }


def _implied_theta_shifts(
    block_summaries: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    """Estimate local d(metric)/d(ln theta) on legacy bridge and implied Delta theta."""
    out: dict[str, Any] = {}
    t_lo, _t_mid, t_hi = BRIDGE_THETAS
    ln_span = math.log(t_hi / t_lo)
    for metric in ("during_passenger", "capture_serial_icc", "passenger_day31_t4", "crew_day31_t4"):
        leg_lo = (block_summaries["c3_bridge_legacy_t1944"]["founder_metrics"][metric]).get("median")
        leg_mid = (block_summaries["c3_bridge_legacy_t2320"]["founder_metrics"][metric]).get("median")
        leg_hi = (block_summaries["c3_bridge_legacy_t2768"]["founder_metrics"][metric]).get("median")
        emp_mid = (block_summaries["c3_bridge_empirical_t2320"]["founder_metrics"][metric]).get("median")
        if None in (leg_lo, leg_mid, leg_hi, emp_mid):
            out[metric] = {"estimable": False}
            continue
        slope = (float(leg_hi) - float(leg_lo)) / ln_span
        shift = float(emp_mid) - float(leg_mid)
        if abs(slope) <= _ZERO_TOL:
            out[metric] = {"estimable": False, "delta_at_t2320": shift, "legacy_slope_per_ln_theta": slope}
            continue
        delta_ln_theta = -shift / slope
        ratio = math.exp(delta_ln_theta)
        out[metric] = {
            "estimable": True,
            "delta_at_t2320": shift,
            "legacy_slope_per_ln_theta": slope,
            "implied_delta_ln_theta": delta_ln_theta,
            "implied_theta_ratio": ratio,
            "implied_theta_pct_shift": (ratio - 1.0) * 100.0,
        }
    return out


def _evaluate_occupancy_bridge(
    cells_by_block: Mapping[str, Sequence[Mapping[str, Any]]],
    block_summaries: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    per_theta: dict[str, Any] = {}
    for theta in BRIDGE_THETAS:
        tag = str(int(theta))
        leg = cells_by_block.get(f"c3_bridge_legacy_t{tag}", ())
        emp = cells_by_block.get(f"c3_bridge_empirical_t{tag}", ())
        per_theta[tag] = _paired_delta_summary(
            leg, emp, label_b_minus_a=f"empirical_minus_legacy_t{tag}",
        )
    return {
        "thetas": list(BRIDGE_THETAS),
        "paired_by_theta": per_theta,
        "implied_theta_shifts_at_t2320": _implied_theta_shifts(block_summaries),
    }


def _load_projected_cell(path: Path) -> dict[str, Any]:
    cell = json.loads(path.read_text(encoding="utf-8"))
    if "role_stratified_day31" not in cell:
        rs = extract_cell_role_stratified_day31(cell)
        if rs is not None:
            cell["role_stratified_day31"] = rs
    if "realized_generation_time_d0_15" not in cell:
        cell["realized_generation_time_d0_15"] = extract_cell_realized_generation_time(
            cell, include_samples=False,
        )
    return project_cell_for_memory(cell)


def _block_cell_paths(cells_dir: Path, block_id: str) -> list[Path]:
    bdir = cells_dir / block_id
    if bdir.is_dir():
        return sorted(bdir.glob("cell_*.json"))
    return sorted(cells_dir.rglob(f"cell_{block_id}_*.json"))


def _load_cells_by_payload_block(cells_dir: Path, valid_blocks: set[str]) -> dict[str, list[dict[str, Any]]]:
    fallback: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for path in sorted(cells_dir.rglob("cell_*.json")):
        cell = _load_projected_cell(path)
        bid = str(cell.get("block_id") or (cell.get("cell") or {}).get("block_id") or "")
        if bid in valid_blocks:
            fallback[bid].append(cell)
    return fallback


def _load_cells_by_block(cells_dir: Path, block_ids: Sequence[str]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = {
        bid: [_load_projected_cell(p) for p in _block_cell_paths(cells_dir, bid)]
        for bid in block_ids
    }
    if any(grouped.values()):
        return grouped
    fallback = _load_cells_by_payload_block(cells_dir, set(grouped))
    for bid, rows in fallback.items():
        grouped[bid] = rows
    return grouped


def evaluate_regime1_covid(
    cells_by_block: Mapping[str, Sequence[Mapping[str, Any]]],
    *,
    design_path: Path | str = DEFAULT_REGIME1_DESIGN_REL,
    smoke_sample: bool = False,
) -> dict[str, Any]:
    """Evaluate all three Regime 1 Wave 1B COVID exploratory contrasts."""
    design = load_regime1_design(design_path)
    blocks_cfg = design.get("blocks") or BLOCK_SPECS
    block_summaries = {
        bid: _summarize_block(bid, bspec, cells_by_block.get(bid, ()), smoke_sample=smoke_sample)
        for bid, bspec in blocks_cfg.items()
    }
    disembark_contrast = _paired_delta_summary(
        cells_by_block.get("c1_disembark_off_t2320", ()),
        cells_by_block.get("c1_disembark_on_t2320", ()),
        label_b_minus_a="disembark_on_minus_disembark_off",
    )
    return {
        "schema": "crusher/covid-regime1-exploratory-v1/readout/v1",
        "campaign_id": CAMPAIGN_ID,
        "campaign_name": CAMPAIGN_NAME,
        "smoke_sample": bool(smoke_sample),
        "theta_selection_performed": False,
        "pooled_in_band_removed": True,
        "blocks": block_summaries,
        "contrasts": {
            "disembarkation": disembark_contrast,
            "ventilation": _evaluate_ventilation_factorial(cells_by_block),
            "occupancy_rhythm_bridge": _evaluate_occupancy_bridge(cells_by_block, block_summaries),
        },
        "h5_firewall": {
            "gm_blind_val_02_sealed": True,
            "held_out_targets_file_read": False,
            "attack_infections_band_present_in_contract": False,
            "attack_leg_scored": False,
            "clean": True,
        },
        "constants_evidence": compute_live_covid_constants(),
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cells-dir", required=True)
    parser.add_argument("--design", default=DEFAULT_REGIME1_DESIGN_REL)
    parser.add_argument("--out", required=True)
    parser.add_argument("--smoke-sample", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    design = load_regime1_design(args.design)
    block_ids = list((design.get("blocks") or BLOCK_SPECS).keys())
    cells_by_block = _load_cells_by_block(Path(args.cells_dir), block_ids)
    report = evaluate_regime1_covid(
        cells_by_block,
        design_path=args.design,
        smoke_sample=bool(args.smoke_sample),
    )
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

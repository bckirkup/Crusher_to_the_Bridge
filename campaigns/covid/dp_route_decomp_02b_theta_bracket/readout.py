#!/usr/bin/env python3
"""Readout for the COVID DECOMP-02b arm_2_3 intermediate-theta bracket."""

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

from campaigns.covid.dp_route_decomp_02b_theta_bracket import (  # noqa: E402
    BOOTSTRAP_RESAMPLES,
    BOOTSTRAP_SEED,
    CAMPAIGN_ID,
    INTERIOR_THETAS,
)
from campaigns.covid.dp_route_decomp_02b_theta_bracket.runner import (  # noqa: E402
    DEFAULT_BRACKET_DESIGN_REL,
    load_bracket_design,
)
from campaigns.covid.dp_route_decomp_02b_v7.readout import (  # noqa: E402
    _cell_before_share_lag0d_value,
    _cell_capture_value,
    _cell_during_passenger_value,
    audit_adv123_cell_telemetry,
    audit_mizumoto_day31_t4,
    project_cell_for_memory,
)
from campaigns.covid.dp_route_decomp_02b_v7.validator import (  # noqa: E402
    DEFAULT_DP_UNION_04_DESIGN_REL,
    DEFAULT_V7_DESIGN_REL,
    verify_design_thresholds_against_dp_union_04,
)
from campaigns.covid.dp_union_04.readout import (  # noqa: E402
    FORBIDDEN_TARGETS,
    _extract_t4_counts,
    _is_founder,
    evaluate_rung,
)
from picard_framework.analysis.generation_time import (  # noqa: E402
    aggregate_realized_generation_time,
)
from simulation_utils.launch_gate.tier2_preflight import compute_live_covid_constants  # noqa: E402


def _finite(values: Sequence[float | None]) -> list[float]:
    return [float(v) for v in values if v is not None and math.isfinite(float(v))]


def _bootstrap_median_ci(
    values: Sequence[float],
    *,
    n_resamples: int = BOOTSTRAP_RESAMPLES,
    seed: int = BOOTSTRAP_SEED,
) -> dict[str, Any]:
    vals = _finite(values)
    if len(vals) < 2:
        return {"n": len(vals), "median": statistics.median(vals) if vals else None, "ci95_low": None, "ci95_high": None}
    arr = np.asarray(vals, dtype=float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(arr), size=(int(n_resamples), len(arr)))
    meds = np.median(arr[idx], axis=1)
    return {
        "n": len(vals),
        "median": float(np.median(arr)),
        "ci95_low": float(np.quantile(meds, 0.025)),
        "ci95_high": float(np.quantile(meds, 0.975)),
        "method": "percentile_bootstrap_median",
        "n_resamples": int(n_resamples),
        "seed": int(seed),
    }


def _t4_share(cell: Mapping[str, Any]) -> float | None:
    counts = _extract_t4_counts(cell, through_day=31)
    if counts is None or counts[1] <= 0:
        return None
    return counts[0] / counts[1]


def _founder_metric_samples(cells: Sequence[Mapping[str, Any]]) -> dict[str, list[float]]:
    samples: dict[str, list[float]] = {
        "before_share": [],
        "during_passenger": [],
        "capture_serial_icc": [],
        "t4_founder_share": [],
    }
    for cell in cells:
        if not _is_founder(cell):
            continue
        before = _cell_before_share_lag0d_value(cell)
        during = _cell_during_passenger_value(cell)
        capture = _cell_capture_value(cell)
        t4 = _t4_share(cell)
        if before is not None:
            samples["before_share"].append(float(before))
        if during is not None:
            samples["during_passenger"].append(float(during))
        if capture is not None:
            samples["capture_serial_icc"].append(float(capture))
        if t4 is not None:
            samples["t4_founder_share"].append(float(t4))
    return samples


def _load_projected_cell(path: Path) -> dict[str, Any]:
    return project_cell_for_memory(json.loads(path.read_text(encoding="utf-8")))


def _iter_block_cell_paths(cells_dir: Path, theta: float) -> list[Path]:
    tag = str(int(theta)) if float(theta).is_integer() else str(theta).replace(".", "p")
    block_dir = cells_dir / f"arm_2_3_agnostic_t{tag}_ashore"
    if block_dir.is_dir():
        return sorted(block_dir.glob("cell_*.json"))
    expected_prefix = f"cell_arm_2_3_agnostic_t{tag}_ashore_"
    return sorted(cells_dir.rglob(f"{expected_prefix}*.json"))


def _load_cells_by_theta(cells_dir: Path, thetas: Sequence[float]) -> dict[float, list[dict[str, Any]]]:
    grouped: dict[float, list[dict[str, Any]]] = {}
    for theta in thetas:
        grouped[float(theta)] = [
            _load_projected_cell(path)
            for path in _iter_block_cell_paths(cells_dir, float(theta))
        ]
    found = sum(len(rows) for rows in grouped.values())
    if found == 0:
        fallback: dict[float, list[dict[str, Any]]] = defaultdict(list)
        for path in sorted(cells_dir.rglob("cell_*.json")):
            cell = _load_projected_cell(path)
            meta = cell.get("cell") if isinstance(cell.get("cell"), Mapping) else {}
            fallback[float(meta.get("theta", cell.get("theta", 0.0)))].append(cell)
        grouped = {float(theta): rows for theta, rows in fallback.items()}
    return grouped


def _metric_by_seed(cells: Sequence[Mapping[str, Any]], metric: str) -> dict[int, float]:
    extractors = {
        "before_share": _cell_before_share_lag0d_value,
        "during_passenger": _cell_during_passenger_value,
        "capture_serial_icc": _cell_capture_value,
        "t4_founder_share": _t4_share,
    }
    out: dict[int, float] = {}
    for cell in cells:
        if not _is_founder(cell):
            continue
        meta = cell.get("cell") if isinstance(cell.get("cell"), Mapping) else {}
        seed = cell.get("biology_seed", meta.get("biology_seed", meta.get("seed")))
        val = extractors[metric](cell)
        if seed is not None and val is not None and math.isfinite(float(val)):
            out[int(seed)] = float(val)
    return out


def _paired_adjacent_diagnostics(
    cells_by_theta: Mapping[float, Sequence[Mapping[str, Any]]],
    thetas: Sequence[float],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    ordered = [float(t) for t in thetas]
    for lo, hi in zip(ordered, ordered[1:]):
        metrics: dict[str, Any] = {}
        for metric in ("before_share", "during_passenger", "capture_serial_icc", "t4_founder_share"):
            a = _metric_by_seed(cells_by_theta.get(lo, ()), metric)
            b = _metric_by_seed(cells_by_theta.get(hi, ()), metric)
            common = sorted(set(a) & set(b))
            deltas = [b[seed] - a[seed] for seed in common]
            metrics[metric] = {
                "n_founder_at_both_paired_seeds": len(deltas),
                "mean_delta_hi_minus_lo": statistics.fmean(deltas) if deltas else None,
                "median_delta_hi_minus_lo": statistics.median(deltas) if deltas else None,
                "n_positive": sum(1 for x in deltas if x > 0),
                "n_negative": sum(1 for x in deltas if x < 0),
                "n_zero": sum(1 for x in deltas if x == 0),
            }
        rows.append({"theta_lo": lo, "theta_hi": hi, "metrics": metrics})
    return rows


def evaluate_theta_bracket(
    cells_by_theta: Mapping[float, Sequence[Mapping[str, Any]]],
    *,
    bracket_design_path: Path | str = DEFAULT_BRACKET_DESIGN_REL,
    v7_design_path: Path | str = DEFAULT_V7_DESIGN_REL,
    dp_union_04_design_path: Path | str = DEFAULT_DP_UNION_04_DESIGN_REL,
    founder_min_cells: int = 20,
    smoke_sample: bool = False,
) -> dict[str, Any]:
    bracket_design = load_bracket_design(bracket_design_path)
    expected_thetas = [float(x) for x in bracket_design.get("interior_thetas") or INTERIOR_THETAS]
    expected_seeds = [int(x) for x in (bracket_design.get("seeds") or {}).get("values") or []]
    threshold_check = verify_design_thresholds_against_dp_union_04(
        v7_design_path,
        dp_union_04_design_path,
        repo_root=_REPO_ROOT,
    )
    effective_founder_min = 1 if smoke_sample else int(founder_min_cells)
    rows: list[dict[str, Any]] = []
    completeness: dict[str, Any] = {}
    all_cells: list[Mapping[str, Any]] = []
    for theta in expected_thetas:
        cells = list(cells_by_theta.get(theta, ()))
        all_cells.extend(cells)
        seeds = sorted({int((c.get("cell") or {}).get("seed", c.get("biology_seed", -1))) for c in cells})
        completeness[str(theta)] = {
            "cells_present": len(cells),
            "cells_expected": 1 if smoke_sample else len(expected_seeds),
            "unique_seeds_present": len(seeds),
            "missing_seeds": sorted(set(expected_seeds) - set(seeds)) if not smoke_sample else [],
        }
        if not cells:
            continue
        evaluated = evaluate_rung(
            theta,
            cells,
            founder_min_cells=effective_founder_min,
            require_kagoshima_balance=False,
            require_crew_exemption_window=not smoke_sample,
            arm_id="arm_2_3_agnostic",
            require_clinical_only_predicate=False,
        )
        samples = _founder_metric_samples(cells)
        uncertainty = {
            name: _bootstrap_median_ci(vals, seed=BOOTSTRAP_SEED + int(theta))
            for name, vals in samples.items()
        }
        cleaned = {k: v for k, v in evaluated.items() if k != "_samples"}
        cleaned["t4_mizumoto_day31"] = audit_mizumoto_day31_t4(cells)
        cleaned["core_admissible_v7_rule"] = bool(evaluated.get("admissible"))
        cleaned["t4_frozen_audit_pass"] = bool(evaluated.get("t4_evaluation", {}).get("pass"))
        cleaned["joint_core_and_t4_pass"] = bool(
            evaluated.get("admissible") and evaluated.get("t4_evaluation", {}).get("pass")
        )
        cleaned["bootstrap_median_ci95"] = uncertainty
        rows.append(cleaned)

    pass_sets = {
        "before_share": [r["theta"] for r in rows if r.get("legs", {}).get("timing_before_share")],
        "during_passenger": [r["theta"] for r in rows if r.get("legs", {}).get("during_passenger")],
        "capture_serial_icc": [r["theta"] for r in rows if r.get("legs", {}).get("capture_serial_icc")],
        "ignition": [r["theta"] for r in rows if r.get("legs", {}).get("timing_ignition")],
        "core_admissible_v7_rule": [r["theta"] for r in rows if r.get("core_admissible_v7_rule")],
        "t4_frozen_audit": [r["theta"] for r in rows if r.get("t4_frozen_audit_pass")],
        "joint_core_and_t4": [r["theta"] for r in rows if r.get("joint_core_and_t4_pass")],
    }
    complete = all(
        row["cells_present"] == row["cells_expected"] and not row["missing_seeds"]
        for row in completeness.values()
    )
    return {
        "schema": "crusher/covid-dp-route-decomp-02b-theta-bracket/v1",
        "campaign_id": CAMPAIGN_ID,
        "campaign_class": "exploratory_diagnostic",
        "mode": "smoke_sample" if smoke_sample else "full",
        "valid": bool(complete or smoke_sample),
        "theta_selection_performed": False,
        "selection_or_promotion": "none; this is a response-surface measurement only",
        "primary_reporting_lag": "lag_0d",
        "bracket_design": {
            "interior_thetas": expected_thetas,
            "n_seeds_per_theta": len(expected_seeds),
            "seed_start": (bracket_design.get("seeds") or {}).get("seed_start"),
            "seed_end": (bracket_design.get("seeds") or {}).get("seed_end"),
            "seed_policy": (bracket_design.get("seeds") or {}).get("policy"),
            "reference_endpoints": bracket_design.get("theta_reference_endpoints"),
        },
        "completeness": completeness,
        "complete": complete,
        "n_total_cells": len(all_cells),
        "n_theta_points_observed": len(rows),
        "firewall": {
            "held_out_targets_read": False,
            "blocked_targets_scored": [],
            "forbidden_target_count": len(FORBIDDEN_TARGETS),
            "forbidden_target_tokens_redacted": True,
            "gm_blind_val_02_sealed": True,
            "clean": True,
        },
        "threshold_verification": threshold_check,
        "constants_evidence": compute_live_covid_constants(),
        "adv123_telemetry_audit": audit_adv123_cell_telemetry(all_cells),
        "t4_mizumoto_day31_audit": audit_mizumoto_day31_t4(all_cells),
        "realized_generation_time_d0_15": aggregate_realized_generation_time(
            [cell for cell in all_cells if _is_founder(cell)],
        ),
        "theta_rungs": rows,
        "pass_theta_sets": pass_sets,
        "paired_adjacent_theta_diagnostics": _paired_adjacent_diagnostics(cells_by_theta, expected_thetas),
        "inference_cautions": [
            "paired adjacent-theta diagnostics are descriptive and are not a selection family",
            "formal core admissible is the v7 scored-leg rule; T4 is reported alongside as a separate frozen audit",
            "no forbidden or held-out target was read or scored",
        ],
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cells-dir", required=True)
    parser.add_argument("--design", default=DEFAULT_V7_DESIGN_REL)
    parser.add_argument("--bracket-design", default=DEFAULT_BRACKET_DESIGN_REL)
    parser.add_argument("--dp-union-04-design", default=DEFAULT_DP_UNION_04_DESIGN_REL)
    parser.add_argument("--founder-min-cells", type=int, default=20)
    parser.add_argument("--smoke-sample", action="store_true")
    parser.add_argument("--out", default=None)
    parser.add_argument("--output-dir", default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if not args.out and not args.output_dir:
        raise SystemExit("Either --out or --output-dir must be provided")
    bracket_design = load_bracket_design(args.bracket_design)
    thetas = [float(x) for x in bracket_design.get("interior_thetas") or INTERIOR_THETAS]
    cells_by_theta = _load_cells_by_theta(Path(args.cells_dir), thetas)
    result = evaluate_theta_bracket(
        cells_by_theta,
        bracket_design_path=args.bracket_design,
        v7_design_path=args.design,
        dp_union_04_design_path=args.dp_union_04_design,
        founder_min_cells=args.founder_min_cells,
        smoke_sample=bool(args.smoke_sample),
    )
    if args.out:
        out_path = Path(args.out)
    else:
        out_path = Path(args.output_dir) / "readout_theta_bracket.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE {out_path} ({result['n_total_cells']} cells, mode={result['mode']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

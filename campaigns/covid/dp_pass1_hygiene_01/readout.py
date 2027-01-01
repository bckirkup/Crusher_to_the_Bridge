#!/usr/bin/env python3
"""Paired treatment-minus-archived-control readout for the Pass-1 hygiene test."""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from campaigns.covid.dp_pass1_hygiene_01 import (  # noqa: E402
    CAMPAIGN_ID,
    CANARY_SEEDS,
    CANARY_THETA,
    CONTROL_ARM_ID,
    CONTROL_CAMPAIGN_ID,
    CONTROL_ENGINE_TREE_SHA256,
    CONTROL_IMAGE_DIGEST,
    CONTROL_MEASURED,
    CONTROL_S3_PREFIX,
    CONTROL_SOURCE_SHA,
    INTERIOR_THETAS,
    SEEDS,
    TREATMENT_ARM_ID,
)
from campaigns.covid.dp_pass1_hygiene_01.mechanism_validation import (  # noqa: E402
    validate_treatment_mechanism_cells,
)
from campaigns.covid.dp_route_decomp_02b_onset_linkage.readout import (  # noqa: E402
    aggregate_recorded_onset_t4_diagnostics,
)
from campaigns.covid.dp_route_decomp_02b_v7.readout import (  # noqa: E402
    paired_binomial_sign_test,
    paired_sign_flip_permutation_test,
)
from campaigns.covid.dp_union_04.readout import (  # noqa: E402
    _extract_capture_serial,
    _extract_t4_counts,
    _is_founder,
    evaluate_rung,
)

BOOTSTRAP_RESAMPLES = 10000
BOOTSTRAP_CI_LEVEL = 0.95
BOOTSTRAP_SEED_BASE = 20300101
PERMUTATION_SEED = 20200701


def _theta_key(theta: float) -> str:
    return str(int(theta)) if float(theta) == int(float(theta)) else str(float(theta))


def _cell_seed(cell: Mapping[str, Any]) -> int:
    meta = cell.get("cell") if isinstance(cell.get("cell"), Mapping) else {}
    return int(meta.get("seed", cell.get("biology_seed", -1)))


def _cell_theta(cell: Mapping[str, Any]) -> float:
    meta = cell.get("cell") if isinstance(cell.get("cell"), Mapping) else {}
    return float(meta.get("theta", cell.get("theta", math.nan)))


def _cell_arm(cell: Mapping[str, Any]) -> str:
    if cell.get("pass1_hygiene_arm_id"):
        return str(cell["pass1_hygiene_arm_id"])
    if cell.get("decomp_02b_v7_arm_id"):
        return str(cell["decomp_02b_v7_arm_id"])
    return str(cell.get("arm_id") or "")


def _load_cells(cells_dir: Path) -> list[dict[str, Any]]:
    cells: list[dict[str, Any]] = []
    for path in sorted(cells_dir.rglob("cell_*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError(f"artifact is not a JSON object: {path}")
        payload["_artifact_path"] = str(path)
        cells.append(payload)
    return cells


def _control_cell_provenance_errors(cell: Mapping[str, Any]) -> list[str]:
    errors: list[str] = []
    if cell.get("campaign_id") != CONTROL_CAMPAIGN_ID:
        errors.append("control_campaign_id_mismatch")
    provenance = cell.get("execution_provenance")
    if not isinstance(provenance, Mapping):
        return [*errors, "control_execution_provenance_missing"]
    comparisons = {
        "control_engine_git_sha_mismatch": (provenance.get("engine_git_sha"), CONTROL_SOURCE_SHA),
        "control_image_digest_mismatch": (provenance.get("campaign_image_digest"), CONTROL_IMAGE_DIGEST),
        "control_engine_tree_sha256_mismatch": (provenance.get("engine_tree_sha256"), CONTROL_ENGINE_TREE_SHA256),
    }
    errors.extend(name for name, (actual, expected) in comparisons.items() if actual != expected)
    return errors


def validate_control_archive_provenance(control_cells: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Fail closed unless every supplied control artifact is the frozen canonical archive."""
    rows = []
    for idx, cell in enumerate(control_cells):
        errors = _control_cell_provenance_errors(cell)
        if errors:
            rows.append({
                "artifact_path": str(cell.get("_artifact_path") or f"control_cell[{idx}]"),
                "seed": _cell_seed(cell),
                "theta": _cell_theta(cell),
                "errors": errors,
            })
    return {
        "valid": not rows,
        "n_cells_checked": len(control_cells),
        "n_invalid_cells": len(rows),
        "invalid_cells": rows,
    }


def _extract_t4_share(cell: Mapping[str, Any]) -> float | None:
    counts = _extract_t4_counts(cell, through_day=31)
    if counts is None or counts[1] <= 0:
        return None
    return counts[0] / counts[1]


def _metrics(cell: Mapping[str, Any]) -> dict[str, Any]:
    t4_counts = _extract_t4_counts(cell, through_day=31)
    return {
        "seed": _cell_seed(cell),
        "theta": _cell_theta(cell),
        "arm_id": _cell_arm(cell),
        "founder": bool(_is_founder(cell)),
        "t4_asymptomatic_positive": None if t4_counts is None else int(t4_counts[0]),
        "t4_positive_denominator": None if t4_counts is None else int(t4_counts[1]),
        "t4_evaluable": bool(t4_counts is not None and t4_counts[1] > 0),
        "t4_share": _extract_t4_share(cell),
        "capture_serial_icc": _extract_capture_serial(cell),
    }


def _metrics_by_seed(cells: Sequence[Mapping[str, Any]], theta: float, arm_id: str) -> dict[int, dict[str, Any]]:
    rows: dict[int, dict[str, Any]] = {}
    errors: list[str] = []
    for cell in cells:
        if not math.isclose(_cell_theta(cell), float(theta), rel_tol=0.0, abs_tol=1e-9):
            continue
        if _cell_arm(cell) != arm_id:
            continue
        metric = _metrics(cell)
        seed = int(metric["seed"])
        if seed in rows:
            errors.append(f"duplicate_seed:{theta}:{arm_id}:{seed}")
            continue
        rows[seed] = metric
    if errors:
        raise ValueError(";".join(errors))
    return rows


def _paired_bootstrap(
    deltas: Sequence[float],
    theta: float,
    *,
    n_resamples: int = BOOTSTRAP_RESAMPLES,
) -> dict[str, Any]:
    clean = np.asarray([float(x) for x in deltas if math.isfinite(float(x))], dtype=float)
    if clean.size == 0:
        return {
            "n_resamples": 0,
            "ci_level": BOOTSTRAP_CI_LEVEL,
            "mean": None,
            "ci95_low": None,
            "ci95_high": None,
        }
    rng = np.random.default_rng(BOOTSTRAP_SEED_BASE + int(round(float(theta))))
    indices = rng.integers(0, clean.size, size=(int(n_resamples), clean.size))
    means = clean[indices].mean(axis=1)
    alpha = 1.0 - BOOTSTRAP_CI_LEVEL
    low, high = np.quantile(means, [alpha / 2.0, 1.0 - alpha / 2.0])
    return {
        "n_resamples": int(n_resamples),
        "ci_level": BOOTSTRAP_CI_LEVEL,
        "mean": float(clean.mean()),
        "ci95_low": float(low),
        "ci95_high": float(high),
    }


def _pp(value: float | None) -> float | None:
    return None if value is None else float(value) * 100.0


def _seed_metrics_filtered(
    cells: Sequence[Mapping[str, Any]],
    theta: float,
    arm_id: str,
    expected_seeds: Sequence[int] | None,
) -> dict[int, dict[str, Any]]:
    rows = _metrics_by_seed(cells, theta, arm_id)
    if expected_seeds is None:
        return rows
    wanted = {int(seed) for seed in expected_seeds}
    return {seed: row for seed, row in rows.items() if seed in wanted}


def _classify_seed_pair(seed: int, ctl: Mapping[str, Any], trt: Mapping[str, Any]) -> dict[str, Any]:
    both_evaluable = bool(ctl["t4_evaluable"] and trt["t4_evaluable"])
    shares_present = ctl["t4_share"] is not None and trt["t4_share"] is not None
    delta = (
        float(trt["t4_share"]) - float(ctl["t4_share"])
        if both_evaluable and shares_present
        else None
    )
    in_primary = bool(ctl["founder"] and both_evaluable and delta is not None)
    in_founder_intersection = bool(
        ctl["founder"] and trt["founder"] and both_evaluable and delta is not None
    )
    return {
        "seed": seed,
        "control_founder": ctl["founder"],
        "treatment_founder": trt["founder"],
        "control_t4_evaluable": ctl["t4_evaluable"],
        "treatment_t4_evaluable": trt["t4_evaluable"],
        "control_t4_share": ctl["t4_share"],
        "treatment_t4_share": trt["t4_share"],
        "paired_t4_delta": delta,
        "in_primary_control_founder_anchored_intersection": in_primary,
        "in_both_founder_intersection_sensitivity": in_founder_intersection,
        "censoring_increments": {
            "control_nonfounder": int(not ctl["founder"]),
            "treatment_nonfounder": int(not trt["founder"]),
            "control_unevaluable": int(not ctl["t4_evaluable"]),
            "treatment_unevaluable": int(not trt["t4_evaluable"]),
        },
    }


def _mean_or_none(values: Sequence[float]) -> float | None:
    return None if not values else float(np.mean(np.asarray(values, dtype=float)))


def evaluate_seed_pairing(
    treatment_cells: Sequence[Mapping[str, Any]],
    control_cells: Sequence[Mapping[str, Any]],
    theta: float,
    *,
    expected_seeds: Sequence[int] | None = None,
    n_bootstrap: int = BOOTSTRAP_RESAMPLES,
) -> dict[str, Any]:
    """Evaluate the pre-registered control-founder-anchored paired contrast."""
    treatment = _seed_metrics_filtered(treatment_cells, theta, TREATMENT_ARM_ID, expected_seeds)
    control = _seed_metrics_filtered(control_cells, theta, CONTROL_ARM_ID, expected_seeds)
    seeds = sorted(set(treatment) & set(control))
    pairs = [_classify_seed_pair(seed, control[seed], treatment[seed]) for seed in seeds]
    rows = [{key: val for key, val in pair.items() if key != "censoring_increments"} for pair in pairs]
    censoring = {
        "control_missing": len(set(treatment) - set(control)),
        "treatment_missing": len(set(control) - set(treatment)),
        "control_nonfounder": sum(pair["censoring_increments"]["control_nonfounder"] for pair in pairs),
        "treatment_nonfounder": sum(pair["censoring_increments"]["treatment_nonfounder"] for pair in pairs),
        "control_unevaluable": sum(pair["censoring_increments"]["control_unevaluable"] for pair in pairs),
        "treatment_unevaluable": sum(pair["censoring_increments"]["treatment_unevaluable"] for pair in pairs),
    }
    primary_deltas = [
        float(pair["paired_t4_delta"])
        for pair in pairs
        if pair["in_primary_control_founder_anchored_intersection"]
    ]
    founder_intersection_deltas = [
        float(pair["paired_t4_delta"])
        for pair in pairs
        if pair["in_both_founder_intersection_sensitivity"]
    ]
    all_evaluable_deltas = [
        float(pair["paired_t4_delta"])
        for pair in pairs
        if pair["paired_t4_delta"] is not None
    ]
    boot = _paired_bootstrap(primary_deltas, theta, n_resamples=n_bootstrap)
    permutation = paired_sign_flip_permutation_test(
        primary_deltas,
        n_permutations=10000,
        seed=PERMUTATION_SEED,
    )
    sign = paired_binomial_sign_test(primary_deltas)
    return {
        "theta": float(theta),
        "n_seed_overlap": len(seeds),
        "censoring": censoring,
        "primary_population": "control_founder_anchored_both_t4_evaluable",
        "n_primary_pairs": len(primary_deltas),
        "primary_mean_delta": boot["mean"],
        "primary_mean_delta_pp": _pp(boot["mean"]),
        "primary_bootstrap_ci95": [boot["ci95_low"], boot["ci95_high"]],
        "primary_bootstrap_ci95_pp": [_pp(boot["ci95_low"]), _pp(boot["ci95_high"])],
        "primary_median_delta": None if not primary_deltas else float(np.median(np.asarray(primary_deltas))),
        "primary_median_delta_pp": None if not primary_deltas else float(np.median(np.asarray(primary_deltas))) * 100.0,
        "paired_sign_flip_permutation": permutation,
        "paired_sign_test": sign,
        "both_founder_intersection_sensitivity": {
            "n_pairs": len(founder_intersection_deltas),
            "mean_delta": _mean_or_none(founder_intersection_deltas),
            "mean_delta_pp": _pp(_mean_or_none(founder_intersection_deltas)),
        },
        "all_evaluable_diagnostic": {
            "n_pairs": len(all_evaluable_deltas),
            "mean_delta": _mean_or_none(all_evaluable_deltas),
            "mean_delta_pp": _pp(_mean_or_none(all_evaluable_deltas)),
        },
        "seed_rows": rows,
    }


def _cells_at_theta(
    cells: Sequence[Mapping[str, Any]],
    theta: float,
    expected_seeds: Sequence[int] | None = None,
) -> list[Mapping[str, Any]]:
    wanted = None if expected_seeds is None else {int(seed) for seed in expected_seeds}
    return [
        cell for cell in cells
        if math.isclose(_cell_theta(cell), float(theta), rel_tol=0.0, abs_tol=1e-9)
        and (wanted is None or _cell_seed(cell) in wanted)
    ]


def _evaluate_operational_arm(
    theta: float,
    cells: Sequence[Mapping[str, Any]],
    arm_id: str,
    *,
    founder_min_cells: int,
    smoke_sample: bool,
) -> dict[str, Any] | None:
    if not cells:
        return None
    evaluated = evaluate_rung(
        float(theta),
        cells,
        founder_min_cells=1 if smoke_sample else founder_min_cells,
        require_kagoshima_balance=False,
        require_crew_exemption_window=not smoke_sample,
        arm_id=arm_id,
        require_clinical_only_predicate=False,
    )
    return {key: value for key, value in evaluated.items() if key != "_samples"}


def _operational_rows(
    treatment_cells: Sequence[Mapping[str, Any]],
    control_cells: Sequence[Mapping[str, Any]],
    thetas: Sequence[float],
    *,
    founder_min_cells: int,
    smoke_sample: bool,
    expected_coordinates: Mapping[float, Sequence[int]] | None = None,
) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for theta in thetas:
        expected_seeds = None if expected_coordinates is None else expected_coordinates.get(theta, ())
        treatment = _evaluate_operational_arm(
            theta,
            _cells_at_theta(treatment_cells, theta, expected_seeds),
            TREATMENT_ARM_ID,
            founder_min_cells=founder_min_cells,
            smoke_sample=smoke_sample,
        )
        control = _evaluate_operational_arm(
            theta,
            _cells_at_theta(control_cells, theta, expected_seeds),
            CONTROL_ARM_ID,
            founder_min_cells=founder_min_cells,
            smoke_sample=smoke_sample,
        )
        row: dict[str, Any] = {}
        if treatment is not None:
            row["treatment"] = treatment
        if control is not None:
            row["control"] = control
        out[_theta_key(theta)] = row
    return out


def _operational_recovery(row: Mapping[str, Any]) -> bool:
    treatment = row.get("treatment") if isinstance(row.get("treatment"), Mapping) else {}
    t4 = treatment.get("t4_evaluation") if isinstance(treatment.get("t4_evaluation"), Mapping) else {}
    medians = treatment.get("medians") if isinstance(treatment.get("medians"), Mapping) else {}
    capture_median = medians.get("capture_serial_icc")
    capture_pooled = medians.get("capture_serial_icc_pooled_ex_index")
    return bool(
        treatment.get("admissible") is True
        and t4.get("pass") is True
        and capture_median is not None
        and float(capture_median) >= 0.67
        and capture_pooled is not None
        and float(capture_pooled) >= 0.67
    )


def interpret_theta(
    paired: Mapping[str, Any],
    operational: Mapping[str, Any],
    *,
    mechanism_valid: bool,
) -> dict[str, Any]:
    """Apply the frozen interpretation thresholds without selecting theta."""
    theta = float(paired["theta"])
    required_pp = float((CONTROL_MEASURED.get(_theta_key(theta)) or {}).get("required_uplift_pp", math.nan))
    if not math.isfinite(required_pp):
        median = float((CONTROL_MEASURED.get(_theta_key(theta)) or {}).get("t4_founder_median", math.nan))
        pooled = float((CONTROL_MEASURED.get(_theta_key(theta)) or {}).get("t4_founder_pooled", math.nan))
        required_pp = max((0.44 - median) * 100.0, (0.44 - pooled) * 100.0)
    mean_pp = paired.get("primary_mean_delta_pp")
    ci_pp = paired.get("primary_bootstrap_ci95_pp") or [None, None]
    operational_recovery = _operational_recovery(operational)
    supports = bool(
        operational_recovery
        and mean_pp is not None
        and float(mean_pp) >= required_pp
        and ci_pp[0] is not None
        and float(ci_pp[0]) > 0.0
    )
    falsifies = bool(
        mechanism_valid
        and ci_pp[1] is not None
        and float(ci_pp[1]) < required_pp
    )
    if supports:
        category = "supports_recovery"
    elif falsifies:
        category = "falsifies_this_pass1_recovery_explanation_at_this_theta"
    else:
        category = "inconclusive"
    return {
        "theta": float(theta),
        "required_uplift_pp": required_pp,
        "operational_recovery_at_theta": operational_recovery,
        "interpretation": category,
        "canary_caution": (
            "canary cells are an execution/mechanism gate and qualitative allocation check, "
            "not a production effect estimate"
        ),
        "no_universal_demographic_triage_proof": True,
    }


def _expected_coordinates(production: bool) -> dict[float, list[int]]:
    if production:
        return {float(theta): list(SEEDS) for theta in INTERIOR_THETAS}
    return {float(CANARY_THETA): list(CANARY_SEEDS)}


def _completeness(
    treatment_cells: Sequence[Mapping[str, Any]],
    control_cells: Sequence[Mapping[str, Any]],
    expected: Mapping[float, Sequence[int]],
) -> dict[str, Any]:
    rows: dict[str, Any] = {}
    complete = True
    for theta, seeds in expected.items():
        key = _theta_key(float(theta))
        trt = _metrics_by_seed(treatment_cells, float(theta), TREATMENT_ARM_ID)
        ctl = _metrics_by_seed(control_cells, float(theta), CONTROL_ARM_ID)
        wanted = {int(s) for s in seeds}
        rows[key] = {
            "seeds_expected": len(wanted),
            "treatment_present": len(wanted & set(trt)),
            "control_present": len(wanted & set(ctl)),
            "treatment_missing": sorted(wanted - set(trt)),
            "control_missing": sorted(wanted - set(ctl)),
        }
        complete = complete and not rows[key]["treatment_missing"] and not rows[key]["control_missing"]
    return {"complete": complete, "by_theta": rows}


def evaluate_pass1_readout(
    treatment_cells: Sequence[Mapping[str, Any]],
    control_cells: Sequence[Mapping[str, Any]],
    *,
    production: bool = False,
    smoke_sample: bool = False,
    founder_min_cells: int = 20,
    n_bootstrap: int = BOOTSTRAP_RESAMPLES,
) -> dict[str, Any]:
    """Produce the machine-readable paired Pass-1 canary/production readout."""
    expected = _expected_coordinates(production)
    thetas = sorted(expected) if not smoke_sample else sorted({_cell_theta(c) for c in treatment_cells})
    completeness = _completeness(treatment_cells, control_cells, expected) if not smoke_sample else {"complete": True, "by_theta": {}}
    mechanism = validate_treatment_mechanism_cells(treatment_cells, require_exercised=not smoke_sample)
    control_provenance = validate_control_archive_provenance(control_cells)
    paired = {
        _theta_key(theta): evaluate_seed_pairing(
            treatment_cells,
            control_cells,
            theta,
            expected_seeds=expected.get(theta, ()),
            n_bootstrap=n_bootstrap,
        )
        for theta in thetas
    } if not smoke_sample else {}
    operational = _operational_rows(
        treatment_cells,
        control_cells,
        thetas,
        founder_min_cells=founder_min_cells,
        smoke_sample=smoke_sample,
        expected_coordinates=None if smoke_sample else expected,
    )
    interpretations = {
        key: interpret_theta(pair, operational.get(key, {}), mechanism_valid=bool(mechanism["valid"]))
        for key, pair in paired.items()
    }
    valid = bool(
        mechanism["valid"]
        and (smoke_sample or control_provenance["valid"])
        and (smoke_sample or completeness["complete"])
        and len(treatment_cells) > 0
    )
    return {
        "schema": "crusher/covid-dp-pass1-hygiene-readout/v1",
        "campaign_id": CAMPAIGN_ID,
        "control_campaign_id": CONTROL_CAMPAIGN_ID,
        "campaign_class": "exploratory_diagnostic",
        "mode": "smoke_sample" if smoke_sample else ("production" if production else "scientific_canary20"),
        "valid": valid,
        "readout_at_utc": datetime.now(timezone.utc).isoformat(),
        "theta_selection_performed": False,
        "production_fanout_authorized": False,
        "treatment_arm_id": TREATMENT_ARM_ID,
        "control_arm_id": CONTROL_ARM_ID,
        "reference_control": {
            "s3_prefix": CONTROL_S3_PREFIX,
            "source_sha": CONTROL_SOURCE_SHA,
            "image_digest": CONTROL_IMAGE_DIGEST,
            "measured": CONTROL_MEASURED,
        },
        "firewall": {
            "held_out_targets_read": False,
            "blocked_targets_scored": [],
            "gm_blind_val_02_sealed": True,
            "clean": True,
        },
        "completeness": completeness,
        "control_provenance_validation": control_provenance,
        "mechanism_resolution": mechanism,
        "paired_contrast": paired,
        "operational_frozen_outcomes": operational,
        "interpretations": interpretations,
        "recorded_onset_diagnostics_report_only": aggregate_recorded_onset_t4_diagnostics(treatment_cells),
        "inference_cautions": [
            "the primary paired population is control-founder anchored and both-T4 evaluable; censored seeds are counted, never imputed",
            "the 20-cell canary is not a production effect estimate",
            "failure falsifies only this tested Pass-1 queue-hygiene explanation, not every demographic or triage pathway",
        ],
    }


def _load_or_empty(path: str | None) -> list[dict[str, Any]]:
    return _load_cells(Path(path)) if path else []


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cells-dir", required=True, help="treatment cell artifact directory")
    parser.add_argument("--control-dir", default=None, help="archived control cell artifact directory")
    parser.add_argument("--production", action="store_true")
    parser.add_argument("--founder-min-cells", type=int, default=20)
    parser.add_argument("--smoke-sample", action="store_true")
    parser.add_argument("--bootstrap-resamples", type=int, default=BOOTSTRAP_RESAMPLES)
    parser.add_argument("--out", default=None)
    parser.add_argument("--output-dir", default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if not args.out and not args.output_dir:
        raise SystemExit("Either --out or --output-dir must be provided")
    if not args.smoke_sample and not args.control_dir:
        raise SystemExit("--control-dir is required outside --smoke-sample")
    treatment = _load_cells(Path(args.cells_dir))
    control = _load_or_empty(args.control_dir)
    result = evaluate_pass1_readout(
        treatment,
        control,
        production=bool(args.production),
        smoke_sample=bool(args.smoke_sample),
        founder_min_cells=int(args.founder_min_cells),
        n_bootstrap=int(args.bootstrap_resamples),
    )
    out = Path(args.out) if args.out else Path(args.output_dir) / "pass1_hygiene_readout.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE {out} valid={result['valid']}")
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Streaming paired treatment-minus-archived-control readout for decoupled Pass-1."""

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

from campaigns.covid.dp_pass1_decoupled_01 import (  # noqa: E402
    BOOTSTRAP_RESAMPLES,
    BOOTSTRAP_SEED_BASE,
    CAMPAIGN_ID,
    CANARY_SEEDS,
    CANARY_THETA,
    CAPTURE_SERIAL_FLOOR,
    CONTROL_ARM_ID,
    CONTROL_CAMPAIGN_ID,
    CONTROL_ENGINE_TREE_SHA256,
    CONTROL_IMAGE_DIGEST,
    CONTROL_MEASURED,
    CONTROL_S3_PREFIX,
    CONTROL_SOURCE_SHA,
    HOLM_FAMILY_SIZE,
    INTERIOR_THETAS,
    PERMUTATION_SEED,
    SEEDS,
    T4_TARGET_RANGE,
    TREATMENT_ARM_IDS,
)
from campaigns.covid.dp_pass1_decoupled_01.execution_audit import EXPECTED_NPY_FLAGS  # noqa: E402
from campaigns.covid.dp_pass1_decoupled_01.mechanism_validation import (  # noqa: E402
    payload_arm_id,
    validate_mechanism_cell,
)
from campaigns.covid.dp_route_decomp_02b_onset_linkage.readout import (  # noqa: E402
    aggregate_recorded_onset_t4_diagnostics,
)
from campaigns.covid.dp_route_decomp_02b_v7.readout import (  # noqa: E402
    holm_bonferroni_adjust,
    paired_binomial_sign_test,
    paired_sign_flip_permutation_test,
    project_cell_for_memory,
)
from campaigns.covid.dp_union_04.readout import (  # noqa: E402
    _extract_capture_serial,
    _extract_t4_counts,
    _is_founder,
    evaluate_rung,
)

BOOTSTRAP_CI_LEVEL = 0.95
ARM_BOOTSTRAP_OFFSETS = {arm: 1000 * (index + 1) for index, arm in enumerate(TREATMENT_ARM_IDS)}
METRIC_BOOTSTRAP_OFFSETS = {"t4_asymptomatic_share": 0, "capture_serial_icc": 100}


def _theta_key(theta: float) -> str:
    return str(int(theta)) if float(theta) == int(float(theta)) else str(float(theta))


def _cell_seed(cell: Mapping[str, Any]) -> int:
    meta = cell.get("cell") if isinstance(cell.get("cell"), Mapping) else {}
    return int(meta.get("seed", cell.get("biology_seed", -1)))


def _cell_theta(cell: Mapping[str, Any]) -> float:
    meta = cell.get("cell") if isinstance(cell.get("cell"), Mapping) else {}
    return float(meta.get("theta", cell.get("theta", math.nan)))


def _cell_arm(cell: Mapping[str, Any]) -> str:
    return str(
        cell.get("pass1_decoupled_arm_id")
        or cell.get("decomp_02b_v7_arm_id")
        or cell.get("arm_id")
        or "",
    )


def _artifact_treatment_arm(path: Path) -> str | None:
    for arm in TREATMENT_ARM_IDS:
        if path.name.startswith(f"cell_{arm}_"):
            return arm
    return None


def _load_cells(cells_dir: Path, treatment_arm_ids: Sequence[str] | None = None) -> list[dict[str, Any]]:
    """Stream raw artifacts one at a time, retaining compact projections only."""
    scope = set(treatment_arm_ids or ())
    cells: list[dict[str, Any]] = []
    for path in sorted(cells_dir.rglob("cell_*.json")):
        artifact_arm = _artifact_treatment_arm(path)
        if scope and artifact_arm is not None and artifact_arm not in scope:
            continue
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError(f"artifact is not a JSON object: {path}")
        mechanism = None
        if payload_arm_id(raw) in TREATMENT_ARM_IDS:
            mechanism = validate_mechanism_cell(raw, require_exercised=False)
        projected = project_cell_for_memory(raw)
        if mechanism is not None:
            projected["_decoupled_mechanism_validation"] = mechanism
        projected["_artifact_path"] = str(path)
        cells.append(projected)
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


def _treatment_cell_provenance_errors(cell: Mapping[str, Any], spec: Mapping[str, Any]) -> list[str]:
    errors: list[str] = []
    provenance = cell.get("execution_provenance")
    if not isinstance(provenance, Mapping):
        return ["treatment_execution_provenance_missing"]
    comparisons = {
        "treatment_image_digest_mismatch": (provenance.get("campaign_image_digest"), spec.get("image_digest")),
        "treatment_engine_git_sha_mismatch": (provenance.get("engine_git_sha"), spec.get("engine_git_sha")),
        "treatment_engine_tree_sha256_mismatch": (provenance.get("engine_tree_sha256"), spec.get("engine_tree_sha256")),
    }
    errors.extend(name for name, (actual, expected) in comparisons.items() if actual != expected)
    host = provenance.get("host") if isinstance(provenance.get("host"), Mapping) else {}
    if host.get("npy_disable_cpu_features") != EXPECTED_NPY_FLAGS:
        errors.append("treatment_npy_flags_mismatch")
    batch = provenance.get("batch") if isinstance(provenance.get("batch"), Mapping) else {}
    if batch.get("job_queue") != spec.get("queue"):
        errors.append("treatment_batch_queue_mismatch")
    return errors


def validate_treatment_execution_provenance(
    treatment_cells: Sequence[Mapping[str, Any]],
    execution_spec: Mapping[str, Any],
) -> dict[str, Any]:
    """Fail closed unless every treatment artifact matches this frozen container/source execution."""
    spec_errors = [
        f"treatment_execution_pin_missing:{key}"
        for key in ("image_digest", "engine_git_sha", "engine_tree_sha256", "queue")
        if not execution_spec.get(key)
    ]
    rows = []
    for idx, cell in enumerate(treatment_cells):
        errors = _treatment_cell_provenance_errors(cell, execution_spec)
        if errors:
            rows.append({
                "artifact_path": str(cell.get("_artifact_path") or f"treatment_cell[{idx}]"),
                "seed": _cell_seed(cell),
                "theta": _cell_theta(cell),
                "arm_id": _cell_arm(cell),
                "errors": errors,
            })
    return {
        "valid": not spec_errors and not rows,
        "spec_errors": spec_errors,
        "n_cells_checked": len(treatment_cells),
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
    t4_delta = (
        float(trt["t4_share"]) - float(ctl["t4_share"])
        if both_evaluable and ctl["t4_share"] is not None and trt["t4_share"] is not None
        else None
    )
    capture_delta = (
        float(trt["capture_serial_icc"]) - float(ctl["capture_serial_icc"])
        if ctl["capture_serial_icc"] is not None and trt["capture_serial_icc"] is not None
        else None
    )
    in_primary = bool(ctl["founder"] and t4_delta is not None)
    in_founder_intersection = bool(ctl["founder"] and trt["founder"] and t4_delta is not None)
    return {
        "seed": seed,
        "control_founder": ctl["founder"],
        "treatment_founder": trt["founder"],
        "control_t4_evaluable": ctl["t4_evaluable"],
        "treatment_t4_evaluable": trt["t4_evaluable"],
        "control_t4_share": ctl["t4_share"],
        "treatment_t4_share": trt["t4_share"],
        "paired_t4_delta": t4_delta,
        "control_capture_serial_icc": ctl["capture_serial_icc"],
        "treatment_capture_serial_icc": trt["capture_serial_icc"],
        "paired_capture_delta": capture_delta,
        "in_primary_control_founder_anchored_intersection": in_primary,
        "in_both_founder_intersection_sensitivity": in_founder_intersection,
        "censoring_increments": {
            "control_nonfounder": int(not ctl["founder"]),
            "treatment_nonfounder": int(not trt["founder"]),
            "control_unevaluable": int(not ctl["t4_evaluable"]),
            "treatment_unevaluable": int(not trt["t4_evaluable"]),
        },
    }


def _paired_bootstrap(
    deltas: Sequence[float],
    theta: float,
    *,
    arm_id: str,
    metric: str,
    n_resamples: int = BOOTSTRAP_RESAMPLES,
) -> dict[str, Any]:
    clean = np.asarray([float(x) for x in deltas if math.isfinite(float(x))], dtype=float)
    if clean.size == 0:
        return {"n_resamples": 0, "ci_level": BOOTSTRAP_CI_LEVEL, "mean": None, "ci95_low": None, "ci95_high": None}
    seed = (
        BOOTSTRAP_SEED_BASE
        + int(round(float(theta)))
        + ARM_BOOTSTRAP_OFFSETS[arm_id]
        + METRIC_BOOTSTRAP_OFFSETS[metric]
    )
    rng = np.random.default_rng(seed)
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


def _mean_or_none(values: Sequence[float]) -> float | None:
    return None if not values else float(np.mean(np.asarray(values, dtype=float)))


def _metric_contrast(
    deltas: Sequence[float],
    theta: float,
    *,
    arm_id: str,
    metric: str,
    n_bootstrap: int,
) -> dict[str, Any]:
    boot = _paired_bootstrap(deltas, theta, arm_id=arm_id, metric=metric, n_resamples=n_bootstrap)
    return {
        "n_pairs": len(deltas),
        "mean_delta": boot["mean"],
        "mean_delta_pp": _pp(boot["mean"]),
        "bootstrap_ci95": [boot["ci95_low"], boot["ci95_high"]],
        "bootstrap_ci95_pp": [_pp(boot["ci95_low"]), _pp(boot["ci95_high"])],
        "median_delta": None if not deltas else float(np.median(np.asarray(deltas))),
        "median_delta_pp": None if not deltas else float(np.median(np.asarray(deltas))) * 100.0,
        "paired_sign_flip_permutation": paired_sign_flip_permutation_test(
            deltas,
            n_permutations=10000,
            seed=PERMUTATION_SEED + ARM_BOOTSTRAP_OFFSETS[arm_id] + METRIC_BOOTSTRAP_OFFSETS[metric],
        ),
        "paired_sign_test": paired_binomial_sign_test(deltas),
    }


def evaluate_seed_pairing(
    treatment_cells: Sequence[Mapping[str, Any]],
    control_cells: Sequence[Mapping[str, Any]],
    theta: float,
    arm_id: str,
    *,
    expected_seeds: Sequence[int] | None = None,
    n_bootstrap: int = BOOTSTRAP_RESAMPLES,
) -> dict[str, Any]:
    """Evaluate pre-registered control-founder-anchored paired T4 and capture contrasts."""
    treatment = _seed_metrics_filtered(treatment_cells, theta, arm_id, expected_seeds)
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
    capture_deltas = [
        float(pair["paired_capture_delta"])
        for pair in pairs
        if pair["control_founder"] and pair["paired_capture_delta"] is not None
    ]
    founder_intersection_deltas = [
        float(pair["paired_t4_delta"])
        for pair in pairs
        if pair["in_both_founder_intersection_sensitivity"]
    ]
    all_evaluable_deltas = [float(pair["paired_t4_delta"]) for pair in pairs if pair["paired_t4_delta"] is not None]
    return {
        "theta": float(theta),
        "arm_id": arm_id,
        "n_seed_overlap": len(seeds),
        "censoring": censoring,
        "primary_population": "control_founder_anchored",
        "n_primary_pairs": len(primary_deltas),
        "metric_contrasts": {
            "t4_asymptomatic_share": _metric_contrast(
                primary_deltas,
                theta,
                arm_id=arm_id,
                metric="t4_asymptomatic_share",
                n_bootstrap=n_bootstrap,
            ),
            "capture_serial_icc": _metric_contrast(
                capture_deltas,
                theta,
                arm_id=arm_id,
                metric="capture_serial_icc",
                n_bootstrap=n_bootstrap,
            ),
        },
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
    arm_id: str,
    expected_seeds: Sequence[int] | None = None,
) -> list[Mapping[str, Any]]:
    wanted = None if expected_seeds is None else {int(seed) for seed in expected_seeds}
    return [
        cell for cell in cells
        if _cell_arm(cell) == arm_id
        and math.isclose(_cell_theta(cell), float(theta), rel_tol=0.0, abs_tol=1e-9)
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
    treatment_arm_ids: Sequence[str] = TREATMENT_ARM_IDS,
) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for theta in thetas:
        expected_seeds = None if expected_coordinates is None else expected_coordinates.get(theta, ())
        row: dict[str, Any] = {}
        for arm in (*treatment_arm_ids, CONTROL_ARM_ID):
            source = control_cells if arm == CONTROL_ARM_ID else treatment_cells
            evaluated = _evaluate_operational_arm(
                theta,
                _cells_at_theta(source, theta, arm, expected_seeds),
                arm,
                founder_min_cells=founder_min_cells,
                smoke_sample=smoke_sample,
            )
            if evaluated is not None:
                row[arm] = evaluated
        out[_theta_key(theta)] = row
    return out


def _capture_gate(row: Mapping[str, Any]) -> dict[str, Any]:
    medians = row.get("medians") if isinstance(row.get("medians"), Mapping) else {}
    median = medians.get("capture_serial_icc")
    pooled = medians.get("capture_serial_icc_pooled_ex_index")
    median_ok = median is not None and float(median) >= CAPTURE_SERIAL_FLOOR
    pooled_ok = pooled is not None and float(pooled) >= CAPTURE_SERIAL_FLOOR
    return {
        "capture_founder_median": median,
        "capture_founder_pooled": pooled,
        "median_floor_met": bool(median_ok),
        "pooled_floor_met": bool(pooled_ok),
        "capture_floor_met": bool(median_ok and pooled_ok),
    }


def _operational_recovery(row: Mapping[str, Any]) -> bool:
    t4 = row.get("t4_evaluation") if isinstance(row.get("t4_evaluation"), Mapping) else {}
    capture = _capture_gate(row)
    return bool(row.get("admissible") is True and t4.get("pass") is True and capture["capture_floor_met"])


def interpret_theta(
    paired: Mapping[str, Any],
    operational: Mapping[str, Any],
    *,
    mechanism_valid: bool,
    holm_adjusted_p: float | None,
) -> dict[str, Any]:
    """Apply frozen interpretation thresholds without selecting theta."""
    theta = float(paired["theta"])
    measured = CONTROL_MEASURED.get(_theta_key(theta)) or {}
    required_pp = float(measured.get("required_uplift_pp", math.nan))
    if not math.isfinite(required_pp):
        median = float(measured.get("t4_founder_median", math.nan))
        pooled = float(measured.get("t4_founder_pooled", math.nan))
        required_pp = max((T4_TARGET_RANGE[0] - median) * 100.0, (T4_TARGET_RANGE[0] - pooled) * 100.0)
    t4 = paired.get("metric_contrasts", {}).get("t4_asymptomatic_share", {})
    mean_pp = t4.get("mean_delta_pp")
    ci_pp = t4.get("bootstrap_ci95_pp") or [None, None]
    operational_recovery = _operational_recovery(operational)
    supports = bool(
        operational_recovery
        and mean_pp is not None
        and float(mean_pp) >= required_pp
        and ci_pp[0] is not None
        and float(ci_pp[0]) > 0.0
        and holm_adjusted_p is not None
        and float(holm_adjusted_p) < 0.05
    )
    falsifies = bool(mechanism_valid and ci_pp[1] is not None and float(ci_pp[1]) < required_pp)
    category = "supports_recovery" if supports else (
        "falsifies_this_mechanism_recovery_explanation_at_this_theta" if falsifies else "inconclusive"
    )
    return {
        "theta": float(theta),
        "arm_id": paired.get("arm_id"),
        "required_uplift_pp": required_pp,
        "operational_recovery_at_theta": operational_recovery,
        "interpretation": category,
        "canary_caution": "canary cells are an execution/mechanism/capture-floor gate, not a production effect estimate",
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
    *,
    treatment_arm_ids: Sequence[str] = TREATMENT_ARM_IDS,
) -> dict[str, Any]:
    rows: dict[str, Any] = {}
    complete = True
    for theta, seeds in expected.items():
        key = _theta_key(float(theta))
        wanted = {int(s) for s in seeds}
        theta_row: dict[str, Any] = {"seeds_expected": len(wanted), "by_arm": {}}
        for arm in (*treatment_arm_ids, CONTROL_ARM_ID):
            source = control_cells if arm == CONTROL_ARM_ID else treatment_cells
            metrics = _metrics_by_seed(source, float(theta), arm)
            missing = sorted(wanted - set(metrics))
            theta_row["by_arm"][arm] = {
                "present": len(wanted & set(metrics)),
                "missing": missing,
            }
            complete = complete and not missing
        rows[key] = theta_row
    return {"complete": complete, "by_theta": rows}


def _mechanism_row(cell: Mapping[str, Any]) -> dict[str, Any]:
    row = cell.get("_decoupled_mechanism_validation")
    if isinstance(row, Mapping):
        return dict(row)
    return validate_mechanism_cell(cell, require_exercised=False)


def _mechanism_summary(
    treatment_cells: Sequence[Mapping[str, Any]],
    *,
    smoke_sample: bool,
    treatment_arm_ids: Sequence[str] = TREATMENT_ARM_IDS,
) -> dict[str, Any]:
    rows = [
        _mechanism_row(cell) for cell in treatment_cells
        if _cell_arm(cell) in treatment_arm_ids
    ]
    ignored_out_of_scope = len(treatment_cells) - len(rows)
    errors = [f"cell_{index}:{err}" for index, row in enumerate(rows) for err in row.get("errors", [])]
    by_arm: dict[str, Any] = {}
    for arm in treatment_arm_ids:
        arm_rows = [row for row in rows if row.get("arm_id") == arm]
        arm_errors = [err for row in arm_rows for err in row.get("errors", [])]
        retest_specimens = sum(int((row.get("retest_allocation") or {}).get("retest_specimens") or 0) for row in arm_rows)
        nonretest_specimens = sum(int((row.get("retest_allocation") or {}).get("nonretest_specimens") or 0) for row in arm_rows)
        crew_wave = sum(int((row.get("crew_allocation") or {}).get("crew_wave_crew_specimens") or 0) for row in arm_rows)
        roster_days = sum(int((row.get("roster_counters") or {}).get("roster_days") or 0) for row in arm_rows)
        exercise_errors: list[str] = []
        if not smoke_sample and arm_rows:
            if arm.endswith("retest_deferral") and (retest_specimens <= 0 or nonretest_specimens <= 0):
                exercise_errors.append("pass1_retest_deferral_mechanism_not_exercised")
            if arm.endswith("crew_exclusion") and crew_wave <= 0:
                exercise_errors.append("crew_wave_not_exercised")
            if roster_days <= 0:
                exercise_errors.append("roster_provenance_missing")
        errors.extend(f"{arm}:{err}" for err in exercise_errors)
        by_arm[arm] = {
            "n_cells": len(arm_rows),
            "valid": not arm_errors and not exercise_errors,
            "errors": [*arm_errors, *exercise_errors],
            "retest_specimens": retest_specimens,
            "nonretest_specimens": nonretest_specimens,
            "crew_wave_crew_specimens": crew_wave,
            "roster_days": roster_days,
        }
    return {
        "valid": not errors,
        "errors": errors,
        "n_cells": len(rows),
        "ignored_out_of_scope_cells": ignored_out_of_scope,
        "by_arm": by_arm,
        "per_cell": rows,
    }


def _holm_adjustments(
    paired: Mapping[str, Any],
    *,
    treatment_arm_ids: Sequence[str] = TREATMENT_ARM_IDS,
) -> dict[str, Any]:
    raw: dict[str, float | None] = {}
    for arm in treatment_arm_ids:
        for theta_key, row in (paired.get(arm) or {}).items():
            for metric, contrast in (row.get("metric_contrasts") or {}).items():
                key = f"{arm}|{theta_key}|{metric}"
                raw[key] = (contrast.get("paired_sign_flip_permutation") or {}).get("p_value")
    return holm_bonferroni_adjust(raw, family_size=HOLM_FAMILY_SIZE, test_basis="paired_sign_flip_permutation")


def _canary_fanout_gates(
    operational: Mapping[str, Any],
    completeness: Mapping[str, Any],
    mechanism: Mapping[str, Any],
    *,
    control_provenance_valid: bool,
    treatment_arm_ids: Sequence[str] = TREATMENT_ARM_IDS,
) -> dict[str, Any]:
    theta_row = (operational.get(_theta_key(CANARY_THETA)) or {})
    comp_row = ((completeness.get("by_theta") or {}).get(_theta_key(CANARY_THETA)) or {}).get("by_arm") or {}
    mech_row = mechanism.get("by_arm") or {}
    gates: dict[str, Any] = {}
    for arm in treatment_arm_ids:
        capture = _capture_gate(theta_row.get(arm) or {})
        missing = bool((comp_row.get(arm) or {}).get("missing")) or bool((comp_row.get(CONTROL_ARM_ID) or {}).get("missing"))
        mech_valid = bool((mech_row.get(arm) or {}).get("valid"))
        gates[arm] = {
            **capture,
            "completeness_met": not missing,
            "mechanism_valid": mech_valid,
            "fanout_authorized": bool(
                control_provenance_valid and capture["capture_floor_met"] and not missing and mech_valid
            ),
            "production_cells": 480,
        }
    return gates



def _normalize_treatment_arm_ids(arm_ids: Sequence[str] | None) -> tuple[str, ...]:
    active = tuple(TREATMENT_ARM_IDS if arm_ids is None else arm_ids)
    unknown = sorted(set(active) - set(TREATMENT_ARM_IDS))
    if unknown:
        raise ValueError(f"unknown production treatment arm(s): {unknown}")
    if len(set(active)) != len(active):
        raise ValueError("production treatment arms must be unique")
    if not active:
        raise ValueError("at least one production treatment arm is required")
    return active


def _len_or_zero(value: Any) -> int:
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        return len(value)
    return 0


def _canary_nondegeneracy(
    treatment_cells: Sequence[Mapping[str, Any]],
    *,
    treatment_arm_ids: Sequence[str] = TREATMENT_ARM_IDS,
) -> dict[str, Any]:
    """Summarize aggregate scientific-canary nondegeneracy evidence per treatment arm."""
    by_arm: dict[str, Any] = {}
    errors: list[str] = []
    for arm in treatment_arm_ids:
        rows = [
            cell for cell in treatment_cells
            if _cell_arm(cell) == arm
            and math.isclose(_cell_theta(cell), float(CANARY_THETA), rel_tol=0.0, abs_tol=1e-9)
            and _cell_seed(cell) in set(CANARY_SEEDS)
        ]
        evidence = {
            "n_cells": len(rows),
            "n_founder_cells": sum(1 for cell in rows if _is_founder(cell)),
            "total_infections": sum(int(cell.get("infections_total") or 0) for cell in rows),
            "total_positive_specimen_rows": sum(_len_or_zero(cell.get("campaign_specimen_log")) for cell in rows),
            "total_transmission_tree_events": sum(_len_or_zero(cell.get("transmission_tree")) for cell in rows),
        }
        arm_errors = []
        if not rows:
            arm_errors.append("canary_cells_missing")
        if evidence["n_founder_cells"] < 1:
            arm_errors.append("founder_cell_missing")
        if evidence["total_infections"] <= 0:
            arm_errors.append("infections_missing")
        if evidence["total_positive_specimen_rows"] <= 0:
            arm_errors.append("campaign_positives_missing")
        if evidence["total_transmission_tree_events"] <= 0:
            arm_errors.append("transmission_tree_events_missing")
        evidence["errors"] = arm_errors
        evidence["nondegenerate"] = not arm_errors
        by_arm[arm] = evidence
        errors.extend(f"{arm}:{err}" for err in arm_errors)
    return {"valid": not errors, "errors": errors, "by_arm": by_arm}

def evaluate_decoupled_readout(
    treatment_cells: Sequence[Mapping[str, Any]],
    control_cells: Sequence[Mapping[str, Any]],
    *,
    production: bool = False,
    smoke_sample: bool = False,
    founder_min_cells: int = 20,
    n_bootstrap: int = BOOTSTRAP_RESAMPLES,
    production_arm_ids: Sequence[str] | None = None,
    canary_arm_ids: Sequence[str] | None = None,
    execution_spec: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Produce the machine-readable paired decoupled-Pass-1 canary/production readout."""
    active_arms = _normalize_treatment_arm_ids(production_arm_ids if production else canary_arm_ids)
    input_treatment_cells = len(treatment_cells)
    treatment_cells = [cell for cell in treatment_cells if _cell_arm(cell) in active_arms]
    expected = _expected_coordinates(production)
    thetas = sorted(expected) if not smoke_sample else sorted({_cell_theta(c) for c in treatment_cells})
    completeness = (
        _completeness(treatment_cells, control_cells, expected, treatment_arm_ids=active_arms)
        if not smoke_sample else {"complete": True, "by_theta": {}}
    )
    mechanism = _mechanism_summary(treatment_cells, smoke_sample=smoke_sample, treatment_arm_ids=active_arms)
    control_provenance = validate_control_archive_provenance(control_cells)
    treatment_provenance = (
        validate_treatment_execution_provenance(treatment_cells, execution_spec)
        if execution_spec is not None and not smoke_sample
        else {"valid": True, "spec_errors": [], "n_cells_checked": 0, "n_invalid_cells": 0, "invalid_cells": [], "skipped": True}
    )
    paired_by_arm: dict[str, Any] = {}
    for arm in () if smoke_sample else active_arms:
        paired_by_arm[arm] = {
            _theta_key(theta): evaluate_seed_pairing(
                treatment_cells,
                control_cells,
                theta,
                arm,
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
        treatment_arm_ids=active_arms,
    )
    holm = _holm_adjustments(paired_by_arm, treatment_arm_ids=active_arms) if production else {}
    interpretations: dict[str, Any] = {}
    if production:
        for arm in active_arms:
            interpretations[arm] = {}
            for key, pair in (paired_by_arm.get(arm) or {}).items():
                holm_key = f"{arm}|{key}|t4_asymptomatic_share"
                interpretations[arm][key] = interpret_theta(
                    pair,
                    (operational.get(key) or {}).get(arm) or {},
                    mechanism_valid=bool((mechanism.get("by_arm") or {}).get(arm, {}).get("valid")),
                    holm_adjusted_p=(holm.get(holm_key) or {}).get("holm_adjusted_p"),
                )
    nondegeneracy = (
        _canary_nondegeneracy(treatment_cells, treatment_arm_ids=active_arms)
        if not smoke_sample and not production
        else {"valid": None, "errors": [], "by_arm": {}}
    )
    valid = bool(
        mechanism["valid"]
        and (smoke_sample or control_provenance["valid"])
        and (smoke_sample or treatment_provenance["valid"])
        and (smoke_sample or completeness["complete"])
        and (smoke_sample or production or nondegeneracy["valid"])
        and len(treatment_cells) > 0
    )
    canary_gates = (
        _canary_fanout_gates(
            operational,
            completeness,
            mechanism,
            control_provenance_valid=bool(control_provenance["valid"] and treatment_provenance["valid"]),
            treatment_arm_ids=active_arms,
        )
        if not smoke_sample and not production
        else {}
    )
    spec = execution_spec if isinstance(execution_spec, Mapping) else {}
    receipt_errors = [] if valid else ["readout_invalid"]
    return {
        "schema": "crusher/covid-dp-pass1-decoupled-readout/v1",
        "campaign_id": CAMPAIGN_ID,
        "control_campaign_id": CONTROL_CAMPAIGN_ID,
        "campaign_class": "exploratory_diagnostic",
        "mode": "smoke_sample" if smoke_sample else ("production" if production else "scientific_canary20"),
        "valid": valid,
        "errors": receipt_errors,
        "cells_present": len(treatment_cells),
        "input_cells_present": input_treatment_cells,
        "ignored_out_of_scope_cells": input_treatment_cells - len(treatment_cells),
        "canary_cells_validated": sum(
            1 for row in (mechanism.get("per_cell") or []) if row.get("valid") is True
        ),
        "canary_nondegenerate": nondegeneracy["valid"],
        "nondegeneracy_evidence": nondegeneracy,
        "campaign_image_digest": spec.get("image_digest"),
        "campaign_engine_git_sha": spec.get("engine_git_sha"),
        "campaign_engine_tree_sha256": spec.get("engine_tree_sha256"),
        "campaign_queue": spec.get("queue"),
        "campaign_s3_prefix": str(spec.get("s3_prefix") or "").lstrip("/") or None,
        "readout_at_utc": datetime.now(timezone.utc).isoformat(),
        "theta_selection_performed": False,
        "production_fanout_authorized": canary_gates,
        "treatment_arm_ids": list(TREATMENT_ARM_IDS),
        "evaluated_treatment_arm_ids": list(active_arms),
        "control_arm_id": CONTROL_ARM_ID,
        "dp_to_gm_transfer_class": {arm: "dp_specific_seam" for arm in active_arms},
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
        "treatment_provenance_validation": treatment_provenance,
        "mechanism_resolution": mechanism,
        "paired_contrast": paired_by_arm,
        "holm_bonferroni": holm,
        "holm_family_size": HOLM_FAMILY_SIZE,
        "operational_frozen_outcomes": operational,
        "interpretations": interpretations,
        "recorded_onset_diagnostics_report_only": aggregate_recorded_onset_t4_diagnostics(treatment_cells),
        "inference_cautions": [
            "the primary paired population is control-founder anchored; censored seeds are counted, never imputed",
            "the 20-cell canary is not a production effect estimate",
            "failure falsifies only the individually tested Pass-1 mechanism, not every testing or triage pathway",
        ],
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cells-dir", required=True, help="treatment cell artifact directory")
    parser.add_argument("--control-dir", default=None, help="archived control cell artifact directory")
    parser.add_argument(
        "--campaign",
        default=str(_REPO_ROOT / "campaigns/covid/dp_pass1_decoupled_01/campaign.json"),
        help="pinned campaign spec used to validate treatment execution provenance",
    )
    parser.add_argument("--production", action="store_true")
    parser.add_argument(
        "--production-arm",
        action="append",
        choices=TREATMENT_ARM_IDS,
        default=None,
        help="treatment arm authorized for production fan-out; repeat when both arms pass the canary gate",
    )
    parser.add_argument(
        "--canary-arm",
        action="append",
        choices=TREATMENT_ARM_IDS,
        default=None,
        help="limit scientific-canary validation to one independent treatment arm; repeat to include both explicitly",
    )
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
    if args.production and not args.production_arm:
        raise SystemExit("--production requires at least one explicit --production-arm")
    if args.production_arm and not args.production:
        raise SystemExit("--production-arm applies only with --production")
    if args.canary_arm and args.production:
        raise SystemExit("--canary-arm applies only to scientific-canary readouts")
    if args.canary_arm and args.smoke_sample:
        raise SystemExit("--canary-arm does not apply to --smoke-sample")
    execution_spec = json.loads(Path(args.campaign).read_text(encoding="utf-8"))
    load_scope = args.production_arm if args.production else args.canary_arm
    treatment = _load_cells(Path(args.cells_dir), treatment_arm_ids=load_scope)
    control = _load_cells(Path(args.control_dir)) if args.control_dir else []
    result = evaluate_decoupled_readout(
        treatment,
        control,
        production=bool(args.production),
        smoke_sample=bool(args.smoke_sample),
        founder_min_cells=int(args.founder_min_cells),
        n_bootstrap=int(args.bootstrap_resamples),
        production_arm_ids=args.production_arm,
        canary_arm_ids=args.canary_arm,
        execution_spec=execution_spec,
    )
    out = Path(args.out) if args.out else Path(args.output_dir) / "pass1_decoupled_readout.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE {out} valid={result['valid']}")
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

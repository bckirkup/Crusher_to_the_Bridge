#!/usr/bin/env python3
"""Streaming reducer for the orthogonal Pass-1/disembarkation ablation."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from collections.abc import Callable, Mapping, Sequence
from itertools import product
from pathlib import Path
from typing import Any

import numpy as np

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from campaigns.covid.dp_route_decomp_02b_pass1_ablation import (  # noqa: E402
    ARM_CONTROLS,
    ARM_IDS,
    BOOTSTRAP_RESAMPLES,
    BOOTSTRAP_SEED,
    CAMPAIGN_ID,
    CAMPAIGN_NAME,
    CONTRAST_METRICS,
    CONTRASTS,
    HOLM_FAMILY_SIZE,
    INTERIOR_THETAS,
    SEEDS,
    STRATUM,
    TOTAL_CELLS,
    TRANSFER_CLASSES,
)
from campaigns.covid.dp_route_decomp_02b_pass1_ablation.validator import (  # noqa: E402
    verify_design,
)
from campaigns.covid.dp_route_decomp_02b_v7.readout import (  # noqa: E402
    _cell_before_share_lag0d_value,
    _cell_capture_value,
    _cell_during_passenger_value,
    _cell_t4_value,
    _paired_metric_deltas_by_seed,
    _prepare_crn_cells_for_evaluate_rung,
    audit_adv123_cell_telemetry,
    audit_mizumoto_day31_t4,
    holm_bonferroni_adjust,
    paired_binomial_sign_test,
    paired_sign_flip_permutation_test,
    project_cell_for_memory,
)
from campaigns.covid.dp_union_04.readout import (  # noqa: E402
    _extract_t4_counts,
    _is_founder,
    evaluate_rung,
)
from tools.diag.covid_t4_aws_audit import aggregate_cohorts, summarize_artifact  # noqa: E402

DEFAULT_DESIGN_REL = "campaigns/covid/dp_route_decomp_02b_pass1_ablation/design.json"
METRIC_EXTRACTORS: dict[str, Callable[[Mapping[str, Any]], float | None]] = {
    "t4_asymptomatic_share": _cell_t4_value,
    "capture_serial_icc": _cell_capture_value,
    "during_passenger": _cell_during_passenger_value,
    "before_share_lag_0d": _cell_before_share_lag0d_value,
}
CLINICAL_SEVERITIES = ("mild", "moderate", "severe_critical")


def _theta_label(theta: float) -> str:
    return str(int(theta)) if float(theta) == int(theta) else str(theta)


def _iter_projected_cells_and_summaries(
    cells_dir: Path,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Read one raw artifact at a time and retain only compact projections/summaries."""
    cells: list[dict[str, Any]] = []
    summaries: list[dict[str, Any]] = []
    for path in sorted(cells_dir.rglob("cell_*.json")):
        summaries.append(summarize_artifact(path, CAMPAIGN_NAME))
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError(f"cell artifact is not a JSON object: {path}")
        cells.append(project_cell_for_memory(raw))
    return cells, summaries


def _group_cells(
    cells: Sequence[Mapping[str, Any]],
) -> dict[tuple[str, float], list[Mapping[str, Any]]]:
    grouped: dict[tuple[str, float], list[Mapping[str, Any]]] = defaultdict(list)
    for cell in cells:
        meta = cell.get("cell") if isinstance(cell.get("cell"), Mapping) else {}
        arm = str(cell.get("pass1_ablation_arm_id") or cell.get("decomp_02b_v7_arm_id") or meta.get("arm_id"))
        theta = float(meta.get("theta", cell.get("theta", 0.0)))
        grouped[(arm, theta)].append(cell)
    return grouped


def _theta_key(theta: float) -> float:
    return float(theta)


def _cell_coordinate(cell: Mapping[str, Any]) -> tuple[str, float, int] | None:
    meta = cell.get("cell") if isinstance(cell.get("cell"), Mapping) else {}
    arm = str(cell.get("pass1_ablation_arm_id") or cell.get("decomp_02b_v7_arm_id") or meta.get("arm_id") or "")
    theta_raw = meta.get("theta", cell.get("theta"))
    seed_raw = cell.get("biology_seed", meta.get("biology_seed"))
    if arm not in ARM_IDS or theta_raw is None or seed_raw is None:
        return None
    try:
        return arm, _theta_key(float(theta_raw)), int(seed_raw)
    except (TypeError, ValueError):
        return None


def _expected_coordinates() -> set[tuple[str, float, int]]:
    return {
        (arm, _theta_key(float(theta)), int(seed))
        for arm, theta, seed in product(ARM_IDS, INTERIOR_THETAS, SEEDS)
    }


def _format_coordinate(coordinate: tuple[str, float, int]) -> str:
    arm, theta, seed = coordinate
    return f"{arm}|{_theta_label(theta)}|{seed}"


def _coordinate_examples(coordinates: Sequence[tuple[str, float, int]], *, limit: int = 20) -> list[str]:
    return [_format_coordinate(coordinate) for coordinate in sorted(coordinates)[:limit]]


def _completeness_report(cells: Sequence[Mapping[str, Any]], *, smoke_sample: bool) -> dict[str, Any]:
    expected = _expected_coordinates()
    counts: Counter[tuple[str, float, int]] = Counter()
    coordinateless = 0
    for cell in cells:
        coordinate = _cell_coordinate(cell)
        if coordinate is None:
            coordinateless += 1
        else:
            counts[coordinate] += 1
    observed = set(counts)
    duplicate_coordinates = sorted(coordinate for coordinate, count in counts.items() if count > 1)
    missing = sorted(expected - observed)
    unexpected = sorted(observed - expected)
    duplicate_extra_cells = sum(counts[coordinate] - 1 for coordinate in duplicate_coordinates)
    if smoke_sample:
        complete = bool(cells) and not coordinateless and not duplicate_coordinates and not unexpected
    else:
        complete = bool(
            len(cells) == len(expected)
            and not coordinateless
            and not duplicate_coordinates
            and not missing
            and not unexpected,
        )
    return {
        "expected_cells": 0 if smoke_sample else len(expected),
        "expected_cells_full_campaign": len(expected),
        "observed_cells": len(cells),
        "observed_unique_coordinates": len(observed),
        "missing_cells": 0 if smoke_sample else len(missing),
        "coordinateless_cells": coordinateless,
        "unexpected_cells": len(unexpected),
        "duplicate_extra_cells": duplicate_extra_cells,
        "missing_cell_examples": [] if smoke_sample else _coordinate_examples(missing),
        "unexpected_cell_examples": _coordinate_examples(unexpected),
        "duplicate_cell_examples": _coordinate_examples(duplicate_coordinates),
        "complete": complete,
    }


def _audit_t4_boundary_evidence(cells: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    audit = dict(audit_mizumoto_day31_t4(cells))
    n_blocks = sum(1 for cell in cells if isinstance(cell.get("mizumoto_day31_t4"), Mapping))
    audit["cells_with_audit_block"] = n_blocks
    audit["audit_block_complete"] = bool(cells) and n_blocks == len(cells)
    return audit


def _skipped_scoring_section(reason: str) -> dict[str, Any]:
    return {"skipped": True, "reason": reason}


def _scoring_sections(
    cells: Sequence[Mapping[str, Any]],
    artifact_summaries: Sequence[Mapping[str, Any]],
    *,
    smoke_sample: bool,
    scoring_allowed: bool,
) -> dict[str, Any]:
    if not scoring_allowed:
        reason = "incomplete_or_invalid_coordinate_coverage"
        return {
            "formal_joint_admissibility": _skipped_scoring_section(reason),
            "paired_crn_contrasts": _skipped_scoring_section(reason),
            "swab_allocation_diagnostics": _skipped_scoring_section(reason),
        }
    return {
        "formal_joint_admissibility": evaluate_formal_joint_admissibility(cells, smoke_sample=smoke_sample),
        "paired_crn_contrasts": evaluate_paired_contrasts(cells),
        "swab_allocation_diagnostics": summarize_swab_allocation(artifact_summaries),
    }


def _bootstrap_interval(values: np.ndarray, ci_level: float = 0.95) -> list[float | None]:
    if values.size == 0 or not np.isfinite(values).all():
        return [None, None]
    alpha = (1.0 - float(ci_level)) / 2.0
    return [float(x) for x in np.quantile(values, [alpha, 1.0 - alpha])]


def bootstrap_t4_cis(
    cells: Sequence[Mapping[str, Any]],
    *,
    arm_index: int,
    theta_index: int,
    resamples: int = BOOTSTRAP_RESAMPLES,
) -> dict[str, Any]:
    """Cell-level percentile bootstrap CIs for both frozen founder T4 estimators."""
    rows: list[tuple[float, int, int]] = []
    for cell in cells:
        if not _is_founder(cell):
            continue
        counts = _extract_t4_counts(cell)
        if counts is None or counts[1] <= 0:
            continue
        asymptomatic, positive = counts
        rows.append((asymptomatic / positive, int(asymptomatic), int(positive)))
    if not rows:
        return {
            "method": "cell_level_percentile_bootstrap_over_founder_cells",
            "resamples": int(resamples),
            "confidence_level": 0.95,
            "n_founder_cells_with_positive_specimens": 0,
            "founder_class_median_ci95": [None, None],
            "specimen_weighted_pooled_ci95": [None, None],
        }
    shares = np.asarray([row[0] for row in rows], dtype=np.float64)
    asymptomatic = np.asarray([row[1] for row in rows], dtype=np.float64)
    positive = np.asarray([row[2] for row in rows], dtype=np.float64)
    seed = BOOTSTRAP_SEED + 1000 * int(arm_index) + int(theta_index)
    rng = np.random.default_rng(seed)
    indices = rng.integers(0, len(rows), size=(int(resamples), len(rows)))
    median_boot = np.median(shares[indices], axis=1)
    pooled_boot = asymptomatic[indices].sum(axis=1) / positive[indices].sum(axis=1)
    return {
        "method": "cell_level_percentile_bootstrap_over_founder_cells",
        "resamples": int(resamples),
        "confidence_level": 0.95,
        "n_founder_cells_with_positive_specimens": len(rows),
        "founder_class_median_ci95": _bootstrap_interval(median_boot),
        "specimen_weighted_pooled_ci95": _bootstrap_interval(pooled_boot),
    }


def evaluate_formal_joint_admissibility(
    cells: Sequence[Mapping[str, Any]],
    *,
    smoke_sample: bool = False,
    founder_min_cells: int = 20,
) -> dict[str, Any]:
    """Evaluate frozen core legs plus both frozen T4 estimators for every arm/theta."""
    grouped = _group_cells(cells)
    rows: list[dict[str, Any]] = []
    effective_min = 1 if smoke_sample else int(founder_min_cells)
    for arm_index, arm_id in enumerate(ARM_IDS):
        for theta_index, theta in enumerate(INTERIOR_THETAS):
            cohort = list(grouped.get((arm_id, float(theta)), ()))
            if not cohort:
                rows.append({
                    "arm_id": arm_id,
                    "theta": float(theta),
                    "stratum": STRATUM,
                    "n_cells": 0,
                    "joint_admissible": False,
                    "missing": True,
                })
                continue
            prepared = _prepare_crn_cells_for_evaluate_rung(arm_id, float(theta), cohort)
            core = evaluate_rung(
                float(theta),
                prepared,
                founder_min_cells=effective_min,
                require_kagoshima_balance=False,
                require_crew_exemption_window=not smoke_sample,
                arm_id=arm_id,
                require_clinical_only_predicate=False,
            )
            core = {key: value for key, value in core.items() if key != "_samples"}
            boundary = audit_mizumoto_day31_t4(cohort)
            t4_pass = bool((core.get("t4_evaluation") or {}).get("pass"))
            joint = bool(core.get("admissible")) and t4_pass and bool(boundary.get("boundary_clean"))
            rows.append({
                **core,
                "stratum": STRATUM,
                "t4_boundary_audit": boundary,
                "t4_bootstrap": bootstrap_t4_cis(
                    cohort,
                    arm_index=arm_index,
                    theta_index=theta_index,
                ),
                "joint_admissible": joint,
                "dp_to_gm_transfer_class": TRANSFER_CLASSES[arm_id],
            })
    admissible = [
        {"arm_id": row["arm_id"], "theta": row["theta"], "n_founder": row.get("n_founder")}
        for row in rows
        if row.get("joint_admissible")
    ]
    return {
        "founder_min_cells": effective_min,
        "n_joint_admissible_arm_theta": len(admissible),
        "joint_admissible": admissible,
        "arm_theta_rungs": rows,
    }


def _paired_bootstrap_mean_delta(
    deltas: Sequence[float],
    *,
    salt: int,
    resamples: int = BOOTSTRAP_RESAMPLES,
) -> dict[str, Any]:
    if not deltas:
        return {"mean_delta": None, "ci95": [None, None], "n": 0}
    arr = np.asarray(deltas, dtype=np.float64)
    rng = np.random.default_rng(BOOTSTRAP_SEED + int(salt))
    indices = rng.integers(0, arr.size, size=(int(resamples), arr.size))
    means = arr[indices].mean(axis=1)
    return {
        "mean_delta": float(arr.mean()),
        "ci95": _bootstrap_interval(means),
        "n": int(arr.size),
    }


def _metric_delta_row(
    treatment: Sequence[Mapping[str, Any]],
    reference: Sequence[Mapping[str, Any]],
    metric: str,
    *,
    salt: int,
) -> dict[str, Any]:
    seed_deltas = _paired_metric_deltas_by_seed(
        treatment,
        reference,
        METRIC_EXTRACTORS[metric],
    )
    values = list(seed_deltas.values())
    return {
        "n_paired_seeds": len(values),
        "paired_seed_deltas": seed_deltas,
        "primary_sign_test": paired_binomial_sign_test(values),
        "paired_crn_permutation": paired_sign_flip_permutation_test(values),
        "paired_bootstrap_mean_delta": _paired_bootstrap_mean_delta(values, salt=salt),
    }


def evaluate_paired_contrasts(
    cells: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Evaluate the pre-registered 3x4x3 paired-CRN family with global Holm control."""
    grouped = _group_cells(cells)
    rows: dict[str, dict[str, Any]] = {}
    raw_p: dict[str, float | None] = {}
    salt = 0
    for contrast_id, treatment_arm, reference_arm in CONTRASTS:
        by_theta: dict[str, Any] = {}
        for theta in INTERIOR_THETAS:
            metric_rows: dict[str, Any] = {}
            for metric in CONTRAST_METRICS:
                salt += 1
                metric_rows[metric] = _metric_delta_row(
                    grouped.get((treatment_arm, float(theta)), ()),
                    grouped.get((reference_arm, float(theta)), ()),
                    metric,
                    salt=salt,
                )
                key = f"{_theta_label(float(theta))}|{contrast_id}|{metric}"
                raw_p[key] = metric_rows[metric]["primary_sign_test"]["p_value"]
            by_theta[_theta_label(float(theta))] = {
                "theta": float(theta),
                "metrics": metric_rows,
            }
        rows[contrast_id] = {
            "treatment_arm": treatment_arm,
            "reference_arm": reference_arm,
            "by_theta": by_theta,
        }
    holm = holm_bonferroni_adjust(
        raw_p,
        alpha=0.05,
        family_size=HOLM_FAMILY_SIZE,
        test_basis="exact_two_sided_paired_binomial_sign_test",
    )
    for theta in INTERIOR_THETAS:
        for contrast_id, _treatment, _reference in CONTRASTS:
            for metric in CONTRAST_METRICS:
                key = f"{_theta_label(float(theta))}|{contrast_id}|{metric}"
                rows[contrast_id]["by_theta"][_theta_label(float(theta))]["metrics"][metric][
                    "holm_bonferroni"
                ] = holm[key]
    return rows


def _counter_value(counters: Mapping[str, Any], key: str) -> int:
    return int(counters.get(key) or 0)


def _clinical_capture_rates(scope: Mapping[str, Any]) -> dict[str, Any]:
    counters = scope.get("counters") or {}
    infected_raw = counters.get("severity_infected_eligible") or {}
    confirmed_raw = counters.get("severity_confirmed_eligible_day31") or {}
    infected = {
        "asymptomatic": _counter_value(infected_raw, "asymptomatic"),
        "subclinical": _counter_value(infected_raw, "subclinical"),
        "clinical": sum(_counter_value(infected_raw, key) for key in CLINICAL_SEVERITIES),
    }
    confirmed = {
        "asymptomatic": _counter_value(confirmed_raw, "asymptomatic"),
        "subclinical": _counter_value(confirmed_raw, "subclinical"),
        "clinical": sum(_counter_value(confirmed_raw, key) for key in CLINICAL_SEVERITIES),
    }
    rates = {
        key: (confirmed[key] / infected[key] if infected[key] else None)
        for key in infected
    }
    return {
        "eligible_infections": infected,
        "confirmed_by_day31": confirmed,
        "capture_rates": rates,
        "undetermined_or_not_yet_presenting_infections": _counter_value(
            infected_raw,
            "undetermined_or_not_yet_presenting",
        ),
    }


def _scalar_sum(scope: Mapping[str, Any], metric: str) -> int:
    scalars = scope.get("scalars") or {}
    row = scalars.get(metric) or {}
    return int(row.get("sum") or 0)


def _allocation_diagnostics(scope: Mapping[str, Any], *, arm_id: str) -> dict[str, Any]:
    total = _scalar_sum(scope, "mizumoto_specimens")
    retest = _scalar_sum(scope, "t4_retest_specimens")
    first_positive = _scalar_sum(scope, "t4_unique_positive_agents")
    first_positive_retests = _scalar_sum(scope, "t4_first_positive_retests")
    nonretest = total - retest
    exact_pass_split = bool(ARM_CONTROLS.get(arm_id, {}).get("dp_pass1_never_swabbed_only"))
    return {
        "pre_day31_specimens": total,
        "pass1_never_swabbed_proxy_specimens": nonretest,
        "pass2_retest_proxy_specimens": retest,
        "pass1_never_swabbed_proxy_share": (nonretest / total if total else None),
        "pass2_retest_proxy_share": (retest / total if total else None),
        "pass1_vs_pass2_exact_for_this_arm": exact_pass_split,
        "pass1_never_swabbed_specimens_exact_when_flagged": nonretest if exact_pass_split else None,
        "pass2_retest_specimens_exact_when_flagged": retest if exact_pass_split else None,
        "retest_true_first_positive_share": (
            first_positive_retests / first_positive if first_positive else None
        ),
        "retest_true_first_positive_count": first_positive_retests,
        "unique_first_positive_agents": first_positive,
        "proxy_note": (
            "When dp_pass1_never_swabbed_only is active, the testing campaign reopens zero "
            "retests in Pass 1, so serialized retest status is the exact Pass-1/Pass-2 split. "
            "For the unflagged control reference, retest=True can combine control-arm Pass-1 "
            "new-indication retests with Pass-2 retests and remains a serialized allocation proxy."
        ),
    }


def summarize_swab_allocation(
    artifact_summaries: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Aggregate pre-Day-31 capture and allocation diagnostics by arm/theta."""
    cohorts = aggregate_cohorts(artifact_summaries)
    out: dict[str, Any] = {}
    for label, cohort in sorted(cohorts.items()):
        scope = cohort.get("founder_cells") or {}
        out[label] = {
            "arm_id": cohort.get("arm_id"),
            "theta": cohort.get("theta"),
            "stratum": cohort.get("stratum"),
            "n_cells": cohort.get("n_cells"),
            "n_founder_cells": cohort.get("n_founder_cells"),
            "clinical_capture": _clinical_capture_rates(scope),
            "allocation": _allocation_diagnostics(scope, arm_id=str(cohort.get("arm_id") or "")),
            "positive_retest_clinical_channels": (scope.get("counters") or {}).get(
                "positive_retest_clinical_channels",
                {},
            ),
            "severity_capture_rates_day31": scope.get("severity_capture_rates_day31", {}),
        }
    return out


def evaluate_pass1_ablation(
    cells: Sequence[Mapping[str, Any]],
    artifact_summaries: Sequence[Mapping[str, Any]],
    *,
    design_path: Path | str | None = None,
    smoke_sample: bool = False,
) -> dict[str, Any]:
    """Evaluate formal admissibility, paired contrasts, and allocation diagnostics."""
    resolved_design = Path(design_path) if design_path is not None else _REPO_ROOT / DEFAULT_DESIGN_REL
    if not resolved_design.is_absolute():
        resolved_design = _REPO_ROOT / resolved_design
    design_validation = verify_design(resolved_design, repo_root=_REPO_ROOT)
    completeness = _completeness_report(cells, smoke_sample=smoke_sample)
    scoring = _scoring_sections(
        cells,
        artifact_summaries,
        smoke_sample=smoke_sample,
        scoring_allowed=bool(completeness["complete"]),
    )
    adv123_audit = audit_adv123_cell_telemetry(cells)
    t4_audit = _audit_t4_boundary_evidence(cells)
    valid = bool(
        design_validation["valid"]
        and completeness["complete"]
        and adv123_audit["complete"]
        and t4_audit["boundary_clean"]
        and t4_audit["audit_block_complete"],
    )
    return {
        "schema": "crusher/covid-dp-route-decomp-02b-pass1-ablation/v1",
        "valid": valid,
        "campaign_id": CAMPAIGN_ID,
        "campaign_class": "exploratory_diagnostic",
        "mode": "smoke_sample" if smoke_sample else "full",
        "expected_total_cells": TOTAL_CELLS,
        "n_total_cells": len(cells),
        "theta_selection_performed": False,
        "primary_reporting_lag": "lag_0d",
        "design_validation": {
            "valid": design_validation["valid"],
            "failures": design_validation["failures"],
        },
        "firewall": {
            "held_out_targets_read": False,
            "blocked_targets_scored": [],
            "external_validation_sealed": True,
            "clean": True,
        },
        "inference_hierarchy": {
            "primary": {
                "method": "exact_two_sided_paired_binomial_sign_test",
                "holm_bonferroni_family_size": HOLM_FAMILY_SIZE,
                "family_definition": "3 contrasts x 4 metrics x 3 theta rungs",
            },
            "sensitivity": {
                "methods": ["paired_sign_flip_permutation", "paired_bootstrap_mean_delta"],
            },
        },
        "formal_joint_admissibility": scoring["formal_joint_admissibility"],
        "paired_crn_contrasts": scoring["paired_crn_contrasts"],
        "swab_allocation_diagnostics": scoring["swab_allocation_diagnostics"],
        "adv123_telemetry_audit": adv123_audit,
        "t4_mizumoto_day31_audit": t4_audit,
        "completeness": completeness,
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cells-dir", required=True)
    parser.add_argument("--design", default=DEFAULT_DESIGN_REL)
    parser.add_argument("--out", required=True)
    parser.add_argument(
        "--smoke-sample",
        action="store_true",
        help="Launch Gate Tier 3 contract mode; scientific completeness gates remain reserved for full artifacts.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    cells, artifact_summaries = _iter_projected_cells_and_summaries(Path(args.cells_dir))
    result = evaluate_pass1_ablation(
        cells,
        artifact_summaries,
        design_path=args.design,
        smoke_sample=bool(args.smoke_sample),
    )
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE {out} ({result['n_total_cells']} cells, mode={result['mode']})")
    return 0 if result["valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())

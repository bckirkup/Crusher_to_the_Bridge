"""Bounded supercritical post-ADV-014 norovirus CRN axis-screen harness (ADV-041, ADV-091).

Evaluates mechanistic leverage across candidate norovirus transmission axes under a
genuinely supercritical baseline operating point (default ``classic_cruise_1900``,
``dose_adjustment = 6.57``, ``explicit_seeds = 5``, ``168`` hourly epochs) using
Common Random Numbers (CRN) across ``N >= 20`` paired seeds per arm.

Enforces fail-closed ADV-041 / ADV-048 gates:
  - ``N >= 20`` unique seeds per arm (bounded diagnostic cap ``<= 64``; never a
    production sweep).
  - Exact 1:1 CRN seed pairing between baseline and every perturbed axis rung.
  - Empirically supercritical baseline (at least one VSP posting and median
    ``Lambda_total >= 50.0`` expected acquisitions).
  - Live-axis effect threshold ``|Delta Lambda| >= 2.0`` expected acquisitions.
  - Monotone directional resolution ``resolution_on_expected_infections >= 0.80``
    across paired seeds and ordered multi-rung sweeps.
  - Strict ADV-048 moratorium enforcement (rejects ``covid.H5``, ``greg_mortimer``,
    and Isakbaeva Day-5 cabinmate OR scoring).
"""

from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable, Sequence

import numpy as np

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

SCHEMA_VERSION = "crusher/adv041-supercritical-axis-screen/v1"

MIN_SEEDS_PER_ARM = 20
MAX_BOUNDED_SEEDS_PER_ARM = 24
DEFAULT_SEED_START = 9101
DEFAULT_HULL = "classic_cruise_1900"
DEFAULT_PATHOGEN = "norovirus"
DEFAULT_BASELINE_DOSE_ADJ = 6.57
DEFAULT_EXPLICIT_SEEDS = 5
DEFAULT_VOYAGE_EPOCHS = 168

MIN_ABS_DELTA_LAMBDA = 2.0
MIN_MONOTONE_RUNG_FRACTION = 0.80
MIN_SUPERCRITICAL_BASELINE_MEDIAN_LAMBDA = 50.0
MIN_SUPERCRITICAL_BASELINE_VSP_POSTS = 1

FORBIDDEN_HULL_TOKENS = frozenset({"greg_mortimer", "greg-mortimer", "mortimer"})
FORBIDDEN_PATHOGEN_TOKENS = frozenset({"covid.h5", "covid_h5", "h5"})
FORBIDDEN_METRIC_TOKENS = frozenset({"isakbaeva_day5_cabinmate_or", "day5_cabinmate_or"})

RETIRED_DEAD_AXES: tuple[str, ...] = (
    "transmission.cabin_sleep_plume_share",
    "transmission.exposure_cap.enabled",
    "transmission.exposure_cap.include_fixed_rings",
)


@dataclass(frozen=True)
class AxisRungSpec:
    """Single perturbation rung for one candidate mechanistic axis."""

    axis_id: str
    parameter_path: str
    baseline_value: Any
    perturbed_value: Any
    expected_sign: int  # +1 increases Lambda_total, -1 decreases Lambda_total, 0 retired/null
    rung_order: int = 1
    retired: bool = False


@dataclass(frozen=True)
class SeedRunOutcome:
    """Per-seed outcome from one voyage evaluation."""

    seed: int
    lambda_total: float
    vsp_posted: bool
    ever_infected: int = 0
    channel_reconciliation_ok: bool = True


AxisEvaluator = Callable[[AxisRungSpec | None, Sequence[int], dict[str, Any]], list[SeedRunOutcome]]


CANONICAL_SUPERCRITICAL_AXES: tuple[AxisRungSpec, ...] = (
    AxisRungSpec(
        axis_id="dose_adjustment_down",
        parameter_path="dose_adjustment",
        baseline_value=6.57,
        perturbed_value=6.07,
        expected_sign=1,
        rung_order=1,
    ),
    AxisRungSpec(
        axis_id="dose_adjustment_up",
        parameter_path="dose_adjustment",
        baseline_value=6.57,
        perturbed_value=7.07,
        expected_sign=-1,
        rung_order=2,
    ),
    AxisRungSpec(
        axis_id="sanitary_visit_mode_dwell",
        parameter_path="transmission.sanitary_visit_mode",
        baseline_value="none",
        perturbed_value="dwell_weighted",
        expected_sign=1,
        rung_order=1,
    ),
    AxisRungSpec(
        axis_id="symptom_withdrawal_disabled",
        parameter_path="symptom_withdrawal.enabled",
        baseline_value=True,
        perturbed_value=False,
        expected_sign=1,
        rung_order=1,
    ),
    AxisRungSpec(
        axis_id="high_touch_area_scale_2x",
        parameter_path="transmission.high_touch_area_scale",
        baseline_value=1.0,
        perturbed_value=2.0,
        expected_sign=1,
        rung_order=1,
    ),
    AxisRungSpec(
        axis_id="fomite_touch_share_areal",
        parameter_path="transmission.fomite_touch_share",
        baseline_value="declared",
        perturbed_value="areal",
        expected_sign=1,
        rung_order=1,
    ),
    AxisRungSpec(
        axis_id="service_responder_uniform",
        parameter_path="caregiver.service.service_responder_mode",
        baseline_value="section",
        perturbed_value="uniform",
        expected_sign=1,
        rung_order=1,
    ),
    AxisRungSpec(
        axis_id="crew_duty_exclusion_disabled",
        parameter_path="crew_duty_exclusion.enabled",
        baseline_value=True,
        perturbed_value=False,
        expected_sign=1,
        rung_order=1,
    ),
)


def default_crn_seeds(n_seeds: int = MIN_SEEDS_PER_ARM, start_seed: int = DEFAULT_SEED_START) -> list[int]:
    """Deterministic unique CRN seed sequence of length ``n_seeds``."""
    validate_seed_list(list(range(start_seed, start_seed + n_seeds)))
    return list(range(start_seed, start_seed + n_seeds))


def validate_moratorium_compliance(
    *,
    hull: str,
    pathogen: str,
    scored_metrics: Sequence[str] = (),
) -> None:
    """Enforce ADV-048 scientific-law moratorium boundaries fail-closed."""
    hull_norm = str(hull).strip().lower()
    pathogen_norm = str(pathogen).strip().lower()
    if any(tok in hull_norm for tok in FORBIDDEN_HULL_TOKENS):
        raise ValueError(f"ADV-048 moratorium violation: forbidden hull {hull!r}")
    if any(tok in pathogen_norm for tok in FORBIDDEN_PATHOGEN_TOKENS):
        raise ValueError(f"ADV-048 moratorium violation: forbidden pathogen {pathogen!r}")
    for metric in scored_metrics:
        metric_norm = str(metric).strip().lower()
        if any(tok in metric_norm for tok in FORBIDDEN_METRIC_TOKENS):
            raise ValueError(f"ADV-048 moratorium violation: forbidden scored metric {metric!r}")


def validate_seed_list(seeds: Sequence[int]) -> list[int]:
    """Validate bounded supercritical CRN seed count (``20 <= N <= 64``) and uniqueness."""
    seed_list = [int(s) for s in seeds]
    if len(seed_list) < MIN_SEEDS_PER_ARM:
        raise ValueError(
            f"ADV-041 requires N >= {MIN_SEEDS_PER_ARM} CRN seeds per arm; got {len(seed_list)}"
        )
    if len(seed_list) > MAX_BOUNDED_SEEDS_PER_ARM:
        raise ValueError(
            f"ADV-048 bounded screen cap is N <= {MAX_BOUNDED_SEEDS_PER_ARM} seeds per arm; "
            f"got {len(seed_list)}"
        )
    if len(set(seed_list)) != len(seed_list):
        raise ValueError("CRN seed list must contain strictly unique integer seeds")
    return seed_list


def _outcomes_by_seed(outcomes: Sequence[SeedRunOutcome], label: str) -> dict[int, SeedRunOutcome]:
    by_seed: dict[int, SeedRunOutcome] = {}
    for item in outcomes:
        if item.seed in by_seed:
            raise ValueError(f"Duplicate seed {item.seed} in {label} outcomes")
        if not math.isfinite(float(item.lambda_total)) or float(item.lambda_total) < 0.0:
            raise ValueError(f"Non-finite or negative lambda_total for {label} seed {item.seed}")
        by_seed[int(item.seed)] = item
    return by_seed


def evaluate_baseline_supercritical(
    baseline_outcomes: Sequence[SeedRunOutcome],
    expected_seeds: Sequence[int],
) -> dict[str, Any]:
    """Summarize baseline cohort and verify empirical supercriticality."""
    seeds = validate_seed_list(expected_seeds)
    by_seed = _outcomes_by_seed(baseline_outcomes, "baseline")
    exact_seed_match = set(by_seed.keys()) == set(seeds)
    lambdas = [float(by_seed[s].lambda_total) for s in seeds if s in by_seed]
    vsp_posts = sum(1 for s in seeds if s in by_seed and bool(by_seed[s].vsp_posted))
    recon_all = all(bool(by_seed[s].channel_reconciliation_ok) for s in seeds if s in by_seed)
    median_lambda = float(statistics.median(lambdas)) if lambdas else 0.0
    mean_lambda = float(statistics.fmean(lambdas)) if lambdas else 0.0
    is_supercritical = bool(
        exact_seed_match
        and len(lambdas) >= MIN_SEEDS_PER_ARM
        and vsp_posts >= MIN_SUPERCRITICAL_BASELINE_VSP_POSTS
        and median_lambda >= MIN_SUPERCRITICAL_BASELINE_MEDIAN_LAMBDA
    )
    return {
        "n_seeds": len(lambdas),
        "crn_seed_match": exact_seed_match,
        "vsp_posted_count": int(vsp_posts),
        "vsp_posted_rate": round(vsp_posts / max(1, len(lambdas)), 6),
        "mean_lambda_total": round(mean_lambda, 6),
        "median_lambda_total": round(median_lambda, 6),
        "min_lambda_total": round(min(lambdas), 6) if lambdas else 0.0,
        "max_lambda_total": round(max(lambdas), 6) if lambdas else 0.0,
        "all_channel_reconciled": recon_all,
        "is_supercritical": is_supercritical,
    }


def _monotone_resolution(deltas: np.ndarray, abs_deltas: np.ndarray, expected_sign: int) -> float:
    if expected_sign > 0:
        hits = int(np.sum(deltas > 0.0))
    elif expected_sign < 0:
        hits = int(np.sum(deltas < 0.0))
    else:
        hits = int(np.sum(abs_deltas <= 1e-12))
    return float(hits / int(deltas.size))


def _classify_axis_verdict(
    *,
    is_retired: bool,
    max_abs: float,
    delta_gate: bool,
    monotone_gate: bool,
) -> str:
    if is_retired:
        return "RETIRED_DEAD_L0" if max_abs <= 1e-12 else "RETIRED_AXIS_NONZERO_ANOMALY"
    if delta_gate and monotone_gate:
        return "LIVE_SUPERCRITICAL_RESOLVED"
    if delta_gate:
        return "LIVE_NON_MONOTONE"
    return "SUB_THRESHOLD"


def _moratorium_check_ok(config: dict[str, Any]) -> bool:
    try:
        validate_moratorium_compliance(
            hull=str(config.get("hull", "")),
            pathogen=str(config.get("pathogen", "")),
            scored_metrics=config.get("scored_metrics", ()),
        )
    except ValueError:
        return False
    return True


def _live_axis_delta_ok(axis: dict[str, Any]) -> bool:
    return bool(
        axis.get("delta_lambda_gate_met") is True
        and abs(float(axis.get("mean_delta_lambda", 0.0))) >= MIN_ABS_DELTA_LAMBDA
    )


def _live_axis_monotone_ok(axis: dict[str, Any]) -> bool:
    return bool(
        axis.get("monotone_resolution_gate_met") is True
        and float(axis.get("resolution_on_expected_infections", 0.0)) >= MIN_MONOTONE_RUNG_FRACTION
    )


def _retired_axis_clean_ok(axis: dict[str, Any]) -> bool:
    return bool(
        axis.get("verdict") == "RETIRED_DEAD_L0"
        and float(axis.get("max_abs_delta_lambda", 1.0)) <= 1e-12
    )


def evaluate_axis_crn_pairs(
    spec: AxisRungSpec,
    baseline_outcomes: Sequence[SeedRunOutcome],
    perturbed_outcomes: Sequence[SeedRunOutcome],
    expected_seeds: Sequence[int],
) -> dict[str, Any]:
    """Compute exact paired CRN Delta-Lambda and monotone resolution metrics for one axis rung."""
    seeds = validate_seed_list(expected_seeds)
    base_map = _outcomes_by_seed(baseline_outcomes, "baseline")
    pert_map = _outcomes_by_seed(perturbed_outcomes, spec.axis_id)
    crn_paired = (set(base_map.keys()) == set(seeds)) and (set(pert_map.keys()) == set(seeds))
    if not crn_paired:
        missing_base = sorted(set(seeds) - set(base_map.keys()))
        missing_pert = sorted(set(seeds) - set(pert_map.keys()))
        return {
            "axis_id": spec.axis_id,
            "parameter_path": spec.parameter_path,
            "retired": spec.retired or (spec.parameter_path in RETIRED_DEAD_AXES),
            "expected_sign": spec.expected_sign,
            "n_paired_seeds": 0,
            "crn_paired": False,
            "missing_baseline_seeds": missing_base,
            "missing_perturbed_seeds": missing_pert,
            "mean_delta_lambda": math.nan,
            "median_delta_lambda": math.nan,
            "mean_abs_delta_lambda": math.nan,
            "max_abs_delta_lambda": math.nan,
            "resolution_on_expected_infections": 0.0,
            "seeds_ge_delta_lambda_threshold": 0,
            "delta_lambda_gate_met": False,
            "monotone_resolution_gate_met": False,
            "verdict": "INVALID_UNPAIRED",
        }

    deltas = np.array(
        [float(pert_map[s].lambda_total) - float(base_map[s].lambda_total) for s in seeds],
        dtype=float,
    )
    abs_deltas = np.abs(deltas)
    n_pairs = int(deltas.size)
    mean_delta = float(np.mean(deltas))
    median_delta = float(np.median(deltas))
    mean_abs = float(np.mean(abs_deltas))
    max_abs = float(np.max(abs_deltas))
    se_delta = float(np.std(deltas, ddof=1) / math.sqrt(n_pairs)) if n_pairs > 1 else 0.0
    ci95_half = 1.96 * se_delta
    n_above = int(np.sum(abs_deltas >= MIN_ABS_DELTA_LAMBDA))
    pert_vsp = sum(1 for s in seeds if bool(pert_map[s].vsp_posted))
    is_retired = bool(spec.retired or (spec.parameter_path in RETIRED_DEAD_AXES))

    resolution = _monotone_resolution(deltas, abs_deltas, spec.expected_sign)
    delta_gate = bool(
        abs(mean_delta) >= MIN_ABS_DELTA_LAMBDA
        and mean_abs >= MIN_ABS_DELTA_LAMBDA
    )
    monotone_gate = bool(resolution >= MIN_MONOTONE_RUNG_FRACTION)
    verdict = _classify_axis_verdict(
        is_retired=is_retired,
        max_abs=max_abs,
        delta_gate=delta_gate,
        monotone_gate=monotone_gate,
    )

    return {
        "axis_id": spec.axis_id,
        "parameter_path": spec.parameter_path,
        "baseline_value": spec.baseline_value,
        "perturbed_value": spec.perturbed_value,
        "expected_sign": spec.expected_sign,
        "rung_order": spec.rung_order,
        "retired": is_retired,
        "n_paired_seeds": n_pairs,
        "crn_paired": True,
        "mean_delta_lambda": round(mean_delta, 6),
        "median_delta_lambda": round(median_delta, 6),
        "mean_abs_delta_lambda": round(mean_abs, 6),
        "max_abs_delta_lambda": round(max_abs, 6),
        "paired_se": round(se_delta, 6),
        "paired_ci95_low": round(mean_delta - ci95_half, 6),
        "paired_ci95_high": round(mean_delta + ci95_half, 6),
        "seeds_ge_delta_lambda_threshold": n_above,
        "frac_ge_delta_lambda_threshold": round(n_above / n_pairs, 6),
        "perturbed_vsp_posted_count": int(pert_vsp),
        "resolution_on_expected_infections": round(resolution, 6),
        "delta_lambda_gate_met": delta_gate,
        "monotone_resolution_gate_met": monotone_gate,
        "verdict": verdict,
    }


def screen_checks(receipt: dict[str, Any]) -> dict[str, bool]:
    """Fail-closed ADV-041 / ADV-048 gate verification on a supercritical axis-screen receipt."""
    config = receipt.get("config") if isinstance(receipt.get("config"), dict) else {}
    baseline = receipt.get("baseline") if isinstance(receipt.get("baseline"), dict) else {}
    raw_axes = receipt.get("axes") if isinstance(receipt.get("axes"), list) else []
    axes = [a for a in raw_axes if isinstance(a, dict)]
    seeds = config.get("seeds") if isinstance(config.get("seeds"), list) else []

    seed_count_ok = (
        MIN_SEEDS_PER_ARM <= len(seeds) <= MAX_BOUNDED_SEEDS_PER_ARM
        and len(set(seeds)) == len(seeds)
    )
    baseline_supercritical = bool(
        baseline.get("is_supercritical") is True
        and baseline.get("crn_seed_match") is True
        and int(baseline.get("vsp_posted_count", 0)) >= MIN_SUPERCRITICAL_BASELINE_VSP_POSTS
        and float(baseline.get("median_lambda_total", 0.0)) >= MIN_SUPERCRITICAL_BASELINE_MEDIAN_LAMBDA
    )
    crn_ok = (
        baseline.get("crn_seed_match") is True
        and len(axes) == len(raw_axes)
        and bool(axes)
        and all(a.get("crn_paired") is True and int(a.get("n_paired_seeds", 0)) == len(seeds) for a in axes)
    )
    live_axes = [a for a in axes if not a.get("retired")]
    retired_axes = [a for a in axes if a.get("retired")]

    return {
        "seed_count_at_least_20": seed_count_ok,
        "crn_pairing_exact": crn_ok,
        "baseline_supercritical": baseline_supercritical,
        "moratorium_compliant": _moratorium_check_ok(config),
        "live_axes_delta_lambda_at_least_2": bool(live_axes) and all(_live_axis_delta_ok(a) for a in live_axes),
        "live_axes_monotone_resolution_at_least_0_80": (
            bool(live_axes) and all(_live_axis_monotone_ok(a) for a in live_axes)
        ),
        "retired_dead_axes_excluded_from_live": (
            all(_retired_axis_clean_ok(a) for a in retired_axes)
            and all(a.get("parameter_path") not in RETIRED_DEAD_AXES for a in live_axes)
        ),
    }


def validate_axis_baseline_consistency(
    axes: Sequence[AxisRungSpec],
    baseline_dose_adj: float,
) -> None:
    """Reject dose_adjustment axis specs whose baseline conflicts with ``baseline_dose_adj``."""
    for spec in axes:
        if spec.parameter_path == "dose_adjustment" and not math.isclose(
            float(spec.baseline_value), float(baseline_dose_adj), rel_tol=0.0, abs_tol=1e-9
        ):
            raise ValueError(
                f"Baseline conflict on axis {spec.axis_id!r}: axis baseline_value="
                f"{spec.baseline_value} disagrees with config baseline_dose_adj={baseline_dose_adj}"
            )


def build_wave3_execution_manifest(
    *,
    seeds: Sequence[int] | None = None,
    axes: Sequence[AxisRungSpec] = CANONICAL_SUPERCRITICAL_AXES,
    hull: str = DEFAULT_HULL,
    pathogen: str = DEFAULT_PATHOGEN,
    baseline_dose_adj: float = DEFAULT_BASELINE_DOSE_ADJ,
    explicit_seeds: int = DEFAULT_EXPLICIT_SEEDS,
    voyage_epochs: int = DEFAULT_VOYAGE_EPOCHS,
) -> dict[str, Any]:
    """Generate a dry-run Wave-3 CRN execution manifest without running simulations."""
    validate_moratorium_compliance(hull=hull, pathogen=pathogen)
    validate_axis_baseline_consistency(axes, baseline_dose_adj)
    seed_list = validate_seed_list(seeds if seeds is not None else default_crn_seeds())
    return {
        "schema": SCHEMA_VERSION,
        "mode": "dry_run_manifest",
        "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "config": {
            "hull": hull,
            "pathogen": pathogen,
            "baseline_dose_adj": float(baseline_dose_adj),
            "explicit_seeds": int(explicit_seeds),
            "voyage_epochs": int(voyage_epochs),
            "seeds": seed_list,
            "n_seeds": len(seed_list),
            "crn_paired": True,
            "wearable_monitoring_enabled": False,
            "diagnostic_cascade_enabled": False,
            "retired_dead_axes": list(RETIRED_DEAD_AXES),
        },
        "gates": {
            "min_seeds_per_arm": MIN_SEEDS_PER_ARM,
            "max_bounded_seeds_per_arm": MAX_BOUNDED_SEEDS_PER_ARM,
            "min_abs_delta_lambda": MIN_ABS_DELTA_LAMBDA,
            "min_monotone_rung_fraction": MIN_MONOTONE_RUNG_FRACTION,
            "min_supercritical_baseline_median_lambda": MIN_SUPERCRITICAL_BASELINE_MEDIAN_LAMBDA,
            "min_supercritical_baseline_vsp_posts": MIN_SUPERCRITICAL_BASELINE_VSP_POSTS,
        },
        "axes": [asdict(a) for a in axes],
        "total_planned_runs": len(seed_list) * (1 + len(axes)),
    }


def run_supercritical_axis_screen(
    evaluator: AxisEvaluator,
    *,
    seeds: Sequence[int] | None = None,
    axes: Sequence[AxisRungSpec] = CANONICAL_SUPERCRITICAL_AXES,
    hull: str = DEFAULT_HULL,
    pathogen: str = DEFAULT_PATHOGEN,
    baseline_dose_adj: float = DEFAULT_BASELINE_DOSE_ADJ,
    explicit_seeds: int = DEFAULT_EXPLICIT_SEEDS,
    voyage_epochs: int = DEFAULT_VOYAGE_EPOCHS,
    scored_metrics: Sequence[str] = (),
) -> dict[str, Any]:
    """Execute bounded supercritical CRN axis screen via ``evaluator`` and score all ADV-041 gates."""
    validate_moratorium_compliance(
        hull=hull, pathogen=pathogen, scored_metrics=scored_metrics
    )
    validate_axis_baseline_consistency(axes, baseline_dose_adj)
    seed_list = validate_seed_list(seeds if seeds is not None else default_crn_seeds())
    run_cfg = {
        "hull": hull,
        "pathogen": pathogen,
        "baseline_dose_adj": float(baseline_dose_adj),
        "explicit_seeds": int(explicit_seeds),
        "voyage_epochs": int(voyage_epochs),
        "seeds": seed_list,
        "scored_metrics": list(scored_metrics),
        "wearable_monitoring_enabled": False,
        "diagnostic_cascade_enabled": False,
    }
    baseline_outcomes = evaluator(None, seed_list, run_cfg)
    baseline_summary = evaluate_baseline_supercritical(baseline_outcomes, seed_list)

    axis_results: list[dict[str, Any]] = []
    for spec in axes:
        pert_outcomes = evaluator(spec, seed_list, run_cfg)
        axis_results.append(
            evaluate_axis_crn_pairs(spec, baseline_outcomes, pert_outcomes, seed_list)
        )

    receipt: dict[str, Any] = {
        "schema": SCHEMA_VERSION,
        "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "config": run_cfg,
        "gates": {
            "min_seeds_per_arm": MIN_SEEDS_PER_ARM,
            "min_abs_delta_lambda": MIN_ABS_DELTA_LAMBDA,
            "min_monotone_rung_fraction": MIN_MONOTONE_RUNG_FRACTION,
            "min_supercritical_baseline_median_lambda": MIN_SUPERCRITICAL_BASELINE_MEDIAN_LAMBDA,
            "min_supercritical_baseline_vsp_posts": MIN_SUPERCRITICAL_BASELINE_VSP_POSTS,
        },
        "baseline": baseline_summary,
        "axes": axis_results,
    }
    checks = screen_checks(receipt)
    receipt["checks"] = checks
    receipt["valid"] = all(checks.values())
    return receipt


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", default=".adv041-supercritical-axis-screen")
    parser.add_argument("--hull", default=DEFAULT_HULL)
    parser.add_argument("--pathogen", default=DEFAULT_PATHOGEN)
    parser.add_argument("--baseline-dose-adj", type=float, default=DEFAULT_BASELINE_DOSE_ADJ)
    parser.add_argument("--n-seeds", type=int, default=MIN_SEEDS_PER_ARM)
    parser.add_argument("--start-seed", type=int, default=DEFAULT_SEED_START)
    parser.add_argument("--explicit-seeds", type=int, default=DEFAULT_EXPLICIT_SEEDS)
    parser.add_argument("--voyage-epochs", type=int, default=DEFAULT_VOYAGE_EPOCHS)
    parser.add_argument(
        "--dry-run-manifest",
        action="store_true",
        help="Emit the Wave-3 execution manifest JSON without running simulations.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    seeds = default_crn_seeds(n_seeds=args.n_seeds, start_seed=args.start_seed)
    manifest = build_wave3_execution_manifest(
        seeds=seeds,
        hull=args.hull,
        pathogen=args.pathogen,
        baseline_dose_adj=args.baseline_dose_adj,
        explicit_seeds=args.explicit_seeds,
        voyage_epochs=args.voyage_epochs,
    )
    resolved = os.path.realpath(args.out_dir)
    base_dir = os.path.realpath(os.getcwd())
    base_prefix = base_dir if base_dir.endswith(os.sep) else base_dir + os.sep
    if resolved != base_dir and not resolved.startswith(base_prefix):
        raise ValueError(f"path {args.out_dir!r} is outside the invocation directory")
    out_dir = Path(resolved)
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = out_dir / "adv041_supercritical_axis_screen_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"manifest": str(manifest_path), "total_planned_runs": manifest["total_planned_runs"]}))
    if not args.dry_run_manifest:
        print(
            "Wave-3 simulation execution requires an AWS Batch evaluator; "
            "re-run with --dry-run-manifest locally or invoke run_supercritical_axis_screen().",
            file=sys.stderr,
        )
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

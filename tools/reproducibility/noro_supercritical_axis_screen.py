"""Bounded supercritical post-ADV-014 norovirus CRN axis-screen harness (ADV-041, ADV-091).

Evaluates mechanistic leverage across candidate norovirus transmission axes under a
genuinely supercritical baseline operating point (default ``classic_cruise_1900``,
``dose_adjustment = 6.57``, ``explicit_seeds = 5``, ``168`` hourly epochs) using
Common Random Numbers (CRN) across ``N >= 20`` paired seeds per arm.

Enforces fail-closed ADV-041 / ADV-048 gates:
  - ``N >= 20`` unique seeds per arm (bounded diagnostic cap ``<= 24``; never a
    production sweep).
  - Exact 1:1 CRN seed pairing between baseline and every perturbed axis rung.
  - Empirically supercritical baseline (at least one VSP posting and median
    ``Lambda_total >= 50.0`` summed final challenge probability).
  - Live-axis effect threshold ``|Delta Lambda| >= 2.0`` summed challenge
    probability units.
  - Paired mean 95% Student-t CI directional resolution strictly on the
    physics-verified ``expected_sign`` side of zero (ADV-104; replaces the
    legacy per-seed ``>= 0.80`` CRN sign-concordance gate, which conflated
    supercritical branching trajectory crossings with directional failure;
    ``resolution_on_expected_infections`` is retained as an informational
    diagnostic only).
  - Dormant sanitary mode guard (ADV-104): rejects perturbations to dormant
    or unknown ``transmission.sanitary_visit_mode`` values and refuses
    secondary sanitary sub-parameter screening while baseline sanitary mode
    is dormant (``"none"``).
  - Strict ADV-048 moratorium enforcement (rejects ``covid.H5``, ``covid.T3``,
    ``greg_mortimer``, and Isakbaeva Day-5 cabinmate OR scoring).
"""

from __future__ import annotations

import argparse
import hashlib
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
from scipy import stats as scipy_stats

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

LEGACY_SCHEMA_VERSION_V1 = "crusher/adv041-supercritical-axis-screen/v1"
SCHEMA_VERSION = "crusher/adv041-supercritical-axis-screen/v2"
LEGACY_ARTIFACT_SCHEMA_VERSION_V1 = "crusher/adv041-seed-axis-bundle/v1"
ARTIFACT_SCHEMA_VERSION = "crusher/adv041-seed-axis-bundle/v2"
SCORING_CONTRACT_V1 = "v1"
SCORING_CONTRACT_V2 = "v2"
VALID_SCORING_CONTRACTS = frozenset({SCORING_CONTRACT_V1, SCORING_CONTRACT_V2})
CAMPAIGN_NAME = "noro_adv041_supercritical_axis_screen"

MIN_SEEDS_PER_ARM = 20
MAX_BOUNDED_SEEDS_PER_ARM = 24
DEFAULT_SEED_START = 9101
DEFAULT_HULL = "classic_cruise_1900"
DEFAULT_PATHOGEN = "norovirus"
DEFAULT_PATHOGEN_ID = "norwalk_gi"
DOSE_ADJUSTMENT_PARAMETER_PATH = f"{DEFAULT_PATHOGEN_ID}.dose_adjustment"
DEFAULT_PATHOGEN_BUNDLE = "norwalk_only"
DEFAULT_BASELINE_DOSE_ADJ = 6.57
DEFAULT_DOSE_ADJ_REFERENCE = 7.57
DEFAULT_EXPLICIT_SEEDS = 5
DEFAULT_VOYAGE_EPOCHS = 168
CANONICAL_AXIS_COUNT = 8
ADV041_CRN_SEEDS = tuple(range(DEFAULT_SEED_START, DEFAULT_SEED_START + MIN_SEEDS_PER_ARM))
ADV041_BATCH_CHILD_COUNT = len(ADV041_CRN_SEEDS)
ADV041_VOYAGE_EVALUATION_COUNT = ADV041_BATCH_CHILD_COUNT * (1 + CANONICAL_AXIS_COUNT)

MIN_ABS_DELTA_LAMBDA = 2.0
PAIRED_CI95_LEVEL = 0.95
MIN_MONOTONE_RUNG_FRACTION = 0.80  # Legacy diagnostic reference only (ADV-104)
MIN_SUPERCRITICAL_BASELINE_MEDIAN_LAMBDA = 50.0
MIN_SUPERCRITICAL_BASELINE_VSP_POSTS = 1

DORMANT_SANITARY_VISIT_MODES: frozenset[str] = frozenset({"none"})
ACTIVE_SANITARY_VISIT_MODES: frozenset[str] = frozenset({"dwell_weighted"})
VALID_SANITARY_VISIT_MODES: frozenset[str] = (
    DORMANT_SANITARY_VISIT_MODES | ACTIVE_SANITARY_VISIT_MODES
)

FORBIDDEN_HULL_TOKENS = frozenset({"greg_mortimer", "greg-mortimer", "mortimer"})
FORBIDDEN_PATHOGEN_TOKENS = frozenset({"covid.h5", "covid_h5", "h5", "covid.t3", "covid_t3"})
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
        parameter_path=DOSE_ADJUSTMENT_PARAMETER_PATH,
        baseline_value=6.57,
        perturbed_value=6.07,
        expected_sign=1,
        rung_order=1,
    ),
    AxisRungSpec(
        axis_id="dose_adjustment_up",
        parameter_path=DOSE_ADJUSTMENT_PARAMETER_PATH,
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
        expected_sign=-1,  # 2x area halves surface concentration m/A across all zone classes (ADV-104)
        rung_order=1,
    ),
    AxisRungSpec(
        axis_id="fomite_touch_share_areal",
        parameter_path="transmission.fomite_touch_share",
        baseline_value="declared",
        perturbed_value="areal",
        expected_sign=-1,  # Areal shares minimize sum(w_c^2/A_c) = 1/A_total by Cauchy-Schwarz (ADV-104)
        rung_order=1,
    ),
    AxisRungSpec(
        axis_id="service_responder_uniform",
        parameter_path="transmission.caregiver.service.service_responder_mode",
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


LAMBDA_DEFINITION = {
    "schema": "crusher/adv041-lambda-total/v1",
    "pathogen_id": DEFAULT_PATHOGEN_ID,
    "estimand": "summed_final_challenge_probability_before_infection_draw",
    "definition": (
        "Sum over eligible norwalk_gi infection challenges of the final "
        "per-challenge infection probability after protection, dose-adjustment "
        "scaling, susceptibility/frailty, cooperative-hazard terms where "
        "applicable, and secretor penetrance, evaluated before the RNG "
        "infection draw."
    ),
    "eligibility": (
        "Only challenges that reach the existing RNG infection draw are "
        "accumulated. Challenges skipped because protection is complete or "
        "superinfection is closed contribute zero and are not accumulated."
    ),
    "interpretation": (
        "A summed challenge hazard/probability diagnostic, not a literal "
        "expected count of realized acquisitions after absorbing-state "
        "censoring."
    ),
}

CANONICAL_RESOLVED_CONFIG_BASELINE = {
    DOSE_ADJUSTMENT_PARAMETER_PATH: DEFAULT_BASELINE_DOSE_ADJ,
    "norwalk_gi.dose_adjustment_reference": DEFAULT_DOSE_ADJ_REFERENCE,
    "transmission.sanitary_visit_mode": "none",
    "symptom_withdrawal.enabled": True,
    "transmission.high_touch_area_scale": 1.0,
    "transmission.fomite_touch_share": "declared",
    "transmission.caregiver.service.service_responder_mode": "section",
    "crew_duty_exclusion.enabled": True,
    "initiation.boarding.enabled": False,
    "transmission.common_source.provisioned_source.prevalence_scale": 0.0,
    "wearable_monitoring.enabled": False,
    "diagnostic_cascade.enabled": False,
}

HOST_PAIRING_FIELDS = (
    "cpu_architecture",
    "cpu_model",
    "cpu_flags_normalized_sorted_sha256",
    "instance_type",
    "worker_process_id",
)
BATCH_PAIRING_FIELDS = ("job_id", "job_attempt", "array_index")


def lambda_definition() -> dict[str, str]:
    """Canonical machine-readable ``Lambda_total`` estimand definition."""
    return dict(LAMBDA_DEFINITION)


def is_dose_adjustment_path(parameter_path: str) -> bool:
    """Return true for legacy and fully qualified dose-adjustment axis paths."""
    path = str(parameter_path)
    return path == "dose_adjustment" or path.endswith(".dose_adjustment")


def axis_override_channel(axis_spec: AxisRungSpec | None) -> str:
    """Execution channel used to apply one canonical axis."""
    if axis_spec is None:
        return "baseline"
    if is_dose_adjustment_path(axis_spec.parameter_path):
        return "pathogen_overrides"
    return "config_overrides"


def validate_canonical_axis_sequence(
    axes: Sequence[AxisRungSpec] = CANONICAL_SUPERCRITICAL_AXES,
) -> list[AxisRungSpec]:
    """Fail closed unless the reducer receives the exact canonical 8-axis sequence."""
    axis_list = list(axes)
    if len(axis_list) != CANONICAL_AXIS_COUNT:
        raise ValueError(f"ADV-041 requires exactly {CANONICAL_AXIS_COUNT} axes")
    canonical = list(CANONICAL_SUPERCRITICAL_AXES)
    if any(axis_list[i] != canonical[i] for i in range(CANONICAL_AXIS_COUNT)):
        raise ValueError("ADV-041 axis sequence differs from the canonical frozen axes")
    return axis_list


def expected_resolved_config_values(
    axis_spec: AxisRungSpec | None,
) -> dict[str, Any]:
    """Exact frozen resolved values expected in one rung's execution witness."""
    values = dict(CANONICAL_RESOLVED_CONFIG_BASELINE)
    if axis_spec is not None:
        values[axis_spec.parameter_path] = axis_spec.perturbed_value
    return values


def canonical_json_sha256(value: Any) -> str:
    """Stable digest for pairing material and artifact identity checks."""
    payload = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def host_pairing_material(host: dict[str, Any], batch: dict[str, Any]) -> dict[str, Any]:
    """CPU/Batch identity fields that must be invariant across one seed bundle."""
    material = {f"host.{key}": host.get(key) for key in HOST_PAIRING_FIELDS}
    material.update({f"batch.{key}": batch.get(key) for key in BATCH_PAIRING_FIELDS})
    return material


def host_pairing_key_sha256(host: dict[str, Any], batch: dict[str, Any]) -> str:
    """Canonical digest of one voyage's same-host CRN pairing material."""
    return canonical_json_sha256(host_pairing_material(host, batch))


def scalar_matches(expected: Any, actual: Any) -> bool:
    """Exact witness equality with a narrow floating-point tolerance."""
    if isinstance(expected, bool) or isinstance(actual, bool):
        return type(expected) is bool and type(actual) is bool and expected == actual
    numeric = (int, float)
    if (
        isinstance(expected, numeric)
        and isinstance(actual, numeric)
        and not isinstance(expected, bool)
        and not isinstance(actual, bool)
    ):
        return math.isfinite(float(actual)) and math.isclose(
            float(expected), float(actual), rel_tol=1e-12, abs_tol=1e-12,
        )
    return expected == actual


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
    forbidden_metric_tokens = tuple(FORBIDDEN_METRIC_TOKENS) + tuple(FORBIDDEN_PATHOGEN_TOKENS)
    for metric in scored_metrics:
        metric_norm = str(metric).strip().lower()
        if any(tok in metric_norm for tok in forbidden_metric_tokens):
            raise ValueError(f"ADV-048 moratorium violation: forbidden scored metric {metric!r}")


def validate_seed_list(seeds: Sequence[int]) -> list[int]:
    """Validate bounded supercritical CRN seed count (``20 <= N <= 24``) and uniqueness."""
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
    """Informational per-seed CRN directional concordance diagnostic (not a gate; ADV-104)."""
    if expected_sign > 0:
        hits = int(np.sum(deltas > 0.0))
    elif expected_sign < 0:
        hits = int(np.sum(deltas < 0.0))
    else:
        hits = int(np.sum(abs_deltas <= 1e-12))
    return float(hits / int(deltas.size))


def _paired_ci95_t_crit(n_pairs: int) -> float:
    """Two-sided Student-t 95% critical value for ``n_pairs`` paired seeds."""
    if n_pairs <= 1:
        return math.nan
    return float(scipy_stats.t.ppf(0.5 * (1.0 + PAIRED_CI95_LEVEL), df=n_pairs - 1))


def _paired_ci95_direction_ok(
    expected_sign: int,
    ci95_low: float,
    ci95_high: float,
    max_abs: float,
) -> bool:
    """Return True iff the paired 95% CI lies strictly on the expected_sign side of zero."""
    if not (math.isfinite(ci95_low) and math.isfinite(ci95_high)):
        return False
    if expected_sign > 0:
        return ci95_low > 0.0
    if expected_sign < 0:
        return ci95_high < 0.0
    return math.isfinite(max_abs) and max_abs <= 1e-12


def resolve_scoring_contract(scoring_contract: str) -> tuple[str, str]:
    """Return ``(receipt_schema, artifact_schema)`` for a validated scoring contract."""
    contract = str(scoring_contract).strip().lower()
    if contract == SCORING_CONTRACT_V2:
        return SCHEMA_VERSION, ARTIFACT_SCHEMA_VERSION
    if contract == SCORING_CONTRACT_V1:
        return LEGACY_SCHEMA_VERSION_V1, LEGACY_ARTIFACT_SCHEMA_VERSION_V1
    raise ValueError(
        f"Unsupported ADV-041 scoring_contract={scoring_contract!r}; "
        f"expected one of {sorted(VALID_SCORING_CONTRACTS)}"
    )


def _live_axis_v1_monotone_ok(axis: dict[str, Any]) -> bool:
    """Frozen v1 scoring rule: per-seed CRN monotone resolution >= 0.80."""
    try:
        resolution = float(axis["resolution_on_expected_infections"])
    except (KeyError, TypeError, ValueError):
        return False
    return math.isfinite(resolution) and resolution >= MIN_MONOTONE_RUNG_FRACTION


def _classify_axis_verdict(
    *,
    is_retired: bool,
    max_abs: float,
    delta_gate: bool,
    direction_gate: bool,
    scoring_contract: str = SCORING_CONTRACT_V2,
) -> str:
    if is_retired:
        return "RETIRED_DEAD_L0" if max_abs <= 1e-12 else "RETIRED_AXIS_NONZERO_ANOMALY"
    if delta_gate and direction_gate:
        return "LIVE_SUPERCRITICAL_RESOLVED"
    if delta_gate:
        return (
            "LIVE_NON_MONOTONE"
            if scoring_contract == SCORING_CONTRACT_V1
            else "LIVE_CI95_UNRESOLVED"
        )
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


def _is_secondary_sanitary_path(parameter_path: str) -> bool:
    path = str(parameter_path).strip()
    if path == "transmission.sanitary_visit_mode":
        return False
    return path.startswith("transmission.sanitary_") or path.startswith("sanitary.")


def _validate_single_sanitary_axis(spec: AxisRungSpec, base_mode: str) -> None:
    if spec.retired or (spec.parameter_path in RETIRED_DEAD_AXES):
        return
    if spec.parameter_path == "transmission.sanitary_visit_mode":
        spec_base = str(spec.baseline_value).strip().lower()
        spec_pert = str(spec.perturbed_value).strip().lower()
        if spec_base != base_mode:
            raise ValueError(
                f"ADV-104 sanitary_visit_mode baseline conflict on axis {spec.axis_id!r}: "
                f"axis baseline={spec.baseline_value!r} != config baseline={base_mode!r}"
            )
        if spec_pert not in VALID_SANITARY_VISIT_MODES:
            raise ValueError(
                f"ADV-104 unsupported sanitary_visit_mode perturbation on axis {spec.axis_id!r}: "
                f"{spec.perturbed_value!r} (valid: {sorted(VALID_SANITARY_VISIT_MODES)})"
            )
        if spec_pert == spec_base:
            raise ValueError(
                f"ADV-104 dormant/no-op sanitary_visit_mode perturbation on axis {spec.axis_id!r}: "
                f"{spec.baseline_value!r} -> {spec.perturbed_value!r}"
            )
        if spec_base in DORMANT_SANITARY_VISIT_MODES and spec_pert in DORMANT_SANITARY_VISIT_MODES:
            raise ValueError(
                f"ADV-104 dormant sanitary_visit_mode perturbation on axis {spec.axis_id!r}: "
                f"{spec.baseline_value!r} -> {spec.perturbed_value!r}"
            )
        return
    if _is_secondary_sanitary_path(spec.parameter_path) and base_mode in DORMANT_SANITARY_VISIT_MODES:
        raise ValueError(
            f"ADV-104 dormant sanitary axis {spec.axis_id!r} ({spec.parameter_path!r}) cannot be "
            f"screened while baseline transmission.sanitary_visit_mode={base_mode!r} is dormant"
        )


def validate_sanitary_mode_axes(
    axes: Sequence[AxisRungSpec],
    *,
    baseline_sanitary_visit_mode: str = "none",
) -> None:
    """Fail closed if an active axis perturbs to a dormant/unknown sanitary mode or screens sanitary sub-knobs while dormant."""
    base_mode = str(baseline_sanitary_visit_mode).strip().lower()
    if base_mode not in VALID_SANITARY_VISIT_MODES:
        raise ValueError(
            f"ADV-104 invalid baseline transmission.sanitary_visit_mode={baseline_sanitary_visit_mode!r}; "
            f"expected one of {sorted(VALID_SANITARY_VISIT_MODES)}"
        )
    for spec in axes:
        _validate_single_sanitary_axis(spec, base_mode)


def _sanitary_axes_not_dormant_ok(
    config: dict[str, Any],
    live_axes: Sequence[dict[str, Any]],
) -> bool:
    base_mode = str(config.get("baseline_sanitary_visit_mode", "none")).strip().lower()
    specs = [
        AxisRungSpec(
            axis_id=str(a.get("axis_id", "")),
            parameter_path=str(a.get("parameter_path", "")),
            baseline_value=a.get("baseline_value", base_mode),
            perturbed_value=a.get("perturbed_value"),
            expected_sign=int(a.get("expected_sign", 0)) if isinstance(a.get("expected_sign"), int) and not isinstance(a.get("expected_sign"), bool) else 0,
            retired=bool(a.get("retired", False)),
        )
        for a in live_axes
    ]
    try:
        validate_sanitary_mode_axes(specs, baseline_sanitary_visit_mode=base_mode)
    except ValueError:
        return False
    return True


def _live_axis_delta_ok(axis: dict[str, Any]) -> bool:
    if axis.get("delta_lambda_gate_met") is not True:
        return False
    try:
        mean_delta = float(axis["mean_delta_lambda"])
        mean_abs = float(axis["mean_abs_delta_lambda"])
    except (KeyError, TypeError, ValueError):
        return False
    return (
        math.isfinite(mean_delta)
        and math.isfinite(mean_abs)
        and abs(mean_delta) >= MIN_ABS_DELTA_LAMBDA
        and mean_abs >= MIN_ABS_DELTA_LAMBDA
    )


def _live_axis_ci95_direction_ok(axis: dict[str, Any]) -> bool:
    if axis.get("paired_ci95_direction_gate_met") is not True:
        return False
    raw_sign = axis.get("expected_sign")
    if isinstance(raw_sign, bool) or not isinstance(raw_sign, int) or raw_sign == 0:
        return False
    try:
        ci_low = float(axis["paired_ci95_low"])
        ci_high = float(axis["paired_ci95_high"])
        max_abs = float(axis.get("max_abs_delta_lambda", math.nan))
    except (KeyError, TypeError, ValueError):
        return False
    return _paired_ci95_direction_ok(raw_sign, ci_low, ci_high, max_abs)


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
    *,
    scoring_contract: str = SCORING_CONTRACT_V2,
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
            "paired_se": math.nan,
            "paired_ci95_t_crit": math.nan,
            "paired_ci95_low": math.nan,
            "paired_ci95_high": math.nan,
            "resolution_on_expected_infections": 0.0,
            "seeds_ge_delta_lambda_threshold": 0,
            "delta_lambda_gate_met": False,
            "paired_ci95_direction_gate_met": False,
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
    t_crit = _paired_ci95_t_crit(n_pairs)
    ci95_half = t_crit * se_delta
    ci95_low = mean_delta - ci95_half
    ci95_high = mean_delta + ci95_half
    n_above = int(np.sum(abs_deltas >= MIN_ABS_DELTA_LAMBDA))
    pert_vsp = sum(1 for s in seeds if bool(pert_map[s].vsp_posted))
    is_retired = bool(spec.retired or (spec.parameter_path in RETIRED_DEAD_AXES))

    resolve_scoring_contract(scoring_contract)
    resolution = _monotone_resolution(deltas, abs_deltas, spec.expected_sign)
    delta_gate = bool(
        abs(mean_delta) >= MIN_ABS_DELTA_LAMBDA
        and mean_abs >= MIN_ABS_DELTA_LAMBDA
    )
    ci95_direction_gate = _paired_ci95_direction_ok(
        spec.expected_sign,
        ci95_low,
        ci95_high,
        max_abs,
    )
    direction_gate = (
        bool(resolution >= MIN_MONOTONE_RUNG_FRACTION)
        if scoring_contract == SCORING_CONTRACT_V1
        else ci95_direction_gate
    )
    verdict = _classify_axis_verdict(
        is_retired=is_retired,
        max_abs=max_abs,
        delta_gate=delta_gate,
        direction_gate=direction_gate,
        scoring_contract=scoring_contract,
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
        "mean_delta_lambda": float(mean_delta),
        "median_delta_lambda": float(median_delta),
        "mean_abs_delta_lambda": float(mean_abs),
        "max_abs_delta_lambda": float(max_abs),
        "paired_se": float(se_delta),
        "paired_ci95_t_crit": float(t_crit),
        "paired_ci95_low": float(ci95_low),
        "paired_ci95_high": float(ci95_high),
        "seeds_ge_delta_lambda_threshold": n_above,
        "frac_ge_delta_lambda_threshold": float(n_above / n_pairs),
        "perturbed_vsp_posted_count": int(pert_vsp),
        "resolution_on_expected_infections": float(resolution),
        "delta_lambda_gate_met": delta_gate,
        "paired_ci95_direction_gate_met": ci95_direction_gate,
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

    retired_clean = (
        all(_retired_axis_clean_ok(a) for a in retired_axes)
        and all(a.get("parameter_path") not in RETIRED_DEAD_AXES for a in live_axes)
    )
    delta_ok = bool(live_axes) and all(_live_axis_delta_ok(a) for a in live_axes)
    base_checks = {
        "seed_count_at_least_20": seed_count_ok,
        "crn_pairing_exact": crn_ok,
        "baseline_supercritical": baseline_supercritical,
        "moratorium_compliant": _moratorium_check_ok(config),
        "live_axes_delta_lambda_at_least_2": delta_ok,
    }
    schema_text = str(receipt.get("schema", ""))
    if schema_text == LEGACY_SCHEMA_VERSION_V1:
        base_checks["live_axes_monotone_resolution_at_least_0_80"] = (
            bool(live_axes) and all(_live_axis_v1_monotone_ok(a) for a in live_axes)
        )
        base_checks["retired_dead_axes_excluded_from_live"] = retired_clean
        return base_checks

    base_checks["sanitary_axes_not_dormant"] = _sanitary_axes_not_dormant_ok(config, live_axes)
    base_checks["live_axes_paired_ci95_direction_resolved"] = (
        bool(live_axes) and all(_live_axis_ci95_direction_ok(a) for a in live_axes)
    )
    base_checks["retired_dead_axes_excluded_from_live"] = retired_clean
    return base_checks


def validate_axis_baseline_consistency(
    axes: Sequence[AxisRungSpec],
    baseline_dose_adj: float,
) -> None:
    """Reject dose_adjustment axis specs whose baseline conflicts with ``baseline_dose_adj``."""
    for spec in axes:
        if is_dose_adjustment_path(spec.parameter_path) and not math.isclose(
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
    validate_sanitary_mode_axes(axes)
    seed_list = validate_seed_list(seeds if seeds is not None else default_crn_seeds())
    return {
        "schema": SCHEMA_VERSION,
        "mode": "dry_run_manifest",
        "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "lambda_definition": lambda_definition(),
        "config": {
            "hull": hull,
            "pathogen": pathogen,
            "pathogen_id": DEFAULT_PATHOGEN_ID,
            "pathogen_bundle": DEFAULT_PATHOGEN_BUNDLE,
            "baseline_dose_adj": float(baseline_dose_adj),
            "dose_adjustment_reference": DEFAULT_DOSE_ADJ_REFERENCE,
            "explicit_seeds": int(explicit_seeds),
            "voyage_epochs": int(voyage_epochs),
            "seeds": seed_list,
            "n_seeds": len(seed_list),
            "crn_paired": True,
            "crn_pairing_scope": "same_host",
            "batch_children_planned": len(seed_list),
            "voyage_evaluations_per_batch_child": 1 + len(axes),
            "wearable_monitoring_enabled": False,
            "diagnostic_cascade_enabled": False,
            "retired_dead_axes": list(RETIRED_DEAD_AXES),
        },
        "gates": {
            "min_seeds_per_arm": MIN_SEEDS_PER_ARM,
            "max_bounded_seeds_per_arm": MAX_BOUNDED_SEEDS_PER_ARM,
            "min_abs_delta_lambda": MIN_ABS_DELTA_LAMBDA,
            "paired_ci95_level": PAIRED_CI95_LEVEL,
            "min_supercritical_baseline_median_lambda": MIN_SUPERCRITICAL_BASELINE_MEDIAN_LAMBDA,
            "min_supercritical_baseline_vsp_posts": MIN_SUPERCRITICAL_BASELINE_VSP_POSTS,
        },
        "axes": [asdict(a) for a in axes],
        "total_planned_runs": len(seed_list) * (1 + len(axes)),
        "execution_shape": {
            "batch_children": len(seed_list),
            "voyage_evaluations": len(seed_list) * (1 + len(axes)),
            "rungs_per_seed": 1 + len(axes),
            "same_host_pairing": True,
        },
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
    scoring_contract: str = SCORING_CONTRACT_V2,
) -> dict[str, Any]:
    """Execute bounded supercritical CRN axis screen via ``evaluator`` and score all ADV-041 gates."""
    receipt_schema, _ = resolve_scoring_contract(scoring_contract)
    validate_moratorium_compliance(
        hull=hull, pathogen=pathogen, scored_metrics=scored_metrics
    )
    validate_axis_baseline_consistency(axes, baseline_dose_adj)
    if scoring_contract == SCORING_CONTRACT_V2:
        validate_sanitary_mode_axes(axes)
    seed_list = validate_seed_list(seeds if seeds is not None else default_crn_seeds())
    run_cfg = {
        "hull": hull,
        "pathogen": pathogen,
        "baseline_dose_adj": float(baseline_dose_adj),
        "dose_adjustment_reference": DEFAULT_DOSE_ADJ_REFERENCE,
        "pathogen_id": DEFAULT_PATHOGEN_ID,
        "pathogen_bundle": DEFAULT_PATHOGEN_BUNDLE,
        "explicit_seeds": int(explicit_seeds),
        "voyage_epochs": int(voyage_epochs),
        "seeds": seed_list,
        "scored_metrics": list(scored_metrics),
        "crn_pairing_scope": "same_host",
        "wearable_monitoring_enabled": False,
        "diagnostic_cascade_enabled": False,
    }
    baseline_outcomes = evaluator(None, seed_list, run_cfg)
    baseline_summary = evaluate_baseline_supercritical(baseline_outcomes, seed_list)

    axis_results: list[dict[str, Any]] = []
    for spec in axes:
        pert_outcomes = evaluator(spec, seed_list, run_cfg)
        axis_results.append(
            evaluate_axis_crn_pairs(
                spec,
                baseline_outcomes,
                pert_outcomes,
                seed_list,
                scoring_contract=scoring_contract,
            )
        )

    gates_block: dict[str, Any] = {
        "scoring_contract": scoring_contract,
        "min_seeds_per_arm": MIN_SEEDS_PER_ARM,
        "min_abs_delta_lambda": MIN_ABS_DELTA_LAMBDA,
        "min_supercritical_baseline_median_lambda": MIN_SUPERCRITICAL_BASELINE_MEDIAN_LAMBDA,
        "min_supercritical_baseline_vsp_posts": MIN_SUPERCRITICAL_BASELINE_VSP_POSTS,
    }
    if scoring_contract == SCORING_CONTRACT_V1:
        gates_block["min_monotone_resolution_fraction"] = MIN_MONOTONE_RUNG_FRACTION
    else:
        gates_block["paired_ci95_level"] = PAIRED_CI95_LEVEL

    receipt: dict[str, Any] = {
        "schema": receipt_schema,
        "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "lambda_definition": lambda_definition(),
        "config": run_cfg,
        "gates": gates_block,
        "baseline": baseline_summary,
        "axes": axis_results,
    }
    checks = screen_checks(receipt)
    receipt["checks"] = checks
    receipt["valid"] = all(checks.values())
    return receipt


def resolve_invocation_path(value: str) -> Path:
    """Resolve an output path, refusing escapes outside the invocation directory."""
    resolved = os.path.realpath(value)
    base_dir = os.path.realpath(os.getcwd())
    base_prefix = base_dir if base_dir.endswith(os.sep) else base_dir + os.sep
    if resolved != base_dir and not resolved.startswith(base_prefix):
        raise ValueError(f"path {value!r} is outside the invocation directory")
    return Path(resolved)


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
    parser.add_argument(
        "--reduce-artifacts",
        default=None,
        help="Directory containing already-downloaded adv041_seed_*.json artifacts.",
    )
    parser.add_argument(
        "--receipt-out",
        default=None,
        help="Optional receipt output path inside the invocation directory.",
    )
    parser.add_argument(
        "--scoring-contract",
        choices=(SCORING_CONTRACT_V2, SCORING_CONTRACT_V1),
        default=SCORING_CONTRACT_V2,
        help="Scoring contract version for artifact reduction (default v2; pass v1 for archived Wave-3 replay).",
    )
    return parser.parse_args(argv)


def _write_receipt(receipt: dict[str, Any], out_dir: Path, receipt_arg: str | None) -> Path:
    receipt_path = (
        resolve_invocation_path(receipt_arg)
        if receipt_arg is not None
        else out_dir / "adv041_supercritical_axis_screen_receipt.json"
    )
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    receipt_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    return receipt_path


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.dry_run_manifest and args.reduce_artifacts:
        print("--dry-run-manifest and --reduce-artifacts are mutually exclusive", file=sys.stderr)
        return 2
    out_dir = resolve_invocation_path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if args.reduce_artifacts:
        from tools.reproducibility.noro_supercritical_axis_reduce import (
            reduce_axis_screen_artifacts,
        )

        receipt = reduce_axis_screen_artifacts(
            args.reduce_artifacts,
            scoring_contract=args.scoring_contract,
        )
        receipt_path = _write_receipt(receipt, out_dir, args.receipt_out)
        print(json.dumps({"receipt": str(receipt_path), "valid": receipt["valid"]}, sort_keys=True))
        return 0 if receipt["valid"] else 3
    seeds = default_crn_seeds(n_seeds=args.n_seeds, start_seed=args.start_seed)
    manifest = build_wave3_execution_manifest(
        seeds=seeds,
        hull=args.hull,
        pathogen=args.pathogen,
        baseline_dose_adj=args.baseline_dose_adj,
        explicit_seeds=args.explicit_seeds,
        voyage_epochs=args.voyage_epochs,
    )
    manifest_path = out_dir / "adv041_supercritical_axis_screen_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"manifest": str(manifest_path), "total_planned_runs": manifest["total_planned_runs"]}))
    if not args.dry_run_manifest:
        print(
            "ADV-041 simulation execution is only through the registered campaign "
            "worker after execution clearance; use --dry-run-manifest locally or "
            "--reduce-artifacts for already-downloaded artifacts.",
            file=sys.stderr,
        )
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Deterministic pre-voyage conditional seed-bank scanning and weighting.

"Zero-epoch" is an operational contract, not a zero-RNG-draw claim: a probe
re-derives the seed's pre-voyage RNG stream and evaluates only state that is
fixed before the voyage clock starts. It constructs no agents, no contact or
movement schedule, no infection process, and steps no epoch. Simulation
outcomes therefore cannot influence inclusion. Scanning does not mutate the
later voyage; a selected seed replays the same pre-voyage draws when the
simulation itself starts.

Windows are inclusive integer ranges. They must be disjoint and are recorded
verbatim in the manifest. Every candidate in a fixed window is evaluated,
including candidates after the selection quota has been met, so empirical
scan-window frequencies are frequencies over a declared window rather than an
adaptive stopping rule. Probe-defined negative/non-positive pre-voyage draws
are rolled into compact SHA-256 witnesses; individual negative rows are not
archived in the manifest.
"""

from __future__ import annotations

import hashlib
import math
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

import numpy as np

from simulation_utils.witness_digest import canonical_json, sha256_json_lines

SEED_BANK_SCHEMA_VERSION = "crusher/pre-voyage-conditional-seed-bank/v1"
NULL_STRATUM = "null"
_MULTINOMIAL_COUNT_ERROR = "multinomial counts must be non-negative integers"


@dataclass(frozen=True)
class PreVoyageProbeResult:
    """One seed's pre-voyage stratum assignment and compact draw witness.

    ``detail`` is ephemeral probe output available to callers. Optional
    ``manifest_detail`` is the compact JSON-safe subset archived for selected
    seeds; when omitted, ``detail`` is archived verbatim.
    """

    seed: int
    stratum: str
    draw_count: int
    negative_draw_count: int
    draw_sha256: str
    negative_draw_sha256: str
    positive_draw_sha256: str
    detail: Mapping[str, Any]
    manifest_detail: Mapping[str, Any] | None = None


class PreVoyageStreamProbe(Protocol):
    """Interface implemented by zero-epoch pre-voyage stratum probes.

    A food-receipt probe is the proven consumer. Future cohorts (for example
    an embarkation-founder-present screen) implement the same interface without
    changing scan-window accounting or importance-weighting machinery.
    """

    def probe_seed(self, seed: int) -> PreVoyageProbeResult:
        """Classify ``seed`` using only pre-voyage stream state."""

    def analytic_stratum_probabilities(self) -> Mapping[str, float]:
        """Exact analytic stratum probabilities when they are identifiable."""

    def manifest_context(self) -> Mapping[str, Any]:
        """JSON-compatible probe configuration included in every manifest."""


@dataclass(frozen=True)
class SeedScanWindow:
    """A disjoint inclusive scan window and its positive-selection quota."""

    stratum: str
    start_seed: int
    end_seed: int
    quota: int

    @property
    def candidates_evaluated(self) -> int:
        return self.end_seed - self.start_seed + 1


@dataclass(frozen=True)
class ScannedSeedBank:
    """Scanned windows plus the reproducibility manifest."""

    windows: tuple[Mapping[str, Any], ...]
    pooled: Mapping[str, Any]
    manifest: Mapping[str, Any]


def _validate_windows(windows: Sequence[SeedScanWindow]) -> None:
    occupied: list[tuple[int, int]] = []
    for window in windows:
        if not window.stratum:
            raise ValueError("scan windows require a non-empty stratum")
        if window.start_seed > window.end_seed:
            raise ValueError(f"scan window {window.stratum} has reversed seeds")
        if window.quota < 0:
            raise ValueError(f"scan window {window.stratum} has negative quota")
        occupied.append((window.start_seed, window.end_seed))
    occupied.sort()
    for (_, prev_end), (next_start, _) in zip(occupied, occupied[1:]):
        if next_start <= prev_end:
            raise ValueError("seed scan windows must be disjoint")


def _rates_from_counts(counts: Mapping[str, int], total: int) -> dict[str, float]:
    if total <= 0:
        return {}
    return {
        stratum: counts.get(stratum, 0) / total
        for stratum in sorted(counts)
    }


def _manifest_selected_row(result: PreVoyageProbeResult) -> dict[str, Any]:
    """Compact selected-seed row; the probe controls any archived detail."""
    return {
        "seed": result.seed,
        "stratum": result.stratum,
        "draw_count": result.draw_count,
        "negative_draw_count": result.negative_draw_count,
        "draw_sha256": result.draw_sha256,
        "negative_draw_sha256": result.negative_draw_sha256,
        "positive_draw_sha256": result.positive_draw_sha256,
        "detail": dict(
            result.manifest_detail
            if result.manifest_detail is not None
            else result.detail
        ),
    }


def _scan_one_window(
    probe: PreVoyageStreamProbe,
    window: SeedScanWindow,
) -> dict[str, Any]:
    counts: Counter[str] = Counter()
    selected: list[PreVoyageProbeResult] = []
    rollup: list[dict[str, Any]] = []
    negative_rollup: list[dict[str, Any]] = []
    for seed in range(window.start_seed, window.end_seed + 1):
        result = probe.probe_seed(seed)
        counts[result.stratum] += 1
        row = {
            "seed": seed,
            "stratum": result.stratum,
            "draw_count": result.draw_count,
            "negative_draw_count": result.negative_draw_count,
            "draw_sha256": result.draw_sha256,
            "negative_draw_sha256": result.negative_draw_sha256,
            "positive_draw_sha256": result.positive_draw_sha256,
        }
        rollup.append(row)
        negative_rollup.append({
            "seed": seed,
            "negative_draw_count": result.negative_draw_count,
            "negative_draw_sha256": result.negative_draw_sha256,
        })
        if result.stratum == window.stratum and len(selected) < window.quota:
            selected.append(result)
    if len(selected) < window.quota:
        raise ValueError(
            f"scan window {window.stratum} [{window.start_seed}, "
            f"{window.end_seed}] yielded {len(selected)} qualifiers for "
            f"quota {window.quota}",
        )
    return {
        "stratum": window.stratum,
        "start_seed": window.start_seed,
        "end_seed": window.end_seed,
        "candidates_evaluated": window.candidates_evaluated,
        "quota": window.quota,
        "selected_count": len(selected),
        "selected_seeds": [result.seed for result in selected],
        "selected": [_manifest_selected_row(result) for result in selected],
        "stratum_counts": dict(sorted(counts.items())),
        "empirical_stratum_rates": _rates_from_counts(
            counts, window.candidates_evaluated,
        ),
        "scan_draws_sha256": sha256_json_lines(rollup),
        "negative_draws_sha256": sha256_json_lines(negative_rollup),
    }


def scan_seed_bank(
    probe: PreVoyageStreamProbe,
    windows: Sequence[SeedScanWindow],
    *,
    bank_id: str,
    bank_version: str,
) -> ScannedSeedBank:
    """Scan disjoint fixed windows and build a versioned reproducible manifest."""
    if not bank_id or not bank_version:
        raise ValueError("bank_id and bank_version are required")
    _validate_windows(windows)
    scanned = tuple(_scan_one_window(probe, window) for window in windows)
    total = sum(int(row["candidates_evaluated"]) for row in scanned)
    pooled_counts: Counter[str] = Counter()
    for row in scanned:
        pooled_counts.update(row["stratum_counts"])
    analytic = dict(probe.analytic_stratum_probabilities())
    _validate_probability_partition(analytic, name="analytic stratum probabilities")
    pooled = {
        "candidates_evaluated": total,
        "stratum_counts": dict(sorted(pooled_counts.items())),
        "empirical_stratum_rates": _rates_from_counts(pooled_counts, total),
        "analytic_stratum_probabilities": analytic,
    }
    manifest = {
        "schema_version": SEED_BANK_SCHEMA_VERSION,
        "bank_id": bank_id,
        "bank_version": bank_version,
        "zero_epoch_contract": {
            "meaning": (
                "pre-voyage stream replay only: no agents, no epoch loop, "
                "no movement/contact/infection process, and no outcome fields"
            ),
            "outcome_peeking": "impossible_by_contract",
            "windows": "inclusive, fixed, disjoint; every candidate evaluated",
            "negative_witness": (
                "per-seed negative/non-qualifying draw SHA-256 digests rolled "
                "into per-window scan_draws_sha256 and negative_draws_sha256"
            ),
        },
        "probe": dict(probe.manifest_context()),
        "windows": list(scanned),
        "pooled": pooled,
    }
    manifest["manifest_sha256"] = hashlib.sha256(
        canonical_json(manifest).encode("utf-8"),
    ).hexdigest()
    return ScannedSeedBank(windows=scanned, pooled=pooled, manifest=manifest)


def _validate_probability_partition(
    probabilities: Mapping[str, float],
    *,
    name: str,
) -> list[str]:
    labels = sorted(str(label) for label in probabilities)
    if not labels:
        raise ValueError(f"{name} must not be empty")
    values = [float(probabilities[label]) for label in labels]
    if any(not math.isfinite(value) or value < 0.0 for value in values):
        raise ValueError(f"{name} must be finite and non-negative")
    if not math.isclose(sum(values), 1.0, rel_tol=0.0, abs_tol=1e-12):
        raise ValueError(f"{name} must sum to 1")
    return labels


@dataclass(frozen=True)
class ConditionalStratumEstimate:
    """A conditional estimand estimate and the variance of that estimator."""

    stratum: str
    mean: float
    variance: float


def _covariance_matrix(
    covariance: Any,
    labels: Sequence[str],
    *,
    name: str,
) -> np.ndarray:
    matrix = np.asarray(covariance, dtype=float)
    shape = (len(labels), len(labels))
    if matrix.shape != shape:
        raise ValueError(f"{name} must have shape {shape}")
    if not np.all(np.isfinite(matrix)):
        raise ValueError(f"{name} must be finite")
    if not np.allclose(matrix, matrix.T, rtol=0.0, atol=1e-12):
        raise ValueError(f"{name} must be symmetric")
    if float(np.linalg.eigvalsh(matrix).min()) < -1e-12:
        raise ValueError(f"{name} must be positive semidefinite")
    return matrix


def multinomial_probability_covariance(
    counts: Mapping[str, int],
) -> tuple[dict[str, float], np.ndarray]:
    """MLE probabilities and multinomial covariance for fixed-window counts."""
    labels = sorted(str(label) for label in counts)
    parsed_counts: list[int] = []
    for label in labels:
        raw = counts[label]
        if isinstance(raw, bool):
            raise ValueError(_MULTINOMIAL_COUNT_ERROR)
        if isinstance(raw, int):
            parsed = raw
        elif isinstance(raw, float) and math.isfinite(raw) and raw.is_integer():
            parsed = int(raw)
        else:
            raise ValueError(_MULTINOMIAL_COUNT_ERROR)
        if parsed < 0:
            raise ValueError(_MULTINOMIAL_COUNT_ERROR)
        parsed_counts.append(parsed)
    total = sum(parsed_counts)
    if not labels or total <= 0:
        raise ValueError("multinomial counts require a positive total")
    probs = np.asarray([count / total for count in parsed_counts])
    covariance = (np.diag(probs) - np.outer(probs, probs)) / total
    return (
        {label: float(prob) for label, prob in zip(labels, probs)},
        covariance,
    )


def combine_conditional_estimates(
    estimates: Sequence[ConditionalStratumEstimate],
    stratum_probabilities: Mapping[str, float],
    *,
    probability_covariance: Any | None = None,
    estimate_covariance: Any | None = None,
) -> dict[str, Any]:
    """Combine conditional stratum estimates into an unconditional mean.

    Estimand: ``U = sum_s P_s M_s``, where ``M_s`` is the estimand conditional
    on stratum ``s`` and ``P_s`` is that stratum's population probability.
    Covariance rows and columns use the sorted stratum labels returned in
    ``strata``.
    Null and positive strata are treated identically; a positive-probability
    stratum without an estimate fails closed, while an estimate for a
    zero-probability stratum is accepted but contributes no mass.

    With fixed probabilities, ``Var(U) = sum_s P_s^2 Var(M_hat_s)`` under the
    declared independent-estimator or explicitly covarianced estimator model.
    When ``probability_covariance`` is supplied, exact first-two-moment
    propagation is used under independence between probability estimation and
    conditional simulation estimation:

    ``E[U^2] = sum_st E[P_s P_t] E[M_hat_s M_hat_t]``.

    No delta-method or plug-in precision is invented. If estimated probability
    covariance, cross-stratum estimator covariance, or independence is not a
    defensible assumption, the caller must not claim exact uncertainty.
    """
    labels = _validate_probability_partition(
        stratum_probabilities,
        name="stratum probabilities",
    )
    by_stratum = {estimate.stratum: estimate for estimate in estimates}
    if len(by_stratum) != len(estimates):
        raise ValueError("duplicate conditional stratum estimates")
    unknown = sorted(set(by_stratum) - set(labels))
    if unknown:
        raise ValueError(f"estimates for unknown strata: {unknown}")
    missing = [
        label for label in labels
        if float(stratum_probabilities[label]) > 0.0 and label not in by_stratum
    ]
    if missing:
        raise ValueError(f"missing conditional estimates for strata: {missing}")

    p = np.asarray([float(stratum_probabilities[label]) for label in labels])
    means = np.asarray([
        float(by_stratum[label].mean) if label in by_stratum else 0.0
        for label in labels
    ])
    variances = np.asarray([
        float(by_stratum[label].variance) if label in by_stratum else 0.0
        for label in labels
    ])
    if not np.all(np.isfinite(means)) or not np.all(np.isfinite(variances)):
        raise ValueError("estimate means and variances must be finite")
    if np.any(variances < 0.0):
        raise ValueError("estimate variances must be non-negative")

    if estimate_covariance is None:
        estimator_covariance = np.diag(variances)
    else:
        estimator_covariance = _covariance_matrix(
            estimate_covariance,
            labels,
            name="estimate covariance",
        )
        if not np.allclose(
            np.diag(estimator_covariance),
            variances,
            rtol=1e-10,
            atol=1e-12,
        ):
            raise ValueError(
                "estimate covariance diagonal must equal declared variances",
            )
    mean = float(p @ means)
    variance = _combined_variance(
        p,
        means,
        estimator_covariance,
        probability_covariance,
        labels,
    )
    return {
        "estimand": "sum_s P(stratum=s) * E[Y | stratum=s]",
        "unconditional_mean": mean,
        "variance": variance,
        "standard_error": math.sqrt(variance),
        "strata": labels,
        "stratum_probabilities": {
            label: float(prob) for label, prob in zip(labels, p)
        },
        "probability_covariance_used": probability_covariance is not None,
        "assumptions": [
            "conditional estimator moments are correctly specified",
            "stratum probability estimation is independent of conditional estimates",
            "cross-stratum conditional estimator covariance is zero unless supplied",
        ],
    }


def _combined_variance(
    probabilities: np.ndarray,
    means: np.ndarray,
    estimator_covariance: np.ndarray,
    probability_covariance: Any | None,
    labels: Sequence[str],
) -> float:
    mean = float(probabilities @ means)
    if probability_covariance is None:
        variance = float(probabilities @ estimator_covariance @ probabilities)
        return max(0.0, variance) if variance > -1e-15 else 0.0
    probability_matrix = _covariance_matrix(
        probability_covariance,
        labels,
        name="probability covariance",
    )
    probability_second = probability_matrix + np.outer(probabilities, probabilities)
    estimator_second = estimator_covariance + np.outer(means, means)
    second_moment = float(np.sum(probability_second * estimator_second))
    variance = second_moment - mean * mean
    if variance < 0.0 and variance > -1e-12:
        return 0.0
    if variance < 0.0:
        raise ValueError("moment propagation produced negative variance")
    return variance

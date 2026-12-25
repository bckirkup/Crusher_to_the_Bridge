"""Reproducible Simulation-Based Calibration (SBC) and prior-shift invariance harness.

Validates ``norovirus_outbreak.stan`` / ``_hmc_outbreak`` rank uniformity under
exact prior-predictive draws (Talts et al. 2018) using un-jittered discrete-rank
calibration tests (exact discrete chi-squared and simultaneous binomial ECDF
envelope) and verifies non-vacuous posterior sensitivity under ``d0`` centering
shifts while holding ``dose_adj`` fixed (ADV-020, ADV-062, ADV-070).
"""

from __future__ import annotations

import math
import os
import subprocess
import tempfile
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from functools import lru_cache
from itertools import product
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.special import expit
from scipy.stats import binom, chisquare

from picard_framework.analysis.stan._hmc_outbreak import (
    DEFAULT_ADAPT_DELTA,
    build_outbreak_design,
    fit_outbreak_hmc,
)

DEFAULT_ECDF_MC_SIMS = 10000
DEFAULT_ECDF_MC_SEED = 20260401
DEFAULT_TRAJECTORY_MAX_TREEDEPTH = 12


@dataclass(frozen=True)
class SbcResult:
    """Un-jittered discrete-rank uniformity diagnostics across SBC replicates."""

    n_replicates: int
    n_draws: int
    n_bins: int
    ranks: dict[str, list[int]]
    chi2_pvalues: dict[str, float]
    ecdf_pvalues: dict[str, float]
    min_chi2_p: float
    min_ecdf_p: float
    max_abs_ecdf_diff: float
    ecdf_within_envelope: bool
    total_divergences: int
    max_rhat: float
    min_ess_bulk: float
    nonfinite_diagnostic_replicates: int = 0
    ks_pvalues: dict[str, float] = field(default_factory=dict)
    min_ks_p: float = 1.0
    rank_mean_z: dict[str, float] = field(default_factory=dict)
    rank_mean_pvalues: dict[str, float] = field(default_factory=dict)
    min_rank_mean_p: float = 1.0
    rank_mean_bonferroni_min_p: float = 1.0
    ecdf_method: str = "exact_mc_simultaneous_ecdf_ks"
    ecdf_mc_simulations: int = DEFAULT_ECDF_MC_SIMS


def _sample_zero_sum_delta(
    rng: np.random.Generator,
    n_surveillances: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Sample ``delta_surveillance`` matching ``delta ~ N(0, 1)`` on sum(delta)=0."""
    if n_surveillances <= 1:
        return np.zeros(0, dtype=float), np.zeros(1, dtype=float)
    k = n_surveillances - 1
    # Precision = I_k + 1 1^T => Covariance = I_k - (1 / S) 1 1^T.
    cov = np.eye(k, dtype=float) - np.full((k, k), 1.0 / n_surveillances, dtype=float)
    raw = rng.multivariate_normal(np.zeros(k, dtype=float), cov)
    full = np.concatenate([raw, [-float(np.sum(raw))]])
    return raw, full


def build_balanced_sbc_template(
    *,
    n_platforms: int = 2,
    n_surveillances: int = 2,
    reps_per_cell: int = 6,
    vary_dose: bool = True,
    vary_vsp: bool = True,
    d0: float = 10.6,
    vsp_ref: float = 0.05,
) -> dict[str, Any]:
    """Deterministic balanced factorial design template for SBC."""
    platforms: list[int] = []
    surveillances: list[int] = []
    dose_adj: list[float] = []
    vsp_threshold: list[float] = []
    vsp_levels = (0.03, 0.05, 1.0) if vary_vsp else (0.05,)
    dose_levels = (d0 - 0.8, d0, d0 + 0.8) if vary_dose else (d0,)

    for p in range(1, n_platforms + 1):
        for s in range(1, n_surveillances + 1):
            for d_val in dose_levels:
                for v_val in vsp_levels:
                    for _ in range(reps_per_cell):
                        platforms.append(p)
                        surveillances.append(s)
                        dose_adj.append(float(d_val))
                        vsp_threshold.append(float(v_val))

    return {
        "N_runs": len(platforms),
        "P": n_platforms,
        "S": n_surveillances,
        "outbreak": [0] * len(platforms),
        "platform": platforms,
        "surveillance": surveillances,
        "dose_adj": dose_adj,
        "vsp_threshold": vsp_threshold,
        "d0": float(d0),
        "vsp_ref": float(vsp_ref),
    }


def _draw_prior_and_simulate(
    template: dict[str, Any],
    rng: np.random.Generator,
) -> tuple[dict[str, float], dict[str, Any]]:
    design = build_outbreak_design(template)
    alpha = rng.normal(0.0, 2.0, size=design.n_platforms)
    beta_d = float(rng.normal(0.0, 1.0)) if design.has_dose_variation else 0.0
    delta_raw, delta = _sample_zero_sum_delta(rng, design.n_surveillances)
    eta = float(abs(rng.normal(0.0, 1.0))) if design.has_vsp_variation else 0.0

    logit_p = (
        alpha[design.platform]
        + beta_d * design.dose_term
        - delta[design.surveillance]
        - eta * design.vsp_term
    )
    outbreak = (rng.random(design.outbreak.shape[0]) < expit(logit_p)).astype(int)
    sim_data = dict(template)
    sim_data["outbreak"] = outbreak.tolist()

    truth: dict[str, float] = {
        f"alpha_platform[{idx + 1}]": float(val) for idx, val in enumerate(alpha)
    }
    if design.has_dose_variation:
        truth["beta_d"] = beta_d
    for idx, val in enumerate(delta_raw):
        truth[f"delta_surveillance_raw[{idx + 1}]"] = float(val)
    if design.has_vsp_variation:
        truth["eta_vsp"] = eta
    return truth, sim_data


def _extract_thinned_draws(
    fit: Any,
    param_names: list[str],
    n_keep: int,
) -> dict[str, np.ndarray]:
    variables = fit.stan_variables()
    out: dict[str, np.ndarray] = {}
    for name in param_names:
        if name.startswith("delta_surveillance_raw["):
            idx = int(name[name.index("[") + 1 : -1]) - 1
            arr = np.asarray(variables["delta_surveillance"][:, idx], dtype=float)
        elif "[" in name and name.split("[", 1)[0] in variables:
            base = name.split("[", 1)[0]
            idx = int(name[name.index("[") + 1 : -1]) - 1
            arr = np.asarray(variables[base][:, idx], dtype=float)
        else:
            arr = np.asarray(variables[name], dtype=float)
        stride = max(1, arr.shape[0] // n_keep)
        out[name] = arr[::stride][:n_keep]
    return out


def _rank_bin_expected(
    n_replicates: int,
    n_draws: int,
    n_bins: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Histogram edges and chi-square expected counts for discrete SBC ranks.

    A calibrated rank is uniform on the integers ``0 .. n_draws``. Equal-width
    bins can hold different numbers of those integers, so expected counts are
    proportional to the ranks that fall in each bin rather than ``1 / n_bins``.
    """
    edges = np.linspace(0.0, n_draws + 1.0, n_bins + 1)
    possible = np.arange(n_draws + 1, dtype=float)
    occupancy, _ = np.histogram(possible, bins=edges)
    expected = occupancy.astype(float) * (n_replicates / float(n_draws + 1))
    return edges, expected


@lru_cache(maxsize=32)
def _binomial_two_sided_lut(n_reps: int, n_draws: int) -> np.ndarray:
    """Lookup table of exact two-sided Binomial(n_reps, (k+1)/(L+1)) tail p-values."""
    c_grid = np.arange(n_reps + 1, dtype=int)[:, None]
    p0 = ((np.arange(n_draws, dtype=float) + 1.0) / float(n_draws + 1))[None, :]
    p_lo = binom.cdf(c_grid, n_reps, p0)
    p_hi = binom.sf(c_grid - 1, n_reps, p0)
    return np.minimum(1.0, 2.0 * np.minimum(p_lo, p_hi))


@lru_cache(maxsize=32)
def _mc_null_ecdf_ks_distributions(
    n_reps: int,
    n_draws: int,
    n_mc_sim: int = DEFAULT_ECDF_MC_SIMS,
    mc_seed: int = DEFAULT_ECDF_MC_SEED,
) -> tuple[np.ndarray, np.ndarray]:
    """Exact deterministic Monte Carlo null distributions for simultaneous ECDF & discrete KS.

    Simulates ``n_mc_sim`` exact draws from ``Multinomial(n_reps; 1/(L+1), ..., 1/(L+1))``
    accounting for exact serial correlation of cumulative rank counts ``C(0) <= ... <= C(L-1)``,
    eliminating the ~2.9x-3.2x over-conservatism of independent-bin Sidak bounds (ADV-091/ADV-070).
    Returns sorted ``(env_null_min_p, ks_null_max_diff)`` arrays for O(log B) p-value lookup.
    """
    rng = np.random.default_rng(mc_seed)
    probs = np.full(n_draws + 1, 1.0 / float(n_draws + 1), dtype=float)
    p0 = (np.arange(n_draws, dtype=float) + 1.0) / float(n_draws + 1)
    lut = _binomial_two_sided_lut(n_reps, n_draws)
    col_idx = np.arange(n_draws, dtype=int)

    counts = rng.multinomial(n_reps, probs, size=n_mc_sim)
    cum = np.cumsum(counts[:, :-1], axis=1)
    env_min_p = np.min(lut[cum, col_idx], axis=1)
    ks_max_diff = np.max(np.abs((cum / float(n_reps)) - p0[None, :]), axis=1)
    env_min_p.sort()
    ks_max_diff.sort()
    return env_min_p, ks_max_diff


def _discrete_ecdf_mc_envelope(
    ranks_arr: np.ndarray,
    n_draws: int,
    *,
    n_mc_sim: int = DEFAULT_ECDF_MC_SIMS,
    mc_seed: int = DEFAULT_ECDF_MC_SEED,
    alpha: float = 0.05,
) -> dict[str, float]:
    """Exact un-jittered simultaneous Monte Carlo ECDF/KS test (Sailynoja et al. 2022 / Talts 2018)."""
    n_reps = int(ranks_arr.shape[0])
    if n_reps <= 0 or n_draws <= 0:
        return {
            "ecdf_p": 0.0,
            "ks_p": 0.0,
            "max_diff": 1.0,
            "min_pointwise_p": 0.0,
            "crit_pointwise_p": 0.0,
            "crit_max_diff": 1.0,
        }
    int_ranks = np.asarray(ranks_arr, dtype=int)
    if np.any((int_ranks < 0) | (int_ranks > n_draws)):
        raise ValueError(f"SBC ranks out of range [0, {n_draws}]")
    counts = np.bincount(int_ranks, minlength=n_draws + 1)[:n_draws]
    cum = np.cumsum(counts)
    p0 = (np.arange(n_draws, dtype=float) + 1.0) / float(n_draws + 1)
    max_diff = float(np.max(np.abs((cum / float(n_reps)) - p0)))
    lut = _binomial_two_sided_lut(n_reps, n_draws)
    min_pointwise = float(np.min(lut[cum, np.arange(n_draws, dtype=int)]))

    env_null, ks_null = _mc_null_ecdf_ks_distributions(
        n_reps, n_draws, n_mc_sim, mc_seed
    )
    # Exact Monte Carlo p-values with +1/(B+1) Phipson-Smyth finite-sample correction.
    n_le_env = int(np.searchsorted(env_null, min_pointwise + 1e-12, side="right"))
    ecdf_p = float((n_le_env + 1) / (n_mc_sim + 1))

    n_lt_ks = int(np.searchsorted(ks_null, max_diff - 1e-12, side="left"))
    n_ge_ks = n_mc_sim - n_lt_ks
    ks_p = float((n_ge_ks + 1) / (n_mc_sim + 1))

    crit_pointwise = float(np.quantile(env_null, alpha))
    crit_max_diff = float(np.quantile(ks_null, 1.0 - alpha))
    return {
        "ecdf_p": ecdf_p,
        "ks_p": ks_p,
        "max_diff": max_diff,
        "min_pointwise_p": min_pointwise,
        "crit_pointwise_p": crit_pointwise,
        "crit_max_diff": crit_max_diff,
    }


def _discrete_ecdf_binomial_envelope(
    ranks_arr: np.ndarray,
    n_draws: int,
    *,
    n_mc_sim: int = DEFAULT_ECDF_MC_SIMS,
    mc_seed: int = DEFAULT_ECDF_MC_SEED,
) -> tuple[float, float]:
    """Backward-compatible wrapper returning ``(simultaneous_mc_ecdf_p, max_abs_ecdf_diff)``."""
    stats = _discrete_ecdf_mc_envelope(
        ranks_arr, n_draws, n_mc_sim=n_mc_sim, mc_seed=mc_seed
    )
    return stats["ecdf_p"], stats["max_diff"]


@lru_cache(maxsize=64)
def _discrete_rank_sum_pmf(n_replicates: int, n_draws: int) -> np.ndarray:
    """Exact PMF of ``S = sum_{m=1}^M R_m`` for ``R_m ~ i.i.d. Uniform{0, ..., L}``.

    Computed via binary-exponentiation discrete convolution (``np.convolve``)
    with per-step normalization to keep tail probabilities exact to float64 precision.
    """
    unit = np.full(n_draws + 1, 1.0 / float(n_draws + 1), dtype=np.float64)
    result = np.array([1.0], dtype=np.float64)
    base = unit
    exp = int(n_replicates)
    while exp > 0:
        if exp & 1:
            result = np.convolve(result, base)
            result /= float(result.sum())
        exp >>= 1
        if exp > 0:
            base = np.convolve(base, base)
            base /= float(base.sum())
    return result


def _discrete_rank_mean_z_test(
    ranks_arr: np.ndarray,
    n_draws: int,
) -> tuple[float, float, float]:
    """Exact discrete-uniform rank-sum test with descriptive z-score for directional bias.

    For ``R_1, ..., R_M ~ DiscreteUniform{0, ..., L}``, ``E[R] = L / 2`` and
    ``Var(R) = L * (L + 2) / 12``, so ``z = (mean(R) - L / 2) / sqrt(L * (L + 2) / (12 * M))``
    is returned as a descriptive standardized statistic, while ``exact_two_sided_p``
    is computed directly from the exact discrete rank-sum PMF
    ``P(|S - M*L/2| >= |S_obs - M*L/2|)`` (no normal-tail approximation).
    Returns ``(mean_rank, z_stat, exact_two_sided_p)``.
    """
    n_reps = int(ranks_arr.shape[0])
    if n_reps <= 0 or n_draws <= 0:
        return 0.0, 0.0, 1.0
    mean_rank = float(np.mean(ranks_arr))
    expected_mean = 0.5 * float(n_draws)
    se = math.sqrt(float(n_draws) * float(n_draws + 2) / (12.0 * float(n_reps)))
    z_stat = (mean_rank - expected_mean) / se
    pmf = _discrete_rank_sum_pmf(n_reps, int(n_draws))
    obs_sum = int(np.sum(ranks_arr))
    mean_sum = 0.5 * float(n_reps * n_draws)
    obs_dev = abs(float(obs_sum) - mean_sum)
    support = np.arange(pmf.size, dtype=np.float64)
    tail_mask = np.abs(support - mean_sum) >= (obs_dev - 1e-12)
    two_sided_p = min(max(float(np.sum(pmf[tail_mask])), 0.0), 1.0)
    return mean_rank, float(z_stat), two_sided_p


def discrete_rank_uniformity_test(
    ranks: dict[str, list[int]],
    *,
    n_draws: int,
    n_bins: int = 10,
    alpha: float = 0.05,
    n_mc_sim: int = DEFAULT_ECDF_MC_SIMS,
    mc_seed: int = DEFAULT_ECDF_MC_SEED,
) -> dict[str, Any]:
    """Deterministic un-jittered discrete-rank calibration diagnostics (ADV-020/ADV-070/ADV-091).

    Evaluates three complementary jitter-free tests on integer ranks in ``0 .. n_draws``:
      1. Exact discrete-bin chi-squared goodness-of-fit using exact integer bin
         occupancy over ``0 .. n_draws``.
      2. Exact simultaneous Monte Carlo ECDF envelope and discrete-KS max-deviation
         test accounting for exact cumulative-count correlation across all ``n_draws``
         thresholds (replacing the over-conservative independent-bin Sidak bound).
      3. Exact rank-mean z-test ``z = (mean_rank - L/2) / sqrt(L*(L+2)/(12*M))``
         with exact two-sided p-value and Bonferroni-adjusted family-wise minimum.
    """
    if not ranks:
        raise ValueError("ranks dictionary must be non-empty")
    n_replicates = len(next(iter(ranks.values())))
    if n_replicates <= 0:
        raise ValueError("ranks must contain at least one replicate")
    edges, expected = _rank_bin_expected(
        n_replicates=n_replicates,
        n_draws=n_draws,
        n_bins=n_bins,
    )
    supported = expected > 0.0
    chi2_p: dict[str, float] = {}
    ecdf_p: dict[str, float] = {}
    ks_p: dict[str, float] = {}
    ecdf_diffs: dict[str, float] = {}
    rank_mean_z: dict[str, float] = {}
    rank_mean_p: dict[str, float] = {}
    crit_pointwise_p = 0.0
    crit_max_diff = 1.0

    for name, r_list in ranks.items():
        if len(r_list) != n_replicates:
            raise ValueError(f"inconsistent rank count for {name}: {len(r_list)} != {n_replicates}")
        r_arr = np.asarray(r_list, dtype=int)
        counts, _ = np.histogram(r_arr.astype(float), bins=edges)
        chi2_p[name] = float(
            chisquare(counts[supported], f_exp=expected[supported]).pvalue
        )
        mc_stats = _discrete_ecdf_mc_envelope(
            r_arr, n_draws, n_mc_sim=n_mc_sim, mc_seed=mc_seed, alpha=alpha
        )
        ecdf_p[name] = mc_stats["ecdf_p"]
        ks_p[name] = mc_stats["ks_p"]
        ecdf_diffs[name] = mc_stats["max_diff"]
        crit_pointwise_p = mc_stats["crit_pointwise_p"]
        crit_max_diff = mc_stats["crit_max_diff"]
        _, z_val, p_val = _discrete_rank_mean_z_test(r_arr, n_draws)
        rank_mean_z[name] = z_val
        rank_mean_p[name] = p_val

    min_chi2 = min(chi2_p.values())
    min_ecdf = min(ecdf_p.values())
    min_ks = min(ks_p.values())
    min_rm_p = min(rank_mean_p.values())
    bonf_rm_p = min(1.0, float(len(ranks)) * float(min_rm_p))
    return {
        "chi2_pvalues": chi2_p,
        "ecdf_pvalues": ecdf_p,
        "ks_pvalues": ks_p,
        "max_abs_ecdf_diff_by_param": ecdf_diffs,
        "rank_mean_z": rank_mean_z,
        "rank_mean_pvalues": rank_mean_p,
        "min_chi2_p": float(min_chi2),
        "min_ecdf_p": float(min_ecdf),
        "min_ks_p": float(min_ks),
        "min_rank_mean_p": float(min_rm_p),
        "max_abs_rank_mean_z": float(max(abs(z) for z in rank_mean_z.values())),
        "rank_mean_bonferroni_min_p": float(bonf_rm_p),
        "max_abs_ecdf_diff": float(max(ecdf_diffs.values())),
        "ecdf_within_envelope": bool(min_ecdf > alpha),
        "ks_within_envelope": bool(min_ks > alpha),
        "rank_mean_within_bonferroni_alpha": bool(bonf_rm_p > alpha),
        "ecdf_method": "exact_mc_simultaneous_ecdf_ks",
        "ecdf_mc_simulations": int(n_mc_sim),
        "ecdf_crit_pointwise_p": float(crit_pointwise_p),
        "ks_crit_max_diff": float(crit_max_diff),
        "jitter_free": True,
    }


def _sbc_result_from_replicates(
    *,
    replicate_results: list[dict[str, Any]],
    n_replicates: int,
    n_draws: int,
    n_bins: int,
) -> SbcResult:
    """Aggregate per-replicate fit diagnostics and ranks into calibration tests."""
    ranks: dict[str, list[int]] = {}
    total_div = 0
    max_rhat = 1.0
    min_ess_bulk = math.inf
    nonfinite_replicates = 0

    for result in sorted(replicate_results, key=lambda item: int(item["rep"])):
        total_div += int(result["divergences"])
        rep_rhat = float(result["max_rhat"])
        rep_ess = float(result["min_ess_bulk"])
        if not math.isfinite(rep_rhat) or not math.isfinite(rep_ess):
            nonfinite_replicates += 1
        max_rhat = _update_max_finite(max_rhat, rep_rhat)
        min_ess_bulk = _update_min_finite(min_ess_bulk, rep_ess)
        for name, rank in result["ranks"].items():
            ranks.setdefault(name, []).append(int(rank))

    calibration = discrete_rank_uniformity_test(
        ranks,
        n_draws=n_draws,
        n_bins=n_bins,
    )
    final_ess = math.nan if math.isnan(min_ess_bulk) else (
        0.0 if math.isinf(min_ess_bulk) else float(min_ess_bulk)
    )
    return SbcResult(
        n_replicates=n_replicates,
        n_draws=n_draws,
        n_bins=n_bins,
        ranks=ranks,
        chi2_pvalues=calibration["chi2_pvalues"],
        ecdf_pvalues=calibration["ecdf_pvalues"],
        min_chi2_p=calibration["min_chi2_p"],
        min_ecdf_p=calibration["min_ecdf_p"],
        max_abs_ecdf_diff=calibration["max_abs_ecdf_diff"],
        ecdf_within_envelope=calibration["ecdf_within_envelope"],
        total_divergences=total_div,
        max_rhat=max_rhat,
        min_ess_bulk=final_ess,
        nonfinite_diagnostic_replicates=nonfinite_replicates,
        ks_pvalues=calibration["ks_pvalues"],
        min_ks_p=calibration["min_ks_p"],
        rank_mean_z=calibration["rank_mean_z"],
        rank_mean_pvalues=calibration["rank_mean_pvalues"],
        min_rank_mean_p=calibration["min_rank_mean_p"],
        rank_mean_bonferroni_min_p=calibration["rank_mean_bonferroni_min_p"],
        ecdf_method=calibration["ecdf_method"],
        ecdf_mc_simulations=calibration["ecdf_mc_simulations"],
    )


# ---------------------------------------------------------------------------
# Trajectory-stage Simulation-Based Calibration
# ---------------------------------------------------------------------------


def build_balanced_trajectory_sbc_template(
    *,
    n_platforms: int = 2,
    n_surveillances: int = 2,
    n_epochs: int = 3,
    vary_dose: bool = True,
    vary_vsp: bool = True,
    d0: float = 10.6,
    vsp_ref: float = 0.05,
) -> dict[str, Any]:
    """Small full-factorial trajectory template with staggered trigger timing.

    Two deterministic trigger patterns give within-platform/epoch trigger
    contrasts while keeping the regression small enough for the 200-replicate
    monolithic verification leg. The dynamic infection fields are zero-filled
    here and replaced by exact prior-predictive trajectories in each SBC
    replicate.
    """
    if n_epochs < 3:
        raise ValueError("trajectory SBC requires at least three epochs")
    dose_levels = (d0 - 0.8, d0 + 0.8) if vary_dose else (d0,)
    vsp_levels = (0.03, 1.0) if vary_vsp else (1.0,)
    early = [0, 1] + [2] * (n_epochs - 2)
    late = [0] * (n_epochs - 1) + [1]
    trigger_patterns = (early, late)

    platform: list[int] = []
    surveillance: list[int] = []
    dose_adj: list[float] = []
    vsp_threshold: list[float] = []
    trigger_state: list[list[int]] = []
    cells = product(
        range(1, n_platforms + 1),
        range(1, n_surveillances + 1),
        dose_levels,
        vsp_levels,
    )
    for cell_idx, (p_idx, s_idx, d_val, v_val) in enumerate(cells):
        platform.append(p_idx)
        surveillance.append(s_idx)
        dose_adj.append(float(d_val))
        vsp_threshold.append(float(v_val))
        trigger_state.append(list(trigger_patterns[cell_idx % len(trigger_patterns)]))

    n_runs = len(platform)
    zeros = [[0 for _ in range(n_epochs)] for _ in range(n_runs)]
    prevalence_patterns = (
        (4, 18, 8),
        (0, 10, 4),
        (7, 24, 12),
        (2, 14, 20),
        (5, 8, 6),
    )
    infected_covariate = [
        (
            list(prevalence_patterns[r % len(prevalence_patterns)])
            * ((n_epochs + 2) // 3)
        )[:n_epochs]
        for r in range(n_runs)
    ]
    return {
        "N_runs": n_runs,
        "T": n_epochs,
        "P": n_platforms,
        "S": n_surveillances,
        "grainsize": max(1, n_runs // 4),
        "N_agents": [400] * n_runs,
        "platform": platform,
        "surveillance": surveillance,
        "dose_adj": dose_adj,
        "vsp_threshold": vsp_threshold,
        "seed": [9001 + idx for idx in range(n_runs)],
        "infected": infected_covariate,
        "symptomatic": [list(row) for row in zeros],
        "recovered": [list(row) for row in zeros],
        "new_infections": [list(row) for row in zeros],
        "quarantined": [list(row) for row in zeros],
        "trigger_state": trigger_state,
        "d0": float(d0),
        "vsp_ref": float(vsp_ref),
    }


def _persistent_trigger_masks(trigger_state: list[list[int]]) -> list[list[int]]:
    masks: list[list[int]] = []
    for row in trigger_state:
        trig_on = 0
        mask: list[int] = []
        for state in row:
            if state >= 1:
                trig_on = 1
            mask.append(trig_on)
        masks.append(mask)
    return masks


def _trajectory_vsp_terms(template: dict[str, Any]) -> list[float]:
    terms: list[float] = []
    for r in range(int(template["N_runs"])):
        threshold = float(template["vsp_threshold"][r])
        strength = _trajectory_vsp_strength(threshold, float(template["vsp_ref"]))
        for state in template["trigger_state"][r]:
            vsp_on = 1.0 if threshold < 1.0 and state >= 2 else 0.0
            terms.append(vsp_on * (1.0 + strength))
    return terms


def _trajectory_design_state(template: dict[str, Any]) -> dict[str, Any]:
    """Static activation state implied by the template's transformed data block."""
    masks = _persistent_trigger_masks(template["trigger_state"])
    n_runs = int(template["N_runs"])
    n_epochs = int(template["T"])
    active_arms = sorted(
        {
            int(template["surveillance"][r])
            for r in range(n_runs)
            if any(masks[r])
        }
    )
    platform_trigger_states: dict[tuple[int, int], set[int]] = {}
    for r in range(n_runs):
        p_idx = int(template["platform"][r])
        for t_idx in range(n_epochs):
            platform_trigger_states.setdefault((p_idx, t_idx), set()).add(masks[r][t_idx])
    within_cell_variation = any(len(values) > 1 for values in platform_trigger_states.values())
    n_trig_obs = sum(sum(row) for row in masks)
    has_shared = bool(
        within_cell_variation and 0 < n_trig_obs < n_runs * n_epochs
    )
    vsp_terms = _trajectory_vsp_terms(template)
    return {
        "trigger_masks": masks,
        "active_arms": active_arms,
        "has_shared_trigger_ident": has_shared,
        "has_dose_variation": max(template["dose_adj"]) - min(template["dose_adj"]) > 1e-12,
        "has_vsp_variation": max(vsp_terms) - min(vsp_terms) > 1e-12,
    }


def _sample_zero_sum_vector(rng: np.random.Generator, n_levels: int) -> np.ndarray:
    if n_levels <= 1:
        return np.zeros(n_levels, dtype=float)
    _raw, full = _sample_zero_sum_delta(rng, n_levels)
    return full


def _draw_trajectory_truth(
    template: dict[str, Any],
    rng: np.random.Generator,
) -> dict[str, Any]:
    """Draw exact trajectory-model prior truths in the transformed parameter space."""
    design = _trajectory_design_state(template)
    n_p = int(template["P"])
    n_t = int(template["T"])
    alpha = rng.normal(0.0, 2.0, size=n_p)
    beta_d = float(abs(rng.normal(0.0, 1.0))) if design["has_dose_variation"] else 0.0
    f_unit = _sample_zero_sum_vector(rng, n_t)
    sigma_f = float(rng.exponential(1.0))
    f_vec = sigma_f * f_unit
    gamma = _sample_zero_sum_vector(rng, n_p)

    active_arms = list(design["active_arms"])
    delta_mean = float(rng.normal(0.0, 1.0)) if design["has_shared_trigger_ident"] else 0.0
    active_contrasts = _sample_zero_sum_vector(rng, len(active_arms))
    delta = np.zeros(int(template["S"]), dtype=float)
    for arm, contrast in zip(active_arms, active_contrasts, strict=True):
        delta[arm - 1] = delta_mean + float(contrast)

    eta_vsp = float(abs(rng.normal(0.0, 1.0))) if design["has_vsp_variation"] else 0.0
    phi = float(rng.exponential(1.0))
    return {
        "alpha_platform": alpha,
        "beta_d": beta_d,
        "f": f_vec,
        "sigma_f": sigma_f,
        "gamma_platform": gamma,
        "delta_surveillance_mean": delta_mean,
        "delta_surveillance": delta,
        "eta_vsp": eta_vsp,
        "phi": phi,
        "active_arms": active_arms,
    }


def _trajectory_vsp_strength(threshold: float, vsp_ref: float) -> float:
    if threshold <= 0.0 or vsp_ref <= 0.0:
        return 0.0
    return max(0.0, (vsp_ref - threshold) / vsp_ref)


def _trajectory_cell_log_lambda(
    template: dict[str, Any],
    truth: dict[str, Any],
    trigger_masks: list[list[int]],
    r: int,
    t_idx: int,
) -> float:
    """Exact trajectory regression mean for one fixed-design run/epoch cell."""
    p_idx = int(template["platform"][r]) - 1
    s_idx = int(template["surveillance"][r]) - 1
    n_epochs = int(template["T"])
    state = int(template["trigger_state"][r][t_idx])
    threshold = float(template["vsp_threshold"][r])
    prev_infected = 0 if t_idx == 0 else int(template["infected"][r][t_idx - 1])
    vsp_on = 1.0 if threshold < 1.0 and state >= 2 else 0.0
    strength = _trajectory_vsp_strength(threshold, float(template["vsp_ref"]))
    return (
        float(truth["alpha_platform"][p_idx])
        + float(truth["beta_d"]) * (float(template["d0"]) - float(template["dose_adj"][r]))
        + float(truth["f"][t_idx])
        + float(truth["gamma_platform"][p_idx]) * ((t_idx + 1) / float(n_epochs))
        - float(truth["delta_surveillance"][s_idx]) * float(trigger_masks[r][t_idx])
        - float(truth["eta_vsp"]) * vsp_on * (1.0 + strength)
        + math.log(prev_infected + 1.0)
    )


def _simulate_trajectory_outcomes(
    template: dict[str, Any],
    truth: dict[str, Any],
    rng: np.random.Generator,
) -> dict[str, list[list[int]]]:
    """Simulate conditional NegBin2 outcomes under the trajectory regression.

    ``infected`` is an exogenous covariate in the Stan likelihood, so the
    conditional-SBC design uses the template's bounded prevalence covariate
    instead of recursively feeding outcomes back into that covariate. The
    likelihood being verified remains exact conditional on this fixed design.
    """
    n_runs = int(template["N_runs"])
    n_epochs = int(template["T"])
    infected = [list(row) for row in template["infected"]]
    symptomatic = [[0] * n_epochs for _ in range(n_runs)]
    recovered = [[0] * n_epochs for _ in range(n_runs)]
    new_infections = [[0] * n_epochs for _ in range(n_runs)]
    quarantined = [[0] * n_epochs for _ in range(n_runs)]
    trigger_masks = _persistent_trigger_masks(template["trigger_state"])

    for r in range(n_runs):
        for t_idx in range(n_epochs):
            prev_infected = 0 if t_idx == 0 else infected[r][t_idx - 1]
            log_lambda = _trajectory_cell_log_lambda(template, truth, trigger_masks, r, t_idx)
            mean = math.exp(log_lambda)
            phi = float(truth["phi"])
            y_new = int(rng.negative_binomial(phi, phi / (phi + mean)))
            new_infections[r][t_idx] = y_new
            symptomatic[r][t_idx] = int(rng.binomial(y_new, 0.55))
            recovered[r][t_idx] = int(math.floor(0.5 * prev_infected))
            quarantined[r][t_idx] = int(trigger_masks[r][t_idx] * symptomatic[r][t_idx])
    return {
        "infected": infected,
        "symptomatic": symptomatic,
        "recovered": recovered,
        "new_infections": new_infections,
        "quarantined": quarantined,
    }


def _draw_trajectory_prior_and_simulate(
    template: dict[str, Any],
    rng: np.random.Generator,
) -> tuple[dict[str, float], dict[str, Any]]:
    truth_vec = _draw_trajectory_truth(template, rng)
    sim_data = dict(template)
    sim_data.update(_simulate_trajectory_outcomes(template, truth_vec, rng))

    truth: dict[str, float] = {
        f"alpha_platform[{idx + 1}]": float(val)
        for idx, val in enumerate(truth_vec["alpha_platform"])
    }
    truth["beta_d"] = float(truth_vec["beta_d"])
    truth.update(
        {
            f"f[{idx + 1}]": float(val)
            for idx, val in enumerate(truth_vec["f"])
        }
    )
    truth["sigma_f"] = float(truth_vec["sigma_f"])
    truth.update(
        {
            f"gamma_platform[{idx + 1}]": float(val)
            for idx, val in enumerate(truth_vec["gamma_platform"])
        }
    )
    truth["delta_surveillance_mean"] = float(truth_vec["delta_surveillance_mean"])
    truth.update(
        {
            f"delta_surveillance[{arm}]": float(truth_vec["delta_surveillance"][arm - 1])
            for arm in truth_vec["active_arms"]
        }
    )
    truth["eta_vsp"] = float(truth_vec["eta_vsp"])
    truth["phi"] = float(truth_vec["phi"])
    return truth, sim_data


@lru_cache(maxsize=1)
def _trajectory_cmdstan_model() -> Any:
    from cmdstanpy import CmdStanModel

    return CmdStanModel(stan_file=str(Path(__file__).with_name("norovirus_trajectory.stan")))


def fit_trajectory_cmdstan(
    data: dict[str, Any],
    *,
    chains: int = 4,
    iter_warmup: int = 1000,
    iter_sampling: int = 1000,
    seed: int = 1701,
    adapt_delta: float = DEFAULT_ADAPT_DELTA,
    metric: str = "dense_e",
    max_treedepth: int | None = DEFAULT_TRAJECTORY_MAX_TREEDEPTH,
    show_progress: bool = False,
) -> Any:
    """Sample ``norovirus_trajectory.stan`` through the pinned CmdStan backend.

    The dense Euclidean metric is a sampler adaptation choice only: it leaves
    the target posterior byte-for-byte unchanged while adapting to the strong
    trigger/platform/time correlations in the small Stage-B design.
    """
    model = _trajectory_cmdstan_model()
    return model.sample(
        data=data,
        chains=chains,
        parallel_chains=chains,
        iter_warmup=iter_warmup,
        iter_sampling=iter_sampling,
        seed=seed,
        adapt_delta=adapt_delta,
        metric=metric,
        max_treedepth=max_treedepth,
        show_progress=show_progress,
    )


def _cmdstan_summary_scalar_diagnostic(
    summary: Any,
    *,
    column: str,
    active_params: set[str],
    reducer: Any,
) -> float:
    missing = sorted(active_params - set(str(idx) for idx in summary.index))
    if missing:
        return math.nan
    vals = _finite_diagnostic_values(list(summary.loc[sorted(active_params), column]))
    if vals is None:
        return math.nan
    return float(reducer(vals))


def _cmdstan_scalar_diagnostic(
    fit: Any,
    *,
    column: str,
    active_params: set[str],
    reducer: Any,
) -> float:
    return _cmdstan_summary_scalar_diagnostic(
        fit.summary(), column=column, active_params=active_params, reducer=reducer,
    )


def _cmdstan_active_summary(fit: Any, *, active_params: set[str]) -> Any:
    """Run one stansummary restricted to active truth parameters.

    CmdStan otherwise computes autocorrelations for every generated quantity;
    the outbreak model writes more than one hundred posterior predictive
    probabilities, which makes routine SBC diagnostics dominated by unused
    columns. The selected rows and numerical diagnostics are unchanged.
    """
    if not active_params or not getattr(getattr(fit, "runset", None), "csv_files", None):
        return fit.summary()
    from cmdstanpy.utils import EXTENSION, cmdstan_path

    try:
        cmdstan_root = cmdstan_path()
    except ValueError:
        return fit.summary()
    executable = os.path.join(cmdstan_root, "bin", "stansummary" + EXTENSION)
    with tempfile.TemporaryDirectory() as tmpdir:
        output_path = os.path.join(tmpdir, "stansummary.csv")
        cmd = [executable]
        for name in sorted(active_params):
            cmd.extend(["--include_param", name])
        cmd.extend([
            "--sig_figs=6",
            f"--csv_filename={output_path}",
        ])
        cmd.extend(fit.runset.csv_files)
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            raise RuntimeError(
                "stansummary failed for active SBC parameters: "
                + (proc.stderr or proc.stdout)[-2000:]
            )
        return pd.read_csv(
            output_path,
            delimiter=",",
            header=0,
            index_col=0,
            comment="#",
            float_precision="high",
        )


def _cmdstan_active_rhat_ess(fit: Any, *, active_params: set[str]) -> tuple[float, float]:
    """Read R-hat and ESS from one active-parameter stansummary invocation."""
    summary = _cmdstan_active_summary(fit, active_params=active_params)
    max_rhat = _cmdstan_summary_scalar_diagnostic(
        summary, column="R_hat", active_params=active_params, reducer=max,
    )
    min_ess = _cmdstan_summary_scalar_diagnostic(
        summary, column="ESS_bulk", active_params=active_params, reducer=min,
    )
    return max_rhat, min_ess


def trajectory_fit_max_rhat(fit: Any, *, active_params: set[str]) -> float:
    """Maximum R-hat over exactly the active trajectory truth parameters."""
    return _cmdstan_scalar_diagnostic(
        fit, column="R_hat", active_params=active_params, reducer=max,
    )


def trajectory_fit_min_ess(fit: Any, *, active_params: set[str]) -> float:
    """Minimum bulk ESS over exactly the active trajectory truth parameters."""
    return _cmdstan_scalar_diagnostic(
        fit, column="ESS_bulk", active_params=active_params, reducer=min,
    )


def _fit_trajectory_sbc_replicate(payload: tuple[Any, ...]) -> dict[str, Any]:
    """Fit one deterministic trajectory-SBC replicate and return compact rank evidence."""
    (
        rep,
        truth,
        sim_data,
        chains,
        iter_warmup,
        iter_sampling,
        seed,
        adapt_delta,
        n_thinned_draws,
    ) = payload
    active_params = set(truth.keys())
    fit = fit_trajectory_cmdstan(
        sim_data,
        chains=chains,
        iter_warmup=iter_warmup,
        iter_sampling=iter_sampling,
        seed=seed,
        adapt_delta=adapt_delta,
    )
    rep_rhat, rep_ess = _cmdstan_active_rhat_ess(fit, active_params=active_params)
    thinned = _extract_thinned_draws(fit, list(truth.keys()), n_thinned_draws)
    return {
        "rep": rep,
        "divergences": outbreak_fit_divergences(fit),
        "max_rhat": rep_rhat,
        "min_ess_bulk": rep_ess,
        "ranks": {
            name: int(np.sum(thinned[name] < true_val))
            for name, true_val in truth.items()
        },
    }


def run_trajectory_sbc(
    *,
    n_replicates: int = 32,
    chains: int = 2,
    iter_warmup: int = 200,
    iter_sampling: int = 200,
    n_thinned_draws: int = 39,
    n_bins: int = 4,
    seed: int = 1701,
    adapt_delta: float = DEFAULT_ADAPT_DELTA,
    parallel_workers: int = 1,
) -> SbcResult:
    """Run Simulation-Based Calibration on ``norovirus_trajectory.stan``."""
    rng = np.random.default_rng(seed)
    template = build_balanced_trajectory_sbc_template()

    replicate_specs = []
    for rep in range(n_replicates):
        truth, sim_data = _draw_trajectory_prior_and_simulate(template, rng)
        replicate_specs.append((
            rep,
            truth,
            sim_data,
            chains,
            iter_warmup,
            iter_sampling,
            seed + 20011 * (rep + 1),
            adapt_delta,
            n_thinned_draws,
        ))

    workers = max(1, min(int(parallel_workers), n_replicates))
    if workers > 1:
        _trajectory_cmdstan_model()
        with ProcessPoolExecutor(max_workers=workers) as pool:
            replicate_results = list(pool.map(_fit_trajectory_sbc_replicate, replicate_specs, chunksize=1))
    else:
        replicate_results = [_fit_trajectory_sbc_replicate(spec) for spec in replicate_specs]

    return _sbc_result_from_replicates(
        replicate_results=replicate_results,
        n_replicates=n_replicates,
        n_draws=n_thinned_draws,
        n_bins=n_bins,
    )


def fit_outbreak_cmdstan(
    data: dict[str, Any],
    *,
    chains: int = 4,
    iter_warmup: int = 1000,
    iter_sampling: int = 1000,
    seed: int = 1701,
    adapt_delta: float = DEFAULT_ADAPT_DELTA,
    show_progress: bool = False,
) -> Any:
    """Sample ``norovirus_outbreak.stan`` through the pinned CmdStan backend."""
    model = _outbreak_cmdstan_model()
    return model.sample(
        data=data,
        chains=chains,
        parallel_chains=chains,
        iter_warmup=iter_warmup,
        iter_sampling=iter_sampling,
        seed=seed,
        adapt_delta=adapt_delta,
        show_progress=show_progress,
    )


@lru_cache(maxsize=1)
def _outbreak_cmdstan_model() -> Any:
    from cmdstanpy import CmdStanModel

    return CmdStanModel(stan_file=str(Path(__file__).with_name("norovirus_outbreak.stan")))


def fit_outbreak_backend(
    data: dict[str, Any],
    *,
    backend: str,
    chains: int,
    iter_warmup: int,
    iter_sampling: int,
    seed: int,
    adapt_delta: float = DEFAULT_ADAPT_DELTA,
) -> Any:
    """Dispatch one outbreak fit to the exact local backend or CmdStan."""
    kwargs = {
        "chains": chains,
        "iter_warmup": iter_warmup,
        "iter_sampling": iter_sampling,
        "seed": seed,
        "adapt_delta": adapt_delta,
    }
    if backend == "hmc":
        return fit_outbreak_hmc(data, **kwargs)
    if backend == "cmdstan":
        return fit_outbreak_cmdstan(data, **kwargs)
    raise ValueError(f"unknown outbreak backend: {backend}")


def outbreak_fit_divergences(fit: Any) -> int:
    """Backend-independent post-warmup divergence count."""
    if hasattr(fit, "divergences"):
        return int(np.sum(np.asarray(fit.divergences, dtype=float)))
    divergent = np.asarray(fit.method_variables()["divergent__"], dtype=float)
    return int(np.sum(divergent))


def _is_active_cmdstan_param(idx: str, active_params: set[str] | None) -> bool:
    if active_params is not None:
        if idx in active_params:
            return True
        if idx == "beta_d_raw[1]" and "beta_d" in active_params:
            return True
        return idx == "eta_vsp_raw[1]" and "eta_vsp" in active_params
    return (
        idx in {"beta_d", "beta_d_raw[1]"}
        or idx in {"eta_vsp", "eta_vsp_raw[1]"}
        or idx.startswith("alpha_platform[")
        or idx.startswith("delta_surveillance_raw[")
    )


def _cmdstan_model_parameter_rows(
    summary: Any,
    active_params: set[str] | None = None,
) -> Any:
    """Rows for active outbreak model parameters, excluding inactive constants."""
    names = [idx for idx in summary.index if _is_active_cmdstan_param(str(idx), active_params)]
    return summary.loc[names]


def _finite_diagnostic_values(values: list[Any]) -> list[float] | None:
    """Return finite floats or None when empty or any active diagnostic is NaN/Inf."""
    if not values:
        return None
    out: list[float] = []
    for raw in values:
        if raw is None or isinstance(raw, bool):
            return None
        val = float(raw)
        if not math.isfinite(val):
            return None
        out.append(val)
    return out


def _fit_diagnostic_values(
    fit: Any,
    *,
    hmc_key: str,
    cmdstan_col: str,
    active_params: set[str] | None = None,
) -> list[float] | None:
    diagnostics = getattr(fit, "parameter_diagnostics", None)
    if diagnostics is not None:
        selected = [
            stats.get(hmc_key)
            for name, stats in diagnostics.items()
            if active_params is None or name in active_params
        ]
        return _finite_diagnostic_values(selected)
    rows = _cmdstan_model_parameter_rows(fit.summary(), active_params=active_params)
    return _finite_diagnostic_values(list(rows[cmdstan_col]))


def outbreak_fit_max_rhat(
    fit: Any,
    *,
    active_params: set[str] | None = None,
) -> float:
    """Backend-independent maximum split R-hat; returns NaN on any undefined active value."""
    vals = _fit_diagnostic_values(
        fit, hmc_key="rhat", cmdstan_col="R_hat", active_params=active_params,
    )
    if vals is None:
        return math.nan
    return float(max(vals))


def outbreak_fit_min_ess(
    fit: Any,
    *,
    tail: bool = False,
    active_params: set[str] | None = None,
) -> float:
    """Backend-independent minimum ESS; returns NaN on any undefined active value."""
    vals = _fit_diagnostic_values(
        fit,
        hmc_key="ess_tail" if tail else "ess_bulk",
        cmdstan_col="ESS_tail" if tail else "ESS_bulk",
        active_params=active_params,
    )
    if vals is None:
        return math.nan
    return float(min(vals))


def _update_max_finite(current: float, value: float) -> float:
    if not math.isfinite(current) or not math.isfinite(value):
        return math.nan
    return max(current, value)


def _update_min_finite(current: float, value: float) -> float:
    if math.isnan(current) or not math.isfinite(value):
        return math.nan
    return min(current, value)


def run_outbreak_sbc(
    *,
    n_replicates: int = 32,
    reps_per_cell: int = 3,
    chains: int = 2,
    iter_warmup: int = 200,
    iter_sampling: int = 200,
    n_thinned_draws: int = 39,
    n_bins: int = 4,
    seed: int = 1701,
    vary_dose: bool = True,
    vary_vsp: bool = True,
    adapt_delta: float = DEFAULT_ADAPT_DELTA,
    backend: str = "hmc",
) -> SbcResult:
    """Run Simulation-Based Calibration on ``norovirus_outbreak.stan``."""
    rng = np.random.default_rng(seed)
    template = build_balanced_sbc_template(
        reps_per_cell=reps_per_cell, vary_dose=vary_dose, vary_vsp=vary_vsp,
    )
    replicate_results = []

    for rep in range(n_replicates):
        truth, sim_data = _draw_prior_and_simulate(template, rng)
        active_params = set(truth.keys())
        fit = fit_outbreak_backend(
            sim_data,
            backend=backend,
            chains=chains,
            iter_warmup=iter_warmup,
            iter_sampling=iter_sampling,
            seed=seed + 10007 * (rep + 1),
            adapt_delta=adapt_delta,
        )
        if backend == "cmdstan":
            rep_rhat, rep_ess = _cmdstan_active_rhat_ess(fit, active_params=active_params)
        else:
            rep_rhat = outbreak_fit_max_rhat(fit, active_params=active_params)
            rep_ess = outbreak_fit_min_ess(fit, active_params=active_params)
        thinned = _extract_thinned_draws(fit, list(truth.keys()), n_thinned_draws)
        replicate_results.append({
            "rep": rep,
            "divergences": outbreak_fit_divergences(fit),
            "max_rhat": rep_rhat,
            "min_ess_bulk": rep_ess,
            "ranks": {
                name: int(np.sum(thinned[name] < true_val))
                for name, true_val in truth.items()
            },
        })

    return _sbc_result_from_replicates(
        replicate_results=replicate_results,
        n_replicates=n_replicates,
        n_draws=n_thinned_draws,
        n_bins=n_bins,
    )


def build_prior_shift_datasets(
    *,
    shift_d0: float = 0.5,
    seed: int = 1701,
    reps_per_cell: int = 12,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Construct paired baseline and d0-shifted datasets with ``dose_adj`` held fixed.

    Shifting BOTH ``d0`` and ``dose_adj`` by ``shift_d0`` leaves ``d0 - dose_adj``
    identically unchanged and creates a vacuous tautology (ADV-070). This builder
    shifts ONLY ``d0`` while keeping ``dose_adj`` strictly identical so the
    posterior must exhibit a non-trivial intercept shift (``alpha_shift ≈ alpha_base
    - beta_d * shift_d0``) alongside bounded weak-prior sensitivity on slopes.
    """
    if not math.isfinite(shift_d0) or abs(float(shift_d0)) <= 1e-12:
        raise ValueError("shift_d0 must be finite and non-zero for a non-vacuous prior-shift check")
    rng = np.random.default_rng(seed)
    template = build_balanced_sbc_template(reps_per_cell=reps_per_cell, vary_vsp=True)
    design = build_outbreak_design(template)
    alpha_true = np.array([-0.4, 0.5], dtype=float)
    beta_true = 1.1
    delta_true = np.array([0.45, -0.45], dtype=float)
    eta_true = 0.65
    logit_p = (
        alpha_true[design.platform]
        + beta_true * design.dose_term
        - delta_true[design.surveillance]
        - eta_true * design.vsp_term
    )
    outbreak = (rng.random(design.outbreak.shape[0]) < expit(logit_p)).astype(int).tolist()

    base_data = dict(template)
    base_data["outbreak"] = outbreak
    base_data["dose_adj"] = list(template["dose_adj"])

    shifted_data = dict(base_data)
    shifted_data["d0"] = float(base_data["d0"]) + float(shift_d0)
    shifted_data["dose_adj"] = list(base_data["dose_adj"])
    return base_data, shifted_data


def summarize_prior_shift_fits(
    fit_base: Any,
    fit_shift: Any,
    *,
    base_data: dict[str, Any],
    shifted_data: dict[str, Any],
    shift_d0: float,
) -> dict[str, float | int | bool]:
    """Summarize non-vacuous posterior sensitivity between base and d0-shifted fits."""
    v_base = fit_base.stan_variables()
    v_shift = fit_shift.stan_variables()
    alpha_base = np.mean(v_base["alpha_platform"], axis=0)
    alpha_shift = np.mean(v_shift["alpha_platform"], axis=0)
    beta_base = float(np.mean(v_base["beta_d"]))
    beta_shift = float(np.mean(v_shift["beta_d"]))
    # Under logit_p = alpha_shift + beta_shift * (d0 + shift_d0 - dose_adj),
    # alpha_shift + beta_shift * shift_d0 is the intercept re-centered to d0.
    alpha_recentered = np.mean(
        v_shift["alpha_platform"] + v_shift["beta_d"][:, None] * float(shift_d0),
        axis=0,
    )
    return {
        "d0_base": float(base_data["d0"]),
        "d0_shifted": float(shifted_data["d0"]),
        "dose_adj_unchanged": bool(list(shifted_data["dose_adj"]) == list(base_data["dose_adj"])),
        "max_alpha_diff": float(np.max(np.abs(alpha_base - alpha_shift))),
        "expected_alpha_shift": float(abs(beta_base * float(shift_d0))),
        "alpha_recentered_diff": float(np.max(np.abs(alpha_base - alpha_recentered))),
        "beta_d_diff": float(abs(beta_base - beta_shift)),
        "delta_diff": float(
            np.max(
                np.abs(
                    np.mean(v_base["delta_surveillance"], axis=0)
                    - np.mean(v_shift["delta_surveillance"], axis=0)
                )
            )
        ),
        "eta_vsp_diff": float(
            abs(np.mean(v_base["eta_vsp"]) - np.mean(v_shift["eta_vsp"]))
        ),
        "max_rhat": float(max(outbreak_fit_max_rhat(fit_base), outbreak_fit_max_rhat(fit_shift))),
        "min_ess_bulk": float(min(outbreak_fit_min_ess(fit_base), outbreak_fit_min_ess(fit_shift))),
        "total_divergences": int(
            outbreak_fit_divergences(fit_base) + outbreak_fit_divergences(fit_shift)
        ),
    }


def run_prior_shift_invariance(
    *,
    shift_d0: float = 0.5,
    chains: int = 2,
    iter_warmup: int = 300,
    iter_sampling: int = 400,
    seed: int = 1701,
    adapt_delta: float = DEFAULT_ADAPT_DELTA,
    backend: str = "hmc",
) -> dict[str, float | int | bool]:
    """Check non-vacuous posterior sensitivity under ``d0`` centering shift with fixed ``dose_adj``."""
    base_data, shifted_data = build_prior_shift_datasets(shift_d0=shift_d0, seed=seed)
    fit_base = fit_outbreak_backend(
        base_data,
        backend=backend,
        chains=chains,
        iter_warmup=iter_warmup,
        iter_sampling=iter_sampling,
        seed=seed,
        adapt_delta=adapt_delta,
    )
    fit_shift = fit_outbreak_backend(
        shifted_data,
        backend=backend,
        chains=chains,
        iter_warmup=iter_warmup,
        iter_sampling=iter_sampling,
        seed=seed,
        adapt_delta=adapt_delta,
    )
    return summarize_prior_shift_fits(
        fit_base,
        fit_shift,
        base_data=base_data,
        shifted_data=shifted_data,
        shift_d0=shift_d0,
    )

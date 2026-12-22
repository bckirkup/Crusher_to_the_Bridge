"""Reproducible Simulation-Based Calibration (SBC) and prior-shift invariance harness.

Validates ``norovirus_outbreak.stan`` / ``_hmc_outbreak`` rank uniformity under
exact prior-predictive draws (Talts et al. 2018) using un-jittered discrete-rank
calibration tests (exact discrete chi-squared and simultaneous binomial ECDF
envelope) and verifies non-vacuous posterior sensitivity under ``d0`` centering
shifts while holding ``dose_adj`` fixed (ADV-020, ADV-062, ADV-070).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
from scipy.special import expit
from scipy.stats import binom, chisquare

from picard_framework.analysis.stan._hmc_outbreak import (
    DEFAULT_ADAPT_DELTA,
    build_outbreak_design,
    fit_outbreak_hmc,
)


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
    dose_levels = (d0 - 0.8, d0, d0 + 0.8)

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
    beta_d = float(rng.normal(0.0, 1.0))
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
        if name.startswith("alpha_platform["):
            idx = int(name[name.index("[") + 1 : -1]) - 1
            arr = np.asarray(variables["alpha_platform"][:, idx], dtype=float)
        elif name.startswith("delta_surveillance_raw["):
            idx = int(name[name.index("[") + 1 : -1]) - 1
            arr = np.asarray(variables["delta_surveillance"][:, idx], dtype=float)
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


def _discrete_ecdf_binomial_envelope(
    ranks_arr: np.ndarray,
    n_draws: int,
) -> tuple[float, float]:
    """Exact un-jittered discrete-rank binomial ECDF simultaneous test (Talts et al. 2018).

    For calibrated discrete ranks ``R_1, ..., R_N ~ DiscreteUniform{0, ..., L}``,
    at each integer threshold ``k in 0 .. L - 1`` the cumulative count
    ``C(k) = sum(R_i <= k)`` follows ``Binomial(N, (k + 1) / (L + 1))`` exactly
    with zero random jitter. Returns ``(simultaneous_p, max_abs_ecdf_diff)`` using
    the deterministic Sidak simultaneous envelope across all ``L`` thresholds.
    """
    n_reps = int(ranks_arr.shape[0])
    if n_reps <= 0 or n_draws <= 0:
        return 0.0, 1.0
    int_ranks = np.asarray(ranks_arr, dtype=int)
    if np.any((int_ranks < 0) | (int_ranks > n_draws)):
        raise ValueError(f"SBC ranks out of range [0, {n_draws}]")
    counts = np.bincount(int_ranks, minlength=n_draws + 1)[:n_draws]
    cum = np.cumsum(counts)
    p0 = (np.arange(n_draws, dtype=float) + 1.0) / float(n_draws + 1)
    max_diff = float(np.max(np.abs((cum / float(n_reps)) - p0)))
    p_lo = binom.cdf(cum, n_reps, p0)
    p_hi = binom.sf(cum - 1, n_reps, p0)
    p_two = np.minimum(1.0, 2.0 * np.minimum(p_lo, p_hi))
    min_pointwise = float(np.min(p_two))
    simultaneous_p = float(1.0 - (1.0 - min_pointwise) ** n_draws)
    return simultaneous_p, max_diff


def discrete_rank_uniformity_test(
    ranks: dict[str, list[int]],
    *,
    n_draws: int,
    n_bins: int = 10,
    alpha: float = 0.05,
) -> dict[str, Any]:
    """Deterministic un-jittered discrete-rank calibration diagnostics (ADV-020/ADV-070).

    Replaces jitter-fragile continuous KS testing with:
      1. Exact discrete-bin chi-squared goodness-of-fit using exact integer bin
         occupancy over ``0 .. n_draws``.
      2. Exact un-jittered discrete-rank binomial ECDF simultaneous envelope test
         across all integer thresholds ``0 .. n_draws - 1`` (Talts et al. 2018).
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
    ecdf_diffs: dict[str, float] = {}

    for name, r_list in ranks.items():
        if len(r_list) != n_replicates:
            raise ValueError(f"inconsistent rank count for {name}: {len(r_list)} != {n_replicates}")
        r_arr = np.asarray(r_list, dtype=int)
        counts, _ = np.histogram(r_arr.astype(float), bins=edges)
        chi2_p[name] = float(
            chisquare(counts[supported], f_exp=expected[supported]).pvalue
        )
        sim_p, max_diff = _discrete_ecdf_binomial_envelope(r_arr, n_draws)
        ecdf_p[name] = sim_p
        ecdf_diffs[name] = max_diff

    min_chi2 = min(chi2_p.values())
    min_ecdf = min(ecdf_p.values())
    return {
        "chi2_pvalues": chi2_p,
        "ecdf_pvalues": ecdf_p,
        "max_abs_ecdf_diff_by_param": ecdf_diffs,
        "min_chi2_p": float(min_chi2),
        "min_ecdf_p": float(min_ecdf),
        "max_abs_ecdf_diff": float(max(ecdf_diffs.values())),
        "ecdf_within_envelope": bool(min_ecdf > alpha),
        "jitter_free": True,
    }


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
        return idx == "eta_vsp_raw[1]" and "eta_vsp" in active_params
    return (
        idx == "beta_d"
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
    vary_vsp: bool = True,
    adapt_delta: float = DEFAULT_ADAPT_DELTA,
    backend: str = "hmc",
) -> SbcResult:
    """Run Simulation-Based Calibration on ``norovirus_outbreak.stan``."""
    rng = np.random.default_rng(seed)
    template = build_balanced_sbc_template(
        reps_per_cell=reps_per_cell, vary_vsp=vary_vsp,
    )
    ranks: dict[str, list[int]] = {}
    total_div = 0
    max_rhat = 1.0
    min_ess_bulk = math.inf
    nonfinite_replicates = 0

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
        total_div += outbreak_fit_divergences(fit)
        rep_rhat = outbreak_fit_max_rhat(fit, active_params=active_params)
        rep_ess = outbreak_fit_min_ess(fit, active_params=active_params)
        if not math.isfinite(rep_rhat) or not math.isfinite(rep_ess):
            nonfinite_replicates += 1
        max_rhat = _update_max_finite(max_rhat, rep_rhat)
        min_ess_bulk = _update_min_finite(min_ess_bulk, rep_ess)
        thinned = _extract_thinned_draws(fit, list(truth.keys()), n_thinned_draws)
        for name, true_val in truth.items():
            ranks.setdefault(name, []).append(int(np.sum(thinned[name] < true_val)))

    calibration = discrete_rank_uniformity_test(
        ranks,
        n_draws=n_thinned_draws,
        n_bins=n_bins,
    )

    final_ess = math.nan if math.isnan(min_ess_bulk) else (
        0.0 if math.isinf(min_ess_bulk) else float(min_ess_bulk)
    )
    return SbcResult(
        n_replicates=n_replicates,
        n_draws=n_thinned_draws,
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

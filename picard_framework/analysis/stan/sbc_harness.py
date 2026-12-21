"""Reproducible Simulation-Based Calibration (SBC) and prior-shift invariance harness.

Validates ``norovirus_outbreak.stan`` / ``_hmc_outbreak`` rank uniformity under
exact prior-predictive draws (Talts et al. 2018) and checks that posterior
inferences remain invariant to centering shifts without gauge drift (ADV-020,
ADV-062).
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
from scipy.special import expit
from scipy.stats import chisquare, kstest

from picard_framework.analysis.stan._hmc_outbreak import (
    DEFAULT_ADAPT_DELTA,
    build_outbreak_design,
    fit_outbreak_hmc,
)


@dataclass(frozen=True)
class SbcResult:
    """Rank-uniformity diagnostics across prior-predictive SBC replicates."""

    n_replicates: int
    n_draws: int
    n_bins: int
    ranks: dict[str, list[int]]
    chi2_pvalues: dict[str, float]
    ks_pvalues: dict[str, float]
    min_chi2_p: float
    min_ks_p: float
    total_divergences: int
    max_rhat: float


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


def _rank_uniformity_pvalues(
    ranks: dict[str, list[int]],
    *,
    n_draws: int,
    n_bins: int,
    rng: np.random.Generator,
) -> tuple[dict[str, float], dict[str, float]]:
    """Chi-square and KS p-values against the discrete uniform rank null."""
    chi2_p: dict[str, float] = {}
    ks_p: dict[str, float] = {}
    n_replicates = len(next(iter(ranks.values()), []))
    edges, expected = _rank_bin_expected(
        n_replicates=n_replicates,
        n_draws=n_draws,
        n_bins=n_bins,
    )
    supported = expected > 0.0
    for name, r_list in ranks.items():
        r_arr = np.asarray(r_list, dtype=float)
        counts, _ = np.histogram(r_arr, bins=edges)
        chi2_p[name] = float(
            chisquare(counts[supported], f_exp=expected[supported]).pvalue
        )
        # Randomize within each rank interval so continuous KS is valid.
        u = (r_arr + rng.random(r_arr.shape[0])) / (n_draws + 1.0)
        ks_p[name] = float(kstest(u, "uniform").pvalue)
    return chi2_p, ks_p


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


def _cmdstan_model_parameter_rows(summary: Any) -> Any:
    """Rows for outbreak model parameters, excluding lp__ and generated quantities."""
    names = []
    for idx in summary.index:
        if (
            idx == "beta_d"
            or idx in {"eta_vsp", "eta_vsp_raw[1]"}
            or idx.startswith("alpha_platform[")
            or idx.startswith("delta_surveillance_raw[")
        ):
            names.append(idx)
    return summary.loc[names]


def outbreak_fit_max_rhat(fit: Any) -> float:
    """Backend-independent maximum rank-normalized split R-hat."""
    diagnostics = getattr(fit, "parameter_diagnostics", None)
    if diagnostics:
        return float(max(s["rhat"] for s in diagnostics.values()))
    return float(_cmdstan_model_parameter_rows(fit.summary())["R_hat"].max())


def outbreak_fit_min_ess(fit: Any, *, tail: bool = False) -> float:
    """Backend-independent minimum bulk or tail ESS over model parameters."""
    diagnostics = getattr(fit, "parameter_diagnostics", None)
    if diagnostics:
        key = "ess_tail" if tail else "ess_bulk"
        return float(min(s[key] for s in diagnostics.values()))
    column = "ESS_tail" if tail else "ESS_bulk"
    rows = _cmdstan_model_parameter_rows(fit.summary())
    return float(rows[column].min())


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

    for rep in range(n_replicates):
        truth, sim_data = _draw_prior_and_simulate(template, rng)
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
        max_rhat = max(max_rhat, outbreak_fit_max_rhat(fit))
        thinned = _extract_thinned_draws(fit, list(truth.keys()), n_thinned_draws)
        for name, true_val in truth.items():
            ranks.setdefault(name, []).append(int(np.sum(thinned[name] < true_val)))

    chi2_p, ks_p = _rank_uniformity_pvalues(
        ranks,
        n_draws=n_thinned_draws,
        n_bins=n_bins,
        rng=np.random.default_rng(seed + 91),
    )

    return SbcResult(
        n_replicates=n_replicates,
        n_draws=n_thinned_draws,
        n_bins=n_bins,
        ranks=ranks,
        chi2_pvalues=chi2_p,
        ks_pvalues=ks_p,
        min_chi2_p=min(chi2_p.values()),
        min_ks_p=min(ks_p.values()),
        total_divergences=total_div,
        max_rhat=max_rhat,
    )


def run_prior_shift_invariance(
    *,
    shift_d0: float = 0.5,
    chains: int = 2,
    iter_warmup: int = 300,
    iter_sampling: int = 400,
    seed: int = 1701,
    adapt_delta: float = DEFAULT_ADAPT_DELTA,
    backend: str = "hmc",
) -> dict[str, float]:
    """Check invariance of slope/contrast posteriors under covariate centering shift."""
    rng = np.random.default_rng(seed)
    template = build_balanced_sbc_template(reps_per_cell=12, vary_vsp=True)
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
    shifted_data = dict(base_data)
    shifted_data["d0"] = float(base_data["d0"]) + shift_d0
    shifted_data["dose_adj"] = [float(x) + shift_d0 for x in base_data["dose_adj"]]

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

    v_base = fit_base.stan_variables()
    v_shift = fit_shift.stan_variables()
    return {
        "max_alpha_diff": float(
            np.max(np.abs(np.mean(v_base["alpha_platform"], axis=0) - np.mean(v_shift["alpha_platform"], axis=0)))
        ),
        "beta_d_diff": float(abs(np.mean(v_base["beta_d"]) - np.mean(v_shift["beta_d"]))),
        "delta_diff": float(
            np.max(np.abs(np.mean(v_base["delta_surveillance"], axis=0) - np.mean(v_shift["delta_surveillance"], axis=0)))
        ),
        "eta_vsp_diff": float(abs(np.mean(v_base["eta_vsp"]) - np.mean(v_shift["eta_vsp"]))),
    }

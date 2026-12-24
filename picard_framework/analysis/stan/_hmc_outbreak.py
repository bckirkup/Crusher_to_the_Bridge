"""Exact 4-chain analytical-gradient NUTS/HMC sampler for ``norovirus_outbreak.stan``.

Matches the exact log-posterior of ``norovirus_outbreak.stan`` (PR-04 zero-sum
``delta_surveillance`` parameterization, ``eta_vsp > 0`` log-transform with
Jacobian, exact priors and Bernoulli-logit likelihood) when CmdStan/stanc is
unavailable in the local execution environment, returning a ``CmdStanMCMC``-
compatible wrapper consumed directly by ``summarize_outbreak_fit``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.special import expit, log1p, ndtri

DEFAULT_ADAPT_DELTA = 0.95


@dataclass(frozen=True)
class _OutbreakDesign:
    outbreak: np.ndarray
    platform: np.ndarray
    surveillance: np.ndarray
    dose_term: np.ndarray
    vsp_term: np.ndarray
    n_platforms: int
    n_surveillances: int
    has_dose_variation: bool = True
    has_vsp_variation: bool = True
    dose_term_mean: float = field(init=False)
    vsp_term_mean: float = field(init=False)
    dose_term_centered: np.ndarray = field(init=False)
    vsp_term_centered: np.ndarray = field(init=False)

    def __post_init__(self) -> None:
        d_mean = (
            float(np.mean(self.dose_term))
            if self.has_dose_variation and self.dose_term.size > 0
            else 0.0
        )
        v_mean = (
            float(np.mean(self.vsp_term))
            if self.has_vsp_variation and self.vsp_term.size > 0
            else 0.0
        )
        d_centered = (
            self.dose_term - d_mean
            if self.has_dose_variation
            else np.zeros_like(self.dose_term)
        )
        object.__setattr__(self, "dose_term_mean", d_mean)
        object.__setattr__(self, "vsp_term_mean", v_mean)
        object.__setattr__(self, "dose_term_centered", d_centered)
        object.__setattr__(self, "vsp_term_centered", self.vsp_term - v_mean)

    @property
    def n_free_surv(self) -> int:
        return max(0, self.n_surveillances - 1)

    @property
    def dim(self) -> int:
        return (
            self.n_platforms
            + (1 if self.has_dose_variation else 0)
            + self.n_free_surv
            + (1 if self.has_vsp_variation else 0)
        )


def build_outbreak_design(data: dict[str, Any]) -> _OutbreakDesign:
    """Construct vectorized design arrays matching ``norovirus_outbreak.stan``."""
    outbreak = np.asarray(data["outbreak"], dtype=float)
    platform = np.asarray(data["platform"], dtype=int) - 1
    surveillance = np.asarray(data["surveillance"], dtype=int) - 1
    dose_adj = np.asarray(data["dose_adj"], dtype=float)
    vsp_thr = np.asarray(data["vsp_threshold"], dtype=float)
    d0 = float(data["d0"])
    vsp_ref = float(data["vsp_ref"])
    vsp_on = (vsp_thr < 1.0).astype(float)
    if vsp_ref <= 0.0:
        vsp_strength = np.zeros_like(vsp_thr, dtype=float)
    else:
        vsp_strength = np.where(
            vsp_thr <= 0.0,
            0.0,
            np.maximum(0.0, (vsp_ref - vsp_thr) / vsp_ref),
        )
    dose_term = d0 - dose_adj
    has_dose_variation = bool(dose_term.size > 0 and float(np.ptp(dose_term)) > 1e-12)
    vsp_term = vsp_on * (1.0 + vsp_strength)
    has_vsp_variation = bool(vsp_term.size > 0 and float(np.ptp(vsp_term)) > 1e-12)
    return _OutbreakDesign(
        outbreak=outbreak,
        platform=platform,
        surveillance=surveillance,
        dose_term=dose_term,
        vsp_term=vsp_term,
        n_platforms=int(data["P"]),
        n_surveillances=int(data["S"]),
        has_dose_variation=has_dose_variation,
        has_vsp_variation=has_vsp_variation,
    )


def design_matrix_condition_number(design: _OutbreakDesign) -> tuple[int, float]:
    """Return ``(rank, condition_number)`` for the zero-sum linear predictor."""
    n = design.outbreak.shape[0]
    p_cols = np.zeros((n, design.n_platforms), dtype=float)
    p_cols[np.arange(n), design.platform] = 1.0
    parts = [p_cols]
    if design.has_dose_variation:
        parts.append(design.dose_term[:, None])
    if design.n_free_surv > 0:
        s_cols = np.zeros((n, design.n_free_surv), dtype=float)
        for row_idx, s_idx in enumerate(design.surveillance):
            if s_idx < design.n_free_surv:
                s_cols[row_idx, s_idx] = -1.0
            else:
                s_cols[row_idx, :] = 1.0
        parts.append(s_cols)
    if design.has_vsp_variation:
        parts.append(-design.vsp_term[:, None])
    x = np.hstack(parts)
    svals = np.linalg.svd(x, compute_uv=False)
    rank = int(np.sum(svals > 1e-10 * svals[0]))
    cond = float(svals[0] / svals[-1]) if svals[-1] > 0.0 else float("inf")
    return rank, cond


def _unpack_theta(
    theta: np.ndarray,
    design: _OutbreakDesign,
) -> tuple[np.ndarray, float, np.ndarray, float]:
    p = design.n_platforms
    k = design.n_free_surv
    alpha = theta[:p]
    idx = p
    if design.has_dose_variation:
        beta_d = float(theta[idx])
        idx += 1
    else:
        beta_d = 0.0
    if k == 0:
        delta = np.zeros(1, dtype=float)
    else:
        raw = theta[idx : idx + k]
        delta = np.concatenate([raw, [-float(np.sum(raw))]])
        idx += k
    if design.has_vsp_variation:
        log_eta = float(np.clip(theta[idx], -20.0, 10.0))
        eta = math.exp(log_eta)
    else:
        eta = 0.0
    return alpha, beta_d, delta, eta


def _eval_log_posterior_and_grad(
    theta: np.ndarray,
    design: _OutbreakDesign,
    *,
    centered: bool,
) -> tuple[float, np.ndarray]:
    p = design.n_platforms
    k = design.n_free_surv
    alpha_param, beta_d, delta, eta = _unpack_theta(theta, design)
    d_mean = design.dose_term_mean if centered else 0.0
    v_mean = design.vsp_term_mean if centered else 0.0
    dose_cov = design.dose_term_centered if centered else design.dose_term
    vsp_cov = design.vsp_term_centered if centered else design.vsp_term
    alpha = alpha_param - beta_d * d_mean + eta * v_mean

    logit_p = (
        alpha_param[design.platform]
        + beta_d * dose_cov
        - delta[design.surveillance]
        - eta * vsp_cov
    )
    # Numerically stable Bernoulli-logit log-likelihood
    softplus = np.maximum(logit_p, 0.0) + log1p(np.exp(-np.abs(logit_p)))
    ll = float(np.sum(design.outbreak * logit_p - softplus))
    # Exact Stan priors + Jacobian (+log_eta for eta = exp(log_eta) > 0).
    # Centered shear alpha = alpha_param - beta_d * d_mean + eta * v_mean has det(J) == 1.
    lp_alpha = -0.125 * float(np.sum(alpha * alpha))
    lp_beta = (-0.5 * beta_d * beta_d) if design.has_dose_variation else 0.0
    lp_delta = -0.5 * float(np.sum(delta * delta)) if design.n_surveillances > 1 else 0.0
    lp_eta = (-0.5 * eta * eta + float(theta[-1])) if design.has_vsp_variation else 0.0
    logp = ll + lp_alpha + lp_beta + lp_delta + lp_eta

    resid = design.outbreak - expit(logit_p)
    grad = np.zeros_like(theta)
    np.add.at(grad[:p], design.platform, resid)
    grad[:p] -= 0.25 * alpha
    alpha_sum = float(np.sum(alpha))
    idx = p
    if design.has_dose_variation:
        grad[idx] = float(np.dot(resid, dose_cov)) - beta_d + 0.25 * d_mean * alpha_sum
        idx += 1
    if k > 0:
        d_delta = np.zeros(design.n_surveillances, dtype=float)
        np.add.at(d_delta, design.surveillance, -resid)
        d_delta -= delta
        # Chain rule through delta[S-1] = -sum(delta_raw)
        grad[idx : idx + k] = d_delta[:k] - d_delta[k]
        idx += k
    if design.has_vsp_variation:
        d_eta = -float(np.dot(resid, vsp_cov)) - eta - 0.25 * v_mean * alpha_sum
        grad[idx] = d_eta * eta + 1.0
    return logp, grad


def log_posterior_and_grad(
    theta: np.ndarray,
    design: _OutbreakDesign,
) -> tuple[float, np.ndarray]:
    """Exact unconstrained log-density and gradient for ``norovirus_outbreak.stan``."""
    return _eval_log_posterior_and_grad(theta, design, centered=False)


def log_posterior_and_grad_centered(
    theta_centered: np.ndarray,
    design: _OutbreakDesign,
) -> tuple[float, np.ndarray]:
    """Exact covariate-centered unit-Jacobian log-density and gradient."""
    return _eval_log_posterior_and_grad(theta_centered, design, centered=True)


def _leapfrog(
    q: np.ndarray,
    r: np.ndarray,
    step_size: float,
    inv_mass: np.ndarray,
    design: _OutbreakDesign,
    grad_q: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, float, np.ndarray]:
    r_half = r + 0.5 * step_size * grad_q
    q_new = q + step_size * (inv_mass * r_half)
    logp_new, grad_new = log_posterior_and_grad_centered(q_new, design)
    r_new = r_half + 0.5 * step_size * grad_new
    return q_new, r_new, logp_new, grad_new


def _hamiltonian(
    logp: float,
    r: np.ndarray,
    inv_mass: np.ndarray,
) -> float:
    return logp - 0.5 * float(np.dot(r, inv_mass * r))


def _uturn(
    q_minus: np.ndarray,
    q_plus: np.ndarray,
    r_minus: np.ndarray,
    r_plus: np.ndarray,
    inv_mass: np.ndarray,
) -> bool:
    dq = q_plus - q_minus
    return (
        float(np.dot(dq, inv_mass * r_minus)) < 0.0
        or float(np.dot(dq, inv_mass * r_plus)) < 0.0
    )


def _build_tree(
    q: np.ndarray,
    r: np.ndarray,
    grad: np.ndarray,
    direction: int,
    depth: int,
    step_size: float,
    inv_mass: np.ndarray,
    joint0: float,
    design: _OutbreakDesign,
    rng: np.random.Generator,
) -> dict[str, Any]:
    if depth == 0:
        q1, r1, logp1, grad1 = _leapfrog(
            q, r, direction * step_size, inv_mass, design, grad,
        )
        joint1 = _hamiltonian(logp1, r1, inv_mass)
        delta_h = joint1 - joint0
        divergent = (not math.isfinite(delta_h)) or (delta_h < -1000.0)
        accept_prob = 0.0 if divergent else min(1.0, math.exp(min(0.0, delta_h)))
        log_w = -math.inf if divergent else delta_h
        return {
            "q_minus": q1, "r_minus": r1, "grad_minus": grad1,
            "q_plus": q1, "r_plus": r1, "grad_plus": grad1,
            "q_prop": q1, "logp_prop": logp1, "grad_prop": grad1,
            "log_w": log_w, "valid": not divergent, "divergent": divergent,
            "alpha_sum": accept_prob, "n_alpha": 1,
        }

    left = _build_tree(
        q, r, grad, direction, depth - 1, step_size, inv_mass, joint0, design, rng,
    )
    if not left["valid"]:
        return left

    if direction == -1:
        right = _build_tree(
            left["q_minus"], left["r_minus"], left["grad_minus"],
            direction, depth - 1, step_size, inv_mass, joint0, design, rng,
        )
        q_minus, r_minus, grad_minus = right["q_minus"], right["r_minus"], right["grad_minus"]
        q_plus, r_plus, grad_plus = left["q_plus"], left["r_plus"], left["grad_plus"]
    else:
        right = _build_tree(
            left["q_plus"], left["r_plus"], left["grad_plus"],
            direction, depth - 1, step_size, inv_mass, joint0, design, rng,
        )
        q_minus, r_minus, grad_minus = left["q_minus"], left["r_minus"], left["grad_minus"]
        q_plus, r_plus, grad_plus = right["q_plus"], right["r_plus"], right["grad_plus"]

    log_w_sum = float(np.logaddexp(left["log_w"], right["log_w"]))
    use_right = (
        math.isfinite(right["log_w"])
        and math.isfinite(log_w_sum)
        and rng.random() < math.exp(right["log_w"] - log_w_sum)
    )
    chosen = right if use_right else left
    valid = (
        left["valid"]
        and right["valid"]
        and not _uturn(q_minus, q_plus, r_minus, r_plus, inv_mass)
    )
    return {
        "q_minus": q_minus, "r_minus": r_minus, "grad_minus": grad_minus,
        "q_plus": q_plus, "r_plus": r_plus, "grad_plus": grad_plus,
        "q_prop": chosen["q_prop"],
        "logp_prop": chosen["logp_prop"],
        "grad_prop": chosen["grad_prop"],
        "log_w": log_w_sum,
        "valid": valid,
        "divergent": left["divergent"] or right["divergent"],
        "alpha_sum": left["alpha_sum"] + right["alpha_sum"],
        "n_alpha": left["n_alpha"] + right["n_alpha"],
    }


def _nuts_step(
    q: np.ndarray,
    logp: float,
    grad: np.ndarray,
    step_size: float,
    inv_mass: np.ndarray,
    design: _OutbreakDesign,
    rng: np.random.Generator,
    max_treedepth: int = 8,
) -> tuple[np.ndarray, float, np.ndarray, float, bool]:
    r0 = rng.normal(size=q.shape) / np.sqrt(inv_mass)
    joint0 = _hamiltonian(logp, r0, inv_mass)
    q_minus = q_plus = q
    r_minus = r_plus = r0
    grad_minus = grad_plus = grad
    q_curr, logp_curr, grad_curr = q, logp, grad
    log_w_curr = 0.0
    divergent = False
    alpha_sum = 0.0
    n_alpha = 0

    for depth in range(max_treedepth):
        direction = -1 if rng.random() < 0.5 else 1
        if direction == -1:
            sub = _build_tree(
                q_minus, r_minus, grad_minus, -1, depth,
                step_size, inv_mass, joint0, design, rng,
            )
            q_minus, r_minus, grad_minus = sub["q_minus"], sub["r_minus"], sub["grad_minus"]
        else:
            sub = _build_tree(
                q_plus, r_plus, grad_plus, 1, depth,
                step_size, inv_mass, joint0, design, rng,
            )
            q_plus, r_plus, grad_plus = sub["q_plus"], sub["r_plus"], sub["grad_plus"]
        alpha_sum += sub["alpha_sum"]
        n_alpha += sub["n_alpha"]
        divergent = divergent or sub["divergent"]
        if _accept_subtree(sub, log_w_curr, rng):
            q_curr = sub["q_prop"]
            logp_curr = sub["logp_prop"]
            grad_curr = sub["grad_prop"]
        log_w_curr = float(np.logaddexp(log_w_curr, sub["log_w"]))
        if not sub["valid"] or _uturn(q_minus, q_plus, r_minus, r_plus, inv_mass):
            break

    mean_accept = alpha_sum / max(1, n_alpha)
    return q_curr, logp_curr, grad_curr, mean_accept, divergent


def _accept_subtree(
    sub: dict[str, Any], log_w_curr: float, rng: np.random.Generator,
) -> bool:
    """Only valid finite subtrees consume an acceptance draw."""
    if not sub["valid"] or not math.isfinite(sub["log_w"]):
        return False
    accept = min(1.0, math.exp(min(0.0, sub["log_w"] - log_w_curr)))
    return rng.random() < accept


def _estimate_map_and_inv_mass(design: _OutbreakDesign) -> tuple[np.ndarray, np.ndarray]:
    def neg_obj(theta: np.ndarray) -> tuple[float, np.ndarray]:
        lp, g = log_posterior_and_grad_centered(theta, design)
        return -lp, -g

    res = minimize(
        neg_obj,
        np.zeros(design.dim, dtype=float),
        jac=True,
        method="BFGS",
    )
    q_map = res.x.astype(float)
    # Numerical diagonal Hessian at MAP for stable Euclidean metric
    eps = 1e-4
    diag_h = np.ones(design.dim, dtype=float)
    for j in range(design.dim):
        e = np.zeros(design.dim, dtype=float)
        e[j] = eps
        _, gp = log_posterior_and_grad_centered(q_map + e, design)
        _, gm = log_posterior_and_grad_centered(q_map - e, design)
        curv = -(gp[j] - gm[j]) / (2.0 * eps)
        diag_h[j] = max(0.25, float(curv)) if math.isfinite(curv) else 1.0
    inv_mass = np.clip(1.0 / diag_h, 1e-3, 10.0)
    return q_map, inv_mass


def _run_single_chain(
    design: _OutbreakDesign,
    q_map: np.ndarray,
    inv_mass_init: np.ndarray,
    *,
    iter_warmup: int,
    iter_sampling: int,
    seed: int,
    target_accept: float = DEFAULT_ADAPT_DELTA,
) -> tuple[np.ndarray, int, float]:
    rng = np.random.default_rng(seed)
    q = q_map + rng.normal(scale=0.15, size=design.dim) * np.sqrt(inv_mass_init)
    logp, grad = log_posterior_and_grad_centered(q, design)
    inv_mass = inv_mass_init.copy()

    step_size = 0.25
    mu = math.log(10.0 * step_size)
    log_eps_bar = math.log(step_size)
    h_bar = 0.0
    gamma, t0, kappa = 0.05, 10.0, 0.75
    warmup_draws = np.zeros((iter_warmup, design.dim), dtype=float)

    for m in range(1, iter_warmup + 1):
        q, logp, grad, accept, _ = _nuts_step(
            q, logp, grad, step_size, inv_mass, design, rng,
        )
        warmup_draws[m - 1] = q
        w = 1.0 / (m + t0)
        h_bar = (1.0 - w) * h_bar + w * (target_accept - accept)
        log_eps = mu - (math.sqrt(m) / gamma) * h_bar
        step_size = float(np.clip(math.exp(log_eps), 1e-4, 2.0))
        m_pow = m ** (-kappa)
        log_eps_bar = m_pow * math.log(step_size) + (1.0 - m_pow) * log_eps_bar
        if m == iter_warmup // 2 and m >= 50:
            emp_var = np.var(warmup_draws[m // 2 : m], axis=0)
            inv_mass = np.clip(emp_var, 1e-4, 10.0)

    final_step = float(np.clip(math.exp(log_eps_bar), 1e-4, 2.0))
    samples = np.zeros((iter_sampling, design.dim), dtype=float)
    divergences = 0
    for i in range(iter_sampling):
        q, logp, grad, _, div = _nuts_step(
            q, logp, grad, final_step, inv_mass, design, rng,
        )
        samples[i] = q
        if div:
            divergences += 1
    return samples, divergences, final_step


def _split_chains(chains_arr: np.ndarray) -> np.ndarray:
    _, n = chains_arr.shape
    half = n // 2
    return np.vstack([chains_arr[:, :half], chains_arr[:, half : 2 * half]])


def _rank_normalize(chains_arr: np.ndarray) -> np.ndarray:
    """Vehtari midrank transform: tied draws share the same average rank."""
    flat = chains_arr.ravel()
    order = np.argsort(flat, kind="mergesort")
    sorted_vals = flat[order]
    ranks = np.empty(flat.size, dtype=float)
    i = 0
    n = flat.size
    while i < n:
        j = i + 1
        while j < n and sorted_vals[j] == sorted_vals[i]:
            j += 1
        # 1-based average rank over the tied block [i, j).
        avg = 0.5 * (i + 1 + j)
        ranks[order[i:j]] = avg
        i = j
    u = (ranks - 0.375) / (flat.size + 0.25)
    return ndtri(u).reshape(chains_arr.shape)


def _split_rhat_and_ess_1d(chains_arr: np.ndarray) -> tuple[float, float]:
    split = _split_chains(chains_arr)
    m, n = split.shape
    chain_means = np.mean(split, axis=1)
    chain_vars = np.var(split, axis=1, ddof=1)
    w = float(np.mean(chain_vars))
    b = n * float(np.var(chain_means, ddof=1))
    var_hat = ((n - 1.0) / n) * w + (1.0 / n) * b
    if w <= 0.0:
        return 1.0, float(m * n)
    rhat = math.sqrt(max(1.0, var_hat / w))

    # Geyer initial positive sequence FFT autocorrelation across split chains
    fft_n = 1 << (2 * n - 1).bit_length()
    centered = split - chain_means[:, None]
    f = np.fft.rfft(centered, n=fft_n, axis=1)
    acov = np.fft.irfft(f * np.conj(f), n=fft_n, axis=1)[:, :n] / n
    mean_acov = np.mean(acov, axis=0)
    rho = 1.0 - (w - mean_acov) / var_hat
    rho[0] = 1.0
    tau = -1.0
    for k in range(0, n - 1, 2):
        pair_sum = float(rho[k] + rho[k + 1])
        if pair_sum <= 0.0:
            break
        tau += 2.0 * pair_sum
    ess = float(m * n) / max(1.0, tau)
    return rhat, ess


def compute_mcmc_diagnostics(
    chain_param_dict: dict[str, np.ndarray],
) -> dict[str, dict[str, float]]:
    """Compute Vehtari et al. (2021) rank-normalized split R-hat, bulk/tail ESS."""
    out: dict[str, dict[str, float]] = {}
    for name, arr in chain_param_dict.items():
        if arr.ndim == 2:
            slices = [(name, arr)]
        else:
            slices = [(f"{name}[{j + 1}]", arr[:, :, j]) for j in range(arr.shape[2])]
        for label, mat in slices:
            z = _rank_normalize(mat)
            rhat_bulk, ess_bulk = _split_rhat_and_ess_1d(z)
            folded = _rank_normalize(np.abs(mat - np.median(mat)))
            rhat_folded, _ = _split_rhat_and_ess_1d(folded)
            q05 = np.quantile(mat, 0.05)
            q95 = np.quantile(mat, 0.95)
            _, ess_q05 = _split_rhat_and_ess_1d((mat <= q05).astype(float))
            _, ess_q95 = _split_rhat_and_ess_1d((mat <= q95).astype(float))
            out[label] = {
                "rhat": round(max(rhat_bulk, rhat_folded), 6),
                "ess_bulk": round(ess_bulk, 1),
                "ess_tail": round(min(ess_q05, ess_q95), 1),
                "mean": round(float(np.mean(mat)), 6),
                "sd": round(float(np.std(mat, ddof=1)), 6),
                "q05": round(float(np.quantile(mat, 0.05)), 6),
                "q50": round(float(np.quantile(mat, 0.50)), 6),
                "q95": round(float(np.quantile(mat, 0.95)), 6),
            }
    return out


class HmcOutbreakFit:
    """``CmdStanMCMC``-compatible fit wrapper for ``summarize_outbreak_fit``."""

    def __init__(
        self,
        variables: dict[str, np.ndarray],
        diagnostics: dict[str, dict[str, float]],
        divergences: int,
        step_sizes: list[float],
        rank: int,
        condition_number: float,
        *,
        n_chains: int,
        n_draws: int,
    ) -> None:
        self._variables = variables
        self.parameter_diagnostics = diagnostics
        self.divergences = int(divergences)
        self.step_sizes = list(step_sizes)
        self.design_rank = int(rank)
        self.design_condition_number = float(condition_number)
        self.n_chains = int(n_chains)
        self.n_draws = int(n_draws)

    def stan_variables(self) -> dict[str, np.ndarray]:
        return self._variables

    def draws_pd(self) -> pd.DataFrame:
        """Flatten all Stan variables with explicit chain / draw indices."""
        n = self.n_chains * self.n_draws
        chain = np.repeat(np.arange(1, self.n_chains + 1), self.n_draws)
        draw = np.tile(np.arange(1, self.n_draws + 1), self.n_chains)
        cols: dict[str, np.ndarray] = {
            "chain__": chain,
            "draw__": draw,
        }
        for name, arr in self._variables.items():
            if arr.ndim == 1:
                if arr.shape[0] != n:
                    continue
                cols[name] = arr
            elif arr.ndim == 2 and arr.shape[0] == n:
                for j in range(arr.shape[1]):
                    cols[f"{name}[{j + 1}]"] = arr[:, j]
        return pd.DataFrame(cols)

    def summary(self) -> pd.DataFrame:
        rows = []
        for param, stats in self.parameter_diagnostics.items():
            rows.append({
                "parameter": param,
                "Mean": stats["mean"],
                "StdDev": stats["sd"],
                "5%": stats["q05"],
                "50%": stats["q50"],
                "95%": stats["q95"],
                "N_Eff": stats["ess_bulk"],
                "ESS_tail": stats["ess_tail"],
                "R_hat": stats["rhat"],
            })
        return pd.DataFrame(rows).set_index("parameter")

    def diagnose(self) -> str:
        max_rhat = max(s["rhat"] for s in self.parameter_diagnostics.values())
        min_ess = min(s["ess_bulk"] for s in self.parameter_diagnostics.values())
        return (
            f"HMC/NUTS exact Stan backend: divergences={self.divergences}, "
            f"max_rhat={max_rhat:.4f}, min_ess_bulk={min_ess:.1f}, "
            f"design_rank={self.design_rank}, cond={self.design_condition_number:.2f}"
        )


def fit_outbreak_hmc(
    data: dict[str, Any],
    *,
    chains: int = 4,
    iter_warmup: int = 1000,
    iter_sampling: int = 1000,
    seed: int = 1701,
    adapt_delta: float = DEFAULT_ADAPT_DELTA,
) -> HmcOutbreakFit:
    """Sample ``norovirus_outbreak.stan`` via exact 4-chain NUTS/HMC."""
    design = build_outbreak_design(data)
    rank, cond = design_matrix_condition_number(design)
    q_map, inv_mass_init = _estimate_map_and_inv_mass(design)

    raw_chains = []
    total_div = 0
    step_sizes = []
    for c in range(chains):
        samples, div, eps = _run_single_chain(
            design,
            q_map,
            inv_mass_init,
            iter_warmup=iter_warmup,
            iter_sampling=iter_sampling,
            seed=seed + 1009 * (c + 1),
            target_accept=adapt_delta,
        )
        raw_chains.append(samples)
        total_div += div
        step_sizes.append(round(eps, 6))

    theta_3d = np.stack(raw_chains, axis=0)  # (C, N, D)
    p = design.n_platforms
    k = design.n_free_surv
    alpha_centered_3d = theta_3d[:, :, :p]
    idx = p
    if design.has_dose_variation:
        beta_3d = theta_3d[:, :, idx]
        idx += 1
    else:
        beta_3d = np.zeros((chains, iter_sampling), dtype=float)
    if k == 0:
        raw_d = np.zeros((chains, iter_sampling, 0), dtype=float)
        delta_3d = np.zeros((chains, iter_sampling, 1), dtype=float)
    else:
        raw_d = theta_3d[:, :, idx : idx + k]
        last_d = -np.sum(raw_d, axis=2, keepdims=True)
        delta_3d = np.concatenate([raw_d, last_d], axis=2)
        idx += k
    if design.has_vsp_variation:
        eta_3d = np.exp(theta_3d[:, :, idx])
    else:
        eta_3d = np.zeros((chains, iter_sampling), dtype=float)
    alpha_3d = (
        alpha_centered_3d
        - beta_3d[:, :, None] * design.dose_term_mean
        + eta_3d[:, :, None] * design.vsp_term_mean
    )

    diag_inputs: dict[str, np.ndarray] = {
        "alpha_platform": alpha_3d,
    }
    if design.has_dose_variation:
        diag_inputs["beta_d"] = beta_3d
    if design.has_vsp_variation:
        diag_inputs["eta_vsp"] = eta_3d
    if k > 0:
        diag_inputs["delta_surveillance_raw"] = raw_d
    diagnostics = compute_mcmc_diagnostics(diag_inputs)

    # Flatten chains into (C*N, ...) for CmdStanMCMC-compatible stan_variables()
    alpha_flat = alpha_3d.reshape(-1, p)
    beta_flat = beta_3d.reshape(-1)
    delta_flat = delta_3d.reshape(-1, design.n_surveillances)
    eta_flat = eta_3d.reshape(-1)
    logit_pred = (
        alpha_flat[:, design.platform]
        + beta_flat[:, None] * design.dose_term[None, :]
        - delta_flat[:, design.surveillance]
        - eta_flat[:, None] * design.vsp_term[None, :]
    )
    variables = {
        "alpha_platform": alpha_flat,
        "beta_d": beta_flat,
        "delta_surveillance": delta_flat,
        "eta_vsp": eta_flat,
        "platform_risk": expit(alpha_flat),
        "vsp_compression": np.exp(eta_flat),
        "pred_outbreak_prob": expit(logit_pred),
    }
    return HmcOutbreakFit(
        variables=variables,
        diagnostics=diagnostics,
        divergences=total_div,
        step_sizes=step_sizes,
        rank=rank,
        condition_number=cond,
        n_chains=chains,
        n_draws=iter_sampling,
    )

"""Stage-0 PR-04 Stan algebraic identifiability and synthetic recovery tests (ADV-020)."""

from __future__ import annotations

import math
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from picard_framework.analysis import synthetic_recovery_postprocess as sr

REPO = Path(__file__).resolve().parent.parent
STAN_DIR = REPO / "picard_framework/analysis/stan"


def _stan_block(text: str, block_name: str) -> str:
    match = re.search(rf"\b{re.escape(block_name)}\s*\{{", text)
    assert match is not None, f"Missing Stan block {block_name!r}"
    depth = 1
    idx = match.end()
    while idx < len(text) and depth > 0:
        if text[idx] == "{":
            depth += 1
        elif text[idx] == "}":
            depth -= 1
        idx += 1
    assert depth == 0, f"Unclosed Stan block {block_name!r}"
    return text[match.end():idx - 1]


def test_synthetic_recovery_latent_stan_fixes_intercept_and_is_full_rank() -> None:
    """ADV-020: synthetic_recovery_latent.stan eliminates the (dose_adj, intercept) ridge."""
    stan = (STAN_DIR / "synthetic_recovery_latent.stan").read_text(encoding="utf-8")
    data_blk = _stan_block(stan, "data")
    params_blk = _stan_block(stan, "parameters")
    model_blk = _stan_block(stan, "model")
    assert "real intercept_fixed;" in data_blk
    assert "real beta_alpha_main_fixed;" in data_blk
    assert "real intercept;" not in params_blk
    assert "array[has_dose_variation] real dose_adj_raw;" in params_blk
    assert "alpha_c" in params_blk
    assert "beta_alpha_main_fixed * (alpha_c - a0)" in model_blk

    # Algebraic SVD check: old [1, -beta_d, beta_as * log_n_c] is rank 2 (<3),
    # new with density main + size interaction is full rank 2.
    log_n_c = np.array([-0.8, -0.4, 0.0, 0.4, 0.8])
    beta_d, beta_am, beta_as = 1.2, 0.9, 0.8
    old_jac = np.column_stack([
        np.ones_like(log_n_c),
        np.full_like(log_n_c, -beta_d),
        beta_as * log_n_c,
    ])
    new_jac = np.column_stack([
        np.full_like(log_n_c, -beta_d),
        beta_am + beta_as * log_n_c,
    ])
    assert np.linalg.matrix_rank(old_jac) == 2  # Rank-deficient in 3 parameters
    assert np.linalg.matrix_rank(new_jac) == 2  # Full rank in 2 parameters
    assert np.linalg.cond(new_jac) < 10.0


def test_norovirus_outbreak_stan_imposes_zero_sum_surveillance_identifiability() -> None:
    """ADV-020: norovirus_outbreak.stan breaks alpha_platform - delta_surveillance shift invariance."""
    stan = (STAN_DIR / "norovirus_outbreak.stan").read_text(encoding="utf-8")
    params_blk = _stan_block(stan, "parameters")
    tp_blk = _stan_block(stan, "transformed parameters")

    assert "vector[S - 1] delta_surveillance_raw;" in params_blk
    assert "vector[S] delta_surveillance;" not in params_blk
    assert "-sum(delta_surveillance_raw)" in tp_blk

    # Algebraic SVD check across P=3 platforms, S=3 surveillance strategies
    P, S = 3, 3
    rows_old = []
    rows_new = []
    rng = np.random.default_rng(7)
    for p in range(P):
        for s in range(S):
            for dose in (10.0, 11.0):
                for vsp_on in (0.0, 1.0):
                    plat_vec = np.zeros(P)
                    plat_vec[p] = 1.0
                    surv_old = np.zeros(S)
                    surv_old[s] = -1.0
                    # Zero-sum contrast coding: s < S-1 -> -e_s; s == S-1 -> +1_{S-1}
                    surv_new = np.zeros(S - 1)
                    if s < S - 1:
                        surv_new[s] = -1.0
                    else:
                        surv_new[:] = 1.0
                    cov = np.array([10.5 - dose, -vsp_on * (1.0 + rng.uniform(0.0, 0.2))])
                    rows_old.append(np.concatenate([plat_vec, surv_old, cov]))
                    rows_new.append(np.concatenate([plat_vec, surv_new, cov]))

    X_old = np.vstack(rows_old)
    X_new = np.vstack(rows_new)
    assert np.linalg.matrix_rank(X_old) == X_old.shape[1] - 1  # Exact rank-1 nullspace
    assert np.linalg.matrix_rank(X_new) == X_new.shape[1]      # Full column rank!
    assert np.linalg.svd(X_new, compute_uv=False)[-1] > 0.1


def _synthetic_latent_data(
    *,
    true_dose: float,
    true_alpha: float,
    intercept_fixed: float,
    beta_d: float,
    beta_am: float,
    beta_as: float,
    n_runs: int,
    seed: int,
) -> dict:
    rng = np.random.default_rng(seed)
    d0 = sr.DEFAULT_D0
    a0 = sr.DEFAULT_A0
    log_n = rng.uniform(np.log(400.0), np.log(5000.0), size=n_runs)
    log_n_c = log_n - np.mean(log_n)
    logit_p = (
        intercept_fixed
        + beta_d * (d0 - true_dose)
        + beta_am * (true_alpha - a0)
        + beta_as * (true_alpha - a0) * log_n_c
    )
    probs = 1.0 / (1.0 + np.exp(-logit_p))
    outbreak = (rng.random(n_runs) < probs).astype(int).tolist()
    return {
        "N_runs": n_runs,
        "outbreak": outbreak,
        "log_n_c": log_n_c.tolist(),
        "d0": d0,
        "a0": a0,
        "beta_d_fixed": beta_d,
        "beta_alpha_main_fixed": beta_am,
        "beta_alpha_size_fixed": beta_as,
        "intercept_fixed": intercept_fixed,
    }


def test_latent_numpy_recovers_known_dose_and_alpha_without_ridge_drift(
    tmp_path: Path, monkeypatch,
) -> None:
    """End-to-end synthetic recovery of (dose_adj, alpha_c) with anchored intercept."""
    true_dose = 10.1
    true_alpha = 0.95
    data = _synthetic_latent_data(
        true_dose=true_dose,
        true_alpha=true_alpha,
        intercept_fixed=0.25,
        beta_d=1.5,
        beta_am=0.8,
        beta_as=1.4,
        n_runs=600,
        seed=1701,
    )
    monkeypatch.chdir(tmp_path)
    res = sr._fit_latent_numpy(
        data,
        "latent_recovery",
        chains=2,
        iter_warmup=600,
        iter_sampling=800,
        seed=42,
    )
    assert res["status"] == "ok"
    draws = res["draws"]
    assert list(draws.columns) == ["dose_adj", "alpha_c"]
    assert abs(float(draws["dose_adj"].median()) - true_dose) < 0.20
    assert abs(float(draws["alpha_c"].median()) - true_alpha) < 0.20


def test_latent_numpy_keeps_dose_stable_across_density_exponents(
    tmp_path: Path, monkeypatch,
) -> None:
    """Same true dose at two densities must not dump density shift into dose_adj."""
    true_dose = 10.6
    intercept_fixed = 0.1
    beta_d, beta_am, beta_as = 1.4, 1.1, 1.2
    medians = []
    monkeypatch.chdir(tmp_path)
    for alpha, seed in ((0.75, 11), (1.0, 22)):
        data = _synthetic_latent_data(
            true_dose=true_dose,
            true_alpha=alpha,
            intercept_fixed=intercept_fixed,
            beta_d=beta_d,
            beta_am=beta_am,
            beta_as=beta_as,
            n_runs=700,
            seed=seed,
        )
        res = sr._fit_latent_numpy(
            data,
            f"latent_a{alpha}",
            chains=2,
            iter_warmup=500,
            iter_sampling=700,
            seed=seed,
        )
        assert res["status"] == "ok"
        medians.append(float(res["draws"]["dose_adj"].median()))
    assert abs(medians[0] - true_dose) < 0.25
    assert abs(medians[1] - true_dose) < 0.25
    assert abs(medians[0] - medians[1]) < 0.30


def test_stage_a_latent_anchors_read_platform_mean_and_density_slope() -> None:
    draws = pd.DataFrame({
        "alpha_platform[1]": [0.2, 0.4],
        "alpha_platform[2]": [0.6, 0.8],
        "beta_alpha": [1.0, 1.5],
        "beta_d": [0.5, 0.5],
    })
    intercept, beta_main = sr._stage_a_latent_anchors({"draws": draws})
    assert intercept == pytest.approx(0.5)
    assert beta_main == pytest.approx(1.25)
    assert sr._stage_a_latent_anchors({}) == (0.0, 0.0)
    assert sr._stage_a_latent_anchors({"draws": pd.DataFrame({"beta_d": [1.0]})}) == (
        0.0, 0.0,
    )


def test_fit_latent_per_vector_forwards_stage_a_anchors(tmp_path: Path, monkeypatch) -> None:
    """Production handoff must pass intercept + density main effect into latent data."""
    captured: dict = {}

    def fake_cmdstan(*_args, **_kwargs):
        return {"status": "failed", "engine": "cmdstan_missing"}

    def fake_numpy(data, out_dir, **_kwargs):
        captured.update(data)
        return {
            "status": "ok",
            "engine": "numpy_rw_mh",
            "draws": pd.DataFrame({"dose_adj": [10.6], "alpha_c": [0.75]}),
        }

    monkeypatch.setattr(sr, "_fit_cmdstan", fake_cmdstan)
    monkeypatch.setattr(sr, "_fit_latent_numpy", fake_numpy)
    monkeypatch.chdir(tmp_path)
    rows = [
        {
            "parameter_vector": "ridge_3",
            "platform_id": "mega_cruise_5000",
            "num_agents": 5000,
            "outbreak_occurred": 1,
        },
        {
            "parameter_vector": "ridge_3",
            "platform_id": "expedition_120",
            "num_agents": 120,
            "outbreak_occurred": 0,
        },
    ]
    recovery = sr.fit_latent_per_vector(
        rows,
        "latent_out",
        beta_d=0.7,
        beta_alpha_size=0.4,
        chains=1,
        iter_warmup=10,
        iter_sampling=10,
        seed=1,
        show_progress=False,
        intercept_fixed=0.33,
        beta_alpha_main=0.91,
    )
    assert len(recovery) == 1
    assert recovery[0]["status"] == "ok"
    assert captured["intercept_fixed"] == pytest.approx(0.33)
    assert captured["beta_alpha_main_fixed"] == pytest.approx(0.91)
    assert captured["beta_d_fixed"] == pytest.approx(0.7)
    assert captured["beta_alpha_size_fixed"] == pytest.approx(0.4)
    assert abs(sum(captured["log_n_c"])) < 1e-9


def test_rw_mh_uniform_stationarity_preserves_detailed_balance() -> None:
    """ADV-062: _rw_mh rejects out-of-bounds proposals (0% boundary pile-up, <1% SD bias)."""
    lo, hi = 0.2, 1.5
    analytical_sd = (hi - lo) / np.sqrt(12.0)

    def flat_log_post(_theta: np.ndarray) -> float:
        return 0.0

    draws, accept_rate = sr._rw_mh(
        flat_log_post,
        np.array([0.85]),
        n_warmup=5_000,
        n_sample=80_000,
        step=0.25,
        seed=20261220,
        lower=np.array([lo]),
        upper=np.array([hi]),
    )
    vals = draws[:, 0]
    boundary_hits = int(np.sum((vals == lo) | (vals == hi)))
    emp_sd = float(np.std(vals, ddof=1))
    emp_mean = float(np.mean(vals))
    rel_sd_err = abs(emp_sd - analytical_sd) / analytical_sd

    assert boundary_hits == 0
    assert float(np.min(vals)) > lo
    assert float(np.max(vals)) < hi
    assert rel_sd_err < 0.01, f"Uniform SD error {rel_sd_err:.4f} >= 0.01 (emp={emp_sd:.5f}, true={analytical_sd:.5f})"
    assert abs(emp_mean - 0.5 * (lo + hi)) < 0.02
    assert 0.5 < accept_rate < 0.95


def test_sentinel_fleet_stan_embark_persons_signature_matches_data_block() -> None:
    """ADV-062: voyage_incidence embark_persons type matches array[V, G] real<lower=0>."""
    stan = (STAN_DIR / "sentinel_fleet.stan").read_text(encoding="utf-8")
    funcs_blk = _stan_block(stan, "functions")
    data_blk = _stan_block(stan, "data")
    assert "array[V, G] real<lower=0> embark_persons;" in data_blk
    assert "array[] real embark_persons" in funcs_blk
    assert "vector embark_persons" not in funcs_blk


def test_norovirus_outbreak_stan_full_rank_when_vsp_threshold_constant() -> None:
    """ADV-062 / ADV-020: constant vsp_threshold drops collinear eta_vsp and preserves full rank."""
    from picard_framework.analysis.stan._hmc_outbreak import (
        build_outbreak_design,
        design_matrix_condition_number,
        fit_outbreak_hmc,
    )
    from picard_framework.analysis.stan.sbc_harness import build_balanced_sbc_template

    stan = (STAN_DIR / "norovirus_outbreak.stan").read_text(encoding="utf-8")
    td_blk = _stan_block(stan, "transformed data")
    params_blk = _stan_block(stan, "parameters")
    assert "has_vsp_variation" in td_blk
    assert "array[has_vsp_variation] real<lower=0> eta_vsp_raw;" in params_blk

    # Constant vsp_threshold = 0.05 across all rows -> must drop eta_vsp and keep full rank
    const_data = build_balanced_sbc_template(
        n_platforms=4, n_surveillances=2, reps_per_cell=3, vary_vsp=False,
    )
    rng = np.random.default_rng(1701)
    const_data["outbreak"] = rng.integers(0, 2, size=const_data["N_runs"]).tolist()
    const_design = build_outbreak_design(const_data)
    assert not const_design.has_vsp_variation
    rank_c, cond_c = design_matrix_condition_number(const_design)
    assert rank_c == const_design.dim == 4 + 1 + 1
    assert cond_c < 20.0

    fit_c = fit_outbreak_hmc(
        const_data, chains=2, iter_warmup=150, iter_sampling=150, seed=7,
    )
    assert fit_c.design_rank == const_design.dim
    assert np.allclose(fit_c.stan_variables()["eta_vsp"], 0.0, atol=0.0)
    assert np.allclose(fit_c.stan_variables()["vsp_compression"], 1.0, atol=0.0)

    # Varying vsp_threshold -> eta_vsp active and full rank
    var_data = build_balanced_sbc_template(
        n_platforms=4, n_surveillances=2, reps_per_cell=3, vary_vsp=True,
    )
    var_design = build_outbreak_design(var_data)
    assert var_design.has_vsp_variation
    rank_v, cond_v = design_matrix_condition_number(var_design)
    assert rank_v == var_design.dim == 4 + 1 + 1 + 1
    assert cond_v < 25.0


def test_boundary_stan_models_impose_zero_sum_surveillance_contrasts() -> None:
    """ADV-020: sister boundary Stan models carry the same zero-sum contrast constraint."""
    for filename in ("boundary_outbreak.stan", "boundary_ar.stan"):
        stan = (STAN_DIR / filename).read_text(encoding="utf-8")
        params_blk = _stan_block(stan, "parameters")
        tp_blk = _stan_block(stan, "transformed parameters")
        assert "vector[S - 1] delta_surveillance_raw;" in params_blk, filename
        assert "vector[S] delta_surveillance;" not in params_blk, filename
        assert "-sum(delta_surveillance_raw)" in tp_blk, filename


def test_default_adapt_delta_at_least_095_across_fitters() -> None:
    """ADV-062: default target acceptance / adapt_delta >= 0.95 across Stan & HMC fitters."""
    import inspect

    from picard_framework.analysis.stan import _hmc_outbreak, fit_norovirus_outbreak

    assert _hmc_outbreak.DEFAULT_ADAPT_DELTA >= 0.95
    sig_hmc = inspect.signature(_hmc_outbreak.fit_outbreak_hmc)
    assert sig_hmc.parameters["adapt_delta"].default >= 0.95
    sig_outbreak = inspect.signature(fit_norovirus_outbreak.fit_model)
    assert sig_outbreak.parameters["adapt_delta"].default >= 0.95
    sig_cmdstan = inspect.signature(sr._fit_cmdstan)
    assert sig_cmdstan.parameters["adapt_delta"].default >= 0.95


def test_sbc_rank_null_uses_discrete_bin_occupancy() -> None:
    """39 draws and 3 bins hold 14/13/13 ranks, not equal thirds."""
    from picard_framework.analysis.stan.sbc_harness import _rank_bin_expected

    _edges, expected = _rank_bin_expected(n_replicates=40, n_draws=39, n_bins=3)
    occupancy = [int(round(value)) for value in expected]
    assert occupancy == [14, 13, 13]
    assert sum(occupancy) == 40


def test_sbc_rank_uniformity_and_prior_shift_invariance() -> None:
    """ADV-062 / ADV-020: SBC rank uniformity p > 0.05 and covariate-shift invariance."""
    from picard_framework.analysis.stan.sbc_harness import (
        run_outbreak_sbc,
        run_prior_shift_invariance,
    )

    sbc = run_outbreak_sbc(
        n_replicates=48,
        reps_per_cell=3,
        chains=2,
        iter_warmup=200,
        iter_sampling=200,
        n_thinned_draws=39,
        n_bins=4,
        seed=1701,
    )
    assert sbc.total_divergences == 0
    assert sbc.min_chi2_p > 0.05, f"SBC chi2 p-values failed uniformity: {sbc.chi2_pvalues}"
    assert sbc.min_ecdf_p > 0.05, f"SBC discrete ECDF failed uniformity: {sbc.ecdf_pvalues}"
    assert sbc.ecdf_within_envelope is True

    shift = run_prior_shift_invariance(
        shift_d0=0.5, chains=2, iter_warmup=200, iter_sampling=250, seed=1701,
    )
    assert shift["dose_adj_unchanged"] is True
    assert shift["max_alpha_diff"] >= 0.25 * 0.5
    assert shift["alpha_recentered_diff"] <= 0.15
    assert shift["beta_d_diff"] <= 0.15
    assert shift["delta_diff"] <= 0.15
    assert shift["eta_vsp_diff"] <= 0.15


def test_cmdstan_compiles_and_cross_verifies_hmc_outbreak(tmp_path: Path) -> None:
    """ADV-062: CmdStan compiles sentinel_fleet.stan + norovirus_outbreak.stan and matches HMC."""
    import pytest

    from picard_framework.analysis.stan._data import cmdstan_available
    from picard_framework.analysis.stan._hmc_outbreak import fit_outbreak_hmc
    from picard_framework.analysis.stan.sbc_harness import build_balanced_sbc_template

    if not cmdstan_available():
        pytest.skip("CmdStan not installed in this environment")

    from cmdstanpy import CmdStanModel

    # 1. Both Stan models must compile cleanly
    CmdStanModel(stan_file=str(STAN_DIR / "sentinel_fleet.stan"))
    outbreak_model = CmdStanModel(stan_file=str(STAN_DIR / "norovirus_outbreak.stan"))

    # 2. Cross-verify CmdStan vs _hmc_outbreak on both varying and constant vsp_threshold
    for vary_vsp in (True, False):
        data = build_balanced_sbc_template(
            n_platforms=2, n_surveillances=2, reps_per_cell=10, vary_vsp=vary_vsp,
        )
        rng = np.random.default_rng(42 if vary_vsp else 43)
        data["outbreak"] = rng.integers(0, 2, size=data["N_runs"]).tolist()
        stan_fit = outbreak_model.sample(
            data=data,
            chains=2,
            iter_warmup=400,
            iter_sampling=500,
            seed=1701,
            adapt_delta=0.95,
            show_progress=False,
        )
        hmc_fit = fit_outbreak_hmc(
            data, chains=2, iter_warmup=400, iter_sampling=500, seed=1701, adapt_delta=0.95,
        )
        sv = stan_fit.stan_variables()
        hv = hmc_fit.stan_variables()
        assert np.allclose(
            np.mean(sv["alpha_platform"], axis=0),
            np.mean(hv["alpha_platform"], axis=0),
            atol=0.15,
        )
        assert abs(float(np.mean(sv["beta_d"])) - float(np.mean(hv["beta_d"]))) < 0.12
        assert np.allclose(
            np.mean(sv["delta_surveillance"], axis=0),
            np.mean(hv["delta_surveillance"], axis=0),
            atol=0.12,
        )
        assert abs(float(np.mean(sv["eta_vsp"])) - float(np.mean(hv["eta_vsp"]))) < 0.12


def _trajectory_centering_means(data: dict) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Empirical per-platform covariate means matching the Stan transformed-data block."""
    n_platforms = int(data["P"])
    n_epochs = int(data["T"])
    sums = np.zeros((4, n_platforms), dtype=float)
    counts = np.zeros(n_platforms, dtype=float)
    for r in range(int(data["N_runs"])):
        p_idx = int(data["platform"][r]) - 1
        trig_on = 0
        threshold = float(data["vsp_threshold"][r])
        if threshold <= 0.0 or float(data["vsp_ref"]) <= 0.0:
            strength = 0.0
        else:
            strength = max(0.0, (float(data["vsp_ref"]) - threshold) / float(data["vsp_ref"]))
        for t_idx in range(n_epochs):
            state = int(data["trigger_state"][r][t_idx])
            if state >= 1:
                trig_on = 1
            vsp_on = 1.0 if threshold < 1.0 and state >= 2 else 0.0
            counts[p_idx] += 1.0
            sums[0, p_idx] += float(data["d0"]) - float(data["dose_adj"][r])
            sums[1, p_idx] += (t_idx + 1.0) / n_epochs
            sums[2, p_idx] += float(trig_on)
            sums[3, p_idx] += vsp_on * (1.0 + strength)
    means = sums / counts[None, :]
    return means[0], means[1], means[2], means[3]


def _zero_sum_orthonormal(values: np.ndarray) -> np.ndarray:
    """Python mirror of the Stan Helmert zero-sum coordinate expansion."""
    out = np.zeros(values.size + 1, dtype=float)
    for j_one_based, value in enumerate(values, start=1):
        scale = math.sqrt(j_one_based * (j_one_based + 1.0))
        out[:j_one_based] += value / scale
        out[j_one_based] -= value * j_one_based / scale
    return out


def _trajectory_original_reference_log_density(
    data: dict,
    *,
    alpha_platform: np.ndarray,
    beta_d: float,
    f_unit: np.ndarray,
    sigma_f: float,
    gamma_platform: np.ndarray,
    delta_mean: float,
    delta_contrast: np.ndarray,
    eta_vsp: float,
    phi: float,
) -> float:
    """Parameter-dependent part of the pre-centering trajectory log density."""
    f_vec = sigma_f * f_unit
    lp = -0.125 * float(np.sum(alpha_platform * alpha_platform))
    lp += -0.5 * beta_d * beta_d
    lp += -0.5 * float(np.sum(f_unit * f_unit))
    lp += -sigma_f
    lp += -0.5 * float(np.sum(gamma_platform * gamma_platform))
    lp += -0.5 * delta_mean * delta_mean
    lp += -0.5 * float(np.sum(delta_contrast * delta_contrast))
    lp += -0.5 * eta_vsp * eta_vsp
    lp += -phi

    n_epochs = int(data["T"])
    log_phi = math.log(phi)
    for r in range(int(data["N_runs"])):
        p_idx = int(data["platform"][r]) - 1
        s_idx = int(data["surveillance"][r]) - 1
        trig_on = 0
        threshold = float(data["vsp_threshold"][r])
        if threshold <= 0.0 or float(data["vsp_ref"]) <= 0.0:
            strength = 0.0
        else:
            strength = max(0.0, (float(data["vsp_ref"]) - threshold) / float(data["vsp_ref"]))
        for t_idx in range(n_epochs):
            state = int(data["trigger_state"][r][t_idx])
            if state >= 1:
                trig_on = 1
            prev_infected = 0 if t_idx == 0 else int(data["infected"][r][t_idx - 1])
            vsp_on = 1.0 if threshold < 1.0 and state >= 2 else 0.0
            vsp_term = vsp_on * (1.0 + strength)
            delta = delta_mean + float(delta_contrast[s_idx])
            log_lambda = (
                float(alpha_platform[p_idx])
                + beta_d * (float(data["d0"]) - float(data["dose_adj"][r]))
                + float(f_vec[t_idx])
                + float(gamma_platform[p_idx]) * ((t_idx + 1.0) / n_epochs)
                - delta * float(trig_on)
                - eta_vsp * vsp_term
                + math.log(prev_infected + 1.0)
            )
            mu = math.exp(log_lambda)
            y_obs = int(data["new_infections"][r][t_idx])
            lp += math.lgamma(y_obs + phi) - math.lgamma(phi) - math.lgamma(y_obs + 1.0)
            lp += phi * (log_phi - math.log(phi + mu))
            lp += y_obs * (log_lambda - math.log(phi + mu))
    return float(lp)


def test_zero_sum_orthonormal_basis_is_exactly_zero_sum_and_isometric() -> None:
    """ADV-020 v5: Helmert coordinates used by trajectory Stan are zero-sum and orthonormal."""
    for n_free in (1, 2, 4):
        basis = np.column_stack([
            _zero_sum_orthonormal(np.eye(n_free)[j])
            for j in range(n_free)
        ])
        assert np.allclose(np.sum(basis, axis=0), 0.0, atol=1e-14)
        assert np.allclose(basis.T @ basis, np.eye(n_free), atol=1e-14)


def test_norovirus_trajectory_partial_centering_preserves_exact_posterior() -> None:
    """ADV-020 v5: trajectory geometry changes coordinates, not the target density."""
    stan = (STAN_DIR / "norovirus_trajectory.stan").read_text(encoding="utf-8")
    params_blk = _stan_block(stan, "parameters")
    tp_blk = _stan_block(stan, "transformed parameters")
    model_blk = _stan_block(stan, "model")
    assert "vector[P] alpha_platform_centered;" in params_blk
    assert "alpha_platform[p] = alpha_platform_centered[p]" in tp_blk
    assert "- beta_d * dose_term_mean[p]" in tp_blk
    assert "- gamma_platform[p] * time_fraction_mean[p]" in tp_blk
    assert "+ delta_surveillance_mean * trig_on_mean[p]" in tp_blk
    assert "+ eta_vsp * vsp_term_mean[p]" in tp_blk
    assert "alpha_platform ~ normal(0, 2);" in model_blk
    assert "zero_sum_orthonormal(f_partial_orthonormal)" in tp_blk
    assert "pow(sigma_f, f_centering_lambda - 1)" in tp_blk
    assert "zero_sum_orthonormal(gamma_platform_orthonormal)" in tp_blk

    from picard_framework.analysis.stan._data import cmdstan_available
    from picard_framework.analysis.stan.sbc_harness import (
        _draw_trajectory_prior_and_simulate,
        build_balanced_trajectory_sbc_template,
    )

    if not cmdstan_available():
        pytest.skip("CmdStan not installed in this environment")

    from cmdstanpy import CmdStanModel

    template = build_balanced_trajectory_sbc_template()
    truth_rng = np.random.default_rng(1701)
    _truth, data = _draw_trajectory_prior_and_simulate(template, truth_rng)
    dose_mean, time_mean, trig_mean, vsp_mean = _trajectory_centering_means(data)
    model = CmdStanModel(stan_file=str(STAN_DIR / "norovirus_trajectory.stan"))

    diffs: list[float] = []
    for draw_idx in range(5):
        rng = np.random.default_rng(9900 + draw_idx)
        alpha_centered = rng.normal(0.0, 0.5, size=int(data["P"]))
        beta_d = 0.2 + abs(float(rng.normal(0.0, 0.4)))
        f_coord = rng.normal(0.0, 0.4, size=int(data["T"]) - 1)
        sigma_f = 0.2 + float(rng.exponential(0.5))
        gamma_coord = rng.normal(0.0, 0.4, size=int(data["P"]) - 1)
        delta_mean = float(rng.normal(0.0, 0.4))
        delta_coord = rng.normal(0.0, 0.4, size=1)
        eta_vsp = 0.2 + abs(float(rng.normal(0.0, 0.4)))
        phi = 0.4 + float(rng.exponential(0.8))

        f_centering_lambda = 0.8
        f_partial = _zero_sum_orthonormal(f_coord)
        f_unit = (sigma_f ** (f_centering_lambda - 1.0)) * f_partial
        gamma = _zero_sum_orthonormal(gamma_coord)
        contrast = _zero_sum_orthonormal(delta_coord)
        alpha_original = (
            alpha_centered
            - beta_d * dose_mean
            - gamma * time_mean
            + delta_mean * trig_mean
            + eta_vsp * vsp_mean
        )
        params = {
            "alpha_platform_centered": alpha_centered.tolist(),
            "beta_d_raw": [beta_d],
            "f_partial_orthonormal": f_coord.tolist(),
            "sigma_f": sigma_f,
            "gamma_platform_orthonormal": gamma_coord.tolist(),
            "delta_surveillance_mean_raw": [delta_mean],
            "delta_surveillance_orthonormal": delta_coord.tolist(),
            "eta_vsp_raw": [eta_vsp],
            "phi": phi,
        }
        lp_stan = float(model.log_prob(params, data=data, jacobian=False, sig_figs=17).iloc[0]["lp__"])
        lp_reference = _trajectory_original_reference_log_density(
            data,
            alpha_platform=alpha_original,
            beta_d=beta_d,
            f_unit=f_unit,
            sigma_f=sigma_f,
            gamma_platform=gamma,
            delta_mean=delta_mean,
            delta_contrast=contrast,
            eta_vsp=eta_vsp,
            phi=phi,
        )
        n_free_f = int(data["T"]) - 1
        log_jacobian = n_free_f * (f_centering_lambda - 1.0) * math.log(sigma_f)
        diffs.append((lp_stan - log_jacobian) - lp_reference)

    spread = max(diffs) - min(diffs)
    assert spread < 2e-8, f"partial centering moved target density; diff spread={spread}"


def test_norovirus_outbreak_centered_shear_preserves_exact_posterior_and_ridge_ess() -> None:
    """ADV-020 / ADV-070: covariate-centered unit-Jacobian shear matches exact density and lifts ESS."""
    import csv

    from picard_framework.analysis.stan._data import build_outbreak_stan_data
    from picard_framework.analysis.stan._hmc_outbreak import (
        build_outbreak_design,
        fit_outbreak_hmc,
        log_posterior_and_grad,
        log_posterior_and_grad_centered,
    )
    from picard_framework.analysis.stan.sbc_harness import (
        build_balanced_sbc_template,
        outbreak_fit_divergences,
        outbreak_fit_max_rhat,
        outbreak_fit_min_ess,
    )

    stan = (STAN_DIR / "norovirus_outbreak.stan").read_text(encoding="utf-8")
    td_blk = _stan_block(stan, "transformed data")
    params_blk = _stan_block(stan, "parameters")
    tp_blk = _stan_block(stan, "transformed parameters")
    model_blk = _stan_block(stan, "model")
    assert "dose_term_mean" in td_blk
    assert "dose_term_centered" in td_blk
    assert "vsp_term_mean" in td_blk
    assert "vsp_term_centered" in td_blk
    assert "vector[P] alpha_platform_centered;" in params_blk
    assert "alpha_platform = alpha_platform_centered" in tp_blk
    assert "target += normal_lpdf(alpha_platform | 0, 2);" in model_blk

    with (REPO / "docs" / "norovirus" / "run_summary.csv").open(encoding="utf-8", newline="") as fh:
        csv_rows = list(csv.DictReader(fh))
    csv_stan_data, _ = build_outbreak_stan_data(csv_rows)

    rng = np.random.default_rng(20261222)
    sbc_data = build_balanced_sbc_template(reps_per_cell=3, vary_vsp=True)
    sbc_data["outbreak"] = rng.integers(0, 2, size=sbc_data["N_runs"]).tolist()

    for dataset in (csv_stan_data, sbc_data):
        design = build_outbreak_design(dataset)
        theta_u = rng.normal(0.0, 0.5, size=design.dim)
        p = design.n_platforms
        beta_d = float(theta_u[p]) if design.has_dose_variation else 0.0
        eta = float(np.exp(theta_u[-1])) if design.has_vsp_variation else 0.0
        theta_c = theta_u.copy()
        theta_c[:p] = theta_u[:p] + beta_d * design.dose_term_mean - eta * design.vsp_term_mean

        lp_u, _ = log_posterior_and_grad(theta_u, design)
        lp_c, g_c = log_posterior_and_grad_centered(theta_c, design)
        assert lp_c == pytest.approx(lp_u, abs=1e-12)

        eps = 1e-6
        fd = np.zeros_like(theta_c)
        for j in range(theta_c.size):
            step = np.zeros_like(theta_c)
            step[j] = eps
            lp_plus, _ = log_posterior_and_grad_centered(theta_c + step, design)
            lp_minus, _ = log_posterior_and_grad_centered(theta_c - step, design)
            fd[j] = (lp_plus - lp_minus) / (2.0 * eps)
        assert np.allclose(g_c, fd, atol=1e-6, rtol=1e-6)

    fit = fit_outbreak_hmc(
        csv_stan_data,
        chains=4,
        iter_warmup=1000,
        iter_sampling=1000,
        seed=20261217,
        adapt_delta=0.95,
    )
    assert outbreak_fit_divergences(fit) == 0
    assert outbreak_fit_max_rhat(fit) <= 1.005
    assert outbreak_fit_min_ess(fit) >= 1200.0

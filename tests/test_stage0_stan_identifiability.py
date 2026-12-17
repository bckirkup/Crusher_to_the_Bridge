"""Stage-0 PR-04 Stan algebraic identifiability and synthetic recovery tests (ADV-020)."""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd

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
    assert "real dose_adj;" in params_blk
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
    assert intercept == 0.5
    assert beta_main == 1.25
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
    assert captured["intercept_fixed"] == 0.33
    assert captured["beta_alpha_main_fixed"] == 0.91
    assert captured["beta_d_fixed"] == 0.7
    assert captured["beta_alpha_size_fixed"] == 0.4
    assert abs(sum(captured["log_n_c"])) < 1e-9

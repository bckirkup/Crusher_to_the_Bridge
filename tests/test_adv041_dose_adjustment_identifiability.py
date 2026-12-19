"""ADV-041 & PR-04: Recipient-boundary dose_adjustment leverage and exact Stan HMC recovery."""

from __future__ import annotations

import math

import numpy as np
import pytest

from engines.transmission_core import TransmissionCore
from picard_framework.analysis.stan._hmc_outbreak import (
    _accept_subtree,
    _rank_normalize,
    build_outbreak_design,
    design_matrix_condition_number,
    fit_outbreak_hmc,
    log_posterior_and_grad,
)


def test_subtree_acceptance_preserves_draw_order_and_weight_monotonicity() -> None:
    rng = np.random.default_rng(12)
    control = np.random.default_rng(12)
    assert not _accept_subtree({"valid": False}, 0.0, rng)
    assert not _accept_subtree({"valid": True, "log_w": -math.inf}, 0.0, rng)
    assert rng.bit_generator.state == control.bit_generator.state
    for log_weight in (-3.0, -1.0, 0.0):
        expected = control.random() < math.exp(log_weight)
        assert _accept_subtree({"valid": True, "log_w": log_weight}, 0.0, rng) == expected
    assert rng.bit_generator.state == control.bit_generator.state


def test_dose_adjustment_challenge_scale_is_bit_identical_at_reference_and_monotonic() -> None:
    core = TransmissionCore.__new__(TransmissionCore)
    core.pathogen_profiles = {
        "norwalk_gi": {
            "dose_adjustment": 7.57,
            "dose_adjustment_reference": 7.57,
        },
        "flu": {"dose_adjustment": 5.0},
    }
    assert core._dose_adjustment_challenge_scale("norwalk_gi") == pytest.approx(1.0)
    assert core._dose_adjustment_challenge_scale("flu") == pytest.approx(1.0)

    scales = []
    for adj in (6.57, 7.07, 7.57, 8.07, 8.57):
        core.pathogen_profiles["norwalk_gi"]["dose_adjustment"] = adj
        scales.append(core._dose_adjustment_challenge_scale("norwalk_gi"))
    assert scales == sorted(scales, reverse=True)
    assert math.isclose(scales[0], 10.0, rel_tol=1e-12)
    assert scales[2] == pytest.approx(1.0)
    assert math.isclose(scales[4], 0.1, rel_tol=1e-12)


def test_hmc_outbreak_gradient_matches_finite_difference_and_recovers_parameters() -> None:
    rng = np.random.default_rng(1701)
    true_alpha = np.array([-0.4, 0.1, 0.35, 0.65])
    true_beta_d = 1.45
    true_delta = np.array([-0.5, 0.15, 0.35])
    true_eta = 0.75
    d0, vsp_ref = 7.57, 0.05

    plat, surv, dose, vsp, out = [], [], [], [], []
    for p in range(4):
        for s in range(3):
            for d in (6.57, 7.07, 7.57, 8.07, 8.57):
                for vt in (0.01, 0.03, 0.05, 1.0):
                    for _ in range(3):
                        vsp_on = 1.0 if vt < 1.0 else 0.0
                        vsp_s = 0.0 if vt <= 0.0 else max(0.0, (vsp_ref - vt) / vsp_ref)
                        lp = (
                            true_alpha[p]
                            + true_beta_d * (d0 - d)
                            - true_delta[s]
                            - true_eta * vsp_on * (1.0 + vsp_s)
                        )
                        prob = 1.0 / (1.0 + math.exp(-lp))
                        plat.append(p + 1)
                        surv.append(s + 1)
                        dose.append(d)
                        vsp.append(vt)
                        out.append(int(rng.random() < prob))

    data = {
        "N_runs": len(out),
        "P": 4,
        "S": 3,
        "outbreak": out,
        "platform": plat,
        "surveillance": surv,
        "dose_adj": dose,
        "vsp_threshold": vsp,
        "d0": d0,
        "vsp_ref": vsp_ref,
    }
    design = build_outbreak_design(data)
    rank, cond = design_matrix_condition_number(design)
    assert rank == design.dim
    assert cond < 30.0

    # Verify exact analytical gradient against central finite differences
    theta0 = np.array([-0.2, 0.1, 0.2, 0.4, 1.1, -0.3, 0.2, -0.2])
    _, grad = log_posterior_and_grad(theta0, design)
    eps = 1e-6
    fd = np.zeros_like(theta0)
    for j in range(theta0.size):
        e = np.zeros_like(theta0)
        e[j] = eps
        lp_p, _ = log_posterior_and_grad(theta0 + e, design)
        lp_m, _ = log_posterior_and_grad(theta0 - e, design)
        fd[j] = (lp_p - lp_m) / (2.0 * eps)
    assert np.allclose(grad, fd, atol=1e-6, rtol=1e-6)

    fit = fit_outbreak_hmc(data, chains=4, iter_warmup=400, iter_sampling=500, seed=1701)
    assert fit.divergences == 0
    for name, diag in fit.parameter_diagnostics.items():
        assert diag["rhat"] < 1.01, f"{name} rhat={diag['rhat']}"
        assert diag["ess_bulk"] > 400.0, f"{name} ess_bulk={diag['ess_bulk']}"
    beta_stats = fit.parameter_diagnostics["beta_d"]
    assert beta_stats["q05"] < true_beta_d < beta_stats["q95"]
    assert beta_stats["mean"] > 0.8
    draws = fit.draws_pd()
    assert {"chain__", "draw__", "beta_d", "pred_outbreak_prob[1]"}.issubset(draws.columns)
    assert set(draws["chain__"].unique()) == {1, 2, 3, 4}
    assert len(draws) == 4 * 500


def test_rank_normalize_averages_ties_and_is_chain_permutation_invariant() -> None:
    """Rejected HMC moves create ties; midranks must not invent chain order."""
    chains = np.array([
        [0.0, 1.0, 0.0, 1.0],
        [0.0, 0.0, 1.0, 1.0],
        [1.0, 0.0, 1.0, 0.0],
        [1.0, 1.0, 0.0, 0.0],
    ], dtype=float)
    z = _rank_normalize(chains)
    # Equal values share the same normal score.
    assert len(np.unique(np.round(z[chains == 0.0], 12))) == 1
    assert len(np.unique(np.round(z[chains == 1.0], 12))) == 1
    perm = chains[[3, 1, 0, 2], :]
    z_perm = _rank_normalize(perm)
    assert np.allclose(
        np.sort(z.ravel()),
        np.sort(z_perm.ravel()),
        atol=1e-12,
    )

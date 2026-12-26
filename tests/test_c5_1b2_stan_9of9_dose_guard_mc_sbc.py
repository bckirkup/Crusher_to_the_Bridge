"""Cycle-5 Stage-1B2 closure tests: 9/9 Stan dose guards, exact MC ECDF/KS SBC,
multi-covariate HMC parity, and bounded supercritical CRN axis screen
(ADV-091, ADV-020, ADV-062, ADV-070, ADV-041).
"""

from __future__ import annotations

import copy
import csv
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

import picard_framework.analysis.stan.sbc_harness as sbc_harness
from picard_framework.analysis import synthetic_recovery_postprocess as sr
from picard_framework.analysis.stan._boundary_data import (
    build_boundary_ar_stan_data,
    build_boundary_outbreak_stan_data,
)
from picard_framework.analysis.stan._data import (
    build_outbreak_stan_data,
    build_trajectory_stan_data,
)
from picard_framework.analysis.stan._hmc_outbreak import (
    build_outbreak_design,
    design_matrix_condition_number,
    fit_outbreak_hmc,
)
from picard_framework.analysis.stan.posterior_summaries import (
    summarize_fit,
    summarize_outbreak_fit,
)
from picard_framework.analysis.stan.sbc_harness import (
    _discrete_ecdf_mc_envelope,
    _discrete_rank_mean_z_test,
    _draw_trajectory_prior_and_simulate,
    _is_active_cmdstan_param,
    _trajectory_design_state,
    build_balanced_trajectory_sbc_template,
    discrete_rank_uniformity_test,
    outbreak_fit_divergences,
    outbreak_fit_max_rhat,
    outbreak_fit_min_ess,
    run_outbreak_sbc,
    run_trajectory_sbc,
)
from tools.reproducibility import adv020_cmdstan_verification as adv020
from tools.reproducibility import noro_supercritical_axis_screen as axis_screen

REPO = Path(__file__).resolve().parent.parent
STAN_DIR = REPO / "picard_framework" / "analysis" / "stan"


def _strip_stan_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    return "\n".join(line.split("//", 1)[0] for line in text.splitlines())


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
    return text[match.end() : idx - 1]


# ---------------------------------------------------------------------------
# Pillar 1: has_dose_variation guard across all 7/9 dose-bearing .stan files
# ---------------------------------------------------------------------------


def test_all_nine_stan_files_syntax_and_seven_dose_guards() -> None:
    """ADV-091 / ADV-020 / ADV-062: 7/9 dose-bearing models carry has_dose_variation; 9/9 clean Stan 2.39."""
    discovered = adv020.discover_stan_models(STAN_DIR)
    assert len(discovered) == 9
    assert set(adv020.DOSE_BEARING_STAN_MODELS).isdisjoint(adv020.NON_DOSE_STAN_MODELS)
    assert len(adv020.DOSE_BEARING_STAN_MODELS) == 7
    assert len(adv020.NON_DOSE_STAN_MODELS) == 2
    assert sorted(adv020.DOSE_BEARING_STAN_MODELS + adv020.NON_DOSE_STAN_MODELS) == discovered

    for name in discovered:
        raw = (STAN_DIR / name).read_text(encoding="utf-8")
        code = _strip_stan_comments(raw)
        # Balanced braces & strict CmdStan 2.39.0 syntax hygiene
        assert code.count("{") == code.count("}")
        assert code.count("(") == code.count(")")
        assert "<-" not in code
        assert "increment_log_prob" not in code
        assert re.search(r"\bfabs\s*\(", code) is None
        assert all(not ln.lstrip().startswith("#") for ln in raw.splitlines())

    for name in adv020.DOSE_BEARING_STAN_MODELS:
        raw = (STAN_DIR / name).read_text(encoding="utf-8")
        td = _stan_block(raw, "transformed data")
        params = _stan_block(raw, "parameters")
        tp = _stan_block(raw, "transformed parameters")
        model = _stan_block(raw, "model")
        assert "int<lower=0, upper=1> has_dose_variation" in td
        assert "array[has_dose_variation] real" in params
        assert "if (has_dose_variation == 1)" in tp
        assert "if (has_dose_variation == 1)" in model

    for name in adv020.NON_DOSE_STAN_MODELS:
        raw = (STAN_DIR / name).read_text(encoding="utf-8")
        assert "dose_adj" not in raw
        assert "beta_d" not in raw

    for name in adv020.LOG_K_BEARING_STAN_MODELS:
        raw = (STAN_DIR / name).read_text(encoding="utf-8")
        td = _stan_block(raw, "transformed data")
        params = _stan_block(raw, "parameters")
        tp = _stan_block(raw, "transformed parameters")
        model = _stan_block(raw, "model")
        assert "int<lower=0, upper=1> has_log_k_variation" in td
        assert "array[has_log_k_variation] real beta_k_raw" in params
        assert "if (has_log_k_variation == 1)" in tp
        assert "if (has_log_k_variation == 1)" in model


def test_constant_dose_guard_eliminates_phantom_ridge_sd_contraction(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ADV-091 / ADV-062: constant dose_adj drops beta_d to full rank with zero 3.18x contraction."""
    with (REPO / "docs" / "norovirus" / "run_summary.csv").open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    stan_data, meta = build_outbreak_stan_data(rows)
    assert meta["has_dose_variation"] is False

    design = build_outbreak_design(stan_data)
    assert design.has_dose_variation is False
    assert design.has_vsp_variation is False
    assert design.dim == design.n_platforms
    rank, cond = design_matrix_condition_number(design)
    assert rank == design.dim
    assert cond == pytest.approx(1.0, abs=1e-9)

    fit = fit_outbreak_hmc(
        stan_data,
        chains=4,
        iter_warmup=300,
        iter_sampling=300,
        seed=20261224,
        adapt_delta=0.95,
    )
    assert outbreak_fit_divergences(fit) == 0
    assert outbreak_fit_max_rhat(fit) <= 1.01
    assert outbreak_fit_min_ess(fit) >= 400.0
    assert "beta_d" not in fit.parameter_diagnostics
    beta_draws = fit.stan_variables()["beta_d"]
    assert float(np.std(beta_draws)) == pytest.approx(0.0, abs=1e-12)
    assert float(np.max(np.abs(beta_draws))) == pytest.approx(0.0, abs=1e-12)

    # Posterior summarizer marks beta_d as not estimated instead of emitting phantom ridge stats
    monkeypatch.chdir(tmp_path)
    artifacts = summarize_outbreak_fit(
        fit=fit,
        meta={**meta, "has_vsp_variation": False},
        out_dir="outbreak_const",
    )
    dose_csv = tmp_path / "outbreak_const" / artifacts["dose_adj_calibration"]
    with dose_csv.open(encoding="utf-8", newline="") as fh:
        dose_rows = list(csv.DictReader(fh))
    assert len(dose_rows) == 1
    assert dose_rows[0]["mean"] == ""
    assert "not estimated" in dose_rows[0]["note"]


def test_data_builders_and_synthetic_recovery_respect_has_dose_variation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ADV-091: data builders and numpy fallbacks cleanly handle constant vs varying dose_adj."""
    const_rows = [
        {
            "run_id": f"r{i}",
            "pathogen": "norovirus",
            "platform_id": "classic" if i % 2 == 0 else "mega",
            "surveillance_strategy": "none" if i < 4 else "active",
            "outbreak_occurred": "true" if i % 3 == 0 else "false",
            "attack_rate": "0.12",
            "initial_infected": "5",
            "dose_adjustment": "7.57",
            "vsp_lockdown_threshold": "0.03",
            "num_agents": "1900",
            "seed": str(i + 1),
        }
        for i in range(8)
    ]
    epoch_rows = [
        {
            "run_id": r["run_id"],
            "epoch": "0",
            "infected": "5",
            "symptomatic": "2",
            "recovered": "0",
            "new_infections": "1",
            "quarantined": "0",
            "trigger_state": "0",
        }
        for r in const_rows
    ]
    _, meta_traj = build_trajectory_stan_data(const_rows, epoch_rows, outbreaks_only=False)
    _, meta_bo = build_boundary_outbreak_stan_data(const_rows, pathogen="norovirus")
    _, meta_ba = build_boundary_ar_stan_data(const_rows, pathogen="norovirus", outbreaks_only=False)
    assert meta_traj["has_dose_variation"] is False
    assert meta_bo["has_dose_variation"] is False
    assert meta_ba["has_dose_variation"] is False
    assert meta_bo["has_log_k_variation"] is False
    assert meta_ba["has_log_k_variation"] is False

    # Trajectory summarizer marks constant-dose beta_d as not estimated
    class _StubFit:
        def stan_variables(self) -> dict[str, Any]:
            return {
                "beta_d": np.zeros(10),
                "alpha_platform": np.zeros((10, 2)),
                "delta_surveillance": np.zeros((10, 2)),
                "eta_vsp": np.zeros(10),
            }

    monkeypatch.chdir(tmp_path)
    arts_traj = summarize_fit(
        fit=_StubFit(),
        meta=meta_traj,
        out_dir="traj_const",
    )
    with (tmp_path / "traj_const" / arts_traj["dose_adj_calibration"]).open(encoding="utf-8") as fh:
        t_rows = list(csv.DictReader(fh))
    assert "not estimated" in t_rows[0]["note"]

    # Synthetic recovery numpy fallbacks decouple beta_d / dose_adj when constant
    pooled_data = {
        "P": 2,
        "outbreak": [1, 0, 1, 0, 1, 0],
        "platform": [1, 1, 1, 2, 2, 2],
        "dose_adj": [10.6] * 6,
        "alpha_c": [0.6, 0.75, 1.0, 0.6, 0.75, 1.0],
        "d0": 10.6,
        "a0": 0.75,
    }
    res_p = sr._fit_pooled_numpy(
        pooled_data, str(tmp_path / "sr_pooled"), chains=1, iter_warmup=20, iter_sampling=30, seed=11
    )
    assert float(np.max(np.abs(res_p["draws"]["beta_d"]))) == pytest.approx(0.0, abs=1e-12)

    ar_data = {**pooled_data, "ar": [0.2, 0.15, 0.25, 0.18, 0.22, 0.12]}
    res_ar = sr._fit_pooled_ar_numpy(
        ar_data, str(tmp_path / "sr_ar"), chains=1, iter_warmup=20, iter_sampling=30, seed=12
    )
    assert float(np.max(np.abs(res_ar["draws"]["beta_d"]))) == pytest.approx(0.0, abs=1e-12)

    latent_data = {
        "outbreak": [1, 0, 1, 0, 1, 0],
        "log_n_c": [-0.5, -0.3, 0.0, 0.2, 0.4, 0.6],
        "d0": 10.6,
        "a0": 0.75,
        "beta_d_fixed": 0.0,
        "beta_alpha_main_fixed": 0.5,
        "beta_alpha_size_fixed": 0.8,
        "intercept_fixed": 0.0,
    }
    res_lat = sr._fit_latent_numpy(
        latent_data, str(tmp_path / "sr_lat"), chains=1, iter_warmup=20, iter_sampling=30, seed=13
    )
    assert float(np.max(np.abs(res_lat["draws"]["dose_adj"] - 10.6))) == pytest.approx(0.0, abs=1e-12)


# ---------------------------------------------------------------------------
# Pillar 2: 9/9 Stan auto-discovery, SVD checks, and v3 receipt gates
# ---------------------------------------------------------------------------


def test_adv020_auto_discovers_all_nine_models_and_svd_checks() -> None:
    """ADV-091 / ADV-070: all 9/9 Stan models are discovered, compiled-gated, and SVD full-rank."""
    assert len(adv020.STAN_MODELS) == 9
    assert "sentinel_attribution.stan" in adv020.STAN_MODELS
    assert "synthetic_recovery_ar.stan" in adv020.STAN_MODELS
    assert "synthetic_recovery_outbreak.stan" in adv020.STAN_MODELS
    assert "norovirus_trajectory.stan" in adv020.STAN_MODELS

    full_comp = [{"model": m, "compiled": True} for m in adv020.STAN_MODELS]
    assert adv020._check_compilation(full_comp) is True
    for dropped in ("sentinel_attribution.stan", "synthetic_recovery_ar.stan", "norovirus_trajectory.stan"):
        partial = [r for r in full_comp if r["model"] != dropped]
        assert adv020._check_compilation(partial) is False

    with (REPO / "docs" / "norovirus" / "run_summary.csv").open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    rs_data, _ = build_outbreak_stan_data(rows)
    svd = adv020.run_svd_rank_checks(run_summary_stan_data=rs_data)
    assert svd["models_checked_count"] == 9
    assert svd["undocumented_stan_models"] == []
    assert svd["all_models_full_rank"] is True
    assert svd["per_model"]["norovirus_trajectory.stan"]["full_rank"] is True
    for b_model in ("boundary_ar.stan", "boundary_outbreak.stan"):
        b_entry = svd["per_model"][b_model]
        assert b_entry["log_k_bearing"] is True
        assert b_entry["has_log_k_variation_guard"] is True
        assert b_entry["constant_log_k_svd"]["full_rank"] is True
        assert b_entry["constant_log_k_svd"]["n_cols"] == 4
    assert svd["run_summary_svd"]["full_rank"] is True
    assert svd["run_summary_svd"]["rank"] == 4
    assert svd["run_summary_svd"]["n_cols"] == 4


def test_adv020_v3_verification_checks_enforce_svd_and_multicovariate_0_02_sd() -> None:
    """ADV-091 / ADV-020: v3 receipt enforces 9/9 SVD full rank and < 0.02 multi-covariate SD."""
    n_reps, n_draws = 200, 39
    ranks = {
        "alpha_platform[1]": [i % (n_draws + 1) for i in range(n_reps)],
        "beta_d": [(i * 7 + 3) % (n_draws + 1) for i in range(n_reps)],
    }
    svd = adv020.run_svd_rank_checks()
    receipt: dict[str, Any] = {
        "schema": "crusher/adv020-cmdstan-verification/v3",
        "environment": {
            "stanc_version_output": "stanc3 v2.39.0 (Unix)",
            "image_digest": "sha256:" + "a" * 64,
            "batch_environment": {
                "PYTHONHASHSEED": "1",
                "OPENBLAS_NUM_THREADS": "1",
                "OPENBLAS_CORETYPE": "NEHALEM",
                "NPY_DISABLE_CPU_FEATURES": "X86_V3,X86_V4,AVX512_ICL,AVX512_SPR",
            },
        },
        "results": {
            "compilation": [{"model": m, "compiled": True} for m in adv020.STAN_MODELS],
            "svd_rank_checks": svd,
            "pytest": {"returncode": 0},
            "outbreak_input": {
                "input_source_sha256": "b" * 64,
                "provenance": {
                    "input_type": "raw_run_summary_csv",
                    "not_original_row_level_run_summary": False,
                    "reconstructed_from_aggregate": False,
                },
            },
            "cross_backend": {
                "chains": 4,
                "iter_sampling_per_chain": 3000,
                "post_warmup_draws_per_backend": 12000,
                "adapt_delta": 0.95,
                "cmdstan": {"divergences": 0, "max_rhat": 1.001, "min_ess_bulk": 2500.0},
                "hmc": {"divergences": 0, "max_rhat": 1.001, "min_ess_bulk": 2400.0},
                "comparison": {"max_abs_mean_diff": 0.01, "max_abs_sd_diff": 0.01},
            },
            "multicovariate_cross_backend": {
                "has_dose_variation": True,
                "has_vsp_variation": True,
                "design_full_rank": True,
                "design_condition_number": 3.5,
                "cmdstan": {"divergences": 0, "max_rhat": 1.002, "min_ess_bulk": 2200.0},
                "hmc": {"divergences": 0, "max_rhat": 1.002, "min_ess_bulk": 2100.0},
                "comparison": {"max_abs_mean_diff": 0.015, "max_abs_sd_diff": 0.012},
            },
            "sbc": {
                "n_replicates": n_reps,
                "n_draws": n_draws,
                "n_bins": 10,
                "ranks": ranks,
                "discrete_rank_test_jitter_free": True,
                "total_divergences": 0,
                "max_rhat": 1.004,
                "min_ess_bulk": 650.0,
            },
            "prior_shift": {
                "shift_d0": 0.5,
                "dose_adj_unchanged": True,
                "max_alpha_diff": 0.52,
                "alpha_recentered_diff": 0.01,
                "beta_d_diff": 0.01,
                "delta_diff": 0.01,
                "eta_vsp_diff": 0.01,
            },
        },
    }
    checks = adv020.verification_checks(receipt)
    assert all(checks.values()), f"Expected all v3 checks True: {checks}"

    # Negative controls: > 0.02 multi-covariate SD diff fails closed; missing SVD fails closed
    bad_sd = copy.deepcopy(receipt)
    bad_sd["results"]["multicovariate_cross_backend"]["comparison"]["max_abs_sd_diff"] = 0.025
    assert adv020.verification_checks(bad_sd)["multicovariate_sd_agreement_under_0_02"] is False

    bad_svd = copy.deepcopy(receipt)
    del bad_svd["results"]["svd_rank_checks"]
    assert adv020.verification_checks(bad_svd)["all_stan_models_svd_full_rank"] is False


# ---------------------------------------------------------------------------
# Pillar 3: Exact MC simultaneous ECDF/KS + rank-mean z-test & delta_surv diagnosis
# ---------------------------------------------------------------------------


def test_exact_mc_ecdf_ks_calibration_eliminates_sidak_overconservatism() -> None:
    """ADV-091 / ADV-070: exact MC simultaneous ECDF/KS achieves ~5% type-I error vs ~1.6% Sidak."""
    rng = np.random.default_rng(20260410)
    n_trials = 600
    n_reps = 200
    n_draws = 39
    mc_rejects = 0
    ks_rejects = 0
    sidak_rejects = 0

    for _ in range(n_trials):
        r = rng.integers(0, n_draws + 1, size=n_reps)
        stats = _discrete_ecdf_mc_envelope(r, n_draws, n_mc_sim=5000, mc_seed=20260401)
        if stats["ecdf_p"] <= 0.05:
            mc_rejects += 1
        if stats["ks_p"] <= 0.05:
            ks_rejects += 1
        sidak_p = 1.0 - (1.0 - stats["min_pointwise_p"]) ** n_draws
        if sidak_p <= 0.05:
            sidak_rejects += 1

    mc_fpr = mc_rejects / n_trials
    ks_fpr = ks_rejects / n_trials
    sidak_fpr = sidak_rejects / n_trials
    # Exact MC ECDF & KS stay near nominal 0.05; Sidak is ~3x over-conservative (< 0.03)
    assert 0.025 <= mc_fpr <= 0.08
    assert 0.025 <= ks_fpr <= 0.08
    assert sidak_fpr < 0.03


def test_rank_mean_z_test_and_cycle5_v3_receipt_delta_surveillance_detection() -> None:
    """ADV-091 / ADV-070: exact rank-mean z-test & MC KS catch Cycle-5 delta_surveillance_raw[1] shift."""
    v3_path = REPO / "docs" / "norovirus" / "adv020_cmdstan_verification_receipt_v3_2026_12_24.json"
    receipt = json.loads(v3_path.read_text(encoding="utf-8"))
    ranks = receipt["results"]["sbc"]["ranks"]

    # Closed-form check on delta_surveillance_raw[1]
    arr = np.asarray(ranks["delta_surveillance_raw[1]"], dtype=int)
    mean_r, z_val, p_val = _discrete_rank_mean_z_test(arr, n_draws=39)
    expected_se = math.sqrt(39.0 * 41.0 / (12.0 * 200.0))
    expected_z = (mean_r - 19.5) / expected_se
    assert z_val == pytest.approx(expected_z, abs=1e-12)
    assert z_val == pytest.approx(-2.8239, abs=1e-3)
    assert p_val == pytest.approx(0.00474, abs=1e-4)

    diag = discrete_rank_uniformity_test(ranks, n_draws=39, n_bins=10, alpha=0.05)
    assert diag["ecdf_method"] == "exact_mc_simultaneous_ecdf_ks"
    assert diag["ks_pvalues"]["delta_surveillance_raw[1]"] < 0.05
    assert diag["rank_mean_bonferroni_min_p"] < 0.05
    assert diag["rank_mean_within_bonferroni_alpha"] is False
    # CmdStan parameter mapping recognizes beta_d_raw[1]
    assert _is_active_cmdstan_param("beta_d_raw[1]", {"beta_d"}) is True
    assert _is_active_cmdstan_param("beta_d_raw[1]", {"alpha_platform[1]"}) is False


def test_independent_seeds_confirm_delta_surveillance_unbiased_sbc() -> None:
    """ADV-091: fresh independent seeds prove zero generative-vs-inference bias on delta_surveillance_raw[1]."""
    pooled_ranks: dict[str, list[int]] = {}
    for seed in (1702, 1703):
        res = run_outbreak_sbc(
            n_replicates=12,
            reps_per_cell=3,
            chains=2,
            iter_warmup=250,
            iter_sampling=300,
            n_thinned_draws=19,
            n_bins=4,
            seed=seed,
            vary_dose=True,
            vary_vsp=True,
            backend="hmc",
        )
        assert res.total_divergences == 0
        assert res.max_rhat <= 1.05
        for k, vals in res.ranks.items():
            pooled_ranks.setdefault(k, []).extend(vals)

    diag = discrete_rank_uniformity_test(pooled_ranks, n_draws=19, n_bins=4, alpha=0.05)
    assert abs(diag["rank_mean_z"]["delta_surveillance_raw[1]"]) < 2.5
    assert diag["rank_mean_pvalues"]["delta_surveillance_raw[1]"] > 0.01
    assert diag["ecdf_within_envelope"] is True


# ---------------------------------------------------------------------------
# Pillar 4: Multi-covariate HMC parity (< 0.02 SD) & supercritical CRN axis screen
# ---------------------------------------------------------------------------


def test_multicovariate_nondegenerate_hmc_parity_under_0_02_sd() -> None:
    """ADV-091 / ADV-020: varying-dose multi-covariate HMC achieves full rank, cond < 30, < 0.02 SD."""
    stan_data = adv020.build_multicovariate_parity_data(seed=20261224, reps_per_cell=12)
    design = build_outbreak_design(stan_data)
    assert design.has_dose_variation is True
    assert design.has_vsp_variation is True
    rank, cond = design_matrix_condition_number(design)
    assert rank == design.dim
    assert rank == 5
    assert cond < adv020.MAX_DESIGN_CONDITION_NUMBER

    labels = adv020.parameter_labels_for_stan_data(stan_data)
    assert "beta_d" in labels
    assert "eta_vsp" in labels

    fit_a = fit_outbreak_hmc(
        stan_data, chains=4, iter_warmup=500, iter_sampling=800, seed=20261224, adapt_delta=0.95
    )
    fit_b = fit_outbreak_hmc(
        stan_data, chains=4, iter_warmup=500, iter_sampling=800, seed=20261299, adapt_delta=0.95
    )
    sum_a = adv020.fit_summary(fit_a, "hmc", labels)
    sum_b = adv020.fit_summary(fit_b, "hmc", labels)
    diff = adv020.posterior_differences(sum_a, sum_b, labels)

    assert sum_a["divergences"] == 0
    assert sum_b["divergences"] == 0
    assert sum_a["max_rhat"] <= 1.01
    assert sum_b["max_rhat"] <= 1.01
    assert sum_a["min_ess_bulk"] >= 1000.0
    assert sum_b["min_ess_bulk"] >= 1000.0
    assert diff["max_abs_sd_diff"] < adv020.MULTICOVARIATE_SD_AGREEMENT_TOLERANCE
    assert diff["max_abs_mean_diff"] < adv020.MULTICOVARIATE_MEAN_AGREEMENT_TOLERANCE


def test_supercritical_crn_axis_screen_positive_and_negative_controls(tmp_path: Path) -> None:
    """ADV-041 / ADV-091: N >= 20 CRN supercritical screen passes live axes and fails closed on violations."""
    seeds = axis_screen.default_crn_seeds(n_seeds=20, start_seed=9101)
    test_axes = (
        axis_screen.AxisRungSpec(
            axis_id="dose_down",
            parameter_path="dose_adjustment",
            baseline_value=6.57,
            perturbed_value=6.07,
            expected_sign=1,
        ),
        axis_screen.AxisRungSpec(
            axis_id="dose_up",
            parameter_path="dose_adjustment",
            baseline_value=6.57,
            perturbed_value=7.07,
            expected_sign=-1,
        ),
        axis_screen.AxisRungSpec(
            axis_id="retired_plume_control",
            parameter_path="transmission.cabin_sleep_plume_share",
            baseline_value=0.0,
            perturbed_value=0.5,
            expected_sign=0,
            retired=True,
        ),
    )

    def _good_crn_eval(
        spec: axis_screen.AxisRungSpec | None,
        seed_seq: list[int],
        _cfg: dict[str, Any],
    ) -> list[axis_screen.SeedRunOutcome]:
        out = []
        for idx, s in enumerate(seed_seq):
            base_lam = 140.0 + 15.0 * (idx % 7)
            if spec is None:
                lam = base_lam
                posted = idx < 10
            elif spec.axis_id == "dose_down":
                lam = base_lam + 65.0 + 2.0 * (idx % 4)
                posted = idx < 15
            elif spec.axis_id == "dose_up":
                lam = base_lam - 55.0 - 1.5 * (idx % 3)
                posted = idx < 4
            else:
                lam = base_lam
                posted = idx < 10
            out.append(axis_screen.SeedRunOutcome(seed=s, lambda_total=lam, vsp_posted=posted))
        return out

    receipt = axis_screen.run_supercritical_axis_screen(
        _good_crn_eval, seeds=seeds, axes=test_axes
    )
    assert receipt["valid"] is True
    assert all(receipt["checks"].values())
    assert receipt["baseline"]["is_supercritical"] is True
    assert receipt["axes"][0]["resolution_on_expected_infections"] == pytest.approx(1.0)
    assert receipt["axes"][1]["resolution_on_expected_infections"] == pytest.approx(1.0)
    assert receipt["axes"][2]["verdict"] == "RETIRED_DEAD_L0"

    # Negative control 1: N < 20 rejected
    with pytest.raises(ValueError, match="N >= 20"):
        axis_screen.validate_seed_list(list(range(1, 20)))

    # Negative control 2: ADV-048 moratorium rejects Greg Mortimer, covid.H5, and Day-5 cabinmate OR
    with pytest.raises(ValueError, match="ADV-048"):
        axis_screen.validate_moratorium_compliance(hull="greg_mortimer", pathogen="norovirus")
    with pytest.raises(ValueError, match="ADV-048"):
        axis_screen.validate_moratorium_compliance(hull="classic_cruise_1900", pathogen="covid.H5")
    with pytest.raises(ValueError, match="ADV-048"):
        axis_screen.validate_moratorium_compliance(
            hull="classic_cruise_1900",
            pathogen="norovirus",
            scored_metrics=["isakbaeva_day5_cabinmate_or"],
        )

    # Negative control 3: Subcritical 0/20 baseline fails baseline_supercritical
    def _subcritical_eval(
        spec: axis_screen.AxisRungSpec | None,
        seed_seq: list[int],
        _cfg: dict[str, Any],
    ) -> list[axis_screen.SeedRunOutcome]:
        return [
            axis_screen.SeedRunOutcome(
                seed=s,
                lambda_total=8.0 if spec is None else 15.0,
                vsp_posted=False,
            )
            for s in seed_seq
        ]

    sub_receipt = axis_screen.run_supercritical_axis_screen(
        _subcritical_eval, seeds=seeds, axes=(test_axes[0],)
    )
    assert sub_receipt["valid"] is False
    assert sub_receipt["checks"]["baseline_supercritical"] is False

    # Negative control 4: Mismatched CRN seeds fail crn_pairing_exact
    def _unpaired_eval(
        spec: axis_screen.AxisRungSpec | None,
        seed_seq: list[int],
        _cfg: dict[str, Any],
    ) -> list[axis_screen.SeedRunOutcome]:
        shifted = seed_seq if spec is None else [s + 1000 for s in seed_seq]
        return [
            axis_screen.SeedRunOutcome(seed=s, lambda_total=120.0, vsp_posted=True)
            for s in shifted
        ]

    unpaired_receipt = axis_screen.run_supercritical_axis_screen(
        _unpaired_eval, seeds=seeds, axes=(test_axes[0],)
    )
    assert unpaired_receipt["valid"] is False
    assert unpaired_receipt["checks"]["crn_pairing_exact"] is False

    # Negative control 5: Noisy (paired 95% CI crosses zero) or weak (|Delta Lambda| < 2.0) axis fails
    def _noisy_weak_eval(
        spec: axis_screen.AxisRungSpec | None,
        seed_seq: list[int],
        _cfg: dict[str, Any],
    ) -> list[axis_screen.SeedRunOutcome]:
        out = []
        for idx, s in enumerate(seed_seq):
            if spec is None:
                lam = 150.0
            else:
                delta = 1.0 if idx % 2 == 0 else -0.8
                lam = 150.0 + delta
            out.append(axis_screen.SeedRunOutcome(seed=s, lambda_total=lam, vsp_posted=idx < 8))
        return out

    noisy_receipt = axis_screen.run_supercritical_axis_screen(
        _noisy_weak_eval, seeds=seeds, axes=(test_axes[0],)
    )
    assert noisy_receipt["valid"] is False
    assert noisy_receipt["checks"]["live_axes_delta_lambda_at_least_2"] is False
    assert noisy_receipt["checks"]["live_axes_paired_ci95_direction_resolved"] is False

    # Dry-run manifest CLI produces valid Wave-3 JSON inside cwd
    manifest = axis_screen.build_wave3_execution_manifest(seeds=seeds)
    assert manifest["config"]["n_seeds"] == 20
    assert manifest["total_planned_runs"] == 20 * (1 + len(axis_screen.CANONICAL_SUPERCRITICAL_AXES))
    assert manifest["config"]["baseline_dose_adj"] == pytest.approx(6.57)


def test_exact_discrete_rank_sum_matches_convolution_near_bonferroni_cutoff() -> None:
    """Devin Review #6: exact discrete rank-sum PMF avoids normal-tail cutoff flips."""
    # M=210, L=39, sum=3664 (mean=4095): normal approx p=0.009980 < 0.01, exact discrete p=0.010002 > 0.01
    ranks_arr = np.array([17] * (210 - 94) + [18] * 94, dtype=int)
    assert int(ranks_arr.sum()) == 3664
    _mean, z_stat, p_exact = _discrete_rank_mean_z_test(ranks_arr, n_draws=39)
    p_normal = math.erfc(abs(z_stat) / math.sqrt(2.0))
    assert p_normal < 0.01
    assert p_exact > 0.01
    assert p_exact == pytest.approx(0.010002, abs=1e-5)


def test_latent_synthetic_recovery_marks_fixed_dose_as_not_estimated() -> None:
    """Devin Review #2: beta_d_fixed == 0 marks dose_adj not estimated instead of fake 0-width CI."""
    import pandas as pd

    draws = pd.DataFrame(
        {
            "dose_adj": [10.6] * 20,
            "alpha_c": np.linspace(0.65, 0.85, 20),
        }
    )
    truth = {"dose_adj": 10.6, "alpha_c": 0.75}
    row_fixed: dict[str, Any] = {"parameter_vector": "v_const", "true_dose_adj": 10.6, "true_alpha_c": 0.75}
    sr._latent_posterior_fields(row_fixed, draws, truth, dose_estimated=False)
    assert row_fixed["dose_estimated"] is False
    assert row_fixed["post_dose_adj_q50"] is None
    assert row_fixed["truth_in_90ci_dose_adj"] is None
    assert "not estimated" in row_fixed["dose_adj_note"]
    assert row_fixed["post_alpha_c_q50"] == pytest.approx(0.75, abs=1e-3)
    assert row_fixed["truth_in_90ci_alpha_c"] == 1

    # Report table formats unestimated dose cleanly without TypeError
    lines = sr._recovery_table_lines([row_fixed])
    joined = "\n".join(lines)
    assert "not estimated" in joined
    assert "| n/a |" in joined


def test_historical_v2_receipt_passes_while_v3_and_sentinel_scopes_stay_strict() -> None:
    """Devin Review #1 & #3: schema-dispatched verification + honest hierarchical sentinel SVD scope."""
    # Historical Dec 23 v2 receipt still passes under v2 schema dispatch
    v2_path = Path(__file__).resolve().parents[1] / "docs" / "norovirus" / "adv020_cmdstan_verification_receipt_v2_2026_12_23.json"
    v2_receipt = json.loads(v2_path.read_text(encoding="utf-8"))
    v2_checks = adv020.verification_checks(v2_receipt)
    assert all(v2_checks.values()), {k: v for k, v in v2_checks.items() if not v}
    assert "sbc_discrete_ks_uniform" not in v2_checks
    assert "sbc_rank_mean_uniform" not in v2_checks

    # Same 6-model compilation fails under v3 schema (requires 9/9 + KS + rank-mean)
    v3_copy = json.loads(v2_path.read_text(encoding="utf-8"))
    v3_copy["schema"] = "crusher/adv020-cmdstan-verification/v3"
    v3_checks = adv020.verification_checks(v3_copy)
    assert v3_checks["all_stan_models_compiled"] is False
    assert "sbc_discrete_ks_uniform" in v3_checks
    assert "sbc_rank_mean_uniform" in v3_checks

    # Hierarchical sentinel models explicitly scope their SVD checks to identifiable exposure contrasts
    svd = adv020.run_svd_rank_checks()
    for name in ("sentinel_attribution.stan", "sentinel_fleet.stan"):
        entry = svd["per_model"][name]
        assert entry["identifiability_scope"] == "exposure_matrix_identifiable_hazards"
        assert entry["hierarchical_shift_nullity"] == 1
    assert svd["per_model"]["norovirus_outbreak.stan"]["identifiability_scope"] == "full_model_linear_predictor"
    assert svd["per_model"]["norovirus_outbreak.stan"]["hierarchical_shift_nullity"] == 0


def test_axis_screen_enforces_adv048_24_seed_cap_and_baseline_consistency() -> None:
    """Devin Review #4 & #5: enforce <= 24 seeds (ADV-048) and reject conflicting baseline overrides."""
    assert axis_screen.MAX_BOUNDED_SEEDS_PER_ARM == 24
    # 24 seeds allowed, 25 seeds rejected
    assert len(axis_screen.validate_seed_list(list(range(1, 25)))) == 24
    with pytest.raises(ValueError, match="ADV-048"):
        axis_screen.validate_seed_list(list(range(1, 26)))
    with pytest.raises(ValueError, match="ADV-048"):
        axis_screen.build_wave3_execution_manifest(seeds=list(range(1, 26)))

    # Conflicting baseline_dose_adj override against canonical 6.57 dose axes rejected
    with pytest.raises(ValueError, match="Baseline conflict"):
        axis_screen.build_wave3_execution_manifest(
            seeds=list(range(1, 21)),
            baseline_dose_adj=7.57,
        )



def test_trajectory_sbc_template_activation_bounds_and_reproducibility() -> None:
    """ADV-091: trajectory SBC template activates every guarded axis with bounded synthetic counts."""
    template = build_balanced_trajectory_sbc_template()
    design = _trajectory_design_state(template)
    assert (template["N_runs"], template["T"], template["P"], template["S"]) == (16, 3, 2, 2)
    assert design["active_arms"] == [1, 2]
    assert design["has_shared_trigger_ident"] is True
    assert design["has_dose_variation"] is True
    assert design["has_vsp_variation"] is True

    rng_a = np.random.default_rng(4242)
    rng_b = np.random.default_rng(4242)
    truth_a, data_a = _draw_trajectory_prior_and_simulate(template, rng_a)
    truth_b, data_b = _draw_trajectory_prior_and_simulate(template, rng_b)
    assert truth_a == truth_b
    assert data_a["new_infections"] == data_b["new_infections"]
    assert len(truth_a) == 14
    assert len({tuple(row) for row in data_a["infected"]}) > 1
    assert sum(truth_a[f"f[{idx}]"] for idx in range(1, template["T"] + 1)) == pytest.approx(0.0)
    assert sum(truth_a[f"gamma_platform[{idx}]"] for idx in range(1, template["P"] + 1)) == pytest.approx(0.0)
    delta_sum = sum(truth_a[f"delta_surveillance[{idx}]"] for idx in range(1, template["S"] + 1))
    assert delta_sum - template["S"] * truth_a["delta_surveillance_mean"] == pytest.approx(0.0)

    for r_idx, n_agents in enumerate(data_a["N_agents"]):
        for t_idx in range(template["T"]):
            assert data_a["new_infections"][r_idx][t_idx] >= 0
            assert 0 <= data_a["infected"][r_idx][t_idx] <= n_agents
            assert 0 <= data_a["symptomatic"][r_idx][t_idx] <= data_a["new_infections"][r_idx][t_idx]
            assert data_a["recovered"][r_idx][t_idx] >= 0
            assert data_a["quarantined"][r_idx][t_idx] >= 0


def test_trajectory_cmdstan_defaults_to_dense_metric_without_touching_target(monkeypatch: pytest.MonkeyPatch) -> None:
    """ADV-020 v5: dense_e is sampler adaptation only and is the production trajectory default."""
    captured: dict[str, Any] = {}

    class _Model:
        def sample(self, **kwargs: Any) -> object:
            captured.update(kwargs)
            return object()

    monkeypatch.setattr(sbc_harness, "_trajectory_cmdstan_model", lambda: _Model())
    sbc_harness.fit_trajectory_cmdstan({"N_runs": 1}, chains=1, iter_warmup=1, iter_sampling=1)
    assert captured["metric"] == "dense_e"
    assert captured["adapt_delta"] == pytest.approx(0.95)
    assert captured["max_treedepth"] == 12


def test_trajectory_sbc_plumbing_with_stubbed_cmdstan_fit(monkeypatch: pytest.MonkeyPatch) -> None:
    """ADV-091: trajectory SBC extracts indexed transformed parameters and preserves diagnostics."""
    import pandas as pd

    labels = [
        "alpha_platform[1]", "alpha_platform[2]", "beta_d",
        "f[1]", "f[2]", "f[3]", "sigma_f",
        "gamma_platform[1]", "gamma_platform[2]", "delta_surveillance_mean",
        "delta_surveillance[1]", "delta_surveillance[2]", "eta_vsp", "phi",
    ]

    class _StubFit:
        def stan_variables(self) -> dict[str, np.ndarray]:
            return {
                "alpha_platform": np.zeros((80, 2)),
                "beta_d": np.zeros(80),
                "f": np.zeros((80, 3)),
                "sigma_f": np.zeros(80),
                "gamma_platform": np.zeros((80, 2)),
                "delta_surveillance_mean": np.zeros(80),
                "delta_surveillance": np.zeros((80, 2)),
                "eta_vsp": np.zeros(80),
                "phi": np.zeros(80),
            }

        def summary(self) -> pd.DataFrame:
            return pd.DataFrame(
                {"R_hat": [1.001] * len(labels), "ESS_bulk": [700.0] * len(labels)},
                index=labels,
            )

        def method_variables(self) -> dict[str, np.ndarray]:
            return {"divergent__": np.zeros(80)}

    monkeypatch.setattr(sbc_harness, "fit_trajectory_cmdstan", lambda *args, **kwargs: _StubFit())
    result = run_trajectory_sbc(
        n_replicates=3,
        chains=1,
        iter_warmup=5,
        iter_sampling=20,
        n_thinned_draws=9,
        n_bins=3,
        seed=99,
    )
    assert result.n_replicates == 3
    assert result.total_divergences == 0
    assert result.max_rhat == pytest.approx(1.001)
    assert result.min_ess_bulk == pytest.approx(700.0)
    assert len(result.ranks) == 14
    assert "f[2]" in result.ranks
    assert "delta_surveillance[2]" in result.ranks
    assert all(len(values) == 3 for values in result.ranks.values())


def test_adv020_v4_requires_trajectory_sbc_gates() -> None:
    """ADV-091: v4 schema fails closed when the production trajectory-SBC leg is absent or bad."""
    n_reps, n_draws = 200, 39
    ranks = {
        "alpha_platform[1]": [i % (n_draws + 1) for i in range(n_reps)],
        "beta_d": [(i * 7 + 3) % (n_draws + 1) for i in range(n_reps)],
    }
    sbc_block = {
        "n_replicates": n_reps,
        "n_draws": n_draws,
        "n_bins": 10,
        "ranks": ranks,
        "discrete_rank_test_jitter_free": True,
        "min_chi2_uniformity_p": 0.20,
        "min_discrete_ecdf_p": 0.20,
        "min_discrete_ks_p": 0.20,
        "min_chi2_uniformity_p_bonferroni": 0.40,
        "min_discrete_ecdf_p_bonferroni": 0.40,
        "min_discrete_ks_p_bonferroni": 0.40,
        "rank_mean_bonferroni_min_p": 0.30,
        "total_divergences": 0,
        "max_rhat": 1.004,
        "min_ess_bulk": 650.0,
    }
    receipt: dict[str, Any] = {
        "schema": "crusher/adv020-cmdstan-verification/v4",
        "environment": {
            "stanc_version_output": "stanc3 v2.39.0 (Unix)",
            "image_digest": "sha256:" + "a" * 64,
            "batch_environment": {
                "PYTHONHASHSEED": "1",
                "OPENBLAS_NUM_THREADS": "1",
                "OPENBLAS_CORETYPE": "NEHALEM",
                "NPY_DISABLE_CPU_FEATURES": "X86_V3,X86_V4,AVX512_ICL,AVX512_SPR",
            },
        },
        "results": {
            "compilation": [{"model": m, "compiled": True} for m in adv020.STAN_MODELS],
            "svd_rank_checks": adv020.run_svd_rank_checks(),
            "pytest": {"returncode": 0},
            "outbreak_input": {
                "input_source_sha256": "b" * 64,
                "provenance": {
                    "input_type": "raw_run_summary_csv",
                    "not_original_row_level_run_summary": False,
                    "reconstructed_from_aggregate": False,
                },
            },
            "cross_backend": {
                "chains": 4,
                "iter_sampling_per_chain": 3000,
                "post_warmup_draws_per_backend": 12000,
                "adapt_delta": 0.95,
                "cmdstan": {"divergences": 0, "max_rhat": 1.001, "min_ess_bulk": 2500.0},
                "hmc": {"divergences": 0, "max_rhat": 1.001, "min_ess_bulk": 2400.0},
                "comparison": {"max_abs_mean_diff": 0.01, "max_abs_sd_diff": 0.01},
            },
            "multicovariate_cross_backend": {
                "has_dose_variation": True,
                "has_vsp_variation": True,
                "design_full_rank": True,
                "design_condition_number": 3.5,
                "cmdstan": {"divergences": 0, "max_rhat": 1.002, "min_ess_bulk": 2200.0},
                "hmc": {"divergences": 0, "max_rhat": 1.002, "min_ess_bulk": 2100.0},
                "comparison": {"max_abs_mean_diff": 0.015, "max_abs_sd_diff": 0.012},
            },
            "sbc": copy.deepcopy(sbc_block),
            "trajectory_sbc": copy.deepcopy(sbc_block),
            "prior_shift": {
                "shift_d0": 0.5,
                "dose_adj_unchanged": True,
                "max_alpha_diff": 0.52,
                "alpha_recentered_diff": 0.01,
                "beta_d_diff": 0.01,
                "delta_diff": 0.01,
                "eta_vsp_diff": 0.01,
            },
        },
    }
    checks = adv020.verification_checks(receipt)
    assert all(checks.values()), {k: v for k, v in checks.items() if not v}
    assert "trajectory_sbc_replicate_count_met" in checks
    assert "trajectory_sbc_rank_mean_uniform" in checks

    missing = copy.deepcopy(receipt)
    del missing["results"]["trajectory_sbc"]
    missing_checks = adv020.verification_checks(missing)
    assert missing_checks["trajectory_sbc_replicate_count_met"] is False

    fallback = copy.deepcopy(receipt)
    fallback_block = fallback["results"]["trajectory_sbc"]
    del fallback_block["ranks"]
    fallback_block["min_chi2_uniformity_p"] = 0.01
    fallback_block["min_chi2_uniformity_p_bonferroni"] = 0.14
    assert adv020.verification_checks(fallback)["trajectory_sbc_discrete_chi2_uniform"] is True
    fallback_block["min_chi2_uniformity_p_bonferroni"] = 0.04
    assert adv020.verification_checks(fallback)["trajectory_sbc_discrete_chi2_uniform"] is False

    nonuniform = copy.deepcopy(receipt)
    nonuniform["results"]["trajectory_sbc"]["ranks"]["alpha_platform[1]"] = [0] * n_reps
    assert adv020.verification_checks(nonuniform)["trajectory_sbc_discrete_chi2_uniform"] is False

    bad = copy.deepcopy(receipt)
    bad["results"]["trajectory_sbc"]["total_divergences"] = 1
    assert adv020.verification_checks(bad)["trajectory_sbc_zero_divergences"] is False


def _stub_cmdstanpy_utils(
    monkeypatch: pytest.MonkeyPatch,
    cmdstan_path_fn: Any,
) -> Any:
    """Install a clean in-memory cmdstanpy.utils stub without requiring cmdstanpy (ADV-115)."""
    from types import ModuleType

    pkg = ModuleType("cmdstanpy")
    utils_mod = ModuleType("cmdstanpy.utils")
    utils_mod.EXTENSION = ""  # type: ignore[attr-defined]
    utils_mod.cmdstan_path = cmdstan_path_fn  # type: ignore[attr-defined]
    pkg.utils = utils_mod  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "cmdstanpy", pkg)
    monkeypatch.setitem(sys.modules, "cmdstanpy.utils", utils_mod)
    return utils_mod


def test_cmdstan_active_summary_restricts_stansummary_to_truth_parameters(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """ADV-020 v5: active-only stansummary preserves diagnostics without generated-quantity cost."""
    from types import SimpleNamespace

    captured: dict[str, Any] = {}

    def _fake_run(cmd: list[str], **kwargs: Any) -> object:
        captured["cmd"] = list(cmd)
        output = next(item.split("=", 1)[1] for item in cmd if item.startswith("--csv_filename="))
        Path(output).write_text(
            "name,Mean,MCSE,StdDev,MAD,5%,50%,95%,ESS_bulk,ESS_tail,ESS_bulk/s,R_hat\n"
            '"alpha_platform[1]",0,0,1,0,0,0,0,3000,3000,100,1.001\n'
            '"beta_d",0,0,1,0,0,0,0,2500,2500,100,1.002\n',
            encoding="utf-8",
        )
        return SimpleNamespace(returncode=0, stderr="", stdout="")

    cmdstanpy_utils = _stub_cmdstanpy_utils(monkeypatch, lambda: "/cmdstan")
    assert cmdstanpy_utils.cmdstan_path() == "/cmdstan"
    monkeypatch.setattr(sbc_harness.subprocess, "run", _fake_run)
    fit = SimpleNamespace(runset=SimpleNamespace(csv_files=[str(tmp_path / "chain.csv")]))
    active = {"alpha_platform[1]", "beta_d"}
    max_rhat, min_ess = sbc_harness._cmdstan_active_rhat_ess(fit, active_params=active)

    cmd = captured["cmd"]
    assert cmd.count("--include_param") == 2
    assert "alpha_platform[1]" in cmd
    assert "beta_d" in cmd
    csv_option_index = next(idx for idx, item in enumerate(cmd) if item.startswith("--csv_filename="))
    include_indices = [idx for idx, item in enumerate(cmd) if item == "--include_param"]
    assert all(idx < csv_option_index for idx in include_indices)
    assert cmd[-1].endswith("chain.csv")
    assert max_rhat == pytest.approx(1.002)
    assert min_ess == pytest.approx(2500.0)


def test_cmdstan_scalar_diagnostics_fail_closed_on_missing_or_nonfinite_rows() -> None:
    """ADV-020 v5: missing or non-finite CmdStan summary evidence is NaN, never silently clean."""
    import pandas as pd

    summary = pd.DataFrame(
        {"R_hat": [1.001, float("nan")], "ESS_bulk": [700.0, float("inf")]},
        index=["alpha_platform[1]", "beta_d"],
    )
    missing = sbc_harness._cmdstan_summary_scalar_diagnostic(
        summary,
        column="R_hat",
        active_params={"alpha_platform[1]", "phi"},
        reducer=max,
    )
    nonfinite = sbc_harness._cmdstan_summary_scalar_diagnostic(
        summary,
        column="R_hat",
        active_params={"alpha_platform[1]", "beta_d"},
        reducer=max,
    )
    assert math.isnan(missing)
    assert math.isnan(nonfinite)

    finite = sbc_harness._cmdstan_summary_scalar_diagnostic(
        summary,
        column="ESS_bulk",
        active_params={"alpha_platform[1]"},
        reducer=min,
    )
    assert finite == pytest.approx(700.0)


def test_trajectory_cmdstan_scalar_wrappers_read_active_summary() -> None:
    """ADV-020 v5: public trajectory diagnostic wrappers retain their active-parameter contract."""
    from types import SimpleNamespace

    import pandas as pd

    fit = SimpleNamespace(summary=lambda: pd.DataFrame(
        {"R_hat": [1.001, 1.2], "ESS_bulk": [700.0, 10.0]},
        index=["alpha_platform[1]", "phi"],
    ))
    active = {"alpha_platform[1]"}
    assert sbc_harness.trajectory_fit_max_rhat(fit, active_params=active) == pytest.approx(1.001)
    assert sbc_harness.trajectory_fit_min_ess(fit, active_params=active) == pytest.approx(700.0)


def test_cmdstan_active_summary_fallback_and_stansummary_failure(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """ADV-020 v5: diagnostic fallback is explicit and stansummary failure raises fail-closed."""
    from types import SimpleNamespace

    import pandas as pd

    cmdstanpy_utils = _stub_cmdstanpy_utils(
        monkeypatch,
        lambda: (_ for _ in ()).throw(ValueError("no CmdStan")),
    )
    expected = pd.DataFrame({"R_hat": [1.0], "ESS_bulk": [500.0]}, index=["beta_d"])
    fit = SimpleNamespace(
        runset=SimpleNamespace(csv_files=[str(tmp_path / "chain.csv")]),
        summary=lambda: expected,
    )
    assert sbc_harness._cmdstan_active_summary(fit, active_params={"beta_d"}) is expected

    monkeypatch.setattr(cmdstanpy_utils, "cmdstan_path", lambda: "/cmdstan")
    monkeypatch.setattr(
        sbc_harness.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(returncode=1, stderr="summary failed", stdout=""),
    )
    with pytest.raises(RuntimeError, match="stansummary failed"):
        sbc_harness._cmdstan_active_summary(fit, active_params={"beta_d"})


def test_outbreak_sbc_cmdstan_branch_uses_active_cmdstan_diagnostics(monkeypatch: pytest.MonkeyPatch) -> None:
    """ADV-020 v5: CmdStan outbreak SBC uses the one-summary active diagnostic path."""
    truth = {"alpha_platform[1]": 0.5}
    captured: dict[str, Any] = {}

    monkeypatch.setattr(sbc_harness, "build_balanced_sbc_template", lambda **kwargs: {"template": True})
    monkeypatch.setattr(sbc_harness, "_draw_prior_and_simulate", lambda template, rng: (truth, {"data": True}))
    monkeypatch.setattr(sbc_harness, "fit_outbreak_backend", lambda *args, **kwargs: object())
    monkeypatch.setattr(sbc_harness, "outbreak_fit_divergences", lambda fit: 0)
    monkeypatch.setattr(
        sbc_harness,
        "_extract_thinned_draws",
        lambda fit, names, n_keep: {name: np.zeros(n_keep) for name in names},
    )

    def _active_diag(fit: object, *, active_params: set[str]) -> tuple[float, float]:
        captured["active_params"] = set(active_params)
        return 1.001, 700.0

    def _forbidden_hmc_diag(fit: object, *, active_params: set[str]) -> float:
        raise AssertionError("HMC diagnostic path used for a CmdStan fit")

    monkeypatch.setattr(sbc_harness, "_cmdstan_active_rhat_ess", _active_diag)
    monkeypatch.setattr(sbc_harness, "outbreak_fit_max_rhat", _forbidden_hmc_diag)
    monkeypatch.setattr(sbc_harness, "outbreak_fit_min_ess", _forbidden_hmc_diag)

    result = sbc_harness.run_outbreak_sbc(
        n_replicates=1,
        chains=1,
        iter_warmup=1,
        iter_sampling=2,
        n_thinned_draws=2,
        n_bins=1,
        backend="cmdstan",
    )
    assert captured["active_params"] == set(truth)
    assert result.total_divergences == 0
    assert result.max_rhat == pytest.approx(1.001)
    assert result.min_ess_bulk == pytest.approx(700.0)

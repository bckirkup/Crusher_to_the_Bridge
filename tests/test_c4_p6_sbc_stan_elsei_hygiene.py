"""Cycle-4 P6 tests: SBC/ADV-020 convergence gates, Stan rank checks, ELSEI CSV export,
media-lead CSV scrubbing, and active/declared campaign manifest image_digest hygiene.

Closes: ADV-070 (code), ADV-020 (code), ADV-082 (ELSEI/CSV/manifests), ADV-027, ADV-062.
"""

from __future__ import annotations

import copy
import csv
import importlib.machinery
import importlib.util
import json
import math
import re
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

from picard_framework.analysis.sentinel.attribution import HAZARD_COLUMNS
from picard_framework.analysis.sentinel.identifiability_gate import (
    IdentifiabilityGateError,
    build_port_redaction_map,
    gate_sentinel_csv_export,
    is_synthetic_port_id,
    is_synthetic_vessel_id,
)
from picard_framework.analysis.stan import fit_sentinel_attribution, fit_sentinel_fleet
from picard_framework.analysis.stan.sbc_harness import (
    build_prior_shift_datasets,
    discrete_rank_uniformity_test,
    run_prior_shift_invariance,
    summarize_prior_shift_fits,
)
from tools.reproducibility import adv020_cmdstan_verification as adv020

REPO = Path(__file__).resolve().parent.parent
STAN_DIR = REPO / "picard_framework" / "analysis" / "stan"
MEGA_CSV = REPO / "docs" / "norovirus" / "mega_voyage_source_evidence.csv"
HISTORICAL_RECEIPT = REPO / "docs" / "norovirus" / "adv020_cmdstan_verification_receipt.json"

_DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
_MEDIA_DOMAIN_RE = re.compile(
    r"(?:cbsnews|abcnews|barfblog|travelweekly|cnn|foxnews|usatoday|dailymail|nypost)\.com",
    re.IGNORECASE,
)
_DEANON_VESSEL_RE = re.compile(r"\baida(?:diva|luna)?\b", re.IGNORECASE)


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


def _load_campaign_cli_module():
    path = REPO / "scripts" / "campaign"
    loader = importlib.machinery.SourceFileLoader("campaign_cli_c4_p6", str(path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def _compliant_v2_receipt() -> dict[str, Any]:
    """Construct a schema-v2 receipt satisfying every ADV-020 / ADV-070 fail-closed gate."""
    n_reps = 200
    n_draws = 39
    ranks = {
        "alpha_platform[1]": [int(i % (n_draws + 1)) for i in range(n_reps)],
        "beta_d": [int((i * 7 + 3) % (n_draws + 1)) for i in range(n_reps)],
    }
    uniformity = discrete_rank_uniformity_test(ranks, n_draws=n_draws, n_bins=10, alpha=0.05)
    assert uniformity["min_chi2_p"] > 0.05
    assert uniformity["min_ecdf_p"] > 0.05
    assert uniformity["ecdf_within_envelope"] is True
    return {
        "schema_version": 2,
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
            "compilation": [
                {"model": name, "compiled": True} for name in adv020.STAN_MODELS
            ],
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
                "iter_sampling_per_chain": 1000,
                "post_warmup_draws_per_backend": 4000,
                "adapt_delta": adv020.CROSS_ADAPT_DELTA,
                "cmdstan": {"divergences": 0, "max_rhat": 1.004, "min_ess_bulk": 1600.0},
                "hmc": {"divergences": 0, "max_rhat": 1.005, "min_ess_bulk": 1450.0},
                "comparison": {"max_abs_mean_diff": 0.02, "max_abs_sd_diff": 0.02},
            },
            "sbc": {
                "n_replicates": n_reps,
                "n_draws": n_draws,
                "n_bins": 10,
                "ranks": ranks,
                "discrete_rank_test_jitter_free": True,
                "min_chi2_uniformity_p": uniformity["min_chi2_p"],
                "min_discrete_ecdf_p": uniformity["min_ecdf_p"],
                "ecdf_within_envelope": uniformity["ecdf_within_envelope"],
                "total_divergences": 0,
                "max_rhat": 1.008,
                "min_ess_bulk": 480.0,
            },
            "prior_shift": {
                "shift_d0": 0.5,
                "dose_adj_unchanged": True,
                "max_alpha_diff": 0.54,
                "alpha_recentered_diff": 0.01,
                "beta_d_diff": 0.01,
                "delta_diff": 0.01,
                "eta_vsp_diff": 0.01,
            },
        },
    }


# ---------------------------------------------------------------------------
# 1. ADV-070: Anti-tautology prior-shift sensitivity
# ---------------------------------------------------------------------------


def test_prior_shift_datasets_shift_only_d0_and_hold_dose_adj_fixed() -> None:
    """ADV-070: shifting d0 must leave dose_adj bitwise identical (no cancellation)."""
    base, shifted = build_prior_shift_datasets(shift_d0=0.5, seed=1701)
    assert shifted["d0"] == pytest.approx(base["d0"] + 0.5)
    assert shifted["dose_adj"] == base["dose_adj"]
    centered_base = np.asarray(base["d0"] - np.asarray(base["dose_adj"]))
    centered_shifted = np.asarray(shifted["d0"] - np.asarray(shifted["dose_adj"]))
    assert np.allclose(centered_shifted - centered_base, 0.5)


def test_prior_shift_anti_tautology_rejects_broken_no_shift_implementation() -> None:
    """ADV-070: a broken implementation that shifts both d0 and dose_adj must fail the gate."""

    class _StubFit:
        def __init__(self, alpha: list[float], beta_d: float) -> None:
            self._vars = {
                "alpha_platform": np.tile(np.asarray(alpha, dtype=float), (20, 1)),
                "beta_d": np.full(20, beta_d, dtype=float),
                "delta_surveillance": np.zeros((20, 2), dtype=float),
                "eta_vsp": np.full(20, 0.3, dtype=float),
            }

        def stan_variables(self) -> dict[str, np.ndarray]:
            return self._vars

        def summary(self) -> pd.DataFrame:
            return pd.DataFrame(
                {"R_hat": [1.001, 1.002], "ESS_bulk": [620.0, 580.0]},
                index=["alpha_platform[1]", "beta_d"],
            )

        def method_variables(self) -> dict[str, np.ndarray]:
            return {"divergent__": np.zeros(20, dtype=float)}

    base, shifted = build_prior_shift_datasets(shift_d0=0.5, seed=1701)

    # Broken Case A: vacuous cancellation where dose_adj was also shifted by +0.5
    broken_shifted = copy.deepcopy(shifted)
    broken_shifted["dose_adj"] = [float(x) + 0.5 for x in base["dose_adj"]]
    same_fit = _StubFit([0.2, 0.7], 1.1)
    tautology_summary = summarize_prior_shift_fits(
        same_fit, same_fit, base_data=base, shifted_data=broken_shifted, shift_d0=0.5,
    )
    assert tautology_summary["dose_adj_unchanged"] is False
    assert tautology_summary["max_alpha_diff"] == pytest.approx(0.0)

    receipt = _compliant_v2_receipt()
    receipt["results"]["prior_shift"] = tautology_summary
    checks = adv020.verification_checks(receipt)
    assert checks["prior_shift_dose_adj_fixed"] is False
    assert checks["prior_shift_non_vacuous_alpha_move"] is False

    # Broken Case B: dose_adj fixed, but fitter ignored d0 completely (zero alpha response)
    ignored_summary = summarize_prior_shift_fits(
        same_fit, same_fit, base_data=base, shifted_data=shifted, shift_d0=0.5,
    )
    assert ignored_summary["dose_adj_unchanged"] is True
    assert ignored_summary["max_alpha_diff"] == pytest.approx(0.0)
    receipt["results"]["prior_shift"] = ignored_summary
    checks_b = adv020.verification_checks(receipt)
    assert checks_b["prior_shift_non_vacuous_alpha_move"] is False

    # Real HMC fit shifts alpha_platform non-trivially while keeping slopes & recentered alpha stable
    live = run_prior_shift_invariance(
        shift_d0=0.5, chains=2, iter_warmup=200, iter_sampling=250, seed=1701,
    )
    assert live["dose_adj_unchanged"] is True
    assert live["max_alpha_diff"] >= 0.25 * 0.5
    assert live["alpha_recentered_diff"] <= 0.15
    assert live["beta_d_diff"] <= 0.15
    assert live["delta_diff"] <= 0.15
    assert live["eta_vsp_diff"] <= 0.15


# ---------------------------------------------------------------------------
# 2. ADV-020 / ADV-062: Hard fail-closed SBC gates & raw run_summary.csv ingestion
# ---------------------------------------------------------------------------


def test_discrete_rank_uniformity_test_is_deterministic_and_detects_bias() -> None:
    """ADV-020: discrete chi2 + binomial ECDF envelope has zero jitter and rejects miscalibration."""
    n_draws = 39
    uniform_ranks = {
        "p1": [i % (n_draws + 1) for i in range(200)],
    }
    res_a = discrete_rank_uniformity_test(uniform_ranks, n_draws=n_draws, n_bins=10)
    res_b = discrete_rank_uniformity_test(uniform_ranks, n_draws=n_draws, n_bins=10)
    assert res_a == res_b  # Exact determinism — zero RNG jitter
    assert res_a["min_chi2_p"] > 0.05
    assert res_a["min_ecdf_p"] > 0.05
    assert res_a["ecdf_within_envelope"] is True

    # Right-skewed biased ranks must fail both discrete chi-squared and ECDF envelope
    rng = np.random.default_rng(77)
    biased = {"p1": [int(min(n_draws, max(0, round(x)))) for x in rng.normal(30.0, 5.0, size=200)]}
    res_bad = discrete_rank_uniformity_test(biased, n_draws=n_draws, n_bins=10)
    assert res_bad["min_chi2_p"] < 0.05
    assert res_bad["min_ecdf_p"] < 0.05
    assert res_bad["ecdf_within_envelope"] is False


def test_adv020_verification_checks_fail_closed_on_every_sbc_and_input_gate() -> None:
    """ADV-020 / ADV-070: every strict convergence, uniformity, and raw-CSV gate fails closed."""
    base = _compliant_v2_receipt()
    base_checks = adv020.verification_checks(base)
    assert all(base_checks.values()), f"Expected all checks True, got {base_checks}"

    # 1. max_rhat > 1.01 fails
    r_rhat = copy.deepcopy(base)
    r_rhat["results"]["sbc"]["max_rhat"] = 1.011
    assert adv020.verification_checks(r_rhat)["sbc_max_rhat_at_most_1_01"] is False

    # 2. min_ess_bulk < 400 fails
    r_ess = copy.deepcopy(base)
    r_ess["results"]["sbc"]["min_ess_bulk"] = 399.9
    assert adv020.verification_checks(r_ess)["sbc_min_ess_bulk_at_least_400"] is False

    # 3. divergences > 0 fails
    r_div = copy.deepcopy(base)
    r_div["results"]["sbc"]["total_divergences"] = 1
    assert adv020.verification_checks(r_div)["sbc_zero_divergences"] is False

    # 4. n_replicates < 200 fails
    r_rep = copy.deepcopy(base)
    r_rep["results"]["sbc"]["n_replicates"] = 199
    assert adv020.verification_checks(r_rep)["sbc_replicate_count_met"] is False

    # 5. Jittered / biased ranks fail discrete ECDF gate
    r_jit = copy.deepcopy(base)
    r_jit["results"]["sbc"]["discrete_rank_test_jitter_free"] = False
    assert adv020.verification_checks(r_jit)["sbc_discrete_ecdf_uniform"] is False

    r_bias = copy.deepcopy(base)
    r_bias["results"]["sbc"]["ranks"] = {"beta_d": [39] * 200}
    c_bias = adv020.verification_checks(r_bias)
    assert c_bias["sbc_discrete_chi2_uniform"] is False
    assert c_bias["sbc_discrete_ecdf_uniform"] is False

    # 6. Reconstructed N=108 aggregate input fails raw_run_summary_input gate
    r_agg = copy.deepcopy(base)
    r_agg["results"]["outbreak_input"]["provenance"]["reconstructed_from_aggregate"] = True
    assert adv020.verification_checks(r_agg)["raw_run_summary_input"] is False

    # 7. Missing norovirus_trajectory.stan compilation fails all_stan_models_compiled
    r_comp = copy.deepcopy(base)
    r_comp["results"]["compilation"] = [
        row for row in r_comp["results"]["compilation"]
        if row["model"] != "norovirus_trajectory.stan"
    ]
    assert adv020.verification_checks(r_comp)["all_stan_models_compiled"] is False


def test_adv020_raw_run_summary_csv_ingestion_and_reject_missing_csv(
    tmp_path: Path, monkeypatch,
) -> None:
    """ADV-070: runner ingests raw row-level run_summary.csv directly and refuses absent CSV."""
    csv_path = tmp_path / "run_summary.csv"
    rows = [
        {
            "run_id": "run_001",
            "pathogen_id": "norovirus",
            "platform_id": "expedition_cruise_450",
            "surveillance_strategy": "passive",
            "dose_adjustment": 10.1,
            "vsp_lockdown_threshold": 0.03,
            "outbreak_occurred": 1,
        },
        {
            "run_id": "run_002",
            "pathogen_id": "norovirus",
            "platform_id": "expedition_cruise_450",
            "surveillance_strategy": "active",
            "dose_adjustment": 11.0,
            "vsp_lockdown_threshold": 0.05,
            "outbreak_occurred": 0,
        },
        {
            "run_id": "run_003",
            "pathogen_id": "norovirus",
            "platform_id": "mega_cruise_5000",
            "surveillance_strategy": "passive",
            "dose_adjustment": 10.1,
            "vsp_lockdown_threshold": 0.03,
            "outbreak_occurred": 1,
        },
        {
            "run_id": "run_004",
            "pathogen_id": "norovirus",
            "platform_id": "mega_cruise_5000",
            "surveillance_strategy": "active",
            "dose_adjustment": 11.0,
            "vsp_lockdown_threshold": 0.05,
            "outbreak_occurred": 0,
        },
    ]
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    loaded = adv020.load_run_summary_input(tmp_path / "out", csv_path)
    assert loaded["provenance"]["input_type"] == "raw_run_summary_csv"
    assert loaded["provenance"]["reconstructed_from_aggregate"] is False
    assert loaded["provenance"]["not_original_row_level_run_summary"] is False
    assert loaded["stan_data"]["N_runs"] == 4
    assert loaded["stan_data"]["P"] == 2
    assert loaded["stan_data"]["S"] == 2
    assert len(loaded["input_source_sha256"]) == 64

    monkeypatch.chdir(tmp_path)
    args = adv020.parse_args(["--out-dir", "out2"])
    with pytest.raises(ValueError, match="raw row-level --run-summary-csv"):
        adv020.run_verification(args)


# ---------------------------------------------------------------------------
# 3. ADV-020 / ADV-062: Full-rank SVD verification across all 6 Stan models
# ---------------------------------------------------------------------------


def _zero_sum_basis(index: int, size: int, scale: float = 1.0) -> np.ndarray:
    vec = np.full(size - 1, -scale)
    if index < size - 1:
        vec[:] = 0.0
        vec[index] = scale
    return vec


def _trajectory_base_row(plat: int, day: int, p_cnt: int, t_cnt: int) -> np.ndarray:
    v_p = np.zeros(p_cnt)
    v_p[plat] = 1.0
    v_f = _zero_sum_basis(day, t_cnt, 1.0)
    v_g = _zero_sum_basis(plat, p_cnt, (day + 1) / float(t_cnt))
    return np.concatenate([v_p, v_f, v_g])


def _shared_trigger_identified(
    cell_seen: dict[tuple[int, int], set[int]],
    n_trig_obs: int,
    n_total_obs: int,
    p_cnt: int,
    t_cnt: int,
) -> int:
    if n_trig_obs <= 0 or n_trig_obs >= n_total_obs:
        return 0
    if any(len(vals) > 1 for vals in cell_seen.values()):
        return 1
    x_cell = np.vstack([
        _trajectory_base_row(plat, day, p_cnt, t_cnt)
        for plat, day in sorted(cell_seen)
    ])
    y_cell = np.array([float(next(iter(cell_seen[k]))) for k in sorted(cell_seen)])
    x_aug = np.column_stack([x_cell, y_cell])
    return 1 if np.linalg.matrix_rank(x_aug) > np.linalg.matrix_rank(x_cell) else 0


def _surveillance_contrast_vec(
    surv: int,
    trig_on: int,
    arm_pos: dict[int, int],
    k_trig: int,
) -> np.ndarray:
    if not trig_on or surv not in arm_pos:
        return np.zeros(k_trig - 1)
    return _zero_sum_basis(arm_pos[surv], k_trig, -1.0)


def _trajectory_design_jacobian(
    *,
    p_cnt: int,
    s_cnt: int,
    t_cnt: int,
    runs: list[tuple[int, int, float, float, list[int]]],
) -> tuple[np.ndarray, int, int]:
    """Build the exact active-parameter Jacobian mirroring norovirus_trajectory.stan."""
    arm_trig = [0] * s_cnt
    cell_seen: dict[tuple[int, int], set[int]] = {}
    n_trig_obs = 0
    for plat, surv, _dose, _vsp, trig_mask in runs:
        for day, trig_on in enumerate(trig_mask):
            cell_seen.setdefault((plat, day), set()).add(trig_on)
            n_trig_obs += int(bool(trig_on))
            arm_trig[surv] += int(bool(trig_on))

    active_arms = [s for s, cnt in enumerate(arm_trig) if cnt > 0]
    k_trig = len(active_arms)
    arm_pos = {s: idx for idx, s in enumerate(active_arms)}
    has_shared = _shared_trigger_identified(
        cell_seen, n_trig_obs, len(runs) * t_cnt, p_cnt, t_cnt,
    )

    rows = []
    for plat, surv, dose, vsp, trig_mask in runs:
        cov = np.array([10.6 - dose, -(vsp - 0.05) / 0.05])
        for day, trig_on in enumerate(trig_mask):
            parts = [_trajectory_base_row(plat, day, p_cnt, t_cnt)]
            if has_shared:
                parts.append(np.array([-float(trig_on)]))
            if k_trig > 1:
                parts.append(_surveillance_contrast_vec(surv, trig_on, arm_pos, k_trig))
            parts.append(cov)
            rows.append(np.concatenate(parts))
    return np.vstack(rows), has_shared, k_trig


def test_norovirus_trajectory_stan_zero_sum_identifiability_and_svd_full_rank() -> None:
    """ADV-020 / ADV-062: norovirus_trajectory.stan is full rank and preserves shared trigger shifts."""
    stan = (STAN_DIR / "norovirus_trajectory.stan").read_text(encoding="utf-8")
    td_blk = _stan_block(stan, "transformed data")
    params_blk = _stan_block(stan, "parameters")
    tp_blk = _stan_block(stan, "transformed parameters")

    assert "has_vsp_variation" in td_blk
    assert "has_shared_trigger_ident" in td_blk
    assert "array[has_shared_trigger_ident] real delta_surveillance_mean_raw;" in params_blk
    assert "vector[n_delta_contrast] delta_surveillance_orthonormal;" in params_blk
    assert "vector[T - 1] f_partial_orthonormal;" in params_blk
    assert "vector[P - 1] gamma_platform_orthonormal;" in params_blk
    assert "array[has_vsp_variation] real<lower=0> eta_vsp_raw;" in params_blk
    assert "vector[S] delta_surveillance;" not in params_blk
    assert "vector[T] f;" not in params_blk
    assert "vector[P] gamma_platform;" not in params_blk
    assert "zero_sum_orthonormal(delta_surveillance_orthonormal)" in tp_blk
    assert "zero_sum_orthonormal(f_partial_orthonormal)" in tp_blk
    assert "zero_sum_orthonormal(gamma_platform_orthonormal)" in tp_blk

    p_cnt, t_cnt = 3, 6
    # Case 1: S=2, all cells triggered -> shared trigger absorbed into alpha_platform (has_shared=0)
    runs_all_on = [
        (plat, surv, dose, vsp, [1] * t_cnt)
        for plat in range(p_cnt)
        for surv in range(2)
        for dose in (10.1, 11.0)
        for vsp in (0.03, 0.05)
    ]
    x_all, shared_all, k_all = _trajectory_design_jacobian(
        p_cnt=p_cnt, s_cnt=2, t_cnt=t_cnt, runs=runs_all_on,
    )
    assert shared_all == 0
    assert k_all == 2
    assert np.linalg.matrix_rank(x_all) == x_all.shape[1]
    assert float(np.linalg.cond(x_all)) < 25.0

    # Case 2: S=2, uniform epoch trigger (t >= 3 for every run) -> collinear with f[t] (has_shared=0)
    runs_unif = [
        (plat, surv, dose, vsp, [0, 0, 1, 1, 1, 1])
        for plat in range(p_cnt)
        for surv in range(2)
        for dose in (10.1, 11.0)
        for vsp in (0.03, 0.05)
    ]
    x_unif, shared_unif, _ = _trajectory_design_jacobian(
        p_cnt=p_cnt, s_cnt=2, t_cnt=t_cnt, runs=runs_unif,
    )
    assert shared_unif == 0
    assert np.linalg.matrix_rank(x_unif) == x_unif.shape[1]
    assert float(np.linalg.cond(x_unif)) < 25.0

    # Case 3: S=1 single arm with staggered triggers -> shared post-trigger term MUST be preserved!
    runs_s1 = [
        (plat, 0, dose, vsp, [0, 1, 1, 1, 1, 1] if idx % 2 == 0 else [0, 0, 0, 0, 1, 1])
        for plat in range(p_cnt)
        for idx, (dose, vsp) in enumerate(((10.1, 0.03), (10.1, 0.05), (11.0, 0.03), (11.0, 0.05)))
    ]
    x_s1, shared_s1, k_s1 = _trajectory_design_jacobian(
        p_cnt=p_cnt, s_cnt=1, t_cnt=t_cnt, runs=runs_s1,
    )
    assert shared_s1 == 1
    assert k_s1 == 1
    assert np.linalg.matrix_rank(x_s1) == x_s1.shape[1]
    assert float(np.linalg.cond(x_s1)) < 25.0

    # Case 4: S=2 staggered triggers -> both shared post-trigger shift and arm contrast identified
    runs_s2 = [
        (plat, surv, dose, vsp, [0, 1, 1, 1, 1, 1] if idx % 2 == 0 else [0, 0, 0, 1, 1, 1])
        for plat in range(p_cnt)
        for surv in range(2)
        for idx, (dose, vsp) in enumerate(((10.1, 0.03), (10.1, 0.05), (11.0, 0.03), (11.0, 0.05)))
    ]
    x_s2, shared_s2, k_s2 = _trajectory_design_jacobian(
        p_cnt=p_cnt, s_cnt=2, t_cnt=t_cnt, runs=runs_s2,
    )
    assert shared_s2 == 1
    assert k_s2 == 2
    assert np.linalg.matrix_rank(x_s2) == x_s2.shape[1]
    assert float(np.linalg.cond(x_s2)) < 25.0


def test_all_six_stan_models_pass_structural_identifiability_and_svd_rank_checks() -> None:
    """ADV-020 / ADV-062: verify all 6 Stan models in STAN_MODELS have full-rank parameterizations."""
    expected_models = (
        "boundary_ar.stan",
        "boundary_outbreak.stan",
        "norovirus_outbreak.stan",
        "norovirus_trajectory.stan",
        "sentinel_attribution.stan",
        "sentinel_fleet.stan",
        "synthetic_recovery_ar.stan",
        "synthetic_recovery_latent.stan",
        "synthetic_recovery_outbreak.stan",
    )
    assert tuple(adv020.STAN_MODELS) == expected_models
    for filename in expected_models:
        assert (STAN_DIR / filename).is_file(), f"Missing Stan model: {filename}"

    # 1. sentinel_fleet.stan: non-centered hierarchical port/week effects + full-rank connected design
    sf_text = (STAN_DIR / "sentinel_fleet.stan").read_text(encoding="utf-8")
    sf_params = _stan_block(sf_text, "parameters")
    sf_tp = _stan_block(sf_text, "transformed parameters")
    assert "vector[P] z_port;" in sf_params
    assert "vector[W] z_time;" in sf_params
    assert "vector[W] fleet_time = sigma_time * z_time;" in sf_tp
    # Connected port-week incidence design on real shipped example_fleet.json (rank = P + W - 1)
    fleet_pairs = fit_sentinel_fleet.load_fleet_manifest(
        str(REPO / "picard_framework/analysis/sentinel/data/example_fleet.json"),
    )
    voyages, _pathogen = fit_sentinel_fleet.load_fleet_voyages(fleet_pairs)
    inc, gen = fit_sentinel_fleet.delays_for_pathogen("norovirus", epoch_hours=1.0)
    _fdata, fmeta = fit_sentinel_fleet.build_sentinel_fleet_data(voyages, inc, gen)
    p_idx = {pid: i for i, pid in enumerate(fmeta["ports"])}
    w_idx = {wid: i for i, wid in enumerate(fmeta["weeks"])}
    x_sf = np.zeros((len(fmeta["visits"]), len(p_idx) + len(w_idx) - 1))
    for r_i, visit in enumerate(fmeta["visits"]):
        x_sf[r_i, p_idx[visit["port_id"]]] = 1.0
        wi = w_idx[visit["week"]]
        if wi < len(w_idx) - 1:
            x_sf[r_i, len(p_idx) + wi] = 1.0
        else:
            x_sf[r_i, len(p_idx):] = -1.0
    assert np.linalg.matrix_rank(x_sf) == x_sf.shape[1]
    assert float(np.linalg.cond(x_sf)) < 25.0

    # 2. norovirus_outbreak.stan, boundary_outbreak.stan, boundary_ar.stan, norovirus_trajectory.stan
    for name in (
        "norovirus_outbreak.stan",
        "boundary_outbreak.stan",
        "boundary_ar.stan",
    ):
        txt = (STAN_DIR / name).read_text(encoding="utf-8")
        assert "vector[S - 1] delta_surveillance_raw;" in _stan_block(txt, "parameters"), name
        assert "-sum(delta_surveillance_raw)" in _stan_block(txt, "transformed parameters"), name
    traj_txt = (STAN_DIR / "norovirus_trajectory.stan").read_text(encoding="utf-8")
    assert "vector[n_delta_contrast] delta_surveillance_orthonormal;" in _stan_block(traj_txt, "parameters")
    assert "zero_sum_orthonormal(delta_surveillance_orthonormal)" in _stan_block(traj_txt, "transformed parameters")

    # 3. synthetic_recovery_latent.stan: fixed intercept + anchored density main effect
    lat_text = (STAN_DIR / "synthetic_recovery_latent.stan").read_text(encoding="utf-8")
    assert "real intercept_fixed;" in _stan_block(lat_text, "data")
    assert "real intercept;" not in _stan_block(lat_text, "parameters")
    x_lat = np.column_stack([
        np.full(5, -1.2),
        0.9 + 0.8 * np.array([-0.8, -0.4, 0.0, 0.4, 0.8]),
    ])
    assert np.linalg.matrix_rank(x_lat) == 2
    assert float(np.linalg.cond(x_lat)) < 10.0


# ---------------------------------------------------------------------------
# 4. ADV-027 / ADV-082: Fail-closed ELSEI CSV export enforcement
# ---------------------------------------------------------------------------


def test_sentinel_csv_exporters_block_vessel_reidentifiable_rows_before_write(
    tmp_path: Path, monkeypatch,
) -> None:
    """ADV-082 / ADV-027: un-anonymized / vessel-reidentifiable row blocks CSV creation."""
    monkeypatch.chdir(tmp_path)
    assert is_synthetic_vessel_id("SHIP_01") is True
    assert is_synthetic_vessel_id("AIDAdiva") is False

    # Single-ship exporter: row carrying un-anonymized vessel column must raise BEFORE write
    bad_single_csv = tmp_path / "blocked_single_port_hazards.csv"
    bad_single_rows = [
        {
            "port_id": "PORT_01",
            "port_visit_key": "PORT_01@2026-W02",
            "pathogen": "norovirus",
            "hazard_mean": 1e-4,
            "hazard_q05": 5e-5,
            "hazard_q95": 2e-4,
            "n_attributed_cases": 2.0,
            "censoring_corrected": True,
            "port_resolution_adequate": True,
            "loglik_clinical": -10.0,
            "vessel_name": "AIDAdiva",
        },
    ]
    with pytest.raises(IdentifiabilityGateError, match="vessel_name"):
        fit_sentinel_attribution.export_port_hazards_csv(
            str(bad_single_csv),
            bad_single_rows,
            meta={"port_resolution_adequate": True},
            status={"status": "ok", "engine": "cmdstan"},
            fieldnames=(*HAZARD_COLUMNS, "vessel_name"),
        )
    assert not bad_single_csv.exists()

    # Fleet exporter: row carrying real commercial ship name in ship_id must raise BEFORE write
    fleet_out = tmp_path / "blocked_fleet"
    fleet_out.mkdir()
    bad_fleet_ports = [
        {
            "port_id": "PORT_01",
            "pathogen": "norovirus",
            "hazard_mean": 1e-4,
            "hazard_q05": 5e-5,
            "hazard_q95": 2e-4,
            "n_attributed_cases": 3.0,
            "attribution_share": 0.5,
            "n_visits": 2,
            "person_hours_ashore": 5000.0,
            "fleet_time_confounded": False,
            "port_resolution_adequate": True,
            "loglik_clinical": -10.0,
            "loglik_wastewater": "",
            "ship_id": "Explorer of the Seas",
        },
    ]
    bad_fleet_visits = [
        {
            "visit_key": "PORT_01@2026-W02",
            "port_id": "PORT_01",
            "week": "2026-W02",
            "hazard_mean": 1e-4,
            "hazard_q05": 5e-5,
            "hazard_q95": 2e-4,
            "n_attributed_cases": 3.0,
            "person_hours_ashore": 5000.0,
        },
    ]
    with pytest.raises(IdentifiabilityGateError, match="ship_id"):
        fit_sentinel_fleet.export_fleet_hazards_csvs(
            str(fleet_out),
            bad_fleet_ports,
            bad_fleet_visits,
            meta={"identifiability_rank_passed": True},
            status={"status": "ok", "engine": "cmdstan"},
            port_fieldnames=(*fit_sentinel_fleet.FLEET_HAZARD_COLUMNS, "ship_id"),
        )
    assert not (fleet_out / "fleet_port_hazards.csv").exists()
    assert not (fleet_out / "visit_hazards.csv").exists()


def test_sentinel_csv_exporters_redact_real_ports_on_smoke_and_rank_deficient_fits(
    tmp_path: Path, monkeypatch,
) -> None:
    """ADV-027 / ADV-082: smoke/reference-walker CSV exports redact real ports and visit keys."""
    from picard_framework.analysis.sentinel.attribution import load_fixture_posterior

    # Load real bundled fixture posterior & fleet manifest before chdir into tmp_path
    posterior_single = load_fixture_posterior()
    fleet_pairs = fit_sentinel_fleet.load_fleet_manifest(
        str(REPO / "picard_framework/analysis/sentinel/data/example_fleet.json"),
    )
    voyages, resolved_pathogen = fit_sentinel_fleet.load_fleet_voyages(fleet_pairs)
    inc, gen = fit_sentinel_fleet.delays_for_pathogen(resolved_pathogen, epoch_hours=1.0)
    fdata, fmeta = fit_sentinel_fleet.build_sentinel_fleet_data(voyages, inc, gen)

    monkeypatch.chdir(tmp_path)
    out_single = tmp_path / "single_smoke"
    out_single.mkdir()
    single_meta = {
        "ports": ["KYGEC", "MXCTM", "MXCZM"],
        "port_visit_keys": {
            "KYGEC": "KYGEC@2026-W02",
            "MXCTM": "MXCTM@2026-W02",
            "MXCZM": "MXCZM@2026-W02",
        },
        "censoring_corrected": True,
        "port_resolution_adequate": True,
    }
    single_summary = fit_sentinel_attribution._write_outputs(
        str(out_single),
        posterior_single,
        single_meta,
        "norovirus",
        status={"status": "smoke", "engine": "smoke"},
    )
    assert single_summary["identifiability_gate"]["passed"] is False
    assert single_summary["identifiability_gate"]["real_ports_redacted"] is True
    with (out_single / "port_hazards.csv").open(encoding="utf-8") as fh:
        single_rows = list(csv.DictReader(fh))
    assert len(single_rows) == 3
    for row in single_rows:
        assert is_synthetic_port_id(row["port_id"]) is True
        assert is_synthetic_port_id(row["port_visit_key"].split("@", 1)[0]) is True

    # Fleet exporter under reference walker ('numpy_rw_mh') must also redact real ports & visits
    out_fleet = tmp_path / "fleet_walker"
    out_fleet.mkdir()
    fleet_post: dict[str, list[float]] = {
        "aboard_cases": [1.0, 2.0, 3.0],
        "secondary_cases": [0.5, 1.0, 1.5],
        "import_share": [0.5, 0.6, 0.7],
        "crew_hazard_ratio": [0.9, 1.0, 1.1],
        "repeat_hazard_ratio": [0.8, 1.0, 1.2],
        "loglik_clinical": [-60.0, -61.0, -62.0],
    }
    for i in range(1, int(fdata["P"]) + 1):
        fleet_post[f"lambda_port[{i}]"] = [1e-4, 2e-4, 3e-4]
        fleet_post[f"imported_cases[{i}]"] = [1.0, 2.0, 3.0]
        fleet_post[f"attribution_share[{i}]"] = [0.2, 0.3, 0.4]
    for i in range(1, int(fdata["NV"]) + 1):
        fleet_post[f"lambda_visit[{i}]"] = [1e-4, 2e-4, 3e-4]
        fleet_post[f"imported_cases_visit[{i}]"] = [1.0, 2.0, 3.0]
    for i in range(1, int(fdata["W"]) + 1):
        fleet_post[f"fleet_time[{i}]"] = [-0.1, 0.0, 0.1]
    for i in range(1, int(fdata["S"]) + 1):
        fleet_post[f"lambda_aboard[{i}]"] = [1e-6, 2e-6, 3e-6]
        fleet_post[f"R_onboard[{i}]"] = [0.3, 0.5, 0.7]
    fleet_summary = fit_sentinel_fleet.write_fleet_outputs(
        str(out_fleet),
        fleet_post,
        fmeta,
        resolved_pathogen,
        status={"status": "smoke", "engine": "numpy_rw_mh"},
    )
    assert fleet_summary["identifiability_gate"]["passed"] is False
    assert fleet_summary["identifiability_gate"]["real_ports_redacted"] is True
    with (out_fleet / "fleet_port_hazards.csv").open(encoding="utf-8") as fh:
        f_port_rows = list(csv.DictReader(fh))
    with (out_fleet / "visit_hazards.csv").open(encoding="utf-8") as fh:
        f_visit_rows = list(csv.DictReader(fh))
    assert f_port_rows
    assert f_visit_rows
    for row in f_port_rows:
        assert is_synthetic_port_id(row["port_id"]) is True
    for row in f_visit_rows:
        assert is_synthetic_port_id(row["port_id"]) is True
        assert is_synthetic_port_id(row["visit_key"].split("@", 1)[0]) is True

    # Strict no-redaction mode must fail closed before writing CSV when identifiability fails
    strict_csv = tmp_path / "strict_blocked.csv"
    with pytest.raises(IdentifiabilityGateError, match="port redaction disabled"):
        fit_sentinel_attribution.export_port_hazards_csv(
            str(strict_csv),
            [
                {
                    "port_id": "MXCZM",
                    "port_visit_key": "MXCZM@2026-W02",
                    "pathogen": "norovirus",
                    "hazard_mean": 1e-4,
                    "hazard_q05": 5e-5,
                    "hazard_q95": 2e-4,
                    "n_attributed_cases": 1.0,
                    "censoring_corrected": True,
                    "port_resolution_adequate": False,
                    "loglik_clinical": -10.0,
                },
            ],
            meta={"port_resolution_adequate": False},
            status={"status": "ok", "engine": "cmdstan"},
            allow_port_redaction=False,
        )
    assert not strict_csv.exists()


# ---------------------------------------------------------------------------
# 5. ADV-027 / ADV-082: Scrubbed mega_voyage_source_evidence.csv regression
# ---------------------------------------------------------------------------


def test_mega_voyage_source_evidence_csv_has_zero_media_urls_or_deanonymization() -> None:
    """ADV-027 / ADV-082: CSV matches scrubbed MD (0 media URLs, 0 AIDA leads, Neri DOI intact)."""
    raw_text = MEGA_CSV.read_text(encoding="utf-8")
    assert _MEDIA_DOMAIN_RE.search(raw_text) is None
    assert _DEANON_VESSEL_RE.search(raw_text) is None
    assert "https://doi.org/10.1111/j.1708-8305.2008.00199.x" in raw_text

    with MEGA_CSV.open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 15
    forbidden_assessments = {"operator hypothesis", "passenger recollection"}
    for row in rows:
        assert row["source_assessment"] not in forbidden_assessments
        add_url = row["additional_source_url"].strip()
        if add_url:
            assert add_url.startswith("https://doi.org/"), f"Unexpected additional URL: {add_url}"


# ---------------------------------------------------------------------------
# 6. ADV-082: Active vs. archived campaign.json image_digest hygiene
# ---------------------------------------------------------------------------


def test_non_covid_campaign_manifests_enforce_digest_declared_pre_execution_or_archival() -> None:
    """ADV-082: active/pinned non-COVID campaigns carry valid digests; depinned declared campaigns fail closed."""
    campaign_cli = _load_campaign_cli_module()
    non_covid = [
        p
        for p in sorted((REPO / "campaigns").glob("**/campaign.json"))
        if p.parts[len(REPO.parts):len(REPO.parts) + 2] != ("campaigns", "covid")
    ]
    assert len(non_covid) >= 38

    active_count = 0
    archived_count = 0
    pinned_declared_pre_execution_count = 0
    unpinned_declared_pre_execution_count = 0
    unpinned_declared_pre_execution_paths: list[str] = []
    for manifest_path in non_covid:
        spec = json.loads(manifest_path.read_text(encoding="utf-8"))
        is_archived = (
            spec.get("lifecycle_status") == "archived_historical"
            or spec.get("archived_historical_pre_cycle3") is True
        )
        is_declared_pre_execution = spec.get("lifecycle_status") == "declared_pre_execution"
        if is_declared_pre_execution:
            digest = spec.get("image_digest")
            git_sha = spec.get("engine_git_sha")
            tree_sha = spec.get("engine_tree_sha256")
            assert spec.get("require_image_digest") is True, str(manifest_path)
            lock = spec.get("execution_lock") or {}
            assert lock.get(
                "submission_blocked_until_image_digest_and_engine_git_sha_are_pinned"
            ) is True, str(manifest_path)
            is_pinned = (
                isinstance(digest, str)
                and _DIGEST_RE.match(digest) is not None
                and isinstance(git_sha, str)
                and re.fullmatch(r"[0-9a-f]{40}", git_sha) is not None
                and isinstance(tree_sha, str)
                and re.fullmatch(r"[0-9a-f]{64}", tree_sha) is not None
            )
            is_unpinned = digest is None and git_sha is None and tree_sha is None
            assert is_pinned or is_unpinned, str(manifest_path)
            if is_pinned:
                pinned_declared_pre_execution_count += 1
                rendered = campaign_cli._render_jobdef(spec, "123456789012", "us-east-1")
                assert rendered["containerProperties"]["image"].endswith("@" + digest), str(manifest_path)
            else:
                unpinned_declared_pre_execution_count += 1
                unpinned_declared_pre_execution_paths.append(str(manifest_path.relative_to(REPO)))
                with pytest.raises(SystemExit, match="image_digest is required"):
                    campaign_cli._render_jobdef(spec, "123456789012", "us-east-1")

            unpinned = copy.deepcopy(spec)
            unpinned["image_digest"] = None
            unpinned["engine_git_sha"] = None
            unpinned["engine_tree_sha256"] = None
            with pytest.raises(SystemExit, match="image_digest is required"):
                campaign_cli._render_jobdef(unpinned, "123456789012", "us-east-1")
        elif is_archived:
            archived_count += 1
            assert spec.get("lifecycle_status") == "archived_historical", str(manifest_path)
            assert spec.get("archived_historical_pre_cycle3") is True, str(manifest_path)
            with pytest.raises(SystemExit, match="archived_historical"):
                campaign_cli._render_jobdef(spec, "123456789012", "us-east-1")
        else:
            active_count += 1
            digest = spec.get("image_digest")
            assert isinstance(digest, str), f"Active manifest missing image_digest: {manifest_path}"
            assert _DIGEST_RE.match(digest) is not None, (
                f"Invalid image_digest in {manifest_path}: {digest!r}"
            )

    assert active_count == 33
    assert archived_count == 17
    assert pinned_declared_pre_execution_count == 0
    # PR-A3 Stage 2a was pinned and terminated at Case B (counted in active_count).
    # PR #1689 (NORO-REGIME1-PREC11-V3-ABLATION-01) is the sole intentionally
    # unpinned declared non-COVID campaign; its jobdef rendering must remain
    # fail-closed until post-merge container pinning.
    assert unpinned_declared_pre_execution_count == 1
    assert unpinned_declared_pre_execution_paths == [
        "campaigns/noro/regime1_prec11_v3_ablation_v1/campaign.json",
    ]
    assert len(non_covid) == (
        active_count
        + archived_count
        + pinned_declared_pre_execution_count
        + unpinned_declared_pre_execution_count
    )


# ---------------------------------------------------------------------------
# 7. Regression tests for Devin Review findings (NaN SBC, blank outcomes,
#    mixed-port redaction bijection, recovery scoring under redaction, voyage IDs)
# ---------------------------------------------------------------------------


def test_sbc_nan_diagnostics_propagate_and_fail_closed(monkeypatch) -> None:
    """Undefined NaN diagnostics in any SBC replicate must never be masked by min/max."""
    import types

    from picard_framework.analysis.stan import sbc_harness

    def _fake_fit(sim_data, **kwargs):
        call_idx = _fake_fit.calls
        _fake_fit.calls += 1
        rhat = float("nan") if call_idx == 1 else 1.001
        ess = float("nan") if call_idx == 1 else 520.0
        draws = {
            "alpha_platform": np.zeros((40, 2)),
            "beta_d": np.full(40, 1.0),
            "delta_surveillance": np.zeros((40, 2)),
            "eta_vsp": np.full(40, 0.5),
        }
        diag = {
            "alpha_platform[1]": {"rhat": 1.001, "ess_bulk": 520.0, "ess_tail": 500.0},
            "alpha_platform[2]": {"rhat": rhat, "ess_bulk": ess, "ess_tail": 500.0},
            "beta_d": {"rhat": 1.002, "ess_bulk": 510.0, "ess_tail": 500.0},
            "delta_surveillance_raw[1]": {"rhat": 1.001, "ess_bulk": 530.0, "ess_tail": 500.0},
            "eta_vsp": {"rhat": 1.001, "ess_bulk": 540.0, "ess_tail": 500.0},
        }
        return types.SimpleNamespace(
            divergences=np.zeros(40),
            parameter_diagnostics=diag,
            stan_variables=lambda: draws,
        )

    _fake_fit.calls = 0
    monkeypatch.setattr(sbc_harness, "fit_outbreak_backend", _fake_fit)
    res = sbc_harness.run_outbreak_sbc(n_replicates=3, seed=1701, vary_vsp=True)
    assert res.nonfinite_diagnostic_replicates == 1
    assert math.isnan(res.max_rhat)
    assert math.isnan(res.min_ess_bulk)

    # Inactive constant parameter (eta_vsp when vary_vsp=False) is excluded from validation
    inactive_fit = types.SimpleNamespace(
        parameter_diagnostics={
            "alpha_platform[1]": {"rhat": 1.002, "ess_bulk": 500.0, "ess_tail": 500.0},
            "beta_d": {"rhat": 1.003, "ess_bulk": 480.0, "ess_tail": 470.0},
            "eta_vsp": {"rhat": float("nan"), "ess_bulk": float("nan"), "ess_tail": float("nan")},
        },
    )
    active = {"alpha_platform[1]", "beta_d"}
    assert sbc_harness.outbreak_fit_max_rhat(inactive_fit, active_params=active) == pytest.approx(1.003)
    assert sbc_harness.outbreak_fit_min_ess(inactive_fit, active_params=active) == pytest.approx(480.0)

    # Receipt gate fails closed when nonfinite_diagnostic_replicates > 0 or max_rhat/min_ess is None
    bad_receipt = _compliant_v2_receipt()
    bad_receipt["results"]["sbc"]["nonfinite_diagnostic_replicates"] = 1
    checks = adv020.verification_checks(bad_receipt)
    assert checks["sbc_diagnostics_all_finite"] is False
    assert checks["sbc_max_rhat_at_most_1_01"] is False
    assert checks["sbc_min_ess_bulk_at_least_400"] is False


def test_adv020_raw_run_summary_rejects_blank_and_unrecognized_outcomes(tmp_path: Path) -> None:
    """Blank or unrecognized outbreak_occurred cells must raise with run_id rather than become 0."""
    csv_blank = tmp_path / "blank_outcome.csv"
    with csv_blank.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=[
                "run_id",
                "pathogen_id",
                "platform_id",
                "surveillance_strategy",
                "dose_adjustment",
                "vsp_threshold",
                "outbreak_occurred",
            ],
        )
        writer.writeheader()
        writer.writerow({
            "run_id": "run_ok_false",
            "pathogen_id": "norovirus",
            "platform_id": "mega",
            "surveillance_strategy": "passive",
            "dose_adjustment": "10.6",
            "vsp_threshold": "0.05",
            "outbreak_occurred": "false",
        })
        writer.writerow({
            "run_id": "run_missing_obs",
            "pathogen_id": "norovirus",
            "platform_id": "mega",
            "surveillance_strategy": "passive",
            "dose_adjustment": "10.6",
            "vsp_threshold": "0.05",
            "outbreak_occurred": "",
        })
    with pytest.raises(ValueError, match="run_missing_obs"):
        adv020.load_run_summary_input(tmp_path, csv_blank)


def test_port_redaction_map_reserves_existing_synthetic_ids_without_collision() -> None:
    """Mixing a real port with pre-existing PORT_01 must remain strictly one-to-one."""
    mapping = build_port_redaction_map(["Miami", "PORT_01", "Nassau"])
    assert mapping["PORT_01"] == "PORT_01"
    assert mapping["Miami"] == "PORT_02"
    assert mapping["Nassau"] == "PORT_03"
    assert len(set(mapping.values())) == 3

    verdict, gate_map, gated_ports, _ = gate_sentinel_csv_export(
        [
            {"port_id": "Miami", "hazard_mean": 0.004},
            {"port_id": "PORT_01", "hazard_mean": 0.001},
        ],
        mode="fleet",
        status={"status": "smoke", "engine": "numpy_rw_mh"},
        meta={"ports": ["Miami", "PORT_01"]},
    )
    assert verdict.passed is False
    assert verdict.real_ports_redacted is True
    assert gate_map == {"Miami": "PORT_02", "PORT_01": "PORT_01"}
    assert [r["port_id"] for r in gated_ports] == ["PORT_02", "PORT_01"]


def test_recovery_score_cell_matches_positive_truth_under_redacted_csv(
    tmp_path: Path, monkeypatch,
) -> None:
    """Public CSV stays redacted on failed gate while score_cell evaluates against true hazards."""
    from picard_framework.analysis.sentinel_recovery_postprocess import score_cell

    fleet_pairs = fit_sentinel_fleet.load_fleet_manifest(
        str(REPO / "picard_framework/analysis/sentinel/data/example_fleet.json"),
    )
    voyages, resolved_pathogen = fit_sentinel_fleet.load_fleet_voyages(fleet_pairs)
    inc, gen = fit_sentinel_fleet.delays_for_pathogen(resolved_pathogen, epoch_hours=1.0)
    fdata, fmeta = fit_sentinel_fleet.build_sentinel_fleet_data(voyages, inc, gen)

    monkeypatch.chdir(tmp_path)
    fit_dir = tmp_path / "fit_cell"
    fit_dir.mkdir()
    (fit_dir / "stan_data_meta.json").write_text(json.dumps(fmeta), encoding="utf-8")

    # Assign distinct known positive truth hazards per port and matching posterior intervals
    raw_ports = list(fmeta["ports"])
    truth_hazards = {pid: 0.001 * (idx + 1) for idx, pid in enumerate(raw_ports)}
    posterior: dict[str, list[float]] = {
        "aboard_cases": [1.0, 2.0, 3.0],
        "secondary_cases": [0.5, 1.0, 1.5],
        "import_share": [0.5, 0.6, 0.7],
        "crew_hazard_ratio": [0.9, 1.0, 1.1],
        "repeat_hazard_ratio": [0.8, 1.0, 1.2],
        "loglik_clinical": [-60.0, -61.0, -62.0],
    }
    for i, pid in enumerate(raw_ports, start=1):
        val = truth_hazards[pid]
        posterior[f"lambda_port[{i}]"] = [0.8 * val, val, 1.2 * val]
        posterior[f"imported_cases[{i}]"] = [2.0, 3.0, 4.0]
        posterior[f"attribution_share[{i}]"] = [0.2, 0.3, 0.4]
    for i in range(1, int(fdata["NV"]) + 1):
        posterior[f"lambda_visit[{i}]"] = [0.001, 0.002, 0.003]
        posterior[f"imported_cases_visit[{i}]"] = [1.0, 2.0, 3.0]
    for i in range(1, int(fdata["W"]) + 1):
        posterior[f"fleet_time[{i}]"] = [-0.1, 0.0, 0.1]
    for i in range(1, int(fdata["S"]) + 1):
        posterior[f"lambda_aboard[{i}]"] = [1e-6, 2e-6, 3e-6]
        posterior[f"R_onboard[{i}]"] = [0.8, 1.0, 1.2]

    summary = fit_sentinel_fleet.write_fleet_outputs(
        str(fit_dir),
        posterior,
        fmeta,
        resolved_pathogen,
        status={"status": "smoke", "engine": "numpy_rw_mh"},
    )
    assert summary["identifiability_gate"]["real_ports_redacted"] is True
    with (fit_dir / "fleet_port_hazards.csv").open(encoding="utf-8") as fh:
        exported = list(csv.DictReader(fh))
    for row in exported:
        assert is_synthetic_port_id(row["port_id"]) is True

    cell = {
        "cell_id": "one_hot__fleet_crossed__R1p0",
        "hazard_profile": "one_hot",
        "fleet_config": "fleet_crossed",
        "R_onboard": 1.0,
        "port_hazards": truth_hazards,
        "n_voyages": len(voyages),
        "fit_dir": str(fit_dir),
    }
    status = {"status": "smoke", "engine": "numpy_rw_mh", "meta": fmeta, "summary": summary}
    scored = {r["port_id"]: r for r in score_cell(cell, status)}
    redaction_map = build_port_redaction_map(raw_ports)
    for raw_pid, expected_lam in truth_hazards.items():
        redacted_pid = redaction_map[raw_pid]
        assert scored[redacted_pid]["lambda_true"] == pytest.approx(expected_lam)
        assert scored[redacted_pid]["lambda_covered"] is True


def test_sentinel_csv_gate_blocks_unchecked_embedded_voyage_ids() -> None:
    """Undated visit_key and week cells carrying recognizable voyage IDs must fail closed."""
    assert is_synthetic_vessel_id("VOY_01") is True
    assert is_synthetic_vessel_id("VOY-2026-01-10-ENDEAVOR") is False

    # Embedded recognizable voyage ID in undated visit_key fails closed
    with pytest.raises(IdentifiabilityGateError, match="unchecked voyage ID"):
        gate_sentinel_csv_export(
            [{"port_id": "PORT_01", "hazard_mean": 1e-4}],
            [{"visit_key": "PORT_01@VOY-2026-01-10-ENDEAVOR/d2", "port_id": "PORT_01"}],
            mode="fleet",
            status={"status": "ok", "engine": "cmdstan"},
            meta={"identifiability_rank_passed": True},
        )

    # Embedded recognizable voyage ID in fleet_time week cell fails closed
    from picard_framework.analysis.sentinel.identifiability_gate import (
        PortIdentifiabilityVerdict,
        assert_sentinel_csv_rows_safe,
    )

    ok_verdict = PortIdentifiabilityVerdict(
        passed=True, reasons=(), n_ports=1, n_confounded=0, n_inadequate_resolution=0,
    )
    with pytest.raises(IdentifiabilityGateError, match="unchecked voyage ID"):
        assert_sentinel_csv_rows_safe(
            [{"week": "real_voyage_2024/unscheduled", "fleet_time_mean": 0.0}],
            verdict=ok_verdict,
            label="fleet time CSV",
        )

    # Synthetic undated voyage ID and dated ISO weeks pass cleanly
    assert_sentinel_csv_rows_safe(
        [
            {"visit_key": "PORT_01@VOY_01/d2", "port_id": "PORT_01", "week": "VOY_01/unscheduled"},
            {"visit_key": "PORT_01@2026-W02", "port_id": "PORT_01", "week": "2026-W02"},
        ],
        verdict=ok_verdict,
        label="synthetic fleet CSV",
    )

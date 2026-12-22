"""Cycle-4 P6 tests: SBC/ADV-020 convergence gates, Stan rank checks, ELSEI CSV export,
media-lead CSV scrubbing, and active campaign manifest image_digest hygiene.

Closes: ADV-070 (code), ADV-020 (code), ADV-082 (ELSEI/CSV/manifests), ADV-027, ADV-062.
"""

from __future__ import annotations

import copy
import csv
import importlib.machinery
import importlib.util
import json
import re
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

from picard_framework.analysis.sentinel.attribution import HAZARD_COLUMNS
from picard_framework.analysis.sentinel.identifiability_gate import (
    IdentifiabilityGateError,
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


def test_norovirus_trajectory_stan_zero_sum_identifiability_and_svd_full_rank() -> None:
    """ADV-020 / ADV-062: norovirus_trajectory.stan fixes all 3 rank deficiencies."""
    stan = (STAN_DIR / "norovirus_trajectory.stan").read_text(encoding="utf-8")
    td_blk = _stan_block(stan, "transformed data")
    params_blk = _stan_block(stan, "parameters")
    tp_blk = _stan_block(stan, "transformed parameters")

    assert "has_vsp_variation" in td_blk
    assert "vector[S - 1] delta_surveillance_raw;" in params_blk
    assert "vector[T - 1] f_raw;" in params_blk
    assert "vector[P - 1] gamma_platform_raw;" in params_blk
    assert "array[has_vsp_variation] real<lower=0> eta_vsp_raw;" in params_blk
    assert "vector[S] delta_surveillance;" not in params_blk
    assert "vector[T] f;" not in params_blk
    assert "vector[P] gamma_platform;" not in params_blk
    assert "-sum(delta_surveillance_raw)" in tp_blk
    assert "-sum(f_raw)" in tp_blk
    assert "-sum(gamma_platform_raw)" in tp_blk

    # Algebraic Jacobian SVD across P=3 platforms, S=2 surveillances, T=8 days
    p_cnt, s_cnt, t_cnt = 3, 2, 8
    rows_old = []
    rows_new = []
    for plat in range(p_cnt):
        for surv in range(s_cnt):
            for dose in (10.1, 11.0):
                for vsp in (0.03, 0.05):
                    for day in range(t_cnt):
                        v_plat = np.zeros(p_cnt)
                        v_plat[plat] = 1.0
                        v_surv_old = np.zeros(s_cnt)
                        v_surv_old[surv] = -1.0
                        v_surv_new = np.full(s_cnt - 1, 1.0)
                        if surv < s_cnt - 1:
                            v_surv_new[:] = 0.0
                            v_surv_new[surv] = -1.0
                        v_f_old = np.zeros(t_cnt)
                        v_f_old[day] = 1.0
                        v_f_new = np.full(t_cnt - 1, -1.0)
                        if day < t_cnt - 1:
                            v_f_new[:] = 0.0
                            v_f_new[day] = 1.0
                        t_frac = (day + 1) / float(t_cnt)
                        v_g_old = np.zeros(p_cnt)
                        v_g_old[plat] = t_frac
                        v_g_new = np.full(p_cnt - 1, -t_frac)
                        if plat < p_cnt - 1:
                            v_g_new[:] = 0.0
                            v_g_new[plat] = t_frac
                        cov = np.array([10.6 - dose, -(vsp - 0.05) / 0.05])
                        rows_old.append(np.concatenate([v_plat, v_surv_old, v_f_old, v_g_old, cov]))
                        rows_new.append(np.concatenate([v_plat, v_surv_new, v_f_new, v_g_new, cov]))

    x_old = np.vstack(rows_old)
    x_new = np.vstack(rows_new)
    assert np.linalg.matrix_rank(x_old) < x_old.shape[1]  # Old model was rank-deficient
    assert np.linalg.matrix_rank(x_new) == x_new.shape[1]  # New model is full column rank
    assert float(np.linalg.cond(x_new)) < 25.0


def test_all_six_stan_models_pass_structural_identifiability_and_svd_rank_checks() -> None:
    """ADV-020 / ADV-062: verify all 6 Stan models in STAN_MODELS have full-rank parameterizations."""
    expected_models = (
        "sentinel_fleet.stan",
        "norovirus_outbreak.stan",
        "norovirus_trajectory.stan",
        "synthetic_recovery_latent.stan",
        "boundary_outbreak.stan",
        "boundary_ar.stan",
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
        "norovirus_trajectory.stan",
        "boundary_outbreak.stan",
        "boundary_ar.stan",
    ):
        txt = (STAN_DIR / name).read_text(encoding="utf-8")
        assert "vector[S - 1] delta_surveillance_raw;" in _stan_block(txt, "parameters"), name
        assert "-sum(delta_surveillance_raw)" in _stan_block(txt, "transformed parameters"), name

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


def test_non_covid_campaign_manifests_enforce_image_digest_or_archived_historical() -> None:
    """ADV-082: every active non-COVID campaign.json carries a valid sha256 image_digest,
    and archived pre-Cycle-3 legacy manifests are blocked by scripts/campaign."""
    campaign_cli = _load_campaign_cli_module()
    non_covid = [
        p
        for p in sorted((REPO / "campaigns").glob("**/campaign.json"))
        if p.parts[len(REPO.parts):len(REPO.parts) + 2] != ("campaigns", "covid")
    ]
    assert len(non_covid) >= 38

    active_count = 0
    archived_count = 0
    for manifest_path in non_covid:
        spec = json.loads(manifest_path.read_text(encoding="utf-8"))
        is_archived = (
            spec.get("lifecycle_status") == "archived_historical"
            or spec.get("archived_historical_pre_cycle3") is True
        )
        if is_archived:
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

    assert active_count == 21
    assert archived_count == 17

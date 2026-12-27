"""Shipped-default tests for Beta-Binomial serial swab ICC, ISR inflation fix, scale folding, and GT.

Closes ADV-079, ADV-032, ADV-030, ADV-003, and ADV-005.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest
import yaml

from crusher_labs.modalities.syndromic import SyndromicParams, SyndromicSurveillance
from engines.natural_history import (
    conditional_symptomatic_probabilities,
    draw_symptom_severity,
)
from engines.sim_clock import SimClock
from picard_framework.covid_theta_fit import (
    PATHOGEN_ID,
    compute_intrinsic_gt_and_growth_rate,
    day7_viable_cutoff_overrides,
    exponential_dose_response_overrides,
    load_covid_profile,
    onset_peaked_viable_gt_overrides,
    theta_profile_overrides,
    with_ancestral_incubation,
    zhou_mask_rna_overrides,
)

REPO = Path(__file__).resolve().parent.parent


def _anova_icc_1_1(matrix: np.ndarray) -> float:
    """One-way random-effects ICC(1,1) for shape (n_subjects, k_measures)."""
    n_subj, k_meas = matrix.shape
    subject_means = matrix.mean(axis=1)
    grand_mean = matrix.mean()
    ms_between = k_meas * np.sum((subject_means - grand_mean) ** 2) / (n_subj - 1)
    ms_within = np.sum((matrix - subject_means[:, None]) ** 2) / (n_subj * (k_meas - 1))
    return float((ms_between - ms_within) / (ms_between + (k_meas - 1) * ms_within))


def test_shipped_syndromic_beta_binomial_serial_swab_icc_in_target_band() -> None:
    """ADV-032 / ADV-053: host-persistent Beta-Binomial swabs yield ICC in [0.75, 0.90]."""
    shipped_cfg = yaml.safe_load(
        (REPO / "crusher_labs/config.yaml").read_text(encoding="utf-8"),
    )
    assert isinstance(shipped_cfg, dict)
    sc2 = load_covid_profile(repo_root=str(REPO))

    params = SyndromicParams()
    assert 0.75 <= params.serial_swab_icc <= 0.90
    clock = SimClock(epoch_duration_hours=1.0, mode="hours")
    surveillance = SyndromicSurveillance(params=params)
    surveillance.clock = clock
    surveillance._init_observation_profiles({PATHOGEN_ID: sc2}, order_trigger="presenting_sign")

    surveillance._molecular_rng = np.random.default_rng(20200205)
    model = surveillance._molecular_model(sc2)
    n_hosts = 4000
    k_swabs = 3
    epoch = 8 * 24  # Day 8 post-infection -> Kucirka peak sensitivity = 0.80
    draws = np.zeros((n_hosts, k_swabs), dtype=float)
    for host_id in range(n_hosts):
        inf = {"status": "INFECTED", "time_infected": epoch, "acquisition_epoch": 0, "symptom_onset_epoch": 5 * 24}
        host_key = (PATHOGEN_ID, host_id)
        for rep in range(k_swabs):
            draws[host_id, rep] = float(
                surveillance._assay_positive(
                    model,
                    inf,
                    epoch=epoch,
                    acquisition_epoch=0,
                    host_key=host_key,
                ),
            )

    # Marginal sensitivity preserved at Kucirka day-8 = 0.80
    for col in range(k_swabs):
        assert float(draws[:, col].mean()) == pytest.approx(0.80, abs=0.025)

    icc = _anova_icc_1_1(draws)
    pair_corr = float(np.corrcoef(draws[:, 0], draws[:, 1])[0, 1])
    assert 0.75 <= icc <= 0.90, f"Empirical serial swab ICC {icc:.4f} outside [0.75, 0.90]"
    assert 0.75 <= pair_corr <= 0.90, f"Pairwise swab corr {pair_corr:.4f} outside [0.75, 0.90]"
    # Serial capture remains above DP-UNION-04 floor 0.67 (and far below iid 0.96)
    ever_pos_k2 = float(np.any(draws[:, :2] > 0.5, axis=1).mean())
    assert 0.67 <= ever_pos_k2 <= 0.88


def test_shipped_sars_cov2_native_conditional_severity_zero_isr_inflation() -> None:
    """ADV-079 / ADV-003: native age-band conditional probabilities yield 0% ISR/ICR inflation."""
    sc2 = load_covid_profile(repo_root=str(REPO))
    sev = sc2["severity_model"]
    wang = sc2["symptomatic_fraction_by_age_band"]
    base_by_band = sev["base_probabilities_by_age_band"]
    cond_by_band = sev["conditional_symptomatic_probabilities_by_age_band"]

    assert set(cond_by_band) == set(base_by_band) == set(wang)

    for band, base_vec in base_by_band.items():
        p_symp = float(wang[band])
        cond = conditional_symptomatic_probabilities(sc2, band)
        assert cond is not None
        assert len(cond) == 4
        assert float(np.sum(cond)) == pytest.approx(1.0, abs=1e-6)
        assert all(float(x) >= 0.0 for x in cond)

        # Unconditional ISR (moderate) and ICR (severe_critical) match base_vec[3], base_vec[4] with 0% inflation
        realized_isr = p_symp * float(cond[2])
        realized_icr = p_symp * float(cond[3])
        assert realized_isr == pytest.approx(float(base_vec[3]), rel=1e-4, abs=1e-6)
        assert realized_icr == pytest.approx(float(base_vec[4]), rel=1e-4, abs=1e-6)

    # Senior non-moderate/severe lies inside [0.82, 0.96]
    senior_cond = conditional_symptomatic_probabilities(sc2, "senior")
    assert senior_cond is not None
    senior_non_mod_sev = 1.0 - float(wang["senior"]) * float(senior_cond[2] + senior_cond[3])
    assert 0.82 <= senior_non_mod_sev <= 0.96

    # Empirical draw_symptom_severity matches exact native conditional probabilities on senior
    rng = np.random.default_rng(12345)
    n_draws = 10000
    counts = {"subclinical": 0, "mild": 0, "moderate": 0, "severe_critical": 0}
    for _ in range(n_draws):
        counts[draw_symptom_severity(sc2, rng, age_band="senior")] += 1
    assert counts["moderate"] / n_draws == pytest.approx(float(senior_cond[2]), abs=0.015)
    assert counts["severe_critical"] / n_draws == pytest.approx(float(senior_cond[3]), abs=0.015)


def test_theta_profile_overrides_eliminates_scale_folding_and_preserves_physical_units() -> None:
    """ADV-030: preserves peak_positive_log10_copies_per_day (7.0755) with exact hazard E_peak * E[s] == theta."""
    sc2 = load_covid_profile(repo_root=str(REPO))
    shipped_peak_log10 = float(sc2["emission_shape"]["peak_positive_log10_copies_per_day"])
    e_peak = math.pow(10.0, shipped_peak_log10)
    theta = 1e7

    bp = theta_profile_overrides(sc2, theta)
    assert bp["emission_shape"]["peak_positive_log10_copies_per_day"] == pytest.approx(shipped_peak_log10)
    dr = bp["dose_response"]
    e_s_bp = float(dr["susceptibility_scale"]) * float(dr["alpha"]) / (float(dr["alpha"]) + float(dr["beta"]))
    assert e_peak * e_s_bp == pytest.approx(theta, rel=1e-9)
    expected_n50_log10 = math.log10(e_peak * math.log(2.0) / theta)
    assert bp["incubation"]["dose_reference_log10"] == pytest.approx(expected_n50_log10, abs=1e-9)

    exp = exponential_dose_response_overrides(
        sc2, theta, physical_units=True, match_mode="initial_slope",
    )
    assert exp["emission_shape"]["peak_positive_log10_copies_per_day"] == pytest.approx(shipped_peak_log10)
    assert e_peak * float(exp["dose_response"]["k"]) == pytest.approx(theta, rel=1e-9)
    assert float(exp["dose_response"]["susceptibility_scale"]) == pytest.approx(theta / e_peak, rel=1e-9)

    exp_default = exponential_dose_response_overrides(sc2, theta, physical_units=True)
    assert exp_default["dose_response"]["match_mode"] == "n50"
    assert exp_default["emission_shape"]["peak_positive_log10_copies_per_day"] == pytest.approx(shipped_peak_log10)


def test_intrinsic_gt_reconciliation_and_day7_sensitivity_arms() -> None:
    """ADV-029 / ADV-005: promoted primary-culture viable profile with Lauer 2020 ancestral incubation lands GT in [4.5, 6.0] d."""
    sc2 = load_covid_profile(repo_root=str(REPO))
    ancestral = with_ancestral_incubation(sc2)
    shipped_gt = compute_intrinsic_gt_and_growth_rate(ancestral, r0=2.5)
    assert 4.5 <= shipped_gt["intrinsic_gt_mean_days"] <= 6.0
    assert 0.15 <= shipped_gt["lotka_euler_r_per_day"] <= 0.25

    zhou_ov = zhou_mask_rna_overrides(sc2, theta=1e5)
    zhou_profile = {**ancestral, "emission_shape": zhou_ov["emission_shape"]}
    zhou_gt = compute_intrinsic_gt_and_growth_rate(zhou_profile, r0=2.5)
    assert zhou_gt["intrinsic_gt_mean_days"] > 8.5

    day7_ov = day7_viable_cutoff_overrides(sc2, theta=1e5)
    day7_profile = {**ancestral, "emission_shape": day7_ov["emission_shape"]}
    day7_gt = compute_intrinsic_gt_and_growth_rate(day7_profile, r0=2.5)
    assert day7_gt["intrinsic_gt_mean_days"] < zhou_gt["intrinsic_gt_mean_days"]

    onset_ov = onset_peaked_viable_gt_overrides(sc2, theta=1e5)
    onset_profile = {**ancestral, "emission_shape": onset_ov["emission_shape"]}
    onset_gt = compute_intrinsic_gt_and_growth_rate(onset_profile, r0=2.5)
    assert 4.5 <= onset_gt["intrinsic_gt_mean_days"] <= 6.0
    assert 0.15 <= onset_gt["lotka_euler_r_per_day"] <= 0.25


def test_pure_stdlib_betaincinv_matches_scipy_and_avoids_scipy_import() -> None:
    """Core import isolation: syndromic._betaincinv matches scipy to < 1e-9 without importing scipy."""
    import ast

    from scipy.special import betaincinv as scipy_betaincinv

    from crusher_labs.modalities.syndromic import _betaincinv

    syndromic_src = (REPO / "crusher_labs/modalities/syndromic.py").read_text(encoding="utf-8")
    tree = ast.parse(syndromic_src)
    imported_modules = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported_modules.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported_modules.add(node.module.split(".")[0])
    assert "scipy" not in imported_modules

    for s in (0.01, 0.1, 0.25, 0.5, 0.8, 0.95):
        for rho in (0.1, 0.5, 0.825, 0.9):
            conc = (1.0 - rho) / rho
            a = s * conc
            b = (1.0 - s) * conc
            for u in (1e-6, 1e-3, 0.01, 0.1, 0.5, 0.9, 0.99, 1.0 - 1e-3, 1.0 - 1e-6):
                got = _betaincinv(a, b, u)
                ref = float(scipy_betaincinv(a, b, u))
                assert got == pytest.approx(ref, abs=1e-9, rel=1e-9)

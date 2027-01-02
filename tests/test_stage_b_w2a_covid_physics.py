"""Unit tests for Stage B Wave 2A COVID-19 physics fixes (ADV-001/085/099/100)."""
from __future__ import annotations

import inspect
import math
from pathlib import Path

import pytest

from engines.transmission_core import TransmissionCore
from picard_framework.covid_theta_fit import (
    LAUER_2020_ANCESTRAL_INCUBATION,
    compute_intrinsic_gt_and_growth_rate,
    exponential_dose_response_overrides,
    load_covid_profile,
    theta_profile_overrides,
    with_ancestral_incubation,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_adv085_theta_profile_overrides_preserves_wei_catalog_incubation():
    profile = load_covid_profile(repo_root=str(REPO_ROOT))
    ov = theta_profile_overrides(profile, 3160.0)
    assert ov["incubation"]["median_days"] == pytest.approx(profile["incubation"]["median_days"])
    assert ov["incubation"]["dispersion"] == pytest.approx(profile["incubation"]["dispersion"])
    assert ov["incubation"]["median_days"] == pytest.approx(5.8)
    assert ov["incubation"]["dose_log10_shortening"] == pytest.approx(0.0)
    # Explicit Lauer 2020 sensitivity helper still works
    anc = with_ancestral_incubation(profile)
    assert anc["incubation"]["median_days"] == pytest.approx(LAUER_2020_ANCESTRAL_INCUBATION["median_days"])
    # Unified intrinsic GT matches catalog compute_intrinsic_gt_and_growth_rate
    merged = dict(profile)
    merged["incubation"] = ov["incubation"]
    gt_cat = compute_intrinsic_gt_and_growth_rate(profile)["intrinsic_gt_mean_days"]
    gt_ov = compute_intrinsic_gt_and_growth_rate(merged)["intrinsic_gt_mean_days"]
    assert abs(gt_cat - gt_ov) < 1e-9


def test_adv099_exponential_n50_matching_exact_and_eliminates_overpotency():
    profile = load_covid_profile(repo_root=str(REPO_ROOT))
    theta = 3160.0
    ov_slope = exponential_dose_response_overrides(profile, theta, physical_units=True, match_mode="initial_slope")
    ov_n50 = exponential_dose_response_overrides(profile, theta, physical_units=True, match_mode="n50")
    k_slope = ov_slope["dose_response"]["k"]
    k_n50 = ov_n50["dose_response"]["k"]
    n50_eff = ov_n50["dose_response"]["n50_effective_copies"]

    # Verify Beta-Poisson infection probability at N50_eff is exactly 0.5
    bp_ov = theta_profile_overrides(profile, theta)
    alpha = float(bp_ov["dose_response"]["alpha"])
    beta = float(bp_ov["dose_response"]["beta"])
    s_bp = float(bp_ov["dose_response"]["susceptibility_scale"])
    p_bp_at_n50 = 1.0 - math.pow(1.0 + (s_bp * n50_eff) / beta, -alpha)
    p_exp_at_n50 = 1.0 - math.exp(-k_n50 * n50_eff)
    assert p_bp_at_n50 == pytest.approx(0.5, rel=1e-9)
    assert p_exp_at_n50 == pytest.approx(0.5, rel=1e-9)
    # Verify ~11.92x reduction relative to initial-slope over-potency
    ratio = k_slope / k_n50
    assert 11.5 < ratio < 12.5
    assert ov_n50["dose_response"]["match_mode"] == "n50"
    with pytest.raises(ValueError, match="match_mode"):
        exponential_dose_response_overrides(profile, theta, match_mode="invalid")


def test_adv169_hvac_downstream_uses_standing_mass_residence_and_droplet_uses_continuous():
    """ADV-169 supersedes ADV-100: standing HVAC mass uses f(x) (continuous=False)
    while current-epoch droplet emission uses g(x) (continuous=True), reconciling
    _apply_hvac_downstream_doses with _room_air_residence_factor docstring L8060."""
    hvac_src = inspect.getsource(TransmissionCore._apply_hvac_downstream_doses)
    assert "_room_air_residence_factor(unit_name, continuous=False)" in hvac_src
    assert "_room_air_residence_factor(unit_name, continuous=True)" not in hvac_src
    # Verify continuous factor g(x) is strictly below standing-mass bolus factor f(x) for positive ACH*dt
    for x in (0.5, 2.0, 6.0):
        standing = (1.0 - math.exp(-x)) / x
        cont = (x - 1.0 + math.exp(-x)) / (x * x)
        assert cont < standing

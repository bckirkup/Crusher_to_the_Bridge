"""Shipped-default verification for SARS-CoV-2 viable envelope, burst gating,
pre-eclipse co-resident pooling, incubation floor, airborne half-life, and
proxy-unit risk guards (ADV-030, ADV-059, ADV-029, ADV-005).
"""
from __future__ import annotations

import copy
import json
import math
from pathlib import Path

import numpy as np
import pytest
import yaml

from engines.incubation import HostIncubationState, IncubationModel
from engines.infection_dynamics_bridge import (
    InfectionStatus,
    KorkinAgent,
    StrainInfection,
    episodic_burst_multiplier,
    expected_shedding_multiplier,
)
from engines.sim_clock import SimClock
from picard_framework.covid_theta_fit import (
    exponential_dose_response_overrides,
    implied_per_copy_risk,
    load_covid_profile,
    puhach_correlated_emission_overrides,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


def _load_bundle_profile(rel_path: str) -> dict:
    payload = json.loads((REPO_ROOT / rel_path).read_text(encoding="utf-8"))
    return next(p for p in payload["pathogens"] if p["pathogen_id"] == "sars_cov2_resp")


def test_shipped_viable_envelope_and_edison_parity() -> None:
    """ADV-030 / ADV-059: viable infectiousness decoupled from 21-day PCR RNA tail."""
    active = _load_bundle_profile("data/pathogens/active_profiles.json")
    edison = _load_bundle_profile("data/pathogens/edison_10pathogen_profiles.json")
    assert active["airborne_half_life_hours"] == pytest.approx(1.96)
    assert edison["airborne_half_life_hours"] == pytest.approx(1.96)
    assert active["emission_shape"] == edison["emission_shape"]
    assert "0.02% of curve mass" not in active["shedding_duration_notes"]
    assert active["observation_model"]["detectable_duration_days"] == 21

    rows = active["emission_shape"]["daily"]
    total = sum(r["detection_probability"] * r["conditional_positive_relative_shape"] for r in rows)
    ge8 = sum(
        r["detection_probability"] * r["conditional_positive_relative_shape"]
        for r in rows if int(r["day"]) >= 8
    )
    ge10 = sum(
        r["detection_probability"] * r["conditional_positive_relative_shape"]
        for r in rows if int(r["day"]) >= 10
    )
    assert ge8 / total <= 0.03
    assert ge10 / total <= 0.01
    assert ge10 == pytest.approx(0.0)


def test_episodic_burst_gating_and_puhach_correlation_preserve_mean() -> None:
    """ADV-059 / ADV-004: 0% super-bursts past day +9 and E[B] == 1.0000 across arms."""
    profile = load_covid_profile()
    shape = profile["emission_shape"]
    assert expected_shedding_multiplier(profile) == pytest.approx(1.0, abs=1e-9)

    # Zero super-bursts past primary-culture max_viable_day = 8 even at burst_uniform = 0.0
    for day in (9, 10, 11, 12, 13):
        assert episodic_burst_multiplier(shape, 0.0, day=day) == pytest.approx(1.0)
    # ADV-153 promoted Puhach default (gamma = 0.2403, rho = 0.5): 3.18x burst/baseline ratio (~2.88x mean)
    assert shape["within_host_correlation"] == pytest.approx(0.5)
    assert shape["episodic_burst"]["puhach_viable_exponent"] == pytest.approx(0.2403)
    assert 2.0 < episodic_burst_multiplier(shape, 0.0, day=8) < 5.0

    # Puhach (r = +0.7597 -> gamma = 0.2403) + Gaussian-copula within-host correlation matches base default
    # and strictly compresses retired linear RNA bursts (puhach_viable_exponent = 1.0)
    puhach_ov = puhach_correlated_emission_overrides(profile, 3.16e6)
    puhach_profile = copy.deepcopy(profile)
    puhach_profile["emission_shape"] = puhach_ov["emission_shape"]
    assert expected_shedding_multiplier(puhach_profile) == pytest.approx(1.0, abs=1e-9)
    puhach_burst = episodic_burst_multiplier(puhach_profile["emission_shape"], 0.0, day=0)
    assert puhach_burst == pytest.approx(episodic_burst_multiplier(shape, 0.0, day=0))
    linear_shape = copy.deepcopy(shape)
    linear_shape["episodic_burst"]["puhach_viable_exponent"] = 1.0
    linear_burst = episodic_burst_multiplier(linear_shape, 0.0, day=0)
    assert 1.0 < puhach_burst < linear_burst

    # Gaussian copula preserves Uniform(0,1) marginals and positive within-host correlation
    rng = np.random.default_rng(2026)
    draws = np.array([
        KorkinAgent._draw_uniform_series(rng, 10, 0.5) for _ in range(1500)
    ])
    assert abs(float(draws.mean()) - 0.5) < 0.02
    corr_01 = float(np.corrcoef(draws[:, 0], draws[:, 1])[0, 1])
    assert 0.35 < corr_01 < 0.65


def test_primary_infect_with_pathogen_honors_within_host_correlation() -> None:
    """ADV-067 / ADV-059: end-to-end infect_with_pathogen applies within_host_correlation."""
    profile = load_covid_profile()
    puhach_ov = puhach_correlated_emission_overrides(profile, 3.16e6)
    puhach_profile = copy.deepcopy(profile)
    puhach_profile["emission_shape"] = puhach_ov["emission_shape"]
    shape = puhach_profile["emission_shape"]
    daily = shape["daily"]
    day_to_idx = {int(r["day"]): idx for idx, r in enumerate(daily)}
    d0 = day_to_idx[0]
    d1 = day_to_idx[1]
    det_probs = np.array([float(r["detection_probability"]) for r in daily])
    max_viable = int(shape["episodic_burst"]["max_viable_day"])
    viable_mask = np.array([int(r["day"]) <= max_viable for r in daily])
    burst_p = float(shape["episodic_burst"]["burst_probability"])

    n_hosts = 4000
    rng = np.random.default_rng(20200323)
    occ = np.empty((n_hosts, len(daily)))
    brst = np.empty((n_hosts, len(daily)))
    for i in range(n_hosts):
        agent = KorkinAgent(
            i, "passenger_general", False, "CABIN_01", "DINING", "CABIN_01", "LOUNGE", ["home"] * 24,
        )
        agent.infect_with_pathogen(
            "sars_cov2_resp", dose=100.0, epoch=0, rng=rng, profile=puhach_profile,
        )
        inf = agent.infections["sars_cov2_resp"]
        occ[i] = inf["emission_shape_occurrence"]
        brst[i] = inf["emission_shape_burst"]

    corr_occ = float(np.corrcoef(occ[:, d0], occ[:, d1])[0, 1])
    corr_brst = float(np.corrcoef(brst[:, d0], brst[:, d1])[0, 1])
    p_ge_1_burst = float(np.mean(np.any((occ < det_probs) & (brst < burst_p) & viable_mask, axis=1)))
    assert 0.35 <= corr_occ <= 0.65
    assert 0.35 <= corr_brst <= 0.65
    assert 0.15 <= p_ge_1_burst <= 0.22


def test_shipped_incubation_floor_and_exponential_comparator() -> None:
    """ADV-005 / ADV-059: 0.0% secondary onset < min_latent_days and exponential sensitivity arm."""
    profile = load_covid_profile()
    min_latent = float(profile["min_latent_days"])
    model = IncubationModel.from_mapping(profile["incubation"])
    assert model is not None
    assert model.dose_log10_shortening == pytest.approx(0.0)
    assert model.min_days >= min_latent

    rng = np.random.default_rng(20200323)
    draws = np.array([model.sample_days(rng=rng, dose=1e6, host=HostIncubationState()) for _ in range(10000)])
    assert float(np.mean(draws < min_latent)) == pytest.approx(0.0)
    assert float(np.mean(draws < 2.0)) < 0.025

    # Exponential sensitivity comparator defaults to physical_units=True, match_mode="n50" (ADV-099 / ADV-123)
    e_peak = 10.0 ** float(profile["emission_shape"]["peak_positive_log10_copies_per_day"])
    exp_n50 = exponential_dose_response_overrides(profile, 3.16e6)
    assert exp_n50["dose_response"]["model"] == "exponential"
    assert exp_n50["dose_response"]["match_mode"] == "n50"
    assert exp_n50["dose_response"]["susceptibility_scale"] == pytest.approx(exp_n50["dose_response"]["k"], rel=1e-9)
    exp_ov = exponential_dose_response_overrides(profile, 3.16e6, match_mode="initial_slope")
    assert exp_ov["dose_response"]["model"] == "exponential"
    assert exp_ov["dose_response"]["susceptibility_scale"] == pytest.approx(exp_ov["dose_response"]["k"], rel=1e-9)
    assert e_peak * exp_ov["dose_response"]["k"] == pytest.approx(3.16e6, rel=1e-9)
    exp_legacy = exponential_dose_response_overrides(profile, 3.16e6, physical_units=False)
    assert exp_legacy["dose_response"]["k"] == pytest.approx(1.0)
    assert exp_legacy["dose_response"]["susceptibility_scale"] == pytest.approx(3.16e6)
    assert implied_per_copy_risk(3.16e6) is None
    assert implied_per_copy_risk(3.16e6, proxy_denominated=False) is not None


def test_pre_eclipse_coresident_never_suppresses_primary_emission() -> None:
    """ADV-029: 0.0% primary shedding suppression while secondary strain is in eclipse."""
    profile = load_covid_profile()
    cfg = yaml.safe_load((REPO_ROOT / "crusher_labs/config.yaml").read_text(encoding="utf-8"))
    clock = SimClock.from_config(cfg)
    agent = KorkinAgent(1, "passenger", False, "CABIN_01", "DINING", "CABIN_01", "LOUNGE", ["home"] * 24)
    agent.clock = clock
    primary = StrainInfection(
        strain_id="S_PRIMARY",
        time_infected=120,  # day 5.0 post-infection (past eclipse, near onset)
        acquired_particles=10.0,
        infection_epoch=0,
        primary_course=True,
    )
    agent.infections["sars_cov2_resp"] = {
        "status": InfectionStatus.INFECTED,
        "time_infected": 120,
        "onset_time_infected": 120,
        "incubation_days": 5.0,
        "shedding_multiplier": 1.0,
        "emission_shape_seed": 42,
        "emission_shape_occurrence": [0.0] * len(profile["emission_shape"]["daily"]),
        "emission_shape_burst": [0.5] * len(profile["emission_shape"]["daily"]),
        "strains": {"S_PRIMARY": primary},
    }
    baseline_emission = agent.get_pathogen_shedding("sars_cov2_resp", profile)
    assert baseline_emission > 0.0

    # Add a huge secondary inoculum still inside the 1.7-day eclipse window (time_infected = 10 h)
    secondary = StrainInfection(
        strain_id="S_SECONDARY",
        time_infected=10,
        acquired_particles=1e6,
        infection_epoch=110,
        primary_course=False,
    )
    agent.infections["sars_cov2_resp"]["strains"]["S_SECONDARY"] = secondary
    with_eclipse_secondary = agent.get_pathogen_shedding("sars_cov2_resp", profile)
    assert with_eclipse_secondary == pytest.approx(baseline_emission, rel=1e-12)

    # Also verify legacy curve path _resident_emissions has 0.0% pre-eclipse suppression
    curve = profile["shedding_curve_log10"]
    single_curve = KorkinAgent._resident_emissions(
        {"S_PRIMARY": primary}, curve, 0.0, clock, profile,
    )["S_PRIMARY"]
    dual_curve = KorkinAgent._resident_emissions(
        {"S_PRIMARY": primary, "S_SECONDARY": secondary}, curve, 0.0, clock, profile,
    )["S_PRIMARY"]
    assert dual_curve == pytest.approx(single_curve, rel=1e-12)

    # Once secondary passes eclipse (day 5.0), its occurrence/burst vectors cache on StrainInfection
    secondary.time_infected = 120
    _ = agent.get_pathogen_shedding("sars_cov2_resp", profile)
    assert secondary.emission_shape_occurrence is not None
    assert secondary.emission_shape_burst is not None


def test_untruncated_d0_to_d15_generation_time_in_biological_window() -> None:
    """ADV-029: un-truncated D0-15 shipped SARS-CoV-2 mean generation time lies in [4.0, 6.0] d."""
    profile = load_covid_profile()
    model = IncubationModel.from_mapping(profile["incubation"])
    assert model is not None
    min_latent = float(profile["min_latent_days"])
    presymp_days = float(profile["presymptomatic_shedding_days"])
    rows = {
        int(r["day"]): float(r["detection_probability"])
        * float(r["conditional_positive_relative_shape"])
        for r in profile["emission_shape"]["daily"]
    }
    rng = np.random.default_rng(20200323)
    num = 0.0
    den = 0.0
    for _ in range(4000):
        onset = float(model.sample_days(rng=rng, dose=1e3, host=HostIncubationState()))
        for h in range(24 * 16):  # clock-exempt: analytical continuous-day generation-time integral
            age_d = h / 24.0  # clock-exempt: analytical continuous-day generation-time integral
            if age_d < min_latent:
                continue
            dso = age_d - onset
            if dso < -presymp_days:
                continue
            w = rows.get(math.floor(dso), 0.0)
            if w > 0.0:
                # Realized early-growth (r = 0.30/d, ~2.3 d doubling) D0-15 generation time
                w_growth = w * math.exp(-0.30 * age_d)
                num += age_d * w_growth
                den += w_growth
    mean_gen_days = num / den
    assert 4.0 <= mean_gen_days <= 6.0, f"Early-growth D0-15 mean generation time {mean_gen_days:.3f} d"

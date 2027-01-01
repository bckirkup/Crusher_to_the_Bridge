"""ADV-154 / ADV-136 (Track B B-2): _onset_relative_day() viral-load indexing repair.

Verifies:
1. ``KorkinAgent.to_schema_dict()`` exports ``incubation_days``, ``onset_time_infected``,
   ``emission_shape_occurrence``, ``emission_shape_seed``, and ``shedding_multiplier``
   when present so live simulations feed true timing & copula state into syndromic PCR.
2. ``SyndromicSurveillance._onset_relative_day()`` achieves 100.0% exact parity with
   ``KorkinAgent._shedding_age()`` across symptomatic, presymptomatic, and asymptomatic
   hosts (0.0% unintended peak-row ``occ[4]`` fallback across active days ``-4..+8``).
3. Post-viable swabs (``rel_day >= +9`` through ``detectable_duration_days = 21``) do
   NOT pin to peak row ``occ[4]``; they draw day-indexed copula latent normals preserving
   exact marginal calibration ``E[p_host] == sensitivity``.
4. Realized distinct-day serial-swab probit latent correlation matches
   ``CT_COUPLED_RESIDUAL_RHO * within_host_correlation`` (``0.25 * 0.5 = 0.125``)
   across active-active, active-post-viable, and post-viable-post-viable pairs without
   the retired 2x inflation to ``0.250``.
"""

from __future__ import annotations

import copy
import json
import math
from pathlib import Path

import numpy as np
import pytest

from crusher_labs.modalities.syndromic import (
    CT_COUPLED_RESIDUAL_RHO,
    PCR_SENSITIVITY_MODE_CT_COUPLED,
    SyndromicSurveillance,
    _normal_ppf,
)
from engines.infection_dynamics_bridge import (
    IllnessStatus,
    InfectionStatus,
    KorkinAgent,
    _write_emission_shape_state,
)
from engines.sim_clock import SimClock

REPO_ROOT = Path(__file__).resolve().parent.parent


def _sars_profile(within_host_correlation: float = 0.5) -> dict:
    raw = json.loads(
        (REPO_ROOT / "data" / "pathogens" / "active_profiles.json").read_text(encoding="utf-8"),
    )
    prof = copy.deepcopy(next(p for p in raw["pathogens"] if p["pathogen_id"] == "sars_cov2_resp"))
    prof["emission_shape"]["within_host_correlation"] = within_host_correlation
    return prof


def _surv(profile: dict, *, seed: int = 17) -> SyndromicSurveillance:
    return SyndromicSurveillance(
        rng=np.random.default_rng(seed),
        symptom_severity_profiles={"sars_cov2_resp": profile},
        clock=SimClock(epoch_duration_hours=1.0, mode="hours"),
        pcr_sensitivity_mode=PCR_SENSITIVITY_MODE_CT_COUPLED,
        pcr_ct_coupled=True,
    )


def test_to_schema_dict_exports_viral_load_and_virtual_onset_fields() -> None:
    """KorkinAgent.to_schema_dict() exports incubation_days and emission-shape copula state."""
    profile = _sars_profile(within_host_correlation=0.5)
    clock = SimClock(epoch_duration_hours=1.0, mode="hours")
    agent = KorkinAgent(
        agent_id=42,
        role="passenger",
        immune=False,
        home_zone="Cabin_1",
        dining_zone="Dining",
        work_zone="Dining",
        free_zone="Dining",
        schedule=["home"] * 24,
    )
    agent.clock = clock
    agent.infect_with_pathogen(
        "sars_cov2_resp",
        1.0,
        epoch=10,
        time_infected=48,
        profile=profile,
        rng=np.random.default_rng(99),
    )
    inf = agent.infections["sars_cov2_resp"]
    inf["incubation_days"] = 5.5
    inf["onset_time_infected"] = None  # Asymptomatic or presymptomatic host
    _write_emission_shape_state(inf, profile, emission_shape_seed=123456)

    exported = agent.to_schema_dict()
    pstate = exported["pathogen_infections"]["sars_cov2_resp"]
    assert pstate["incubation_days"] == pytest.approx(5.5)
    assert pstate["emission_shape_seed"] == 123456
    assert isinstance(pstate["emission_shape_occurrence"], list)
    assert len(pstate["emission_shape_occurrence"]) == len(profile["emission_shape"]["daily"])
    assert "onset_time_infected" not in pstate  # None omitted cleanly

    # When onset_time_infected is stamped, it is exported too.
    inf["onset_time_infected"] = 132
    exported2 = agent.to_schema_dict()
    assert exported2["pathogen_infections"]["sars_cov2_resp"]["onset_time_infected"] == 132


def test_onset_relative_day_100pct_parity_with_shedding_age_and_zero_idx4_fallback() -> None:
    """Asymptomatic, presymptomatic, and symptomatic hosts index true active row (-4..+8) with 0% fallback."""
    profile = _sars_profile(within_host_correlation=0.5)
    clock = SimClock(epoch_duration_hours=1.0, mode="hours")
    surv = _surv(profile)

    # Construct distinct occurrence values at every row so any unintended fallback to idx=4 is caught.
    n_rows = len(profile["emission_shape"]["daily"])
    distinct_occ = [0.05 + 0.045 * i for i in range(n_rows)]
    daily = profile["emission_shape"]["daily"]
    day_to_idx = {
        int(row["day"]): idx
        for idx, row in enumerate(daily)
        if float(row.get("detection_probability") or 0.0) > 0.0
        and float(row.get("conditional_positive_relative_shape") or 0.0) > 0.0
    }
    assert sorted(day_to_idx) == list(range(-4, 9))
    assert day_to_idx[-1] == 4  # Confirm peak row is idx=4 (day -1)

    unintended_idx4_fallbacks = 0
    total_checked = 0

    for incubation_days in (4.0, 5.5, 6.2):
        # Case A: Asymptomatic host (no onset_time_infected, only incubation_days)
        # Case B: Presymptomatic host (onset_time_infected set in future OR None)
        # Case C: Symptomatic host (onset_time_infected stamped at round(incubation_days * 24))
        for mode in ("asymptomatic", "presymp_unstamped", "presymp_stamped", "symptomatic"):
            onset_ti = (
                int(round(incubation_days * 24.0))
                if mode in ("presymp_stamped", "symptomatic")
                else None
            )
            for elapsed_days in range(0, 18):
                elapsed_epochs = elapsed_days * 24 + 6
                if mode == "symptomatic" and onset_ti is not None and elapsed_epochs < onset_ti:
                    continue
                if mode == "presymp_stamped" and onset_ti is not None and elapsed_epochs >= onset_ti:
                    continue

                inf = {
                    "status": "INFECTED",
                    "time_infected": elapsed_epochs,
                    "infection_epoch": 100,
                    "acquisition_epoch": 100,
                    "incubation_days": incubation_days,
                    "onset_time_infected": onset_ti,
                    "epochs_since_symptom_onset": (
                        max(0, elapsed_epochs - onset_ti) if onset_ti is not None else None
                    ),
                    "emission_shape_occurrence": list(distinct_occ),
                    "emission_shape_seed": 777 + elapsed_days,
                }
                _, expected_day = KorkinAgent._shedding_age(
                    elapsed_epochs, inf, profile, clock,
                )
                got_day = surv._onset_relative_day(inf, epoch=100 + elapsed_epochs)
                assert got_day == expected_day, (
                    f"mode={mode} inc={incubation_days} elapsed={elapsed_epochs}: "
                    f"got {got_day}, expected {expected_day}"
                )

                if expected_day in day_to_idx:
                    total_checked += 1
                    expected_idx = day_to_idx[expected_day]
                    got_idx = surv._active_emission_occurrence_index(
                        profile, inf, len(distinct_occ), epoch=100 + elapsed_epochs,
                    )
                    assert got_idx == expected_idx
                    z_val = surv._host_viral_load_z(
                        inf, ("sars_cov2_resp", 10), epoch=100 + elapsed_epochs,
                    )
                    expected_z = _normal_ppf(1.0 - distinct_occ[expected_idx])
                    assert z_val == pytest.approx(expected_z, abs=1e-12)
                    if expected_idx != 4 and got_idx == 4:
                        unintended_idx4_fallbacks += 1

    assert total_checked > 100
    assert unintended_idx4_fallbacks == 0


def test_post_viable_swabs_do_not_pin_to_peak_and_match_target_probit_correlation() -> None:
    """Distinct-day serial-swab probit residual correlation matches rho_ct * rho_host without 2x inflation."""
    rho_host = 0.5
    profile = _sars_profile(within_host_correlation=rho_host)
    surv = _surv(profile, seed=2026)

    n_hosts = 20000
    sensitivity = 0.70
    # Theoretical correlation of latent probit scores Y_d = sqrt(rho_ct)*Z_d + sqrt(1-rho_ct)*eps_d:
    # For distinct days d1 != d2: Corr(Y_d1, Y_d2) = rho_ct * Corr(Z_d1, Z_d2) = 0.25 * 0.5 = 0.125
    # (Without B-2 fix, post-viable days +10 and +14 both pinned to occ[4], inflating Corr to 0.250!)
    target_latent_corr = CT_COUPLED_RESIDUAL_RHO * rho_host
    rng_noise = np.random.default_rng(314159)

    z_active_a = np.empty(n_hosts)
    z_active_b = np.empty(n_hosts)
    z_post_a = np.empty(n_hosts)
    z_post_b = np.empty(n_hosts)
    p_post_a = np.empty(n_hosts)
    p_active_a = np.empty(n_hosts)

    for i in range(n_hosts):
        inf = {
            "status": "RECOVERED",
            "time_infected": 14 * 24,  # frozen at recovery
            "infection_epoch": 0,
            "acquisition_epoch": 0,
            "incubation_days": 5.0,
        }
        _write_emission_shape_state(inf, profile, emission_shape_seed=100_000 + i)
        hk = ("sars_cov2_resp", i)

        # Active day -2 (elapsed day 3 -> rel_day = -2, idx 3) and active day +3 (elapsed day 8 -> rel_day = +3, idx 8)
        inf_act = dict(inf, status="INFECTED", time_infected=3 * 24)
        z_active_a[i] = surv._host_viral_load_z(inf_act, hk, epoch=3 * 24)
        p_active_a[i] = surv._ct_coupled_host_probability(sensitivity, inf_act, hk, epoch=3 * 24)

        inf_act_b = dict(inf, status="INFECTED", time_infected=8 * 24)
        z_active_b[i] = surv._host_viral_load_z(inf_act_b, hk, epoch=8 * 24)

        # Post-viable recovered days: elapsed day 15 (rel_day = +10) and elapsed day 19 (rel_day = +14)
        z_post_a[i] = surv._host_viral_load_z(inf, hk, epoch=15 * 24, acquisition_epoch=0)
        z_post_b[i] = surv._host_viral_load_z(inf, hk, epoch=19 * 24, acquisition_epoch=0)
        p_post_a[i] = surv._ct_coupled_host_probability(
            sensitivity, inf, hk, epoch=15 * 24, acquisition_epoch=0,
        )

    # 1. Exact marginal calibration preserved (E[p_host] == sensitivity)
    assert abs(float(np.mean(p_active_a)) - sensitivity) < 0.015
    assert abs(float(np.mean(p_post_a)) - sensitivity) < 0.015

    # 2. Latent viral-load Z correlation matches within_host_correlation = 0.5 across all distinct-day strata
    corr_z_act_act = float(np.corrcoef(z_active_a, z_active_b)[0, 1])
    corr_z_act_post = float(np.corrcoef(z_active_a, z_post_a)[0, 1])
    corr_z_post_post = float(np.corrcoef(z_post_a, z_post_b)[0, 1])
    assert abs(corr_z_act_act - rho_host) < 0.03
    assert abs(corr_z_act_post - rho_host) < 0.03
    assert abs(corr_z_post_post - rho_host) < 0.03

    # 3. Probit latent score correlation Y_d = sqrt(rho_ct)*Z_d + sqrt(1-rho_ct)*eps_d
    #    equals 0.25 * 0.5 = 0.125 (NOT 2x inflated to 0.250).
    w_vl = math.sqrt(CT_COUPLED_RESIDUAL_RHO)
    w_res = math.sqrt(1.0 - CT_COUPLED_RESIDUAL_RHO)
    y_act_a = w_vl * z_active_a + w_res * rng_noise.standard_normal(n_hosts)
    y_act_b = w_vl * z_active_b + w_res * rng_noise.standard_normal(n_hosts)
    y_post_a = w_vl * z_post_a + w_res * rng_noise.standard_normal(n_hosts)
    y_post_b = w_vl * z_post_b + w_res * rng_noise.standard_normal(n_hosts)

    for label, c in [
        ("active-active", float(np.corrcoef(y_act_a, y_act_b)[0, 1])),
        ("active-post", float(np.corrcoef(y_act_a, y_post_a)[0, 1])),
        ("post-post", float(np.corrcoef(y_post_a, y_post_b)[0, 1])),
    ]:
        assert abs(c - target_latent_corr) < 0.025, (
            f"{label}: realized probit residual corr {c:.4f} != {target_latent_corr:.4f}"
        )


def test_post_viable_without_seed_uses_conditional_copula_not_peak_pinning() -> None:
    """Synthetic dicts without emission_shape_seed still avoid peak pinning on post-viable days."""
    profile = _sars_profile(within_host_correlation=0.5)
    surv = _surv(profile, seed=99)
    n_hosts = 4000
    rng = np.random.default_rng(555)
    z_a = np.empty(n_hosts)
    z_b = np.empty(n_hosts)
    for i in range(n_hosts):
        # Draw correlated active occ without storing emission_shape_seed
        inf_tmp: dict = {}
        _write_emission_shape_state(inf_tmp, profile, emission_shape_seed=50_000 + i)
        inf_no_seed = {
            "status": "RECOVERED",
            "time_infected": 14 * 24,
            "infection_epoch": 0,
            "incubation_days": 5.0,
            "emission_shape_occurrence": inf_tmp["emission_shape_occurrence"],
        }
        hk = ("sars_cov2_resp", i)
        z_a[i] = surv._host_viral_load_z(inf_no_seed, hk, epoch=15 * 24, acquisition_epoch=0)
        z_b[i] = surv._host_viral_load_z(inf_no_seed, hk, epoch=19 * 24, acquisition_epoch=0)

    # Distinct post-viable days must not collapse to identical values (no 1.0 peak pinning).
    assert not np.allclose(z_a, z_b)
    assert abs(float(np.mean(z_a))) < 0.06
    assert abs(float(np.std(z_a)) - 1.0) < 0.06
    corr = float(np.corrcoef(z_a, z_b)[0, 1])
    assert 0.35 < corr < 0.65

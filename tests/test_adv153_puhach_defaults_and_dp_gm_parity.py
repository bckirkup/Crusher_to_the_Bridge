"""Regression tests for ADV-153 (Track B Cycle 10 B-5).

Verifies:
1. within_host_correlation = 0.5 and puhach_viable_exponent = 0.2403 promoted into
   data/pathogens/active_profiles.json (and edison_10pathogen_profiles.json) so default
   SARS-CoV-2 profiles never expose retired 122.86x uncorrelated linear bursts.
2. 100% (6/6) Regime 1.3 biological/assay/triage parameter parity between
   picard_framework/runs/covid_dp_union_04_design.json and sealed
   picard_framework/runs/covid_gm_blind_val_02_design.json — verified both statically
   in design contracts AND in 0-epoch prepare_cell_run_spec outputs (ZERO GM epochs stepped).
3. Explicit cross-hull occupancy transfer contract present and identical across DP and GM.
4. GM-BLIND-VAL-02 remains strictly SEALED (status=pre_registered_unexecuted, sealed=true,
   theta=null, image_digest=null, engine_git_sha=null).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from engines.infection_dynamics_bridge import (
    episodic_burst_multiplier,
    expected_shedding_multiplier,
)
from picard_framework.covid_boarding_screen import (
    ScreenCell,
    load_design,
    prepare_cell_run_spec,
)
from picard_framework.covid_theta_fit import PATHOGEN_ID, load_covid_profile

REPO = Path(__file__).resolve().parent.parent
DP_DESIGN_PATH = REPO / "picard_framework/runs/covid_dp_union_04_design.json"
GM_DESIGN_PATH = REPO / "picard_framework/runs/covid_gm_blind_val_02_design.json"
GM_CAMPAIGN_PATH = REPO / "campaigns/covid/gm_blind_val_02/campaign.json"

EXPECTED_REGIME13_6PARAM = {
    "puhach_viable_exponent": 0.2403,
    "within_host_correlation": 0.5,
    "pcr_sensitivity_mode": "ct_coupled_probit",
    "pcr_ct_coupled": True,
    "post_day21_rna_clearance_tail": True,
    "subclinical_predicate_mode": "clinical_only",
}


def test_adv153_puhach_defaults_promoted_in_base_profiles() -> None:
    """Base active_profiles.json & edison_10pathogen_profiles.json default to Puhach correlated bursts."""
    profile = load_covid_profile(repo_root=str(REPO))
    es = profile["emission_shape"]
    eb = es["episodic_burst"]

    assert es["within_host_correlation"] == pytest.approx(0.5)
    assert eb["puhach_viable_exponent"] == pytest.approx(0.2403)
    assert expected_shedding_multiplier(profile) == pytest.approx(1.0, abs=1e-9)

    # Burst-to-baseline ratio is compressed from retired 122.86x to 122.857143**0.2403 ~= 3.177x
    burst_hi = episodic_burst_multiplier(es, 0.0, day=0)
    burst_lo = episodic_burst_multiplier(es, 0.5, day=0)
    ratio = burst_hi / burst_lo
    assert ratio == pytest.approx(122.857143 ** 0.2403, rel=1e-4)
    assert ratio < 5.0  # retired 122.86x linear burst eliminated from default

    # Edison bundle parity
    edison = json.loads((REPO / "data/pathogens/edison_10pathogen_profiles.json").read_text(encoding="utf-8"))
    ed_sars = next(p for p in edison["pathogens"] if p["pathogen_id"] == PATHOGEN_ID)
    assert ed_sars["emission_shape"] == es


def test_adv153_dp_and_gm_designs_share_6_of_6_regime13_stack_and_occupancy_contract() -> None:
    """DP-UNION-04 and sealed GM-BLIND-VAL-02 have 6/6 Regime 1.3 parity + occupancy transfer contract."""
    dp_doc = json.loads(DP_DESIGN_PATH.read_text(encoding="utf-8"))
    gm_doc = json.loads(GM_DESIGN_PATH.read_text(encoding="utf-8"))
    gm_campaign = json.loads(GM_CAMPAIGN_PATH.read_text(encoding="utf-8"))

    # Strict GM holdout seal invariants (ZERO execution, ZERO unlock)
    assert gm_doc["status"] == "pre_registered_unexecuted"
    assert gm_doc["theta_lock"]["theta"] is None
    assert gm_campaign["sealed"] is True
    assert gm_campaign["status"] == "sealed"
    assert gm_campaign["theta_lock"]["theta"] is None
    assert gm_campaign["image_digest"] is None
    assert gm_campaign["engine_git_sha"] is None

    # 6/6 declared contract parity
    assert dp_doc["regime13_stack_contract"]["parameters"] == EXPECTED_REGIME13_6PARAM
    assert gm_doc["regime13_stack_contract"]["parameters"] == EXPECTED_REGIME13_6PARAM
    assert dp_doc["occupancy_transfer_contract"] == gm_doc["occupancy_transfer_contract"]
    occ = gm_doc["occupancy_transfer_contract"]
    assert occ["diamond_princess_2020"]["cabin_occupancy_profile"] == "dp_mean_matched_rank_stratified_v1"
    assert occ["greg_mortimer_2020"]["dp_profile_copied"] is False
    assert occ["greg_mortimer_2020"]["occupancy_mode"] == "hull_native_expedition_inventory"

    # 0-epoch prepare_cell_run_spec runtime parity check (NO simulation instantiated or stepped!)
    dp_loaded = load_design(str(DP_DESIGN_PATH), repo_root=str(REPO))
    gm_loaded = load_design(str(GM_DESIGN_PATH), repo_root=str(REPO))

    dp_spec = prepare_cell_run_spec(
        dp_loaded,
        ScreenCell(index=0, scenario_id="diamond_princess_2020", theta=3160.0, infection_age_days=2.8, imports=1, seed=20200205, arm_id="union_niid"),
        num_epochs=1,
        repo_root=str(REPO),
    )
    for gm_arm in ("gm_dp_parity", "gm_dp_parity_davies_flat"):
        gm_spec = prepare_cell_run_spec(
            gm_loaded,
            ScreenCell(index=0, scenario_id="greg_mortimer_2020", theta=3160.0, infection_age_days=2.0, imports=1, seed=20200205, arm_id=gm_arm),
            num_epochs=1,
            repo_root=str(REPO),
        )
        dp_syn = dp_spec["config_overrides"]["syndromic"]
        gm_syn = gm_spec["config_overrides"]["syndromic"]
        for key in ("pcr_sensitivity_mode", "pcr_ct_coupled", "post_day21_rna_clearance_tail", "subclinical_predicate_mode"):
            assert dp_syn[key] == EXPECTED_REGIME13_6PARAM[key]
            assert gm_syn[key] == EXPECTED_REGIME13_6PARAM[key]

        dp_es = dp_spec["pathogen_overrides"][PATHOGEN_ID]["emission_shape"]
        gm_es = gm_spec["pathogen_overrides"][PATHOGEN_ID]["emission_shape"]
        assert dp_es["within_host_correlation"] == pytest.approx(0.5)
        assert gm_es["within_host_correlation"] == pytest.approx(0.5)
        assert dp_es["episodic_burst"]["puhach_viable_exponent"] == pytest.approx(0.2403)
        assert gm_es["episodic_burst"]["puhach_viable_exponent"] == pytest.approx(0.2403)

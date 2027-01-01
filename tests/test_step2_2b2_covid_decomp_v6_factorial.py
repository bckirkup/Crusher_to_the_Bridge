"""Unit & integration tests for Step 2 Track B Child 2B-2: COVID DECOMP-02b-v6 Factorial.

Covers:
  - Arm 0 (Control): live ADV-123 telemetry (ADV-078/ADV-060/ADV-036) + paired CRN seeding.
  - Arm 1a (Ship-Agnostic): unified Wang/Davies subclinical predicate across pathogen
    profiles, testing_campaign.py, and syndromic.py + strict Day-31 Mizumoto T4 [0.44, 0.50]
    banning Day-34 crew_wave mixing.
  - Arm 1b (DP-Specific Seam): Pass-1 strictly never-swabbed passengers (retests -> Pass-2;
    _is_crew() before RULE_SYMPTOMATIC_OR_CONTACT) + Feb 19-21 passenger disembarkations +
    SOP-017-DEDDEPT Day-34 continuity.
  - Arm 2 (Ship-Agnostic): Ct-coupled probit repeat PCR sensitivity (<=10% peak-day FN lock;
    exact marginal expectation) + smooth Cevik/Fontana post-Day-21 RNA clearance tail.
  - Arm 3 (Ship-Agnostic): Puhach 2022 gamma=0.2403 viable burst scaling +
    within_host_correlation=0.5 replacing uncorrelated 122.86x primary bursts.
  - DECOMP-02b-v6 design/manifest validation, zero goalpost shifts, Holm-Bonferroni control,
    paired CRN & independent-seed permutation tests, sensitivity <25% pre-D16 AR gate,
    and Tier 1 + Tier 1.5 (with 8 Child 2A-1 shared tokens) launch-gate checks.
"""

from __future__ import annotations

import copy
import json
import math
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from campaigns.covid.dp_route_decomp_02b_v6 import (  # noqa: E402
    DP_TO_GM_TRANSFER_MATRIX,
    FACTORIAL_ARMS,
    PRIMARY_THETAS,
    SENSITIVITY_ARMS,
    SHARED_PARAMETER_TOKENS,
)
from campaigns.covid.dp_route_decomp_02b_v6.entry import build_argv  # noqa: E402
from campaigns.covid.dp_route_decomp_02b_v6.readout import (  # noqa: E402
    _cell_capture_value,
    _paired_arm_vs_control_deltas,
    audit_adv123_cell_telemetry,
    audit_mizumoto_day31_t4,
    evaluate_decomp_02b_v6,
    evaluate_sensitivity_arm_outcomes,
    holm_bonferroni_adjust,
    independent_seed_permutation_test,
    paired_sign_flip_permutation_test,
)
from campaigns.covid.dp_route_decomp_02b_v6.runner import (  # noqa: E402
    _build_parser,
    build_v6_run_spec,
    load_v6_design,
    resolve_preregistered_cohort_seeding,
    resolve_v6_arm_controls,
    run_v6_single_cell,
)
from campaigns.covid.dp_route_decomp_02b_v6.validator import (  # noqa: E402
    verify_all,
    verify_campaign_manifest,
    verify_design_thresholds_against_dp_union_04,
)
from campaigns.covid.dp_union_04.runner import (  # noqa: E402
    _compute_closed_deck_workers,
    _extract_service_to_host_telemetry,
    build_paired_crn_seed_plan,
    cell_artifact_name,
    run_paired_crn_seeding,
)
from crusher_labs.modalities.syndromic import (  # noqa: E402
    SyndromicParams,
    SyndromicSurveillance,
    ct_coupled_probit_host_probability,
    mizumoto_day31_t4_summary,
)
from crusher_labs.specimen_provenance import (  # noqa: E402
    POST_DAY21_RNA_CUTOFF_DAYS,
    assay_sensitivity_at_age,
    evaluate_assay_sensitivity,
)
from crusher_labs.testing_campaign import (  # noqa: E402
    TestingCampaign,
    load_campaigns,
)
from engines.infection_dynamics_bridge import (  # noqa: E402
    PUHACH_2022_VIABLE_EXPONENT,
    PUHACH_WITHIN_HOST_CORRELATION,
    resolve_viable_burst_summary,
)
from engines.scenario_schedule import (  # noqa: E402
    DP_DEDICATED_QUARANTINE_PROTOCOL_ID,
    DP_FEB19_21_DISEMBARKATION_DAY_END,
    DP_FEB19_21_DISEMBARKATION_MILESTONES,
    apply_dp_feb19_21_disembarkation_schedule,
    resolve_scenario_schedule,
)
from engines.sim_clock import SimClock  # noqa: E402
from simulation_utils.launch_gate import (  # noqa: E402
    run_tier1_manifest_gate,
    run_tier15_anticheat_gate,
)
from simulation_utils.launch_gate import tier15_anticheat as t15_mod  # noqa: E402

VALID_DIGEST = "sha256:" + "a" * 64
VALID_SHA = "b" * 40


def _find_pathogen(doc: dict[str, Any], pathogen_id: str) -> dict[str, Any]:
    pathogens = doc["pathogens"]
    if isinstance(pathogens, dict):
        return pathogens[pathogen_id]
    for entry in pathogens:
        if entry.get("pathogen_id") == pathogen_id or entry.get("id") == pathogen_id:
            return entry
    raise KeyError(pathogen_id)


# ── Arm 1a: Unified subclinical predicate + Day-31 Mizumoto T4 ────────────


def test_arm1a_profiles_have_nonzero_subclinical_and_exact_parity() -> None:
    active = json.loads((REPO_ROOT / "data/pathogens/active_profiles.json").read_text(encoding="utf-8"))
    edison = json.loads((REPO_ROOT / "data/pathogens/edison_10pathogen_profiles.json").read_text(encoding="utf-8"))
    a_path = _find_pathogen(active, "sars_cov2_resp")
    e_path = _find_pathogen(edison, "sars_cov2_resp")
    assert a_path["symptomatic_fraction"] == e_path["symptomatic_fraction"]
    assert a_path["incubation"]["median_days"] == e_path["incubation"]["median_days"]
    a_sc = a_path["severity_model"]
    bp = a_sc["base_probabilities"]
    assert math.isclose(bp[0], 0.31, abs_tol=1e-9)
    assert bp[1] > 0.05  # Wang/Davies non-zero subclinical stratum
    assert bp[2] > 0.25  # mild clinical stratum
    assert math.isclose(sum(bp), 1.0, abs_tol=1e-9)
    assert len(a_sc["base_probabilities_by_age_band"]) == 17
    for band, vec in a_sc["base_probabilities_by_age_band"].items():
        assert len(vec) == 5, band
        assert math.isclose(sum(vec), 1.0, abs_tol=1e-9), band
        assert vec[1] > 0.0, band


def test_arm1a_subclinical_predicate_excludes_level1_from_clinical_triage() -> None:
    campaigns = load_campaigns(
        start_days={"diamond_princess_2020": 16},
        campaign_ids=["diamond_princess_2020"],
        waves=["crew_wave"],
        subclinical_predicate_mode="clinical_only",
    )
    camp = campaigns["diamond_princess_2020"]
    assert camp.subclinical_predicate_mode == "clinical_only"

    # Agent 1 is subclinical; Agent 2 is mild clinical
    agents = [
        {
            "agent_id": 1,
            "role": "passenger",
            "age": 55,
            "cabin": "C1",
            "pathogen_infections": {
                "sars_cov2_resp": {"illness": "SYMPTOMATIC", "symptom_severity": "subclinical"},
            },
        },
        {
            "agent_id": 2,
            "role": "passenger",
            "age": 55,
            "cabin": "C2",
            "pathogen_infections": {
                "sars_cov2_resp": {"illness": "SYMPTOMATIC", "symptom_severity": "mild"},
            },
        },
    ]
    trace: dict[str, Any] = {}
    selected = camp.specimen_roster(
        agents,
        day_index=16,
        rng=np.random.default_rng(7),
        trace=trace,
    )
    assert selected == [2]  # Day 16 has only symptomatic_or_close_contact tier; subclinical excluded
    # Under legacy mode, both subclinical and mild are captured in symptomatic triage
    legacy_camp = load_campaigns(
        start_days={"diamond_princess_2020": 16},
        campaign_ids=["diamond_princess_2020"],
        waves=["crew_wave"],
        subclinical_predicate_mode="legacy",
    )["diamond_princess_2020"]
    legacy_selected = legacy_camp.specimen_roster(
        agents,
        day_index=16,
        rng=np.random.default_rng(7),
    )
    assert set(legacy_selected) == {1, 2}


def test_arm1a_mizumoto_day31_t4_bans_day34_crew_wave() -> None:
    specimens = [
        {"day": 20, "wave": None, "positive": True, "currently_symptomatic_at_specimen": False},
        {"day": 31, "wave": None, "positive": True, "currently_symptomatic_at_specimen": True},
        {"day": 34, "wave": "crew_wave", "positive": True, "currently_symptomatic_at_specimen": False},
    ]
    t4 = mizumoto_day31_t4_summary(specimens, through_day=31)
    assert t4["through_day"] == 31
    assert t4["crew_wave_excluded"] is True
    assert t4["positive_specimens"] == 2
    assert t4["currently_asymptomatic"] == 1
    assert math.isclose(t4["t4_asymptomatic_share"], 0.5, abs_tol=1e-9)
    assert t4["in_target_band"] is True
    assert t4["excluded_crew_wave_positives"] == 1

    with pytest.raises(ValueError, match="Day-31"):
        mizumoto_day31_t4_summary(specimens, through_day=34)


# ── Arm 1b: DP-Specific Seam (Pass-1 never-swabbed + Feb 19-21 + Day-34 SOP) ─


def test_arm1b_pass1_strictly_never_swabbed_and_crew_checked_first() -> None:
    camp = TestingCampaign.from_dict(
        {
            "campaign_id": "dp_test",
            "pathogen_id": "sars_cov2_resp",
            "source": "test_unit",
            "evidence_grade": "unit_test",
            "notes": "unit test",
            "eligibility_tiers": {
                "symptomatic_or_close_contact": {"rule": "symptomatic_or_cabin_contact"},
                "other_passengers": {"rule": "remaining_passengers"},
            },
            "days": [
                {
                    "day_offset": 0,
                    "tests": 2,
                    "tiers": ["symptomatic_or_close_contact", "other_passengers"],
                }
            ],
        },
        start_day=20,
        dp_pass1_never_swabbed_only=True,
        subclinical_predicate_mode="clinical_only",
    )
    agents = [
        {
            "agent_id": 10,
            "role": "passenger",
            "age": 70,
            "cabin": "C10",
            "pathogen_infections": {
                "sars_cov2_resp": {"illness": "SYMPTOMATIC", "symptom_severity": "mild"},
            },
        },
        {
            "agent_id": 11,
            "role": "passenger",
            "age": 40,
            "cabin": "C11",
            "pathogen_infections": {},
        },
        {
            "agent_id": 12,
            "role": "crew",
            "age": 35,
            "cabin": "K1",
            "pathogen_infections": {
                "sars_cov2_resp": {"illness": "SYMPTOMATIC", "symptom_severity": "mild"},
            },
        },
    ]
    selected = camp.specimen_roster(
        agents,
        day_index=20,
        already_sampled={10},
        reported_symptomatic_ids={10, 12},
        retest_on_indication={10},
        rng=np.random.default_rng(11),
    )
    # Pass 1 picks never-swabbed passenger 11 before Pass-2 retest passenger 10,
    # and crew member 12 is excluded from passenger-only tier 1 because _is_crew() is checked first.
    assert selected[0] == 11
    assert 12 not in selected


def test_arm1b_feb19_21_disembarkation_and_day34_sop_continuity() -> None:
    cfg = {
        "voyage": {
            "disembarkation_schedule": {
                "enabled": True,
                "milestones": [
                    {"calendar_date": "2020-02-05", "voyage_day": 16, "aboard_ex_index": 3710, "cumulative_disembarked": 0},
                    {"calendar_date": "2020-02-17", "voyage_day": 28, "aboard_ex_index": 3183, "cumulative_disembarked": 528},
                ],
            },
        },
        "scenario_schedule": {
            "protocols": [
                {
                    "protocol_id": DP_DEDICATED_QUARANTINE_PROTOCOL_ID,
                    "start_day": 16,
                    "end_day": 30,
                    "start_hour_of_day": 7,
                },
            ],
        },
    }
    updated = apply_dp_feb19_21_disembarkation_schedule(cfg)
    milestones = updated["voyage"]["disembarkation_schedule"]["milestones"]
    days = [int(m["voyage_day"]) for m in milestones]
    assert days == [16, 28, 30, 31, 32]
    assert updated["scenario_schedule"]["protocols"][0]["end_day"] == DP_FEB19_21_DISEMBARKATION_DAY_END == 34
    for m in DP_FEB19_21_DISEMBARKATION_MILESTONES:
        assert int(m["aboard_ex_index"]) > 1045  # leaves full crew complement aboard

    resolved = resolve_scenario_schedule(
        {
            "scenario_schedule": {
                "dp_feb19_21_disembarkation": True,
                "protocols": [
                    {
                        "protocol_id": DP_DEDICATED_QUARANTINE_PROTOCOL_ID,
                        "start_day": 16,
                        "end_day": 30,
                        "start_hour_of_day": 7,
                    },
                ],
            },
        },
    )
    assert len(resolved.entries) == 1
    assert resolved.entries[0].end_day == DP_FEB19_21_DISEMBARKATION_DAY_END == 34

    # Verify build_v6_run_spec wires Arm 1b disembarkation + Day-34 SOP continuity end-to-end
    spec_1b = build_v6_run_spec(3160.0, 20200401, arm_id="arm_1b_dp_seam")
    spec_days = [
        int(m["voyage_day"])
        for m in spec_1b["config_overrides"]["voyage"]["disembarkation_schedule"]["milestones"]
    ]
    assert spec_days == [16, 25, 28, 30, 31, 32]
    assert "voyage_overrides" not in spec_1b
    protos = spec_1b["config_overrides"]["scenario_schedule"]["protocols"]
    deddept = [p for p in protos if p["protocol_id"] == DP_DEDICATED_QUARANTINE_PROTOCOL_ID]
    assert len(deddept) == 1
    assert deddept[0]["end_day"] == 34
    assert spec_1b["config_overrides"]["syndromic"]["dp_pass1_never_swabbed_only"] is True
    for arm_id in ("arm_0_control", "arm_1b_dp_seam", "arm_2_ct_pcr_tail", "arm_3_puhach_corr"):
        spec = build_v6_run_spec(3160.0, 20200401, arm_id=arm_id)
        assert "subclinical_predicate_mode" not in spec["config_overrides"]["syndromic"]


# ── Arm 2: Ct-coupled probit repeat PCR + Cevik/Fontana post-Day-21 tail ──


def test_arm2_ct_coupled_probit_marginal_expectation_and_low_peak_fn_lock() -> None:
    rng = np.random.default_rng(20200401)
    zs = rng.standard_normal(50_000)
    probs = [ct_coupled_probit_host_probability(0.80, float(z)) for z in zs]
    mean_p = float(np.mean(probs))
    fn_lock_share = float(np.mean(np.asarray(probs) < 0.05))
    # Exact marginal calibration E[p_host] == s = 0.80
    assert abs(mean_p - 0.80) < 0.005
    # Peak-day permanent FN lock strictly <= 10% (analytically ~2.9e-6 << 0.10)
    assert fn_lock_share <= 0.10
    assert fn_lock_share < 0.001

    # SyndromicParams default retains legacy 0.825 for backward compatibility
    assert SyndromicParams().serial_swab_icc == pytest.approx(0.825)
    syn = SyndromicSurveillance(
        pcr_sensitivity_mode="ct_coupled_probit",
        pcr_ct_coupled=True,
        post_day21_rna_clearance_tail=True,
    )
    assert syn.pcr_sensitivity_mode == "ct_coupled_probit"
    assert syn.pcr_ct_coupled is True
    assert syn.post_day21_rna_clearance_tail is True


def test_arm2_post_day21_rna_clearance_tail_smooth_cevik_fontana() -> None:
    clock = SimClock(1.0)
    model = {
        "detectable_duration_days": 21,
        "sensitivity_by_day": [0.80 if d == 8 else 0.34 for d in range(22)],
    }
    # Legacy sharp cliff at Day 22
    assert assay_sensitivity_at_age(model, {"time_infected": 21 * clock.epochs_per_day}, clock) == pytest.approx(0.34)
    assert assay_sensitivity_at_age(model, {"time_infected": 22 * clock.epochs_per_day}, clock) == pytest.approx(0.0)

    # Arm 2 smooth tail: monotonic decay, no >0.15 cliff, <0.02 by Day 35, 0 after Day 35
    s21 = evaluate_assay_sensitivity(model, 21, post_day21_rna_clearance_tail=True)
    s22 = evaluate_assay_sensitivity(model, 22, post_day21_rna_clearance_tail=True)
    s25 = evaluate_assay_sensitivity(model, 25, post_day21_rna_clearance_tail=True)
    s35 = evaluate_assay_sensitivity(model, POST_DAY21_RNA_CUTOFF_DAYS, post_day21_rna_clearance_tail=True)
    s36 = evaluate_assay_sensitivity(model, POST_DAY21_RNA_CUTOFF_DAYS + 1, post_day21_rna_clearance_tail=True)
    assert math.isclose(s21, 0.34, abs_tol=1e-9)
    assert s21 > s22 > s25 > s35 > 0.0
    assert (s21 - s22) < 0.15
    assert s35 < 0.02
    assert s36 == pytest.approx(0.0)


# ── Arm 3: Puhach 2022 gamma=0.2403 + within_host_correlation=0.5 ─────────


def test_arm3_puhach_viable_burst_scaling_and_run_spec_wiring() -> None:
    spec = build_v6_run_spec(3160.0, 20200401, arm_id="arm_3_puhach_corr")
    es = spec["pathogen_overrides"]["sars_cov2_resp"]["emission_shape"]
    summary = resolve_viable_burst_summary(es)
    assert math.isclose(summary["puhach_viable_exponent"], PUHACH_2022_VIABLE_EXPONENT, abs_tol=1e-6)
    assert math.isclose(summary["within_host_correlation"], PUHACH_WITHIN_HOST_CORRELATION, abs_tol=1e-6)
    # Compresses 122.86x RNA burst to ~3.18x viable burst, preserving E[B] == 1.0
    assert 3.0 < summary["effective_burst_to_baseline_ratio"] < 3.4
    assert summary["non_burst_baseline"] > 0.85
    assert math.isclose(summary["expected_burst_multiplier"], 1.0, abs_tol=1e-9)


# ── Arm 0: Paired CRN + Live ADV-123 Telemetry + Zero-Epoch Real Run ──────


def test_arm0_paired_crn_seeding_and_stratum_qualified_filenames() -> None:
    plan = build_paired_crn_seed_plan(n_pairs=3, seed_base=20200401)
    assert len(plan) == 6
    assert plan[0]["biology_seed"] == plan[1]["biology_seed"] == 20200401
    assert {plan[0]["prestratified_kagoshima_stratum"], plan[1]["prestratified_kagoshima_stratum"]} == {
        "ashore",
        "aboard",
    }
    assert cell_artifact_name("arm_0_control", 3160.0, 20200401, kagoshima_stratum="ashore") == (
        "cell_arm_0_control_t3160_ashore_20200401.json"
    )
    assert cell_artifact_name("arm_0_control", 3160.0, 20200401) == "cell_arm_0_control_t3160_20200401.json"

    def _mock_runner(theta: float, seed: int, arm_id: str, kagoshima_stratum: str = "ashore") -> dict[str, Any]:
        return {
            "kagoshima_index_ashore": kagoshima_stratum == "ashore",
            "is_founder": True,
            "observables": {"recorded_onsets": 12},
        }

    cohort = run_paired_crn_seeding(
        theta=3160.0,
        cell_runner=_mock_runner,
        arm_id="arm_0_control",
        n_pairs=4,
        founder_quota_min=4,
        seed_base=20200401,
    )
    assert cohort["crn_paired"] is True
    assert cohort["n_seeds_run"] == 8
    assert cohort["n_unique_biology_seeds"] == 4
    assert cohort["pair_stratification_verified"] is True
    assert cohort["kagoshima_balance_met"] is True


def test_arm0_real_zero_epoch_cell_emits_adv123_telemetry() -> None:
    payload = run_v6_single_cell(
        3160.0,
        20200401,
        arm_id="arm_0_control",
        kagoshima_stratum="ashore",
        num_epochs=0,
    )
    assert payload["arm_id"] == "arm_0_control"
    assert payload["biology_seed"] == 20200401
    assert payload["crn_paired"] is True
    audit = audit_adv123_cell_telemetry([payload])
    assert audit["complete"] is True, audit
    assert payload["n_hotel_stewards"] > 0
    assert isinstance(payload["service_to_host"], dict)
    assert isinstance(payload["transmission_tree"], list)
    assert isinstance(payload["cabin_roster"], list)
    assert "mizumoto_day31_t4" in payload
    assert payload["mizumoto_day31_t4"]["crew_wave_excluded"] is True
    assert set(payload["arm_controls"]) == set(SHARED_PARAMETER_TOKENS)


# ── DECOMP-02b-v6 Validator, Readout, Holm-Bonferroni & Permutation Tests ─


def test_v6_validator_zero_goalpost_shifts_and_530_cell_manifest() -> None:
    report = verify_all()
    assert report["verified"] is True, report["failures"]
    th = verify_design_thresholds_against_dp_union_04()
    assert th["zero_goalpost_shifts_verified"] is True
    assert th["n_checks"] == 13
    mf = verify_campaign_manifest()
    assert mf["manifest_verified"] is True
    assert mf["counts"] == {
        "n_blocks": 30,
        "primary_cells": 480,
        "sensitivity_cells": 50,
        "total_cells": 530,
    }
    assert DP_TO_GM_TRANSFER_MATRIX["arm_1a_subclinical"] == "ship_agnostic"
    assert DP_TO_GM_TRANSFER_MATRIX["arm_1b_dp_seam"] == "dp_specific_seam"
    assert DP_TO_GM_TRANSFER_MATRIX["arm_2_ct_pcr_tail"] == "ship_agnostic"
    assert DP_TO_GM_TRANSFER_MATRIX["arm_3_puhach_corr"] == "ship_agnostic"


def test_holm_bonferroni_and_permutation_tests() -> None:
    adj = holm_bonferroni_adjust(
        {"arm_1a": 0.005, "arm_1b": 0.02, "arm_2": 0.04, "arm_3": 0.20},
        alpha=0.05,
    )
    assert adj["arm_1a"]["rejected"] is True
    assert math.isclose(adj["arm_1a"]["holm_adjusted_p"], 0.02, abs_tol=1e-9)
    assert adj["arm_1b"]["rejected"] is False  # 0.02 > 0.05 / 3 = 0.01667
    assert adj["arm_2"]["rejected"] is False
    assert adj["arm_3"]["rejected"] is False

    paired = paired_sign_flip_permutation_test([0.12, 0.14, 0.11, 0.15, 0.13, 0.16, 0.12, 0.14])
    assert paired["mode"] == "exact"
    assert paired["p_value"] < 0.01

    ind = independent_seed_permutation_test(
        [0.80, 0.82, 0.81, 0.83, 0.79],
        [0.50, 0.52, 0.51, 0.49, 0.53],
        seeds_a=[1, 2, 3, 4, 5],
        seeds_b=[6, 7, 8, 9, 10],
    )
    assert ind["mode"] == "exact"
    assert ind["seeds_disjoint_verified"] is True
    assert ind["p_value"] < 0.01

    with pytest.raises(ValueError, match="disjoint biology seeds"):
        independent_seed_permutation_test(
            [0.8, 0.9], [0.5, 0.6], seeds_a=[1, 2], seeds_b=[2, 3],
        )


def test_sensitivity_exponential_ar_gate_and_v6_readout() -> None:
    pass_cells = [
        {
            "arm_id": "sens_exponential_dose_response",
            "pre_day16_attack_rate": 0.14,
            "is_founder": True,
            "dose_response_resolved": {"model": "exponential", "k": 1e-6, "match_mode": "n50"},
            "emission_shape": {"model": "daily"},
        },
        {
            "arm_id": "sens_exponential_dose_response",
            "pre_day16_attack_rate": 0.18,
            "is_founder": True,
            "dose_response_resolved": {"model": "exponential", "k": 1e-6, "match_mode": "n50"},
            "emission_shape": {"model": "daily"},
        },
    ]
    res_ok = evaluate_sensitivity_arm_outcomes("sens_exponential_dose_response", pass_cells)
    assert res_ok["exponential_pre_day16_ar_gate"]["gate_ok"] is True

    fail_cells = copy.deepcopy(pass_cells)
    for c in fail_cells:
        c["pre_day16_attack_rate"] = 0.31
    res_fail = evaluate_sensitivity_arm_outcomes("sens_exponential_dose_response", fail_cells)
    assert res_fail["exponential_pre_day16_ar_gate"]["gate_ok"] is False

    t4_clean = audit_mizumoto_day31_t4([
        {"mizumoto_day31_t4": {"through_day": 31, "crew_wave_excluded": True, "t4_asymptomatic_share": 0.47}},
    ])
    assert "in_band" not in t4_clean
    assert t4_clean["pooled_in_band_removed"] is True
    assert t4_clean["boundary_clean"] is True

    t4_dirty = audit_mizumoto_day31_t4([
        {"mizumoto_day31_t4": {"through_day": 34, "crew_wave_excluded": False, "t4_asymptomatic_share": 0.47}},
    ])
    assert t4_dirty["boundary_clean"] is False

    # Smoke-test evaluate_decomp_02b_v6 end-to-end on paired CRN synthetic cells
    synth = []
    for arm_id in FACTORIAL_ARMS:
        for seed in (20200401, 20200402):
            for stratum in ("ashore", "aboard"):
                synth.append({
                    "arm_id": arm_id,
                    "decomp_02b_v6_arm_id": arm_id,
                    "cell": {
                        "theta": 3160.0,
                        "seed": seed,
                        "biology_seed": seed,
                        "arm_id": arm_id,
                        "prestratified_kagoshima_stratum": stratum,
                    },
                    "biology_seed": seed,
                    "prestratified_kagoshima_stratum": stratum,
                    "kagoshima_index_ashore": stratum == "ashore",
                    "is_founder": True,
                    "capture_serial_icc": 0.78 if arm_id != "arm_0_control" else 0.70,
                    "assigned_exempt_share": 0.256,
                    "n_hotel_stewards": 140,
                    "galley_crew_cabin_deliveries": 0,
                    "galley_crew_emesis_cleanups": 0,
                    "closed_deck_workers": 0,
                    "service_to_host": {"acquisitions": 0},
                    "transmission_tree": [],
                    "cabin_roster": [],
                    "mizumoto_day31_t4": {
                        "through_day": 31,
                        "crew_wave_excluded": True,
                        "t4_asymptomatic_share": 0.47,
                    },
                    "execution_provenance": {"instance_type_source": "local_host"},
                })
    readout = evaluate_decomp_02b_v6(synth, founder_min_cells=2)
    assert readout["threshold_verification"]["zero_goalpost_shifts_verified"] is True
    assert readout["adv123_telemetry_audit"]["complete"] is True
    assert readout["t4_mizumoto_day31_audit"]["boundary_clean"] is True
    assert set(readout["dp_to_gm_transfer_matrix"]) == set(FACTORIAL_ARMS)
    assert readout["dp_to_gm_transfer_matrix"]["arm_1a_subclinical"]["eligible_for_gm_transfer"] is True
    assert readout["dp_to_gm_transfer_matrix"]["arm_1b_dp_seam"]["eligible_for_gm_transfer"] is False


# ── Tier 1 + Tier 1.5 Launch Gate Compatibility (with Child 2A-1 tokens) ─


def test_v6_entry_and_tier1_tier15_launch_gate_ready_for_merge(
    tmp_path: Path,
) -> None:
    spec_path = REPO_ROOT / "campaigns/covid/dp_route_decomp_02b_v6/campaign.json"
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    spec["image_digest"] = VALID_DIGEST
    spec["engine_git_sha"] = VALID_SHA

    for block_name in (
        "arm_0_control_t3160_ashore",
        "arm_1a_subclinical_t3160_aboard",
        "arm_1b_dp_seam_t5620_ashore",
        "arm_2_ct_pcr_tail_t3160_ashore",
        "arm_3_puhach_corr_t5620_aboard",
        "sens_exponential_dose_response_t3160_ashore",
    ):
        block = spec["blocks"][block_name]
        cmd, artifact = build_argv(
            SimpleNamespace(block=block_name, platform="diamond_princess"),
            block,
            block["seeds"][0],
            tmp_path,
        )
        assert "campaigns/covid/dp_route_decomp_02b_v6/runner.py" in cmd
        assert artifact.name.startswith("cell_")

        t1 = run_tier1_manifest_gate(
            spec,
            block_name,
            campaign_dir=spec_path.parent,
            repo_root=REPO_ROOT,
        )
        assert t1.passed is True, [(c.name, c.detail) for c in t1.checks if not c.passed]

    # Tier 1.5 anti-cheat gate: run UNMOCKED against merged docs/parameter_provenance_register.md
    registered_tokens = t15_mod.load_registered_parameter_tokens(REPO_ROOT)
    missing_shared = sorted(
        tok for tok in SHARED_PARAMETER_TOKENS if tok.lower() not in registered_tokens
    )
    assert missing_shared == [], f"Unregistered shared tokens: {missing_shared}"
    assert len(spec["blocks"]) == 30
    for block_name in spec["blocks"]:
        t15 = run_tier15_anticheat_gate(
            spec,
            block_name,
            campaign_dir=spec_path.parent,
            repo_root=REPO_ROOT,
        )
        assert t15.passed is True, (
            block_name,
            [(c.name, c.detail) for c in t15.checks if not c.passed],
        )

    with pytest.raises(ValueError, match="Unknown DECOMP-02b-v6 arm_id"):
        resolve_v6_arm_controls("nonexistent_arm")

    assert PRIMARY_THETAS == (3160.0, 5620.0)
    assert len(SENSITIVITY_ARMS) == 5
    assert shutil.which("python3") is not None


# ── PR #1602 Review Findings Regression Tests (1-6) ───────────────────────


def _make_worker_funnel_cell(
    *,
    arm_id: str,
    theta: float,
    seed: int,
    stratum: str,
    confirmed_ex_index: int,
    eligible_ex_index: int,
) -> dict[str, Any]:
    """Build a worker-shaped cell with funnel_hosts and NO precomputed capture_serial_icc."""
    hosts: dict[str, dict[str, Any]] = {
        "0": {"is_seed": True, "infection_day": 0, "confirmed_day": 16},
    }
    for i in range(1, eligible_ex_index + 1):
        hosts[str(i)] = {
            "is_seed": False,
            "infection_day": 10 + (i % 15),
            "confirmed_day": 18 if i <= confirmed_ex_index else None,
        }
    # Late post-Day-29 infection must be excluded from reachable_day_max=29 denominator
    hosts["999"] = {"is_seed": False, "infection_day": 31, "confirmed_day": None}
    return {
        "arm_id": arm_id,
        "decomp_02b_v6_arm_id": arm_id,
        "cell": {
            "theta": theta,
            "seed": seed,
            "biology_seed": seed,
            "arm_id": arm_id,
            "prestratified_kagoshima_stratum": stratum,
        },
        "biology_seed": seed,
        "prestratified_kagoshima_stratum": stratum,
        "kagoshima_index_ashore": stratum == "ashore",
        "is_founder": True,
        "funnel_hosts": hosts,
        "assigned_exempt_share": 0.256,
        "n_hotel_stewards": 140,
        "galley_crew_cabin_deliveries": 0,
        "galley_crew_emesis_cleanups": 0,
        "closed_deck_workers": 0,
        "service_to_host": {"acquisitions": 0},
        "transmission_tree": [],
        "cabin_roster": [],
        "mizumoto_day31_t4": {
            "through_day": 31,
            "crew_wave_excluded": True,
            "t4_asymptomatic_share": 0.47,
        },
        "execution_provenance": {"instance_type_source": "local_host"},
    }


def test_review1_worker_funnel_hosts_capture_extraction() -> None:
    cell = _make_worker_funnel_cell(
        arm_id="arm_1a_subclinical",
        theta=3160.0,
        seed=20200401,
        stratum="ashore",
        confirmed_ex_index=3,
        eligible_ex_index=4,
    )
    assert "capture_serial_icc" not in cell
    assert "cumulative_ever_infected" not in cell
    assert math.isclose(_cell_capture_value(cell) or 0.0, 0.75, abs_tol=1e-9)


def test_review2_paired_arm_vs_control_does_not_double_count_strata() -> None:
    seeds = list(range(20200401, 20200407))  # 6 independent biology seeds -> 12 cells/arm
    ctrl_cells = [
        _make_worker_funnel_cell(
            arm_id="arm_0_control",
            theta=3160.0,
            seed=s,
            stratum=st,
            confirmed_ex_index=6,
            eligible_ex_index=10,
        )
        for s in seeds
        for st in ("ashore", "aboard")
    ]
    arm_cells = [
        _make_worker_funnel_cell(
            arm_id="arm_2_ct_pcr_tail",
            theta=3160.0,
            seed=s,
            stratum=st,
            confirmed_ex_index=8 if st == "ashore" else 9,
            eligible_ex_index=10,
        )
        for s in seeds
        for st in ("ashore", "aboard")
    ]
    deltas = _paired_arm_vs_control_deltas(arm_cells, ctrl_cells)
    assert len(deltas) == len(seeds) == 6
    assert all(math.isclose(d, 0.25, abs_tol=1e-9) for d in deltas)
    perm = paired_sign_flip_permutation_test(deltas)
    assert perm["n_pairs"] == 6
    assert perm["mode"] == "exact"
    assert perm["n_permutations"] == 64


def test_review3_pooled_across_theta_and_independent_seed_permutation_wired() -> None:
    cells: list[dict[str, Any]] = []
    for theta, seed_start in ((3160.0, 20200401), (5620.0, 20200501)):
        for arm_id in FACTORIAL_ARMS:
            for offset in range(4):
                seed = seed_start + offset
                for stratum in ("ashore", "aboard"):
                    if arm_id == "arm_0_control":
                        conf = 5 if theta == 3160.0 else 6
                    elif arm_id == "arm_2_ct_pcr_tail":
                        conf = 8 if theta == 3160.0 else 9
                    else:
                        conf = 7 if theta == 3160.0 else 8
                    cells.append(
                        _make_worker_funnel_cell(
                            arm_id=arm_id,
                            theta=theta,
                            seed=seed,
                            stratum=stratum,
                            confirmed_ex_index=conf,
                            eligible_ex_index=10,
                        ),
                    )
    readout = evaluate_decomp_02b_v6(cells, founder_min_cells=2)
    for t_key in ("3160", "5620"):
        c_arm2 = readout["arm_vs_control_contrasts"][t_key]["arm_2_ct_pcr_tail"]
        assert c_arm2["paired_crn_permutation"]["n_pairs"] == 4
        assert c_arm2["holm_bonferroni"]["family_size"] == 4

    pooled_arm2 = readout["pooled_arm_vs_control_contrasts"]["arm_2_ct_pcr_tail"]
    assert pooled_arm2["thetas_pooled"] == ["3160", "5620"]
    assert pooled_arm2["n_independent_seeds"] == 8
    assert pooled_arm2["paired_crn_permutation"]["n_pairs"] == 8
    assert pooled_arm2["paired_crn_permutation"]["p_value"] < 0.01
    assert pooled_arm2["holm_bonferroni"]["family_size"] == 4
    assert pooled_arm2["holm_bonferroni"]["rejected"] is True

    disjoint = readout["independent_seed_theta_contrasts"]["t3160_vs_t5620"]
    assert set(disjoint) == set(FACTORIAL_ARMS)
    perm_ctrl = disjoint["arm_0_control"]["independent_seed_permutation"]
    assert perm_ctrl["seeds_disjoint_verified"] is True
    assert perm_ctrl["n_a"] == 4
    assert perm_ctrl["n_b"] == 4
    assert perm_ctrl["p_value"] is not None


def test_review4_validator_enforces_24_seed_block_ceiling(tmp_path: Path) -> None:
    camp = json.loads(
        (REPO_ROOT / "campaigns/covid/dp_route_decomp_02b_v6/campaign.json").read_text(encoding="utf-8"),
    )
    bad_camp = copy.deepcopy(camp)
    bad_camp["blocks"]["arm_0_control_t3160_ashore"]["seeds"].append(20200425)
    bad_camp["blocks"]["arm_0_control_t3160_aboard"]["seeds"].append(20200425)
    bad_path = tmp_path / "campaign_25seeds.json"
    bad_path.write_text(json.dumps(bad_camp), encoding="utf-8")
    res = verify_campaign_manifest(campaign_path=bad_path)
    assert res["manifest_verified"] is False
    assert any("24-seed ceiling" in msg for msg in res["failures"]), res["failures"]


def test_review5_service_to_host_telemetry_reads_top_level_route_and_crew_window() -> None:
    sim_stub = SimpleNamespace(
        tx_core=SimpleNamespace(caregiver_telemetry={}),
        engine=SimpleNamespace(
            zones=[SimpleNamespace(zone_id="Z_REST", function="dining_buffet")],
        ),
    )
    worker_out = {
        "during_quarantine_by_route": {"service_to_host": 7, "cabin_air": 3},
        "crew_window": {
            "service_deliveries": 14,
            "service_dose_to_host_delivered": 3.5,
            "service_dose_to_host_credited": 1.25,
            "at_activation": {"working_crew_by_posted_zone": {"Z_REST": 4}},
        },
        "seed_ring": {"aboard_window_acquisitions": 25},
    }
    s2h = _extract_service_to_host_telemetry(sim_stub, worker_out)
    assert s2h["acquisitions"] == 7
    assert s2h["service_deliveries"] == 14
    assert math.isclose(s2h["service_dose_to_host_delivered"], 3.5, abs_tol=1e-9)
    assert math.isclose(s2h["service_dose_to_host_credited"], 1.25, abs_tol=1e-9)

    ledger_stub = SimpleNamespace(crew_window_activation=None)
    assert _compute_closed_deck_workers(sim_stub, worker_out, ledger_stub) == 4


def test_review6_paired_crn_cli_resolves_preregistered_cohort_seeding_and_flags_overrides() -> None:
    design = load_v6_design()
    parser = _build_parser()
    parsed = parser.parse_args(
        ["--mode", "paired_crn", "--theta", "5620", "--arm", "arm_1a_subclinical", "--out", "/tmp/out"],
    )
    assert parsed.seed_base is None
    assert parsed.n_pairs is None

    r3160 = resolve_preregistered_cohort_seeding(design, arm_id="arm_0_control", theta=3160.0)
    assert r3160["seed_base"] == 20200401
    assert r3160["n_pairs"] == 24
    assert r3160["preregistered_cohort_seeding"] is True
    assert r3160["custom_seeding_override"] is False

    r5620 = resolve_preregistered_cohort_seeding(design, arm_id="arm_1a_subclinical", theta=5620.0)
    assert r5620["seed_base"] == 20200501
    assert r5620["n_pairs"] == 24
    assert r5620["preregistered_cohort_seeding"] is True
    assert r5620["custom_seeding_override"] is False

    rsens = resolve_preregistered_cohort_seeding(
        design, arm_id="sens_exponential_dose_response", theta=3160.0,
    )
    assert rsens["seed_base"] == 20200601
    assert rsens["n_pairs"] == 5
    assert rsens["preregistered_cohort_seeding"] is True
    assert rsens["custom_seeding_override"] is False

    rcustom = resolve_preregistered_cohort_seeding(
        design, arm_id="arm_0_control", theta=3160.0, seed_base=999001, n_pairs=3,
    )
    assert rcustom["seed_base"] == 999001
    assert rcustom["n_pairs"] == 3
    assert rcustom["preregistered_cohort_seeding"] is False
    assert rcustom["custom_seeding_override"] is True
    assert rcustom["custom_override_fields"] == ["seed_base", "n_pairs"]

    with pytest.raises(ValueError, match="No pre-registered biology seed pool"):
        resolve_preregistered_cohort_seeding(design, arm_id="arm_0_control", theta=9999.0)


# ── SonarCloud Quality Gate Branch & CLI Coverage Tests ───────────────────


def test_coverage_syndromic_ct_probit_tails_and_host_latent_coupling() -> None:
    assert ct_coupled_probit_host_probability(0.0, 0.5) == pytest.approx(0.0)
    assert ct_coupled_probit_host_probability(1.0, -0.5) == pytest.approx(1.0)
    assert math.isclose(
        ct_coupled_probit_host_probability(0.65, 1.2, rho_ct=0.0), 0.65, abs_tol=1e-9,
    )
    p_low = ct_coupled_probit_host_probability(0.01, 0.0)
    p_high = ct_coupled_probit_host_probability(0.99, 0.0)
    assert 0.0 < p_low < 0.05
    assert 0.95 < p_high < 1.0

    params = SyndromicParams(
        pcr_sensitivity_mode="ct_coupled_probit",
        pcr_ct_coupled=True,
        post_day21_rna_clearance_tail=True,
        subclinical_predicate_mode="clinical_only",
        dp_pass1_never_swabbed_only=True,
    )
    syn = SyndromicSurveillance(params, rng=np.random.default_rng(123))
    assert syn._ct_coupled_host_probability(0.0, {}, None) == pytest.approx(0.0)
    assert syn._ct_coupled_host_probability(1.0, {}, None) == pytest.approx(1.0)
    p_occ = syn._ct_coupled_host_probability(
        0.8, {"emission_shape_occurrence": [0.15]}, ("sars_cov2_resp", 1),
    )
    assert 0.0 < p_occ < 1.0
    p_anon = syn._ct_coupled_host_probability(0.8, {}, None)
    assert 0.0 < p_anon < 1.0
    p_cached_1 = syn._ct_coupled_host_probability(0.8, {}, ("sars_cov2_resp", 99))
    p_cached_2 = syn._ct_coupled_host_probability(0.8, {}, ("sars_cov2_resp", 99))
    assert math.isclose(p_cached_1, p_cached_2, abs_tol=1e-12)

    t4 = mizumoto_day31_t4_summary(
        [
            {"day": 18, "wave": None, "positive": False, "currently_symptomatic_at_specimen": False},
            {"day": 25, "wave": None, "positive": True, "currently_symptomatic_at_specimen": False, "subclinical_at_specimen": True},
            {"day": 32, "wave": None, "positive": True, "currently_symptomatic_at_specimen": True},
        ],
        through_day=31,
    )
    assert t4["positive_specimens"] == 1
    assert t4["excluded_post_day31_positives"] == 1


def test_coverage_v6_runner_readout_validator_clis_and_edge_branches(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from campaigns.covid.dp_route_decomp_02b_v6 import readout as v6_readout
    from campaigns.covid.dp_route_decomp_02b_v6 import runner as v6_runner
    from campaigns.covid.dp_route_decomp_02b_v6 import validator as v6_validator

    # resolve_v6_arm_controls on sensitivity arm + explicit controls
    base_arm, ctrl = resolve_v6_arm_controls(
        "sens_day7_viable_cutoff", {"subclinical_predicate_mode": "clinical_only"},
    )
    assert base_arm == "sens_day7_viable_cutoff"
    assert ctrl["subclinical_predicate_mode"] == "clinical_only"

    # Mock run_v6_single_cell so runner CLI single + paired_crn execute fast
    def _fake_single(
        theta: float,
        seed: int,
        *,
        arm_id: str = "arm_0_control",
        kagoshima_stratum: str = "ashore",
        **_kwargs: Any,
    ) -> dict[str, Any]:
        return _make_worker_funnel_cell(
            arm_id=arm_id,
            theta=theta,
            seed=seed,
            stratum=kagoshima_stratum,
            confirmed_ex_index=7,
            eligible_ex_index=10,
        )

    monkeypatch.setattr(v6_runner, "run_v6_single_cell", _fake_single)
    single_out = tmp_path / "single"
    rc_single = v6_runner.main([
        "--mode", "single",
        "--theta", "3160",
        "--arm", "arm_2_ct_pcr_tail",
        "--seed", "20200401",
        "--kagoshima-stratum", "aboard",
        "--subclinical-predicate-mode", "clinical_only",
        "--dp-pass1-never-swabbed-only",
        "--dp-feb19-21-disembarkation",
        "--pcr-sensitivity-mode", "ct_coupled_probit",
        "--pcr-ct-coupled",
        "--post-day21-rna-clearance-tail",
        "--puhach-viable-exponent", "0.2403",
        "--within-host-correlation", "0.5",
        "--out", str(single_out),
    ])
    assert rc_single == 0
    assert list(single_out.glob("cell_*.json"))

    paired_out = tmp_path / "paired"
    rc_paired = v6_runner.main([
        "--mode", "paired_crn",
        "--theta", "5620",
        "--arm", "arm_0_control",
        "--n-pairs", "2",
        "--out", str(paired_out),
    ])
    assert rc_paired == 0
    summary = json.loads((paired_out / "cohort_arm_0_control_t5620.json").read_text(encoding="utf-8"))
    assert summary["seeding_resolution"]["seed_base"] == 20200501
    assert summary["seeding_resolution"]["custom_seeding_override"] is True

    # Readout CLI + MC & empty branches
    ro_out = tmp_path / "readout.json"
    rc_ro = v6_readout.main(["--cells-dir", str(paired_out), "--out", str(ro_out), "--founder-min-cells", "2"])
    assert rc_ro == 0
    assert ro_out.exists()

    with pytest.raises(ValueError, match="alpha"):
        holm_bonferroni_adjust({"a": 0.01}, alpha=1.5)
    adj_none = holm_bonferroni_adjust({"a": 0.01, "b": None}, alpha=0.05)
    assert adj_none["b"]["holm_adjusted_p"] is None
    assert paired_sign_flip_permutation_test([])["mode"] == "empty"
    mc_paired = paired_sign_flip_permutation_test([0.1] * 16, n_permutations=200)
    assert mc_paired["mode"] == "monte_carlo"
    assert independent_seed_permutation_test([], [1.0])["mode"] == "empty"
    mc_ind = independent_seed_permutation_test(
        [0.8] * 8, [0.5] * 8, seeds_a=list(range(8)), seeds_b=list(range(8, 16)), n_permutations=100,
    )
    assert mc_ind["mode"] == "monte_carlo"
    assert math.isclose(
        v6_readout._cell_pre_day16_ar({"infections_before_quarantine": 100, "aboard_total": 1000}) or 0.0,
        0.1,
        abs_tol=1e-9,
    )
    assert v6_readout._cell_pre_day16_ar({}) is None
    assert v6_readout._cell_is_founder({"seed_ring": {"aboard_window_acquisitions": 12}}) is True
    assert v6_readout._cell_is_founder({"cumulative_ever_infected": 15}) is True
    assert v6_readout._cell_is_founder({}) is False

    # Validator CLI + negative-branch checks
    assert v6_validator.main([]) == 0
    bad_design = json.loads(
        (REPO_ROOT / "campaigns/covid/dp_route_decomp_02b_v6/design.json").read_text(encoding="utf-8"),
    )
    bad_design["zero_goalpost_shift_thresholds"]["capture_serial_icc_floor"] = 0.50
    bad_design["zero_goalpost_shift_thresholds"]["t4_through_day_max"] = 34
    bad_design["zero_goalpost_shift_thresholds"]["sens_exponential_pre_day16_ar_max"] = 0.50
    bad_design["anti_tuning_bans"]["ban_day34_crew_wave_in_t4"] = False
    bad_design["anti_tuning_bans"]["primary_reporting_lag_days"] = 1
    bad_design["anti_tuning_bans"]["index_onset_day_locked"] = 5.0
    bad_design["thetas"] = [3160.0]
    bad_design["shared_parameter_tokens"] = ["only_one"]
    bad_design["dp_to_gm_transfer_matrix"]["arm_1b_dp_seam"]["transfers_to_external_validation"] = True
    bad_d_path = tmp_path / "bad_design.json"
    bad_d_path.write_text(json.dumps(bad_design), encoding="utf-8")
    th_bad = verify_design_thresholds_against_dp_union_04(bad_d_path)
    assert th_bad["zero_goalpost_shifts_verified"] is False
    assert len(th_bad["failures"]) >= 5

    bad_camp = json.loads(
        (REPO_ROOT / "campaigns/covid/dp_route_decomp_02b_v6/campaign.json").read_text(encoding="utf-8"),
    )
    bad_camp["firewall"]["gm_blind_val_02_sealed"] = False
    bad_camp["firewall"]["theta_selection_performed"] = True
    bad_camp["firewall"]["forbidden_targets"] = ["covid.H5"]
    bad_camp["blocks"]["arm_0_control_t5620_ashore"]["seeds"][0] = 20200401
    bad_camp["blocks"]["arm_0_control_t5620_aboard"]["seeds"][0] = 20200401
    bad_c_path = tmp_path / "bad_camp.json"
    bad_c_path.write_text(json.dumps(bad_camp), encoding="utf-8")
    mf_bad = verify_campaign_manifest(bad_c_path, bad_d_path)
    assert mf_bad["manifest_verified"] is False
    assert len(mf_bad["failures"]) >= 6


def test_coverage_dp_union_04_controls_and_schedule_and_policy_branches() -> None:
    from campaigns.covid.dp_union_04 import runner as u4_runner
    from crusher_labs.testing_campaign import TestingCampaignPolicy, _is_symptomatic
    from engines.scenario_schedule import _feb19_21_continuity_enabled

    ns = SimpleNamespace(
        subclinical_predicate_mode="clinical_only",
        dp_pass1_never_swabbed_only=True,
        dp_feb19_21_disembarkation=True,
        pcr_sensitivity_mode="ct_coupled_probit",
        pcr_ct_coupled=True,
        post_day21_rna_clearance_tail=True,
        puhach_viable_exponent=0.2403,
        within_host_correlation=0.5,
    )
    ctrl = u4_runner._arm_controls_from_args(ns)
    assert set(ctrl) == set(SHARED_PARAMETER_TOKENS)
    with pytest.raises(ValueError, match="Unknown arm_controls"):
        u4_runner.apply_arm_controls_to_run_spec({}, {}, 3160.0, {"bogus_key": 1})
    with pytest.raises(ValueError, match="n_pairs"):
        build_paired_crn_seed_plan(n_pairs=0)

    # scenario_schedule continuity branches + enabled=False
    assert _feb19_21_continuity_enabled(None) is False
    assert _feb19_21_continuity_enabled({"dp_feb19_21_disembarkation": True}) is True
    assert _feb19_21_continuity_enabled({"voyage": {"dp_feb19_21_disembarkation": True}}) is True
    assert _feb19_21_continuity_enabled(
        {"voyage": {"disembarkation_schedule": {"dp_feb19_21_disembarkation": True}}},
    ) is True
    raw_cfg = {"voyage": "not-a-dict"}
    assert apply_dp_feb19_21_disembarkation_schedule(raw_cfg, enabled=False) == raw_cfg
    repaired = apply_dp_feb19_21_disembarkation_schedule({"voyage": "bad"}, enabled=True)
    assert repaired["voyage"]["dp_feb19_21_disembarkation"] is True

    # TestingCampaignPolicy + _is_symptomatic clinical_only edge branches
    pol = TestingCampaignPolicy(subclinical_predicate_mode="clinical_only", dp_pass1_never_swabbed_only=True)
    assert pol.dp_pass1_never_swabbed_only is True
    assert _is_symptomatic(
        {"pathogen_infections": {"sars_cov2_resp": {"illness": "ASYMPTOMATIC"}}},
        subclinical_predicate_mode="clinical_only",
        pathogen_id="sars_cov2_resp",
    ) is False
    assert _is_symptomatic(
        {"symptom_presentation": {"symptomatic": False}},
        subclinical_predicate_mode="clinical_only",
    ) is False
    assert _is_symptomatic({}, subclinical_predicate_mode="clinical_only") is False


def test_dp_union_04_readout_handles_v6_live_runner_service_to_host_cell_shape() -> None:
    """PR #1600 readout + PR #1602 runner interoperability for dict & scalar service_to_host."""
    from campaigns.covid.dp_union_04.readout import (
        _extract_service_to_host_events,
        aggregate_operational_network_telemetry,
        evaluate_rung,
    )
    from campaigns.covid.dp_union_04.runner import _attach_adv123_telemetry

    # Scalar and dict extraction cases
    assert _extract_service_to_host_events({"service_to_host": 4}) == 4
    assert _extract_service_to_host_events({"service_to_host": {"acquisitions": 6}}) == 6
    assert (
        _extract_service_to_host_events(
            {"service_to_host": {"during_quarantine_acquisitions": 3}},
        )
        == 3
    )
    assert _extract_service_to_host_events({"service_to_host": {"events": 2}}) == 2
    assert (
        _extract_service_to_host_events({"service_to_host": {"total_acquisitions": 5}})
        == 5
    )
    assert _extract_service_to_host_events({"service_to_host": {}}) is None
    assert (
        _extract_service_to_host_events(
            {
                "during_quarantine_by_route": {"service_to_host": 9},
                "service_to_host": {"acquisitions": 1},
            },
        )
        == 9
    )

    # Live runner payload produced by _attach_adv123_telemetry
    sim_stub = SimpleNamespace(
        tx_core=SimpleNamespace(
            caregiver_telemetry={
                "galley_crew_cabin_deliveries": 0,
                "galley_crew_emesis_cleanups": 0,
                "service_deliveries": 14,
                "service_dose_to_host_delivered": 2.5,
                "service_dose_to_host_credited": 1.25,
            },
            passive_transmission_tree=[
                {"source_agent_id": "A1", "target_agent_id": "A2", "day": 17.0, "route": "service_to_host"},
            ],
            cabin_roster=lambda: [
                {"agent_id": "S1", "cabin_id": "C1", "role": "crew"},
                {"agent_id": "P1", "cabin_id": "P101", "role": "passenger"},
            ],
        ),
        engine=SimpleNamespace(
            agents=[
                SimpleNamespace(agent_id="S1", agent_class="Hotel_Steward", cabin_id="C1", role="crew"),
                SimpleNamespace(agent_id="P1", agent_class="Passenger", cabin_id="P101", role="passenger"),
            ],
            zones={},
        ),
    )
    ledger_stub = SimpleNamespace(crew_window_snapshot=lambda: {})
    live_cell: dict[str, Any] = {
        "seed": 20200401,
        "theta_bio": 3160.0,
        "index_seeding_mode": "ashore",
        "index_seeding_stratum": "ashore",
        "attack_rate": 0.19,
        "cumulative_ever_infected": 712,
        "aboard_total": 3711,
        "infections_total": 712,
        "during_quarantine_by_route": {"service_to_host": 4, "cabin_air": 12},
        "seed_ring": {
            "aboard_window_acquisitions": 80,
            "during": {"passengers": 240, "crew": 60},
        },
        "before_share_lag_0d": 0.18,
        "funnel_hosts": {
            "serial_icc_capture": 0.72,
            "capture_serial_icc": 0.72,
        },
        "crew_exemption_window_share": 0.25,
        "mizumoto_day31_t4": {"asymptomatic_share": 0.47, "through_day": 31},
    }
    _attach_adv123_telemetry(sim_stub, live_cell, ledger_stub)
    assert isinstance(live_cell["service_to_host"], dict)
    assert live_cell["service_to_host"]["acquisitions"] == 4

    # Also include a second cell with no top-level route dict so readout extracts from dict service_to_host
    dict_only_cell = dict(live_cell)
    dict_only_cell.pop("during_quarantine_by_route")
    dict_only_cell["seed"] = 20200402
    dict_only_cell["service_to_host"] = {
        "acquisitions": 3,
        "service_deliveries": 10,
        "service_dose_to_host_delivered": 1.5,
        "service_dose_to_host_credited": 0.75,
    }

    agg = aggregate_operational_network_telemetry([live_cell, dict_only_cell])
    assert agg["n_cells"] == 2
    assert agg["service_to_host"] == 7
    assert agg["closed_deck_workers"] == 0
    assert agg["adv078_steward_galley"]["service_deliveries_total"] == 24
    assert agg["adv078_steward_galley"]["zero_galley_incursion"] is True
    assert agg["adv060_confinement_service"]["service_to_host_total"] == 7
    assert agg["adv060_confinement_service"]["service_dose_to_host_delivered_total"] == pytest.approx(4.0)
    assert agg["adv060_confinement_service"]["service_dose_to_host_credited_total"] == pytest.approx(2.0)
    assert agg["adv036_network_roster"]["complete"] is True

    rung_eval = evaluate_rung(3160.0, [live_cell, dict_only_cell])
    assert rung_eval["operational_network_telemetry"]["service_to_host"] == 7


def test_syndromic_reported_backlog_clinical_only_excludes_subclinical_without_attribute_error() -> None:
    """Arm 1a regression: _reported_symptomatic_ids_for_campaign uses _pathogen_presentation and filters subclinical."""
    from crusher_labs.modalities.syndromic import SyndromicParams, SyndromicSurveillance
    from engines.sim_clock import SimClock

    profiles = {
        "sars_cov2_resp": {
            "severity_model": {
                "states": ["subclinical", "mild", "moderate", "severe"],
            },
            "observation_model": {
                "syndrome_case_eligibility_by_severity": [0.0, 1.0, 1.0, 1.0],
            },
        }
    }
    clock = SimClock()

    syn_clin = SyndromicSurveillance(
        SyndromicParams(
            subclinical_predicate_mode="clinical_only",
            symptom_severity_profiles=profiles,
        ),
        clock=clock,
    )
    agents = [
        {
            "agent_id": 101,
            "symptom_presentation": "symptomatic",
            "compliance_status": "compliant",
            "pathogen_infections": {
                "sars_cov2_resp": {
                    "illness": "SYMPTOMATIC",
                    "symptom_severity": "mild",
                    "infection_epoch": 10,
                    "episode": 1,
                }
            },
        },
        {
            "agent_id": 102,
            "symptom_presentation": "symptomatic",
            "compliance_status": "compliant",
            "pathogen_infections": {
                "sars_cov2_resp": {
                    "illness": "SYMPTOMATIC",
                    "symptom_severity": "subclinical",
                    "infection_epoch": 12,
                    "episode": 1,
                }
            },
        },
        {
            "agent_id": 103,
            "symptom_presentation": "asymptomatic",
            "compliance_status": "compliant",
            "pathogen_infections": {
                "sars_cov2_resp": {
                    "illness": "RECOVERED",
                    "symptom_severity": "subclinical",
                    "infection_epoch": 5,
                    "episode": 1,
                }
            },
        },
        {
            "agent_id": 104,
            "symptom_presentation": "symptomatic",
            "compliance_status": "compliant",
            "pathogen_infections": {},
        },
    ]
    for a in agents:
        syn_clin._presentation_onset_epoch[a["agent_id"]] = 20
        syn_clin._record_pathogen_presentations(a["agent_id"], a, 24)

    # Only clinical host 101 was memoized in _pathogen_presentation; subclinical 102/103 skipped.
    assert ("sars_cov2_resp", 101) in syn_clin._pathogen_presentation
    assert ("sars_cov2_resp", 102) not in syn_clin._pathogen_presentation

    reported = syn_clin._reported_symptomatic_ids_for_campaign("sars_cov2_resp", agents)
    assert reported == {101, 104}

    # Calling without agents must still avoid AttributeError
    reported_no_agents = syn_clin._reported_symptomatic_ids_for_campaign("sars_cov2_resp")
    assert 101 in reported_no_agents

    # Legacy mode preserves exact existing backlog behavior (0% drift on non-Arm-1a arms)
    syn_legacy = SyndromicSurveillance(
        SyndromicParams(
            subclinical_predicate_mode="legacy",
            symptom_severity_profiles=profiles,
        ),
        clock=clock,
    )
    for a in agents:
        syn_legacy._presentation_onset_epoch[a["agent_id"]] = 20
    assert syn_legacy._reported_symptomatic_ids_for_campaign("sars_cov2_resp", agents) == {101, 102, 103, 104}

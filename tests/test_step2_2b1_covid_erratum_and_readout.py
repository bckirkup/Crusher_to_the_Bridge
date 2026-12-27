"""Step 2 Track B (Child 2B-1) tests: ADV-122 erratum + ADV-123 readout & match_mode="n50"."""

from __future__ import annotations

import importlib.util
import inspect
import json
import math
from pathlib import Path
from typing import Any

import pytest

from campaigns.covid.dp_route_decomp_02b_v5.readout import evaluate_decomp_02b_v5
from campaigns.covid.dp_union_04.readout import (
    PRIMARY_ARM_ID,
    _is_extinct_cell,
    aggregate_operational_network_telemetry,
    audit_sensitivity_arm_evidence,
    evaluate_dp_union_04,
    summarize_epidemic_outcomes,
)
from campaigns.covid.dp_union_04.runner import SENSITIVITY_ARMS, run_single_cell
from picard_framework.covid_theta_fit import (
    davies_flat_adult_susceptibility_overrides,
    exponential_dose_response_overrides,
    load_covid_profile,
    puhach_correlated_emission_overrides,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
ERRATUM_DIR = REPO_ROOT / "docs" / "covid" / "dp_route_decomp_02b_v5_root_cause"


def _load_verify_erratum_module() -> Any:
    mod_path = ERRATUM_DIR / "verify_erratum.py"
    spec = importlib.util.spec_from_file_location("verify_erratum_2b1", mod_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _make_synthetic_cell(
    *,
    arm_id: str,
    theta: float,
    seed: int,
    infections_total: int = 320,
    aboard_total: int = 3711,
    pre_day16_attack_rate: float = 0.045,
    capture_serial_icc: float = 0.68,
    realized_exempt_share: float = 0.256,
    assigned_exempt_share: float = 0.256,
    kagoshima_ashore: bool = False,
    emission_shape: dict[str, Any] | None = None,
    dose_response_resolved: dict[str, Any] | None = None,
    working_by_zone: dict[str, int] | None = None,
    service_to_host: int = 4,
    galley_deliveries: int = 0,
    galley_cleanups: int = 0,
    n_hotel_stewards: int = 260,
    n_tree_edges: int = 12,
    n_roster: int = 3711,
) -> dict[str, Any]:
    tree = [
        {
            "epoch": 24 + i,
            "source_agent_id": 100 + i,
            "target_agent_id": 500 + i,
            "dominant_pathway": "droplet",
            "zone": "MainDining",
            "generation": 1,
            "emitter_class": "passenger",
        }
        for i in range(n_tree_edges)
    ]
    roster = [
        {
            "agent_id": i,
            "role": "passenger" if i < 2666 else "crew",
            "home_zone": f"CABIN_{i % 500}",
            "cabin_id": f"CABIN_{i % 500}",
        }
        for i in range(n_roster)
    ]
    return {
        "cell": {"theta": theta, "seed": seed, "arm_id": arm_id},
        "dp_union_04_arm_id": arm_id,
        "arm_id": arm_id,
        "aboard_total": aboard_total,
        "infections_total": infections_total,
        "attack_rate": infections_total / aboard_total,
        "aboard_window_acquisitions": max(infections_total - 1, 0),
        "infections_before_quarantine": int(round(pre_day16_attack_rate * aboard_total)),
        "pre_day16_attack_rate": pre_day16_attack_rate,
        "lab_confirmed_total": int(round(infections_total * capture_serial_icc)),
        "capture_serial_icc": capture_serial_icc,
        "before_share": 0.18,
        "during_passenger": 240,
        "during_crew": 55,
        "ignition_day_50": 7.0,
        "kagoshima_index_ashore": kagoshima_ashore,
        "has_observation_provenance": True,
        "has_reach_provenance": True,
        "exposure_cap_status": {"effective": True},
        "execution_provenance": {
            "instance_type": "c7i.8xlarge",
            "instance_type_source": "imds_v2",
        },
        "covid_t4": {"positive_specimens": 200, "currently_symptomatic": 106},
        "effective_susceptibility": {
            "n_pax": 2666,
            "n_crew": 1045,
            "n_ship": 3711,
            "mean_susceptibility_pax": 1.0,
            "mean_susceptibility_crew": 1.0,
            "mean_susceptibility_ship": 1.0,
            "theta": theta,
            "effective_theta_ship": theta,
        },
        "during_quarantine_by_route": {
            "droplet": 80,
            "hvac_airborne": 20,
            "service_to_host": service_to_host,
        },
        "crew_window": {
            "at_activation": {
                "total_crew": 1045,
                "working_crew_count": int(round(realized_exempt_share * 1045)),
                "realized_exempt_share": realized_exempt_share,
                "assigned_exempt_crew_count": int(round(assigned_exempt_share * 1045)),
                "assigned_exempt_share": assigned_exempt_share,
                "working_crew_by_posted_zone": working_by_zone or {"Bridge": 15, "MainGalley": 63},
            },
            "service_deliveries": 1400,
            "galley_crew_cabin_deliveries": galley_deliveries,
            "galley_crew_emesis_cleanups": galley_cleanups,
            "n_hotel_stewards": n_hotel_stewards,
            "service_direction": "bidirectional",
            "service_responder_mode": "section_steward",
            "service_dose_to_host_delivered": 12.5,
            "service_dose_to_host_credited": 11.0,
        },
        "n_hotel_stewards": n_hotel_stewards,
        "galley_crew_cabin_deliveries": galley_deliveries,
        "galley_crew_emesis_cleanups": galley_cleanups,
        "passive_transmission_tree": tree,
        "cabin_roster": roster,
        "emission_shape": emission_shape
        or {
            "source_family": "primary_culture_viable_he2020_ferretti2020_hakki2022_killingley2022",
            "daily": [0.1, 0.4, 1.0, 0.8, 0.3],
            "episodic_burst": {"puhach_viable_exponent": 0.2403},
            "within_host_correlation": 0.0,
        },
        "dose_response_resolved": dose_response_resolved
        or {
            "model": "beta_poisson",
            "alpha": 0.18,
            "beta": 58.0,
            "theta": theta,
            "susceptibility_by_age_band": {"0-4": 0.4, "18-24": 0.85, "65-74": 1.35},
        },
    }


def test_adv122_verify_erratum_script_and_exact_kagoshima_stats() -> None:
    """ADV-122: report, README, and fig1 SVG pass programmatic check against frozen design & CSV."""
    mod = _load_verify_erratum_module()
    result = mod.verify_erratum_documents()
    assert result["passed"] is True, f"Erratum verification errors: {result['errors']}"
    assert result["errors"] == []

    # Frozen design threshold check (exact 0.67 floor, never 0.75)
    frozen = result["frozen_thresholds"]
    assert frozen["capture_floor"] == pytest.approx(0.67)
    assert frozen["capture_floor_pct"] == pytest.approx(67.0)

    # Exact programmatic Kagoshima seed-level statistics from wave1_100cells_founder_formation.csv
    kag = result["kagoshima_seed_statistics"]
    assert kag["n_cells"] == 100
    assert kag["n_unique_seeds"] == 20
    assert kag["n_aboard_seeds"] == 10
    assert kag["n_ashore_seeds"] == 10
    assert kag["ever_founder_aboard"] == 5
    assert kag["ever_founder_ashore"] == 5
    assert kag["ever_founder_fisher_p"] == pytest.approx(1.0, abs=1e-9)
    assert kag["exact_permutations_total"] == 184756
    assert kag["exact_permutation_two_sided_p"] == pytest.approx(0.218904934, abs=1e-5)
    assert kag["theta_resid_icc1"] == pytest.approx(0.3429, abs=1e-3)
    assert kag["theta_resid_n_eff"] == pytest.approx(42.17, abs=0.1)

    # Verify DP->GM transfer matrix and anti-tuning guardrails in report
    report_text = (ERRATUM_DIR / "covid_v5_root_cause_report.md").read_text(encoding="utf-8")
    assert "Greg Mortimer" in report_text
    assert "DP -> GM" in report_text or "DP → GM" in report_text
    assert "lag_0d" in report_text
    assert "crew_wave" in report_text
    assert "Pass-1" in report_text


def test_adv123_exponential_dose_response_defaults_to_match_mode_n50() -> None:
    """ADV-123 / ADV-099: covid_theta_fit.exponential_dose_response_overrides defaults to match_mode='n50'."""
    sig = inspect.signature(exponential_dose_response_overrides)
    assert sig.parameters["match_mode"].default == "n50"
    assert sig.parameters["physical_units"].default is True

    profile = load_covid_profile(repo_root=str(REPO_ROOT))
    theta = 3160.0
    ov_default = exponential_dose_response_overrides(profile, theta)
    ov_slope = exponential_dose_response_overrides(profile, theta, match_mode="initial_slope")

    dr_def = ov_default["dose_response"]
    dr_slope = ov_slope["dose_response"]
    assert dr_def["model"] == "exponential"
    assert dr_def["match_mode"] == "n50"

    # Analytical Beta-Poisson N50_eff verification
    src_dr = profile["dose_response"]
    alpha = float(src_dr["alpha"])
    beta = float(src_dr["beta"])
    e_peak = math.pow(10.0, float(profile["emission_shape"]["peak_positive_log10_copies_per_day"]))
    s_bp = (theta / e_peak) * (alpha + beta) / alpha
    expected_n50 = (beta / s_bp) * (math.pow(2.0, 1.0 / alpha) - 1.0)
    expected_k = math.log(2.0) / expected_n50

    assert float(dr_def["n50_effective_copies"]) == pytest.approx(expected_n50, rel=1e-9)
    assert float(dr_def["k"]) == pytest.approx(expected_k, rel=1e-9)
    assert float(dr_slope["k"]) / float(dr_def["k"]) == pytest.approx(11.92, rel=0.02)


def test_adv123_all_five_sensitivity_arms_outcomes_param_audits_and_clause1() -> None:
    """ADV-123: dp_route_decomp_02b_v5 and dp_union_04 readouts surface full outcomes & param audits on 5/5 arms."""
    profile = load_covid_profile(repo_root=str(REPO_ROOT))
    theta = 3160.0

    puhach_ov = puhach_correlated_emission_overrides(profile, theta)
    davies_ov = davies_flat_adult_susceptibility_overrides()
    davies_dr = {"model": "beta_poisson", "alpha": 0.18, "beta": 58.0, "theta": theta, **davies_ov["sars_cov2_resp"]["dose_response"]}
    exp_ov = exponential_dose_response_overrides(profile, theta)

    primary_cells = [
        _make_synthetic_cell(arm_id=PRIMARY_ARM_ID, theta=theta, seed=20200205, kagoshima_ashore=True),
        _make_synthetic_cell(arm_id=PRIMARY_ARM_ID, theta=theta, seed=20200206, kagoshima_ashore=False),
    ]
    sens_cells = [
        _make_synthetic_cell(
            arm_id="sens_puhach_correlated_bursts",
            theta=theta,
            seed=20200301,
            infections_total=280,
            pre_day16_attack_rate=0.038,
            emission_shape=puhach_ov["emission_shape"],
        ),
        _make_synthetic_cell(
            arm_id="sens_davies_flat_adult_susceptibility",
            theta=theta,
            seed=20200302,
            infections_total=310,
            pre_day16_attack_rate=0.042,
            dose_response_resolved=davies_dr,
        ),
        _make_synthetic_cell(
            arm_id="sens_exponential_dose_response",
            theta=theta,
            seed=20200303,
            infections_total=260,
            pre_day16_attack_rate=0.035,
            dose_response_resolved=exp_ov["dose_response"],
        ),
        _make_synthetic_cell(
            arm_id="sens_day7_viable_cutoff",
            theta=theta,
            seed=20200304,
            infections_total=210,
            pre_day16_attack_rate=0.031,
            emission_shape={
                "source_family": "primary_culture_day7_viable_cutoff_adv005",
                "daily": [0.1, 0.5, 1.0, 0.2],
                "within_host_correlation": 0.0,
            },
        ),
        _make_synthetic_cell(
            arm_id="sens_zhou_mask_rna",
            theta=theta,
            seed=20200305,
            infections_total=340,
            pre_day16_attack_rate=0.048,
            emission_shape={
                "source_family": "zhou2023_mask_rna_hakki2022_cevik2020_viable_envelope",
                "daily": [0.1, 0.3, 0.8, 1.0],
                "within_host_correlation": 0.0,
            },
        ),
    ]

    v5_out = evaluate_decomp_02b_v5(primary_cells + sens_cells)
    u4_out = evaluate_dp_union_04({theta: primary_cells + sens_cells}, founder_min_cells=1)

    for label, out in (("v5", v5_out), ("dp_union_04", u4_out)):
        assert set(out["sensitivity_arms"]) == set(SENSITIVITY_ARMS), f"{label} missing sensitivity_arms"
        assert set(out["sensitivity_evidence_audit"]) == set(SENSITIVITY_ARMS)

        for arm_id in SENSITIVITY_ARMS:
            # Per-arm rung summary carries non-null epidemic outcomes & telemetry
            arm_rows = out["sensitivity_arms"][arm_id]
            assert len(arm_rows) == 1
            ep = arm_rows[0]["epidemic_outcomes"]
            assert ep["infections_total_median"] is not None
            assert ep["attack_rate_median"] is not None
            assert ep["pre_day16_attack_rate_median"] is not None
            assert ep["capture_serial_icc_median"] is not None
            assert ep["crew_day16_realized_exempt_share_median"] is not None

            # Sensitivity evidence audit also surfaces epidemic outcomes + ADV-099 Clause 1
            audit = out["sensitivity_evidence_audit"][arm_id]
            assert audit["epidemic_outcomes"]["attack_rate_median"] is not None
            assert audit["adv099_clause1_check"]["pre_day16_ar_lt_25pct"] is True
            assert audit["adv099_clause1_check"]["non_extinct"] is True
            assert audit["adv099_clause1_check"]["pass"] is True

        # Puhach parameter audit
        puhach_audit = out["sensitivity_evidence_audit"]["sens_puhach_correlated_bursts"]
        assert puhach_audit["within_host_correlations"] == [pytest.approx(0.5)]
        assert puhach_audit["puhach_viable_exponents"] == [pytest.approx(0.2403)]

        # Davies flat-adult susceptibility audit
        davies_audit = out["sensitivity_evidence_audit"]["sens_davies_flat_adult_susceptibility"]
        assert davies_audit["n_with_susceptibility_by_age_band"] == 1
        assert davies_audit["adult_susceptibility_flat_unity"] is True
        assert davies_audit["susceptibility_by_age_band_profiles"][0]["65-74"] == pytest.approx(1.0)

        # Non-Davies Ayoub arm is NOT flat unity
        zhou_audit = out["sensitivity_evidence_audit"]["sens_zhou_mask_rna"]
        assert zhou_audit["adult_susceptibility_flat_unity"] is False

        # Exponential match_mode="n50" & ADV-099 Clause 1 audit
        exp_audit = out["sensitivity_evidence_audit"]["sens_exponential_dose_response"]
        assert exp_audit["match_modes"] == ["n50"]
        assert len(exp_audit["k_values"]) == 1
        assert len(exp_audit["n50_effective_copies_values"]) == 1
        assert exp_audit["adv099_clause1_check"]["pass"] is True


def test_adv099_clause1_fails_on_saturated_burnout_or_extinction() -> None:
    """ADV-099 Clause 1 rejects >=25% pre-D16 AR burnout and extinct cells."""
    saturated = _make_synthetic_cell(
        arm_id="sens_exponential_dose_response",
        theta=3160.0,
        seed=1,
        infections_total=3587,
        pre_day16_attack_rate=0.62,
    )
    sat_audit = audit_sensitivity_arm_evidence([saturated], arm_id="sens_exponential_dose_response")
    assert sat_audit["adv099_clause1_check"]["pre_day16_ar_lt_25pct"] is False
    assert sat_audit["adv099_clause1_check"]["non_extinct"] is True
    assert sat_audit["adv099_clause1_check"]["pass"] is False

    extinct = _make_synthetic_cell(
        arm_id="sens_exponential_dose_response",
        theta=3160.0,
        seed=2,
        infections_total=0,
        pre_day16_attack_rate=0.0,
    )
    ext_audit = audit_sensitivity_arm_evidence([extinct], arm_id="sens_exponential_dose_response")
    assert ext_audit["adv099_clause1_check"]["pre_day16_ar_lt_25pct"] is True
    assert ext_audit["adv099_clause1_check"]["non_extinct"] is False
    assert ext_audit["adv099_clause1_check"]["pass"] is False


def test_adv078_adv060_adv036_telemetry_surface_and_closed_deck_detection() -> None:
    """ADV-078/ADV-060/ADV-036 telemetry surfaces accurately and detects closed-deck leaks."""
    dp_layout = json.loads(
        (REPO_ROOT / "data" / "platforms" / "diamond_princess" / "spatial_layout.json").read_text(
            encoding="utf-8",
        ),
    )
    closed_zone_id = next(
        z["id"]
        for z in dp_layout["zones"]
        if str(z.get("zone_function") or z.get("function") or "").strip().lower()
        in {"public_entertainment", "outdoor_recreation", "fitness"}
    )

    clean_cell = _make_synthetic_cell(
        arm_id=PRIMARY_ARM_ID,
        theta=3160.0,
        seed=10,
        working_by_zone={"Bridge": 15, "MainGalley": 63},
        service_to_host=5,
        galley_deliveries=0,
        galley_cleanups=0,
        n_hotel_stewards=260,
        n_tree_edges=15,
        n_roster=3711,
    )
    tel_clean = aggregate_operational_network_telemetry([clean_cell])
    assert tel_clean["n_hotel_stewards"] == pytest.approx(260.0)
    assert tel_clean["galley_crew_cabin_deliveries"] == 0
    assert tel_clean["galley_crew_emesis_cleanups"] == 0
    assert tel_clean["adv078_steward_galley"]["zero_galley_incursion"] is True
    assert tel_clean["closed_deck_workers"] == 0
    assert tel_clean["adv060_confinement_service"]["zero_closed_deck_workers"] is True
    assert tel_clean["service_to_host"] == 5
    assert tel_clean["adv060_confinement_service"]["service_dose_to_host_delivered_total"] == pytest.approx(12.5)
    assert tel_clean["transmission_tree_edges_total"] == 15
    assert tel_clean["cabin_roster_size_median"] == pytest.approx(3711.0)
    assert tel_clean["adv036_network_roster"]["complete"] is True
    assert tel_clean["adv036_network_roster"]["transmission_tree_resolved_source_share"] == pytest.approx(1.0)

    # Leaked closed-deck worker & galley incursion must fail cleanly
    leaked_cell = _make_synthetic_cell(
        arm_id=PRIMARY_ARM_ID,
        theta=3160.0,
        seed=11,
        working_by_zone={"Bridge": 15, closed_zone_id: 7},
        galley_deliveries=3,
    )
    tel_leaked = aggregate_operational_network_telemetry([leaked_cell])
    assert tel_leaked["closed_deck_workers"] == 7
    assert tel_leaked["adv060_confinement_service"]["zero_closed_deck_workers"] is False
    assert tel_leaked["galley_crew_cabin_deliveries"] == 3
    assert tel_leaked["adv078_steward_galley"]["zero_galley_incursion"] is False

    # Missing telemetry stays None (never fabricated as 0)
    bare_tel = aggregate_operational_network_telemetry([{"cell": {"theta": 3160.0, "seed": 12}}])
    assert bare_tel["n_hotel_stewards"] is None
    assert bare_tel["closed_deck_workers"] is None
    assert bare_tel["service_to_host"] is None
    assert bare_tel["transmission_tree_edges_total"] is None
    assert bare_tel["adv036_network_roster"]["complete"] is False


def test_real_engine_1epoch_sensitivity_cells_flow_into_v5_and_dp_union_04_readouts() -> None:
    """Live 1-epoch engine cells for Puhach/Davies/Exponential flow cleanly through both readouts."""
    cells = [
        run_single_cell(3160.0, 20200205, arm_id=arm_id, num_epochs=1)
        for arm_id in (
            "sens_puhach_correlated_bursts",
            "sens_davies_flat_adult_susceptibility",
            "sens_exponential_dose_response",
        )
    ]
    v5 = evaluate_decomp_02b_v5(cells)
    u4 = evaluate_dp_union_04({3160.0: cells}, founder_min_cells=1)

    for out in (v5, u4):
        tel = out["operational_network_telemetry"]
        assert tel["n_hotel_stewards"] is not None and tel["n_hotel_stewards"] > 0
        assert tel["galley_crew_cabin_deliveries"] == 0
        assert tel["galley_crew_emesis_cleanups"] == 0
        assert tel["adv036_network_roster"]["complete"] is True
        assert tel["cabin_roster_size_median"] == pytest.approx(3711.0)

        puhach = out["sensitivity_evidence_audit"]["sens_puhach_correlated_bursts"]
        assert puhach["within_host_correlations"] == [pytest.approx(0.5)]
        assert puhach["puhach_viable_exponents"] == [pytest.approx(0.2403)]
        assert puhach["epidemic_outcomes"]["attack_rate_median"] is not None

        davies = out["sensitivity_evidence_audit"]["sens_davies_flat_adult_susceptibility"]
        assert davies["adult_susceptibility_flat_unity"] is True
        assert davies["epidemic_outcomes"]["effective_susceptibility"]["mean_susceptibility_ship_median"] is not None

        exp = out["sensitivity_evidence_audit"]["sens_exponential_dose_response"]
        assert exp["match_modes"] == ["n50"]
        assert len(exp["k_values"]) == 1
        assert len(exp["n50_effective_copies_values"]) == 1
        assert exp["epidemic_outcomes"]["pre_day16_attack_rate_median"] is not None

    # Smoke check summarize_epidemic_outcomes on empty input returns clean None values
    empty = summarize_epidemic_outcomes([])
    assert empty["n_cells"] == 0
    assert empty["adv099_clause1_check"]["pass"] is False


def test_is_extinct_cell_nested_seed_ring_and_ex_seed_infections_total() -> None:
    """PR #1600 review (PRRT_kwDOSl6Rac7JYsuH): handle nested seed_ring and ex-seed infections_total."""
    # Exact worker serialized payload shape: nested seed_ring.aboard_window_acquisitions == 1,
    # ex-seed infections_total == 1, and NO top-level aboard_window_acquisitions.
    worker_one_secondary = {
        "cell": {"theta": 3160.0, "seed": 20200303, "arm_id": "sens_exponential_dose_response"},
        "dp_union_04_arm_id": "sens_exponential_dose_response",
        "aboard_total": 3711,
        "infections_total": 1,
        "attack_rate": 1.0 / 3711.0,
        "pre_day16_attack_rate": 1.0 / 3711.0,
        "seed_ring": {"aboard_window_acquisitions": 1},
    }
    assert _is_extinct_cell(worker_one_secondary) is False
    audit_one = audit_sensitivity_arm_evidence(
        [worker_one_secondary], arm_id="sens_exponential_dose_response",
    )
    assert audit_one["epidemic_outcomes"]["n_extinct"] == 0
    assert audit_one["adv099_clause1_check"]["non_extinct"] is True
    assert audit_one["adv099_clause1_check"]["pass"] is True

    # Zero secondary acquisitions in nested seed_ring is extinct
    worker_zero_secondary = {
        **worker_one_secondary,
        "infections_total": 0,
        "attack_rate": 0.0,
        "pre_day16_attack_rate": 0.0,
        "seed_ring": {"aboard_window_acquisitions": 0},
    }
    assert _is_extinct_cell(worker_zero_secondary) is True
    audit_zero = audit_sensitivity_arm_evidence(
        [worker_zero_secondary], arm_id="sens_exponential_dose_response",
    )
    assert audit_zero["epidemic_outcomes"]["n_extinct"] == 1
    assert audit_zero["adv099_clause1_check"]["non_extinct"] is False
    assert audit_zero["adv099_clause1_check"]["pass"] is False

    # Fallback without seed_ring / aboard_window_acquisitions uses ex-seed infections_total <= 0
    assert _is_extinct_cell({"infections_total": 1}) is False
    assert _is_extinct_cell({"infections_total": 0}) is True


def test_adv122_verify_erratum_rejects_tampered_values_even_with_valid_occurrences(
    tmp_path: Path,
) -> None:
    """PR #1600 review (PRRT_kwDOSl6Rac7JYsuf): tampered thresholds/p-values fail even alongside valid ones."""
    mod = _load_verify_erratum_module()
    base_report = (ERRATUM_DIR / "covid_v5_root_cause_report.md").read_text(encoding="utf-8")
    base_readme = (ERRATUM_DIR / "README.md").read_text(encoding="utf-8")

    # Sanity check: untampered copies pass
    rep_ok = tmp_path / "report_ok.md"
    rdm_ok = tmp_path / "readme_ok.md"
    rep_ok.write_text(base_report, encoding="utf-8")
    rdm_ok.write_text(base_readme, encoding="utf-8")
    assert mod.verify_erratum_documents(report_path=rep_ok, readme_path=rdm_ok)["passed"] is True

    # 1. Tampered before_share band appended alongside valid [0.073, 0.273] in report
    rep_bad_band = tmp_path / "report_bad_band.md"
    rep_bad_band.write_text(
        base_report + "\nNote: stale `before_share` band `[0.073, 0.299]` slipped in.\n",
        encoding="utf-8",
    )
    res_band = mod.verify_erratum_documents(report_path=rep_bad_band, readme_path=rdm_ok)
    assert res_band["passed"] is False
    assert any("before_share band" in err for err in res_band["errors"])

    # 2. Tampered Fisher exact p-value appended alongside valid Fisher exact p = 1.0000 in report
    rep_bad_fisher = tmp_path / "report_bad_fisher.md"
    rep_bad_fisher.write_text(
        base_report + "\nNote: erroneous unique-seed Fisher exact `p = 0.0420`.\n",
        encoding="utf-8",
    )
    res_fisher = mod.verify_erratum_documents(report_path=rep_bad_fisher, readme_path=rdm_ok)
    assert res_fisher["passed"] is False
    assert any("unique-seed Fisher" in err for err in res_fisher["errors"])

    # 3. Tampered Fisher exact p-value appended alongside valid p = 1.0000 in README
    rdm_bad_fisher = tmp_path / "readme_bad_fisher.md"
    rdm_bad_fisher.write_text(
        base_readme + "\nNote: erroneous Fisher exact `p = 0.850`.\n",
        encoding="utf-8",
    )
    res_rdm_fisher = mod.verify_erratum_documents(report_path=rep_ok, readme_path=rdm_bad_fisher)
    assert res_rdm_fisher["passed"] is False
    assert any("README.md" in err and "Fisher" in err for err in res_rdm_fisher["errors"])

    # 4. Tampered permutation p-value appended alongside valid p = 0.2189
    rep_bad_perm = tmp_path / "report_bad_perm.md"
    rep_bad_perm.write_text(
        base_report + "\nNote: stale permutation test two-sided `p = 0.0123`.\n",
        encoding="utf-8",
    )
    res_perm = mod.verify_erratum_documents(report_path=rep_bad_perm, readme_path=rdm_ok)
    assert res_perm["passed"] is False
    assert any("permutation p=" in err for err in res_perm["errors"])

    # 5. Tampered capture floor alongside valid 67% floor in README
    rdm_bad_floor = tmp_path / "readme_bad_floor.md"
    rdm_bad_floor.write_text(
        base_readme + "\nNote: stale capture floor = 75% in summary.\n",
        encoding="utf-8",
    )
    res_floor = mod.verify_erratum_documents(report_path=rep_ok, readme_path=rdm_bad_floor)
    assert res_floor["passed"] is False
    assert any("capture floor" in err for err in res_floor["errors"])


def test_adv122_regenerate_fig1_svg_is_byte_deterministic(tmp_path: Path) -> None:
    """PR #1600 review (PRRT_kwDOSl6Rac7JYsvH): repeated SVG exports are byte-identical without timestamps."""
    mod = _load_verify_erratum_module()
    png1, svg1 = mod.regenerate_fig1(assets_dir=tmp_path / "run1")
    png2, svg2 = mod.regenerate_fig1(assets_dir=tmp_path / "run2")
    svg1_bytes = svg1.read_bytes()
    svg2_bytes = svg2.read_bytes()
    assert png1.is_file() and png2.is_file()
    assert svg1_bytes == svg2_bytes
    assert b"<dc:date>" not in svg1_bytes
    assert b"67%" in svg1_bytes
    assert b"75%" not in svg1_bytes

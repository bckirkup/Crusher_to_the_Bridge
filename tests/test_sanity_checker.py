"""test_sanity_checker.py – sanity checker vs orchestrator config paths."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO_ROOT)
from tools.sanity_checker import (
    AirFlowPaths,
    CrossZoneLink,
    HVACZone,
    PathogenProfile,
    PathogensFile,
    Report,
    _check_agent_classes,
    _check_config_yaml,
    _check_emesis_airborne_exclusion,
    _check_emod_progression,
    _check_escalation_params,
    _check_exhaust_terminal_link_directions,
    _check_food_supply_receipt_fields,
    _check_fred_behavior,
    _check_gender_distribution,
    _check_hvac_params,
    _check_microflora_params,
    _check_modality_params,
    _check_multi_pathogen_params,
    _check_preboarding_assessment,
    _check_symptomatic_stream,
    _check_wearable_monitoring,
    _load_required_json,
    _load_vessel_class,
    paths_from_run_config,
    run_checks,
)


def _assert_passed(report: Report) -> None:
    msgs = [f"[{f.rule}] {f.file}: {f.message}" for f in report.errors]
    assert report.passed, f"{len(report.errors)} error(s):\n" + "\n".join(msgs)


def _load_current_cfg() -> dict:
    from crusher_labs import load_config
    return load_config()


def test_default_destroyer_and_active_profiles() -> None:
    report = run_checks(
        os.path.join(REPO_ROOT, "data", "config"),
        os.path.join(REPO_ROOT, "data", "platforms", "destroyer_baseline"),
        pathogen_file=os.path.join(REPO_ROOT, "data", "pathogens", "active_profiles.json"),
    )
    _assert_passed(report)


def test_malformed_required_json_is_reported_as_present_but_invalid(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("tools.sanity_checker._REPO_ROOT", str(tmp_path))
    path = tmp_path / "protocols.json"
    path.write_text('{"protocols":', encoding="utf-8")
    report = Report()

    data, existed = _load_required_json(str(path), report, path.name)

    assert existed
    assert data is None
    assert not report.passed
    error, = report.errors
    assert error.file == path.name
    assert error.rule == "FILE"
    assert "line 1 column" in error.message


def test_load_vessel_class_reads_shipped_deck_manifest() -> None:
    cruise = _load_vessel_class(
        os.path.join(REPO_ROOT, "data", "platforms", "classic_cruise_1900"),
    )
    naval = _load_vessel_class(
        os.path.join(REPO_ROOT, "data", "platforms", "destroyer_baseline"),
    )
    missing = _load_vessel_class(
        os.path.join(REPO_ROOT, "data", "platforms", "no_such_hull"),
    )
    assert cruise == "passenger_cruise"
    assert naval != "passenger_cruise"
    assert naval != "unknown"
    assert missing == "unknown"


def test_load_vessel_class_refuses_path_outside_repo(tmp_path: Path) -> None:
    outside = tmp_path / "escaped_platform"
    outside.mkdir()
    (outside / "deck_manifest.json").write_text(
        '{"vessel_class": "passenger_cruise"}', encoding="utf-8",
    )
    with pytest.raises(ValueError, match="outside allowed roots"):
        _load_vessel_class(str(outside))


def test_from_config_yaml_matches_orchestrator() -> None:
    paths = paths_from_run_config(REPO_ROOT)
    report = run_checks(
        paths["config_dir"], paths["platform_dir"],
        pathogen_file=paths["pathogen_file"], cfg=paths["cfg"],
    )
    _assert_passed(report)


# ── config.yaml validation: current config passes ───────────────────────

def test_current_config_yaml_passes() -> None:
    """The shipped config.yaml must pass all config validation checks."""
    cfg = _load_current_cfg()
    report = Report()
    _check_config_yaml(cfg, report)
    _assert_passed(report)


# ── Agent class fraction checks ──────────────────────────────────────────

class TestAgentClassChecks:
    def test_fractions_sum_to_one(self) -> None:
        cfg = _load_current_cfg()
        report = Report()
        _check_agent_classes(cfg, report)
        _assert_passed(report)

    def test_fractions_not_summing_to_one_errors(self) -> None:
        cfg = {"ship_graph": {"agent_classes": [
            {"class_id": "a", "role_group": "passenger", "fraction": 0.3},
            {"class_id": "b", "role_group": "crew", "fraction": 0.3},
        ]}}
        report = Report()
        _check_agent_classes(cfg, report)
        assert not report.passed
        assert any("fractions sum to" in f.message for f in report.errors)

    def test_invalid_role_group_errors(self) -> None:
        cfg = {"ship_graph": {"agent_classes": [
            {"class_id": "a", "role_group": "civilian", "fraction": 1.0},
        ]}}
        report = Report()
        _check_agent_classes(cfg, report)
        assert not report.passed

    def test_negative_fraction_errors(self) -> None:
        cfg = {"ship_graph": {"agent_classes": [
            {"class_id": "a", "role_group": "passenger", "fraction": -0.5},
            {"class_id": "b", "role_group": "crew", "fraction": 1.5},
        ]}}
        report = Report()
        _check_agent_classes(cfg, report)
        assert not report.passed

    def test_duplicate_class_id_errors(self) -> None:
        cfg = {"ship_graph": {"agent_classes": [
            {"class_id": "dup", "role_group": "passenger", "fraction": 0.5},
            {"class_id": "dup", "role_group": "crew", "fraction": 0.5},
        ]}}
        report = Report()
        _check_agent_classes(cfg, report)
        assert any("Duplicate class_id" in f.message for f in report.errors)

    def test_zone_cross_reference_warns(self) -> None:
        cfg = {"ship_graph": {"agent_classes": [
            {"class_id": "med", "role_group": "crew", "fraction": 1.0,
             "duty_zone": "NonExistentZone"},
        ]}}
        report = Report()
        _check_agent_classes(cfg, report, zone_ids={"Bridge", "MedBay"})
        assert any("NonExistentZone" in f.message for f in report.warnings)


# ── Gender distribution checks ───────────────────────────────────────────

class TestGenderDistribution:
    def test_valid_distribution(self) -> None:
        cfg = {"ship_graph": {"gender_distribution": {"male": 0.5, "female": 0.5}}}
        report = Report()
        _check_gender_distribution(cfg, report)
        _assert_passed(report)

    def test_not_summing_to_one(self) -> None:
        cfg = {"ship_graph": {"gender_distribution": {"male": 0.3, "female": 0.3}}}
        report = Report()
        _check_gender_distribution(cfg, report)
        assert any("gender_distribution" in f.message for f in report.errors)

    def test_negative_value(self) -> None:
        cfg = {"ship_graph": {"gender_distribution": {"male": -0.1, "female": 1.1}}}
        report = Report()
        _check_gender_distribution(cfg, report)
        assert any("negative" in f.message for f in report.errors)


# ── Wearable monitoring checks ───────────────────────────────────────────

class TestWearableMonitoringChecks:
    def test_current_config_passes(self) -> None:
        cfg = _load_current_cfg()
        report = Report()
        _check_wearable_monitoring(cfg, report)
        _assert_passed(report)

    def test_duplicate_device_id(self) -> None:
        cfg = {"wearable_monitoring": {"enabled": True, "devices": [
            {"device_id": "dup", "channels": ["heart_rate"]},
            {"device_id": "dup", "channels": ["spo2"]},
        ]}}
        report = Report()
        _check_wearable_monitoring(cfg, report)
        assert any("Duplicate device_id" in f.message for f in report.errors)

    def test_noise_references_invalid_channel(self) -> None:
        cfg = {"wearable_monitoring": {"enabled": True, "devices": [
            {"device_id": "test", "channels": ["heart_rate"],
             "noise": [{"channel": "nonexistent", "sigma": 1.0}]},
        ]}}
        report = Report()
        _check_wearable_monitoring(cfg, report)
        assert any("nonexistent" in f.message for f in report.errors)

    def test_class_device_map_invalid_device(self) -> None:
        cfg = {"wearable_monitoring": {"enabled": True,
            "devices": [{"device_id": "real_device", "channels": ["hr"]}],
            "class_device_map": [{"agent_class": "default", "device_id": "ghost"}],
        }}
        report = Report()
        _check_wearable_monitoring(cfg, report)
        assert any("ghost" in f.message for f in report.errors)

    def test_negative_observation_sigma(self) -> None:
        cfg = {"wearable_monitoring": {"enabled": True, "devices": [],
            "observation_noise_sigma": -1.0}}
        report = Report()
        _check_wearable_monitoring(cfg, report)
        assert any("observation_noise_sigma" in f.message for f in report.errors)

    def test_dropout_out_of_range(self) -> None:
        cfg = {"wearable_monitoring": {"enabled": True, "devices": [],
            "sync_dropout_prob": 1.5}}
        report = Report()
        _check_wearable_monitoring(cfg, report)
        assert any("sync_dropout_prob" in f.message for f in report.errors)

    def test_negative_anomaly_threshold(self) -> None:
        cfg = {"wearable_monitoring": {"enabled": True, "devices": [],
            "anomaly_z_threshold": -2.0}}
        report = Report()
        _check_wearable_monitoring(cfg, report)
        assert any("anomaly_z_threshold" in f.message for f in report.errors)

    def test_infection_response_invalid_channel(self) -> None:
        cfg = {"wearable_monitoring": {"enabled": True, "devices": [
            {"device_id": "d1", "channels": ["heart_rate"],
             "infection_responses": [{"pathogen_category": "viral",
                "channel_responses": [{"channel": "bogus", "peak": 5.0}]}]},
        ]}}
        report = Report()
        _check_wearable_monitoring(cfg, report)
        assert any("bogus" in f.message for f in report.errors)

    def test_negative_noise_sigma(self) -> None:
        cfg = {"wearable_monitoring": {"enabled": True, "devices": [
            {"device_id": "d1", "channels": ["hr"],
             "noise": [{"channel": "hr", "sigma": -1.0}]},
        ]}}
        report = Report()
        _check_wearable_monitoring(cfg, report)
        assert not report.passed


# ── Modality parameter checks ────────────────────────────────────────────

class TestModalityParams:
    def test_current_config_passes(self) -> None:
        cfg = _load_current_cfg()
        report = Report()
        _check_modality_params(cfg, report)
        _assert_passed(report)

    def test_probability_out_of_range(self) -> None:
        cfg = {"syndromic": {"sick_call_probability": 1.5}}
        report = Report()
        _check_modality_params(cfg, report)
        assert any("sick_call_probability" in f.message for f in report.errors)

    def test_negative_cadence(self) -> None:
        cfg = {"targeted_pcr": {"cadence": -1}}
        report = Report()
        _check_modality_params(cfg, report)
        assert any("cadence" in f.message for f in report.errors)

    def test_rdt_specificity_out_of_range(self) -> None:
        cfg = {"clinical_rdt": {"specificity": 2.0}}
        report = Report()
        _check_modality_params(cfg, report)
        assert not report.passed


# ── HVAC parameter checks ────────────────────────────────────────────────

class TestHVACParams:
    def test_filter_efficiency_out_of_range(self) -> None:
        cfg = {"hvac": {"filter_efficiency": 1.5}}
        report = Report()
        _check_hvac_params(cfg, report)
        assert any("filter_efficiency" in f.message for f in report.errors)

    def test_negative_decay_rate(self) -> None:
        cfg = {"hvac": {"natural_decay_rate": -0.1}}
        report = Report()
        _check_hvac_params(cfg, report)
        assert any("natural_decay_rate" in f.message for f in report.errors)


# ── Exhaust-terminal link direction checks ───────────────────────────────

class TestExhaustTerminalLinkDirection:
    @staticmethod
    def _airflow(link: CrossZoneLink) -> AirFlowPaths:
        return AirFlowPaths(
            platform="toy",
            hvac_zones=[HVACZone(
                id="AHU_HD_HEAD", rooms=["HEAD"], ach=19.2,
                oa_fraction=1.0, hvac_duty=0.0,
            )],
            cross_zone_links=[link],
        )

    def test_link_to_exhaust_terminal_requires_oneway(self) -> None:
        airflow = self._airflow(CrossZoneLink(
            **{"from": "AHU_served", "to": "AHU_HD_HEAD",
               "flow_rate_m3h": 100.0},
        ))
        report = Report()
        _check_exhaust_terminal_link_directions(airflow, report)
        assert not report.passed
        assert any("AHU_HD_HEAD" in f.message for f in report.errors)

    def test_link_from_exhaust_terminal_is_rejected(self) -> None:
        airflow = self._airflow(CrossZoneLink(
            **{"from": "AHU_HD_HEAD", "to": "AHU_served",
               "flow_rate_m3h": 100.0, "direction": "oneway"},
        ))
        report = Report()
        _check_exhaust_terminal_link_directions(airflow, report)
        assert not report.passed
        assert any("cannot be link sources" in f.message for f in report.errors)

    def test_room_endpoint_on_exhaust_terminal_requires_oneway(self) -> None:
        airflow = self._airflow(CrossZoneLink(
            **{"from": "AHU_served", "to": "HEAD",
               "flow_rate_m3h": 100.0},
        ))
        report = Report()
        _check_exhaust_terminal_link_directions(airflow, report)
        assert not report.passed
        assert any("HEAD" in f.message for f in report.errors)

    def test_declared_oneway_passes(self) -> None:
        airflow = self._airflow(CrossZoneLink(
            **{"from": "AHU_served", "to": "AHU_HD_HEAD",
               "flow_rate_m3h": 100.0, "direction": "oneway"},
        ))
        report = Report()
        _check_exhaust_terminal_link_directions(airflow, report)
        _assert_passed(report)


# ── EMOD progression checks ──────────────────────────────────────────────

class TestEmodProgression:
    def test_current_config_passes(self) -> None:
        cfg = _load_current_cfg()
        report = Report()
        _check_emod_progression(cfg, report)
        _assert_passed(report)

    def test_phase_duration_count_mismatch(self) -> None:
        cfg = {"emod_progression": {
            "shedding_phases": [
                {"name": "early", "max_rate": 20.0, "sensitivity_cap": 0.3},
                {"name": "peak", "max_rate": 80.0, "sensitivity_cap": 0.95},
            ],
            "phase_durations": [3, 5, 4],
        }}
        report = Report()
        _check_emod_progression(cfg, report)
        assert any("counts must match" in f.message for f in report.errors)

    def test_negative_incubation(self) -> None:
        cfg = {"emod_progression": {"incubation_epochs": -1}}
        report = Report()
        _check_emod_progression(cfg, report)
        assert not report.passed

    def test_non_positive_duration(self) -> None:
        cfg = {"emod_progression": {
            "shedding_phases": [{"name": "a", "max_rate": 1.0, "sensitivity_cap": 0.5}],
            "phase_durations": [0],
        }}
        report = Report()
        _check_emod_progression(cfg, report)
        assert any("must be positive" in f.message for f in report.errors)


# ── Escalation parameter checks ──────────────────────────────────────────

class TestEscalationParams:
    def test_negative_threshold(self) -> None:
        cfg = {"escalation": {"syndromic_suspect_threshold": -1}}
        report = Report()
        _check_escalation_params(cfg, report)
        assert not report.passed

    def test_non_positive_ct(self) -> None:
        cfg = {"escalation": {"pcr_confirm_ct_threshold": 0}}
        report = Report()
        _check_escalation_params(cfg, report)
        assert not report.passed


# ── FRED behavior checks ─────────────────────────────────────────────────

class TestFredBehavior:
    def test_compliance_out_of_range(self) -> None:
        cfg = {"fred_behavior": {"quarantine_compliance": 1.5}}
        report = Report()
        _check_fred_behavior(cfg, report)
        assert not report.passed

    def test_reluctant_fraction_out_of_range(self) -> None:
        cfg = {"fred_behavior": {"reluctant_fraction": 1.5}}
        report = Report()
        _check_fred_behavior(cfg, report)
        assert not report.passed

    def test_reluctant_delay_negative(self) -> None:
        cfg = {"fred_behavior": {"reluctant_delay_epochs": -1}}
        report = Report()
        _check_fred_behavior(cfg, report)
        assert not report.passed

    def test_compliance_by_class_out_of_range(self) -> None:
        cfg = {"fred_behavior": {"compliance_by_class": {"crew": -0.1}}}
        report = Report()
        _check_fred_behavior(cfg, report)
        assert not report.passed

    def test_noise_probability_out_of_range(self) -> None:
        cfg = {"fred_behavior": {"healthy_noise_categories": [
            {"reason": "test", "probability": 2.0},
        ]}}
        report = Report()
        _check_fred_behavior(cfg, report)
        assert not report.passed


class TestEscalationParamsExtended:
    def test_attack_rate_out_of_range(self) -> None:
        cfg = {"escalation": {"suspect_attack_rate": 1.5}}
        report = Report()
        _check_escalation_params(cfg, report)
        assert not report.passed

    def test_decision_latency_negative(self) -> None:
        cfg = {"escalation": {"decision_latency": {"confirmed_delay_epochs": -2}}}
        report = Report()
        _check_escalation_params(cfg, report)
        assert not report.passed

    def test_lockdown_never_ok(self) -> None:
        cfg = {"escalation": {"lockdown_attack_rate": "never"}}
        report = Report()
        _check_escalation_params(cfg, report)
        assert report.passed


# ── Multi-pathogen checks ────────────────────────────────────────────────

class TestMultiPathogenParams:
    def test_immunocompromised_fraction_out_of_range(self) -> None:
        cfg = {"multi_pathogen": {"immunocompromised_fraction": 1.5}}
        report = Report()
        _check_multi_pathogen_params(cfg, report)
        assert not report.passed

    def test_withdrawn_multiplier_warns_but_does_not_fail(self) -> None:
        cfg = {"multi_pathogen": {"immunocompromised_multiplier": -1}}
        report = Report()
        _check_multi_pathogen_params(cfg, report)
        assert report.passed
        assert len(report.warnings) == 1


# ── Microflora checks ────────────────────────────────────────────────────

class TestMicrofloraParams:
    def test_negative_shed_mass(self) -> None:
        cfg = {"microflora": {"disrupted_shed_mass": -10}}
        report = Report()
        _check_microflora_params(cfg, report)
        assert not report.passed

    def test_graywater_zone_cross_reference(self) -> None:
        cfg = {"microflora": {"graywater_zones": ["Nonexistent_Zone"]}}
        report = Report()
        _check_microflora_params(cfg, report, zone_ids={"Bridge", "MedBay"})
        assert any("Nonexistent_Zone" in f.message for f in report.warnings)


# ── Integration: --from-config now validates config.yaml ─────────────────

def test_from_config_includes_config_yaml_validation() -> None:
    """Verify that paths_from_run_config returns cfg and run_checks uses it."""
    paths = paths_from_run_config(REPO_ROOT)
    assert "cfg" in paths, "paths_from_run_config must return 'cfg' key"
    assert isinstance(paths["cfg"], dict)
    report = run_checks(
        paths["config_dir"], paths["platform_dir"],
        pathogen_file=paths["pathogen_file"], cfg=paths["cfg"],
    )
    _assert_passed(report)


def _minimal_pathogen_profile(**overrides: object) -> PathogenProfile:
    return PathogenProfile(
        pathogen_id="test",
        name="Test pathogen",
        **overrides,
    )


def test_new_pathogen_profile_fields_accept_valid_values() -> None:
    profile = _minimal_pathogen_profile(
        surface_decay_log10_per_day=0.25,
        hand_to_surface_drying_multiplier=0.5,
        emesis_titre_gec_per_ml_range=[1e5, 1e8],
    )
    assert profile.surface_decay_log10_per_day == pytest.approx(0.25)
    assert profile.hand_to_surface_drying_multiplier == pytest.approx(0.5)
    assert profile.emesis_titre_gec_per_ml_range == [1e5, 1e8]


def test_airborne_emission_mode_accepts_supported_values() -> None:
    for mode in ("continuous_fraction", "emesis_conditioned"):
        profile = _minimal_pathogen_profile(airborne_emission_mode=mode)
        assert profile.airborne_emission_mode == mode


def test_emesis_airborne_exclusion_checks_raw_profile_keys() -> None:
    report = Report()
    _check_emesis_airborne_exclusion(
        {
            "pathogens": [
                {
                    "pathogen_id": "test",
                    "airborne_emission_mode": "emesis_conditioned",
                    "surface_deposition_fraction": 0.0001,
                },
            ],
        },
        report,
    )
    assert not report.passed
    assert "cannot carry surface_deposition_fraction" in report.errors[0].message


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("surface_decay_log10_per_day", -0.01),
        ("hand_to_surface_drying_multiplier", -0.01),
        ("hand_to_surface_drying_multiplier", 1.01),
        ("emesis_titre_gec_per_ml_range", []),
        ("emesis_titre_gec_per_ml_range", [0.0, 1.0]),
        ("emesis_titre_gec_per_ml_range", [2.0, 1.0]),
        ("airborne_emission_mode", "unsupported"),
    ],
)
def test_new_pathogen_profile_fields_reject_invalid_values(
    field: str, value: object,
) -> None:
    with pytest.raises(ValueError):
        _minimal_pathogen_profile(**{field: value})


def test_emesis_titre_validator_accepts_missing_value() -> None:
    assert PathogenProfile.emesis_titre_ordered(None, None) is None


# ── symptomatic-stream cross-field check ─────────────────────────────────

def _stream_profile(**boarding: object) -> PathogensFile:
    return PathogensFile(
        pathogens=[_minimal_pathogen_profile(boarding=dict(boarding))],
    )


def _stream_errors(pathogens: PathogensFile | None) -> list[str]:
    report = Report()
    _check_symptomatic_stream(pathogens, report)
    return [f.message for f in report.errors]


def test_symptomatic_stream_check_ignores_absent_and_disabled() -> None:
    assert _stream_errors(None) == []
    assert _stream_errors(PathogensFile(
        pathogens=[_minimal_pathogen_profile()],
    )) == []
    disabled = _stream_profile(
        symptomatic_stream={"enabled": False, "notes": "x"},
    )
    assert _stream_errors(disabled) == []


def test_symptomatic_stream_check_requires_renewal_mode() -> None:
    msgs = _stream_errors(_stream_profile(
        rate_mode="screening_prevalence",
        symptomatic_stream={"enabled": True, "notes": "x"},
    ))
    assert len(msgs) == 1
    assert "rate_mode" in msgs[0]


def test_symptomatic_stream_check_requires_renewal_inputs() -> None:
    msgs = _stream_errors(_stream_profile(
        rate_mode="renewal",
        renewal={"case_incidence_per_1000_py": {"passenger": 39.0}},
        symptomatic_stream={"enabled": True, "notes": "x"},
    ))
    assert any(
        "case_incidence_per_1000_py" in m
        for m in msgs if "crew" in m
    )
    assert any("detectable_duration_days" in m for m in msgs)


def test_symptomatic_stream_check_flags_a_negative_partition() -> None:
    # A mean illness longer than the detectable window empties p_asym.
    msgs = _stream_errors(_stream_profile(
        rate_mode="renewal",
        renewal={
            "case_incidence_per_1000_py": {"passenger": 39.0, "crew": 39.0},
            "detectable_duration_days": 2,
        },
        state_split={"never_symptomatic_fraction": 0.29},
        symptomatic_stream={"enabled": True, "notes": "x"},
    ))
    assert any("partition goes negative" in m for m in msgs)


def test_symptomatic_stream_check_accepts_the_shipped_inputs() -> None:
    msgs = _stream_errors(_stream_profile(
        rate_mode="renewal",
        renewal={
            "case_incidence_per_1000_py": {"passenger": 39.0, "crew": 27.7},
            "detectable_duration_days": 28,
        },
        state_split={"never_symptomatic_fraction": 0.29},
        symptomatic_stream={"enabled": True, "notes": "x"},
    ))
    assert msgs == []


def test_symptomatic_stream_check_uses_the_empirical_mean() -> None:
    profile = _minimal_pathogen_profile(
        boarding={
            "rate_mode": "renewal",
            "renewal": {
                "case_incidence_per_1000_py": {
                    "passenger": 39.0, "crew": 39.0,
                },
                "detectable_duration_days": 28,
            },
            "symptomatic_stream": {"enabled": True, "notes": "x"},
        },
        illness_duration={
            "draw": "empirical_survival",
            "unit": "days",
            "survival": [
                {"day": 0, "probability": 1.0},
                {"day": 3, "probability": 0.0},
            ],
        },
    )
    assert _stream_errors(PathogensFile(pathogens=[profile])) == []


def test_symptomatic_stream_check_defers_a_malformed_illness_block() -> None:
    # A malformed survival table is reported by the illness-duration check;
    # here it is skipped, not double-reported.
    profile = _minimal_pathogen_profile(
        boarding={
            "rate_mode": "renewal",
            "renewal": {
                "case_incidence_per_1000_py": {
                    "passenger": 39.0, "crew": 39.0,
                },
                "detectable_duration_days": 28,
            },
            "symptomatic_stream": {"enabled": True, "notes": "x"},
        },
        illness_duration={
            "draw": "empirical_survival",
            "unit": "days",
            "survival": [
                {"day": 0, "probability": 0.9},
                {"day": 3, "probability": 0.0},
            ],
        },
    )
    assert _stream_errors(PathogensFile(pathogens=[profile])) == []


def test_run_checks_reports_a_bad_symptomatic_stream() -> None:
    import json
    pathogen_file = os.path.join(
        REPO_ROOT, "telemetry_buffer", "bad_symptomatic_stream_test.json",
    )
    with open(pathogen_file, "w", encoding="utf-8") as fh:
        json.dump({"pathogens": [{
            "pathogen_id": "bad",
            "name": "Bad",
            "boarding": {
                "rate_mode": "screening_prevalence",
                "prevalence": {"passenger": 0.03, "crew": 0.02},
                "symptomatic_stream": {"enabled": True, "notes": "x"},
            },
        }]}, fh)
    try:
        report = run_checks(
            os.path.join(REPO_ROOT, "data", "config"),
            os.path.join(REPO_ROOT, "data", "platforms", "destroyer_baseline"),
            pathogen_file=pathogen_file,
        )
    finally:
        os.unlink(pathogen_file)
    assert not report.passed
    assert any(f.rule == "SYMPTOMATIC_STREAM" for f in report.errors)


# ── preboarding-assessment cross-field check ─────────────────────────────

def _preboarding_errors(pathogens: PathogensFile | None) -> list[str]:
    report = Report()
    _check_preboarding_assessment(pathogens, report)
    return [f.message for f in report.errors]


def test_preboarding_check_ignores_absent_and_disabled() -> None:
    assert _preboarding_errors(None) == []
    assert _preboarding_errors(PathogensFile(
        pathogens=[_minimal_pathogen_profile()],
    )) == []
    disabled = _stream_profile(
        preboarding_assessment={
            "lookback_days": 3,
            "crew": {"enabled": False},
            "passenger": {"enabled": False},
            "notes": "x",
        },
    )
    assert _preboarding_errors(disabled) == []


def test_preboarding_check_refuses_a_passenger_reportable() -> None:
    msgs = _preboarding_errors(_stream_profile(
        preboarding_assessment={
            "lookback_days": 3,
            "passenger": {"enabled": True, "reportable": True},
            "notes": "x",
        },
    ))
    assert len(msgs) == 1
    assert "crew-only" in msgs[0]


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("declaration_compliance", 1.5),
        ("declaration_compliance", -0.1),
        ("recall_halflife_days", 0),
        ("recall_halflife_days", -2.0),
        ("denial_probability", 1.5),
        ("denial_probability", -0.1),
    ],
)
def test_preboarding_check_bounds_role_coordinates(
    key: str, value: object,
) -> None:
    msgs = _preboarding_errors(_stream_profile(
        preboarding_assessment={
            "lookback_days": 3,
            "crew": {"enabled": True, key: value},
            "notes": "x",
        },
    ))
    assert len(msgs) == 1


def test_preboarding_check_refuses_a_negative_lookback() -> None:
    msgs = _preboarding_errors(_stream_profile(
        preboarding_assessment={
            "lookback_days": -1,
            "notes": "x",
        },
    ))
    assert len(msgs) == 1
    assert "negative" in msgs[0]


def test_preboarding_check_refuses_enabled_on_party_mode() -> None:
    msgs = _preboarding_errors(_stream_profile(
        mode="party",
        party={"probability": 0.01, "size": 3},
        preboarding_assessment={
            "lookback_days": 3,
            "crew": {"enabled": True},
            "notes": "x",
        },
    ))
    assert any("party" in m for m in msgs if "eligible" in m)


def test_preboarding_check_accepts_the_shipped_shape() -> None:
    msgs = _preboarding_errors(_stream_profile(
        mode="prevalence",
        prevalence={"passenger": 0.03, "crew": 0.02},
        preboarding_assessment={
            "lookback_days": 3,
            "crew": {
                "enabled": True,
                "declaration_compliance": 1.0,
                "recall_halflife_days": None,
                "reportable": True,
                "denial_probability": 0.0,
            },
            "passenger": {"enabled": False},
            "notes": "x",
        },
    ))
    assert msgs == []


def test_food_supply_receipt_field_validation() -> None:
    """FOOD-SUPPLY-01 sanity grammar rejects bad receipt-layer fields."""
    def errors(ps: dict) -> list[str]:
        report = Report()
        _check_food_supply_receipt_fields(ps, report)
        return [f.message for f in report.errors]

    assert any(
        "lot_layer_mode" in m for m in errors({"lot_layer_mode": "bogus"})
    )
    assert any(
        "preparation_survival_mode" in m
        for m in errors({"preparation_survival_mode": "cooked"})
    )
    assert any(
        "prevalence_scale" in m
        for m in errors({"prevalence_scale": [0.5, 0.4]})
    )
    assert any(
        "receipts_per_item_line is required" in m
        for m in errors({"lot_layer_mode": "declared_receipts"})
    )
    assert any(
        "receipts_per_item_line must be" in m
        for m in errors({
            "lot_layer_mode": "declared_receipts",
            "receipts_per_item_line": 0,
        })
    )
    assert any(
        "must be a mapping" in m
        for m in errors({"q_source_by_item_line": "bad"})
    )
    assert any(
        "unknown COMMON_SOURCE_LOT_ITEM_LINES" in m
        for m in errors({
            "q_source_by_item_line": {"spice": {"prevalence": 0.1}},
        })
    )
    assert any(
        "must be a mapping with a 'prevalence' spec" in m
        for m in errors({
            "q_source_by_item_line": {"shellfish": {"implicated_share": 0.5}},
        })
    )
    assert any(
        "implicated_share" in m
        for m in errors({
            "q_source_by_item_line": {
                "shellfish": {"prevalence": 0.1, "implicated_share": 1.5},
            },
        })
    )

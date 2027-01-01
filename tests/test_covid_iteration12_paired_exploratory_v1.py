"""Tests for the paired Iteration 1.2 COVID exploratory campaign spec."""

from __future__ import annotations

import copy
import importlib.machinery
import importlib.util
import json
import math
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from campaigns.covid.iteration12_paired_exploratory_v1 import (  # noqa: E402
    BLOCK_SPECS,
    CAMPAIGN_ID,
    CAMPAIGN_NAME,
    N_PAIRED_SEEDS,
    OBSERVATION_SPECIMEN_TUPLE_SCHEMA,
    PRIMARY_TESTS,
    PROTOCOLS_PATH,
    SEED_BASE,
)
from campaigns.covid.iteration12_paired_exploratory_v1.entry import build_argv  # noqa: E402
from campaigns.covid.iteration12_paired_exploratory_v1.readout import (  # noqa: E402
    _load_cells_by_block,
    evaluate_iteration12_covid,
    extract_step1_swab_allocation,
)
from campaigns.covid.iteration12_paired_exploratory_v1.runner import (  # noqa: E402
    build_iteration12_covid_run_spec,
    iteration12_design_sha256,
    load_iteration12_design,
    resolve_iteration12_block_spec,
    run_iteration12_covid_cell,
    validate_iteration12_design_constants,
    write_iteration12_cell_payload,
)
from campaigns.covid.iteration12_paired_exploratory_v1.validate import (  # noqa: E402
    _backward_gt_consistency_issues,
    _forward_gt_consistency_issues,
)
from campaigns.covid.iteration12_paired_exploratory_v1.validate import (
    validate as validate_iteration12_artifacts,
)
from campaigns.covid.regime1_exploratory_v1.execution_audit import (  # noqa: E402
    campaign_execution_pin_errors,
    canonical_args_sha256,
)
from engines.scenario_schedule import apply_scheduled_protocol_end_day  # noqa: E402
from picard_framework.analysis.generation_time import (  # noqa: E402
    extract_cell_cohort_forward_generation_time,
    extract_cell_realized_generation_time,
    summarize_specimen_log_by_role,
)
from simulation_utils.launch_gate import run_launch_gate  # noqa: E402
from simulation_utils.launch_gate.tier1_manifest import run_tier1_manifest_gate  # noqa: E402
from simulation_utils.launch_gate.tier3_dryrun import validate_multiday_canary_receipt  # noqa: E402
from simulation_utils.launch_gate.tier15_anticheat import run_tier15_anticheat_gate  # noqa: E402

CAMPAIGN_DIR = REPO_ROOT / "campaigns/covid/iteration12_paired_exploratory_v1"
CAMPAIGN_PATH = CAMPAIGN_DIR / "campaign.json"
DESIGN_PATH = CAMPAIGN_DIR / "design.json"
TEST_IMAGE_DIGEST = "sha256:" + "b" * 64
TEST_ENGINE_GIT_SHA = "a" * 40
TEST_ENGINE_TREE_SHA256 = "c" * 64
BASE_CAMPAIGN_SPEC = json.loads(CAMPAIGN_PATH.read_text(encoding="utf-8"))


def _runtime_args(block: dict[str, Any]) -> dict[str, Any]:
    return {
        key: block[key]
        for key in (
            "theta",
            "subclinical_predicate_mode",
            "dp_feb19_21_disembarkation",
            "sop017_deddept_end_day",
            "occupancy_mode",
            "cabin_occupancy_profile",
            "kagoshima_stratum",
        )
    }


def _pinned_iteration12_campaign_spec() -> dict[str, Any]:
    spec = copy.deepcopy(BASE_CAMPAIGN_SPEC)
    spec["image_digest"] = TEST_IMAGE_DIGEST
    spec["engine_git_sha"] = TEST_ENGINE_GIT_SHA
    spec["engine_tree_sha256"] = TEST_ENGINE_TREE_SHA256
    spec["lifecycle_status"] = "active"
    return spec


def _write_pinned_campaign_copy(tmp_path: Path) -> Path:
    path = tmp_path / "campaign.pinned.json"
    path.write_text(
        json.dumps(_pinned_iteration12_campaign_spec(), indent=2) + "\n",
        encoding="utf-8",
    )
    return path


_SPECIMEN_SCHEMA = list(OBSERVATION_SPECIMEN_TUPLE_SCHEMA)


def _append_specimen_evidence_row(
    observation_rows: list[list[Any]],
    specimen_log: list[dict[str, Any]],
    *,
    day: int,
    host_id: int,
    role: str,
    positive: bool,
    prior_negative: bool,
    symptomatic: bool,
    tier: str,
    indication: str,
) -> None:
    acquisition_day = max(0, day - 10)
    observation_rows.append([
        day,
        "campaign",
        "",
        tier,
        indication,
        host_id,
        role,
        acquisition_day,
        day - acquisition_day,
        0.8 if positive else 0.7,
        positive,
        False,
        prior_negative,
        True,
        "infected",
    ])
    specimen_log.append({
        "agent_id": host_id,
        "pathogen_id": "sars_cov2_resp",
        "epoch": day * 24,
        "day": day,
        "positive": positive,
        "symptomatic_at_specimen": symptomatic,
        "ever_symptomatic_by_specimen": symptomatic,
        "currently_symptomatic_at_specimen": symptomatic,
        "currently_any_symptom_at_specimen": symptomatic,
        "subclinical_at_specimen": False,
        "onset_severity_eligible": symptomatic,
        "symptom_severity_peak": "mild" if symptomatic else "asymptomatic",
        "role": role,
        "retest": prior_negative,
        "wave": "",
    })


def _specimen_evidence(
    *,
    pax_pos: int,
    crew_pos: int,
    pax_asym: int,
    crew_asym: int,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    observation_rows: list[list[Any]] = []
    specimen_log: list[dict[str, Any]] = []

    def add(**kwargs: Any) -> None:
        _append_specimen_evidence_row(observation_rows, specimen_log, **kwargs)

    add(
        day=30,
        host_id=201,
        role="passenger",
        positive=True,
        prior_negative=False,
        symptomatic=True,
        tier="symptomatic_or_contact",
        indication="clinical",
    )
    add(
        day=31,
        host_id=202,
        role="passenger",
        positive=False,
        prior_negative=True,
        symptomatic=False,
        tier="symptomatic_or_contact",
        indication="contact",
    )
    add(
        day=31,
        host_id=301,
        role="crew",
        positive=True,
        prior_negative=False,
        symptomatic=True,
        tier="symptomatic_or_contact",
        indication="clinical",
    )
    next_host = 1000
    for role, positive_target, asym_target, already_positive in (
        ("passenger", pax_pos, pax_asym, 1),
        ("crew", crew_pos, crew_asym, 1),
    ):
        remaining_positive = positive_target - already_positive
        for index in range(remaining_positive):
            symptomatic = index >= asym_target
            add(
                day=20,
                host_id=next_host,
                role=role,
                positive=True,
                prior_negative=False,
                symptomatic=symptomatic,
                tier="age_75_plus_or_comorbid",
                indication="age_75_plus_or_comorbid",
            )
            next_host += 1
    provenance = {
        "pathogen_id": "sars_cov2_resp",
        "tuple_schema": list(_SPECIMEN_SCHEMA),
        "specimens": observation_rows,
        "roster_days": [],
    }
    return provenance, specimen_log


def _iteration12_berthing() -> dict[str, Any]:
    return {
        "passenger_cabin_histogram": {"1": 93, "2": 1198, "3": 43, "4": 12},
        "crew_cabin_histogram": {"1": 176, "2": 415, "3": 13},
        "passenger_mean_cabin_size": 1.9807,
        "crew_mean_cabin_size": 1.7301,
        "passenger_double_room_person_share": 0.8987,
        "crew_double_room_person_share": 0.7943,
    }


def _milestone_rows(include_feb19_21: bool) -> list[dict[str, Any]]:
    rows = [
        {"voyage_day": 16, "disembarked_at_milestone": 0, "crew_disembarked_at_milestone": 0},
        {"voyage_day": 25, "disembarked_at_milestone": 100, "crew_disembarked_at_milestone": 0},
        {"voyage_day": 28, "disembarked_at_milestone": 100, "crew_disembarked_at_milestone": 0},
    ]
    if include_feb19_21:
        rows.extend(
            {"voyage_day": day, "disembarked_at_milestone": 500, "crew_disembarked_at_milestone": 0}
            for day in (30, 31, 32)
        )
    return rows


def _iteration12_witness(block_id: str, seed: int) -> dict[str, Any]:
    spec = BLOCK_SPECS[block_id]
    disembark = bool(spec["dp_feb19_21_disembarkation"])
    stratum = "ashore" if (seed - SEED_BASE) % 2 == 0 else "aboard"
    berthing = _iteration12_berthing()
    return {
        "block_id": block_id,
        "catalog_protocols_path": PROTOCOLS_PATH,
        "theta": spec["theta"],
        "occupancy_mode": spec["occupancy_mode"],
        "cabin_occupancy_profile": spec["cabin_occupancy_profile"],
        "dp_feb19_21_disembarkation_requested": disembark,
        "realized_oa_fraction_override": None,
        "realized_balcony_ach": 4.0,
        "realized_disembarkation_armed": disembark,
        "kagoshima_stratum_mode": spec["kagoshima_stratum"],
        "resolved_kagoshima_stratum": stratum,
        "realized_arm_controls": {
            "subclinical_predicate_mode": spec["subclinical_predicate_mode"],
            "dp_pass1_never_swabbed_only": False,
            "dp_pass1_retest_deferral_only": False,
            "dp_pass1_crew_tier_exclusion_only": False,
            "pcr_sensitivity_mode": "ct_coupled_probit",
            "pcr_ct_coupled": True,
            "post_day21_rna_clearance_tail": True,
        },
        "realized_emission_controls": {
            "puhach_viable_exponent": 0.2403,
            "within_host_correlation": 0.5,
        },
        "kagoshima_configuration": {
            "seeded_agent_count": 1,
            "port_call_day": 3,
            "expected_ashore": stratum == "ashore",
            "port_call_override_configured": True,
        },
        "realized_allow_crew_disembarkation": False,
        "disembarkation_controller_present": True,
        "disembarkation_schedule": {
            "configured_milestone_days": [16, 25, 28] + ([30, 31, 32] if disembark else []),
            "sop017_deddept_end_day": spec["sop017_deddept_end_day"],
        },
        "realized_disembarkation_telemetry": {
            "enabled": True,
            "remove_confirmed_positives": True,
            "allow_crew_disembarkation": False,
            "coherent_cabin_cliques": True,
            "exclude_symptomatic": True,
            "cabinmate_reset_days": 14,
            "milestone_disembarked": 120 if disembark else 0,
            "milestones_fired": _milestone_rows(disembark),
        },
        "berthing": copy.deepcopy(berthing),
        "berthing_initial_day0": copy.deepcopy(berthing),
        "berthing_end_of_run": copy.deepcopy(berthing),
        "berthing_capture": {
            "schema": "crusher/cabin-berthing-capture/v1",
            "legacy_berthing_field_semantics": "end_of_run",
            "initial_day0_epoch": 0,
            "end_of_run_epoch": 839,
            "initial_day0_captured": True,
        },
        "quarantine_crew_berthing_end_state": {
            "schema": "crusher/crew-berthing-end-state/v1",
            "berths_held": 0,
            "restored_epoch": 816,
            "active_at_end_of_run": False,
        },
        "rhythm": {"rhythm_active": True, "age_gated_events": ["sanctuary_open"]},
        "caregiver_numeric_band_active": True,
        "caregiver": {
            "active": True,
            "numeric_age_bands_present": ["5-17"],
            "coarse_age_mapping_present": True,
        },
    }


def _synthetic_iteration12_founder_cell(
    block_id: str,
    seed: int,
    *,
    before_share: float = 0.18,
    during_passenger: float = 250.0,
    passenger_t4: float = 0.46,
    crew_t4: float = 0.52,
) -> dict[str, Any]:
    spec = BLOCK_SPECS[block_id]
    pax_pos = 100
    crew_pos = 50
    pax_asym = int(round(pax_pos * passenger_t4))
    crew_asym = int(round(crew_pos * crew_t4))
    total_pos = pax_pos + crew_pos
    stratum = "ashore" if (seed - SEED_BASE) % 2 == 0 else "aboard"
    args = BASE_CAMPAIGN_SPEC["blocks"][block_id]["args"]
    observation_provenance, campaign_specimen_log = _specimen_evidence(
        pax_pos=pax_pos,
        crew_pos=crew_pos,
        pax_asym=pax_asym,
        crew_asym=crew_asym,
    )
    passenger_swabs = sum(1 for row in campaign_specimen_log if row["role"] == "passenger")
    crew_swabs = sum(1 for row in campaign_specimen_log if row["role"] == "crew")
    payload: dict[str, Any] = {
        "block_id": block_id,
        "campaign_id": CAMPAIGN_ID,
        "iteration12_design_sha256": iteration12_design_sha256(DESIGN_PATH),
        "execution_provenance": {
            "engine_git_sha": TEST_ENGINE_GIT_SHA,
            "engine_tree_sha256": TEST_ENGINE_TREE_SHA256,
            "campaign_image_digest": TEST_IMAGE_DIGEST,
            "completed_at_utc": "2026-12-30T00:00:00+00:00",
            "entrypoint": {"block_args_sha256": canonical_args_sha256(args)},
            "batch": {"job_id": f"job-{block_id}-{seed}", "job_queue": BASE_CAMPAIGN_SPEC["queue"]},
        },
        "biology_seed": seed,
        "is_founder": True,
        "infections_total": 12,
        "prestratified_kagoshima_stratum": stratum,
        "kagoshima_stratum_verified": True,
        "num_epochs": 840,
        "epoch_duration_hours": 1.0,
        "exposure_cap_status": {"platform_id": "diamond_princess"},
        "quarantine_witness": {
            "protocol_id": "SOP-017-DEDDEPT",
            "window_days": [16, spec["sop017_deddept_end_day"]],
            "activated": True,
        },
        "infections_before_quarantine": 1,
        "aboard_total": 3711,
        "contrast_id": spec["contrast_id"],
        "arm_label": spec["arm_label"],
        "arm_id": "arm_2_3_agnostic",
        "crn_paired": True,
        "cell": {
            "block_id": block_id,
            "contrast_id": spec["contrast_id"],
            "arm_label": spec["arm_label"],
            "arm_id": "arm_2_3_agnostic",
            "crn_paired": True,
            "seed": seed,
            "biology_seed": seed,
            "infection_age_days": 2.8,
            "prestratified_kagoshima_stratum": stratum,
            "kagoshima_stratum_verified": True,
        },
        "seed_ring": {
            "seeded_count": 1,
            "aboard_window_acquisitions": 10,
            "seeded_hosts": [{"agent_id": 1, "infection_age_days": 2.8}],
        },
        "observables": {
            "before_share_lag_0d": before_share,
            "during_passenger": during_passenger,
            "capture_serial_icc": 0.72,
        },
        "covid_t4": {
            "positive_specimens": total_pos,
            "currently_symptomatic": total_pos - pax_asym - crew_asym,
        },
        "mizumoto_day31_t4": {
            "through_day": 31,
            "crew_wave_excluded": True,
            "positive_specimens": total_pos,
            "currently_symptomatic": total_pos - pax_asym - crew_asym,
        },
        "role_stratified_day31": {
            "through_day": 31,
            "crew_wave_excluded": True,
            "total_swabs": passenger_swabs + crew_swabs,
            "total_positives": total_pos,
            "passenger": {
                "swabs": passenger_swabs,
                "positive_specimens": pax_pos,
                "positivity_rate": pax_pos / passenger_swabs,
                "positive_share_of_total": pax_pos / total_pos,
                "currently_symptomatic": pax_pos - pax_asym,
                "currently_asymptomatic": pax_asym,
                "subclinical_positives": 0,
                "t4_asymptomatic_share": passenger_t4,
            },
            "crew": {
                "swabs": crew_swabs,
                "positive_specimens": crew_pos,
                "positivity_rate": crew_pos / crew_swabs,
                "positive_share_of_total": crew_pos / total_pos,
                "currently_symptomatic": crew_pos - crew_asym,
                "currently_asymptomatic": crew_asym,
                "subclinical_positives": 0,
                "t4_asymptomatic_share": crew_t4,
            },
        },
        "infection_truth": {
            "schema": "crusher/covid-infection-truth/v1",
            "pathogen_id": "sars_cov2_resp",
            "n_infection_records": 3,
            "n_infection_records_with_incubation": 3,
            "n_infection_records_missing_incubation": 0,
            "n_multi_episode_infection_records": 0,
            "episode_count_by_agent": {"1": 1, "2": 1, "3": 1},
            "incubation_days_by_agent": {"1": 5.8, "2": 3.0, "3": 4.2},
        },
        "passive_transmission_tree": [
            {
                "epoch": 24,
                "pathogen_id": "sars_cov2_resp",
                "source_agent_id": 1,
                "target_agent_id": 2,
                "dominant_pathway": "droplet:sars_cov2_resp",
                "zone": "PC_D11_S_A",
                "generation": 1,
                "emitter_class": "passenger",
                "superinfection": False,
            },
            {
                "epoch": 120,
                "pathogen_id": "sars_cov2_resp",
                "source_agent_id": 2,
                "target_agent_id": 3,
                "dominant_pathway": "droplet:sars_cov2_resp",
                "zone": "PC_D11_S_A",
                "generation": 2,
                "emitter_class": "passenger",
                "superinfection": False,
            },
        ],
        "observation_provenance": observation_provenance,
        "campaign_specimen_log": campaign_specimen_log,
        "regime1_witness": _iteration12_witness(block_id, seed),
    }
    payload["realized_generation_time_d0_15"] = extract_cell_realized_generation_time(payload)
    payload["cohort_forward_generation_time"] = extract_cell_cohort_forward_generation_time(payload)
    return payload


def test_manifest_and_design_pinned_pre_execution_structure() -> None:
    spec = json.loads(CAMPAIGN_PATH.read_text(encoding="utf-8"))
    design = json.loads(DESIGN_PATH.read_text(encoding="utf-8"))
    validate_iteration12_design_constants(design)

    assert spec["name"] == CAMPAIGN_NAME
    assert design["campaign_id"] == CAMPAIGN_ID
    assert spec["campaign_class"] == "exploratory_diagnostic"
    assert spec["lifecycle_status"] == "executed_matrix_complete"
    assert spec["status"] == "completed"
    assert spec["require_image_digest"] is True
    assert spec["require_engine_git_sha"] is True
    assert spec["require_engine_tree_sha256"] is True
    assert spec["require_multiday_canary_saturation"] is True
    assert spec["saturation_canary_min_days"] == 16
    assert spec["saturation_canary_aggregation"] == {
        "statistic": "cohort_median",
        "ceiling": 0.25,
        "completeness": "all_validated_cohort_cells_required",
        "single_cell_semantics": "median_equals_cell_value",
        "upper_tail_fields": "diagnostic_only",
        "catastrophic_single_cell_ceiling": None,
    }
    assert spec["storage_contract"]["artifact_form"] == "per-cell JSON objects, not zip archives"
    assert spec["storage_contract"]["serialization"] == (
        "pretty-printed UTF-8 per-cell JSON object with trailing newline, "
        "matching canonical entrypoint artifact formatting"
    )
    assert spec["engine_tree_sha256"] is not None
    assert campaign_execution_pin_errors(spec) == []
    assert spec["execution_lock"] == {
        "submission_blocked_until_image_digest_and_engine_git_sha_are_pinned": True,
        "engine_tree_sha256_pin_required": True,
        "production_fanout_authorized": True,
        "authorized_single_child_canaries": {
            block_id: [0]
            for block_id in BLOCK_SPECS
        },
        "authorized_canary_arrays": {
            "c1sym_disembark_on_end34_empirical_t2320": [20],
        },
    }
    assert spec["firewall"]["gm_blind_val_02_sealed"] is True
    assert spec["firewall"]["theta_selection_performed"] is False
    assert design["theta_lattice_rationale"].startswith("Single reference theta")
    assert design["presymptomatic_lead_time_audit_decision"]["proposal_status"] == (
        "rejected_as_literature_grounded_simulation_contrast"
    )
    assert design["diagnostic_definitions"]["cohort_forward"]["follow_through_day"] == 25
    assert design["diagnostic_definitions"]["cohort_forward"]["source_cohorts"] == [
        "imported_seed",
        "d0_5",
        "d6_10",
    ]

    blocks = spec["blocks"]
    assert len(blocks) == 4
    assert sum(len(block["seeds"]) for block in blocks.values()) == 4 * N_PAIRED_SEEDS == 640
    scalar_types = (str, bool, int, float)
    for block_id, block in blocks.items():
        assert block["worker"] == "campaigns/covid/iteration12_paired_exploratory_v1/runner.py"
        expected_sizes = [20] if block_id == "c1sym_disembark_on_end34_empirical_t2320" else []
        assert block["prereceipt_canary_sizes"] == expected_sizes
        assert len(block["seeds"]) == N_PAIRED_SEEDS
        assert block["seeds"][0] == SEED_BASE
        assert len(set(block["seeds"])) == N_PAIRED_SEEDS
        assert sum((seed - SEED_BASE) % 2 == 0 for seed in block["seeds"]) == N_PAIRED_SEEDS // 2
        for value in block["args"].values():
            assert isinstance(value, scalar_types), block_id
            if isinstance(value, float):
                assert math.isfinite(value), block_id
    assert {test["id"] for test in PRIMARY_TESTS} == {
        "subclin_passenger_day31_t4_sign",
        "subclin_crew_day31_t4_sign",
        "c1sym_before_share_sign",
        "c1sym_during_passenger_sign",
    }
    power = design["power_analysis"]
    assert power["holm_family_size"] == 4
    assert power["exact_powers_at_p1_0p7"]["n160"] == pytest.approx(0.99555)
    assert {row["name"] for row in power["tests"]} == {test["id"] for test in PRIMARY_TESTS}
    assert set(design["evidence_contract"]) == {
        "scalar_only_block_args",
        "canonical_receipt_compatibility",
        "role_key_consistency",
        "nondegeneracy_criteria",
        "platform_realization_checks",
        "fail_closed_reduction",
    }
    assert set(design["admissibility_failure_taxonomy"]) == {
        "admissible_cell",
        "scientifically_inadmissible_cell",
        "batch_or_worker_failure",
        "duplicate_or_unfrozen_evidence",
        "zero_infection_cell",
        "nonfounder_cell",
        "undefined_endpoint",
        "degenerate_canary",
        "saturation_burnout",
        "operational_receipt_failure",
        "analysis_outcome_not_failure",
    }
    broken = copy.deepcopy(design)
    del broken["evidence_contract"]["scalar_only_block_args"]
    with pytest.raises(ValueError, match="evidence_contract keys differ"):
        validate_iteration12_design_constants(broken)


def _load_campaign_launcher() -> Any:
    module_path = REPO_ROOT / "scripts/campaign"
    loader = importlib.machinery.SourceFileLoader("iteration12_campaign_launcher", str(module_path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def test_submit_pin_resolution_requires_image_source_and_tree_when_declared() -> None:
    launcher = _load_campaign_launcher()
    spec = _pinned_iteration12_campaign_spec()

    sep, ref = launcher._resolve_pinned_image(spec)
    assert (sep, ref) == ("@", TEST_IMAGE_DIGEST)

    for key, message in (
        ("image_digest", "image_digest is required"),
        ("engine_git_sha", "engine_git_sha is required"),
        ("engine_tree_sha256", "engine_tree_sha256 is required"),
    ):
        partial = copy.deepcopy(spec)
        partial[key] = None
        with pytest.raises(SystemExit, match=message):
            launcher._resolve_pinned_image(partial)


def test_execution_lock_requires_explicit_human_authorization_for_production_fanout() -> None:
    launcher = _load_campaign_launcher()
    campaign = json.loads(CAMPAIGN_PATH.read_text(encoding="utf-8"))
    canonical = "c1sym_disembark_on_end34_empirical_t2320"

    launcher._enforce_execution_lock(
        SimpleNamespace(register_only=False, canary=True, block=canonical, index=0),
        campaign,
        None,
    )
    launcher._enforce_execution_lock(
        SimpleNamespace(register_only=False, canary=True, block=canonical, index=0),
        campaign,
        20,
    )

    with pytest.raises(SystemExit, match="single-child operational canary"):
        launcher._enforce_execution_lock(
            SimpleNamespace(register_only=False, canary=True, block=canonical, index=1),
            campaign,
            None,
        )
    with pytest.raises(SystemExit, match="multi-child canary"):
        launcher._enforce_execution_lock(
            SimpleNamespace(register_only=False, canary=True, block=canonical, index=0),
            campaign,
            21,
        )
    with pytest.raises(SystemExit, match="multi-child canary"):
        launcher._enforce_execution_lock(
            SimpleNamespace(
                register_only=False,
                canary=True,
                block="subclin_legacy_empirical_t2320",
                index=0,
            ),
            campaign,
            20,
        )
    production = SimpleNamespace(register_only=False, canary=False, block=canonical, index=0)
    launcher._enforce_execution_lock(production, campaign, 160)

    unauthorized = copy.deepcopy(campaign)
    unauthorized["execution_lock"]["production_fanout_authorized"] = False
    with pytest.raises(SystemExit, match="production fan-out is not authorized"):
        launcher._enforce_execution_lock(production, unauthorized, 160)


def test_tier1_static_gate_passes_with_real_pins_and_rejects_null_pins() -> None:
    spec = json.loads(CAMPAIGN_PATH.read_text(encoding="utf-8"))
    unpinned_spec = copy.deepcopy(spec)
    unpinned_spec["image_digest"] = None
    unpinned_spec["engine_git_sha"] = None
    unpinned_spec["engine_tree_sha256"] = None
    unpinned = run_tier1_manifest_gate(
        unpinned_spec,
        block_name="subclin_legacy_empirical_t2320",
        repo_root=REPO_ROOT,
    )
    assert not unpinned.passed
    failed = [check.name for check in unpinned.checks if not check.passed]
    assert failed == ["manifest_pins"]

    for block_id in spec["blocks"]:
        gate = run_tier1_manifest_gate(spec, block_name=block_id, repo_root=REPO_ROOT)
        assert gate.passed, [check.detail for check in gate.checks if not check.passed]


def test_full_four_tier_zero_epoch_launch_gate_on_synthetically_pinned_manifest() -> None:
    """A synthetically pinned in-memory copy passes all Launch Gate tiers without stepping epochs."""
    pinned = _pinned_iteration12_campaign_spec()
    for block_id in pinned["blocks"]:
        report = run_launch_gate(
            "covid/iteration12_paired_exploratory_v1",
            pinned,
            block_name=block_id,
            repo_root=REPO_ROOT,
            campaign_dir=CAMPAIGN_DIR,
            dry_run_epochs=0,
        )
        assert report.passed, f"Launch Gate failed on {block_id}: {report}"


def test_tier15_static_anticheat_gate_passes_for_all_blocks() -> None:
    spec = json.loads(CAMPAIGN_PATH.read_text(encoding="utf-8"))
    for block_id in spec["blocks"]:
        gate = run_tier15_anticheat_gate(spec, block_name=block_id, repo_root=REPO_ROOT)
        assert gate.passed, [check.detail for check in gate.checks if not check.passed]


def test_scripts_campaign_describe_and_entry_argv(tmp_path: Path) -> None:
    res = subprocess.run(
        [sys.executable, "scripts/campaign", "describe", "covid/iteration12_paired_exploratory_v1"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, res.stderr
    assert CAMPAIGN_NAME in res.stdout

    spec = json.loads(CAMPAIGN_PATH.read_text(encoding="utf-8"))
    for block_id, frozen_block in spec["blocks"].items():
        ns = type("Args", (), {"block": block_id})()
        build_argv(ns, frozen_block, frozen_block["seeds"][0], tmp_path)

    block_id = "subclin_clinical_only_empirical_t2320"
    ns = type("Args", (), {"block": block_id})()
    cmd, artifact = build_argv(ns, spec["blocks"][block_id], SEED_BASE, tmp_path)
    assert cmd[1] == "campaigns/covid/iteration12_paired_exploratory_v1/runner.py"
    assert cmd[cmd.index("--subclinical-predicate-mode") + 1] == "clinical_only"
    assert cmd[cmd.index("--sop017-deddept-end-day") + 1] == "30"
    assert cmd[cmd.index("--dp-feb19-21-disembarkation") + 1] == "false"
    assert artifact == tmp_path / block_id / f"cell_{block_id}_{SEED_BASE}.json"

    mutated = copy.deepcopy(spec["blocks"][block_id])
    mutated["args"]["subclinical_predicate_mode"] = "legacy"
    with pytest.raises(ValueError, match="do not match frozen design"):
        build_argv(ns, mutated, SEED_BASE, tmp_path)


def test_resolve_block_spec_fail_closed_and_exact_seed_pairing() -> None:
    design = load_iteration12_design()
    with pytest.raises(ValueError, match="Unknown Iteration 1.2 COVID block_id"):
        resolve_iteration12_block_spec("missing", SEED_BASE, design=design)
    with pytest.raises(ValueError, match="not in the pre-registered seed list"):
        resolve_iteration12_block_spec("subclin_legacy_empirical_t2320", 999999, design=design)
    seed_lists = [tuple(block["seeds"]) for block in design["blocks"].values()]
    assert len(set(seed_lists)) == 1


def test_run_spec_wiring_for_coherent_subclinical_and_symmetric_c1() -> None:
    clinical = BLOCK_SPECS["subclin_clinical_only_empirical_t2320"]
    c1_off = BLOCK_SPECS["c1sym_disembark_off_end34_empirical_t2320"]
    c1_on = BLOCK_SPECS["c1sym_disembark_on_end34_empirical_t2320"]
    raw_clinical = build_iteration12_covid_run_spec(
        clinical["block_id"], SEED_BASE, num_epochs=0, runtime_args=_runtime_args(clinical),
    )
    raw_off = build_iteration12_covid_run_spec(
        c1_off["block_id"], SEED_BASE, num_epochs=0, runtime_args=_runtime_args(c1_off),
    )
    raw_on = build_iteration12_covid_run_spec(
        c1_on["block_id"], SEED_BASE, num_epochs=0, runtime_args=_runtime_args(c1_on),
    )
    assert raw_clinical["config_overrides"]["syndromic"]["subclinical_predicate_mode"] == "clinical_only"
    assert raw_clinical["catalog"]["platform_id"] == "diamond_princess"
    for raw in (raw_clinical, raw_off, raw_on):
        entry = raw["config_overrides"]["scenario_schedule"]["protocols"][0]
        assert entry["protocol_id"] == "SOP-017-DEDDEPT"
    assert raw_clinical["config_overrides"]["scenario_schedule"]["protocols"][0]["end_day"] == 30
    assert raw_off["config_overrides"]["scenario_schedule"]["protocols"][0]["end_day"] == 34
    assert raw_on["config_overrides"]["scenario_schedule"]["protocols"][0]["end_day"] == 34
    off_days = {
        int(row["voyage_day"])
        for row in raw_off["config_overrides"]["voyage"]["disembarkation_schedule"]["milestones"]
    }
    on_days = {
        int(row["voyage_day"])
        for row in raw_on["config_overrides"]["voyage"]["disembarkation_schedule"]["milestones"]
    }
    assert off_days.isdisjoint({30, 31, 32})
    assert {30, 31, 32} <= on_days
    for cls in raw_clinical["config_overrides"]["ship_graph"]["agent_classes"]:
        assert "cabin_occupancy_distribution" in cls

    bad_args = _runtime_args(clinical) | {"subclinical_predicate_mode": "legacy"}
    with pytest.raises(ValueError, match="!= frozen"):
        build_iteration12_covid_run_spec(
            clinical["block_id"], SEED_BASE, num_epochs=0, runtime_args=bad_args,
        )


def test_explicit_schedule_end_day_override_is_exact_and_fail_closed() -> None:
    cfg = {
        "scenario_schedule": {
            "protocols": [{"protocol_id": "SOP-017-DEDDEPT", "start_day": 16, "end_day": 30}],
        },
    }
    out = apply_scheduled_protocol_end_day(
        cfg,
        protocol_id="SOP-017-DEDDEPT",
        end_day=34,
    )
    assert out["scenario_schedule"]["protocols"][0]["end_day"] == 34
    assert cfg["scenario_schedule"]["protocols"][0]["end_day"] == 30
    with pytest.raises(ValueError, match="exactly one"):
        apply_scheduled_protocol_end_day(
            {"scenario_schedule": {"protocols": []}},
            protocol_id="SOP-017-DEDDEPT",
            end_day=34,
        )
    duplicated = copy.deepcopy(cfg)
    duplicated["scenario_schedule"]["protocols"].append(
        {"protocol_id": "SOP-017-DEDDEPT", "start_day": 16, "end_day": 30},
    )
    with pytest.raises(ValueError, match="exactly one"):
        apply_scheduled_protocol_end_day(
            duplicated,
            protocol_id="SOP-017-DEDDEPT",
            end_day=34,
        )
    with pytest.raises(ValueError, match="precedes start_day"):
        apply_scheduled_protocol_end_day(
            cfg,
            protocol_id="SOP-017-DEDDEPT",
            end_day=15,
        )


def test_zero_epoch_runner_emits_namespaced_berthing_truth_and_forward_gt(tmp_path: Path) -> None:
    clinical = BLOCK_SPECS["subclin_clinical_only_empirical_t2320"]
    payload = run_iteration12_covid_cell(
        clinical["block_id"],
        SEED_BASE,
        num_epochs=0,
        runtime_args=_runtime_args(clinical),
    )
    witness = payload["regime1_witness"]
    assert payload["campaign_id"] == CAMPAIGN_ID
    assert witness["realized_arm_controls"]["subclinical_predicate_mode"] == "clinical_only"
    assert witness["disembarkation_schedule"]["sop017_deddept_end_day"] == 30
    assert witness["berthing_initial_day0"] == witness["berthing_end_of_run"]
    assert witness["berthing"] == witness["berthing_end_of_run"]
    assert witness["berthing_capture"] == {
        "schema": "crusher/cabin-berthing-capture/v1",
        "legacy_berthing_field_semantics": "end_of_run",
        "initial_day0_epoch": 0,
        "end_of_run_epoch": 0,
        "initial_day0_captured": True,
    }
    assert payload["infection_truth"]["schema"] == "crusher/covid-infection-truth/v1"
    assert payload["infection_truth"]["n_infection_records_with_incubation"] == len(
        payload["infection_truth"]["incubation_days_by_agent"],
    )
    assert payload["cohort_forward_generation_time"]["schema"] == "crusher/cohort-forward-generation-time/v1"
    assert _backward_gt_consistency_issues(payload) == []
    assert _forward_gt_consistency_issues(payload) == []

    artifact = write_iteration12_cell_payload(payload, tmp_path, clinical["block_id"], SEED_BASE)
    artifact_text = artifact.read_text(encoding="utf-8")
    assert artifact.name == f"cell_{clinical['block_id']}_{SEED_BASE}.json"
    assert artifact_text.endswith("\n")
    roundtripped = json.loads(artifact_text)
    assert roundtripped["campaign_id"] == CAMPAIGN_ID
    assert _backward_gt_consistency_issues(roundtripped) == []
    assert _forward_gt_consistency_issues(roundtripped) == []

    c1_off = BLOCK_SPECS["c1sym_disembark_off_end34_empirical_t2320"]
    payload_off = run_iteration12_covid_cell(
        c1_off["block_id"],
        SEED_BASE,
        num_epochs=0,
        runtime_args=_runtime_args(c1_off),
    )
    assert payload_off["regime1_witness"]["disembarkation_schedule"]["sop017_deddept_end_day"] == 34
    assert payload_off["regime1_witness"]["realized_disembarkation_armed"] is False


def test_step1_swab_allocation_decodes_observation_tuple_schema() -> None:
    schema = [
        "simulated_day",
        "channel",
        "wave",
        "tier",
        "indication",
        "host_id",
        "host_role",
        "infection_acquisition_day_or_uninfected",
        "days_since_infection_at_draw",
        "declared_assay_sensitivity_at_age",
        "assay_positive",
        "already_laboratory_confirmed",
        "prior_negative_specimen",
        "counted_in_published_capacity",
        "infection_status",
    ]

    def row(day, wave, tier, role, positive, prior_negative, counted=True):
        return [
            day,
            "campaign",
            wave,
            tier,
            tier,
            1,
            role,
            10,
            2,
            0.5,
            positive,
            False,
            prior_negative,
            counted,
            "infected",
        ]

    cell = {
        "observation_provenance": {
            "tuple_schema": schema,
            "specimens": [
                row(16, "", "symptomatic_or_contact", "passenger", True, False),
                row(17, "", "symptomatic_or_contact", "passenger", False, True),
                row(18, "", "age_75_plus", "passenger", True, False),
                row(34, "crew_wave", "symptomatic_or_contact", "crew", True, False),
                row(20, "", "symptomatic_or_contact", "crew", True, False),
            ],
        },
    }
    out = extract_step1_swab_allocation(cell)
    assert out["passenger"] == {
        "swabs": 2,
        "first_pass_swabs": 1,
        "retest_swabs": 1,
        "positives": 1,
        "positive_share": 0.5,
    }
    assert out["crew"]["swabs"] == 1
    assert out["crew"]["positives"] == 1
    assert out["total"]["swabs"] == 3
    assert out["total"]["positives"] == 2


def _synthetic_cells_by_block() -> dict[str, list[dict[str, Any]]]:
    cells_by_block: dict[str, list[dict[str, Any]]] = {bid: [] for bid in BLOCK_SPECS}
    for index in range(N_PAIRED_SEEDS):
        seed = SEED_BASE + index
        jitter = 0.1 * index
        cells_by_block["subclin_legacy_empirical_t2320"].append(
            _synthetic_iteration12_founder_cell(
                "subclin_legacy_empirical_t2320",
                seed,
                before_share=0.18,
                during_passenger=250.0 + jitter,
                passenger_t4=0.46,
                crew_t4=0.52,
            ),
        )
        cells_by_block["subclin_clinical_only_empirical_t2320"].append(
            _synthetic_iteration12_founder_cell(
                "subclin_clinical_only_empirical_t2320",
                seed,
                before_share=0.18,
                during_passenger=250.0 + jitter,
                passenger_t4=0.42,
                crew_t4=0.52,
            ),
        )
        cells_by_block["c1sym_disembark_off_end34_empirical_t2320"].append(
            _synthetic_iteration12_founder_cell(
                "c1sym_disembark_off_end34_empirical_t2320",
                seed,
                before_share=0.18,
                during_passenger=250.0 + jitter,
                passenger_t4=0.46,
                crew_t4=0.52,
            ),
        )
        cells_by_block["c1sym_disembark_on_end34_empirical_t2320"].append(
            _synthetic_iteration12_founder_cell(
                "c1sym_disembark_on_end34_empirical_t2320",
                seed,
                before_share=0.16,
                during_passenger=225.0 + jitter,
                passenger_t4=0.46,
                crew_t4=0.52,
            ),
        )
    return cells_by_block


def test_readout_synthetic_full_evidence_passes_and_reports_paired_effects(tmp_path: Path) -> None:
    cells_by_block = _synthetic_cells_by_block()
    pinned_path = tmp_path / "campaign.pinned.json"
    pinned_path.write_text(
        json.dumps(_pinned_iteration12_campaign_spec(), indent=2) + "\n",
        encoding="utf-8",
    )
    report = evaluate_iteration12_covid(
        cells_by_block,
        design_path=DESIGN_PATH,
        campaign_path=pinned_path,
    )
    assert report["valid"] is True, report["errors"]
    assert report["errors"] == []
    assert report["theta_selection_performed"] is False
    assert report["primary_attribution"]["family_size"] == 4

    block = report["blocks"]["subclin_legacy_empirical_t2320"]
    assert block["cells_present"] == N_PAIRED_SEEDS
    assert block["n_founders"] == N_PAIRED_SEEDS
    assert block["step1_swab_allocation"]["passenger"]["swabs"]["median"] == 2.0
    assert block["step1_swab_allocation"]["crew"]["swabs"]["median"] == 1.0
    assert block["step1_swab_allocation"]["total"]["positives"]["median"] == 2.0
    saturation = block["saturation_diagnostics"]
    assert saturation["statistic"] == "cohort_median_pre_day16_attack_rate"
    assert saturation["median_pre_day16_attack_rate"] == pytest.approx(1.0 / 3711.0)
    assert saturation["max_pre_day16_attack_rate"] == pytest.approx(1.0 / 3711.0)
    assert saturation["upper_tail_count_diagnostic_only"] == 0
    assert saturation["cohort_median_within_ceiling"] is True
    forward = block["cohort_forward_generation_time"]
    assert forward["overall"]["n_edges_total"] == 2 * N_PAIRED_SEEDS
    assert forward["overall"]["edge_weighted_mean_days"] is not None
    assert forward["short_incubation_source"]["coverage"] == "complete"
    assert forward["short_incubation_source"]["n_short_incubation_source_edges"] == N_PAIRED_SEEDS

    rows = {
        row["name"]: row
        for row in report["primary_attribution"]["tests"]
    }
    assert rows["subclin_passenger_day31_t4_sign"]["n_nonzero"] == N_PAIRED_SEEDS
    assert rows["subclin_passenger_day31_t4_sign"]["attribution_status"] == "large_consistent_attributed"
    assert rows["subclin_crew_day31_t4_sign"]["attribution_status"] == "insufficient_nonzero_paired_deltas"
    assert rows["c1sym_before_share_sign"]["attribution_status"] == "large_consistent_attributed"
    assert rows["c1sym_during_passenger_sign"]["attribution_status"] == "large_consistent_attributed"


def test_readout_nonfounder_scarcity_is_estimability_outcome_not_evidence_corruption(tmp_path: Path) -> None:
    """Complete valid but nonfounder-sparse evidence is valid and primarily non-estimable."""
    cells_by_block = _synthetic_cells_by_block()
    for cells in cells_by_block.values():
        for cell in cells:
            cell["is_founder"] = False
            cell["seed_ring"]["aboard_window_acquisitions"] = 0
    report = evaluate_iteration12_covid(
        cells_by_block,
        campaign_path=_write_pinned_campaign_copy(tmp_path),
    )
    assert report["valid"] is True, report["errors"]
    statuses = {
        row["name"]: row["attribution_status"]
        for row in report["primary_attribution"]["tests"]
    }
    assert set(statuses.values()) == {"insufficient_founder_evidence"}
    assert all(
        audit["n_founders"] == 0 and audit["complete"] is True
        for audit in report["completeness"].values()
    )


def _write_cell_artifacts(cells: list[dict[str, Any]], cells_dir: Path) -> None:
    for cell in cells:
        block_id = str(cell["block_id"])
        seed = int(cell["cell"]["seed"])
        out_dir = cells_dir / block_id
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / f"cell_{block_id}_{seed}.json").write_text(
            json.dumps(cell, indent=2) + "\n",
            encoding="utf-8",
        )


def test_validate_scientific_canary_receipt_is_launch_gate_compatible(tmp_path: Path) -> None:
    canary_block = "c1sym_disembark_on_end34_empirical_t2320"
    cells = [
        _synthetic_iteration12_founder_cell(
            canary_block,
            SEED_BASE + index,
            before_share=0.16,
            during_passenger=225.0 + 0.1 * index,
        )
        for index in range(20)
    ]
    cells_dir = tmp_path / "cells"
    _write_cell_artifacts(cells, cells_dir)
    pinned_path = tmp_path / "campaign.pinned.json"
    pinned_path.write_text(
        json.dumps(_pinned_iteration12_campaign_spec(), indent=2) + "\n",
        encoding="utf-8",
    )
    receipt = validate_iteration12_artifacts(
        cells_dir,
        pinned_path,
        DESIGN_PATH,
        mode="scientific_canary",
    )
    assert receipt["valid"] is True, receipt["errors"]
    assert receipt["canary_cells_validated"] == 20
    assert receipt["canary_nondegenerate"] is True
    assert receipt["canary_duration_days"] == 35.0
    assert receipt["saturation_passed"] is True
    assert receipt["campaign_image_digest"] == TEST_IMAGE_DIGEST
    assert receipt["campaign_engine_git_sha"] == TEST_ENGINE_GIT_SHA
    assert receipt["campaign_engine_tree_sha256"] == TEST_ENGINE_TREE_SHA256
    pinned = _pinned_iteration12_campaign_spec()
    assert validate_multiday_canary_receipt(
        receipt,
        pinned,
        pinned["blocks"][canary_block],
        block_name=canary_block,
    ) == []


def test_submit_receipt_gate_requires_tree_pin_when_campaign_declares_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    canary_block = "c1sym_disembark_on_end34_empirical_t2320"
    cells = [
        _synthetic_iteration12_founder_cell(
            canary_block,
            SEED_BASE + index,
            during_passenger=225.0 + 0.1 * index,
        )
        for index in range(20)
    ]
    cells_dir = tmp_path / "cells"
    _write_cell_artifacts(cells, cells_dir)
    pinned_path = _write_pinned_campaign_copy(tmp_path)
    receipt = validate_iteration12_artifacts(
        cells_dir,
        pinned_path,
        DESIGN_PATH,
        mode="scientific_canary",
    )
    assert receipt["valid"] is True, receipt["errors"]
    launcher = _load_campaign_launcher()
    monkeypatch.setattr(launcher, "_cli_input_roots", lambda: (str(tmp_path), str(REPO_ROOT)))
    pinned = _pinned_iteration12_campaign_spec()
    receipt_path = tmp_path / "receipt.json"
    receipt_path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    launcher._validate_canary_receipt(
        str(receipt_path),
        pinned,
        pinned["queue"],
        block_name=canary_block,
        block=pinned["blocks"][canary_block],
    )

    broken = dict(receipt)
    broken.pop("campaign_engine_tree_sha256", None)
    broken_path = tmp_path / "receipt.no-tree.json"
    broken_path.write_text(json.dumps(broken, indent=2) + "\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="missing execution pins"):
        launcher._validate_canary_receipt(
            str(broken_path),
            pinned,
            pinned["queue"],
            block_name=canary_block,
            block=pinned["blocks"][canary_block],
        )


def test_validate_operational_receipt_reports_actual_single_cell_block(tmp_path: Path) -> None:
    block_id = "subclin_clinical_only_empirical_t2320"
    cell = _synthetic_iteration12_founder_cell(block_id, SEED_BASE, during_passenger=250.0)
    cells_dir = tmp_path / "cells"
    _write_cell_artifacts([cell], cells_dir)
    pinned_path = tmp_path / "campaign.pinned.json"
    pinned_path.write_text(
        json.dumps(_pinned_iteration12_campaign_spec(), indent=2) + "\n",
        encoding="utf-8",
    )
    receipt = validate_iteration12_artifacts(
        cells_dir,
        pinned_path,
        DESIGN_PATH,
        mode="operational",
    )
    assert receipt["valid"] is True, receipt["errors"]
    assert receipt["validation_mode"] == "operational"
    assert receipt["canary_block"] == block_id
    assert receipt["canary_expected_size"] == 1
    assert receipt["canary_duration_days"] == 35.0
    assert receipt["saturation_passed"] is True
    pinned = _pinned_iteration12_campaign_spec()
    assert validate_multiday_canary_receipt(
        receipt,
        pinned,
        pinned["blocks"][block_id],
        block_name=block_id,
    ) == []


def test_validate_operational_rejects_non_index0_single_cell(tmp_path: Path) -> None:
    """Operational receipts prove the machine-authorized index-0 one-cell shape."""
    block_id = "subclin_clinical_only_empirical_t2320"
    cell = _synthetic_iteration12_founder_cell(block_id, SEED_BASE + 1)
    cells_dir = tmp_path / "cells"
    _write_cell_artifacts([cell], cells_dir)
    pinned_path = tmp_path / "campaign.pinned.json"
    pinned_path.write_text(
        json.dumps(_pinned_iteration12_campaign_spec(), indent=2) + "\n",
        encoding="utf-8",
    )
    receipt = validate_iteration12_artifacts(
        cells_dir,
        pinned_path,
        DESIGN_PATH,
        mode="operational",
    )
    assert receipt["valid"] is False
    assert any("authorized index-0 block canary" in error for error in receipt["errors"])


def test_validate_statically_rejects_execution_lock_shape_drift(tmp_path: Path) -> None:
    """Pre-authorization false remains fail-closed, and shape/pin lock drift is rejected."""
    cases = [
        ("production_fanout_authorized", False, "production_fanout_authorized"),
        ("submission_blocked_until_image_digest_and_engine_git_sha_are_pinned", False, "pre-pin submission block"),
        ("engine_tree_sha256_pin_required", False, "engine_tree_sha256_pin_required"),
    ]
    cells_dir = tmp_path / "cells"
    cells_dir.mkdir()
    for key, value, message in cases:
        mutated = _pinned_iteration12_campaign_spec()
        mutated["execution_lock"][key] = value
        campaign_path = tmp_path / f"campaign.{key}.json"
        campaign_path.write_text(json.dumps(mutated, indent=2) + "\n", encoding="utf-8")
        receipt = validate_iteration12_artifacts(
            cells_dir,
            campaign_path,
            DESIGN_PATH,
            mode="operational",
        )
        assert receipt["valid"] is False
        assert any(message in error for error in receipt["errors"])

    mutated = _pinned_iteration12_campaign_spec()
    mutated["execution_lock"]["authorized_canary_arrays"] = {
        "c1sym_disembark_on_end34_empirical_t2320": [20],
        "subclin_legacy_empirical_t2320": [20],
    }
    campaign_path = tmp_path / "campaign.array-drift.json"
    campaign_path.write_text(json.dumps(mutated, indent=2) + "\n", encoding="utf-8")
    receipt = validate_iteration12_artifacts(
        cells_dir,
        campaign_path,
        DESIGN_PATH,
        mode="operational",
    )
    assert receipt["valid"] is False
    assert any("authorized canary arrays mismatch" in error for error in receipt["errors"])


def test_validate_rejects_wrong_end_of_run_capture_epoch(tmp_path: Path) -> None:
    block_id = "subclin_clinical_only_empirical_t2320"
    cell = _synthetic_iteration12_founder_cell(block_id, SEED_BASE)
    cell["regime1_witness"]["berthing_capture"]["end_of_run_epoch"] = 840
    cells_dir = tmp_path / "cells"
    _write_cell_artifacts([cell], cells_dir)
    pinned_path = tmp_path / "campaign.pinned.json"
    pinned_path.write_text(
        json.dumps(_pinned_iteration12_campaign_spec(), indent=2) + "\n",
        encoding="utf-8",
    )
    receipt = validate_iteration12_artifacts(
        cells_dir,
        pinned_path,
        DESIGN_PATH,
        mode="operational",
    )
    assert receipt["valid"] is False
    assert any("end-of-run berthing capture epoch" in error for error in receipt["errors"])


def test_validate_accepts_empty_observation_rows_as_valid_zero_evidence_outcome(tmp_path: Path) -> None:
    """An empty specimen list is a possible zero-ascertainment outcome, not evidence corruption."""
    block_id = "subclin_clinical_only_empirical_t2320"
    cell = _synthetic_iteration12_founder_cell(block_id, SEED_BASE)
    cell["observation_provenance"]["specimens"] = []
    cell["campaign_specimen_log"] = []
    cell["covid_t4"]["positive_specimens"] = 0
    cell["covid_t4"]["currently_symptomatic"] = 0
    cell["mizumoto_day31_t4"]["positive_specimens"] = 0
    cell["mizumoto_day31_t4"]["currently_symptomatic"] = 0
    zero_role_summary = summarize_specimen_log_by_role([])
    zero_role_summary.pop("excluded_crew_wave_specimens", None)
    zero_role_summary.pop("excluded_post_day31_specimens", None)
    cell["role_stratified_day31"] = zero_role_summary
    cells_dir = tmp_path / "cells"
    _write_cell_artifacts([cell], cells_dir)
    pinned_path = tmp_path / "campaign.pinned.json"
    pinned_path.write_text(
        json.dumps(_pinned_iteration12_campaign_spec(), indent=2) + "\n",
        encoding="utf-8",
    )
    receipt = validate_iteration12_artifacts(
        cells_dir,
        pinned_path,
        DESIGN_PATH,
        mode="operational",
    )
    assert receipt["valid"] is True, receipt["errors"]


def test_validate_rejects_inconsistent_campaign_specimen_evidence(tmp_path: Path) -> None:
    """Raw specimen rows, compact observation provenance, and role summaries must agree."""
    block_id = "subclin_clinical_only_empirical_t2320"

    def write_and_validate(mutate: Any) -> list[str]:
        cell = _synthetic_iteration12_founder_cell(block_id, SEED_BASE)
        mutate(cell)
        cells_dir = tmp_path / "cells"
        for path in cells_dir.glob("*/*.json") if cells_dir.exists() else []:
            path.unlink()
        _write_cell_artifacts([cell], cells_dir)
        receipt = validate_iteration12_artifacts(
            cells_dir,
            _write_pinned_campaign_copy(tmp_path),
            DESIGN_PATH,
            mode="operational",
        )
        return receipt["errors"]

    errors = write_and_validate(
        lambda cell: cell["role_stratified_day31"]["passenger"].__setitem__("swabs", 999),
    )
    assert any("role_stratified_day31 is inconsistent" in error for error in errors)

    errors = write_and_validate(
        lambda cell: cell["observation_provenance"]["specimens"].pop(0),
    )
    assert any("specimen census differ" in error for error in errors)

    errors = write_and_validate(
        lambda cell: cell["campaign_specimen_log"][0].__setitem__("role", "Passenger"),
    )
    assert any("campaign specimen log row 0.role" in error for error in errors)


def test_validate_rejects_day31_symptomatic_total_inconsistency(tmp_path: Path) -> None:
    block_id = "subclin_clinical_only_empirical_t2320"
    cell = _synthetic_iteration12_founder_cell(block_id, SEED_BASE)
    cell["mizumoto_day31_t4"]["currently_symptomatic"] += 1
    cells_dir = tmp_path / "cells"
    _write_cell_artifacts([cell], cells_dir)
    receipt = validate_iteration12_artifacts(
        cells_dir,
        _write_pinned_campaign_copy(tmp_path),
        DESIGN_PATH,
        mode="operational",
    )
    assert receipt["valid"] is False
    assert any(
        "mizumoto_day31_t4 symptomatic positives do not match role-stratified total" in error
        for error in receipt["errors"]
    )


def test_validate_rejects_backward_gt_inconsistent_with_raw_lineage(tmp_path: Path) -> None:
    block_id = "subclin_clinical_only_empirical_t2320"
    cell = _synthetic_iteration12_founder_cell(block_id, SEED_BASE)
    cell["realized_generation_time_d0_15"]["overall"]["mean_days"] = 999.0
    cells_dir = tmp_path / "cells"
    _write_cell_artifacts([cell], cells_dir)
    receipt = validate_iteration12_artifacts(
        cells_dir,
        _write_pinned_campaign_copy(tmp_path),
        DESIGN_PATH,
        mode="operational",
    )
    assert receipt["valid"] is False
    assert any(
        "backward ADV-138 generation-time summary is inconsistent" in error
        for error in receipt["errors"]
    )


def test_validate_rejects_forward_gt_inconsistent_with_raw_lineage(tmp_path: Path) -> None:
    block_id = "subclin_clinical_only_empirical_t2320"
    cell = _synthetic_iteration12_founder_cell(block_id, SEED_BASE)
    cell["cohort_forward_generation_time"]["overall"]["mean_days"] = 999.0
    cell["generation_time_preprojection_contract_issues"] = []
    cells_dir = tmp_path / "cells"
    _write_cell_artifacts([cell], cells_dir)
    receipt = validate_iteration12_artifacts(
        cells_dir,
        _write_pinned_campaign_copy(tmp_path),
        DESIGN_PATH,
        mode="operational",
    )
    assert receipt["valid"] is False
    assert any(
        "cohort-forward generation-time summary is inconsistent" in error
        for error in receipt["errors"]
    )


def test_validate_rejects_malformed_passive_transmission_tree_row(tmp_path: Path) -> None:
    block_id = "subclin_clinical_only_empirical_t2320"
    cell = _synthetic_iteration12_founder_cell(block_id, SEED_BASE)
    del cell["passive_transmission_tree"][0]["zone"]
    cells_dir = tmp_path / "cells"
    _write_cell_artifacts([cell], cells_dir)
    receipt = validate_iteration12_artifacts(
        cells_dir,
        _write_pinned_campaign_copy(tmp_path),
        DESIGN_PATH,
        mode="operational",
    )
    assert receipt["valid"] is False
    assert any("frozen transmission-tree schema" in error for error in receipt["errors"])


def test_validate_rejects_unresolved_generation_time_lineage(tmp_path: Path) -> None:
    block_id = "subclin_clinical_only_empirical_t2320"
    cell = _synthetic_iteration12_founder_cell(block_id, SEED_BASE)
    cell["passive_transmission_tree"] = cell["passive_transmission_tree"][1:]
    cell.pop("realized_generation_time_d0_15", None)
    cell.pop("cohort_forward_generation_time", None)
    cell["realized_generation_time_d0_15"] = extract_cell_realized_generation_time(cell)
    cell["cohort_forward_generation_time"] = extract_cell_cohort_forward_generation_time(cell)
    cells_dir = tmp_path / "cells"
    _write_cell_artifacts([cell], cells_dir)
    receipt = validate_iteration12_artifacts(
        cells_dir,
        _write_pinned_campaign_copy(tmp_path),
        DESIGN_PATH,
        mode="operational",
    )
    assert receipt["valid"] is False
    assert any("unresolved" in error and "generation-time lineage" in error for error in receipt["errors"])


def test_validate_rejects_malformed_cell_metadata_without_crashing(tmp_path: Path) -> None:
    block_id = "subclin_clinical_only_empirical_t2320"
    cell = _synthetic_iteration12_founder_cell(block_id, SEED_BASE)
    cell["cell"] = ["malformed"]
    cells_dir = tmp_path / "cells"
    target_dir = cells_dir / block_id
    target_dir.mkdir(parents=True)
    (target_dir / f"cell_{block_id}_{SEED_BASE}.json").write_text(
        json.dumps(cell),
        encoding="utf-8",
    )
    receipt = validate_iteration12_artifacts(
        cells_dir,
        _write_pinned_campaign_copy(tmp_path),
        DESIGN_PATH,
        mode="operational",
    )
    assert receipt["valid"] is False
    assert receipt["errors"]


def test_validate_rejects_typed_observation_specimen_field_drift(tmp_path: Path) -> None:
    block_id = "subclin_clinical_only_empirical_t2320"
    cell = _synthetic_iteration12_founder_cell(block_id, SEED_BASE)
    cell["observation_provenance"]["specimens"][0][5] = True
    cells_dir = tmp_path / "cells"
    _write_cell_artifacts([cell], cells_dir)
    receipt = validate_iteration12_artifacts(
        cells_dir,
        _write_pinned_campaign_copy(tmp_path),
        DESIGN_PATH,
        mode="operational",
    )
    assert receipt["valid"] is False
    assert any("host_id malformed" in error for error in receipt["errors"])


def test_validate_rejects_observation_specimen_schema_drift(tmp_path: Path) -> None:
    block_id = "subclin_clinical_only_empirical_t2320"
    cell = _synthetic_iteration12_founder_cell(block_id, SEED_BASE)
    cell["observation_provenance"]["tuple_schema"] = list(reversed(_SPECIMEN_SCHEMA))
    cells_dir = tmp_path / "cells"
    _write_cell_artifacts([cell], cells_dir)
    pinned_path = tmp_path / "campaign.pinned.json"
    pinned_path.write_text(
        json.dumps(_pinned_iteration12_campaign_spec(), indent=2) + "\n",
        encoding="utf-8",
    )
    receipt = validate_iteration12_artifacts(
        cells_dir,
        pinned_path,
        DESIGN_PATH,
        mode="operational",
    )
    assert receipt["valid"] is False
    assert any("specimen tuple schema mismatch" in error for error in receipt["errors"])


def test_validate_rejects_seed_outside_frozen_cohort(tmp_path: Path) -> None:
    block_id = "subclin_clinical_only_empirical_t2320"
    cell = _synthetic_iteration12_founder_cell(block_id, 999999)
    cells_dir = tmp_path / "cells"
    _write_cell_artifacts([cell], cells_dir)
    pinned_path = tmp_path / "campaign.pinned.json"
    pinned_path.write_text(
        json.dumps(_pinned_iteration12_campaign_spec(), indent=2) + "\n",
        encoding="utf-8",
    )
    receipt = validate_iteration12_artifacts(
        cells_dir,
        pinned_path,
        DESIGN_PATH,
        mode="operational",
    )
    assert receipt["valid"] is False
    assert any("seed outside frozen block cohort" in error for error in receipt["errors"])


def test_validate_rejects_numeric_specimen_boolean_flags(tmp_path: Path) -> None:
    block_id = "subclin_clinical_only_empirical_t2320"
    cell = _synthetic_iteration12_founder_cell(block_id, SEED_BASE)
    cell["observation_provenance"]["specimens"][0][13] = 1
    cells_dir = tmp_path / "cells"
    _write_cell_artifacts([cell], cells_dir)
    pinned_path = tmp_path / "campaign.pinned.json"
    pinned_path.write_text(
        json.dumps(_pinned_iteration12_campaign_spec(), indent=2) + "\n",
        encoding="utf-8",
    )
    receipt = validate_iteration12_artifacts(
        cells_dir,
        pinned_path,
        DESIGN_PATH,
        mode="operational",
    )
    assert receipt["valid"] is False
    assert any(
        "counted_in_published_capacity is not boolean" in error
        for error in receipt["errors"]
    )


def test_validate_rejects_inconsistent_seed_identity_fields(tmp_path: Path) -> None:
    block_id = "subclin_clinical_only_empirical_t2320"
    cell = _synthetic_iteration12_founder_cell(block_id, SEED_BASE)
    cell["cell"]["seed"] = SEED_BASE + 1
    cells_dir = tmp_path / "cells"
    _write_cell_artifacts([cell], cells_dir)
    pinned_path = tmp_path / "campaign.pinned.json"
    pinned_path.write_text(
        json.dumps(_pinned_iteration12_campaign_spec(), indent=2) + "\n",
        encoding="utf-8",
    )
    receipt = validate_iteration12_artifacts(
        cells_dir,
        pinned_path,
        DESIGN_PATH,
        mode="operational",
    )
    assert receipt["valid"] is False
    assert any("inconsistent seed identity fields" in error for error in receipt["errors"])


def test_validate_rejects_realized_platform_mismatch(tmp_path: Path) -> None:
    block_id = "subclin_clinical_only_empirical_t2320"
    cell = _synthetic_iteration12_founder_cell(block_id, SEED_BASE)
    cell["exposure_cap_status"]["platform_id"] = "mega_cruise_5000"
    cells_dir = tmp_path / "cells"
    _write_cell_artifacts([cell], cells_dir)
    pinned_path = tmp_path / "campaign.pinned.json"
    pinned_path.write_text(
        json.dumps(_pinned_iteration12_campaign_spec(), indent=2) + "\n",
        encoding="utf-8",
    )
    receipt = validate_iteration12_artifacts(
        cells_dir,
        pinned_path,
        DESIGN_PATH,
        mode="operational",
    )
    assert receipt["valid"] is False
    assert any("realized platform" in error for error in receipt["errors"])


def test_validate_rejects_holdout_firewall_token_in_artifact(tmp_path: Path) -> None:
    block_id = "subclin_clinical_only_empirical_t2320"
    cell = _synthetic_iteration12_founder_cell(block_id, SEED_BASE)
    cell["unexpected_diagnostic"] = {"target": "covid.H5"}
    cells_dir = tmp_path / "cells"
    _write_cell_artifacts([cell], cells_dir)
    pinned_path = tmp_path / "campaign.pinned.json"
    pinned_path.write_text(
        json.dumps(_pinned_iteration12_campaign_spec(), indent=2) + "\n",
        encoding="utf-8",
    )
    receipt = validate_iteration12_artifacts(
        cells_dir,
        pinned_path,
        DESIGN_PATH,
        mode="operational",
    )
    assert receipt["valid"] is False
    assert any("holdout firewall token" in error for error in receipt["errors"])


def test_loader_pre_projection_marks_tampered_generation_time_summary(tmp_path: Path) -> None:
    block_id = "subclin_clinical_only_empirical_t2320"
    cell = _synthetic_iteration12_founder_cell(block_id, SEED_BASE)
    cell["cohort_forward_generation_time"]["overall"]["mean_days"] = 999.0
    cells_dir = tmp_path / "cells"
    _write_cell_artifacts([cell], cells_dir)
    loaded = _load_cells_by_block(cells_dir, [block_id])[block_id][0]
    assert any(
        "cohort-forward generation-time summary is inconsistent" in issue
        for issue in loaded["generation_time_preprojection_contract_issues"]
    )


def test_loader_missing_generation_time_summaries_fail_closed(tmp_path: Path) -> None:
    block_id = "subclin_clinical_only_empirical_t2320"
    cell = _synthetic_iteration12_founder_cell(block_id, SEED_BASE)
    del cell["realized_generation_time_d0_15"]
    del cell["cohort_forward_generation_time"]
    cells_dir = tmp_path / "cells"
    _write_cell_artifacts([cell], cells_dir)

    loaded = _load_cells_by_block(cells_dir, [block_id])[block_id][0]
    marker_issues = loaded["generation_time_preprojection_contract_issues"]
    assert "missing realized_generation_time_d0_15" in marker_issues
    assert "missing cohort_forward_generation_time" in marker_issues

    pinned_path = tmp_path / "campaign.pinned.json"
    pinned_path.write_text(
        json.dumps(_pinned_iteration12_campaign_spec(), indent=2) + "\n",
        encoding="utf-8",
    )
    report = evaluate_iteration12_covid(
        _load_cells_by_block(cells_dir, list(BLOCK_SPECS)),
        campaign_path=pinned_path,
        smoke_sample=True,
    )
    assert report["valid"] is False
    assert any("missing realized_generation_time_d0_15" in error for error in report["errors"])
    assert any("missing cohort_forward_generation_time" in error for error in report["errors"])


def _hide_role_summary_behind_contradictory_nested_mizumoto(cell: dict[str, Any]) -> None:
    original = copy.deepcopy(cell.pop("role_stratified_day31"))
    nested = {
        role: copy.deepcopy(original[role])
        for role in ("passenger", "crew")
    }
    for role, asymptomatic in (("passenger", 10), ("crew", 45)):
        positives = int(nested[role]["positive_specimens"])
        nested[role]["currently_asymptomatic"] = asymptomatic
        nested[role]["currently_symptomatic"] = positives - asymptomatic
        nested[role]["t4_asymptomatic_share"] = asymptomatic / positives
    cell["mizumoto_day31_t4"]["role_stratified"] = nested
    cell["mizumoto_day31_t4"]["currently_symptomatic"] = int(original["total_positives"]) - 10 - 45


def test_loader_rejects_missing_day31_role_summary_before_nested_projection(tmp_path: Path) -> None:
    victim_block = "subclin_clinical_only_empirical_t2320"
    cells = []
    victim = None
    for block_id in BLOCK_SPECS:
        cell = _synthetic_iteration12_founder_cell(block_id, SEED_BASE)
        if block_id == victim_block:
            victim = cell
        cells.append(cell)
    assert victim is not None
    _hide_role_summary_behind_contradictory_nested_mizumoto(victim)
    cells_dir = tmp_path / "cells"
    _write_cell_artifacts(cells, cells_dir)

    loaded = _load_cells_by_block(cells_dir, [victim_block])[victim_block][0]
    assert loaded["role_stratified_day31"]["passenger"]["t4_asymptomatic_share"] == pytest.approx(0.1)
    assert "missing or malformed role_stratified_day31" in loaded["specimen_log_preprojection_contract_issues"]

    pinned_path = tmp_path / "campaign.pinned.json"
    pinned_path.write_text(
        json.dumps(_pinned_iteration12_campaign_spec(), indent=2) + "\n",
        encoding="utf-8",
    )
    report = evaluate_iteration12_covid(
        _load_cells_by_block(cells_dir, list(BLOCK_SPECS)),
        campaign_path=pinned_path,
        smoke_sample=True,
    )
    assert report["valid"] is False
    assert any("missing or malformed role_stratified_day31" in error for error in report["errors"])


def test_loader_pre_projection_marks_malformed_tree_and_observation_rows(tmp_path: Path) -> None:
    block_id = "subclin_clinical_only_empirical_t2320"
    cell = _synthetic_iteration12_founder_cell(block_id, SEED_BASE)
    del cell["passive_transmission_tree"][0]["zone"]
    cell["observation_provenance"]["specimens"][0][5] = True
    cells_dir = tmp_path / "cells"
    _write_cell_artifacts([cell], cells_dir)
    loaded = _load_cells_by_block(cells_dir, [block_id])[block_id][0]
    assert any(
        "frozen transmission-tree schema" in issue
        for issue in loaded["transmission_tree_preprojection_contract_issues"]
    )
    assert any(
        "host_id malformed" in issue
        for issue in loaded["observation_provenance_preprojection_contract_issues"]
    )


def test_loader_preserves_step1_allocation_before_memory_projection(tmp_path: Path) -> None:
    block_id = "subclin_clinical_only_empirical_t2320"
    cell = _synthetic_iteration12_founder_cell(block_id, SEED_BASE)
    cells_dir = tmp_path / "cells"
    _write_cell_artifacts([cell], cells_dir)

    loaded = _load_cells_by_block(cells_dir, [block_id])[block_id][0]

    assert loaded["observation_provenance"] == {}
    allocation = loaded["step1_swab_allocation"]
    assert allocation["passenger"]["swabs"] == 2
    assert allocation["passenger"]["first_pass_swabs"] == 1
    assert allocation["passenger"]["retest_swabs"] == 1
    assert allocation["crew"]["swabs"] == 1
    assert allocation["total"]["swabs"] == 3


def test_loader_rejects_unknown_payload_block_inside_canonical_directory(tmp_path: Path) -> None:
    victim_block = "subclin_clinical_only_empirical_t2320"
    cells = [
        _synthetic_iteration12_founder_cell(block_id, SEED_BASE)
        for block_id in BLOCK_SPECS
        if block_id != victim_block
    ]
    victim = _synthetic_iteration12_founder_cell(victim_block, SEED_BASE)
    victim["block_id"] = "unfrozen_block"
    victim["cell"]["block_id"] = "unfrozen_block"
    cells_dir = tmp_path / "cells"
    _write_cell_artifacts(cells, cells_dir)
    victim_dir = cells_dir / victim_block
    victim_dir.mkdir(parents=True, exist_ok=True)
    (victim_dir / f"cell_{victim_block}_{SEED_BASE}.json").write_text(
        json.dumps(victim, indent=2) + "\n",
        encoding="utf-8",
    )

    pinned_path = tmp_path / "campaign.pinned.json"
    pinned_path.write_text(
        json.dumps(_pinned_iteration12_campaign_spec(), indent=2) + "\n",
        encoding="utf-8",
    )
    report = evaluate_iteration12_covid(
        _load_cells_by_block(cells_dir, list(BLOCK_SPECS)),
        campaign_path=pinned_path,
        smoke_sample=True,
    )

    assert report["valid"] is False
    assert any("top-level block_id does not match frozen block identity" in error for error in report["errors"])
    assert any("cell metadata block_id does not match frozen block identity" in error for error in report["errors"])


def test_loader_projected_smoke_readout_passes_end_to_end(tmp_path: Path) -> None:
    cells = []
    for block_id in BLOCK_SPECS:
        clinical = block_id == "subclin_clinical_only_empirical_t2320"
        c1_on = block_id == "c1sym_disembark_on_end34_empirical_t2320"
        cells.append(_synthetic_iteration12_founder_cell(
            block_id,
            SEED_BASE,
            before_share=0.16 if c1_on else 0.18,
            during_passenger=225.0 if c1_on else 250.0,
            passenger_t4=0.42 if clinical else 0.46,
        ))
    cells_dir = tmp_path / "cells"
    _write_cell_artifacts(cells, cells_dir)

    pinned_path = tmp_path / "campaign.pinned.json"
    pinned_path.write_text(
        json.dumps(_pinned_iteration12_campaign_spec(), indent=2) + "\n",
        encoding="utf-8",
    )
    loaded = _load_cells_by_block(cells_dir, list(BLOCK_SPECS))
    report = evaluate_iteration12_covid(loaded, campaign_path=pinned_path, smoke_sample=True)

    assert report["valid"] is True, report["errors"]
    assert report["blocks"]["subclin_clinical_only_empirical_t2320"]["step1_swab_allocation_totals"]["median"] == 3
    zero_diag = report["contrasts"]["subclinical_predicate_mode"]["zero_infection_diagnostics"]
    assert zero_diag["paired_seed_population"] == 1
    assert zero_diag["paired_both_zero_intersection_count"] == 0
    assert zero_diag["paired_either_zero_union_count"] == 0
    assert zero_diag["paired_neither_zero_count"] == 1

    block_id = "subclin_clinical_only_empirical_t2320"
    artifact_name = f"cell_{block_id}_{SEED_BASE}.json"
    source = cells_dir / block_id / artifact_name
    failed_copy = cells_dir / block_id / "failed" / "attempt-1" / artifact_name
    failed_copy.parent.mkdir(parents=True)
    failed_copy.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
    loaded = _load_cells_by_block(cells_dir, list(BLOCK_SPECS))
    report = evaluate_iteration12_covid(loaded, campaign_path=pinned_path, smoke_sample=True)
    assert report["valid"] is True, report["errors"]

    stray_copy = cells_dir / "stray" / artifact_name
    stray_copy.parent.mkdir(parents=True)
    stray_copy.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
    loaded = _load_cells_by_block(cells_dir, list(BLOCK_SPECS))
    report = evaluate_iteration12_covid(loaded, campaign_path=pinned_path, smoke_sample=True)
    assert report["valid"] is False
    assert any("duplicate seeds" in error for error in report["errors"])

    stray_copy.unlink()
    unknown_payload = json.loads(source.read_text(encoding="utf-8"))
    unknown_payload["block_id"] = "unfrozen_block"
    unknown_payload["cell"]["block_id"] = "unfrozen_block"
    unknown_path = cells_dir / "stray" / f"cell_unfrozen_block_{SEED_BASE}.json"
    unknown_path.write_text(json.dumps(unknown_payload, indent=2) + "\n", encoding="utf-8")
    loaded = _load_cells_by_block(cells_dir, list(BLOCK_SPECS))
    report = evaluate_iteration12_covid(loaded, campaign_path=pinned_path, smoke_sample=True)
    assert report["valid"] is False
    assert any("unrecognized cell artifacts outside frozen block payload contract" in error for error in report["errors"])
    assert report["input_artifact_audit"]["unrecognized_cells"] == 1
    assert report["input_artifact_audit"]["unrecognized_paths"] == [
        f"stray/cell_unfrozen_block_{SEED_BASE}.json",
    ]


def _make_missing_incubation_cell(
    *,
    num_epochs: int = 840,
    missing_agent_epoch: int = 839,
    add_outgoing_edge_from_missing: bool = False,
) -> dict[str, Any]:
    tree = [
        {"epoch": 40, "source_agent_id": 1, "target_agent_id": 2, "route": "aerosol", "superinfection": False},
        {
            "epoch": missing_agent_epoch,
            "source_agent_id": 2,
            "target_agent_id": 3,
            "route": "aerosol",
            "superinfection": False,
        },
    ]
    if add_outgoing_edge_from_missing:
        tree.append(
            {
                "epoch": missing_agent_epoch,
                "source_agent_id": 3,
                "target_agent_id": 4,
                "route": "aerosol",
                "superinfection": False,
            },
        )
    episode_counts = {"1": 1, "2": 1, "3": 1}
    incubation = {"1": 5.8, "2": 3.0}
    if add_outgoing_edge_from_missing:
        episode_counts["4"] = 1
        incubation["4"] = 4.1
    return {
        "num_epochs": num_epochs,
        "seed_ring": {
            "seeded_count": 1,
            "seeded_hosts": [{"agent_id": 1}],
            "aboard_window_acquisitions": 1,
        },
        "passive_transmission_tree": tree,
        "infection_truth": {
            "schema": "crusher/covid-infection-truth/v1",
            "pathogen_id": "sars_cov2_resp",
            "n_infection_records": len(episode_counts),
            "n_infection_records_with_incubation": len(incubation),
            "n_infection_records_missing_incubation": len(episode_counts) - len(incubation),
            "n_multi_episode_infection_records": 0,
            "incubation_days_by_agent": incubation,
            "episode_count_by_agent": episode_counts,
        },
    }


def test_adv159_missing_incubation_rejects_non_final_epoch_acquisition() -> None:
    """ADV-159: missing incubation on a non-final-epoch acquisition must fail closed."""
    from campaigns.covid.iteration12_paired_exploratory_v1.validate import (
        _infection_truth_contract_issues,
    )

    cell = _make_missing_incubation_cell(
        num_epochs=840,
        missing_agent_epoch=120,
        add_outgoing_edge_from_missing=False,
    )
    issues = _infection_truth_contract_issues(cell)
    assert any("acquisition_epoch=120 != final_epoch=839" in item for item in issues), issues


def test_adv159_missing_incubation_rejects_nonzero_outgoing_edges() -> None:
    """ADV-159: missing incubation on an agent with outgoing_edges > 0 must fail closed."""
    from campaigns.covid.iteration12_paired_exploratory_v1.validate import (
        _infection_truth_contract_issues,
    )

    cell = _make_missing_incubation_cell(
        num_epochs=840,
        missing_agent_epoch=839,
        add_outgoing_edge_from_missing=True,
    )
    issues = _infection_truth_contract_issues(cell)
    assert any("outgoing_edges=1 > 0" in item for item in issues), issues


def test_adv159_missing_incubation_accepts_benign_final_epoch_leaf() -> None:
    """ADV-159: missing incubation strictly at final_epoch with outgoing_edges == 0 is allowed."""
    from campaigns.covid.iteration12_paired_exploratory_v1.validate import (
        _infection_truth_contract_issues,
    )

    cell = _make_missing_incubation_cell(
        num_epochs=840,
        missing_agent_epoch=839,
        add_outgoing_edge_from_missing=False,
    )
    assert _infection_truth_contract_issues(cell) == []

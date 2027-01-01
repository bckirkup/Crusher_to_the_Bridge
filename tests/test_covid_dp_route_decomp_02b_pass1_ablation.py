"""Unit, regression, and launch-gate tests for the Pass-1 ablation campaign."""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import campaigns.covid.dp_route_decomp_02b_pass1_ablation.readout as ablation_readout  # noqa: E402
from campaigns.covid.dp_route_decomp_02b_pass1_ablation import (  # noqa: E402
    ARM_CONTROLS,
    ARM_IDS,
    CONTROL_ARM_ID,
    EXPECTED_ARM_ECHO,
    HOLM_FAMILY_SIZE,
    PASS1_DISEMBARK_ARM_ID,
    PASS1_ONLY_ARM_ID,
    PATHOGEN_ID,
    SEEDS,
    STRATUM,
    TOTAL_CELLS,
)
from campaigns.covid.dp_route_decomp_02b_pass1_ablation.entry import build_argv  # noqa: E402
from campaigns.covid.dp_route_decomp_02b_pass1_ablation.execution_audit import audit_execution  # noqa: E402
from campaigns.covid.dp_route_decomp_02b_pass1_ablation.mechanism_validation import (  # noqa: E402
    validate_ablation_mechanism_cell,
)
from campaigns.covid.dp_route_decomp_02b_pass1_ablation.readout import (  # noqa: E402
    METRIC_EXTRACTORS,
    _allocation_diagnostics,
    _completeness_report,
    bootstrap_t4_cis,
    evaluate_paired_contrasts,
    evaluate_pass1_ablation,
)
from campaigns.covid.dp_route_decomp_02b_pass1_ablation.runner import (  # noqa: E402
    bracket_artifact_name,
    build_ablation_run_spec,
    resolve_ablation_arm_controls,
    run_ablation_single_cell,
)
from campaigns.covid.dp_route_decomp_02b_pass1_ablation.validator import (  # noqa: E402
    validate_all,
    verify_campaign,
    verify_design,
)
from crusher_labs.specimen_provenance import SPECIMEN_TUPLE_SCHEMA  # noqa: E402
from simulation_utils.launch_gate import run_launch_gate  # noqa: E402
from simulation_utils.launch_gate.tier1_manifest import run_tier1_manifest_gate  # noqa: E402
from simulation_utils.launch_gate.tier15_anticheat import run_tier15_anticheat_gate  # noqa: E402

CAMPAIGN_DIR = REPO_ROOT / "campaigns/covid/dp_route_decomp_02b_pass1_ablation"
CAMPAIGN_PATH = CAMPAIGN_DIR / "campaign.json"
DESIGN_PATH = CAMPAIGN_DIR / "design.json"
VALID_DIGEST = "sha256:" + "a" * 64
VALID_SHA = "a" * 40


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _pinned_spec() -> dict[str, Any]:
    spec = _load_json(CAMPAIGN_PATH)
    spec["image_digest"] = VALID_DIGEST
    spec["engine_git_sha"] = VALID_SHA
    return spec


def _diff_paths(left: Any, right: Any, path: str = "") -> list[str]:
    if type(left) is not type(right):
        return [path or "$"]
    if isinstance(left, dict):
        out: list[str] = []
        for key in sorted(set(left) | set(right)):
            child = f"{path}/{key}"
            if key not in left or key not in right:
                out.append(child)
            else:
                out.extend(_diff_paths(left[key], right[key], child))
        return out
    if isinstance(left, list):
        if len(left) != len(right):
            return [f"{path}/len"]
        out = []
        for index, (lval, rval) in enumerate(zip(left, right, strict=True)):
            out.extend(_diff_paths(lval, rval, f"{path}/{index}"))
        return out
    return [] if left == right else [path or "$"]


def test_design_validator_zero_goalpost_seed_disjointness_and_waiver() -> None:
    result = validate_all(DESIGN_PATH, CAMPAIGN_PATH)
    assert result["valid"] is True, result["failures"]
    assert result["design"]["zero_goalpost"]["zero_goalpost_shifts_verified"] is True
    overlap = result["campaign"]["seed_disjointness"]["overlap_counts"]
    assert set(overlap) == {
        "v5",
        "v6",
        "v7",
        "theta_bracket_2030",
        "dp_union_04_reserve",
        "sealed_external_validation",
    }
    assert all(count == 0 for count in overlap.values())


def test_design_validator_fails_closed_on_goalpost_shift(tmp_path: Path) -> None:
    design = _load_json(DESIGN_PATH)
    design["zero_goalpost_shift_thresholds"]["t4_mizumoto_day31_band"] = [0.40, 0.50]
    shifted = tmp_path / "design.json"
    shifted.write_text(json.dumps(design), encoding="utf-8")
    result = verify_design(shifted)
    assert result["valid"] is False
    assert any("T4" in failure or "t4" in failure for failure in result["failures"])


def test_manifest_geometry_and_fresh_seed_reuse_contract() -> None:
    spec = _load_json(CAMPAIGN_PATH)
    assert spec["status"] == "completed"
    assert spec["lifecycle_status"] == "executed_matrix_complete"
    assert spec["pathogen_id"] == PATHOGEN_ID
    assert isinstance(spec["image_digest"], str) and spec["image_digest"].startswith("sha256:")
    assert isinstance(spec["engine_git_sha"], str) and len(spec["engine_git_sha"]) == 40
    assert isinstance(spec["engine_tree_sha256"], str) and len(spec["engine_tree_sha256"]) == 64
    assert len(spec["blocks"]) == 9
    assert sum(len(block["seeds"]) for block in spec["blocks"].values()) == TOTAL_CELLS
    assert {tuple(block["seeds"]) for block in spec["blocks"].values()} == {SEEDS}
    canary = spec["blocks"]["arm_2_3_pass1_only_t2320_ashore"]
    assert canary["prereceipt_canary_sizes"] == [20]
    assert verify_campaign(CAMPAIGN_PATH)["valid"] is True


def test_campaign_validator_pinning_transitions_fail_closed(tmp_path: Path) -> None:
    spec = _load_json(CAMPAIGN_PATH)
    spec["status"] = "declared_pre_execution"
    for field in ("image_digest", "engine_git_sha", "engine_tree_sha256"):
        spec[field] = None
    unpinned = tmp_path / "unpinned.json"
    unpinned.write_text(json.dumps(spec), encoding="utf-8")
    assert verify_campaign(unpinned)["valid"] is True

    spec["image_digest"] = VALID_DIGEST
    pinned_in_phase1 = tmp_path / "pinned_in_phase1.json"
    pinned_in_phase1.write_text(json.dumps(spec), encoding="utf-8")
    result = verify_campaign(pinned_in_phase1)
    assert result["valid"] is False
    assert "Phase-1 campaign must remain unpinned" in result["failures"]

    spec = _load_json(CAMPAIGN_PATH)
    spec["status"] = "pre_registered_unexecuted"
    spec["image_digest"] = "not-a-digest"
    malformed = tmp_path / "malformed.json"
    malformed.write_text(json.dumps(spec), encoding="utf-8")
    result = verify_campaign(malformed)
    assert result["valid"] is False
    assert any("pinned image_digest" in failure for failure in result["failures"])


def test_campaign_validator_fails_closed_on_seed_overlap(tmp_path: Path) -> None:
    spec = _load_json(CAMPAIGN_PATH)
    first = next(iter(spec["blocks"].values()))
    first["seeds"] = [20300101, *first["seeds"][1:]]
    mutated = tmp_path / "campaign.json"
    mutated.write_text(json.dumps(spec), encoding="utf-8")
    result = verify_campaign(mutated)
    assert result["valid"] is False
    assert any("exact shared fresh seed list" in failure for failure in result["failures"])


def test_campaign_validator_fails_closed_on_arm1a_triage_token(tmp_path: Path) -> None:
    spec = _load_json(CAMPAIGN_PATH)
    first = next(iter(spec["blocks"].values()))
    first["args"]["subclinical_predicate_mode"] = "clinical_only"
    mutated = tmp_path / "campaign.json"
    mutated.write_text(json.dumps(spec), encoding="utf-8")
    result = verify_campaign(mutated)
    assert result["valid"] is False
    assert any("forbidden Arm-1a triage token" in failure for failure in result["failures"])


def test_control_resolution_exact_inertness_and_drift_fail_closed() -> None:
    absent_control = resolve_ablation_arm_controls(CONTROL_ARM_ID)
    explicit_false = resolve_ablation_arm_controls(
        CONTROL_ARM_ID,
        {"dp_pass1_never_swabbed_only": False, "dp_feb19_21_disembarkation": False},
    )
    assert absent_control == ARM_CONTROLS[CONTROL_ARM_ID]
    assert explicit_false == absent_control
    assert "dp_pass1_never_swabbed_only" not in absent_control
    assert resolve_ablation_arm_controls(PASS1_ONLY_ARM_ID) == ARM_CONTROLS[PASS1_ONLY_ARM_ID]
    assert resolve_ablation_arm_controls(PASS1_DISEMBARK_ARM_ID) == ARM_CONTROLS[PASS1_DISEMBARK_ARM_ID]
    with pytest.raises(ValueError, match="dp_pass1_never_swabbed_only drift"):
        resolve_ablation_arm_controls(CONTROL_ARM_ID, {"dp_pass1_never_swabbed_only": True})
    with pytest.raises(ValueError, match="unknown ablation control"):
        resolve_ablation_arm_controls(PASS1_ONLY_ARM_ID, {"subclinical_predicate_mode": "clinical_only"})


def test_run_specs_decouple_pass1_and_disembarkation_without_runtime_edits() -> None:
    theta = 2320.0
    seed = SEEDS[0]
    specs = {
        arm: build_ablation_run_spec(theta, seed, arm_id=arm, num_epochs=1)
        for arm in ARM_IDS
    }
    pass1_diff = _diff_paths(specs[CONTROL_ARM_ID], specs[PASS1_ONLY_ARM_ID])
    assert pass1_diff == [
        "/config_overrides/syndromic/dp_pass1_never_swabbed_only",
        "/pass1_ablation_arm_id",
    ]
    disembark_diff = _diff_paths(specs[PASS1_ONLY_ARM_ID], specs[PASS1_DISEMBARK_ARM_ID])
    assert "/config_overrides/scenario" in disembark_diff
    assert "/config_overrides/scenario_schedule/dp_feb19_21_disembarkation" in disembark_diff
    assert "/config_overrides/voyage/disembarkation_schedule/milestones/len" in disembark_diff
    assert "/config_overrides/syndromic/dp_pass1_never_swabbed_only" not in disembark_diff
    assert "/voyage_overrides" not in disembark_diff
    for arm in ARM_IDS:
        assert "voyage_overrides" not in specs[arm]
        milestones = specs[arm]["config_overrides"]["voyage"]["disembarkation_schedule"]["milestones"]
        days = [int(row["voyage_day"]) for row in milestones]
        expected = [16, 25, 28, 30, 31, 32] if arm == PASS1_DISEMBARK_ARM_ID else [16, 25, 28]
        assert days == expected
    control_cov = specs[CONTROL_ARM_ID]["config_overrides"]
    assert "dp_pass1_never_swabbed_only" not in control_cov["syndromic"]
    assert "scenario" not in control_cov


def test_actual_one_epoch_control_echo_is_exact_and_arm_gated() -> None:
    for arm in ARM_IDS:
        payload = run_ablation_single_cell(2320.0, SEEDS[0], arm_id=arm, num_epochs=1)
        assert payload["arm_controls"] == EXPECTED_ARM_ECHO[arm]
        mechanism = validate_ablation_mechanism_cell(payload, arm_id=arm)
        assert mechanism["errors"] == []


def test_entry_argv_encodes_exactly_the_arm_flags() -> None:
    spec = _load_json(CAMPAIGN_PATH)
    expectations = {
        CONTROL_ARM_ID: (False, False),
        PASS1_ONLY_ARM_ID: (True, False),
        PASS1_DISEMBARK_ARM_ID: (True, True),
    }
    for arm, (expect_pass1, expect_disembark) in expectations.items():
        block_name = f"{arm}_t2320_{STRATUM}"
        block = copy.deepcopy(spec["blocks"][block_name])
        args = SimpleNamespace(block=block_name)
        command, artifact = build_argv(args, block, SEEDS[0], Path("out"))
        assert artifact.name == bracket_artifact_name(arm, 2320.0, STRATUM, SEEDS[0])
        assert ("--dp-pass1-never-swabbed-only" in command) is expect_pass1
        assert ("--dp-feb19-21-disembarkation" in command) is expect_disembark
        assert command[command.index("--design") + 1] == "campaigns/covid/dp_route_decomp_02b_v7/design.json"
        assert command[command.index("--ablation-design") + 1] == (
            "campaigns/covid/dp_route_decomp_02b_pass1_ablation/design.json"
        )
    forbidden = copy.deepcopy(spec["blocks"][block_name])
    forbidden["args"]["subclinical_predicate_mode"] = "legacy"
    with pytest.raises(ValueError, match="Arm-1a"):
        build_argv(SimpleNamespace(block=block_name), forbidden, SEEDS[0], Path("out"))


def _mechanism_payload(arm: str, *, ordering_violation: bool = False) -> dict[str, Any]:
    rows = [
        {"day": 17, "retest": False, "positive": False},
        {"day": 18, "retest": False, "positive": False},
    ]
    if ordering_violation:
        rows.insert(0, {"day": 17, "retest": True, "positive": False})
    return {
        "arm_controls": dict(EXPECTED_ARM_ECHO[arm]),
        "campaign_specimen_log": rows,
        "observation_provenance": {
            "tuple_schema": [],
            "specimens": [],
            "roster_days": [{"rostered_total": 2, "candidate_reconciled": True, "capacity_reconciled": True}],
        },
    }


def test_mechanism_validation_is_arm_gated() -> None:
    payload = _mechanism_payload(PASS1_ONLY_ARM_ID, ordering_violation=True)
    payload["arm_controls"]["dp_feb19_21_disembarkation"] = False
    treatment = validate_ablation_mechanism_cell(payload, arm_id=PASS1_ONLY_ARM_ID)
    assert "pass1_retest_ordering_violation" in treatment["errors"]
    assert not any(err.startswith("unexpected_control_echo") for err in treatment["errors"])

    control_payload = _mechanism_payload(CONTROL_ARM_ID, ordering_violation=True)
    control_payload["arm_controls"]["dp_pass1_never_swabbed_only"] = False
    control_payload["arm_controls"]["dp_feb19_21_disembarkation"] = False
    control = validate_ablation_mechanism_cell(control_payload, arm_id=CONTROL_ARM_ID)
    assert "pass1_retest_ordering_violation" not in control["errors"]
    assert not any(err.startswith("unexpected_control_echo") for err in control["errors"])

    drifted = _mechanism_payload(CONTROL_ARM_ID)
    drifted["arm_controls"]["dp_pass1_never_swabbed_only"] = True
    drifted_result = validate_ablation_mechanism_cell(drifted, arm_id=CONTROL_ARM_ID)
    assert "control_echo_mismatch:dp_pass1_never_swabbed_only" in drifted_result["errors"]

    arm1a = _mechanism_payload(PASS1_ONLY_ARM_ID)
    arm1a["arm_controls"]["subclinical_predicate_mode"] = "clinical_only"
    arm1a_result = validate_ablation_mechanism_cell(arm1a, arm_id=PASS1_ONLY_ARM_ID)
    assert "control_echo_mismatch:subclinical_predicate_mode" in arm1a_result["errors"]


def test_t4_bootstrap_reports_both_frozen_estimator_intervals() -> None:
    cells = []
    for positive_rows in ((False, False, True), (False, True, True), (False, False, False)):
        cells.append({
            "seed_ring": {"aboard_window_acquisitions": 10},
            "campaign_specimen_log": [
                {
                    "day": 20,
                    "positive": True,
                    "currently_symptomatic_at_specimen": symptomatic,
                }
                for symptomatic in positive_rows
            ],
        })
    result = bootstrap_t4_cis(cells, arm_index=0, theta_index=0, resamples=200)
    assert result["n_founder_cells_with_positive_specimens"] == 3
    assert result["founder_class_median_ci95"][0] is not None
    assert result["specimen_weighted_pooled_ci95"][0] is not None
    assert 0.0 <= result["founder_class_median_ci95"][0] <= result["founder_class_median_ci95"][1] <= 1.0


def _specimen_tuple(**updates: Any) -> list[Any]:
    row = {
        "simulated_day": 17,
        "channel": "campaign",
        "wave": "",
        "tier": "symptomatic_or_contact",
        "indication": "symptomatic",
        "host_id": 101,
        "host_role": "passenger",
        "infection_acquisition_day_or_uninfected": 10,
        "days_since_infection_at_draw": 7,
        "declared_assay_sensitivity_at_age": 0.9,
        "assay_positive": False,
        "already_laboratory_confirmed": False,
        "prior_negative_specimen": False,
        "counted_in_published_capacity": True,
        "infection_status": "infected",
    }
    row.update(updates)
    return [row[key] for key in SPECIMEN_TUPLE_SCHEMA]


def test_execution_audit_accepts_valid_contract_and_pinned_provenance(tmp_path: Path) -> None:
    spec = _pinned_spec()
    spec["engine_tree_sha256"] = "c" * 64
    block_name = "arm_2_3_pass1_only_t2320_ashore"
    block = spec["blocks"][block_name]
    seed = int(block["seeds"][0])
    artifact_name = block["artifact"].format(seed=seed)
    observation_rows = [
        _specimen_tuple(),
        _specimen_tuple(host_id=102, prior_negative_specimen=True),
        _specimen_tuple(
            simulated_day=34,
            wave="crew_wave",
            tier="crew",
            host_id=201,
            host_role="crew",
        ),
    ]
    controls = dict(EXPECTED_ARM_ECHO[PASS1_ONLY_ARM_ID])
    payload = {
        "campaign_id": "COVID-DP-ROUTE-DECOMP-02B-PASS1-ABLATION-01",
        "pass1_ablation_arm_id": PASS1_ONLY_ARM_ID,
        "decomp_02b_v7_arm_id": PASS1_ONLY_ARM_ID,
        "arm_id": PASS1_ONLY_ARM_ID,
        "design_id": "covid-dp-union-04",
        "biology_seed": seed,
        "crn_paired": True,
        "prestratified_kagoshima_stratum": STRATUM,
        "kagoshima_index_ashore": True,
        "kagoshima_stratum_verified": True,
        "dp_to_gm_transfer_class": "dp_specific_seam",
        "cell": {
            "arm_id": PASS1_ONLY_ARM_ID,
            "theta": 2320.0,
            "seed": seed,
            "biology_seed": seed,
            "crn_paired": True,
            "prestratified_kagoshima_stratum": STRATUM,
            "scenario_id": "diamond_princess_2020",
        },
        "pass1_ablation_design": {
            "design_id": "covid-dp-route-decomp-02b-pass1-ablation-01",
            "campaign_id": "COVID-DP-ROUTE-DECOMP-02B-PASS1-ABLATION-01",
            "theta": 2320.0,
            "stratum": STRATUM,
            "seed": seed,
            "arm_id": PASS1_ONLY_ARM_ID,
            "control_arm_id": CONTROL_ARM_ID,
        },
        "observables": {"recorded_onsets": 1, "campaign_positives": 1},
        "onset_curve": [],
        "funnel_hosts": [],
        "campaign_specimen_log": [
            {"day": 17, "retest": False, "positive": False},
            {"day": 17, "retest": True, "positive": False},
            {"day": 34, "retest": False, "positive": False},
        ],
        "onset_record_linkage": {
            "schema": "crusher/onset-record-linkage/v1",
            "measurement_class": "additive_instrumentation_only",
            "records": [],
            "positive_specimen_rows": [],
            "positive_specimen_hosts": [],
            "counts": {
                "dated_onset_records": 0,
                "positive_specimen_rows": 0,
                "positive_specimen_hosts": 0,
                "positive_specimen_hosts_without_dated_onset_record": 0,
            },
        },
        "seed_ring": {"aboard_window_acquisitions": 10},
        "mizumoto_day31_t4": {"through_day": 31, "crew_wave_excluded": True, "t4_asymptomatic_share": None},
        "execution_provenance": {
            "campaign_image_digest": VALID_DIGEST,
            "engine_git_sha": VALID_SHA,
            "engine_tree_sha256": "c" * 64,
            "overlay_tree_sha256": "d" * 64,
            "host": {
                "npy_disable_cpu_features": "X86_V3,X86_V4,AVX512_ICL,AVX512_SPR",
                "openblas_coretype": "NEHALEM",
                "openblas_num_threads": "1",
                "pythonhashseed": "1",
            },
            "batch": {"job_queue": "picard-campaign-queue", "job_id": "job-1", "array_index": 0, "job_attempt": 1},
            "instance_type_source": "batch",
            "instance_type": "c7i.large",
            "cpu_model": "synthetic",
            "completed_at_utc": "2026-12-28T00:00:00+00:00",
        },
        "arm_controls": controls,
        "observation_provenance": {
            "tuple_schema": list(SPECIMEN_TUPLE_SCHEMA),
            "specimens": observation_rows,
            "roster_days": [{"rostered_total": 3, "candidate_reconciled": True, "capacity_reconciled": True}],
        },
        "transmission_tree": [{"infector_id": 1}],
        "cabin_roster": [],
        "n_hotel_stewards": 0,
        "galley_crew_cabin_deliveries": 0,
        "galley_crew_emesis_cleanups": 0,
        "closed_deck_workers": [],
        "service_to_host": {},
        "infections_total": 5,
        "attack_rate": 0.1,
    }
    (tmp_path / artifact_name).write_text(json.dumps(payload), encoding="utf-8")
    failed_dir = tmp_path / "failed" / "attempt-1"
    failed_dir.mkdir(parents=True)
    (failed_dir / artifact_name).write_text("{not json", encoding="utf-8")

    result = audit_execution(tmp_path, spec, block_filter=block_name, seeds_per_block=1)

    assert result["valid"] is True, result["cell_records"][0]["errors"]
    assert result["cells_validated"] == 1
    assert result["canary_nondegenerate"] is True
    assert result["n_failed_attempt_artifacts_excluded"] == 1
    assert result["parity_counts"] == {
        "image_digest": 1,
        "engine_git_sha": 1,
        "engine_tree_sha256": 1,
        "npy_flags": 1,
    }


@pytest.mark.parametrize(
    ("content", "expected_error"),
    [
        ("{not json", "invalid_json:"),
        ("[]", "artifact_not_json_object"),
    ],
)
def test_execution_audit_malformed_artifact_emits_fail_closed_receipt(
    tmp_path: Path,
    content: str,
    expected_error: str,
) -> None:
    spec = copy.deepcopy(_load_json(CAMPAIGN_PATH))
    block_name = "arm_2_3_pass1_only_t2320_ashore"
    spec["blocks"] = {block_name: copy.deepcopy(spec["blocks"][block_name])}
    spec["blocks"][block_name]["seeds"] = [SEEDS[0]]
    artifact_name = spec["blocks"][block_name]["artifact"].format(seed=SEEDS[0], platform="batch")
    (tmp_path / artifact_name).write_text(content, encoding="utf-8")

    result = audit_execution(tmp_path, spec, block_filter=block_name, seeds_per_block=1)

    assert result["valid"] is False
    assert "invalid_artifacts:1" in result["errors"]
    assert result["cells_validated"] == 0
    assert result["cell_records"][0]["artifact_name"] == artifact_name
    assert result["cell_records"][0]["errors"][0].startswith(expected_error)
    assert result["canary_nondegenerate"] is False


def test_allocation_pass_split_is_exact_only_for_flagged_arms() -> None:
    scope = {
        "scalars": {
            "mizumoto_specimens": {"sum": 10},
            "t4_retest_specimens": {"sum": 3},
            "t4_unique_positive_agents": {"sum": 4},
            "t4_first_positive_retests": {"sum": 1},
        },
    }
    treatment = _allocation_diagnostics(scope, arm_id=PASS1_ONLY_ARM_ID)
    assert treatment["pass1_vs_pass2_exact_for_this_arm"] is True
    assert treatment["pass1_never_swabbed_specimens_exact_when_flagged"] == 7
    assert treatment["pass2_retest_specimens_exact_when_flagged"] == 3
    control = _allocation_diagnostics(scope, arm_id=CONTROL_ARM_ID)
    assert control["pass1_vs_pass2_exact_for_this_arm"] is False
    assert control["pass1_never_swabbed_specimens_exact_when_flagged"] is None
    assert control["retest_true_first_positive_share"] == pytest.approx(0.25)


def _coordinate_cell(arm: str, theta: float, seed: int) -> dict[str, Any]:
    return {
        "pass1_ablation_arm_id": arm,
        "biology_seed": seed,
        "cell": {"theta": theta, "biology_seed": seed},
        "mizumoto_day31_t4": {
            "through_day": 31,
            "crew_wave_excluded": True,
            "t4_asymptomatic_share": 0.45,
        },
    }


def test_full_completeness_requires_exact_unique_coordinate_coverage() -> None:
    one_cell = _coordinate_cell(CONTROL_ARM_ID, 2220.0, SEEDS[0])
    partial = _completeness_report([one_cell], smoke_sample=False)
    assert partial["complete"] is False
    assert partial["missing_cells"] == TOTAL_CELLS - 1
    assert partial["coordinateless_cells"] == 0

    duplicated = _completeness_report([one_cell, dict(one_cell)], smoke_sample=False)
    assert duplicated["complete"] is False
    assert duplicated["duplicate_extra_cells"] == 1

    smoke = _completeness_report([one_cell], smoke_sample=True)
    assert smoke["complete"] is True
    assert smoke["missing_cells"] == 0


def test_duplicate_full_readout_skips_scoring_and_still_returns_receipt_data() -> None:
    cell = _coordinate_cell(CONTROL_ARM_ID, 2220.0, SEEDS[0])
    result = evaluate_pass1_ablation([cell, dict(cell)], [], design_path=DESIGN_PATH)
    assert result["valid"] is False
    assert result["completeness"]["duplicate_extra_cells"] == 1
    assert result["formal_joint_admissibility"]["skipped"] is True
    assert result["paired_crn_contrasts"]["skipped"] is True
    assert result["swab_allocation_diagnostics"]["skipped"] is True


def test_theta_coordinate_match_is_exact_not_rounded() -> None:
    cell = _coordinate_cell(CONTROL_ARM_ID, 2320.0000004, SEEDS[0])
    report = _completeness_report([cell], smoke_sample=True)
    assert report["complete"] is False
    assert report["unexpected_cells"] == 1


def test_missing_day31_audit_block_makes_readout_invalid(monkeypatch: pytest.MonkeyPatch) -> None:
    cell = _coordinate_cell(CONTROL_ARM_ID, 2220.0, SEEDS[0])
    del cell["mizumoto_day31_t4"]
    monkeypatch.setattr(ablation_readout, "evaluate_formal_joint_admissibility", lambda _cells, smoke_sample: {})
    monkeypatch.setattr(ablation_readout, "evaluate_paired_contrasts", lambda _cells: {})
    monkeypatch.setattr(ablation_readout, "summarize_swab_allocation", lambda _summaries: {})

    result = evaluate_pass1_ablation([cell], [], design_path=DESIGN_PATH, smoke_sample=True)

    assert result["valid"] is False
    assert result["t4_mizumoto_day31_audit"]["audit_block_complete"] is False
    assert result["t4_mizumoto_day31_audit"]["cells_with_audit_block"] == 0


def test_full_readout_writes_fail_closed_receipt_and_exits_nonzero_when_incomplete(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cell = _coordinate_cell(CONTROL_ARM_ID, 2220.0, SEEDS[0])
    monkeypatch.setattr(ablation_readout, "_iter_projected_cells_and_summaries", lambda _path: ([cell], []))
    monkeypatch.setattr(ablation_readout, "evaluate_formal_joint_admissibility", lambda _cells, smoke_sample: {})
    monkeypatch.setattr(ablation_readout, "evaluate_paired_contrasts", lambda _cells: {})
    monkeypatch.setattr(ablation_readout, "summarize_swab_allocation", lambda _summaries: {})
    monkeypatch.setattr(ablation_readout, "audit_adv123_cell_telemetry", lambda _cells: {"complete": True})
    monkeypatch.setattr(ablation_readout, "audit_mizumoto_day31_t4", lambda _cells: {"boundary_clean": True})
    out = tmp_path / "readout.json"
    argv = [
        "--cells-dir",
        str(tmp_path),
        "--design",
        str(DESIGN_PATH),
        "--out",
        str(out),
    ]

    assert ablation_readout.main(argv) == 2
    receipt = json.loads(out.read_text(encoding="utf-8"))
    assert receipt["valid"] is False
    assert receipt["completeness"]["complete"] is False
    assert receipt["completeness"]["missing_cells"] == TOTAL_CELLS - 1

    assert ablation_readout.main([*argv, "--smoke-sample"]) == 0


def test_paired_contrasts_use_same_seeds_and_global_holm_family(monkeypatch: pytest.MonkeyPatch) -> None:
    for metric in METRIC_EXTRACTORS:
        monkeypatch.setitem(METRIC_EXTRACTORS, metric, lambda cell, metric=metric: cell["metrics"][metric])
    cells = []
    for seed, control_value, treatment_value in ((SEEDS[0], 0.40, 0.46), (SEEDS[1], 0.45, 0.50)):
        for arm, value in ((CONTROL_ARM_ID, control_value), (PASS1_ONLY_ARM_ID, treatment_value)):
            cells.append({
                "pass1_ablation_arm_id": arm,
                "biology_seed": seed,
                "cell": {"theta": 2320.0, "biology_seed": seed},
                "metrics": {metric: value for metric in METRIC_EXTRACTORS},
            })
    result = evaluate_paired_contrasts(cells)
    row = result["pass1_only_vs_control"]["by_theta"]["2320"]["metrics"]["t4_asymptomatic_share"]
    assert row["n_paired_seeds"] == 2
    assert list(row["paired_seed_deltas"]) == [SEEDS[0], SEEDS[1]]
    assert row["holm_bonferroni"]["family_size"] == HOLM_FAMILY_SIZE
    assert result["pass1_disembark_vs_control"]["by_theta"]["2320"]["metrics"]["capture_serial_icc"]["n_paired_seeds"] == 0


def test_launch_gate_tier1_tier15_all_blocks_and_full_tier2_tier3_dryrun() -> None:
    spec = _pinned_spec()
    for block_name in spec["blocks"]:
        tier1 = run_tier1_manifest_gate(spec, block_name, campaign_dir=CAMPAIGN_DIR, repo_root=REPO_ROOT)
        assert tier1.passed is True, (block_name, [(c.name, c.detail) for c in tier1.checks if not c.passed])
        tier15 = run_tier15_anticheat_gate(spec, block_name, campaign_dir=CAMPAIGN_DIR, repo_root=REPO_ROOT)
        assert tier15.passed is True, (block_name, [(c.name, c.detail) for c in tier15.checks if not c.passed])

    report = run_launch_gate(
        "covid_dp_route_decomp_02b_pass1_ablation",
        spec,
        "arm_2_3_pass1_only_t2320_ashore",
        campaign_dir=CAMPAIGN_DIR,
        repo_root=REPO_ROOT,
        dry_run_epochs=1,
    )
    assert report.passed is True
    assert [tier.tier for tier in report.tiers] == [1, 1.5, 2, 3]
    tier2 = report.tiers[2]
    surveillance = next(c for c in tier2.checks if c.name == "surveillance_backlog_smoke")
    assert surveillance.passed is True
    tier3 = report.tiers[-1]
    arms_check = next(c for c in tier3.checks if c.name == "per_arm_worker_dryrun")
    assert set(arms_check.metrics["arms"]) == set(ARM_IDS)
    reducer_check = next(c for c in tier3.checks if c.name == "real_reducer_receipt")
    assert reducer_check.passed is True
    assert reducer_check.metrics["reducer_mode"] == "smoke_sample"
    assert reducer_check.metrics["receipt_emitted"] is True

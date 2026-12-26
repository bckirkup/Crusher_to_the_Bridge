#!/usr/bin/env python3
"""Non-evidence machinery tests for the frozen ADV-041 axis screen."""

from __future__ import annotations

import copy
import importlib.util
import json
import math
import sys
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable

import pytest

import deploy.aws.campaign_entrypoint as campaign_entrypoint
import simulation_utils.execution_provenance as execution_provenance_module
from tools.reproducibility import noro_supercritical_axis_reduce as axis_reduce
from tools.reproducibility import noro_supercritical_axis_screen as axis_screen

REPO_ROOT = Path(__file__).resolve().parents[1]
CAMPAIGN_DIR = REPO_ROOT / "campaigns" / "noro" / "adv041_supercritical_axis_screen"


def _load_campaign_module(module_name: str, filename: str) -> Any:
    path = CAMPAIGN_DIR / filename
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


DESIGN = _load_campaign_module("adv041_test_design", "design.py")
CELL = _load_campaign_module("adv041_test_cell", "cell.py")
ENTRY = _load_campaign_module("adv041_test_entry", "entry.py")
VALIDATE = _load_campaign_module("adv041_test_validate", "validate.py")

WAVE3_IMAGE_TAG = "noro-wave3-9646d591-20261225205831"
WAVE3_IMAGE_DIGEST = "sha256:010dd7a18f295185a84644444ca1c6b59ca14772f7c25d50a61d7cfb6388281d"
WAVE3_ENGINE_GIT_SHA = "9646d591423a3cbc6c42bd33e148a9eb7fe3e2f9"
WAVE3_RUNTIME_TREE_SHA256 = "ce72ab2b353693da629e78a8f3da3765ba9240b711a3d0b2fc844f6dff23a0a7"

EXPECTED_AXIS_IDS = (
    "dose_adjustment_down",
    "dose_adjustment_up",
    "sanitary_visit_mode_dwell",
    "symptom_withdrawal_disabled",
    "high_touch_area_scale_2x",
    "fomite_touch_share_areal",
    "service_responder_uniform",
    "crew_duty_exclusion_disabled",
)


def test_canonical_axis_ids_order_count_and_fully_qualified_paths() -> None:
    axes = axis_screen.CANONICAL_SUPERCRITICAL_AXES
    assert len(axes) == 8
    assert tuple(axis.axis_id for axis in axes) == EXPECTED_AXIS_IDS
    assert axes[0].parameter_path == "norwalk_gi.dose_adjustment"
    assert axes[1].parameter_path == "norwalk_gi.dose_adjustment"
    assert axes[6].parameter_path == "transmission.caregiver.service.service_responder_mode"
    assert tuple(axis_screen.ADV041_CRN_SEEDS) == tuple(range(9101, 9121))
    assert axis_screen.ADV041_BATCH_CHILD_COUNT == 20
    assert axis_screen.ADV041_VOYAGE_EVALUATION_COUNT == 180


def test_axis_execution_overrides_use_exact_channels_and_paths() -> None:
    axes = axis_screen.CANONICAL_SUPERCRITICAL_AXES
    dose_config, dose_pathogen = DESIGN.axis_execution_overrides(axes[0])
    assert dose_config == {}
    assert dose_pathogen == {"norwalk_gi": {"dose_adjustment": 6.07}}
    dose_config, dose_pathogen = DESIGN.axis_execution_overrides(axes[1])
    assert dose_config == {}
    assert dose_pathogen == {"norwalk_gi": {"dose_adjustment": 7.07}}

    expected_values = {
        "sanitary_visit_mode_dwell": ("transmission", "sanitary_visit_mode", "dwell_weighted"),
        "symptom_withdrawal_disabled": ("symptom_withdrawal", "enabled", False),
        "high_touch_area_scale_2x": ("transmission", "high_touch_area_scale", 2.0),
        "fomite_touch_share_areal": ("transmission", "fomite_touch_share", "areal"),
        "crew_duty_exclusion_disabled": ("crew_duty_exclusion", "enabled", False),
    }
    for axis in axes:
        if axis.axis_id not in expected_values:
            continue
        config, pathogen = DESIGN.axis_execution_overrides(axis)
        section, key, value = expected_values[axis.axis_id]
        assert pathogen is None
        assert config[section][key] == value
    service_config, service_pathogen = DESIGN.axis_execution_overrides(axes[6])
    assert service_pathogen is None
    assert service_config["transmission"]["caregiver"]["service"]["service_responder_mode"] == "uniform"


def test_wrong_pathogen_dose_path_is_not_silently_remapped() -> None:
    bad_axis = replace(
        axis_screen.CANONICAL_SUPERCRITICAL_AXES[0],
        parameter_path="flu.dose_adjustment",
    )
    with pytest.raises(ValueError, match="canonical norwalk_gi path"):
        DESIGN.axis_execution_overrides(bad_axis)


def test_rung_spec_freezes_baseline_dose_seed_epochs_and_config(tmp_path: Path) -> None:
    line_list = tmp_path / "line_list.json"
    baseline = CELL.build_rung_spec(9101, None, 0, line_list)
    assert baseline["run"]["random_seed"] == 9101
    assert baseline["run"]["num_epochs"] == 168
    assert baseline["catalog"]["platform_id"] == "classic_cruise_1900"
    assert baseline["catalog"]["pathogen_bundle_id"] == "norwalk_only"
    assert baseline["pathogen_overrides"]["norwalk_gi"]["dose_adjustment"] == 6.57
    overrides = baseline["config_overrides"]
    assert overrides["initiation"]["boarding"]["enabled"] is False
    assert len(overrides["initiation"]["explicit_seeds"]) == 1
    explicit = overrides["initiation"]["explicit_seeds"][0]
    assert explicit["pathogen"] == "norwalk_gi"
    assert explicit["count"] == 5
    assert explicit["role"] == "passenger"
    assert explicit["epoch"] == 0
    assert explicit["onset_day"] == -1.0
    assert explicit["infection_age_days"] == 2.2
    assert overrides["transmission"]["common_source"]["provisioned_source"]["prevalence_scale"] == 0.0
    assert overrides["wearable_monitoring"]["enabled"] is False
    assert overrides["diagnostic_cascade"]["enabled"] is False

    dose_axis = axis_screen.CANONICAL_SUPERCRITICAL_AXES[0]
    dose_spec = CELL.build_rung_spec(9101, dose_axis, 1, line_list)
    assert dose_spec["pathogen_overrides"]["norwalk_gi"]["dose_adjustment"] == 6.07
    service_axis = axis_screen.CANONICAL_SUPERCRITICAL_AXES[6]
    service_spec = CELL.build_rung_spec(9101, service_axis, 7, line_list)
    assert (
        service_spec["config_overrides"]["transmission"]["caregiver"]["service"]["service_responder_mode"]
        == "uniform"
    )


def test_run_seed_writes_requested_operational_artifact_name(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_rung(*args: Any, **kwargs: Any) -> dict[str, Any]:
        del args, kwargs
        return {"pairing_key_sha256": "machinery-test-pairing"}

    monkeypatch.setattr(CELL, "run_single_rung", fake_rung)
    artifact_path = CELL.run_seed(
        9101,
        tmp_path,
        epochs_override=1,
        artifact_name="adv041_operational_seed_9101.json",
    )
    assert artifact_path.name == "adv041_operational_seed_9101.json"
    assert artifact_path.is_file()
    assert not (tmp_path / "adv041_seed_9101.json").exists()
    payload = json.loads(artifact_path.read_text(encoding="utf-8"))
    assert len(payload["rungs"]) == 9


def test_campaign_json_registration_and_runtime_image_pins() -> None:
    spec = json.loads((CAMPAIGN_DIR / "campaign.json").read_text(encoding="utf-8"))
    assert spec["name"] == "noro_adv041_supercritical_axis_screen"
    assert spec["pathogen"] == "norovirus"
    assert spec["pathogen_id"] == "norwalk_gi"
    assert "lifecycle_status" not in spec
    assert spec["epochs"] == 168
    assert spec["queue"] == "picard-campaign-queue"
    assert spec["s3_prefix"] == "campaign/noro_adv041_supercritical_axis_screen/"
    assert spec["resources"] == {"vcpu": "1", "memory": "4096", "shm": 512}
    assert spec["image_tag"] == WAVE3_IMAGE_TAG
    assert spec["image_digest"] == WAVE3_IMAGE_DIGEST
    assert spec["engine_git_sha"] == WAVE3_ENGINE_GIT_SHA
    assert spec["engine_tree_sha256"] == WAVE3_RUNTIME_TREE_SHA256
    assert spec["require_image_digest"] is True
    assert "execution_lock" not in spec
    block = spec["blocks"]["crn_seeds"]
    assert block["seeds"] == list(range(9101, 9121))
    assert block["prereceipt_canary_sizes"] == [20]
    assert len(block["seeds"]) == 20


def test_entry_hook_array_context_preserves_scientific_artifact_name(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spec = json.loads((CAMPAIGN_DIR / "campaign.json").read_text(encoding="utf-8"))
    block = spec["blocks"]["crn_seeds"]
    monkeypatch.setenv("AWS_BATCH_JOB_ARRAY_INDEX", "0")
    monkeypatch.setenv("AWS_BATCH_JOB_ID", "adv041-test-parent:0")
    monkeypatch.delenv("AWS_BATCH_JOB_ARRAY_SIZE", raising=False)
    command, artifact, extra = ENTRY.build_argv(
        SimpleNamespace(index=None), block, 9101, tmp_path,
    )
    assert command[-6:] == [
        "--seed", "9101", "--out", str(tmp_path),
        "--artifact-name", "adv041_seed_9101.json",
    ]
    assert command[1] == "campaigns/noro/adv041_supercritical_axis_screen/cell.py"
    assert artifact == tmp_path / "adv041_seed_9101.json"
    assert extra == []


def test_entry_hook_single_job_and_local_contexts_use_operational_artifact_name(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spec = json.loads((CAMPAIGN_DIR / "campaign.json").read_text(encoding="utf-8"))
    block = spec["blocks"]["crn_seeds"]
    monkeypatch.delenv("AWS_BATCH_JOB_ARRAY_INDEX", raising=False)
    monkeypatch.delenv("AWS_BATCH_JOB_ID", raising=False)
    for args in (SimpleNamespace(index=0), SimpleNamespace(index=None)):
        command, artifact, extra = ENTRY.build_argv(args, block, 9101, tmp_path)
        assert command[-2:] == ["--artifact-name", "adv041_operational_seed_9101.json"]
        assert artifact == tmp_path / "adv041_operational_seed_9101.json"
        assert extra == []


def test_entry_hook_contradictory_array_identity_fails_closed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spec = json.loads((CAMPAIGN_DIR / "campaign.json").read_text(encoding="utf-8"))
    block = spec["blocks"]["crn_seeds"]
    monkeypatch.setenv("AWS_BATCH_JOB_ARRAY_INDEX", "0")
    monkeypatch.setenv("AWS_BATCH_JOB_ID", "adv041-test-parent:1")
    with pytest.raises(SystemExit, match="contradictory"):
        ENTRY.build_argv(SimpleNamespace(index=None), block, 9101, tmp_path)


def _host(cpu_model: str = "Machinery Test CPU") -> dict[str, Any]:
    return {
        "cpu_architecture": "x86_64",
        "cpu_model": cpu_model,
        "cpu_flags_normalized_sorted_sha256": "a" * 64,
        "instance_type": "test.instance",
        "instance_type_source": "test",
        "python_implementation": "CPython",
        "python_version": "3.13.3",
        "numpy_version": "test-numpy",
        "worker_process_id": 4242,
    }


def _batch(_seed: int, seed_index: int) -> dict[str, Any]:
    return {
        "compute_environment": "test-ce",
        "job_id": f"adv041-test-parent:{seed_index}",
        "job_name": "adv041-test",
        "job_queue": "picard-campaign-queue",
        "job_attempt": "1",
        "array_index": str(seed_index),
        "array_size": "20",
    }


def _lambda_for(axis: Any, seed_index: int) -> float:
    baseline = 100.0 + seed_index * 0.01
    if axis is None:
        return baseline
    return baseline + 8.0 * float(axis.expected_sign)


def _config_witness(axis: Any) -> dict[str, Any]:
    expected = axis_screen.expected_resolved_config_values(axis)
    resolved = copy.deepcopy(expected)
    axis_id = "baseline" if axis is None else axis.axis_id
    parameter_path = "baseline" if axis is None else axis.parameter_path
    return {
        "axis": {
            "axis_id": axis_id,
            "parameter_path": parameter_path,
            "override_channel": axis_screen.axis_override_channel(axis),
            "expected_value": None if axis is None else axis.perturbed_value,
            "resolved_value": None if axis is None else axis.perturbed_value,
            "resolution_ok": True,
        },
        "expected": expected,
        "resolved": resolved,
    }


def _rung(seed: int, seed_index: int, axis: Any, order: int) -> dict[str, Any]:
    host = _host()
    batch = _batch(seed, seed_index)
    axis_id = "baseline" if axis is None else axis.axis_id
    parameter_path = "baseline" if axis is None else axis.parameter_path
    return {
        "rung_type": "baseline" if axis is None else "perturbed",
        "canonical_order": order,
        "axis_id": axis_id,
        "parameter_path": parameter_path,
        "override_channel": axis_screen.axis_override_channel(axis),
        "seed": seed,
        "num_epochs": 168,
        "clock_hours_per_epoch": 1.0,
        "clock_mode": "hours",
        "lambda_total": _lambda_for(axis, seed_index),
        "lambda_challenges": 200,
        "vsp_posted": True,
        "ever_infected": 20,
        "channel_reconciliation_ok": True,
        "wall_clock_s": 1.0,
        "config_witness": _config_witness(axis),
        "initial_state_witness": copy.deepcopy(axis_reduce.EXPECTED_INITIAL_STATE_WITNESS),
        "host": host,
        "batch": batch,
        "pairing_key_sha256": axis_screen.host_pairing_key_sha256(host, batch),
        "outcome": {"vsp_posted": True},
        "channel_reconciliation": {"reconciled": True},
    }


def _execution_provenance(seed: int, seed_index: int) -> dict[str, Any]:
    host = _host()
    batch = _batch(seed, seed_index)
    return {
        "engine_git_sha": "b" * 40,
        "engine_tree_sha256": "c" * 64,
        "overlay_tree_sha256": None,
        "campaign_image_digest": "sha256:" + "d" * 64,
        "completed_at_utc": "2026-12-24T00:00:00+00:00",
        "cpu_architecture": host["cpu_architecture"],
        "cpu_model": host["cpu_model"],
        "cpu_flags_normalized_sorted_sha256": host["cpu_flags_normalized_sorted_sha256"],
        "instance_type": host["instance_type"],
        "batch": {
            "job_id": batch["job_id"],
            "job_attempt": batch["job_attempt"],
            "array_index": batch["array_index"],
            "array_size": batch["array_size"],
        },
    }


def valid_artifacts() -> dict[int, dict[str, Any]]:
    artifacts: dict[int, dict[str, Any]] = {}
    axes = [None, *axis_screen.CANONICAL_SUPERCRITICAL_AXES]
    for seed_index, seed in enumerate(axis_screen.ADV041_CRN_SEEDS):
        rungs = [_rung(seed, seed_index, axis, order) for order, axis in enumerate(axes)]
        artifacts[seed] = {
            "schema": axis_screen.ARTIFACT_SCHEMA_VERSION,
            "artifact_kind": "noro_adv041_seed_axis_bundle",
            "campaign_name": axis_screen.CAMPAIGN_NAME,
            "created_utc": "2026-12-24T00:00:00Z",
            "seed": seed,
            "seed_index": seed_index,
            "lambda_definition": axis_screen.lambda_definition(),
            "operating_point": copy.deepcopy(axis_reduce.EXPECTED_OPERATING_POINT),
            "host_pairing": {
                "strategy": "same_host_one_batch_child_per_seed",
                "pairing_key_sha256": rungs[0]["pairing_key_sha256"],
                "rung_count": 9,
                "voyage_evaluation_count": 9,
                "all_rungs_same_host": True,
                "cross_host_stitching_detected": False,
            },
            "rungs": rungs,
            "execution_provenance": _execution_provenance(seed, seed_index),
        }
    return artifacts


def write_artifacts(directory: Path, artifacts: dict[int, dict[str, Any]]) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for seed, artifact in artifacts.items():
        (directory / f"adv041_seed_{seed}.json").write_text(
            json.dumps(artifact, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )


def assert_mutation_fails(
    tmp_path: Path,
    mutate: Callable[[dict[int, dict[str, Any]]], None],
    match: str,
) -> None:
    artifacts = valid_artifacts()
    mutate(artifacts)
    directory = tmp_path / "artifacts"
    write_artifacts(directory, artifacts)
    with pytest.raises(ValueError, match=match):
        axis_reduce.reduce_axis_screen_artifacts(directory)


def test_valid_mocked_artifact_set_reduces_through_existing_harness(tmp_path: Path) -> None:
    directory = tmp_path / "artifacts"
    write_artifacts(directory, valid_artifacts())
    receipt = axis_reduce.reduce_axis_screen_artifacts(directory)
    assert receipt["valid"] is True
    assert receipt["lambda_definition"] == axis_screen.lambda_definition()
    assert len(receipt["axes"]) == 8
    assert receipt["artifact_validation"] == {
        "artifact_schema": axis_screen.ARTIFACT_SCHEMA_VERSION,
        "artifact_count": 20,
        "seed_count": 20,
        "rungs_per_seed": 9,
        "batch_children": 20,
        "voyage_evaluations": 180,
        "same_host_pairing_validated": True,
        "cross_bundle_execution_identity_validated": True,
        "cross_host_stitching_detected": False,
    }
    assert all(axis["crn_paired"] is True for axis in receipt["axes"])
    assert all(axis["resolution_on_expected_infections"] == 1.0 for axis in receipt["axes"])


def test_missing_seed_rejected(tmp_path: Path) -> None:
    assert_mutation_fails(
        tmp_path,
        lambda artifacts: artifacts.pop(9120),
        "missing CRN seeds",
    )


def test_nested_success_object_rejected_by_exact_root_enumeration(tmp_path: Path) -> None:
    artifacts = valid_artifacts()
    directory = tmp_path / "artifacts"
    write_artifacts(directory, artifacts)
    duplicate = json.loads(json.dumps(artifacts[9101]))
    duplicate_dir = directory / "crn_seeds"
    duplicate_dir.mkdir()
    (duplicate_dir / "adv041_seed_9101.json").write_text(
        json.dumps(duplicate), encoding="utf-8",
    )
    with pytest.raises(ValueError, match="exact root-object enumeration failed"):
        axis_reduce.reduce_axis_screen_artifacts(directory)


def test_failure_prefix_artifacts_are_excluded_not_counted_as_success(tmp_path: Path) -> None:
    artifacts = valid_artifacts()
    directory = tmp_path / "artifacts"
    write_artifacts(directory, artifacts)
    failure_dir = directory / "failed" / "attempt-1"
    failure_dir.mkdir(parents=True)
    (failure_dir / "adv041_seed_9101.json").write_text(
        json.dumps(artifacts[9101]), encoding="utf-8",
    )
    receipt = axis_reduce.reduce_axis_screen_artifacts(directory)
    assert receipt["valid"] is True

    (directory / "adv041_seed_9101.json").unlink()
    with pytest.raises(ValueError, match="missing CRN seeds"):
        axis_reduce.reduce_axis_screen_artifacts(directory)


def test_operational_wiring_artifacts_are_excluded_from_scientific_enumeration(tmp_path: Path) -> None:
    directory = tmp_path / "artifacts"
    write_artifacts(directory, valid_artifacts())
    (directory / "adv041_operational_seed_9101.json").write_text(
        json.dumps({"wiring_only": True}), encoding="utf-8",
    )
    receipt = axis_reduce.reduce_axis_screen_artifacts(directory)
    assert receipt["valid"] is True


def test_unexpected_root_object_rejected_by_exact_enumeration(tmp_path: Path) -> None:
    directory = tmp_path / "artifacts"
    write_artifacts(directory, valid_artifacts())
    (directory / "notes.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="exact root-object enumeration failed"):
        axis_reduce.reduce_axis_screen_artifacts(directory)


def test_filename_seed_mismatch_rejected(tmp_path: Path) -> None:
    artifacts = valid_artifacts()
    directory = tmp_path / "artifacts"
    write_artifacts(directory, artifacts)
    (directory / "adv041_seed_9101.json").unlink()
    (directory / "adv041_seed_9102.json").write_text(
        json.dumps(artifacts[9101]), encoding="utf-8",
    )
    with pytest.raises(ValueError, match="artifact filename does not match"):
        axis_reduce.reduce_axis_screen_artifacts(directory)


def test_unexpected_seed_rejected(tmp_path: Path) -> None:
    def mutate(artifacts: dict[int, dict[str, Any]]) -> None:
        artifacts[9000] = copy.deepcopy(artifacts.pop(9101))
        artifacts[9000]["seed"] = 9000

    assert_mutation_fails(tmp_path, mutate, "unexpected or invalid seed")


def test_axis_count_validation_rejects_missing_rung(tmp_path: Path) -> None:
    def mutate(artifacts: dict[int, dict[str, Any]]) -> None:
        artifacts[9101]["rungs"].pop()

    assert_mutation_fails(tmp_path, mutate, "exactly 9 rungs")


def test_unknown_axis_rejected(tmp_path: Path) -> None:
    def mutate(artifacts: dict[int, dict[str, Any]]) -> None:
        artifacts[9101]["rungs"][1]["axis_id"] = "unknown_axis"

    assert_mutation_fails(tmp_path, mutate, "unknown axis")


def test_exact_crn_pairing_array_index_rejected_on_mismatch(tmp_path: Path) -> None:
    def mutate(artifacts: dict[int, dict[str, Any]]) -> None:
        for rung in artifacts[9101]["rungs"]:
            rung["batch"]["array_index"] = "3"
            rung["batch"]["job_id"] = "adv041-test-parent:3"
            rung["pairing_key_sha256"] = axis_screen.host_pairing_key_sha256(
                rung["host"], rung["batch"],
            )
        artifacts[9101]["host_pairing"]["pairing_key_sha256"] = artifacts[9101]["rungs"][0][
            "pairing_key_sha256"
        ]

    assert_mutation_fails(tmp_path, mutate, "Batch array index")


def test_unindexed_batch_child_job_id_rejected(tmp_path: Path) -> None:
    def mutate(artifacts: dict[int, dict[str, Any]]) -> None:
        for rung in artifacts[9101]["rungs"]:
            rung["batch"]["job_id"] = "adv041-test-parent"
            rung["pairing_key_sha256"] = axis_screen.host_pairing_key_sha256(
                rung["host"], rung["batch"],
            )
        artifacts[9101]["host_pairing"]["pairing_key_sha256"] = artifacts[9101]["rungs"][0][
            "pairing_key_sha256"
        ]

    assert_mutation_fails(tmp_path, mutate, "indexed AWS Batch child id")


def test_wrong_epoch_count_rejected(tmp_path: Path) -> None:
    def mutate(artifacts: dict[int, dict[str, Any]]) -> None:
        artifacts[9101]["rungs"][0]["num_epochs"] = 1

    assert_mutation_fails(tmp_path, mutate, "frozen 168-epoch design")


def test_unresolved_parameter_witness_rejected(tmp_path: Path) -> None:
    def mutate(artifacts: dict[int, dict[str, Any]]) -> None:
        artifacts[9101]["rungs"][0]["config_witness"]["resolved"]["norwalk_gi.dose_adjustment"] = 7.57

    assert_mutation_fails(tmp_path, mutate, "config_witness.resolved values differ")


def test_numeric_boolean_witness_rejected(tmp_path: Path) -> None:
    def mutate(artifacts: dict[int, dict[str, Any]]) -> None:
        artifacts[9101]["rungs"][0]["config_witness"]["resolved"]["symptom_withdrawal.enabled"] = 1

    assert_mutation_fails(tmp_path, mutate, "config_witness.resolved values differ")


def test_host_mixing_within_seed_rejected(tmp_path: Path) -> None:
    def mutate(artifacts: dict[int, dict[str, Any]]) -> None:
        rung = artifacts[9101]["rungs"][4]
        rung["host"]["cpu_model"] = "Different CPU"
        rung["pairing_key_sha256"] = axis_screen.host_pairing_key_sha256(
            rung["host"], rung["batch"],
        )

    assert_mutation_fails(tmp_path, mutate, "host mixing within one seed-paired bundle")


def test_inconsistent_redundant_batch_provenance_rejected(tmp_path: Path) -> None:
    def mutate(artifacts: dict[int, dict[str, Any]]) -> None:
        artifacts[9101]["rungs"][4]["batch"]["job_queue"] = "other-queue"

    assert_mutation_fails(tmp_path, mutate, "provenance is not identical")


def test_unknown_cpu_provenance_rejected(tmp_path: Path) -> None:
    def mutate(artifacts: dict[int, dict[str, Any]]) -> None:
        artifacts[9101]["rungs"][0]["host"]["cpu_model"] = "unknown"

    assert_mutation_fails(tmp_path, mutate, "observed CPU provenance")


def test_missing_batch_identity_rejected(tmp_path: Path) -> None:
    def mutate(artifacts: dict[int, dict[str, Any]]) -> None:
        for rung in artifacts[9101]["rungs"]:
            rung["batch"]["job_id"] = None
            rung["pairing_key_sha256"] = axis_screen.host_pairing_key_sha256(
                rung["host"], rung["batch"],
            )
        artifacts[9101]["host_pairing"]["pairing_key_sha256"] = artifacts[9101]["rungs"][0][
            "pairing_key_sha256"
        ]

    assert_mutation_fails(tmp_path, mutate, "batch.job_id must be a non-empty AWS Batch job id")


def test_nonstring_batch_job_name_rejected(tmp_path: Path) -> None:
    def mutate(artifacts: dict[int, dict[str, Any]]) -> None:
        artifacts[9101]["rungs"][0]["batch"]["job_name"] = 7

    assert_mutation_fails(tmp_path, mutate, "batch.job_name must be a string or null")


def test_wrong_batch_array_size_rejected(tmp_path: Path) -> None:
    def mutate(artifacts: dict[int, dict[str, Any]]) -> None:
        artifacts[9101]["rungs"][0]["batch"]["array_size"] = "19"

    assert_mutation_fails(tmp_path, mutate, "batch.array_size must equal the frozen 20-child array size")


def _set_array_size(artifacts: dict[int, dict[str, Any]], value: Any) -> None:
    for artifact in artifacts.values():
        for rung in artifact["rungs"]:
            rung["batch"]["array_size"] = value


@pytest.mark.parametrize("array_size", [None, 20])
def test_aws_array_size_null_or_explicit_twenty_reduces(
    tmp_path: Path,
    array_size: Any,
) -> None:
    artifacts = valid_artifacts()
    _set_array_size(artifacts, array_size)
    directory = tmp_path / "artifacts"
    write_artifacts(directory, artifacts)
    receipt = axis_reduce.reduce_axis_screen_artifacts(directory)
    assert receipt["valid"] is True


def _retarget_artifact_parent(artifact: dict[str, Any], parent: str) -> None:
    for rung in artifact["rungs"]:
        batch = copy.deepcopy(rung["batch"])
        batch["job_id"] = f"{parent}:{batch['array_index']}"
        rung["batch"] = batch
        rung["pairing_key_sha256"] = axis_screen.host_pairing_key_sha256(
            rung["host"], batch,
        )
    artifact["host_pairing"]["pairing_key_sha256"] = artifact["rungs"][0]["pairing_key_sha256"]
    artifact["execution_provenance"]["batch"]["job_id"] = artifact["rungs"][0]["batch"]["job_id"]


def test_mixed_batch_parent_jobs_across_seeds_rejected(tmp_path: Path) -> None:
    def mutate(artifacts: dict[int, dict[str, Any]]) -> None:
        _retarget_artifact_parent(artifacts[9101], "adv041-resubmitted-parent")

    assert_mutation_fails(tmp_path, mutate, "mixed Batch parent job identities")


def test_mixed_immutable_execution_provenance_across_seeds_rejected(tmp_path: Path) -> None:
    def mutate(artifacts: dict[int, dict[str, Any]]) -> None:
        artifacts[9101]["execution_provenance"]["campaign_image_digest"] = "sha256:" + "e" * 64

    assert_mutation_fails(tmp_path, mutate, "mixed immutable execution provenance")


def test_partially_missing_execution_provenance_across_seeds_rejected(tmp_path: Path) -> None:
    def mutate(artifacts: dict[int, dict[str, Any]]) -> None:
        artifacts[9101]["execution_provenance"] = {}

    assert_mutation_fails(tmp_path, mutate, "mixed immutable execution provenance")


def test_invalid_initial_state_witness_rejected(tmp_path: Path) -> None:
    def mutate(artifacts: dict[int, dict[str, Any]]) -> None:
        artifacts[9101]["rungs"][0]["initial_state_witness"]["symptomatic_introduction_count"] = 4

    assert_mutation_fails(tmp_path, mutate, "initial_state_witness values differ")


def test_negative_lambda_rejected(tmp_path: Path) -> None:
    def mutate(artifacts: dict[int, dict[str, Any]]) -> None:
        artifacts[9101]["rungs"][0]["lambda_total"] = -1.0

    assert_mutation_fails(tmp_path, mutate, "lambda_total must be finite and non-negative")


def test_lambda_total_above_challenge_count_rejected(tmp_path: Path) -> None:
    def mutate(artifacts: dict[int, dict[str, Any]]) -> None:
        artifacts[9101]["rungs"][0]["lambda_challenges"] = 99

    assert_mutation_fails(tmp_path, mutate, "cannot exceed the count")


def test_invalid_vsp_boolean_rejected(tmp_path: Path) -> None:
    def mutate(artifacts: dict[int, dict[str, Any]]) -> None:
        artifacts[9101]["rungs"][0]["vsp_posted"] = "yes"

    assert_mutation_fails(tmp_path, mutate, "vsp_posted must be a boolean")


def test_execution_provenance_contradiction_rejected(tmp_path: Path) -> None:
    def mutate(artifacts: dict[int, dict[str, Any]]) -> None:
        artifacts[9101]["execution_provenance"]["cpu_model"] = "Contradictory CPU"

    assert_mutation_fails(tmp_path, mutate, "execution provenance host field cpu_model")


def test_execution_provenance_batch_contradiction_rejected(tmp_path: Path) -> None:
    def mutate(artifacts: dict[int, dict[str, Any]]) -> None:
        artifacts[9101]["execution_provenance"]["batch"]["job_id"] = "wrong-parent:0"

    assert_mutation_fails(tmp_path, mutate, "execution provenance Batch field job_id")


def test_forbidden_metric_token_in_artifact_rejected(tmp_path: Path) -> None:
    def mutate(artifacts: dict[int, dict[str, Any]]) -> None:
        artifacts[9101]["scored_metrics"] = ["isakbaeva_day5_cabinmate_or"]

    assert_mutation_fails(tmp_path, mutate, "ADV-048-forbidden")


def test_forbidden_covid_t3_token_in_artifact_rejected(tmp_path: Path) -> None:
    def mutate(artifacts: dict[int, dict[str, Any]]) -> None:
        artifacts[9101]["rungs"][0]["outcome"]["calibration_reference"] = "covid.T3"

    assert_mutation_fails(tmp_path, mutate, "ADV-048-forbidden")


def test_batch_entrypoint_provenance_augmentation_remains_schema_valid(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    artifact = valid_artifacts()[9101]
    artifact["execution_provenance"] = {}
    artifact_path = tmp_path / "adv041_seed_9101.json"
    artifact_path.write_text(json.dumps(artifact), encoding="utf-8")
    host = _host()
    batch = _batch(9101, 0)
    monkeypatch.setattr(
        execution_provenance_module, "host_hardware_provenance", lambda: copy.deepcopy(host),
    )
    monkeypatch.setenv("AWS_BATCH_JOB_ID", batch["job_id"])
    monkeypatch.setenv("AWS_BATCH_JOB_ATTEMPT", batch["job_attempt"])
    monkeypatch.setenv("AWS_BATCH_JOB_ARRAY_INDEX", batch["array_index"])
    monkeypatch.setenv("AWS_BATCH_JOB_ARRAY_SIZE", batch["array_size"])
    monkeypatch.setenv("AWS_BATCH_JQ_NAME", batch["job_queue"])
    monkeypatch.setenv("AWS_BATCH_CE_NAME", batch["compute_environment"])
    monkeypatch.setenv("ENGINE_GIT_SHA", "b" * 40)
    monkeypatch.setenv("ENGINE_TREE_SHA256", "c" * 64)
    monkeypatch.setenv("CAMPAIGN_IMAGE", "example.test/picard-campaign@sha256:" + "d" * 64)
    monkeypatch.delenv("OVERLAY_TREE_SHA256", raising=False)

    campaign_entrypoint._augment_json_artifacts([artifact_path], {"args": {}})

    augmented = json.loads(artifact_path.read_text(encoding="utf-8"))
    axis_reduce.validate_seed_artifact(
        augmented, source=str(artifact_path), expected_seed=9101, expected_seed_index=0,
    )
    assert augmented["execution_provenance"]["engine_git_sha"] == "b" * 40
    assert augmented["execution_provenance"]["batch"]["job_id"] == batch["job_id"]


def _operational_batch() -> dict[str, Any]:
    return {
        "compute_environment": "test-ce",
        "job_id": "adv041-operational-job",
        "job_name": "adv041-operational-canary",
        "job_queue": "picard-campaign-queue",
        "job_attempt": "1",
        "array_index": None,
        "array_size": None,
    }


def operational_artifact(seed: int = 9101) -> dict[str, Any]:
    artifact = copy.deepcopy(valid_artifacts()[seed])
    batch = _operational_batch()
    for rung in artifact["rungs"]:
        rung["batch"] = copy.deepcopy(batch)
        rung["pairing_key_sha256"] = axis_screen.host_pairing_key_sha256(
            rung["host"], rung["batch"],
        )
    artifact["host_pairing"]["pairing_key_sha256"] = artifact["rungs"][0]["pairing_key_sha256"]
    artifact["execution_provenance"]["batch"] = {
        "job_id": batch["job_id"],
        "job_attempt": batch["job_attempt"],
        "array_index": None,
        "array_size": None,
    }
    return artifact


def write_operational_artifact(directory: Path, artifact: dict[str, Any]) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"adv041_operational_seed_{artifact['seed']}.json"
    path.write_text(json.dumps(artifact, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def operational_validation_receipt(directory: Path, **overrides: Any) -> dict[str, Any]:
    kwargs = {
        "campaign_queue": "picard-campaign-queue",
        "campaign_s3_prefix": "campaign/noro_adv041_supercritical_axis_screen/",
        "campaign_image_digest": "sha256:" + "d" * 64,
        "campaign_engine_git_sha": "b" * 40,
        "campaign_engine_tree_sha256": "c" * 64,
    }
    kwargs.update(overrides)
    return VALIDATE.validate_operational_canary(directory, **kwargs)


def test_operational_validator_accepts_real_single_job_array_null_artifact(tmp_path: Path) -> None:
    directory = tmp_path / "operational"
    write_operational_artifact(directory, operational_artifact())
    receipt = operational_validation_receipt(directory)
    assert receipt["valid"] is True
    assert receipt["errors"] == []
    assert receipt["warnings"] == []
    assert receipt["cells_present"] == 1
    assert receipt["canary_cells_validated"] == 1
    assert receipt["canary_nondegenerate"] is True
    assert receipt["operational_seed"] == 9101
    assert receipt["operational_seed_index"] == 0
    assert receipt["validation_scope"] == "one_child_operational_wiring_only_not_scientific_evidence"


def test_operational_validator_accepts_null_aws_batch_job_name(tmp_path: Path) -> None:
    artifact = operational_artifact()
    for rung in artifact["rungs"]:
        rung["batch"]["job_name"] = None
    directory = tmp_path / "operational"
    write_operational_artifact(directory, artifact)
    receipt = operational_validation_receipt(directory)
    assert receipt["valid"] is True
    assert receipt["errors"] == []


def test_operational_validator_excludes_canonical_scientific_filename(tmp_path: Path) -> None:
    directory = tmp_path / "operational"
    write_artifacts(directory, {9101: valid_artifacts()[9101]})
    receipt = operational_validation_receipt(directory)
    assert receipt["valid"] is False
    assert receipt["cells_present"] == 0
    assert any("exact root-object enumeration failed" in error for error in receipt["errors"])
    assert any("expected exactly one operational root artifact" in error for error in receipt["errors"])


def test_operational_validator_rejects_padded_seed_filename(tmp_path: Path) -> None:
    directory = tmp_path / "operational"
    artifact = operational_artifact()
    write_operational_artifact(directory, artifact)
    canonical = directory / "adv041_operational_seed_9101.json"
    canonical.rename(directory / "adv041_operational_seed_09101.json")
    receipt = operational_validation_receipt(directory)
    assert receipt["valid"] is False
    assert any("exact unpadded canonical seed" in error for error in receipt["errors"])


def test_operational_validator_excludes_failure_prefix_without_invalidating_success(tmp_path: Path) -> None:
    directory = tmp_path / "operational"
    artifact = operational_artifact()
    write_operational_artifact(directory, artifact)
    failure_dir = directory / "failed" / "attempt-1"
    failure_dir.mkdir(parents=True)
    (failure_dir / "adv041_operational_seed_9101.json").write_text(
        json.dumps(artifact), encoding="utf-8",
    )
    receipt = operational_validation_receipt(directory)
    assert receipt["valid"] is True
    assert receipt["warnings"] == ["excluded 1 failure-prefix objects from success validation"]


def test_operational_validator_rejects_array_identity(tmp_path: Path) -> None:
    artifact = operational_artifact()
    for rung in artifact["rungs"]:
        rung["batch"]["array_index"] = "0"
    directory = tmp_path / "operational"
    write_operational_artifact(directory, artifact)
    receipt = operational_validation_receipt(directory)
    assert receipt["valid"] is False
    assert any("must not carry Batch array identity" in error for error in receipt["errors"])


def test_operational_validator_rejects_execution_pin_mismatch(tmp_path: Path) -> None:
    directory = tmp_path / "operational"
    write_operational_artifact(directory, operational_artifact())
    receipt = operational_validation_receipt(
        directory,
        campaign_image_digest="sha256:" + "e" * 64,
    )
    assert receipt["valid"] is False
    assert any("campaign_image_digest" in error for error in receipt["errors"])


def test_operational_validator_rejects_multiple_root_success_objects(tmp_path: Path) -> None:
    directory = tmp_path / "operational"
    write_operational_artifact(directory, operational_artifact(9101))
    write_operational_artifact(directory, operational_artifact(9102))
    receipt = operational_validation_receipt(directory)
    assert receipt["valid"] is False
    assert any("expected exactly one operational root artifact" in error for error in receipt["errors"])


def test_operational_validator_cli_writes_fail_closed_receipt(tmp_path: Path) -> None:
    input_dir = tmp_path / "empty"
    input_dir.mkdir()
    output = tmp_path / "receipt.json"
    rc = VALIDATE.main([
        "--input-dir", str(input_dir),
        "--output", str(output),
        "--campaign-queue", "picard-campaign-queue",
        "--campaign-s3-prefix", "campaign/noro_adv041_supercritical_axis_screen/",
    ])
    assert rc == 2
    receipt = json.loads(output.read_text(encoding="utf-8"))
    assert receipt["valid"] is False
    assert receipt["errors"]


def test_validate_canonical_axis_sequence_rejects_wrong_count() -> None:
    with pytest.raises(ValueError, match="exactly 8 axes"):
        axis_screen.validate_canonical_axis_sequence(
            axis_screen.CANONICAL_SUPERCRITICAL_AXES[:-1],
        )


def test_moratorium_rejection_remains_fail_closed() -> None:
    with pytest.raises(ValueError, match="forbidden hull"):
        axis_screen.validate_moratorium_compliance(
            hull="greg_mortimer", pathogen="norovirus",
        )
    with pytest.raises(ValueError, match="forbidden pathogen"):
        axis_screen.validate_moratorium_compliance(
            hull="classic_cruise_1900", pathogen="covid.H5",
        )
    with pytest.raises(ValueError, match="forbidden pathogen"):
        axis_screen.validate_moratorium_compliance(
            hull="classic_cruise_1900", pathogen="covid.T3",
        )
    with pytest.raises(ValueError, match="forbidden scored metric"):
        axis_screen.validate_moratorium_compliance(
            hull="classic_cruise_1900",
            pathogen="norovirus",
            scored_metrics=["isakbaeva_day5_cabinmate_or"],
        )
    with pytest.raises(ValueError, match="forbidden scored metric"):
        axis_screen.validate_moratorium_compliance(
            hull="classic_cruise_1900",
            pathogen="norovirus",
            scored_metrics=["covid.T3"],
        )


def test_cli_dry_run_manifest_and_direct_execution_refusal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    assert axis_screen.main([
        "--dry-run-manifest", "--n-seeds", "20", "--out-dir", "out",
    ]) == 0
    manifest = json.loads((tmp_path / "out" / "adv041_supercritical_axis_screen_manifest.json").read_text())
    assert manifest["total_planned_runs"] == 180
    assert manifest["execution_shape"]["batch_children"] == 20
    assert manifest["execution_shape"]["voyage_evaluations"] == 180
    assert manifest["execution_shape"]["same_host_pairing"] is True
    assert manifest["lambda_definition"] == axis_screen.lambda_definition()
    assert axis_screen.main(["--out-dir", "out-direct"]) == 2


def test_cli_reduces_already_downloaded_artifacts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    artifact_dir = tmp_path / "downloaded"
    write_artifacts(artifact_dir, valid_artifacts())
    rc = axis_screen.main([
        "--reduce-artifacts", str(artifact_dir), "--out-dir", "receipt-out",
    ])
    assert rc == 0
    receipt_path = tmp_path / "receipt-out" / "adv041_supercritical_axis_screen_receipt.json"
    receipt = json.loads(receipt_path.read_text())
    assert receipt["valid"] is True
    assert receipt["artifact_validation"]["voyage_evaluations"] == 180


def test_cli_rejects_simultaneous_dry_run_and_reduction(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    assert axis_screen.main([
        "--dry-run-manifest", "--reduce-artifacts", "artifacts", "--out-dir", "out",
    ]) == 2


# ---------------------------------------------------------------------------
# ADV-104: 1-epoch fixed-shedder mass-balance physics sign verification,
# dormant sanitary mode guards, and paired mean 95% CI liveness gating
# ---------------------------------------------------------------------------


def _sign_of_delta(perturbed: float, baseline: float, *, tol: float = 1e-12) -> int:
    diff = perturbed - baseline
    if diff > tol:
        return 1
    if diff < -tol:
        return -1
    return 0


def test_all_canonical_axes_expected_sign_matches_1epoch_fixed_shedder_mass_balance_physics() -> None:
    """ADV-104: every canonical axis expected_sign agrees with 1-epoch fixed-shedder engine physics."""
    import math
    import numpy as np
    from engines.crew_duty_exclusion import CrewDutyExclusionPolicy, CrewDutyExclusionTracker
    from engines.fomite_surfaces import PerSurfaceFomiteState, parse_per_surface_config
    from engines.symptom_withdrawal import SymptomWithdrawal
    from engines.transmission_core import _parse_sanitary_visit_mode

    def _fomite_pickup(ztype: str, *, touch_share: str = "declared", area_scale: float = 1.0) -> float:
        cfg = parse_per_surface_config({
            "fomite_surface_representation": "per_surface",
            "fomite_area_basis": "derived",
            "fomite_touch_share": touch_share,
        })
        st = PerSurfaceFomiteState(cfg)
        inv = st.register_unit(
            unit_key=f"u_{ztype}",
            zone_class=ztype,
            pooled_area_m2=10.0,
            water_closets=2,
            zone_coverage=0.8,
            area_scale=area_scale,
        )
        st.deposit(f"u_{ztype}", "norwalk_gi", 1.0e5, inv)
        reqs = st.pickup_requests(
            inv,
            f"u_{ztype}",
            "norwalk_gi",
            contacts=10.0,
            used_fraction=0.1,
            hand_area_m2=0.004,
            transfer_efficiency=0.1,
        )
        return float(sum(reqs.values()))

    axes_by_id = {a.axis_id: a for a in axis_screen.CANONICAL_SUPERCRITICAL_AXES}
    assert set(axes_by_id) == set(EXPECTED_AXIS_IDS)

    # 1 & 2. dose_adjustment_down (6.57 -> 6.07) & dose_adjustment_up (6.57 -> 7.07)
    # Engine recipient-boundary challenge scale: 10^(dose_adjustment_reference - dose_adjustment)
    ref_adj = axis_screen.DEFAULT_DOSE_ADJ_REFERENCE
    fixed_gec_dose = 1e-2
    k_susc = 0.05

    def _dose_lambda(adj: float) -> float:
        scale = math.pow(10.0, ref_adj - adj)
        return -math.expm1(-k_susc * scale * fixed_gec_dose)

    for axis_id in ("dose_adjustment_down", "dose_adjustment_up"):
        spec = axes_by_id[axis_id]
        base_lam = _dose_lambda(float(spec.baseline_value))
        pert_lam = _dose_lambda(float(spec.perturbed_value))
        assert _sign_of_delta(pert_lam, base_lam) == spec.expected_sign, (
            f"{axis_id}: expected_sign={spec.expected_sign}, base={base_lam}, pert={pert_lam}"
        )

    # 3. sanitary_visit_mode_dwell ("none" -> "dwell_weighted")
    # Under "none", shared-head deposit/pickup is 0; under "dwell_weighted", fixed shedder deposits onto head surfaces.
    san_spec = axes_by_id["sanitary_visit_mode_dwell"]
    base_mode = _parse_sanitary_visit_mode({"sanitary_visit_mode": san_spec.baseline_value})
    pert_mode = _parse_sanitary_visit_mode({"sanitary_visit_mode": san_spec.perturbed_value})
    assert base_mode == "none" and pert_mode == "dwell_weighted"
    san_pickup = _fomite_pickup("sanitary", touch_share="declared", area_scale=1.0)
    assert san_pickup > 0.0
    base_san_lam = 0.0  # dormant under "none"
    pert_san_lam = -math.expm1(-k_susc * san_pickup)
    assert _sign_of_delta(pert_san_lam, base_san_lam) == san_spec.expected_sign

    # 4. symptom_withdrawal_disabled (True -> False)
    sw_spec = axes_by_id["symptom_withdrawal_disabled"]
    sw_base = SymptomWithdrawal({"enabled": bool(sw_spec.baseline_value)}, seed=9101)
    sw_pert = SymptomWithdrawal({"enabled": bool(sw_spec.perturbed_value)}, seed=9101)
    assert sw_base.enabled is True and sw_pert.enabled is False
    # 1-epoch public-zone shedder presence fraction for a moderate enteric symptomatic shedder
    p_withdraw_base = sw_base.enteric_probability_by_severity["moderate"] if sw_base.enabled else 0.0
    p_withdraw_pert = sw_pert.enteric_probability_by_severity["moderate"] if sw_pert.enabled else 0.0
    assert p_withdraw_base > 0.0 and p_withdraw_pert == 0.0
    # Public-zone 1-epoch fixed-shedder Lambda scales with active public presence (1 - p_withdraw)
    base_sw_lam = (1.0 - p_withdraw_base) * (-math.expm1(-k_susc * 1.0))
    pert_sw_lam = (1.0 - p_withdraw_pert) * (-math.expm1(-k_susc * 1.0))
    assert _sign_of_delta(pert_sw_lam, base_sw_lam) == sw_spec.expected_sign

    # 5. high_touch_area_scale_2x (1.0 -> 2.0): doubling area halves concentration m/A in every zone class
    area_spec = axes_by_id["high_touch_area_scale_2x"]
    assert area_spec.expected_sign == -1
    for ztype in ("cabin", "dining", "public", "sanitary"):
        pick_base = _fomite_pickup(ztype, touch_share="declared", area_scale=float(area_spec.baseline_value))
        pick_pert = _fomite_pickup(ztype, touch_share="declared", area_scale=float(area_spec.perturbed_value))
        assert pick_pert == pytest.approx(0.5 * pick_base, rel=1e-9)
        k_fomite = 1.0e-3  # unsaturated GEC->IU hazard regime
        assert _sign_of_delta(
            -math.expm1(-k_fomite * pick_pert), -math.expm1(-k_fomite * pick_base),
        ) == area_spec.expected_sign

    # 6. fomite_touch_share_areal ("declared" -> "areal"): Cauchy-Schwarz minimum strictly lowers pickup
    share_spec = axes_by_id["fomite_touch_share_areal"]
    assert share_spec.expected_sign == -1
    for ztype in ("cabin", "dining", "public", "sanitary"):
        pick_base = _fomite_pickup(ztype, touch_share=str(share_spec.baseline_value), area_scale=1.0)
        pick_pert = _fomite_pickup(ztype, touch_share=str(share_spec.perturbed_value), area_scale=1.0)
        assert pick_pert < pick_base
        k_fomite = 1.0e-3  # unsaturated GEC->IU hazard regime
        assert _sign_of_delta(
            -math.expm1(-k_fomite * pick_pert), -math.expm1(-k_fomite * pick_base),
        ) == share_spec.expected_sign

    # 7. service_responder_uniform ("section" -> "uniform"): concave hazard across K deliveries & N_crew stewards
    svc_spec = axes_by_id["service_responder_uniform"]
    assert svc_spec.baseline_value == "section" and svc_spec.perturbed_value == "uniform"
    k_deliveries = 8
    n_crew = 20
    per_delivery_dose = 0.25
    # Section mode: all k_deliveries hit 1 bound steward -> summed challenge prob = 1 - exp(-K * d)
    base_svc_lam = -math.expm1(-k_deliveries * per_delivery_dose)
    # Uniform mode: each delivery hits a uniform steward among n_crew -> exact expectation via Binomial(K, 1/N)
    # E[sum_j (1 - exp(-M_j * d))] = N * (1 - E[exp(-M_1 * d)]) = N * (1 - (1 - 1/N + exp(-d)/N)^K)
    pert_svc_lam = n_crew * (
        1.0 - math.pow(1.0 - (1.0 / n_crew) + (math.exp(-per_delivery_dose) / n_crew), k_deliveries)
    )
    assert _sign_of_delta(pert_svc_lam, base_svc_lam) == svc_spec.expected_sign

    # 8. crew_duty_exclusion_disabled (True -> False)
    crew_spec = axes_by_id["crew_duty_exclusion_disabled"]
    pol_base = CrewDutyExclusionPolicy.from_config({"enabled": bool(crew_spec.baseline_value)})
    pol_pert = CrewDutyExclusionPolicy.from_config({"enabled": bool(crew_spec.perturbed_value)})
    trk_base = CrewDutyExclusionTracker(
        policy=pol_base,
        food_employee_ids=frozenset({1, 2, 3, 4}),
        crew_ids=frozenset({1, 2, 3, 4}),
        rng=np.random.default_rng(9101),
    )
    trk_pert = CrewDutyExclusionTracker(
        policy=pol_pert,
        food_employee_ids=frozenset({1, 2, 3, 4}),
        crew_ids=frozenset({1, 2, 3, 4}),
        rng=np.random.default_rng(9101),
    )
    assert trk_base.enabled is True and trk_pert.enabled is False
    # Active symptomatic crew fraction on duty: (1 - compliance_fraction) when enabled vs 1.0 when disabled
    active_base = 1.0 - pol_base.compliance_fraction
    active_pert = 1.0
    assert active_pert > active_base
    assert _sign_of_delta(active_pert, active_base) == crew_spec.expected_sign


def test_dormant_sanitary_mode_guard_fails_closed() -> None:
    """ADV-104: dormant/unknown sanitary_visit_mode and dormant sanitary sub-knobs fail closed."""
    # Canonical axes pass (baseline "none" -> "dwell_weighted")
    axis_screen.validate_sanitary_mode_axes(axis_screen.CANONICAL_SUPERCRITICAL_AXES)

    # Dormant / no-op perturbation ("none" -> "none") rejected
    dormant_noop = axis_screen.AxisRungSpec(
        axis_id="sanitary_noop",
        parameter_path="transmission.sanitary_visit_mode",
        baseline_value="none",
        perturbed_value="none",
        expected_sign=1,
    )
    with pytest.raises(ValueError, match="ADV-104"):
        axis_screen.validate_sanitary_mode_axes((dormant_noop,))
    with pytest.raises(ValueError, match="ADV-104"):
        axis_screen.build_wave3_execution_manifest(axes=(dormant_noop,))

    # Unknown sanitary_visit_mode rejected
    unknown_mode = axis_screen.AxisRungSpec(
        axis_id="sanitary_unknown",
        parameter_path="transmission.sanitary_visit_mode",
        baseline_value="none",
        perturbed_value="legacy_dormant",
        expected_sign=1,
    )
    with pytest.raises(ValueError, match="unsupported sanitary_visit_mode"):
        axis_screen.validate_sanitary_mode_axes((unknown_mode,))

    # Secondary sanitary sub-parameter screened while baseline sanitary_visit_mode is "none" rejected
    dormant_subknob = axis_screen.AxisRungSpec(
        axis_id="sanitary_dwell_2x",
        parameter_path="transmission.sanitary_dwell_seconds",
        baseline_value=155.0,
        perturbed_value=310.0,
        expected_sign=1,
    )
    with pytest.raises(ValueError, match="dormant sanitary axis"):
        axis_screen.validate_sanitary_mode_axes((dormant_subknob,), baseline_sanitary_visit_mode="none")

    # Same secondary sanitary sub-parameter IS allowed when baseline sanitary_visit_mode is active
    axis_screen.validate_sanitary_mode_axes((dormant_subknob,), baseline_sanitary_visit_mode="dwell_weighted")

    # Corrupted receipt with a dormant secondary sanitary axis fails screen_checks fail-closed
    seeds = axis_screen.default_crn_seeds(n_seeds=20, start_seed=9101)
    receipt = axis_screen.run_supercritical_axis_screen(
        lambda spec, s_seq, _cfg: [
            axis_screen.SeedRunOutcome(
                seed=s,
                lambda_total=150.0 if spec is None else 150.0 + 25.0 * spec.expected_sign,
                vsp_posted=True,
            )
            for s in s_seq
        ],
        seeds=seeds,
        axes=(axis_screen.CANONICAL_SUPERCRITICAL_AXES[0],),
    )
    assert receipt["checks"]["sanitary_axes_not_dormant"] is True
    corrupted = copy.deepcopy(receipt)
    corrupted["axes"][0]["parameter_path"] = "transmission.sanitary_dwell_seconds"
    assert axis_screen.screen_checks(corrupted)["sanitary_axes_not_dormant"] is False


def test_paired_ci95_liveness_gate_replaces_per_seed_concordance_gate() -> None:
    """ADV-104: axis with < 0.80 per-seed concordance but strict paired 95% CI & |Delta Lambda| >= 2 passes;
    axis whose paired 95% CI spans zero fails even if |Delta Lambda| >= 2."""
    seeds = axis_screen.default_crn_seeds(n_seeds=20, start_seed=9101)
    spec_down = axis_screen.CANONICAL_SUPERCRITICAL_AXES[1]  # dose_adjustment_up, expected_sign = -1

    # 14/20 seeds negative (-150), 6/20 seeds slightly positive (+10):
    # resolution = 0.70 (< 0.80), mean_delta = -102.0, SE ~= 16.9, 95% t-CI strictly < 0 -> PASS
    deltas_resolved = [-150.0] * 14 + [10.0] * 6

    def _eval_low_concordance_strict_ci(
        spec: axis_screen.AxisRungSpec | None,
        seed_seq: list[int],
        _cfg: dict[str, Any],
    ) -> list[axis_screen.SeedRunOutcome]:
        return [
            axis_screen.SeedRunOutcome(
                seed=s,
                lambda_total=200.0 if spec is None else 200.0 + deltas_resolved[i],
                vsp_posted=i < 10,
            )
            for i, s in enumerate(seed_seq)
        ]

    rec_pass = axis_screen.run_supercritical_axis_screen(
        _eval_low_concordance_strict_ci, seeds=seeds, axes=(spec_down,),
    )
    ax_pass = rec_pass["axes"][0]
    assert ax_pass["resolution_on_expected_infections"] == pytest.approx(0.70)
    assert ax_pass["paired_ci95_high"] < 0.0
    assert ax_pass["paired_ci95_direction_gate_met"] is True
    assert ax_pass["delta_lambda_gate_met"] is True
    assert ax_pass["verdict"] == "LIVE_SUPERCRITICAL_RESOLVED"
    assert rec_pass["checks"]["live_axes_paired_ci95_direction_resolved"] is True
    assert rec_pass["checks"]["live_axes_delta_lambda_at_least_2"] is True
    assert rec_pass["valid"] is True

    # High variance: |mean_delta| = 25.0 >= 2.0, but paired 95% CI spans zero -> FAIL
    deltas_noisy = [-150.0] * 10 + [100.0] * 10

    def _eval_ci_spans_zero(
        spec: axis_screen.AxisRungSpec | None,
        seed_seq: list[int],
        _cfg: dict[str, Any],
    ) -> list[axis_screen.SeedRunOutcome]:
        return [
            axis_screen.SeedRunOutcome(
                seed=s,
                lambda_total=200.0 if spec is None else 200.0 + deltas_noisy[i],
                vsp_posted=i < 10,
            )
            for i, s in enumerate(seed_seq)
        ]

    rec_fail = axis_screen.run_supercritical_axis_screen(
        _eval_ci_spans_zero, seeds=seeds, axes=(spec_down,),
    )
    ax_fail = rec_fail["axes"][0]
    assert abs(ax_fail["mean_delta_lambda"]) == pytest.approx(25.0)
    assert ax_fail["delta_lambda_gate_met"] is True
    assert ax_fail["paired_ci95_low"] < 0.0 < ax_fail["paired_ci95_high"]
    assert ax_fail["paired_ci95_direction_gate_met"] is False
    assert ax_fail["verdict"] == "LIVE_CI95_UNRESOLVED"
    assert rec_fail["checks"]["live_axes_paired_ci95_direction_resolved"] is False
    assert rec_fail["valid"] is False


def test_paired_ci95_full_precision_endpoint_just_above_zero_agrees_with_screen_checks() -> None:
    """PRRT_kwDOSl6Rac7JGvyE: unrounded paired_ci95_low ~1e-7 passes both evaluator and screen_checks."""
    seeds = list(axis_screen.ADV041_CRN_SEEDS)
    spec_up = axis_screen.AxisRungSpec(
        axis_id="tiny_ci_positive_axis",
        parameter_path="norwalk_gi.dose_adjustment",
        baseline_value=6.57,
        perturbed_value=5.57,
        expected_sign=1,
        rung_order=1,
    )
    # Construct 20 symmetric paired deltas with mean = 10.0 and SE * t_crit = 10.0 - 1e-7,
    # so ci95_low = +1e-7 (strictly > 0, but round(1e-7, 6) == 0.0).
    t_crit = axis_screen._paired_ci95_t_crit(len(seeds))
    target_mean = 10.0
    target_low = 1e-7
    target_se = (target_mean - target_low) / t_crit
    # For half +h and half -h around mean with n=20: s = h * sqrt(20/19), SE = h / sqrt(19)
    half_spread = target_se * math.sqrt(len(seeds) - 1)
    deltas = [target_mean + half_spread] * 10 + [target_mean - half_spread] * 10

    def _eval_tiny_ci(
        spec: axis_screen.AxisRungSpec | None,
        seed_seq: list[int],
        _cfg: dict[str, Any],
    ) -> list[axis_screen.SeedRunOutcome]:
        return [
            axis_screen.SeedRunOutcome(
                seed=s,
                lambda_total=200.0 if spec is None else 200.0 + deltas[i],
                vsp_posted=i < 10,
            )
            for i, s in enumerate(seed_seq)
        ]

    receipt = axis_screen.run_supercritical_axis_screen(
        _eval_tiny_ci, seeds=seeds, axes=(spec_up,),
    )
    ax = receipt["axes"][0]
    assert 0.0 < ax["paired_ci95_low"] < 5e-7
    assert round(ax["paired_ci95_low"], 6) == 0.0
    assert ax["paired_ci95_direction_gate_met"] is True
    assert ax["verdict"] == "LIVE_SUPERCRITICAL_RESOLVED"
    assert receipt["checks"]["live_axes_paired_ci95_direction_resolved"] is True
    assert receipt["valid"] is True


def test_archived_v1_receipt_replay_and_contract_version_binding(tmp_path: Path) -> None:
    """PRRT_kwDOSl6Rac7JGvzP: archived v1 receipt/artifacts bind to v1; v2 reducer fails closed on v1 inputs."""
    # 1. Revalidate the committed frozen Wave-3 v1 receipt under screen_checks -> exact v1 contract
    frozen_path = (
        Path(__file__).resolve().parent.parent
        / "campaigns/noro/adv041_supercritical_axis_screen/receipts/scientific_array_reduction_receipt.json"
    )
    frozen = json.loads(frozen_path.read_text(encoding="utf-8"))
    assert frozen["schema"] == axis_screen.LEGACY_SCHEMA_VERSION_V1
    rechecked = axis_screen.screen_checks(frozen)
    assert "live_axes_monotone_resolution_at_least_0_80" in rechecked
    assert "live_axes_paired_ci95_direction_resolved" not in rechecked
    assert rechecked == frozen["checks"]
    assert all(rechecked.values()) is frozen["valid"]

    # 2. Build a valid v2 artifact directory and verify v2 passes while v1 fails closed
    v2_dir = tmp_path / "v2_artifacts"
    write_artifacts(v2_dir, valid_artifacts())
    v2_receipt = axis_reduce.reduce_axis_screen_artifacts(v2_dir)
    assert v2_receipt["schema"] == axis_screen.SCHEMA_VERSION
    assert v2_receipt["artifact_validation"]["artifact_schema"] == axis_screen.ARTIFACT_SCHEMA_VERSION
    assert v2_receipt["gates"]["scoring_contract"] == "v2"
    assert "live_axes_paired_ci95_direction_resolved" in v2_receipt["checks"]
    with pytest.raises(ValueError, match="artifact schema mismatch"):
        axis_reduce.reduce_axis_screen_artifacts(v2_dir, scoring_contract="v1")

    # 3. Relabel artifacts as historical v1 -> default v2 reducer MUST fail closed; explicit v1 replay succeeds
    v1_dir = tmp_path / "v1_artifacts"
    v1_dir.mkdir()
    for src in sorted(v2_dir.glob("adv041_seed_*.json")):
        payload = json.loads(src.read_text(encoding="utf-8"))
        payload["schema"] = axis_screen.LEGACY_ARTIFACT_SCHEMA_VERSION_V1
        (v1_dir / src.name).write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="artifact schema mismatch"):
        axis_reduce.reduce_axis_screen_artifacts(v1_dir)

    v1_receipt = axis_reduce.reduce_axis_screen_artifacts(v1_dir, scoring_contract="v1")
    assert v1_receipt["schema"] == axis_screen.LEGACY_SCHEMA_VERSION_V1
    assert v1_receipt["artifact_validation"]["artifact_schema"] == axis_screen.LEGACY_ARTIFACT_SCHEMA_VERSION_V1
    assert v1_receipt["gates"]["scoring_contract"] == "v1"
    assert "live_axes_monotone_resolution_at_least_0_80" in v1_receipt["checks"]
    assert "live_axes_paired_ci95_direction_resolved" not in v1_receipt["checks"]

    # 4. Unknown scoring_contract fails closed
    with pytest.raises(ValueError, match="Unsupported ADV-041 scoring_contract"):
        axis_reduce.reduce_axis_screen_artifacts(v2_dir, scoring_contract="v99")

    # 5. Edge-case guards in noro_supercritical_axis_screen helpers
    assert math.isnan(axis_screen._paired_ci95_t_crit(1))
    assert axis_screen._paired_ci95_direction_ok(1, math.nan, 5.0, 5.0) is False
    assert axis_screen._is_secondary_sanitary_path("transmission.sanitary_visit_mode") is False
    assert axis_screen._live_axis_delta_ok({"delta_lambda_gate_met": True, "mean_delta_lambda": "bad"}) is False
    assert axis_screen._live_axis_ci95_direction_ok({"expected_sign": True}) is False
    assert axis_screen._live_axis_ci95_direction_ok({"expected_sign": 1, "paired_ci95_low": "bad"}) is False
    assert axis_screen._live_axis_v1_monotone_ok({"resolution_on_expected_infections": "bad"}) is False

    bad_base_spec = axis_screen.AxisRungSpec(
        axis_id="san_mismatch",
        parameter_path="transmission.sanitary_visit_mode",
        baseline_value="dwell_weighted",
        perturbed_value="uniform",
        expected_sign=1,
        rung_order=1,
    )
    with pytest.raises(ValueError, match="baseline conflict"):
        axis_screen.validate_sanitary_mode_axes((bad_base_spec,), baseline_sanitary_visit_mode="none")

    dormant_to_dormant = axis_screen.AxisRungSpec(
        axis_id="san_dormant_both",
        parameter_path="transmission.sanitary_visit_mode",
        baseline_value="none",
        perturbed_value="none",
        expected_sign=1,
        rung_order=1,
    )
    with pytest.raises(ValueError, match="dormant"):
        axis_screen.validate_sanitary_mode_axes((dormant_to_dormant,), baseline_sanitary_visit_mode="none")

    with pytest.raises(ValueError, match="invalid baseline"):
        axis_screen.validate_sanitary_mode_axes((), baseline_sanitary_visit_mode="unknown_mode")

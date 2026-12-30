"""Regime 1 Norovirus campaign canary receipt contract tests."""

from __future__ import annotations

import copy
import importlib.util
import json
import shutil
import sys
import uuid
from importlib.machinery import SourceFileLoader
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
R1_DIR = REPO_ROOT / "campaigns" / "noro" / "regime1_exploratory_v1"
TEST_IMAGE_DIGEST = "sha256:dda165a03506c0d799aa84ef1184022c79ba17f8da66eefbc0cccff96daaf090"
TEST_ENGINE_SHA = "d48b5a224b5dc46a4136f7c6ddc521a7c31e1c26"
TEST_TREE_SHA256 = "9f3ffbc2ac63990703b51bd770c34cb081dcbacccc8a5fa2076293cb273329e9"

_CAMPAIGN_LOCAL_MODULES = ("design", "reduce", "cell", "validate", "entry")


def _load_r1_validator() -> Any:
    saved_path = list(sys.path)
    saved_mods = {key: sys.modules.get(key) for key in _CAMPAIGN_LOCAL_MODULES}
    try:
        sys.path.insert(0, str(R1_DIR))
        for key in _CAMPAIGN_LOCAL_MODULES:
            sys.modules.pop(key, None)
        spec = importlib.util.spec_from_file_location("_test_r1_validate_receipt", R1_DIR / "validate.py")
        assert spec is not None
        assert spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path[:] = saved_path
        for key, previous in saved_mods.items():
            if previous is not None:
                sys.modules[key] = previous
            else:
                sys.modules.pop(key, None)


VAL = _load_r1_validator()


def _load_launcher() -> Any:
    loader = SourceFileLoader("_test_campaign_launcher_r1", str(REPO_ROOT / "scripts" / "campaign"))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def workdir() -> Path:
    root = REPO_ROOT / "tests" / ".tmp_regime1_receipt" / uuid.uuid4().hex
    root.mkdir(parents=True)
    try:
        yield root
    finally:
        shutil.rmtree(root, ignore_errors=True)


def _witness(cell: dict[str, Any]) -> dict[str, Any]:
    arm = cell["arm"]
    expected = {
        "sanitary_visit_mode": arm["sanitary_visit_mode"],
        "emesis_detectable_min_episodes": int(arm["emesis_detectable_min_episodes"]),
        "dining_rotation_probability": float(arm["dining_rotation_probability"]),
        "prevalence_scale": float(cell["prevalence_scale"]),
        "flush_aerosol_fraction": float(arm["flush_aerosol_fraction"]),
        "flush_aerosol_exhaust_overboard": bool(arm["flush_aerosol_exhaust_overboard"]),
        "flush_cabin_wet_unit_exhaust": bool(arm["flush_cabin_wet_unit_exhaust"]),
        "sanitary_exit_hand_wash": bool(arm["sanitary_exit_hand_wash"]),
        "gi_specificity": float(arm.get("gi_specificity", 1.0)),
    }
    witness = dict(expected)
    witness.update({
        "dose_adjustment": 1.0,
        "vsp_lockdown_threshold": 0.03,
        "surveillance_strategy": "test",
        "expected": dict(expected),
    })
    return witness


def _row_for_cell(cell: dict[str, Any]) -> dict[str, Any]:
    hull = cell["hull"]
    arm = cell["arm"]
    seed = int(cell["seed"])
    row = {column: 0 for column in VAL.WAVE1C_CSV_COLUMNS}
    infections = 5 + seed % 89
    row.update({
        "run_id": VAL.run_id_for_cell(cell),
        "arm_id": arm["arm_id"],
        "arm_group": arm["group"],
        "cohort_type": cell["cohort_type"],
        "food_receipt_conditioned": bool(cell["food_receipt_conditioned"]),
        "hull_label": hull["hull_label"],
        "platform_id": hull["platform_id"],
        "provenance_badge": hull["provenance_badge"],
        "seed": seed,
        "num_epochs": int(hull["epochs"]),
        "sanitary_exit_hand_wash": bool(arm["sanitary_exit_hand_wash"]),
        "gi_specificity": float(arm.get("gi_specificity", 1.0)),
        "flush_aerosol_fraction": float(arm["flush_aerosol_fraction"]),
        "prevalence_scale": float(cell["prevalence_scale"]),
        "vsp_posted": False,
        "n_pax": int(hull["passengers"]),
        "n_crew": int(hull["crew"]),
        "ever_infected": infections,
        "ever_ill": infections,
        "route_count_fomite": infections,
        "a3_runtime": 0.0,
        "a5_posted": None,
        "day5_cabinmate_or_scored": False,
        "recon_ok": True,
        "wall_clock_s": 1.0,
    })
    return row


def _fixture_payload(index: int) -> dict[str, Any]:
    cell = VAL.cell_for_index(index)
    row = _row_for_cell(cell)
    lots_by_line: dict[str, int] = {}
    objects_provisioned = 0
    if cell["cohort_type"] == "food_only_receipt_conditioned":
        lots_by_line = {
            line: 1 for line in VAL.FOOD_RECEIPT_EXPECTED_ITEM_LINES[int(cell["seed"])]
        }
        objects_provisioned = sum(lots_by_line.values())
        row["food3_lots_minted"] = len(lots_by_line)
        row["food3_servings_served"] = 10 * len(lots_by_line)
    return {
        "schema": VAL.CELL_SCHEMA,
        "matrix_index": int(index),
        "engine_git_sha": TEST_ENGINE_SHA,
        "python_hash_seed": "0",
        "execution_provenance": {
            "instance_type_source": "imds",
            "campaign_image_digest": TEST_IMAGE_DIGEST,
            "engine_git_sha": TEST_ENGINE_SHA,
            "engine_tree_sha256": TEST_TREE_SHA256,
        },
        "cell": {
            "cohort_type": str(cell["cohort_type"]),
            "food_receipt_conditioned": bool(cell["food_receipt_conditioned"]),
            "seed": int(cell["seed"]),
            "arm_id": cell["arm"]["arm_id"],
            "arm_group": cell["arm"]["group"],
            "hull_label": cell["hull"]["hull_label"],
        },
        "config_witness": _witness(cell),
        "row": row,
        "reconciliation": {"reconciled": True},
        "diagnostics": {
            "vsp_731_audit": {
                "audit_epochs": int(cell["hull"]["epochs"]),
                "violations": 0,
            },
            "food3_telemetry": {
                "lots_minted_by_item_line": lots_by_line,
                "objects_provisioned_lot": objects_provisioned,
            },
        },
    }


def _fixture_cells(indexes: list[int] | tuple[int, ...]) -> dict[int, dict[str, Any]]:
    return {int(index): _fixture_payload(int(index)) for index in indexes}


def _write_cells(workdir: Path, cells: dict[int, dict[str, Any]]) -> Path:
    cells_dir = workdir / "cells"
    cells_dir.mkdir()
    for index, payload in cells.items():
        (cells_dir / f"r1noro_cell_{index:03d}.json").write_text(
            json.dumps(payload, indent=2) + "\n",
            encoding="utf-8",
        )
    return cells_dir


def _campaign_spec() -> dict[str, Any]:
    return json.loads((R1_DIR / "campaign.json").read_text(encoding="utf-8"))


def test_canary_progression_layout_matches_frozen_matrix() -> None:
    spec = _campaign_spec()
    all_indexes = [int(seed) for block in spec["blocks"].values() for seed in block["seeds"]]
    assert sorted(all_indexes) == list(range(580))
    assert len(VAL.MATRIX) == 580

    canonical = VAL.canonical_canary_indexes(spec)
    assert len(canonical) == 44
    assert len(set(canonical)) == 44

    hull_labels = {hull["hull_label"] for hull in VAL.HULLS}
    for block in spec["blocks"].values():
        first_five = [VAL.cell_for_index(int(index)) for index in block["seeds"][:5]]
        assert len({int(cell["seed"]) for cell in first_five}) == 1
        assert {cell["hull"]["hull_label"] for cell in first_five} == hull_labels

    baseline = spec["blocks"]["N1_hand_wash"]
    assert baseline["prereceipt_canary_sizes"] == [5, 24]
    first_24 = [VAL.cell_for_index(int(index)) for index in baseline["seeds"][:24]]
    reference = [
        cell for cell in first_24
        if cell["cohort_type"] == "nonfood_primary"
        and cell["arm"]["arm_id"] == "N1_hand_wash"
        and cell["hull"]["hull_label"] == "expedition_cruise_450"
    ]
    assert len(reference) == 20
    assert len({int(cell["seed"]) for cell in reference}) == 20


def test_launcher_submission_size_progression_and_full_matrix_count() -> None:
    spec = _campaign_spec()
    launcher = _load_launcher()
    total_cells = sum(len(block["seeds"]) for block in spec["blocks"].values())
    assert total_cells == 580

    baseline = spec["blocks"]["N1_hand_wash"]
    operational_args = SimpleNamespace(canary=True, size=5, register_only=False, index=0, block="N1_hand_wash")
    scientific_args = SimpleNamespace(canary=True, size=24, register_only=False, index=0, block="N1_hand_wash")
    production_args = SimpleNamespace(canary=False, size=None, register_only=False, index=0, block="N1_hand_wash")
    assert launcher._submission_size(operational_args, baseline) == 5
    assert launcher._submission_size(scientific_args, baseline) == 24
    assert launcher._submission_size(production_args, baseline) == 150

    gi_block = spec["blocks"]["N1_hw_gi_spec_098"]
    undeclared_args = SimpleNamespace(canary=True, size=24, register_only=False, index=0, block="N1_hw_gi_spec_098")
    with pytest.raises(SystemExit, match="prereceipt_canary_sizes"):
        launcher._submission_size(undeclared_args, gi_block)


def test_scientific_receipt_is_launcher_compatible(workdir: Path) -> None:
    spec = _campaign_spec()
    indexes = VAL.canonical_canary_indexes(spec)
    cells = _fixture_cells(indexes)
    cells_dir = _write_cells(workdir, cells)
    receipt_path = workdir / "scientific_receipt.json"

    rc = VAL.main([
        "--input-dir", str(cells_dir),
        "--expected-count", str(len(indexes)),
        "--output", str(receipt_path),
        "--campaign-queue", spec["queue"],
        "--campaign-s3-prefix", spec["s3_prefix"],
        "--campaign-image-digest", TEST_IMAGE_DIGEST,
        "--campaign-engine-git-sha", TEST_ENGINE_SHA,
        "--campaign-engine-tree-sha256", TEST_TREE_SHA256,
    ])
    assert rc == 0
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    assert receipt["valid"] is True
    assert receipt["errors"] == []
    assert receipt["cells_present"] == 44
    assert receipt["canary_cells_validated"] == 20
    assert receipt["canary_nondegenerate"] is True
    assert receipt["campaign_queue"] == spec["queue"]
    assert receipt["campaign_s3_prefix"] == spec["s3_prefix"]
    assert receipt["campaign_image_digest"] == TEST_IMAGE_DIGEST
    assert receipt["campaign_engine_git_sha"] == TEST_ENGINE_SHA
    assert receipt["campaign_engine_tree_sha256"] == TEST_TREE_SHA256
    assert receipt["canary_parameter_cell"] == {
        "cohort_type": "nonfood_primary",
        "arm_id": "N1_hand_wash",
        "hull_label": "expedition_cruise_450",
    }

    pinned_spec = dict(spec)
    pinned_spec["image_digest"] = TEST_IMAGE_DIGEST
    pinned_spec["engine_git_sha"] = TEST_ENGINE_SHA
    pinned_spec["engine_tree_sha256"] = TEST_TREE_SHA256
    launcher = _load_launcher()
    launcher._validate_canary_receipt(
        str(receipt_path),
        pinned_spec,
        pinned_spec["queue"],
        block_name="N1_hand_wash",
        block=pinned_spec["blocks"]["N1_hand_wash"],
    )
    production_args = SimpleNamespace(
        register_only=False,
        dry_run=False,
        canary=False,
        size=None,
        canary_receipt=str(receipt_path),
        block="N1_hand_wash",
    )
    launcher._enforce_canary_receipt(production_args, pinned_spec, pinned_spec["queue"])


def test_operational_receipt_feeds_multi_child_canary_gate(workdir: Path) -> None:
    spec = _campaign_spec()
    cells_dir = _write_cells(workdir, _fixture_cells((0,)))
    receipt_path = workdir / "operational_receipt.json"
    rc = VAL.main([
        "--input-dir", str(cells_dir),
        "--expected-count", "1",
        "--output", str(receipt_path),
        "--campaign-queue", spec["queue"],
        "--campaign-s3-prefix", spec["s3_prefix"],
        "--campaign-image-digest", TEST_IMAGE_DIGEST,
        "--campaign-engine-git-sha", TEST_ENGINE_SHA,
        "--campaign-engine-tree-sha256", TEST_TREE_SHA256,
        "--operational-receipt",
    ])
    assert rc == 0
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    assert receipt["valid"] is True
    assert receipt["cells_present"] == 1
    assert receipt["canary_cells_validated"] == 1

    pinned_spec = dict(spec)
    pinned_spec["image_digest"] = TEST_IMAGE_DIGEST
    pinned_spec["engine_git_sha"] = TEST_ENGINE_SHA
    pinned_spec["engine_tree_sha256"] = TEST_TREE_SHA256
    launcher = _load_launcher()
    launcher._validate_canary_receipt(
        str(receipt_path),
        pinned_spec,
        pinned_spec["queue"],
        min_canary_cells=1,
        require_nondegenerate=False,
    )

    common = {
        "register_only": False,
        "dry_run": False,
        "block": "N1_hand_wash",
    }
    single_child = SimpleNamespace(**common, canary=True, size=None, canary_receipt=None)
    launcher._enforce_canary_receipt(single_child, pinned_spec, pinned_spec["queue"])
    single_with_receipt = SimpleNamespace(**common, canary=True, size=None, canary_receipt=str(receipt_path))
    with pytest.raises(SystemExit, match="not single-child"):
        launcher._enforce_canary_receipt(single_with_receipt, pinned_spec, pinned_spec["queue"])
    multi_child = SimpleNamespace(**common, canary=True, size=5, canary_receipt=None)
    with pytest.raises(SystemExit, match="1-child operational canary"):
        launcher._enforce_canary_receipt(multi_child, pinned_spec, pinned_spec["queue"])
    multi_child.canary_receipt = str(receipt_path)
    launcher._enforce_canary_receipt(multi_child, pinned_spec, pinned_spec["queue"])


def test_temp_staged_artifacts_remain_readable(tmp_path: Path) -> None:
    payload = _fixture_payload(0)
    (tmp_path / "r1noro_cell_000.json").write_text(json.dumps(payload), encoding="utf-8")
    cells, errors = VAL.load_artifact_directory(tmp_path)
    assert errors == []
    assert cells[0]["matrix_index"] == 0


def test_receipt_output_must_remain_launcher_readable(tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as excinfo:
        VAL.main([
            "--input-dir", str(tmp_path),
            "--expected-count", "1",
            "--output", str(tmp_path / "receipt.json"),
            "--campaign-queue", "queue",
            "--campaign-s3-prefix", "prefix/",
            "--operational-receipt",
        ])
    assert excinfo.value.code == 2


def test_receipt_output_cannot_overwrite_cell_artifact(workdir: Path) -> None:
    cells_dir = workdir / "cells"
    cells_dir.mkdir()
    artifact_path = cells_dir / "r1noro_cell_000.json"
    payload = _fixture_payload(0)
    artifact_path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(SystemExit) as excinfo:
        VAL.main([
            "--input-dir", str(cells_dir),
            "--expected-count", "1",
            "--output", str(artifact_path),
            "--campaign-queue", "queue",
            "--campaign-s3-prefix", "prefix/",
            "--matrix-indexes", "0",
            "--operational-receipt",
        ])
    assert excinfo.value.code == 2
    assert json.loads(artifact_path.read_text(encoding="utf-8"))["schema"] == payload["schema"]


def test_declared_campaign_pins_are_required_in_receipt(workdir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    spec = _campaign_spec()
    spec["image_digest"] = TEST_IMAGE_DIGEST
    spec["engine_git_sha"] = TEST_ENGINE_SHA
    spec["engine_tree_sha256"] = TEST_TREE_SHA256
    monkeypatch.setattr(VAL, "load_campaign_spec", lambda: spec)
    cells_dir = _write_cells(workdir, {0: _fixture_payload(0)})
    common = [
        "--input-dir", str(cells_dir),
        "--expected-count", "1",
        "--campaign-queue", "queue",
        "--campaign-s3-prefix", "prefix/",
        "--matrix-indexes", "0",
        "--operational-receipt",
    ]

    missing_output = workdir / "missing-pins-receipt.json"
    missing_rc = VAL.main([*common, "--output", str(missing_output)])
    missing_receipt = json.loads(missing_output.read_text(encoding="utf-8"))
    assert missing_rc == 2
    assert missing_receipt["valid"] is False
    assert any("--campaign-image-digest is required" in error for error in missing_receipt["errors"])
    assert any("--campaign-engine-git-sha is required" in error for error in missing_receipt["errors"])

    pinned_output = workdir / "pinned-receipt.json"
    pinned_rc = VAL.main([
        *common,
        "--output", str(pinned_output),
        "--campaign-image-digest", TEST_IMAGE_DIGEST,
        "--campaign-engine-git-sha", TEST_ENGINE_SHA,
        "--campaign-engine-tree-sha256", TEST_TREE_SHA256,
    ])
    pinned_receipt = json.loads(pinned_output.read_text(encoding="utf-8"))
    assert pinned_rc == 0
    assert pinned_receipt["valid"] is True


def test_invalid_receipt_is_written_before_nonzero_exit(workdir: Path) -> None:
    spec = _campaign_spec()
    indexes = VAL.canonical_canary_indexes(spec)
    cells = _fixture_cells(indexes)
    del cells[95]
    cells_dir = _write_cells(workdir, cells)
    receipt_path = workdir / "invalid_receipt.json"
    rc = VAL.main([
        "--input-dir", str(cells_dir),
        "--expected-count", str(len(indexes)),
        "--output", str(receipt_path),
        "--campaign-queue", spec["queue"],
        "--campaign-s3-prefix", spec["s3_prefix"],
        "--campaign-image-digest", TEST_IMAGE_DIGEST,
        "--campaign-engine-git-sha", TEST_ENGINE_SHA,
    ])
    assert rc == 2
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    assert receipt["valid"] is False
    assert receipt["cells_present"] == 43
    assert receipt["missing_indexes"] == [95]
    assert receipt["errors"]


def test_missing_cell_breaks_exact_expected_count_accounting() -> None:
    spec = _campaign_spec()
    indexes = VAL.canonical_canary_indexes(spec)
    cells = _fixture_cells(indexes)
    del cells[95]
    result = VAL.validate_cells(
        cells,
        len(indexes),
        expected_indexes=indexes,
        expected_image_digest=TEST_IMAGE_DIGEST,
        expected_engine_git_sha=TEST_ENGINE_SHA,
    )
    assert result["valid"] is False
    assert result["cells_present"] == 43
    assert result["canary_cells_validated"] == 19
    assert any("missing canary indexes [95]" in error for error in result["errors"])
    assert any("launcher floor is 20" in error for error in result["errors"])


def test_duplicate_matrix_index_is_load_error_not_overwrite(workdir: Path) -> None:
    cells_dir = workdir / "cells"
    cells_dir.mkdir()
    payload = _fixture_payload(0)
    (cells_dir / "r1noro_cell_000.json").write_text(json.dumps(payload), encoding="utf-8")
    (cells_dir / "r1noro_cell_001.json").write_text(json.dumps(payload), encoding="utf-8")
    cells, load_errors = VAL.load_artifact_directory(cells_dir)
    result = VAL.validate_cells(
        cells,
        2,
        expected_indexes=(0, 1),
        load_errors=load_errors,
        operational_receipt=True,
    )
    assert result["valid"] is False
    assert any("duplicate matrix_index 0" in error for error in result["errors"])
    assert result["missing_indexes"] == [1]


def test_duplicated_scientific_payload_is_nondegeneracy_failure() -> None:
    cells = _fixture_cells((0, 5))
    donor = copy.deepcopy(cells[0])
    for key, value in donor["row"].items():
        if key not in VAL._IDENTITY_ROW_KEYS:
            cells[5]["row"][key] = copy.deepcopy(value)
    cells[5]["config_witness"] = copy.deepcopy(donor["config_witness"])
    result = VAL.validate_cells(
        cells,
        2,
        expected_indexes=(0, 5),
        expected_image_digest=TEST_IMAGE_DIGEST,
        expected_engine_git_sha=TEST_ENGINE_SHA,
        operational_receipt=True,
    )
    assert result["valid"] is False
    assert result["canary_nondegenerate"] is False
    assert any("scientific payload hashes are duplicated" in error for error in result["errors"])


def test_a3_runtime_is_an_unbounded_nonnegative_reporting_ratio() -> None:
    payload = _fixture_payload(0)
    payload["row"]["a3_runtime"] = 1.25
    assert VAL.validate_cell_payload(0, payload) == []
    payload["row"]["a3_runtime"] = -0.1
    errors = VAL.validate_cell_payload(0, payload)
    assert any("a3_runtime is not finite and non-negative" in error for error in errors)


def test_infinite_a5_is_hashable_and_not_a_validator_crash() -> None:
    cells = _fixture_cells((0, 5))
    cells[0]["row"]["a5_posted"] = float("inf")
    result = VAL.validate_cells(
        cells,
        2,
        expected_indexes=(0, 5),
        expected_image_digest=TEST_IMAGE_DIGEST,
        expected_engine_git_sha=TEST_ENGINE_SHA,
        operational_receipt=True,
    )
    assert result["errors"] == []
    assert result["valid"] is True


def test_malformed_row_object_fails_closed_without_crashing() -> None:
    payload = _fixture_payload(0)
    payload["row"] = []
    errors = VAL.validate_cell_payload(
        0,
        payload,
        expected_image_digest=TEST_IMAGE_DIGEST,
        expected_engine_git_sha=TEST_ENGINE_SHA,
    )
    assert any("row is not an object" in error for error in errors)
    assert errors


def test_coordinate_and_run_id_mismatches_fail_closed() -> None:
    payload = _fixture_payload(0)
    payload["row"]["seed"] += 1
    payload["row"]["run_id"] = "wrong_run"
    errors = VAL.validate_cell_payload(
        0,
        payload,
        expected_image_digest=TEST_IMAGE_DIGEST,
        expected_engine_git_sha=TEST_ENGINE_SHA,
    )
    assert any("row coordinate mismatch" in error for error in errors)
    assert any("run_id" in error for error in errors)


def test_execution_pin_mismatch_fails_closed() -> None:
    payload = _fixture_payload(0)
    payload["execution_provenance"]["campaign_image_digest"] = "sha256:" + "d" * 64
    errors = VAL.validate_cell_payload(
        0,
        payload,
        expected_image_digest=TEST_IMAGE_DIGEST,
        expected_engine_git_sha=TEST_ENGINE_SHA,
    )
    assert any("campaign_image_digest" in error for error in errors)


def test_age_and_vsp_audit_invariants_fail_closed() -> None:
    payload = _fixture_payload(0)
    payload["row"]["age_ineligible_reported_count"] = 1
    payload["diagnostics"]["vsp_731_audit"]["violations"] = 1
    errors = VAL.validate_cell_payload(
        0,
        payload,
        expected_image_digest=TEST_IMAGE_DIGEST,
        expected_engine_git_sha=TEST_ENGINE_SHA,
    )
    assert any("age_ineligible_reported_count" in error for error in errors)
    assert any("vsp_731_audit" in error for error in errors)


def test_receipt_conditioned_food_lot_invariant_fail_closed() -> None:
    payload = _fixture_payload(500)
    payload["row"]["food3_lots_minted"] = 0
    payload["diagnostics"]["food3_telemetry"]["objects_provisioned_lot"] = 0
    errors = VAL.validate_cell_payload(
        500,
        payload,
        expected_image_digest=TEST_IMAGE_DIGEST,
        expected_engine_git_sha=TEST_ENGINE_SHA,
    )
    assert any("minted no food lot" in error for error in errors)
    assert any("provisioned no food objects" in error for error in errors)

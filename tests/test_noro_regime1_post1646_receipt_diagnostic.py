"""Tests for the declared post-#1646 Norovirus receipt diagnostic campaign."""

from __future__ import annotations

import copy
import importlib.util
import json
import sys
import zipfile
from collections import Counter
from importlib.machinery import SourceFileLoader
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
CAMPAIGN_DIR = REPO_ROOT / "campaigns" / "noro" / "regime1_post1646_receipt_diagnostic_v1"


def _load_campaign_file(filename: str, module_name: str) -> Any:
    spec = importlib.util.spec_from_file_location(module_name, CAMPAIGN_DIR / filename)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


def _load_design() -> Any:
    return _load_campaign_file("design.py", "_test_post1646_design")


def test_post1646_seed_bank_matrix_and_canary_layout() -> None:
    design = _load_design()
    assert len(design.MATRIX) == 185
    assert design.POSITIVE_CELL_COUNT == 160
    assert design.NULL_CELL_COUNT == 25
    assert sum(len(seeds) for seeds in design.RECEIPT_POSITIVE_SEEDS_BY_STRATUM.values()) == 32
    assert {k: len(v) for k, v in design.RECEIPT_POSITIVE_SEEDS_BY_STRATUM.items()} == {
        "shellfish": 11,
        "salad_leaf": 11,
        "fresh_produce": 10,
    }
    assert len(design.NULL_RECEIPT_SEEDS) == 5

    positive_seeds = set(design.POSITIVE_RECEIPT_SEEDS)
    null_seeds = set(design.NULL_RECEIPT_SEEDS)
    assert positive_seeds.isdisjoint(null_seeds)
    assert min(positive_seeds) > 27509
    assert min(null_seeds) > 27509
    assert len(positive_seeds) == 32
    assert len(null_seeds) == 5

    positive_cells = design.MATRIX[: design.POSITIVE_CELL_COUNT]
    null_cells = design.MATRIX[design.POSITIVE_CELL_COUNT :]
    assert {cell["cohort_type"] for cell in positive_cells} == {"food_only_receipt_conditioned"}
    assert {cell["cohort_type"] for cell in null_cells} == {"food_only_receipt_null"}
    for cell in design.MATRIX:
        assert cell["explicit_seeds"] == []
        assert cell["food_receipt_conditioned"] is True
        assert cell["prevalence_scale"] == pytest.approx(0.1)
    assert {cell["hull"]["hull_label"] for cell in positive_cells} == {
        hull["hull_label"] for hull in design.HULLS
    }
    assert {cell["receipt_stratum"] for cell in positive_cells} == {
        "shellfish",
        "salad_leaf",
        "fresh_produce",
    }

    ordered = design.canary_ordered_positive_indexes()
    assert ordered[:24] == [0, 1, 2, 3, 4, *range(5, 100, 5)]
    first_hull_seed_positions = {index // len(design.HULLS) for index in ordered[:24] if index % len(design.HULLS) == 0}
    assert len(first_hull_seed_positions) == 20
    canary_strata = Counter(
        design.POSITIVE_SEED_TO_STRATUM[design.POSITIVE_RECEIPT_SEEDS[position]]
        for position in first_hull_seed_positions
    )
    assert canary_strata == {"shellfish": 7, "salad_leaf": 7, "fresh_produce": 6}
    assert design.canary_ordered_null_indexes() == list(range(160, 185))

    for window in design.SEED_BANK["windows"]:
        assert len(window["selected_seeds"]) == window["quota"]
        assert window["selected_count"] == window["quota"]
    pooled = design.SEED_BANK["pooled"]
    assert pooled["candidates_evaluated"] == 160000
    assert sum(pooled["analytic_stratum_probabilities"].values()) == pytest.approx(1.0)


def test_post1646_campaign_spec_is_pinned_and_structurally_compatible() -> None:
    loader = SourceFileLoader("_test_campaign_cli_post1646", str(REPO_ROOT / "scripts" / "campaign"))
    cli_spec = importlib.util.spec_from_loader(loader.name, loader)
    assert cli_spec is not None
    cli_mod = importlib.util.module_from_spec(cli_spec)
    sys.modules[loader.name] = cli_mod
    loader.exec_module(cli_mod)

    directory, spec = cli_mod._load_spec("noro/regime1_post1646_receipt_diagnostic_v1")
    assert directory == CAMPAIGN_DIR
    assert spec["lifecycle_status"] == "executed_matrix_complete_gate_failed"
    assert spec["image_digest"] is not None
    assert spec["engine_git_sha"] is not None
    assert spec["engine_tree_sha256"] is not None
    design = _load_design()
    assert spec["governance"]["receipt_seed_bank"]["manifest_sha256"] == design.SEED_BANK_SHA256
    assert spec["blocks"]["food_receipt_positive"]["seeds"] == design.canary_ordered_positive_indexes()
    assert spec["blocks"]["food_receipt_null"]["seeds"] == design.canary_ordered_null_indexes()
    assert len(spec["blocks"]["food_receipt_positive"]["seeds"]) == 160
    assert len(spec["blocks"]["food_receipt_null"]["seeds"]) == 25
    assert spec["canary"]["aggregate_expected_cells"] == 29
    assert spec["execution_lock"]["authorized_canary_arrays"] == {
        "food_receipt_positive": [5, 24],
        "food_receipt_null": [5],
    }
    assert spec["execution_lock"]["authorized_single_child_canaries"] == {
        "food_receipt_positive": [0],
        "food_receipt_null": [0],
    }

    from simulation_utils.launch_gate.models import bind_epoch_override_argv

    worker_text = (CAMPAIGN_DIR / "cell.py").read_text(encoding="utf-8")
    zero_bound = bind_epoch_override_argv(
        ["--matrix-index", "0", "--out", "out"],
        worker_text,
        0,
    )
    assert zero_bound is not None
    assert zero_bound[-2:] == ["--epochs-override", "0"]

    with pytest.raises(SystemExit, match="executed_matrix_complete_gate_failed"):
        cli_mod._render_jobdef(spec, "123456789012", "us-east-1")

    unpinned = copy.deepcopy(spec)
    unpinned["lifecycle_status"] = "active"
    unpinned["image_digest"] = None
    unpinned["engine_git_sha"] = None
    unpinned["engine_tree_sha256"] = None
    with pytest.raises(SystemExit, match="image_digest is required"):
        cli_mod._render_jobdef(unpinned, "123456789012", "us-east-1")

    from simulation_utils.launch_gate.tier1_manifest import (
        validate_cruise_hull_strata,
        validate_manifest_pins,
        validate_no_inline_bootstrap,
    )

    assert validate_manifest_pins(spec) == []
    pin_errors = validate_manifest_pins(unpinned)
    assert any("image_digest" in error for error in pin_errors)
    assert any("engine_git_sha" in error for error in pin_errors)
    assert validate_no_inline_bootstrap(spec, spec["blocks"]["food_receipt_positive"]) == []
    assert validate_cruise_hull_strata(spec, campaign_dir=directory) == []

    from simulation_utils.launch_gate.tier1_manifest import run_tier1_manifest_gate
    from simulation_utils.launch_gate.tier15_anticheat import run_tier15_anticheat_gate

    for block_name in ("food_receipt_positive", "food_receipt_null"):
        tier1 = run_tier1_manifest_gate(
            spec,
            block_name,
            campaign_dir=directory,
        )
        assert tier1.passed is True
        assert all(check.passed for check in tier1.checks)
        tier15 = run_tier15_anticheat_gate(
            spec,
            block_name,
            campaign_dir=directory,
        )
        assert tier15.passed is True
        assert all(check.passed for check in tier15.checks)


def _minimal_validation_payload(index: int, design: Any) -> dict[str, Any]:
    matrix_cell = design.cell_for_index(index)
    return {
        "matrix_index": index,
        "cell": {
            "seed": matrix_cell["seed"],
            "cohort_type": matrix_cell["cohort_type"],
            "arm_id": matrix_cell["arm"]["arm_id"],
            "hull_label": matrix_cell["hull"]["hull_label"],
        },
        "row": {
            "seed": matrix_cell["seed"],
            "cohort_type": matrix_cell["cohort_type"],
            "hull_label": matrix_cell["hull"]["hull_label"],
            "ever_infected": 0,
            "ever_ill": 0,
            "reported_total": 0,
        },
        "config_witness": {"expected": {}},
        "diagnostics": {
            "common_source_receipt_planner_witness": {
                design.PATHOGEN_ID: {
                    "negative_receipt_rows_sha256": f"{int(matrix_cell['seed']):064x}",
                },
            },
        },
        "raw_artifact_unique_tag": index,
    }


def test_null_control_nondegeneracy_exemption_is_scoped_to_nulls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    validate = _load_campaign_file("validate.py", "_test_post1646_validate_null_accounting")
    design = _load_design()
    assert validate._base.validate_cells is validate._base_validate_cells
    assert validate._base.validate_cell_payload is validate._base_validate_cell_payload

    def no_cell_errors(*args: Any, **kwargs: Any) -> list[str]:
        return []

    null_indexes = tuple(range(160, 185))
    null_cells = {
        index: _minimal_validation_payload(index, design)
        for index in null_indexes
    }
    monkeypatch.setattr(validate, "validate_cell_payload", no_cell_errors)
    null_result = validate.validate_cells(
        null_cells,
        len(null_indexes),
        expected_indexes=null_indexes,
    )
    assert null_result["valid"] is True
    assert null_result["canary_nondegenerate"] is True
    assert null_result["scientific_nondegeneracy_exemption"]["indexes"] == list(null_indexes)
    assert null_result["scientific_nondegeneracy_exemption"]["active_stratum_scientific_uniqueness_relaxed"] is False

    duplicated_digest_cells = copy.deepcopy(null_cells)
    duplicated_digest_cells[165]["diagnostics"]["common_source_receipt_planner_witness"][design.PATHOGEN_ID][
        "negative_receipt_rows_sha256"
    ] = duplicated_digest_cells[160]["diagnostics"]["common_source_receipt_planner_witness"][design.PATHOGEN_ID][
        "negative_receipt_rows_sha256"
    ]
    duplicated_digest_result = validate.validate_cells(
        duplicated_digest_cells,
        len(null_indexes),
        expected_indexes=null_indexes,
    )
    assert duplicated_digest_result["valid"] is False
    assert any(
        error.startswith("null-control receipt-planner negative-draw digests are duplicated")
        for error in duplicated_digest_result["errors"]
    )

    active_indexes = (0, 1)
    active_cells = {
        index: _minimal_validation_payload(index, design)
        for index in active_indexes
    }
    monkeypatch.setattr(validate._base, "validate_cell_payload", no_cell_errors)
    active_result = validate.validate_cells(
        active_cells,
        len(active_indexes),
        expected_indexes=active_indexes,
        operational_receipt=True,
    )
    assert active_result["valid"] is False
    assert "scientific payload hashes are duplicated across cells" in active_result["errors"]
    assert "scientific_nondegeneracy_exemption" not in active_result


def test_post1646_cell_validator_and_reducer_smoke(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cell = _load_campaign_file("cell.py", "_test_post1646_cell_smoke")
    validate = _load_campaign_file("validate.py", "_test_post1646_validate_smoke")
    reduce_mod = _load_campaign_file("reduce.py", "_test_post1646_reduce_smoke")

    cell_out = tmp_path / "cells"
    cell_out.mkdir()
    positive_json, positive_zip = cell.run_cell(0, cell_out, epochs_override=2)
    null_json, null_zip = cell.run_cell(160, cell_out, epochs_override=2)

    positive = json.loads(positive_json.read_text(encoding="utf-8"))
    null = json.loads(null_json.read_text(encoding="utf-8"))
    positive_witness = positive["diagnostics"]["common_source_receipt_planner_witness"]["norwalk_gi"]
    null_witness = null["diagnostics"]["common_source_receipt_planner_witness"]["norwalk_gi"]
    assert positive_witness["n_positive_receipts"] >= 1
    assert positive_witness["first_canonical_positive_item_line"] == "shellfish"
    assert positive_witness["n_lots_realized"] >= 1
    assert null_witness["n_positive_receipts"] == 0
    assert null_witness["n_negative_receipts"] == null_witness["n_receipts"]
    assert null_witness["n_lots_realized"] == 0
    assert null["row"]["ever_infected"] == 0

    with monkeypatch.context() as scoped_monkeypatch:
        expected_lines = dict(validate._design.FOOD_RECEIPT_EXPECTED_ITEM_LINES)
        seed = int(validate._base.cell_for_index(0)["seed"])
        expected_lines[seed] = ("shellfish", "salad_leaf")
        scoped_monkeypatch.setattr(
            validate._design,
            "FOOD_RECEIPT_EXPECTED_ITEM_LINES",
            expected_lines,
        )
        multi_line_witness = dict(positive_witness)
        multi_line_witness["positive_item_lines"] = ["shellfish", "salad_leaf"]
        canonical_errors = validate._validate_positive_witness(
            0,
            validate._base.cell_for_index(0),
            multi_line_witness,
        )
        assert not any("witness positive lines" in error for error in canonical_errors)
        multi_line_witness["positive_item_lines"] = ["salad_leaf", "shellfish"]
        wrong_order_errors = validate._validate_positive_witness(
            0,
            validate._base.cell_for_index(0),
            multi_line_witness,
        )
        assert any("witness positive lines" in error for error in wrong_order_errors)

    for zip_path in (positive_zip, null_zip):
        with zipfile.ZipFile(zip_path) as zf:
            assert "receipt_planner_witness.json" in zf.namelist()

    validation = validate.validate_directory(cell_out, allow_short_epochs=True)
    assert validation["valid"] is True
    assert validation["errors"] == []

    bad_positive = copy.deepcopy(positive)
    del bad_positive["diagnostics"]["common_source_receipt_planner_witness"]
    active_only_result = validate.validate_cells(
        {0: bad_positive},
        1,
        expected_indexes=(0,),
        allow_short_epochs=True,
        operational_receipt=True,
    )
    assert active_only_result["valid"] is False
    assert any(
        "missing diagnostics.common_source_receipt_planner_witness" in error
        for error in active_only_result["errors"]
    )
    mixed_result = validate.validate_cells(
        {0: bad_positive, 160: null},
        2,
        expected_indexes=(0, 160),
        allow_short_epochs=True,
        operational_receipt=True,
    )
    assert mixed_result["valid"] is False
    assert any(
        "missing diagnostics.common_source_receipt_planner_witness" in error
        for error in mixed_result["errors"]
    )
    assert validate._base.validate_cell_payload is validate._base_validate_cell_payload

    reduce_out = tmp_path / "reduced"
    reduce_out.mkdir()
    report = reduce_mod.reduce_directory(
        cell_out,
        reduce_out,
        allow_partial=True,
        allow_short_epochs=True,
        n_bootstrap=20,
    )
    weighting = report["evaluation"]["receipt_importance_weighting"]
    expedition = weighting["metrics"]["ever_infected_share"]["expedition_cruise_450"]
    posting = report["evaluation"]["food_posting_by_conditioning"]
    assert posting["receipt_conditioned_0xF00D"]["rows"] == 1
    assert posting["witnessed_null_controls_excluded"]["rows"] == 1
    arm_note = report["evaluation"]["arms"]["N1_hand_wash"]["diagnostic_cohort_applicability"]
    assert "no nonfood_primary cells" in arm_note
    assert report["schema"] == "crusher/noro-regime1-post1646-receipt-diagnostic-v1-reduction/v1"
    assert expedition["status"] == "incomplete_conditional_replicates"
    assert expedition["replicate_counts"]["shellfish"] == 1
    assert expedition["replicate_counts"]["null"] == 1
    assert (reduce_out / "regime1_noro_exploratory_evaluation.json").is_file()


def test_post1646_importance_weighting_report_combines_complete_synthetic_rows() -> None:
    reduce_mod = _load_campaign_file("reduce.py", "_test_post1646_reduce_units")
    design = _load_design()
    rows: list[dict[str, Any]] = []
    for hull in design.HULLS:
        complement = int(hull["passengers"]) + int(hull["crew"])
        for stratum, seeds in design.RECEIPT_POSITIVE_SEEDS_BY_STRATUM.items():
            for seed in seeds[:2]:
                rows.append({
                    "seed": seed,
                    "cohort_type": "food_only_receipt_conditioned",
                    "hull_label": hull["hull_label"],
                    "n_pax": hull["passengers"],
                    "n_crew": hull["crew"],
                    "ever_infected": 1 if stratum == "shellfish" else 0,
                    "ever_ill": 0,
                })
        for seed in design.NULL_RECEIPT_SEEDS[:2]:
            rows.append({
                "seed": seed,
                "cohort_type": "food_only_receipt_null",
                "hull_label": hull["hull_label"],
                "n_pax": hull["passengers"],
                "n_crew": hull["crew"],
                "ever_infected": 0,
                "ever_ill": 0,
            })
        assert complement > 0

    report = reduce_mod.build_importance_weighting_report(rows)
    analytic = design.SEED_BANK["pooled"]["analytic_stratum_probabilities"]
    for hull in design.HULLS:
        combined = report["metrics"]["ever_infected_share"][hull["hull_label"]]
        assert combined["status"] == "complete"
        complement = int(hull["passengers"]) + int(hull["crew"])
        expected = analytic["shellfish"] / complement
        fixed = combined["fixed_analytic_probability_combination"]
        assert fixed["unconditional_mean"] == pytest.approx(expected)
        assert fixed["variance"] == pytest.approx(0.0)
        scan = combined["scan_multinomial_probability_sensitivity"]
        assert scan["probability_covariance_used"] is True
        assert scan["variance"] > 0.0

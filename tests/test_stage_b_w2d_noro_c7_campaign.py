"""Stage B Wave 2D regression tests for powered C7 Norovirus confirmatory campaign (ADV-054/072/088/102/103)."""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest
import yaml

from simulation_utils.launch_gate import (
    CANONICAL_FIVE_CRUISE_HULLS,
    exact_binomial_power,
    run_tier1_manifest_gate,
    run_tier2_preflight_gate,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
C7_DIR = REPO_ROOT / "campaigns/noro/c7_confirmatory"
C5_SUMMARY_SHA256 = "35fd164dd496f092fd9849f900c5efbc8feefcd4f472ef47b236cb5ff85d652f"


def _load_c7_module(name: str):
    saved_path = list(sys.path)
    saved_design = sys.modules.get("design")
    try:
        sys.path.insert(0, str(C7_DIR))
        sys.modules.pop("design", None)
        spec = importlib.util.spec_from_file_location(f"_c7_{name}", C7_DIR / f"{name}.py")
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path[:] = saved_path
        if saved_design is not None:
            sys.modules["design"] = saved_design
        else:
            sys.modules.pop("design", None)


def test_w2d_c7_matrix_power_and_five_hull_strata() -> None:
    design = _load_c7_module("design")
    assert len(design.MATRIX) == 315
    assert len(design.ARMS) == 1

    for cohort, expected_n in (
        ("nonfood_primary", 225),
        ("food_only_parity", 40),
        ("pathogen_free_null", 50),
    ):
        rows = [c for c in design.MATRIX if c["cohort_type"] == cohort]
        assert len(rows) == expected_n
        hulls = {c["hull"]["hull_label"] for c in rows}
        assert hulls == set(CANONICAL_FIVE_CRUISE_HULLS)

    power_45 = exact_binomial_power(45, 0.25, 0.45, 0.05, holm_family_size=1)
    power_50 = exact_binomial_power(45, 0.25, 0.50, 0.05, holm_family_size=1)
    assert power_45 >= 0.80
    assert power_50 >= 0.95


def test_w2d_c7_passes_tier1_and_tier2_launch_gates() -> None:
    spec = json.loads((C7_DIR / "campaign.json").read_text(encoding="utf-8"))
    pinned = copy.deepcopy(spec)
    pinned["image_digest"] = "sha256:" + "b" * 64
    pinned["engine_git_sha"] = "2" * 40

    t1 = run_tier1_manifest_gate(pinned, "matrix", campaign_dir=C7_DIR, repo_root=REPO_ROOT)
    assert t1.passed, [c for c in t1.checks if not c.passed]

    t2 = run_tier2_preflight_gate(pinned, "matrix", campaign_dir=C7_DIR, repo_root=REPO_ROOT)
    assert t2.passed, [c for c in t2.checks if not c.passed]


def test_w2d_c7_cell_smoke_and_validate_end_to_end() -> None:
    cell_mod = _load_c7_module("cell")
    val_mod = _load_c7_module("validate")

    out_dir = REPO_ROOT / ".pytest_c7_smoke_tmp"
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        json_path, zip_path = cell_mod.run_cell(0, out_dir, epochs_override=2)
        assert json_path.exists() and zip_path.exists()
        payload = json.loads(json_path.read_text(encoding="utf-8"))
        assert payload["row"]["day5_cabinmate_or_scored"] is False
        assert payload["row"]["flush_aerosol_exhaust_overboard"] is True
        assert payload["row"]["sanitary_exit_hand_wash"] is True
        assert payload["row"]["flush_aerosol_fraction"] == pytest.approx(2e-6)
        assert payload["execution_provenance"]["instance_type_source"] is not None

        errors, _warnings, nondegenerate = val_mod.validate_cells({0: payload}, expected_count=1)
        assert errors == []
        assert nondegenerate is True
    finally:
        shutil.rmtree(out_dir, ignore_errors=True)


def test_w2d_firewall_c5_csv_sha256_and_config_yaml_preserved() -> None:
    c5_csv = REPO_ROOT / "docs/norovirus/c5_confirmatory_n20_run_summary.csv"
    actual = hashlib.sha256(c5_csv.read_bytes()).hexdigest()
    assert actual == C5_SUMMARY_SHA256

    cfg = yaml.safe_load((REPO_ROOT / "crusher_labs/config.yaml").read_text(encoding="utf-8"))
    assert cfg["transmission"]["sanitary_visit_mode"] == "none"


def test_w2d_c7_canary_20_order_and_receipt_cli_schema(tmp_path: Path) -> None:
    design = _load_c7_module("design")
    val_mod = _load_c7_module("validate")
    assert design.CANARY_SIZE == 20
    assert design.PRERECEIPT_CANARY_SIZES == (20,)
    first20 = design.MATRIX[:20]
    assert len([c for c in first20 if c["cohort_type"] == "nonfood_primary"]) == 10
    assert len([c for c in first20 if c["cohort_type"] == "food_only_parity"]) == 5
    assert len([c for c in first20 if c["cohort_type"] == "pathogen_free_null"]) == 5
    for cohort in ("nonfood_primary", "food_only_parity", "pathogen_free_null"):
        assert {c["hull"]["hull_label"] for c in first20 if c["cohort_type"] == cohort} == set(
            CANONICAL_FIVE_CRUISE_HULLS
        )

    spec = json.loads((C7_DIR / "campaign.json").read_text(encoding="utf-8"))
    assert spec["canary"]["seeds"] == 20
    assert spec["blocks"]["matrix"]["prereceipt_canary_sizes"] == [20]

    # Verify validate.py main() writes execution-pinned receipt fields accepted by scripts/campaign
    receipt_path = tmp_path / "validated.json"
    rc = val_mod.main([
        "--input-dir", str(tmp_path),
        "--expected-count", "20",
        "--output", str(receipt_path),
        "--campaign-queue", "picard-campaign-queue",
        "--campaign-s3-prefix", "campaign/noro_c7_confirmatory/",
        "--campaign-image-digest", "sha256:" + "a" * 64,
        "--campaign-engine-git-sha", "1" * 40,
    ])
    assert rc == 2  # empty dir fails closed, still writes structured receipt schema
    out = json.loads(receipt_path.read_text(encoding="utf-8"))
    for key in (
        "valid", "cells_present", "canary_cells_validated", "canary_nondegenerate",
        "campaign_queue", "campaign_s3_prefix", "campaign_image_digest", "campaign_engine_git_sha",
    ):
        assert key in out

"""Fail-closed GM-BLIND-VAL-01 validator contracts."""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DESIGN_PATH = REPO / "picard_framework/runs/covid_gm_blind_val_01_design.json"
CAMPAIGN_PATH = REPO / "campaigns/covid/gm_blind_val_01/campaign.json"


def _load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


VALIDATOR = _load_module(
    REPO / "campaigns/covid/gm_blind_val_01/validate.py", "gm_blind_validator",
)
FIXTURES = _load_module(
    REPO / "tests/test_covid_gm_blind_val01_readout.py", "gm_blind_validator_fixtures",
)


def test_prereceipt_canary_sizes_are_explicit() -> None:
    campaign = json.loads(CAMPAIGN_PATH.read_text())
    assert campaign["blocks"]["gm_primary"]["prereceipt_canary_sizes"] == [20]
    assert "prereceipt_canary_sizes" not in campaign["blocks"]["gm_imports3_diagnostic"]


def _locked_files(tmp_path: Path, *, locked: float | None = 1e7) -> tuple[Path, Path]:
    tmp_path.mkdir(parents=True, exist_ok=True)
    design = json.loads(DESIGN_PATH.read_text())
    design["theta_lock"]["theta"] = locked
    design["theta_lock"]["status"] = "locked" if locked is not None else "pre_registration_unlocked"
    if locked is not None:
        design["theta_lock"]["locked_at_utc"] = "2026-12-18T23:00:00+00:00"
        design["theta_lock"]["locked_from_training_readout"] = "training.json"
        design["theta_lock"]["training_readout_sha256"] = "e" * 64
        design["theta_lock"]["simulation_input_sha256"] = VALIDATOR._sha256(DESIGN_PATH)
    campaign = json.loads(CAMPAIGN_PATH.read_text())
    campaign["image_digest"] = "sha256:" + "b" * 64
    campaign["engine_git_sha"] = "c" * 40
    for block in campaign["blocks"].values():
        block["args"]["theta"] = locked
    design_path = tmp_path / "design.json"
    campaign_path = tmp_path / "campaign.json"
    design_path.write_text(json.dumps(design))
    campaign_path.write_text(json.dumps(campaign))
    return design_path, campaign_path


def _expected_block_args_sha(theta: float, imports: int) -> str:
    design = "covid_gm_blind_val_01_design.json"
    if imports == 3:
        design = "covid_gm_blind_val_01_imports3_design.json"
    return VALIDATOR._canonical_args_sha256({
        "theta": theta,
        "arm_id": "hygiene_cycle",
        "design": f"picard_framework/runs/{design}",
    })


def _write_primary(
    root: Path, seeds: list[int], design_path: Path, *, vary: bool = True,
) -> Path:
    cells = root / "cells"
    cells.mkdir()
    design_sha = (json.loads(design_path.read_text())["theta_lock"])[
        "simulation_input_sha256"
    ]
    for position, seed in enumerate(seeds):
        positives = 10 + (position if vary else 0)
        payload = FIXTURES.gm_payload(seed, positives, 12, theta=1e7)
        payload["cell"]["index"] = position
        payload["cell"]["key"] = f"screen_greg_mortimer_seed{seed}.json"
        payload["platform_fidelity"] = {
            "input_hashes": {
                "design_sha256": design_sha,
                "run_spec_canonical_sha256": hashlib.sha256(
                    json.dumps({"seed": seed}).encode("utf-8"),
                ).hexdigest(),
            },
        }
        payload["execution_provenance"]["entrypoint"]["block_args_sha256"] = (
            _expected_block_args_sha(1e7, 1)
        )
        (cells / f"cell_{seed}.json").write_text(json.dumps(payload))
    return cells


def test_validator_accepts_complete_clean_primary_row(tmp_path):
    design, campaign = _locked_files(tmp_path)
    cells = _write_primary(tmp_path, FIXTURES.READOUT.EXPECTED_GM_SEEDS, design)
    report = VALIDATOR.validate(cells, design, campaign)
    assert report["valid"] is True
    assert report["errors"] == []
    assert report["cells_present"] == 50
    assert report["canary_cells_validated"] == 50
    assert report["canary_nondegenerate"] is True
    assert report["campaign_image_digest"] == "sha256:" + "b" * 64
    assert report["campaign_engine_git_sha"] == "c" * 40
    assert report["campaign_queue"] == "picard-campaign-queue"
    assert report["campaign_s3_prefix"] == "campaign/covid_gm_blind_val_01/"
    assert report["sides"]["primary"]["cells_present"] == 50


def test_seed_labels_do_not_make_duplicate_primary_results_nondegenerate(tmp_path):
    design, campaign = _locked_files(tmp_path)
    cells = _write_primary(
        tmp_path, FIXTURES.READOUT.EXPECTED_GM_SEEDS, design, vary=False,
    )
    report = VALIDATOR.validate(cells, design, campaign)
    assert report["valid"] is True
    assert report["canary_cells_validated"] == 50
    assert report["canary_nondegenerate"] is False


def test_validator_fails_closed_before_lock_or_on_missing_cells(tmp_path):
    design, campaign = _locked_files(tmp_path / "locked")
    cells = _write_primary(
        tmp_path, FIXTURES.READOUT.EXPECTED_GM_SEEDS[:-1], design,
    )
    missing_report = VALIDATOR.validate(cells, design, campaign)
    assert missing_report["valid"] is False
    assert any("missing seeds" in error for error in missing_report["errors"])

    unlocked_dir = tmp_path / "unlocked"
    unlocked_dir.mkdir()
    unlocked_design, unlocked_campaign = _locked_files(unlocked_dir, locked=None)
    unlocked_report = VALIDATOR.validate(cells, unlocked_design, unlocked_campaign)
    assert unlocked_report["valid"] is False
    assert any("theta_lock.theta is null" in error for error in unlocked_report["errors"])
    assert any("gm_primary theta is null" in error for error in unlocked_report["errors"])


def test_validator_checks_optional_imports3_lock_and_cells(tmp_path):
    design, campaign = _locked_files(tmp_path)
    primary = _write_primary(tmp_path, FIXTURES.READOUT.EXPECTED_GM_SEEDS, design)
    imports3_dir = tmp_path / "imports3_cells"
    imports3_dir.mkdir()
    for seed in FIXTURES.READOUT.EXPECTED_GM_SEEDS:
        payload = FIXTURES.gm_payload(seed, 10, 12, imports=3, theta=1e7)
        payload["design_id"] = "covid_gm_blind_val_01_imports3"
        payload["execution_provenance"]["entrypoint"]["block_args_sha256"] = (
            _expected_block_args_sha(1e7, 3)
        )
        (imports3_dir / f"cell_{seed}.json").write_text(json.dumps(payload))
    imports3_design = tmp_path / "imports3_design.json"
    raw = json.loads(
        (REPO / "picard_framework/runs/covid_gm_blind_val_01_imports3_design.json").read_text(),
    )
    raw_input_sha = VALIDATOR._sha256(
        REPO / "picard_framework/runs/covid_gm_blind_val_01_imports3_design.json",
    )
    raw["theta_lock"]["theta"] = 1e7
    raw["theta_lock"]["simulation_input_sha256"] = raw_input_sha
    imports3_design.write_text(json.dumps(raw))
    imports3_sha = raw_input_sha
    for seed in FIXTURES.READOUT.EXPECTED_GM_SEEDS:
        payload = json.loads((imports3_dir / f"cell_{seed}.json").read_text())
        payload["platform_fidelity"] = {
            "input_hashes": {"design_sha256": imports3_sha},
        }
        (imports3_dir / f"cell_{seed}.json").write_text(json.dumps(payload))
    report = VALIDATOR.validate(
        primary, design, campaign,
        imports3_cells_dir=imports3_dir, imports3_design_path=imports3_design,
    )
    assert report["valid"] is True
    assert report["cells_present"] == 100
    assert report["sides"]["imports3_diagnostic"]["cells_present"] == 50

    raw["theta_lock"]["theta"] = 1e6
    imports3_design.write_text(json.dumps(raw))
    mismatch = VALIDATOR.validate(
        primary, design, campaign,
        imports3_cells_dir=imports3_dir, imports3_design_path=imports3_design,
    )
    assert mismatch["valid"] is False
    assert any("imports3 design theta_lock" in error for error in mismatch["errors"])


def test_validator_flags_input_design_hash_mismatch(tmp_path):
    design, campaign = _locked_files(tmp_path)
    cells = _write_primary(tmp_path, FIXTURES.READOUT.EXPECTED_GM_SEEDS, design)
    first = FIXTURES.READOUT.EXPECTED_GM_SEEDS[0]
    payload = json.loads((cells / f"cell_{first}.json").read_text())
    payload["platform_fidelity"]["input_hashes"]["design_sha256"] = "0" * 64
    (cells / f"cell_{first}.json").write_text(json.dumps(payload))
    report = VALIDATOR.validate(cells, design, campaign)
    assert report["valid"] is False
    assert any("input design sha256" in error for error in report["errors"])


def test_validator_flags_audit_failures(tmp_path):
    design, campaign = _locked_files(tmp_path)
    cells = _write_primary(tmp_path, FIXTURES.READOUT.EXPECTED_GM_SEEDS, design)
    first = FIXTURES.READOUT.EXPECTED_GM_SEEDS[0]
    payload = json.loads((cells / f"cell_{first}.json").read_text())
    payload["runtime_provenance"]["full_declared_voyage"] = False
    (cells / f"cell_{first}.json").write_text(json.dumps(payload))
    report = VALIDATOR.validate(cells, design, campaign)
    assert report["valid"] is False
    assert any("artifact is not a full declared voyage" in error for error in report["errors"])


def test_validator_flags_cells_completed_before_or_at_lock(tmp_path):
    design, campaign = _locked_files(tmp_path)
    cells = _write_primary(tmp_path, FIXTURES.READOUT.EXPECTED_GM_SEEDS, design)
    for path in cells.glob("cell_*.json"):
        payload = json.loads(path.read_text())
        payload["execution_provenance"]["completed_at_utc"] = (
            "2026-12-18T23:00:00+00:00"
        )
        path.write_text(json.dumps(payload))
    report = VALIDATOR.validate(cells, design, campaign)
    assert report["valid"] is False
    assert any(
        "completed before or at the theta lock" in error
        for error in report["errors"]
    )

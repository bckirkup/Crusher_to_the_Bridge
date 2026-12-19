"""Fail-closed GM-BLIND-VAL-01 validator contracts."""
from __future__ import annotations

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


def _locked_files(tmp_path: Path, *, locked: float | None = 1e7) -> tuple[Path, Path]:
    tmp_path.mkdir(parents=True, exist_ok=True)
    design = json.loads(DESIGN_PATH.read_text())
    design["theta_lock"]["theta"] = locked
    design["theta_lock"]["status"] = "locked" if locked is not None else "pre_registration_unlocked"
    if locked is not None:
        design["theta_lock"]["locked_at_utc"] = "2026-12-18T23:00:00+00:00"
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


def _write_primary(root: Path, seeds: list[int]) -> Path:
    cells = root / "cells"
    cells.mkdir()
    for seed in seeds:
        payload = FIXTURES.gm_payload(seed, 10, 12, theta=1e7)
        payload["execution_provenance"]["entrypoint"]["block_args_sha256"] = (
            _expected_block_args_sha(1e7, 1)
        )
        (cells / f"cell_{seed}.json").write_text(json.dumps(payload))
    return cells


def test_validator_accepts_complete_clean_primary_row(tmp_path):
    design, campaign = _locked_files(tmp_path)
    cells = _write_primary(tmp_path, FIXTURES.READOUT.EXPECTED_GM_SEEDS)
    report = VALIDATOR.validate(cells, design, campaign)
    assert report["valid"] is True
    assert report["errors"] == []
    assert report["sides"]["primary"]["cells_present"] == 50


def test_validator_fails_closed_before_lock_or_on_missing_cells(tmp_path):
    design, campaign = _locked_files(tmp_path / "locked")
    cells = _write_primary(tmp_path, FIXTURES.READOUT.EXPECTED_GM_SEEDS[:-1])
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
    primary = _write_primary(tmp_path, FIXTURES.READOUT.EXPECTED_GM_SEEDS)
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
    raw["theta_lock"]["theta"] = 1e7
    imports3_design.write_text(json.dumps(raw))
    report = VALIDATOR.validate(
        primary, design, campaign,
        imports3_cells_dir=imports3_dir, imports3_design_path=imports3_design,
    )
    assert report["valid"] is True
    assert report["sides"]["imports3_diagnostic"]["cells_present"] == 50

    raw["theta_lock"]["theta"] = 1e6
    imports3_design.write_text(json.dumps(raw))
    mismatch = VALIDATOR.validate(
        primary, design, campaign,
        imports3_cells_dir=imports3_dir, imports3_design_path=imports3_design,
    )
    assert mismatch["valid"] is False
    assert any("imports3 design theta_lock" in error for error in mismatch["errors"])


def test_validator_flags_audit_failures(tmp_path):
    design, campaign = _locked_files(tmp_path)
    cells = _write_primary(tmp_path, FIXTURES.READOUT.EXPECTED_GM_SEEDS)
    first = FIXTURES.READOUT.EXPECTED_GM_SEEDS[0]
    payload = json.loads((cells / f"cell_{first}.json").read_text())
    payload["runtime_provenance"]["full_declared_voyage"] = False
    (cells / f"cell_{first}.json").write_text(json.dumps(payload))
    report = VALIDATOR.validate(cells, design, campaign)
    assert report["valid"] is False
    assert any("artifact is not a full declared voyage" in error for error in report["errors"])


def test_validator_flags_cells_completed_before_or_at_lock(tmp_path):
    design, campaign = _locked_files(tmp_path)
    cells = _write_primary(tmp_path, FIXTURES.READOUT.EXPECTED_GM_SEEDS)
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

"""Theta-lock transition contracts for GM-BLIND-VAL-01."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


def _load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


LOCK = _load_module(
    REPO / "campaigns/covid/gm_blind_val_01/lock_theta.py", "gm_blind_lock",
)


def _write_unlocked_copy(destination: Path, source: Path) -> None:
    """Copy a campaign input in its one-time pre-registration state.

    The production files are intentionally mutable exactly once when the
    measured DP operating point is locked. These unit tests must remain
    independent of which side of that transition the working tree is on.
    """
    payload = json.loads(source.read_text())
    if "theta_lock" in payload:
        payload["theta_lock"] = {
            "status": "pre_registration_unlocked",
            "theta": None,
        }
    for block in (payload.get("blocks") or {}).values():
        block["args"]["theta"] = None
    destination.write_text(json.dumps(payload))


def _copy_inputs(tmp_path: Path) -> tuple[Path, Path, Path]:
    design = tmp_path / "design.json"
    imports3 = tmp_path / "imports3.json"
    campaign = tmp_path / "campaign.json"
    _write_unlocked_copy(
        design, REPO / "picard_framework/runs/covid_gm_blind_val_01_design.json",
    )
    _write_unlocked_copy(
        imports3,
        REPO / "picard_framework/runs/covid_gm_blind_val_01_imports3_design.json",
    )
    _write_unlocked_copy(
        campaign, REPO / "campaigns/covid/gm_blind_val_01/campaign.json",
    )
    return design, imports3, campaign


def _readout(tmp_path: Path, status: str = "LOCKED") -> Path:
    path = tmp_path / "training_readout.json"
    path.write_text(json.dumps({
        "theta_selection": {
            "status": status,
            "theta_star": 3160000.0 if status == "LOCKED" else None,
            "uses_only_training_observables": True,
        },
    }))
    return path


def test_lock_writes_one_theta_to_designs_campaign_and_receipt(tmp_path):
    design, imports3, campaign = _copy_inputs(tmp_path)
    prelock_input_sha = LOCK._sha256(design)
    receipt_path = tmp_path / "receipt.json"
    receipt = LOCK.lock_theta(
        _readout(tmp_path), design_path=design, imports3_path=imports3,
        campaign_path=campaign, theta=3160000.0, out_path=receipt_path,
    )
    assert receipt["theta_star"] == pytest.approx(3160000.0)
    assert receipt["no_heldout_evaluation_performed"] is True
    assert receipt_path.is_file()
    written_design = json.loads(design.read_text())
    assert written_design["theta_lock"]["theta"] == pytest.approx(3160000.0)
    assert written_design["theta_lock"]["simulation_input_sha256"] == prelock_input_sha
    assert receipt["design_simulation_input_sha256"] == prelock_input_sha
    assert receipt["design_sha256"] != prelock_input_sha
    assert json.loads(imports3.read_text())["theta_lock"]["theta"] == pytest.approx(3160000.0)
    written_campaign = json.loads(campaign.read_text())
    assert written_campaign["blocks"]["gm_primary"]["args"]["theta"] == pytest.approx(3160000.0)
    assert written_campaign["blocks"]["gm_imports3_diagnostic"]["args"]["theta"] == pytest.approx(3160000.0)


def test_lock_refuses_no_admissible_and_mismatched_rewrite(tmp_path):
    design, imports3, campaign = _copy_inputs(tmp_path)
    with pytest.raises(SystemExit, match="NO-ADMISSIBLE"):
        LOCK.lock_theta(
            _readout(tmp_path, status="NO-ADMISSIBLE"), design_path=design,
            imports3_path=imports3, campaign_path=campaign,
        )

    good = _readout(tmp_path)
    LOCK.lock_theta(
        good, design_path=design, imports3_path=imports3, campaign_path=campaign,
    )
    other = tmp_path / "other.json"
    other.write_text(json.dumps({
        "theta_selection": {
            "status": "LOCKED", "theta_star": 1000000.0,
            "uses_only_training_observables": True,
        },
    }))
    with pytest.raises(SystemExit, match="refusing rewrite"):
        LOCK.lock_theta(
            other, design_path=design, imports3_path=imports3,
            campaign_path=campaign,
        )


def test_same_lock_rerun_preserves_the_original_lock_timestamp(tmp_path):
    design, imports3, campaign = _copy_inputs(tmp_path)
    training = _readout(tmp_path)
    first = LOCK.lock_theta(
        training, design_path=design, imports3_path=imports3,
        campaign_path=campaign,
    )
    first_design = design.read_text()
    second = LOCK.lock_theta(
        training, design_path=design, imports3_path=imports3,
        campaign_path=campaign,
    )
    assert second["locked_at_utc"] == first["locked_at_utc"]
    assert design.read_text() == first_design

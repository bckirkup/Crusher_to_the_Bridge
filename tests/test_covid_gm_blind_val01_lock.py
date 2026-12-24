"""ADV-092 hard-archived refusal contracts for superseded GM-BLIND-VAL-01 lock_theta.

Live one-time theta-lock transition tests for the active sealed replacement
(GM-BLIND-VAL-02) live in ``tests/test_c5_s0a_gm_holdout_and_provenance.py``.
"""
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


def _readout(tmp_path: Path, status: str = "LOCKED") -> Path:
    path = tmp_path / "training_readout.json"
    path.write_text(
        json.dumps(
            {
                "theta_selection": {
                    "status": status,
                    "theta_star": 3160000.0 if status == "LOCKED" else None,
                    "uses_only_training_observables": True,
                },
            },
        ),
        encoding="utf-8",
    )
    return path


def test_gm_blind_val_01_lock_theta_refuses_all_mutations(tmp_path: Path) -> None:
    """ADV-092: GM-BLIND-VAL-01 lock_theta must fail closed and leave inputs untouched."""
    design = tmp_path / "design.json"
    imports3 = tmp_path / "imports3.json"
    campaign = tmp_path / "campaign.json"
    sentinel = '{"theta_lock": {"theta": null}}'
    for target in (design, imports3, campaign):
        target.write_text(sentinel, encoding="utf-8")

    with pytest.raises(RuntimeError, match="ADV-092.*GM-BLIND-VAL-02"):
        LOCK.lock_theta(
            _readout(tmp_path),
            design_path=design,
            imports3_path=imports3,
            campaign_path=campaign,
            theta=3160000.0,
            out_path=tmp_path / "receipt.json",
        )

    for target in (design, imports3, campaign):
        assert target.read_text(encoding="utf-8") == sentinel
    assert not (tmp_path / "receipt.json").exists()


def test_gm_blind_val_01_lock_cli_main_fails_closed(tmp_path: Path) -> None:
    """ADV-092: GM-BLIND-VAL-01 lock_theta CLI main() refuses execution immediately."""
    with pytest.raises(RuntimeError, match="ADV-092.*GM-BLIND-VAL-02"):
        LOCK.main(["--training-readout", str(_readout(tmp_path))])

"""Route-dose probe readout extraction and degeneracy reporting."""

from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path

import pytest

from tools.noro_diag import exposure_axis_probe_readout as readout


def _payload(seed: int, food_dose: float, food_calls: int) -> dict:
    return {
        "reconciliation": {
            "pathway_dose_gec": {"food": food_dose},
            "pathway_calls": {"food": food_calls},
            "sum_credited_scaled_gec": food_dose,
        },
        "joint": {"hosts_credited_any_dose": 1 if food_dose else 0},
        "transmission": {"secondaries": 0, "imports": 1},
        "fomite_witness": {"mass_delivered_to_hands_gec": 0.0},
        "parameters": {
            "seed": seed,
            "platform_id": "expedition_cruise_450",
            "surveillance": "syndromic_comp65",
            "dose_adjustment": 7.57,
        },
    }


def _write_zip(root: Path, tier: str, name: str, payload: dict) -> Path:
    directory = root / tier
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("refit.json", json.dumps(payload))
    return path


def test_axis_for_tier_uses_the_longest_prefix() -> None:
    assert readout._axis_for_tier("fl_probe_htg_low") == (
        "high_touch_area_scale", "low",
    )
    assert readout._axis_for_tier("fl_probe_hte_hardware") == (
        "high_touch_envelope_shape", "hardware",
    )
    assert readout._axis_for_tier("fl_probe_handler_base") == (
        "common_source_handler_probability", "base",
    )
    assert readout._axis_for_tier("fl_probe_unknown_base") is None


def test_row_extracts_route_dose_and_campaign_coordinates(tmp_path: Path) -> None:
    zip_path = _write_zip(
        tmp_path, "fl_probe_fh_high", "run.zip", _payload(8105, 2.5, 3),
    )

    row = readout._row(zip_path)

    assert row is not None
    assert row["parameters.axis"] == "food_hand_contacts"
    assert row["parameters.axis_rung"] == "high"
    assert row["parameters.seed"] == 8105
    assert row["outputs.food_dose_gec"] == pytest.approx(2.5)
    assert row["outputs.food_calls"] == 3
    assert row["outputs.common_source_food_dose_gec"] == pytest.approx(0.0)
    assert row["outputs.hosts_credited_any_dose"] == 1


def test_build_readout_writes_axis_reports_and_summary(
    tmp_path: Path, monkeypatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    zip_root = tmp_path / "zips"
    out_dir = tmp_path / "out"
    for rung, values in {
        "base": (1.0, 2.0),
        "high": (10.0, 20.0),
    }.items():
        for seed, dose in zip((8105, 8106), values, strict=True):
            _write_zip(
                zip_root,
                f"fl_probe_fh_{rung}",
                f"{rung}_{seed}.zip",
                _payload(seed, dose, int(dose)),
            )
    unmatched = zip_root / "fl_probe_unknown" / "unknown.zip"
    unmatched.parent.mkdir(parents=True)
    with zipfile.ZipFile(unmatched, "w") as archive:
        archive.writestr("refit.json", "{}")

    summary = readout.build_readout(zip_root, out_dir)

    assert summary["rows"] == 4
    assert summary["unmatched_zips"] == [str(unmatched)]
    assert "food_hand_contacts" in summary["axes"]
    report = (out_dir / "food_hand_contacts_degeneracy.md").read_text()
    assert "resolved fraction: 1.000" in report
    assert "Every rung is distinguishable" in report
    missing = (out_dir / "food_decay_rate_degeneracy.md").read_text()
    assert "No probe rows were found" in missing
    csv_text = (out_dir / "food_hand_contacts_probe_summary.csv").read_text()
    assert "outputs.food_dose_gec" in csv_text
    written_summary = json.loads(
        (out_dir / "exposure_axis_probe_summary.json").read_text(),
    )
    assert written_summary["rung_values"]["food_hand_contacts/high"][
        "food_dose_gec"
    ] == pytest.approx([10.0, 20.0])


def test_main_prints_machine_readable_counts(
    tmp_path: Path, monkeypatch, capsys,
) -> None:
    monkeypatch.chdir(tmp_path)
    zip_root = tmp_path / "zips"
    out_dir = tmp_path / "out"
    _write_zip(
        zip_root, "fl_probe_fh_base", "run.zip", _payload(8105, 1.0, 1),
    )
    monkeypatch.setattr(sys, "argv", [
        "exposure_axis_probe_readout.py",
        "--zip-root", str(zip_root),
        "--out-dir", str(out_dir),
    ])

    assert readout.main() == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["rows"] == 1
    assert printed["unmatched_zips"] == []

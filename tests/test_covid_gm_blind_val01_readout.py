"""Blind GM/DP readout scoring contracts over synthetic cell payloads."""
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


READOUT = _load_module(
    REPO / "campaigns/covid/gm_blind_val_01/readout.py", "gm_blind_readout",
)


def gm_payload(
    seed: int, positives: int, recorded: int, *,
    current_symptomatic: int = 0, ever_symptomatic: int = 0,
    followup_symptomatic: int = 0,
    imports: int = 1, theta: float = 1e7, shedding: bool = False,
) -> dict:
    log = []
    for index in range(positives):
        log.append({
            "agent_id": index + 1,
            "day": 20,
            "positive": True,
            "currently_symptomatic_at_specimen": index < current_symptomatic,
            "ever_symptomatic_by_specimen": index < ever_symptomatic,
        })
    return {
        "design_id": "covid_gm_blind_val_01",
        "cell": {
            "theta": theta, "seed": seed, "imports": imports,
            "arm_id": "hygiene_cycle",
        },
        "observables": {
            "recorded_onsets": recorded,
            "campaign_positives": positives,
            "campaign_specimens": 217,
        },
        "campaign_specimen_log": log,
        "funnel_hosts": {
            str(index + 1): {
                "presented_day": 24 if index < followup_symptomatic else None,
            }
            for index in range(positives)
        },
        "aboard_total": 223,
        "infections_total": positives + 10,
        "index_shedding_at_day0": shedding,
        "delivery": {
            "hand_reservoir_mode": "hygiene_cycle",
            "presentation_draw_mode": "once_per_course",
            "caregiver": {},
        },
        "runtime_provenance": {
            "declared_num_epochs": 672,
            "full_declared_voyage": True,
        },
        "execution_provenance": {
            "engine_git_sha": "c" * 40,
            "campaign_image_digest": "sha256:" + "b" * 64,
            "completed_at_utc": "2026-12-19T00:00:00+00:00",
            "entrypoint": {"block_args_sha256": "d" * 64},
            "batch": {
                "job_id": "batch-job-test",
                "job_queue": "picard-campaign-queue",
            },
        },
        "seed_ring": {
            "seed_spec": {
                "count": imports, "infection_age_days": 0.0, "role": "passenger",
            },
            "seeded_count": imports,
        },
    }


def gm_row(values: list[int], *, h2_pass: bool = True) -> list[dict]:
    rows = []
    for seed, positives in enumerate(values, start=20200205):
        current = int(round(positives * (0.2 if h2_pass else 0.9)))
        ever = int(round(positives * 0.9))
        rows.append(gm_payload(
            seed, positives, max(positives, 12),
            current_symptomatic=current, ever_symptomatic=ever,
            followup_symptomatic=current,
        ))
    return rows


def test_gm_primary_scores_h1_h2_and_replays_verdict():
    values = [100, 110, 120, 128, 128, 128, 136, 150, 160, 170]
    result = READOUT.evaluate_gm(gm_row(values))
    h1 = result["covid_h1"]
    h2 = result["covid_h2"]
    assert h1["campaign_positive_distributions"]["all"]["median"] == pytest.approx(128)
    assert h1["lands_h1"] is True
    assert h1["verdict"] == "PASS"
    primary = h2["definitions"]["never_symptomatic_through_day28"]
    ever = h2["definitions"]["ever_symptomatic_by_specimen"]
    current = h2["definitions"]["currently_symptomatic_at_specimen"]
    assert primary["median_cell_share"] == pytest.approx(0.8, abs=0.04)
    assert ever["median_cell_share"] == pytest.approx(0.1, abs=0.04)
    assert current["median_cell_share"] == pytest.approx(0.8, abs=0.04)
    assert h2["verdict"] == "PASS"
    assert result["gm_verdict"] == "replays"
    assert result["p_takeoff"] == pytest.approx(1.0)


def test_gm_verdicts_fire_under_over_and_mixed():
    assert READOUT.evaluate_gm(gm_row([10] * 10))["gm_verdict"] == "under_fires"
    assert READOUT.evaluate_gm(gm_row([300] * 10))["gm_verdict"] == "over_fires"
    mixed = READOUT.evaluate_gm(gm_row([128] * 10, h2_pass=False))
    assert mixed["covid_h1"]["lands_h1"] is True
    assert mixed["covid_h2"]["verdict"] == "FAIL"
    assert mixed["gm_verdict"] == "mixed"


def test_h5_uses_founder_primary_and_reports_takeoff_all_side_by_side():
    payloads = []
    for seed in range(8):
        payloads.append({
            "infections_total": 840,
            "observables": {"recorded_onsets": 20},
            "seed_ring": {"aboard_window_acquisitions": 12},
        })
    for seed in range(4):
        payloads.append({
            "infections_total": 10,
            "observables": {"recorded_onsets": 0},
            "seed_ring": {"aboard_window_acquisitions": 0},
        })
    result = READOUT.evaluate_h5(payloads)
    assert result["verdict"] == "PASS"
    assert result["distributions"]["founder"]["median"] == pytest.approx(840)
    assert result["distributions"]["takeoff"]["median"] == pytest.approx(840)
    assert result["distributions"]["all"]["median"] == pytest.approx(840)
    assert result["distributions"]["all"]["fraction_inside_band"] == pytest.approx(8 / 12)
    assert result["distributions"]["founder"]["fraction_inside_band"] == pytest.approx(1.0)


def test_gm_audit_accepts_full_cells_and_flags_smoke_or_missing_echoes():
    payload = gm_payload(20200205, 10, 12)
    failures = READOUT.audit_gm_payloads(
        {20200205: payload}, expected_imports=1,
        design_id="covid_gm_blind_val_01",
    )
    assert failures == {}

    bad = gm_payload(20200206, 10, 12)
    bad["runtime_provenance"]["full_declared_voyage"] = False
    bad["delivery"].pop("caregiver")
    failures = READOUT.audit_gm_payloads(
        {20200206: bad}, expected_imports=1,
        design_id="covid_gm_blind_val_01",
    )
    assert "caregiver resolved block missing" in failures["20200206"]
    assert "artifact is not a full declared voyage" in failures["20200206"]


def test_filtered_loader_selects_exact_theta_imports_and_design(tmp_path):
    good = gm_payload(20200205, 10, 12, imports=1, theta=1e7)
    wrong_theta = gm_payload(20200206, 10, 12, imports=1, theta=1e6)
    imports3 = gm_payload(20200207, 10, 12, imports=3, theta=1e7)
    imports3["design_id"] = "covid_gm_blind_val_01_imports3"
    for payload in (good, wrong_theta, imports3):
        (tmp_path / f"cell_{payload['cell']['seed']}.json").write_text(
            __import__("json").dumps(payload),
        )
    failed = tmp_path / "gm_primary" / "failed" / "attempt-1"
    failed.mkdir(parents=True)
    (failed / "cell_20200205.json").write_text(json.dumps(good))
    loaded, errors = READOUT._load_filtered_cells(
        tmp_path, design_id="covid_gm_blind_val_01", theta=1e7, imports=1,
    )
    assert errors == []
    assert sorted(loaded) == [20200205]


def _locked_design_file(tmp_path: Path) -> Path:
    path = tmp_path / "locked_design.json"
    path.write_text(json.dumps({
        "design_id": "covid_gm_blind_val_01",
        "theta_lock": {"theta": 1e7},
    }))
    return path


def test_main_refuses_theta_override_that_disagrees_with_lock(tmp_path):
    design = _locked_design_file(tmp_path)
    with pytest.raises(SystemExit, match="does not match"):
        READOUT.main([
            "--gm-cells-dir", str(tmp_path),
            "--design", str(design),
            "--theta", "1000000.0",
            "--allow-partial",
        ])


def test_main_accepts_matching_lock_and_rejects_extra_cohort_seed(tmp_path):
    design = _locked_design_file(tmp_path)
    cells = tmp_path / "cells"
    cells.mkdir()
    (cells / "cell_20200205.json").write_text(
        json.dumps(gm_payload(20200205, 128, 20)),
    )
    out = tmp_path / "readout.json"
    assert READOUT.main([
        "--gm-cells-dir", str(cells),
        "--design", str(design),
        "--allow-partial",
        "--out", str(out),
    ]) == 0
    report = json.loads(out.read_text())
    assert report["theta_star"] == pytest.approx(1e7)

    (cells / "cell_20200299.json").write_text(
        json.dumps(gm_payload(20200299, 128, 20)),
    )
    with pytest.raises(SystemExit, match="outside frozen cohort"):
        READOUT.main([
            "--gm-cells-dir", str(cells),
            "--design", str(design),
            "--allow-partial",
        ])


def test_h2_primary_counts_post_test_symptoms_through_day28():
    payload = gm_payload(
        20200205, 2, 12,
        current_symptomatic=0, ever_symptomatic=0,
        followup_symptomatic=1,
    )
    h2 = READOUT.evaluate_gm([payload])["covid_h2"]
    primary = h2["definitions"]["never_symptomatic_through_day28"]
    assert primary["median_cell_share"] == pytest.approx(0.5)
    assert h2["definitions"]["ever_symptomatic_by_specimen"][
        "median_cell_share"
    ] == pytest.approx(1.0)
    assert h2["definitions"]["currently_symptomatic_at_specimen"][
        "median_cell_share"
    ] == pytest.approx(1.0)


def test_gm_audit_flags_positive_hosts_without_followup_echoes():
    payload = gm_payload(20200205, 2, 12, followup_symptomatic=1)
    payload["funnel_hosts"].pop("1")
    failures = READOUT.audit_gm_payloads(
        {20200205: payload}, expected_imports=1,
        design_id="covid_gm_blind_val_01",
    )
    assert "positive day-20 host missing funnel presented_day echo" in (
        failures["20200205"]
    )


def test_preregistered_design_freezes_source_faithful_h2_primary():
    design = json.loads(
        (REPO / "picard_framework/runs/covid_gm_blind_val_01_design.json")
        .read_text(encoding="utf-8"),
    )
    h2 = design["blind_validation"]["covid_h2"]
    assert h2["primary_definition"] == "never_symptomatic_through_day28"
    assert h2["secondary_definitions"] == [
        "ever_symptomatic_by_specimen",
        "currently_symptomatic_at_specimen",
    ]
    assert h2["source_definition_evidence"]["location"] == (
        "Results, full text opened"
    )

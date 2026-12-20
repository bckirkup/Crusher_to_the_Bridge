"""Fail-closed DP-UNION-03 validator contracts."""
from __future__ import annotations

import hashlib
import importlib.machinery
import importlib.util
import json
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
DESIGN_PATH = REPO / "picard_framework/runs/covid_dp_union_03_design.json"


def _load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


VALIDATOR = _load_module(
    REPO / "campaigns/covid/dp_union_03/validate.py", "dp_union03_validator",
)


def _load_campaign_launcher():
    loader = importlib.machinery.SourceFileLoader(
        "campaign_launcher", str(REPO / "scripts/campaign"),
    )
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


CAMPAIGN_LAUNCHER = _load_campaign_launcher()
FIXTURES = _load_module(
    REPO / "tests/test_covid_dp_union_02_scoring.py", "dp_union02_validator_fixtures",
)


def _campaign_file(tmp_path: Path) -> Path:
    campaign = json.loads(
        (REPO / "campaigns/covid/dp_union_03/campaign.json").read_text(),
    )
    campaign["image_digest"] = "sha256:" + "a" * 64
    campaign["engine_git_sha"] = "c" * 40
    path = tmp_path / "campaign.json"
    path.write_text(json.dumps(campaign), encoding="utf-8")
    return path


def _expected_block_args_sha(theta: float) -> str:
    campaign = json.loads(
        (REPO / "campaigns/covid/dp_union_03/campaign.json").read_text(),
    )
    for block in campaign["blocks"].values():
        args = block["args"]
        if args["theta"] == theta:
            return VALIDATOR._canonical_args_sha256(args)
    raise AssertionError(f"no declared block at theta {theta}")


def _write_cells(tmp_path: Path, seeds: list[int], *, break_audit: bool = False) -> Path:
    cells_dir = tmp_path / "cells"
    cells_dir.mkdir()
    design_sha = hashlib.sha256(DESIGN_PATH.read_bytes()).hexdigest()
    for seed in seeds:
        payload = FIXTURES._cell(seed, founders=12)
        payload["design_id"] = "covid-dp-union-03"
        payload["platform_fidelity"]["input_hashes"] = {"design_sha256": design_sha}
        payload["dp_union"]["training_diagnostics"] = {"covid_t1": {}}
        payload["execution_provenance"] = {
            "engine_git_sha": "c" * 40,
            "campaign_image_digest": "sha256:" + "a" * 64,
            "completed_at_utc": "2026-12-19T00:00:00+00:00",
            "entrypoint": {
                "block_args_sha256": _expected_block_args_sha(
                    payload["dp_union"]["theta"],
                ),
            },
            "batch": {
                "job_id": "batch-job-test",
                "job_queue": "picard-campaign-queue",
            },
        }
        if break_audit and seed == seeds[0]:
            payload["index_shedding_at_day0"] = False
        (cells_dir / f"cell_{seed}.json").write_text(json.dumps(payload))
    return cells_dir


def test_validator_accepts_a_complete_clean_row(tmp_path, monkeypatch):
    seeds = json.loads(DESIGN_PATH.read_text())["seed_values"]
    cells = _write_cells(tmp_path, seeds)
    failed = cells / "union_t1e9_canary" / "failed" / "attempt-1"
    failed.mkdir(parents=True)
    first = cells / f"cell_{seeds[0]}.json"
    (failed / first.name).write_text(first.read_text())
    campaign_path = _campaign_file(tmp_path)
    report = VALIDATOR.validate(
        cells, DESIGN_PATH, campaign_path, [1e9], 24,
    )
    assert report["valid"] is True
    assert report["errors"] == []
    assert report["cells_present"] == 24
    assert report["canary_cells_validated"] == 20
    assert report["canary_nondegenerate"] is True
    assert report["campaign_image_digest"] == "sha256:" + "a" * 64
    assert report["campaign_engine_git_sha"] == "c" * 40
    assert report["campaign_queue"] == "picard-campaign-queue"
    assert report["campaign_s3_prefix"] == "campaign/covid_dp_union_03/"
    assert len(report["audit_invariants_expected"]) == 19

    receipt = tmp_path / "canary-validated.json"
    receipt.write_text(json.dumps(report), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    campaign = json.loads(campaign_path.read_text(encoding="utf-8"))
    CAMPAIGN_LAUNCHER._validate_canary_receipt(
        str(receipt), campaign, campaign["queue"],
    )


@pytest.mark.parametrize(
    ("seed_count", "accepted"), [(1, False), (5, False), (20, True)],
)
def test_canary_receipt_scale_tracks_single_theta_seed_count(tmp_path, monkeypatch, seed_count, accepted):
    seeds = json.loads(DESIGN_PATH.read_text())["seed_values"][:seed_count]
    cells = _write_cells(tmp_path, seeds)
    campaign_path = _campaign_file(tmp_path)
    report = VALIDATOR.validate(cells, DESIGN_PATH, campaign_path, [], 24)
    assert report["valid"] is True
    assert report["cells_present"] == seed_count
    assert report["canary_cells_validated"] == seed_count

    receipt = tmp_path / "canary-validated.json"
    receipt.write_text(json.dumps(report), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    campaign = json.loads(campaign_path.read_text(encoding="utf-8"))
    if accepted:
        CAMPAIGN_LAUNCHER._validate_canary_receipt(
            str(receipt), campaign, campaign["queue"],
        )
    else:
        with pytest.raises(SystemExit, match="canary_cells_validated"):
            CAMPAIGN_LAUNCHER._validate_canary_receipt(
                str(receipt), campaign, campaign["queue"],
            )


def test_zero_acquisition_canary_is_not_a_valid_launch_receipt(tmp_path, monkeypatch):
    seeds = json.loads(DESIGN_PATH.read_text())["seed_values"][:20]
    cells = _write_cells(tmp_path, seeds)
    for path in cells.glob("cell_*.json"):
        payload = json.loads(path.read_text(encoding="utf-8"))
        payload["seed_ring"]["aboard_window_acquisitions"] = 0
        path.write_text(json.dumps(payload), encoding="utf-8")
    campaign_path = _campaign_file(tmp_path)
    report = VALIDATOR.validate(cells, DESIGN_PATH, campaign_path, [], 24)
    assert report["valid"] is True
    assert report["canary_cells_validated"] == 20
    assert report["canary_nondegenerate"] is False

    receipt = tmp_path / "canary-validated.json"
    receipt.write_text(json.dumps(report), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    campaign = json.loads(campaign_path.read_text(encoding="utf-8"))
    with pytest.raises(SystemExit, match="canary_nondegenerate"):
        CAMPAIGN_LAUNCHER._validate_canary_receipt(
            str(receipt), campaign, campaign["queue"],
        )


def test_validator_fails_closed_on_missing_cell(tmp_path):
    cells = _write_cells(tmp_path, json.loads(DESIGN_PATH.read_text())["seed_values"][:-1])
    report = VALIDATOR.validate(
        cells, DESIGN_PATH, _campaign_file(tmp_path), [1e9], 24,
    )
    assert report["valid"] is False
    assert any("required complete row missing 1 seeds" in e for e in report["errors"])


def test_validator_fails_closed_on_audit_or_provenance_or_digest(tmp_path):
    cells = _write_cells(tmp_path, json.loads(DESIGN_PATH.read_text())["seed_values"], break_audit=True)
    first = json.loads((cells / f"cell_{json.loads(DESIGN_PATH.read_text())['seed_values'][0]}.json").read_text())
    first["platform_fidelity"]["input_hashes"]["design_sha256"] = "bad"
    first["execution_provenance"]["engine_git_sha"] = "d" * 40
    (cells / f"cell_{json.loads(DESIGN_PATH.read_text())['seed_values'][0]}.json").write_text(json.dumps(first))
    campaign = json.loads(_campaign_file(tmp_path).read_text())
    campaign["image_digest"] = "dp-union-03"
    bad_campaign = tmp_path / "bad_campaign.json"
    bad_campaign.write_text(json.dumps(campaign))
    report = VALIDATOR.validate(cells, DESIGN_PATH, bad_campaign, [1e9], 24)
    assert report["valid"] is False
    assert any("image_digest" in error for error in report["errors"])
    assert any("input design sha256" in error for error in report["errors"])
    assert any("does not match campaign source SHA" in error for error in report["errors"])
    assert any("index_shedding_at_day0" in error for error in report["errors"])

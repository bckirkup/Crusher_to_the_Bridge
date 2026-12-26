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
CANARY_THETA = 3.16e6
WRONG_SCORED_THETA = 3.16e7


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
DESIGN_BUILD = _load_module(
    REPO / "campaigns/covid/dp_union_03/design/build.py", "dp_union03_design_build",
)


def test_campaign_blocks_are_generator_reproducible() -> None:
    campaign = json.loads(
        (REPO / "campaigns/covid/dp_union_03/campaign.json").read_text(),
    )
    assert DESIGN_BUILD.build_blocks(_design()) == campaign["blocks"]


def _design() -> dict:
    return json.loads(DESIGN_PATH.read_text(encoding="utf-8"))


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


def _cell_path(cells_dir: Path, theta: float, seed: int) -> Path:
    return cells_dir / f"theta_{theta:g}" / f"cell_{seed}.json"


def _write_cells(
    tmp_path: Path, seeds: list[int], *, theta: float = 1e9, p31: int = 634,
    break_audit: bool = False, vary: bool = True,
) -> Path:
    cells_dir = tmp_path / "cells"
    cells_dir.mkdir(exist_ok=True)
    design_sha = hashlib.sha256(DESIGN_PATH.read_bytes()).hexdigest()
    for position, seed in enumerate(seeds):
        payload = FIXTURES._cell(
            seed, p31=p31, founders=12,
            onsets=200 + (position if vary else 0),
        )
        payload["design_id"] = "covid-dp-union-03"
        payload["cell"] = {
            "index": position,
            "scenario_id": "diamond_princess",
            "theta": theta,
            "seed": seed,
            "arm_id": "union_niid",
            "key": f"screen_diamond_princess_seed{seed}.json",
        }
        payload["dp_union"]["theta"] = theta
        payload["dose_response"]["susceptibility_scale"] = theta * 58.18 / 0.18
        payload["platform_fidelity"]["input_hashes"] = {
            "design_sha256": design_sha,
            "run_spec_canonical_sha256": hashlib.sha256(
                json.dumps({"seed": seed}).encode("utf-8"),
            ).hexdigest(),
        }
        payload["dp_union"]["training_diagnostics"] = {"covid_t1": {}}
        payload["execution_provenance"] = {
            "engine_git_sha": "c" * 40,
            "campaign_image_digest": "sha256:" + "a" * 64,
            "completed_at_utc": "2026-12-19T00:00:00+00:00",
            "entrypoint": {
                "block_args_sha256": _expected_block_args_sha(theta),
            },
            "batch": {
                "job_id": "batch-job-test",
                "job_queue": "picard-campaign-queue",
            },
        }
        if break_audit and seed == seeds[0]:
            payload["index_shedding_at_day0"] = False
        path = _cell_path(cells_dir, theta, seed)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload))
    return cells_dir


def _write_gate_cells(
    tmp_path: Path, *, canary_seed_count: int = 20,
    canary_theta: float = CANARY_THETA, vary_canary: bool = True,
) -> Path:
    """Complete frozen pilot evidence plus a selectable canary-row cohort."""
    design = _design()
    pilot = design["theta_grid"]["pilot"]
    pilot_seeds = [int(seed) for seed in pilot["seeds"]]
    for theta in pilot["thetas"]:
        _write_cells(
            tmp_path, pilot_seeds, theta=float(theta),
            p31=634 if float(theta) >= 1e7 else 0,
        )
    canary_seeds = design["seed_values"][:canary_seed_count]
    return _write_cells(
        tmp_path, canary_seeds, theta=canary_theta, p31=634,
        vary=vary_canary,
    )


def _write_receipt_report(
    tmp_path: Path, report: dict,
) -> Path:
    receipt = tmp_path / "canary-validated.json"
    receipt.write_text(json.dumps(report), encoding="utf-8")
    return receipt


def _launcher_campaign(campaign_path: Path) -> dict:
    return json.loads(campaign_path.read_text(encoding="utf-8"))


def test_validator_accepts_a_complete_clean_row(tmp_path, monkeypatch):
    seeds = _design()["seed_values"]
    cells = _write_gate_cells(tmp_path)
    _write_cells(tmp_path, seeds, theta=CANARY_THETA)
    failed = cells / "union_t3e6_canary" / "failed" / "attempt-1"
    failed.mkdir(parents=True)
    first = _cell_path(cells, CANARY_THETA, seeds[0])
    (failed / first.name).write_text(first.read_text())
    campaign_path = _campaign_file(tmp_path)
    report = VALIDATOR.validate(
        cells, DESIGN_PATH, campaign_path, [CANARY_THETA], 24,
    )
    assert report["valid"] is True
    assert report["errors"] == []
    assert report["cells_present"] == 54
    assert report["canary_theta"] == pytest.approx(CANARY_THETA)
    assert report["pilot_bracket_status"] == "READY_FOR_CANARY"
    assert report["canary_cells_validated"] == 20
    assert report["canary_nondegenerate"] is True
    assert report["campaign_image_digest"] == "sha256:" + "a" * 64
    assert report["campaign_engine_git_sha"] == "c" * 40
    assert report["campaign_queue"] == "picard-campaign-queue"
    assert report["campaign_s3_prefix"] == "campaign/covid_dp_union_03/"
    assert len(report["audit_invariants_expected"]) == 19

    receipt = _write_receipt_report(tmp_path, report)
    monkeypatch.chdir(tmp_path)
    campaign = _launcher_campaign(campaign_path)
    CAMPAIGN_LAUNCHER._validate_canary_receipt(
        str(receipt), campaign, campaign["queue"],
    )


@pytest.mark.parametrize(
    ("seed_count", "accepted"), [(1, False), (5, False), (20, True)],
)
def test_canary_receipt_scale_tracks_selected_theta_seed_count(
    tmp_path, monkeypatch, seed_count, accepted,
):
    cells = _write_gate_cells(tmp_path, canary_seed_count=seed_count)
    campaign_path = _campaign_file(tmp_path)
    report = VALIDATOR.validate(cells, DESIGN_PATH, campaign_path, [], 24)
    assert report["valid"] is True
    assert report["cells_present"] == 30 + seed_count
    assert report["canary_cells_validated"] == seed_count

    receipt = _write_receipt_report(tmp_path, report)
    monkeypatch.chdir(tmp_path)
    campaign = _launcher_campaign(campaign_path)
    if accepted:
        CAMPAIGN_LAUNCHER._validate_canary_receipt(
            str(receipt), campaign, campaign["queue"],
        )
    else:
        with pytest.raises(SystemExit, match="canary_cells_validated"):
            CAMPAIGN_LAUNCHER._validate_canary_receipt(
                str(receipt), campaign, campaign["queue"],
            )


def test_canary_row_without_pilot_evidence_is_not_a_launch_receipt(
    tmp_path, monkeypatch,
):
    seeds = _design()["seed_values"][:20]
    cells = _write_cells(tmp_path, seeds, theta=CANARY_THETA)
    campaign_path = _campaign_file(tmp_path)
    report = VALIDATOR.validate(cells, DESIGN_PATH, campaign_path, [], 24)
    assert report["valid"] is True
    assert report["pilot_bracket_status"] == "STOP_PILOT_INCOMPLETE"
    assert report["canary_theta"] is None
    assert report["canary_cells_validated"] == 0

    receipt = _write_receipt_report(tmp_path, report)
    monkeypatch.chdir(tmp_path)
    campaign = _launcher_campaign(campaign_path)
    with pytest.raises(SystemExit, match="canary_cells_validated"):
        CAMPAIGN_LAUNCHER._validate_canary_receipt(
            str(receipt), campaign, campaign["queue"],
        )


def test_complete_row_at_the_wrong_theta_is_not_a_launch_receipt(
    tmp_path, monkeypatch,
):
    cells = _write_gate_cells(tmp_path, canary_theta=WRONG_SCORED_THETA)
    campaign_path = _campaign_file(tmp_path)
    report = VALIDATOR.validate(cells, DESIGN_PATH, campaign_path, [], 24)
    assert report["valid"] is True
    assert report["canary_theta"] == pytest.approx(CANARY_THETA)
    assert report["canary_cells_validated"] == 0
    assert report["canary_nondegenerate"] is False

    receipt = _write_receipt_report(tmp_path, report)
    monkeypatch.chdir(tmp_path)
    campaign = _launcher_campaign(campaign_path)
    with pytest.raises(SystemExit, match="canary_cells_validated"):
        CAMPAIGN_LAUNCHER._validate_canary_receipt(
            str(receipt), campaign, campaign["queue"],
        )


def test_zero_acquisition_canary_is_not_a_valid_launch_receipt(tmp_path, monkeypatch):
    cells = _write_gate_cells(tmp_path)
    for path in cells.rglob("cell_*.json"):
        payload = json.loads(path.read_text(encoding="utf-8"))
        payload["seed_ring"]["aboard_window_acquisitions"] = 0
        path.write_text(json.dumps(payload), encoding="utf-8")
    _write_cells(
        tmp_path, _design()["seed_values"][:20], theta=WRONG_SCORED_THETA,
    )
    campaign_path = _campaign_file(tmp_path)
    report = VALIDATOR.validate(cells, DESIGN_PATH, campaign_path, [], 24)
    assert report["valid"] is True
    assert report["canary_cells_validated"] == 20
    assert report["canary_nondegenerate"] is False

    receipt = _write_receipt_report(tmp_path, report)
    monkeypatch.chdir(tmp_path)
    campaign = _launcher_campaign(campaign_path)
    with pytest.raises(SystemExit, match="canary_nondegenerate"):
        CAMPAIGN_LAUNCHER._validate_canary_receipt(
            str(receipt), campaign, campaign["queue"],
        )


def test_seed_labels_do_not_make_duplicate_canary_results_nondegenerate(
    tmp_path, monkeypatch,
):
    cells = _write_gate_cells(tmp_path, vary_canary=False)
    _write_cells(
        tmp_path, _design()["seed_values"][:20], theta=WRONG_SCORED_THETA,
    )
    campaign_path = _campaign_file(tmp_path)
    report = VALIDATOR.validate(cells, DESIGN_PATH, campaign_path, [], 24)
    assert report["valid"] is True
    assert report["canary_cells_validated"] == 20
    assert report["canary_nondegenerate"] is False

    receipt = _write_receipt_report(tmp_path, report)
    monkeypatch.chdir(tmp_path)
    campaign = _launcher_campaign(campaign_path)
    with pytest.raises(SystemExit, match="canary_nondegenerate"):
        CAMPAIGN_LAUNCHER._validate_canary_receipt(
            str(receipt), campaign, campaign["queue"],
        )


def test_validator_fails_closed_on_missing_cell(tmp_path):
    cells = _write_cells(tmp_path, _design()["seed_values"][:-1])
    report = VALIDATOR.validate(
        cells, DESIGN_PATH, _campaign_file(tmp_path), [1e9], 24,
    )
    assert report["valid"] is False
    assert any("required complete row missing 1 seeds" in e for e in report["errors"])


def test_validator_fails_closed_on_audit_or_provenance_or_digest(tmp_path):
    seeds = _design()["seed_values"]
    cells = _write_cells(tmp_path, seeds, break_audit=True)
    first_path = _cell_path(cells, 1e9, seeds[0])
    first = json.loads(first_path.read_text(encoding="utf-8"))
    first["platform_fidelity"]["input_hashes"]["design_sha256"] = "bad"
    first["execution_provenance"]["engine_git_sha"] = "d" * 40
    first_path.write_text(json.dumps(first), encoding="utf-8")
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


def test_validator_accepts_intersected_dedquarter_and_fails_closed_on_drift(tmp_path):
    """DP-UNION-03 validator passes intersected SOP-017-DEDQUARTER and rejects drift."""
    catalog = json.loads(
        (REPO / "data/config/protocols_covid_dp_dedicated.json")
        .read_text(encoding="utf-8"),
    )
    by_id = {p["protocol_id"]: p for p in catalog["protocols"]}
    declared_zones = sorted(by_id["SOP-017-DEDQUARTER"]["modifiers"]["exempt_work_zones"])

    cells = _write_gate_cells(tmp_path)
    for path in sorted(cells.rglob("cell_*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        payload["crew_window"] = {
            "exempt_fraction": {"crew_general": 0.25},
            "exempt_work_zones": declared_zones,
            "exempt_fraction_drawn": {
                "SOP-017-DEDQUARTER": {"crew_general": 33},
            },
            "at_activation": {
                "total_crew": 1045,
                "eligible_crew_general": 130,
                "eligible_crew_by_class": {"crew_general": 130},
                "working_crew_count": 33,
                "confined_crew_count": 1012,
                "realized_exempt_share": 33 / 1045,
                "working_crew_by_posted_zone": {"Bridge": 5, "MainGalley": 8},
            },
        }
        path.write_text(json.dumps(payload), encoding="utf-8")

    campaign_path = _campaign_file(tmp_path)
    report = VALIDATOR.validate(cells, DESIGN_PATH, campaign_path, [], 24)
    assert report["valid"] is True
    assert report["errors"] == []
    assert len(report["audit_invariants_expected"]) == 19

    # Inject legacy un-intersected draw (261 on eligible=130) -> must fail closed.
    first_cell = sorted(cells.rglob("cell_*.json"))[0]
    bad_payload = json.loads(first_cell.read_text(encoding="utf-8"))
    bad_payload["crew_window"]["exempt_fraction_drawn"] = {
        "SOP-017-DEDQUARTER": {"crew_general": 261},
    }
    first_cell.write_text(json.dumps(bad_payload), encoding="utf-8")
    bad_report = VALIDATOR.validate(cells, DESIGN_PATH, campaign_path, [], 24)
    assert bad_report["valid"] is False
    assert any("exempt_fraction_drawn" in err for err in bad_report["errors"])


def test_validator_accepts_retired_aliased_deddept_cells_and_rejects_drift(tmp_path):
    """PRRT_kwDOSl6Rac7JHPmd: DP-UNION-03 validator passes departmental DEDQUARTER/DEDDEPT replays."""
    catalog = json.loads(
        (REPO / "data/config/protocols_covid_dp_dedicated.json").read_text(encoding="utf-8"),
    )
    by_id = {p["protocol_id"]: p for p in catalog["protocols"]}
    deddept_mods = by_id["SOP-017-DEDDEPT"]["modifiers"]
    declared_frac = dict(deddept_mods["exempt_fraction"])
    declared_zones = sorted(deddept_mods["exempt_work_zones"])
    drawn_ok = {
        "Hotel_Steward": 91,
        "crew_galley": 63,
        "crew_engineering": 39,
        "crew_bridge": 15,
        "crew_medical": 25,
        "crew_general": 35,
    }

    cells = _write_gate_cells(tmp_path)
    for path in sorted(cells.rglob("cell_*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        payload["crew_window"] = {
            "exempt_fraction": declared_frac,
            "exempt_work_zones": declared_zones,
            "exempt_fraction_drawn": {"SOP-017-DEDQUARTER": dict(drawn_ok)},
            "at_activation": {
                "total_crew": 1045,
                "working_crew_count": sum(drawn_ok.values()),
                "confined_crew_count": 1045 - sum(drawn_ok.values()),
                "realized_exempt_share": sum(drawn_ok.values()) / 1045,
                "working_crew_by_posted_zone": {"Bridge": 15, "MainGalley": 63},
            },
        }
        path.write_text(json.dumps(payload), encoding="utf-8")

    campaign_path = _campaign_file(tmp_path)
    report = VALIDATOR.validate(cells, DESIGN_PATH, campaign_path, [], 24)
    assert report["valid"] is True
    assert report["errors"] == []

    first_cell = sorted(cells.rglob("cell_*.json"))[0]
    bad_payload = json.loads(first_cell.read_text(encoding="utf-8"))
    bad_payload["crew_window"]["exempt_fraction_drawn"]["SOP-017-DEDQUARTER"]["crew_medical"] = 0
    first_cell.write_text(json.dumps(bad_payload), encoding="utf-8")
    bad_report = VALIDATOR.validate(cells, DESIGN_PATH, campaign_path, [], 24)
    assert bad_report["valid"] is False
    assert any("exempt_fraction_drawn" in err for err in bad_report["errors"])

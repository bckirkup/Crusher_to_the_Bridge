"""Tests for COVID Iter 1.2 zero-sim onset-linkage crosswalk and Regime 1.3 clinical_only bridge."""

from __future__ import annotations

import copy
import importlib
import importlib.machinery
import importlib.util
import json
from collections.abc import Mapping
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from campaigns.covid.dp_union_04.runner import preassigned_kagoshima_stratum_for_seed
from campaigns.covid.iteration12_paired_exploratory_v1.onset_linkage_crosswalk import (
    CROSSWALK_SCHEMA,
    reduce_iteration12_onset_crosswalk,
    reduce_scored_onset_crosswalk,
    score_cell_onset_linkage,
    score_directory_onset_crosswalk,
)
from campaigns.covid.regime1_exploratory_v1.execution_audit import (
    campaign_execution_pin_errors,
    canonical_args_sha256,
)
from campaigns.covid.regime13_clinical_only_bridge_v1 import (
    BLOCK_SPECS,
    CAMPAIGN_ID,
    CANARY_BLOCK_ID,
    LOCKED_DISEMBARKATION,
    LOCKED_SOP_END_DAY,
    LOCKED_SUBCLINICAL_PREDICATE_MODE,
    N_PAIRED_SEEDS,
    PRODUCTION_NUM_EPOCHS,
    SEED_BASE,
    THETA_GRID,
)
from campaigns.covid.regime13_clinical_only_bridge_v1.entry import build_argv
from campaigns.covid.regime13_clinical_only_bridge_v1.readout import (
    main as readout_main,
)
from campaigns.covid.regime13_clinical_only_bridge_v1.readout import (
    reduce_regime13_directory,
)
from campaigns.covid.regime13_clinical_only_bridge_v1.runner import (
    DEFAULT_REGIME13_DESIGN_REL,
    load_regime13_design,
    regime13_design_sha256,
    resolve_regime13_block_spec,
    run_regime13_covid_cell,
    validate_regime13_design_constants,
    write_regime13_cell_payload,
)
from campaigns.covid.regime13_clinical_only_bridge_v1.validate import (
    DEFAULT_REGIME13_CAMPAIGN_REL,
    load_regime13_campaign,
    validate_directory,
    validate_static_campaign_contract,
)
from crusher_labs.onset_record_linkage import ONSET_RECORD_LINKAGE_SCHEMA

REPO_ROOT = Path(__file__).resolve().parents[1]
_PINNED_DIGEST = "sha256:" + "a" * 64
_PINNED_GIT_SHA = "b" * 40
_PINNED_TREE_SHA = "c" * 64


def _load_campaign_launcher() -> Any:
    path = REPO_ROOT / "scripts" / "campaign"
    loader = importlib.machinery.SourceFileLoader("campaign_launcher_r13_test", str(path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def _synthetic_cell(
    *,
    block_id: str,
    seed: int,
    op_t4: float,
    positive_rows: list[dict[str, Any]],
    aboard_acquisitions: int = 12,
) -> dict[str, Any]:
    """Build an archived-shape cell using ``seed_ring.aboard_window_acquisitions``."""
    return {
        "block_id": block_id,
        "biology_seed": seed,
        "seed_ring": {"aboard_window_acquisitions": aboard_acquisitions},
        "mizumoto_day31_t4": {"asymptomatic_share": op_t4},
        "onset_record_linkage": {
            "schema": ONSET_RECORD_LINKAGE_SCHEMA,
            "pathogen_id": "sars_cov2_resp",
            "records": [],
            "positive_specimen_rows": positive_rows,
            "positive_specimen_hosts": [],
        },
    }


def _sample_linkage_rows(*, all_no_onset: bool) -> list[dict[str, Any]]:
    return [
        {
            "agent_id": 1,
            "pathogen_id": "sars_cov2_resp",
            "role": "passenger",
            "specimen_epoch": 500,
            "specimen_day": 20,
            "wave": "pre_wave",
            "dated_onset_recorded_before_specimen_epoch": not all_no_onset,
            "dated_onset_recorded_on_or_before_specimen_epoch": not all_no_onset,
            "dated_onset_occurred_on_or_before_specimen_epoch": True,
        },
        {
            "agent_id": 2,
            "pathogen_id": "sars_cov2_resp",
            "role": "crew",
            "specimen_epoch": 520,
            "specimen_day": 21,
            "wave": "pre_wave",
            "dated_onset_recorded_before_specimen_epoch": False,
            "dated_onset_recorded_on_or_before_specimen_epoch": not all_no_onset,
            "dated_onset_occurred_on_or_before_specimen_epoch": not all_no_onset,
        },
    ]


def _write_pinned_campaign(tmp_path: Path) -> tuple[Path, dict[str, Any]]:
    pinned = copy.deepcopy(load_regime13_campaign(DEFAULT_REGIME13_CAMPAIGN_REL))
    pinned["image_digest"] = _PINNED_DIGEST
    pinned["engine_git_sha"] = _PINNED_GIT_SHA
    pinned["engine_tree_sha256"] = _PINNED_TREE_SHA
    pinned_path = tmp_path / "campaign.pinned.json"
    pinned_path.write_text(json.dumps(pinned, indent=2) + "\n", encoding="utf-8")
    return pinned_path, pinned


def _make_pinned_production_cell(
    base_payload: Mapping[str, Any],
    *,
    pinned: Mapping[str, Any],
    block_id: str,
    seed: int,
    pre_day16_infections: int,
) -> dict[str, Any]:
    cell = copy.deepcopy(dict(base_payload))
    cell["block_id"] = block_id
    cell["biology_seed"] = seed
    cell["num_epochs"] = PRODUCTION_NUM_EPOCHS
    cell["infections_before_quarantine"] = pre_day16_infections
    cell["aboard_total"] = 3711
    cell["infections_total"] = pre_day16_infections + 150
    cell["seed_ring"] = {
        **(cell.get("seed_ring") if isinstance(cell.get("seed_ring"), dict) else {}),
        "aboard_window_acquisitions": 14 + (seed % 5),
    }
    cell.setdefault("cell", {}).update({
        "block_id": block_id,
        "seed": seed,
        "biology_seed": seed,
    })
    cell["regime13_design_sha256"] = regime13_design_sha256(DEFAULT_REGIME13_DESIGN_REL)
    block_args = dict((pinned["blocks"][block_id]).get("args") or {})
    cell["execution_provenance"] = {
        "campaign_image_digest": _PINNED_DIGEST,
        "engine_git_sha": _PINNED_GIT_SHA,
        "engine_tree_sha256": _PINNED_TREE_SHA,
        "completed_at_utc": "2026-12-31T16:00:00Z",
        "entrypoint": {
            "block_args_sha256": canonical_args_sha256(block_args),
        },
        "batch": {
            "job_id": f"job-{block_id}-{seed}",
            "job_queue": pinned["queue"],
        },
    }
    return cell


def test_iter12_onset_linkage_crosswalk_scores_seed_ring_founders_and_streams(tmp_path: Path) -> None:
    legacy_rows = _sample_linkage_rows(all_no_onset=False)
    clin_rows = _sample_linkage_rows(all_no_onset=True)
    cells_by_block = {
        "subclin_legacy_empirical_t2320": [
            _synthetic_cell(
                block_id="subclin_legacy_empirical_t2320",
                seed=20610101,
                op_t4=0.42,
                positive_rows=legacy_rows,
                aboard_acquisitions=12,
            ),
            _synthetic_cell(
                block_id="subclin_legacy_empirical_t2320",
                seed=20610102,
                op_t4=0.10,
                positive_rows=legacy_rows,
                aboard_acquisitions=3,
            ),
        ],
        "subclin_clinical_only_empirical_t2320": [
            _synthetic_cell(
                block_id="subclin_clinical_only_empirical_t2320",
                seed=20610101,
                op_t4=0.30,
                positive_rows=clin_rows,
                aboard_acquisitions=15,
            ),
        ],
    }
    report = reduce_iteration12_onset_crosswalk(cells_by_block, through_day=31)
    assert report["schema"] == CROSSWALK_SCHEMA
    assert report["zero_new_simulations"] is True
    assert report["firewall"]["theta_selection_performed"] is False
    assert report["firewall"]["mizumoto_day31_t4_contract_unchanged"] is True
    assert report["firewall"]["gm_blind_val_02_sealed"] is True

    # seed_ring.aboard_window_acquisitions >= 10 must classify archived founder cells.
    assert report["blocks"]["subclin_legacy_empirical_t2320"]["all_cells"]["cells"] == 2
    assert report["blocks"]["subclin_legacy_empirical_t2320"]["founders_only"]["cells"] == 1
    contrast = report["paired_contrasts"]["subclinical_predicate_mode"]
    assert contrast["paired_founder_seeds"] == 1
    assert contrast["operational_mizumoto_day31_t4_delta"]["median"] == pytest.approx(-0.12)
    strict_delta = contrast["recorded_onset_variant_deltas"][
        "ship_record_strict_pre_specimen_epoch"
    ]["distinct_host_first_positive"]["median"]
    assert strict_delta == pytest.approx(0.5)

    # Streaming directory scorer must reproduce the exact same reduced report without retaining raw cells.
    for block_id, rows in cells_by_block.items():
        bdir = tmp_path / block_id
        bdir.mkdir(parents=True, exist_ok=True)
        for row in rows:
            (bdir / f"cell_{block_id}_{row['biology_seed']}.json").write_text(
                json.dumps(row), encoding="utf-8",
            )
    streamed = score_directory_onset_crosswalk(tmp_path, through_day=31)
    assert set(streamed) == set(cells_by_block)
    for rows in streamed.values():
        for row in rows:
            assert "onset_record_linkage" not in row
    streamed_report = reduce_scored_onset_crosswalk(
        streamed,
        campaign_id=report["campaign_id"],
        pairings={
            "subclinical_predicate_mode": {
                "reference": "subclin_legacy_empirical_t2320",
                "treatment": "subclin_clinical_only_empirical_t2320",
                "direction": "clinical_only_minus_legacy",
            },
        },
        through_day=31,
    )
    assert streamed_report["paired_contrasts"]["subclinical_predicate_mode"][
        "paired_founder_seeds"
    ] == 1


def test_iter12_onset_linkage_crosswalk_fails_closed_when_linkage_missing() -> None:
    with pytest.raises(ValueError, match="onset_record_linkage"):
        score_cell_onset_linkage({"block_id": "x", "biology_seed": 1})


def test_regime13_design_and_campaign_contracts_and_fail_closed_locks() -> None:
    design = load_regime13_design(DEFAULT_REGIME13_DESIGN_REL)
    campaign = load_regime13_campaign(DEFAULT_REGIME13_CAMPAIGN_REL)
    validate_regime13_design_constants(design)
    assert validate_static_campaign_contract(campaign, design, require_pinned=False) == []

    assert validate_static_campaign_contract(campaign, design, require_pinned=True) == []
    assert campaign_execution_pin_errors(campaign) == []

    unpinned_campaign = copy.deepcopy(campaign)
    unpinned_campaign["image_digest"] = None
    unpinned_campaign["engine_git_sha"] = None
    unpinned_campaign["engine_tree_sha256"] = None
    assert validate_static_campaign_contract(unpinned_campaign, design, require_pinned=True)

    assert tuple(design["theta_grid"]) == THETA_GRID
    assert len(BLOCK_SPECS) == 3
    total_cells = sum(len(b["seeds"]) for b in campaign["blocks"].values())
    assert total_cells == 3 * N_PAIRED_SEEDS == 480
    assert campaign["lifecycle_status"] == "executed_matrix_complete"
    assert campaign["status"] == "completed"
    assert campaign["image_digest"] is not None
    assert campaign["engine_git_sha"] is not None
    assert campaign["engine_tree_sha256"] is not None
    assert campaign["firewall"]["gm_blind_val_02_sealed"] is True
    assert campaign["firewall"]["theta_selection_performed"] is False
    assert campaign["firewall"]["held_out_targets_excluded"] is True

    # Exact 80 ashore / 80 aboard Kagoshima balance in every block.
    strata = [
        preassigned_kagoshima_stratum_for_seed(s, seed_base=SEED_BASE)
        for s in BLOCK_SPECS[CANARY_BLOCK_ID]["seeds"]
    ]
    assert strata.count("ashore") == 80
    assert strata.count("aboard") == 80

    # Legacy subclinical predicate mode must fail closed in both entry and runner.
    bad_block = copy.deepcopy(campaign["blocks"][CANARY_BLOCK_ID])
    bad_block["args"]["subclinical_predicate_mode"] = "legacy"
    with pytest.raises(ValueError, match="clinical_only"):
        build_argv(SimpleNamespace(block=CANARY_BLOCK_ID, epochs=None), bad_block, SEED_BASE, Path("/tmp"))

    bad_design = copy.deepcopy(design)
    bad_design["blocks"][CANARY_BLOCK_ID]["subclinical_predicate_mode"] = "legacy"
    with pytest.raises(ValueError, match="clinical_only"):
        resolve_regime13_block_spec(CANARY_BLOCK_ID, SEED_BASE, design=bad_design)


def test_regime13_smoke_flat_readout_and_crosswalk_pairings(tmp_path: Path) -> None:
    out_root = tmp_path / "regime13_smoke"
    low_block = "clinical_only_end34_disembark_t1944"
    mid_block = "clinical_only_end34_disembark_t2320"
    for block_id, all_no_onset, pos_cnt, sym_cnt in (
        (low_block, False, 10, 6),
        (mid_block, True, 10, 7),
    ):
        payload = run_regime13_covid_cell(block_id, SEED_BASE, num_epochs=4)
        assert payload["campaign_id"] == CAMPAIGN_ID
        assert payload["block_id"] == block_id
        assert payload["onset_record_linkage"]["schema"] == ONSET_RECORD_LINKAGE_SCHEMA
        assert "recorded_onset_t4_crosswalk_day31" in payload
        witness = payload["regime1_witness"]
        assert witness["realized_arm_controls"]["subclinical_predicate_mode"] == LOCKED_SUBCLINICAL_PREDICATE_MODE
        assert witness["disembarkation_schedule"]["sop017_deddept_end_day"] == LOCKED_SOP_END_DAY
        assert bool(witness["realized_disembarkation_armed"]) is LOCKED_DISEMBARKATION
        # Elevate the short-epoch smoke cell into founder territory so readout exercises t4_founder_share
        # and Regime 1.3's own paired theta crosswalk contrasts end-to-end.
        payload["seed_ring"] = {
            **(payload.get("seed_ring") if isinstance(payload.get("seed_ring"), dict) else {}),
            "aboard_window_acquisitions": 14,
        }
        payload["mizumoto_day31_t4"] = {
            "through_day": 31,
            "crew_wave_excluded": True,
            "positive_specimens": pos_cnt,
            "currently_symptomatic": sym_cnt,
            "asymptomatic_share": (pos_cnt - sym_cnt) / pos_cnt,
        }
        payload["onset_record_linkage"]["positive_specimen_rows"] = _sample_linkage_rows(
            all_no_onset=all_no_onset,
        )
        target = write_regime13_cell_payload(payload, out_root, block_id, SEED_BASE)
        assert target.is_file()

    val = validate_directory(out_root, mode="smoke", allow_short_epochs=True, require_pinned=False)
    assert val["valid"] is True, val["errors"]
    assert val["cells_present"] == 2

    readout = reduce_regime13_directory(
        out_root, validation_mode="smoke", allow_short_epochs=True, require_pinned=False,
    )
    assert readout["validation"]["valid"] is True
    assert readout["firewall"]["theta_selection_performed"] is False
    assert readout["firewall"]["mizumoto_day31_t4_contract_unchanged"] is True
    assert readout["firewall"]["gm_blind_val_02_sealed"] is True

    # Founder metrics must resolve t4_founder_share (no KeyError on day31_t4_asymptomatic_share).
    assert readout["blocks"][low_block]["founders"] == 1
    assert readout["blocks"][mid_block]["founders"] == 1
    assert readout["blocks"][low_block]["founder_metrics"]["t4_founder_share"]["median"] == pytest.approx(0.4)
    assert readout["blocks"][mid_block]["founder_metrics"]["t4_founder_share"]["median"] == pytest.approx(0.3)
    assert readout["paired_theta_slopes"]["low_to_mid"]["shared_founder_seeds"] == 1
    assert readout["paired_theta_slopes"]["low_to_mid"]["endpoints"]["t4_founder_share"][
        "median"
    ] == pytest.approx(-0.1)

    # Diagnostic crosswalk must use Regime 1.3's campaign_id and THETA_SLOPE_PAIRINGS.
    crosswalk = readout["diagnostic_onset_linkage_crosswalk"]
    assert crosswalk is not None
    assert crosswalk["campaign_id"] == CAMPAIGN_ID
    assert "low_to_mid" in crosswalk["paired_contrasts"]
    assert crosswalk["paired_contrasts"]["low_to_mid"]["paired_founder_seeds"] == 1
    assert crosswalk["paired_contrasts"]["low_to_mid"]["operational_mizumoto_day31_t4_delta"][
        "median"
    ] == pytest.approx(-0.1)

    cli_out = tmp_path / "smoke_readout.json"
    cli_rc = readout_main([
        "--cells-dir",
        str(out_root),
        "--out",
        str(cli_out),
        "--smoke-sample",
    ])
    assert cli_rc == 0
    cli_report = json.loads(cli_out.read_text(encoding="utf-8"))
    assert cli_report["validation"]["validation_mode"] == "smoke"
    assert cli_report["validation"]["valid"] is True


def test_regime13_smoke_sample_cli_fails_closed_without_valid_cells(tmp_path: Path) -> None:
    empty_dir = tmp_path / "empty_cells"
    empty_dir.mkdir()
    out = tmp_path / "empty_smoke_readout.json"
    rc = readout_main([
        "--cells-dir",
        str(empty_dir),
        "--out",
        str(out),
        "--smoke-sample",
    ])
    assert rc == 1
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["validation"]["valid"] is False
    assert "no valid Regime 1.3 cell JSONs found" in report["validation"]["errors"]


def test_regime13_validator_cli_omitted_mode_defers_pin_derivation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    validate_module = importlib.import_module(
        "campaigns.covid.regime13_clinical_only_bridge_v1.validate",
    )
    captured: list[dict[str, Any]] = []

    def fake_validate_directory(_input_dir: Path, **kwargs: Any) -> dict[str, Any]:
        captured.append(kwargs)
        return {"valid": True}

    monkeypatch.setattr(validate_module, "validate_directory", fake_validate_directory)
    base_args = ["--input-dir", str(tmp_path), "--out", str(tmp_path / "receipt.json")]

    assert validate_module.main(base_args) == 0
    assert captured[-1]["mode"] == "scientific_canary"
    assert captured[-1]["require_pinned"] is None

    assert validate_module.main([*base_args, "--allow-short-epochs"]) == 0
    assert captured[-1]["mode"] is None
    assert captured[-1]["require_pinned"] is None

    assert validate_module.main([*base_args, "--mode", "full_production"]) == 0
    assert captured[-1]["mode"] == "full_production"

    assert validate_module.main([*base_args, "--no-require-pinned"]) == 0
    assert captured[-1]["require_pinned"] is False


def test_regime13_validator_receipts_completeness_and_pinned_provenance(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    base_payload = run_regime13_covid_cell(CANARY_BLOCK_ID, SEED_BASE, num_epochs=2)
    pinned_path, pinned = _write_pinned_campaign(tmp_path)
    launcher = _load_campaign_launcher()
    monkeypatch.setattr(launcher, "_cli_input_roots", lambda: (str(tmp_path), str(REPO_ROOT)))

    # 1. Operational mode (1 authorized index-0 cell) passes validator & launcher canary receipt check.
    op_dir = tmp_path / "op_cells"
    op_cell = _make_pinned_production_cell(
        base_payload, pinned=pinned, block_id=CANARY_BLOCK_ID, seed=SEED_BASE, pre_day16_infections=500,
    )
    write_regime13_cell_payload(op_cell, op_dir / CANARY_BLOCK_ID, CANARY_BLOCK_ID, SEED_BASE)
    op_receipt = validate_directory(op_dir, campaign_path=pinned_path, mode="operational")
    assert op_receipt["valid"] is True, op_receipt["errors"]
    assert op_receipt["cells_present"] == 1
    assert op_receipt["canary_cells_validated"] == 1
    assert op_receipt["campaign_image_digest"] == _PINNED_DIGEST
    assert op_receipt["campaign_engine_tree_sha256"] == _PINNED_TREE_SHA
    op_receipt_path = tmp_path / "op_receipt.json"
    op_receipt_path.write_text(json.dumps(op_receipt, indent=2) + "\n", encoding="utf-8")
    launcher._validate_canary_receipt(
        str(op_receipt_path),
        pinned,
        pinned["queue"],
        min_canary_cells=1,
        require_nondegenerate=False,
        block_name=CANARY_BLOCK_ID,
        block=pinned["blocks"][CANARY_BLOCK_ID],
    )

    # 2. Scientific canary mode (exact 20 seeds) passes validator & launcher 20-cell receipt gate.
    canary_dir = tmp_path / "canary_cells"
    for idx in range(20):
        seed = SEED_BASE + idx
        cell = _make_pinned_production_cell(
            base_payload,
            pinned=pinned,
            block_id=CANARY_BLOCK_ID,
            seed=seed,
            pre_day16_infections=450 + idx * 5,
        )
        write_regime13_cell_payload(cell, canary_dir / CANARY_BLOCK_ID, CANARY_BLOCK_ID, seed)
    canary_receipt = validate_directory(
        canary_dir, campaign_path=pinned_path, mode="scientific_canary",
    )
    assert canary_receipt["valid"] is True, canary_receipt["errors"]
    assert canary_receipt["cells_present"] == 20
    assert canary_receipt["canary_cells_validated"] == 20
    assert canary_receipt["canary_nondegenerate"] is True
    canary_receipt_path = tmp_path / "canary_receipt.json"
    canary_receipt_path.write_text(json.dumps(canary_receipt, indent=2) + "\n", encoding="utf-8")
    launcher._validate_canary_receipt(
        str(canary_receipt_path),
        pinned,
        pinned["queue"],
        min_canary_cells=20,
        require_nondegenerate=True,
        block_name=CANARY_BLOCK_ID,
        block=pinned["blocks"][CANARY_BLOCK_ID],
    )

    # 3. Partial production matrix (20 of 480 cells) MUST fail full_production completeness.
    partial_full = validate_directory(
        canary_dir, campaign_path=pinned_path, mode="full_production",
    )
    assert partial_full["valid"] is False
    assert any("missing/invalid cells" in err for err in partial_full["errors"])

    # 4. Stale image digest or mismatched regime13_design_sha256 MUST fail pinned validation.
    stale_dir = tmp_path / "stale_cells"
    stale_cell = copy.deepcopy(op_cell)
    stale_cell["execution_provenance"]["campaign_image_digest"] = "sha256:" + "f" * 64
    stale_cell["regime13_design_sha256"] = "0" * 64
    write_regime13_cell_payload(stale_cell, stale_dir / CANARY_BLOCK_ID, CANARY_BLOCK_ID, SEED_BASE)
    stale_receipt = validate_directory(stale_dir, campaign_path=pinned_path, mode="operational")
    assert stale_receipt["valid"] is False
    assert any("campaign image digest" in err for err in stale_receipt["errors"])
    assert any("regime13_design_sha256 mismatch" in err for err in stale_receipt["errors"])

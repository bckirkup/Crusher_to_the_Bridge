"""Tests for COVID Regime 1.4 clean-air 5-theta bridge campaign specification."""

from __future__ import annotations

import copy
import importlib
import importlib.machinery
import importlib.util
import io
import json
from collections.abc import Mapping
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from campaigns.covid.dp_union_04.runner import preassigned_kagoshima_stratum_for_seed
from campaigns.covid.regime1_exploratory_v1.execution_audit import (
    campaign_execution_pin_errors,
    canonical_args_sha256,
)
from campaigns.covid.regime14_clean_air_bridge_v1 import (
    BLOCK_SPECS,
    CAMPAIGN_ID,
    CANARY_BLOCK_ID,
    CANARY_SEED_COUNT,
    CANARY_THETA,
    LOCKED_DISEMBARKATION,
    LOCKED_PUHACH_VIABLE_EXPONENT,
    LOCKED_SOP_END_DAY,
    LOCKED_SUBCLINICAL_PREDICATE_MODE,
    LOCKED_WITHIN_HOST_CORRELATION,
    N_PAIRED_SEEDS,
    PRODUCTION_NUM_EPOCHS,
    SEED_BASE,
    THETA_GRID,
    execution_evidence,
)
from campaigns.covid.regime14_clean_air_bridge_v1.entry import build_argv
from campaigns.covid.regime14_clean_air_bridge_v1.readout import (
    READOUT_SCHEMA,
    evaluate_core_feasibility,
    reduce_regime14_directory,
)
from campaigns.covid.regime14_clean_air_bridge_v1.readout import (
    main as readout_main,
)
from campaigns.covid.regime14_clean_air_bridge_v1.runner import (
    DEFAULT_REGIME14_DESIGN_REL,
    build_regime14_covid_run_spec,
    load_regime14_design,
    regime14_design_sha256,
    resolve_regime14_block_spec,
    run_regime14_covid_cell,
    validate_regime14_design_constants,
    write_regime14_cell_payload,
)
from campaigns.covid.regime14_clean_air_bridge_v1.validate import (
    DEFAULT_REGIME14_CAMPAIGN_REL,
    load_regime14_campaign,
    validate_cell_payload,
    validate_directory,
    validate_static_campaign_contract,
)
from deploy.aws import campaign_entrypoint as aws_ep
from simulation_utils.launch_gate.tier1_manifest import run_tier1_manifest_gate
from simulation_utils.launch_gate.tier2_preflight import run_tier2_preflight_gate
from simulation_utils.launch_gate.tier3_dryrun import validate_multiday_canary_receipt
from simulation_utils.launch_gate.tier15_anticheat import run_tier15_anticheat_gate

REPO_ROOT = Path(__file__).resolve().parents[1]
_SYNTH_DIGEST = "sha256:" + "a" * 64
_SYNTH_GIT_SHA = "b" * 40
_SYNTH_TREE_SHA = "c" * 64


def _load_campaign_launcher() -> Any:
    path = REPO_ROOT / "scripts" / "campaign"
    loader = importlib.machinery.SourceFileLoader("campaign_launcher_r14_test", str(path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def _write_pinned_campaign(tmp_path: Path) -> tuple[Path, dict[str, Any]]:
    pinned = copy.deepcopy(load_regime14_campaign(DEFAULT_REGIME14_CAMPAIGN_REL))
    pinned["image_tag"] = "regime14-clean-air-test-pin"
    pinned["image_digest"] = _SYNTH_DIGEST
    pinned["engine_git_sha"] = _SYNTH_GIT_SHA
    pinned["engine_tree_sha256"] = _SYNTH_TREE_SHA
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
    founder: bool = True,
    before_share: float = 0.173,
    during_passenger: float = 240.0,
    capture_serial_icc: float = 0.78,
    ignition_day: float = 6.5,
) -> dict[str, Any]:
    cell = copy.deepcopy(dict(base_payload))
    cell["block_id"] = block_id
    cell["biology_seed"] = seed
    cell["num_epochs"] = PRODUCTION_NUM_EPOCHS
    cell["infections_before_quarantine"] = pre_day16_infections
    cell["aboard_total"] = 3711
    cell["infections_total"] = pre_day16_infections + (240 if founder else 0)
    cell["is_founder"] = founder
    cell["before_share"] = before_share if founder else None
    cell["during_passenger"] = during_passenger if founder else 0.0
    cell["capture_serial_icc"] = capture_serial_icc if founder else None
    cell["ignition_day"] = ignition_day if founder else None
    cell["observables"] = {
        **(cell.get("observables") if isinstance(cell.get("observables"), dict) else {}),
        "before_share": before_share if founder else None,
        "during_passenger": during_passenger if founder else 0.0,
        "capture_serial_icc": capture_serial_icc if founder else None,
        "ignition_day": ignition_day if founder else None,
    }
    cell["seed_ring"] = {
        **(cell.get("seed_ring") if isinstance(cell.get("seed_ring"), dict) else {}),
        "aboard_window_acquisitions": (14 + (seed % 5)) if founder else 2,
    }
    cell.setdefault("cell", {}).update({
        "block_id": block_id,
        "seed": seed,
        "biology_seed": seed,
    })
    dsha = regime14_design_sha256(DEFAULT_REGIME14_DESIGN_REL)
    cell["design_sha256"] = dsha
    cell["regime14_design_sha256"] = dsha
    block_args = dict((pinned["blocks"][block_id]).get("args") or {})
    cell["execution_provenance"] = {
        "campaign_image_digest": _SYNTH_DIGEST,
        "engine_git_sha": _SYNTH_GIT_SHA,
        "engine_tree_sha256": _SYNTH_TREE_SHA,
        "runtime_tree_sha256": _SYNTH_TREE_SHA,
        "design_sha256": dsha,
        "completed_at_utc": "2027-01-01T12:00:00Z",
        "entrypoint": {
            "block_args_sha256": canonical_args_sha256(block_args),
        },
        "batch": {
            "job_id": f"job-{block_id}-{seed}",
            "job_queue": pinned["queue"],
        },
    }
    return cell


def _sample_specimen_log() -> list[dict[str, Any]]:
    return [
        {
            "agent_id": 100 + i,
            "role": "passenger",
            "day": 25,
            "epoch": 600,
            "positive": True,
            "wave": "passenger_sweep",
            "currently_symptomatic_at_specimen": False,
            "ever_symptomatic_by_specimen": False,
            "subclinical_at_specimen": (i < 4),
        }
        for i in range(8)
    ] + [
        {
            "agent_id": 200 + i,
            "role": "passenger",
            "day": 25,
            "epoch": 600,
            "positive": True,
            "wave": "passenger_sweep",
            "currently_symptomatic_at_specimen": True,
            "ever_symptomatic_by_specimen": True,
            "subclinical_at_specimen": False,
        }
        for i in range(12)
    ] + [
        {
            "agent_id": 300 + i,
            "role": "crew",
            "day": 28,
            "epoch": 672,
            "positive": True,
            "wave": "crew_sweep",
            "currently_symptomatic_at_specimen": False,
            "ever_symptomatic_by_specimen": False,
            "subclinical_at_specimen": (i == 0),
        }
        for i in range(2)
    ] + [
        {
            "agent_id": 400 + i,
            "role": "crew",
            "day": 28,
            "epoch": 672,
            "positive": True,
            "wave": "crew_sweep",
            "currently_symptomatic_at_specimen": True,
            "ever_symptomatic_by_specimen": True,
            "subclinical_at_specimen": False,
        }
        for i in range(6)
    ]


def test_regime14_design_campaign_contracts_5_rungs_and_terminal_execution_locks() -> None:
    design = load_regime14_design(DEFAULT_REGIME14_DESIGN_REL)
    campaign = load_regime14_campaign(DEFAULT_REGIME14_CAMPAIGN_REL)
    validate_regime14_design_constants(design)

    # The measured terminal manifest is fully pinned and passes static validation.
    assert validate_static_campaign_contract(campaign, design, require_pinned=False) == []
    assert validate_static_campaign_contract(campaign, design, require_pinned=True) == []
    assert campaign_execution_pin_errors(campaign) == []

    # 5-rung CRN bracket x N=160 = 800 designed cells; execution stopped at the scientific gate.
    assert tuple(design["theta_grid"]) == THETA_GRID == (1944.0, 2130.0, 2320.0, 2550.0, 2768.0)
    assert len(BLOCK_SPECS) == 5
    total_cells = sum(len(b["seeds"]) for b in campaign["blocks"].values())
    assert total_cells == 5 * N_PAIRED_SEEDS == 800
    assert campaign["lifecycle_status"] == "executed_scientific_canary_gate_failed_no_production"
    assert campaign["status"] == "scientific_canary_gate_failed_no_production"
    assert campaign["image_tag"] == "wave2-8fbb0675"
    assert campaign["image_digest"] == "sha256:4d17639be37bc1eae229e2516b103593c7dab96911327b7ff2586d43cabc7737"
    assert campaign["engine_git_sha"] == "8fbb06755382d4aac0dd5c38d918b6f8bf09a740"
    assert campaign["engine_tree_sha256"] == "256c3a98347a3659c32b47950c9b414232c5e62b65f1f22e404e360c3b647c12"
    assert campaign["execution_lock"]["production_fanout_authorized"] is False
    assert CANARY_BLOCK_ID == "clean_air_end34_disembark_t2130"
    assert CANARY_THETA == pytest.approx(2130.0)
    assert campaign["canary"]["block"] == CANARY_BLOCK_ID
    assert campaign["canary"]["seeds"] == CANARY_SEED_COUNT
    assert campaign["execution_lock"]["authorized_canary_arrays"] == {CANARY_BLOCK_ID: [CANARY_SEED_COUNT]}
    assert campaign["blocks"][CANARY_BLOCK_ID]["prereceipt_canary_sizes"] == [CANARY_SEED_COUNT]
    assert campaign["blocks"]["clean_air_end34_disembark_t2320"]["prereceipt_canary_sizes"] == []
    # Terminal measured campaigns cannot be rerendered or resubmitted in place.
    launcher = _load_campaign_launcher()
    with pytest.raises(SystemExit, match="terminal lifecycle status"):
        launcher._enforce_campaign_submittable(campaign)
    separator, digest = launcher._resolve_pinned_image(campaign)
    assert separator == "@"
    assert digest == "sha256:4d17639be37bc1eae229e2516b103593c7dab96911327b7ff2586d43cabc7737"
    launcher._enforce_required_source_pins(campaign)
    # Historical PR #1684 operational receipts remain preserved untouched, and the active
    # re-execution S3 prefix does not reuse any key from the historical census.
    receipts_dir = REPO_ROOT / "campaigns/covid/regime14_clean_air_bridge_v1/receipts"
    assert (receipts_dir / "operational_gate_summary.json").is_file()
    assert (receipts_dir / "operational_clean_air_end34_disembark_t2320_validation.json").is_file()
    historical_census = json.loads(
        (receipts_dir / "operational_s3_census.json").read_text(encoding="utf-8"),
    )
    historical_keys = {str(obj["key"]) for obj in historical_census["objects"]}
    active_prefix = str(campaign["s3_prefix"])
    assert active_prefix != str(historical_census["prefix"])
    for block_id, bspec in campaign["blocks"].items():
        first_seed = int(bspec["seeds"][0])
        artifact = str(bspec["artifact"]).format(seed=first_seed)
        planned_key = f"{active_prefix}{block_id}/{artifact}"
        assert planned_key not in historical_keys
    assert campaign["firewall"]["gm_blind_val_02_sealed"] is True
    assert campaign["firewall"]["theta_selection_performed"] is False
    assert campaign["firewall"]["mizumoto_day31_t4_contract_unchanged"] is True
    assert campaign["firewall"]["held_out_targets_excluded"] is True

    # Disjoint fresh seed pool (20630101..20630260), exact 80/80 Kagoshima balance per block,
    # and exact 10/10 balance in the 20-seed scientific canary.
    assert SEED_BASE == 20630101
    for block_id, bspec in BLOCK_SPECS.items():
        strata = [
            preassigned_kagoshima_stratum_for_seed(s, seed_base=SEED_BASE)
            for s in bspec["seeds"]
        ]
        assert strata.count("ashore") == 80, block_id
        assert strata.count("aboard") == 80, block_id
    canary_strata = [
        preassigned_kagoshima_stratum_for_seed(s, seed_base=SEED_BASE)
        for s in BLOCK_SPECS[CANARY_BLOCK_ID]["seeds"][:CANARY_SEED_COUNT]
    ]
    assert canary_strata.count("ashore") == 10
    assert canary_strata.count("aboard") == 10

    # Legacy subclinical_predicate_mode and retired Pass-1 levers fail closed.
    bad_block = copy.deepcopy(campaign["blocks"][CANARY_BLOCK_ID])
    bad_block["args"]["subclinical_predicate_mode"] = "legacy"
    with pytest.raises(ValueError, match="clinical_only"):
        build_argv(
            SimpleNamespace(block=CANARY_BLOCK_ID, epochs=None),
            bad_block,
            SEED_BASE,
            Path("/tmp"),
        )

    bad_design = copy.deepcopy(design)
    bad_design["blocks"][CANARY_BLOCK_ID]["subclinical_predicate_mode"] = "legacy"
    with pytest.raises(ValueError, match="clinical_only"):
        resolve_regime14_block_spec(CANARY_BLOCK_ID, SEED_BASE, design=bad_design)

    bad_pass1 = copy.deepcopy(design)
    bad_pass1["blocks"][CANARY_BLOCK_ID]["dp_pass1_never_swabbed_only"] = True
    with pytest.raises(ValueError, match="Forbidden Pass-1 lever"):
        resolve_regime14_block_spec(CANARY_BLOCK_ID, SEED_BASE, design=bad_pass1)


def test_regime14_reexec_scientific_gate_evidence_is_terminal_and_exact() -> None:
    receipts = REPO_ROOT / "campaigns/covid/regime14_clean_air_bridge_v1/receipts/reexec_20270101"
    validation = json.loads((receipts / "scientific_canary_validation.json").read_text(encoding="utf-8"))
    summary = json.loads((receipts / "scientific_gate_summary.json").read_text(encoding="utf-8"))
    audit = json.loads((receipts / "matrix_artifact_provenance_audit.json").read_text(encoding="utf-8"))
    census = json.loads((receipts / "matrix_s3_census.json").read_text(encoding="utf-8"))
    manifest = json.loads((receipts / "matrix_batch_execution_manifest.json").read_text(encoding="utf-8"))
    pins = json.loads((receipts / "execution_image_pins.json").read_text(encoding="utf-8"))
    submissions = json.loads((receipts / "execution_submissions.json").read_text(encoding="utf-8"))
    readout = json.loads((receipts / "scientific_canary_readout.json").read_text(encoding="utf-8"))

    assert validation["valid"] is False
    assert validation["errors"] == [
        "founder median pre-Day-16 attack rate 0.254648 >= 0.25 (ADV-152)",
        "founder pre-Day-16 saturation tail P(> 0.25 | founder) = 0.5556 (5/9) > 0.2 (ADV-152)",
    ]
    assert validation["cells_present"] == 20
    assert validation["canary_cells_validated"] == 20
    assert validation["canary_nondegenerate"] is True
    saturation = validation["block_founder_saturation"][CANARY_BLOCK_ID]
    assert saturation["n_founder"] == 9
    assert saturation["founder_median"] == pytest.approx(0.25464834276475345)
    assert saturation["founder_gt_025_count"] == 5
    assert saturation["founder_gt_025_prob"] == pytest.approx(5 / 9)

    assert summary["scientific_canary_submitted"] is True
    assert summary["production_submitted"] is False
    assert len(summary["scientific_canary"]["founder_seed_rows"]) == 9
    assert {row["stage"] for row in submissions} == {"operational_single_child", "scientific_canary"}
    assert not any(row["stage"] == "production_array" for row in submissions)

    assert manifest["totals"]["child_status_counts"] == {"SUCCEEDED": 25}
    assert manifest["totals"]["attempt_count"] == 25
    assert manifest["job_definition_image_readback"]["all_images_match_campaign_digest"] is True
    assert manifest["job_definition_image_readback"]["batch_job_definitions_match_reported_revisions"] is True
    assert manifest["job_definition_image_readback"]["missing_batch_job_definition_observations"] == []
    assert manifest["job_definition_image_readback"]["reported_revision_mismatches"] == []
    revision_observations = manifest["job_definition_image_readback"]["revision_observations"]
    assert {row["batch_jobdef_revision"] for row in revision_observations} == {6, 7, 8, 9, 10, 11}
    assert all(row["matches_reported_revision"] for row in revision_observations)
    assert audit["valid"] is True
    assert audit["errors"] == []
    assert audit["artifacts_present"] == 24
    assert audit["four_field_provenance_parity"] == {
        "fields": ["campaign_image_digest", "engine_git_sha", "runtime_tree_sha256", "design_sha256"],
        "cells_exact": 24,
        "cells_checked": 24,
        "all_exact": True,
    }
    assert audit["s3_local_size_parity"]["all_exact"] is True
    assert census["object_count"] == 24
    assert census["missing_expected_keys"] == []
    assert census["unexpected_keys"] == []
    assert pins["campaign_image"]["digest"] == validation["campaign_image_digest"]
    assert pins["campaign_image"]["engine_git_sha"] == validation["campaign_engine_git_sha"]
    assert pins["campaign_image"]["engine_tree_sha256"] == validation["campaign_engine_tree_sha256"]
    assert readout["validation"]["valid"] is False
    assert readout["blocks"] == {}


def test_regime14_run_spec_locks_wave1_track_b_controls() -> None:
    raw = build_regime14_covid_run_spec(CANARY_BLOCK_ID, SEED_BASE, num_epochs=4)
    cp = raw["campaign_parameters"]
    assert cp["campaign_id"] == CAMPAIGN_ID
    assert cp["subclinical_predicate_mode"] == LOCKED_SUBCLINICAL_PREDICATE_MODE
    assert cp["sop017_deddept_end_day"] == LOCKED_SOP_END_DAY
    assert cp["dp_feb19_21_disembarkation"] is LOCKED_DISEMBARKATION
    assert cp["occupancy_mode"] == "empirical_dp_variable"
    assert cp["within_host_correlation"] == pytest.approx(LOCKED_WITHIN_HOST_CORRELATION)
    assert cp["puhach_viable_exponent"] == pytest.approx(LOCKED_PUHACH_VIABLE_EXPONENT)


def test_regime14_smoke_readout_cycle10_t4_core_feasibility_and_gt(tmp_path: Path) -> None:
    out_root = tmp_path / "regime14_smoke"
    low_block = "clean_air_end34_disembark_t1944"
    mid_block = "clean_air_end34_disembark_t2320"
    for block_id, before_share, during_pax in (
        (low_block, 0.16, 220.0),
        (mid_block, 0.29, 140.0),  # fails frozen Core feasibility (before > 0.273, during < 150)
    ):
        payload = run_regime14_covid_cell(block_id, SEED_BASE, num_epochs=4)
        assert payload["campaign_id"] == CAMPAIGN_ID
        assert payload["block_id"] == block_id
        assert payload["design_sha256"] == regime14_design_sha256(DEFAULT_REGIME14_DESIGN_REL)
        assert payload["regime14_design_sha256"] == payload["design_sha256"]
        # Retired tautological onset crosswalk MUST NOT be emitted.
        assert "recorded_onset_t4_crosswalk_day31" not in payload
        witness = payload["regime1_witness"]
        assert (
            witness["realized_arm_controls"]["subclinical_predicate_mode"]
            == LOCKED_SUBCLINICAL_PREDICATE_MODE
        )
        assert witness["disembarkation_schedule"]["sop017_deddept_end_day"] == LOCKED_SOP_END_DAY
        assert bool(witness["realized_disembarkation_armed"]) is LOCKED_DISEMBARKATION
        em = witness["realized_emission_controls"]
        assert em["within_host_correlation"] == pytest.approx(LOCKED_WITHIN_HOST_CORRELATION)
        assert em["puhach_viable_exponent"] == pytest.approx(LOCKED_PUHACH_VIABLE_EXPONENT)
        # Forward GT telemetry must expose d0_5, d6_10, and gen_1 keys.
        fgt = payload["cohort_forward_generation_time"]
        assert "d0_5" in fgt["by_source_cohort"]
        assert "d6_10" in fgt["by_source_cohort"]
        assert "gen_1" in fgt["by_target_generation"]

        # Inject tautological crosswalk into a copy and confirm validator rejects it fail-closed.
        bad_payload = copy.deepcopy(payload)
        bad_payload["recorded_onset_t4_crosswalk_day31"] = {"variants": {}}
        bad_errs = validate_cell_payload(bad_payload, block_id=block_id, allow_short_epochs=True)
        assert any("recorded_onset_t4_crosswalk_day31" in e for e in bad_errs)

        # Preserve the real engine's schema-verified infection_truth, transmission_tree,
        # and specimen log; elevate scalar founder/Core metrics to exercise readout gates.
        payload["is_founder"] = True
        payload["seed_ring"] = {
            **(payload.get("seed_ring") if isinstance(payload.get("seed_ring"), dict) else {}),
            "aboard_window_acquisitions": 15,
        }
        payload["aboard_total"] = 3711
        payload["infections_before_quarantine"] = 450
        payload["before_share"] = before_share
        payload["during_passenger"] = during_pax
        payload["capture_serial_icc"] = 0.78
        payload["ignition_day"] = 6.5
        payload["observables"] = {
            **(payload.get("observables") if isinstance(payload.get("observables"), dict) else {}),
            "before_share": before_share,
            "during_passenger": during_pax,
            "capture_serial_icc": 0.78,
            "ignition_day": 6.5,
        }
        target = write_regime14_cell_payload(payload, out_root, block_id, SEED_BASE)
        assert target.is_file()

    val = validate_directory(out_root, mode="smoke", allow_short_epochs=True, require_pinned=False)
    assert val["valid"] is True, val["errors"]
    assert val["cells_present"] == 2

    readout = reduce_regime14_directory(
        out_root,
        validation_mode="smoke",
        allow_short_epochs=True,
        require_pinned=False,
    )
    assert readout["schema"] == READOUT_SCHEMA
    assert readout["validation"]["valid"] is True
    assert readout["pooled_in_band_removed"] is True
    assert readout["pooled_diagnostic_only"] is True
    assert readout["tautological_onset_record_linkage_bounds_excluded"] is True
    assert readout["owner_decision_table_crosswalk_variants"] == []
    assert "diagnostic_onset_linkage_crosswalk" not in readout
    assert readout["firewall"]["theta_selection_performed"] is False
    assert readout["firewall"]["gm_blind_val_02_sealed"] is True

    # Low block passes Core feasibility & role-stratified clinical_only T4; mid fails Core.
    low_blk = readout["blocks"][low_block]
    mid_blk = readout["blocks"][mid_block]
    assert low_blk["core_feasibility"]["before_share_le_0273"] is True
    assert low_blk["core_feasibility"]["during_passenger_ge_150"] is True
    assert low_blk["core_feasibility"]["core_feasibility_pass"] is True
    assert low_blk["rung_gate_summary"]["cycle10_gates_pass"] is True

    assert mid_blk["core_feasibility"]["before_share_le_0273"] is False
    assert mid_blk["core_feasibility"]["during_passenger_ge_150"] is False
    assert mid_blk["core_feasibility"]["core_feasibility_pass"] is False
    assert mid_blk["rung_gate_summary"]["cycle10_gates_pass"] is False

    # Role-stratified T4 has zero legacy pooled in_band flag and enforces clinical_only.
    role_t4 = low_blk["role_stratified_t4_clinical_only"]
    assert "in_band" not in role_t4
    assert role_t4["pooled_in_band_removed"] is True
    assert role_t4["clinical_only_enforced"] is True
    assert low_blk["t4_3way_decomposition"] is not None

    # Cohort-forward GT highlights expose d0_5, d6_10, and gen_1.
    assert set(low_blk["cohort_forward_gt_highlights"]) == {"d0_5", "d6_10", "gen_1"}
    assert "low_to_mid" in readout["paired_theta_slopes"]
    assert readout["paired_theta_slopes"]["low_to_mid"]["shared_founder_seeds"] == 1

    # CLI smoke readout
    cli_out = tmp_path / "smoke_readout.json"
    assert readout_main(["--cells-dir", str(out_root), "--out", str(cli_out), "--smoke-sample"]) == 0
    cli_report = json.loads(cli_out.read_text(encoding="utf-8"))
    assert cli_report["validation"]["valid"] is True


def test_regime14_founder_saturation_defeats_all_cell_dilution_and_canary_receipts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    base_payload = run_regime14_covid_cell(CANARY_BLOCK_ID, SEED_BASE, num_epochs=2)
    pinned_path, pinned = _write_pinned_campaign(tmp_path)
    launcher = _load_campaign_launcher()
    monkeypatch.setattr(launcher, "_cli_input_roots", lambda: (str(tmp_path), str(REPO_ROOT)))

    # 1a. Operational canary (1 index-0 cell, unsaturated) passes validator & launcher.
    op_dir = tmp_path / "op_cells"
    op_cell = _make_pinned_production_cell(
        base_payload,
        pinned=pinned,
        block_id=CANARY_BLOCK_ID,
        seed=SEED_BASE,
        pre_day16_infections=500,
    )
    write_regime14_cell_payload(op_cell, op_dir / CANARY_BLOCK_ID, CANARY_BLOCK_ID, SEED_BASE)
    op_receipt = validate_directory(op_dir, campaign_path=pinned_path, mode="operational")
    assert op_receipt["valid"] is True, op_receipt["errors"]
    assert op_receipt["campaign_s3_prefix"] == pinned["s3_prefix"]
    assert op_receipt["saturation_gate_scope"] == "operational_n1_diagnostic_only"
    assert op_receipt["saturation_cohort_gate_enforced"] is False
    assert op_receipt["saturation_passed"] is True
    assert op_receipt["founder_saturation_pass"] is True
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
        expected_validation_mode="operational",
    )
    multi_child_args = SimpleNamespace(
        register_only=False,
        dry_run=False,
        canary=True,
        size=CANARY_SEED_COUNT,
        canary_receipt=str(op_receipt_path),
        block=CANARY_BLOCK_ID,
    )
    launcher._enforce_canary_receipt(multi_child_args, pinned, pinned["queue"])

    # 1b. Operational canary (n=1) with pre_day16_ar > 0.25 (e.g. 0.305 on t2320)
    # passes operational smoke with diagnostic saturation recorded, launches the 20-cell
    # scientific canary cleanly, and STILL fails closed if reused as a scientific_canary
    # production receipt.
    op_sat_dir = tmp_path / "op_sat_cells"
    op_sat_block = "clean_air_end34_disembark_t2320"
    op_sat_cell = _make_pinned_production_cell(
        base_payload,
        pinned=pinned,
        block_id=op_sat_block,
        seed=SEED_BASE,
        pre_day16_infections=1132,  # 1132 / 3711 = 0.305039 > 0.25
    )
    write_regime14_cell_payload(op_sat_cell, op_sat_dir / op_sat_block, op_sat_block, SEED_BASE)
    op_sat_receipt = validate_directory(op_sat_dir, campaign_path=pinned_path, mode="operational")
    assert op_sat_receipt["valid"] is True, op_sat_receipt["errors"]
    assert op_sat_receipt["errors"] == []
    assert op_sat_receipt["saturation_gate_scope"] == "operational_n1_diagnostic_only"
    assert op_sat_receipt["saturation_cohort_gate_enforced"] is False
    assert op_sat_receipt["founder_saturation_pre_day16_median"] == pytest.approx(1132 / 3711)
    assert op_sat_receipt["founder_saturation_gt_025_prob"] == pytest.approx(1.0)
    assert op_sat_receipt["founder_saturation_pass"] is False
    assert op_sat_receipt["saturation_passed"] is False
    assert op_sat_receipt["saturated_blocks"] == [op_sat_block]
    assert op_sat_receipt["non_saturated_blocks"] == []
    assert (
        validate_multiday_canary_receipt(
            op_sat_receipt,
            pinned,
            pinned["blocks"][CANARY_BLOCK_ID],
            block_name=CANARY_BLOCK_ID,
            validation_mode="operational",
        )
        == []
    )
    # Fail closed if validated as scientific_canary or without operational mode.
    assert validate_multiday_canary_receipt(
        op_sat_receipt,
        pinned,
        pinned["blocks"][CANARY_BLOCK_ID],
        block_name=CANARY_BLOCK_ID,
        validation_mode="scientific_canary",
    )
    assert validate_multiday_canary_receipt(
        op_sat_receipt,
        pinned,
        pinned["blocks"][CANARY_BLOCK_ID],
        block_name=CANARY_BLOCK_ID,
    )
    op_sat_receipt_path = tmp_path / "op_sat_receipt.json"
    op_sat_receipt_path.write_text(json.dumps(op_sat_receipt, indent=2) + "\n", encoding="utf-8")
    multi_child_sat_args = SimpleNamespace(
        register_only=False,
        dry_run=False,
        canary=True,
        size=CANARY_SEED_COUNT,
        canary_receipt=str(op_sat_receipt_path),
        block=CANARY_BLOCK_ID,
    )
    launcher._enforce_canary_receipt(multi_child_sat_args, pinned, pinned["queue"])
    prod_from_op_args = SimpleNamespace(
        register_only=False,
        dry_run=False,
        canary=False,
        size=None,
        canary_receipt=str(op_sat_receipt_path),
        block=CANARY_BLOCK_ID,
    )
    with pytest.raises(SystemExit, match="validation_mode"):
        launcher._enforce_canary_receipt(prod_from_op_args, pinned, pinned["queue"])

    shared_block = next(name for name in pinned["blocks"] if name != CANARY_BLOCK_ID)
    shared_args = SimpleNamespace(
        register_only=False,
        dry_run=False,
        canary=True,
        size=CANARY_SEED_COUNT,
        canary_receipt=str(op_receipt_path),
        block=shared_block,
    )
    launcher._enforce_canary_receipt(shared_args, pinned, pinned["queue"])

    wrong_mode_receipt = dict(op_receipt)
    wrong_mode_receipt["validation_mode"] = "scientific_canary"
    wrong_mode_path = tmp_path / "wrong_mode_receipt.json"
    wrong_mode_path.write_text(json.dumps(wrong_mode_receipt, indent=2) + "\n", encoding="utf-8")
    multi_child_args.canary_receipt = str(wrong_mode_path)
    with pytest.raises(SystemExit, match="validation_mode"):
        launcher._enforce_canary_receipt(multi_child_args, pinned, pinned["queue"])

    # 2a. Scientific canary with founder_median >= 0.25 MUST FAIL CLOSED (ADV-152).
    high_med_dir = tmp_path / "high_median_canary"
    for idx in range(CANARY_SEED_COUNT):
        seed = SEED_BASE + idx
        cell = _make_pinned_production_cell(
            base_payload,
            pinned=pinned,
            block_id=CANARY_BLOCK_ID,
            seed=seed,
            pre_day16_infections=int((0.26 + idx * 0.001) * 3711),
            founder=True,
        )
        write_regime14_cell_payload(cell, high_med_dir / CANARY_BLOCK_ID, CANARY_BLOCK_ID, seed)
    high_med_receipt = validate_directory(
        high_med_dir, campaign_path=pinned_path, mode="scientific_canary",
    )
    assert high_med_receipt["valid"] is False
    assert high_med_receipt["saturation_gate_scope"] == "cohort_adv152_founder_conditional"
    assert high_med_receipt["saturation_cohort_gate_enforced"] is True
    assert high_med_receipt["founder_saturation_pass"] is False
    assert high_med_receipt["saturation_passed"] is False
    assert any("founder median pre-Day-16 attack rate" in err for err in high_med_receipt["errors"])
    assert validate_multiday_canary_receipt(
        high_med_receipt,
        pinned,
        pinned["blocks"][CANARY_BLOCK_ID],
        block_name=CANARY_BLOCK_ID,
        validation_mode="scientific_canary",
    )

    # 2b. Diluted scientific canary (12 non-founders @ 0.0 -> all-cell median = 0.0 < 0.25,
    #    8 founders with 3 > 0.25 -> P(>0.25 | founder) = 3/8 = 0.375 > 0.20) MUST FAIL!
    diluted_dir = tmp_path / "diluted_canary"
    for idx in range(CANARY_SEED_COUNT):
        seed = SEED_BASE + idx
        if idx < 12:
            is_f, pre16 = False, 0
        elif idx < 17:
            is_f, pre16 = True, int(0.18 * 3711)
        else:
            is_f, pre16 = True, int(0.30 * 3711)
        cell = _make_pinned_production_cell(
            base_payload,
            pinned=pinned,
            block_id=CANARY_BLOCK_ID,
            seed=seed,
            pre_day16_infections=pre16,
            founder=is_f,
        )
        write_regime14_cell_payload(cell, diluted_dir / CANARY_BLOCK_ID, CANARY_BLOCK_ID, seed)
    diluted_receipt = validate_directory(
        diluted_dir, campaign_path=pinned_path, mode="scientific_canary",
    )
    assert diluted_receipt["pre_day16_attack_rate_median"] == pytest.approx(667 / 3711)
    assert diluted_receipt["all_cell_pre_day16_attack_rate_median_diagnostic"] == pytest.approx(0.0)
    assert diluted_receipt["founder_saturation_n_founders"] == 8
    assert diluted_receipt["founder_saturation_gt_025_prob"] == pytest.approx(3 / 8)
    assert diluted_receipt["founder_saturation_pass"] is False
    assert diluted_receipt["saturation_passed"] is False
    assert diluted_receipt["valid"] is False
    assert any("ADV-152" in err for err in diluted_receipt["errors"])
    # tier3_dryrun receipt check MUST also reject saturation_passed=False despite 0.0 all-cell median.
    multiday_violations = validate_multiday_canary_receipt(
        diluted_receipt,
        pinned,
        pinned["blocks"][CANARY_BLOCK_ID],
        block_name=CANARY_BLOCK_ID,
    )
    assert any("saturation_passed=false" in v for v in multiday_violations)

    # 3. Clean 20-seed scientific canary (18 founders @ 0.14, 2 founders @ 0.27 -> P = 2/20 = 0.10 <= 0.20) PASSES.
    clean_dir = tmp_path / "clean_canary"
    for idx in range(CANARY_SEED_COUNT):
        seed = SEED_BASE + idx
        pre16 = int((0.14 + idx * 0.002) * 3711) if idx < 18 else int(0.27 * 3711)
        cell = _make_pinned_production_cell(
            base_payload,
            pinned=pinned,
            block_id=CANARY_BLOCK_ID,
            seed=seed,
            pre_day16_infections=pre16,
            founder=True,
        )
        write_regime14_cell_payload(cell, clean_dir / CANARY_BLOCK_ID, CANARY_BLOCK_ID, seed)
    clean_receipt = validate_directory(
        clean_dir, campaign_path=pinned_path, mode="scientific_canary",
    )
    assert clean_receipt["valid"] is True, clean_receipt["errors"]
    assert clean_receipt["founder_saturation_pass"] is True
    assert clean_receipt["saturation_passed"] is True
    assert clean_receipt["canary_cells_validated"] == CANARY_SEED_COUNT
    assert clean_receipt["canary_nondegenerate"] is True
    clean_receipt_path = tmp_path / "clean_receipt.json"
    clean_receipt_path.write_text(json.dumps(clean_receipt, indent=2) + "\n", encoding="utf-8")
    launcher._validate_canary_receipt(
        str(clean_receipt_path),
        pinned,
        pinned["queue"],
        min_canary_cells=CANARY_SEED_COUNT,
        require_nondegenerate=True,
        block_name=CANARY_BLOCK_ID,
        block=pinned["blocks"][CANARY_BLOCK_ID],
    )
    assert (
        validate_multiday_canary_receipt(
            clean_receipt,
            pinned,
            pinned["blocks"][CANARY_BLOCK_ID],
            block_name=CANARY_BLOCK_ID,
        )
        == []
    )

    # 4. High non-founder cells do not reintroduce all-cell median dilution into
    # the launcher's canonical median field when the founder-conditional gate passes.
    mixed_dir = tmp_path / "founder_gate_high_nonfounders"
    for idx in range(CANARY_SEED_COUNT):
        seed = SEED_BASE + idx
        nonfounder_high = idx < 11
        rate = (0.4 if nonfounder_high else 0.1) + idx * 0.0005
        cell = _make_pinned_production_cell(
            base_payload,
            pinned=pinned,
            block_id=CANARY_BLOCK_ID,
            seed=seed,
            pre_day16_infections=int(rate * 3711),
            founder=not nonfounder_high,
        )
        write_regime14_cell_payload(cell, mixed_dir / CANARY_BLOCK_ID, CANARY_BLOCK_ID, seed)
    mixed_receipt = validate_directory(
        mixed_dir, campaign_path=pinned_path, mode="scientific_canary",
    )
    assert mixed_receipt["valid"] is True, mixed_receipt["errors"]
    assert mixed_receipt["all_cell_pre_day16_attack_rate_median_diagnostic"] > 0.25
    assert mixed_receipt["pre_day16_attack_rate_median"] < 0.25
    assert mixed_receipt["founder_saturation_pass"] is True
    assert (
        validate_multiday_canary_receipt(
            mixed_receipt,
            pinned,
            pinned["blocks"][CANARY_BLOCK_ID],
            block_name=CANARY_BLOCK_ID,
        )
        == []
    )

    # 5. Smoke receipts neither attest pinned execution nor substitute for an
    # operational receipt at the multi-child canary gate.
    smoke_dir = tmp_path / "smoke_cells"
    smoke_cell = _make_pinned_production_cell(
        base_payload,
        pinned=pinned,
        block_id=CANARY_BLOCK_ID,
        seed=SEED_BASE,
        pre_day16_infections=100,
    )
    write_regime14_cell_payload(smoke_cell, smoke_dir / CANARY_BLOCK_ID, CANARY_BLOCK_ID, SEED_BASE)
    smoke_receipt = validate_directory(
        smoke_dir,
        campaign_path=pinned_path,
        mode="smoke",
        require_pinned=False,
    )
    assert smoke_receipt["valid"] is True, smoke_receipt["errors"]
    assert smoke_receipt["campaign_image_digest"] is None
    assert smoke_receipt["campaign_engine_git_sha"] is None
    assert smoke_receipt["campaign_engine_tree_sha256"] is None
    smoke_receipt_path = tmp_path / "smoke_receipt.json"
    smoke_receipt_path.write_text(json.dumps(smoke_receipt, indent=2) + "\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="validation_mode"):
        launcher._validate_canary_receipt(
            str(smoke_receipt_path),
            pinned,
            pinned["queue"],
            min_canary_cells=1,
            require_nondegenerate=False,
            block_name=CANARY_BLOCK_ID,
            block=pinned["blocks"][CANARY_BLOCK_ID],
            expected_validation_mode="operational",
        )
    unmoded_smoke = dict(smoke_receipt)
    unmoded_smoke.pop("validation_mode")
    unmoded_path = tmp_path / "unmoded_smoke_receipt.json"
    unmoded_path.write_text(json.dumps(unmoded_smoke, indent=2) + "\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="missing execution pins"):
        launcher._validate_canary_receipt(
            str(unmoded_path),
            pinned,
            pinned["queue"],
            min_canary_cells=1,
            require_nondegenerate=False,
        )

    # 6. Partial production (20 of 800 cells) MUST fail full_production completeness.
    partial_full = validate_directory(
        clean_dir, campaign_path=pinned_path, mode="full_production",
    )
    assert partial_full["valid"] is False
    assert any("missing/invalid cells" in err for err in partial_full["errors"])

    # 7. Full production (800 cells across 5 rungs) reports per-block founder saturation
    # transparently without invalidating the 5-rung response surface solely because upper
    # bracket rungs (t2320/t2550/t2768) saturate, while still enforcing cohort saturation
    # on the scientific canary block (t2130).
    full_dir = tmp_path / "full_prod_upper_saturated"
    upper_saturated_blocks = {
        "clean_air_end34_disembark_t2320",
        "clean_air_end34_disembark_t2550",
        "clean_air_end34_disembark_t2768",
    }
    for b_id, b_spec in BLOCK_SPECS.items():
        rate = 0.32 if b_id in upper_saturated_blocks else 0.16
        for idx, seed in enumerate(b_spec["seeds"]):
            cell = _make_pinned_production_cell(
                base_payload,
                pinned=pinned,
                block_id=b_id,
                seed=int(seed),
                pre_day16_infections=int(rate * 3711) + idx,
                founder=True,
            )
            write_regime14_cell_payload(cell, full_dir / b_id, b_id, int(seed))
    full_receipt = validate_directory(
        full_dir, campaign_path=pinned_path, mode="full_production",
    )
    assert full_receipt["valid"] is True, full_receipt["errors"]
    assert full_receipt["cells_present"] == 800
    assert full_receipt["production_cells_validated"] == 800
    assert full_receipt["founder_saturation_pass"] is True
    assert full_receipt["saturation_passed"] is True
    assert full_receipt["saturated_blocks"] == sorted(upper_saturated_blocks)
    assert full_receipt["non_saturated_blocks"] == [
        "clean_air_end34_disembark_t1944",
        "clean_air_end34_disembark_t2130",
    ]
    for b_id in upper_saturated_blocks:
        assert full_receipt["block_founder_saturation"][b_id]["saturated"] is True
        assert full_receipt["block_founder_saturation"][b_id]["pass"] is False
    for b_id in ("clean_air_end34_disembark_t1944", "clean_air_end34_disembark_t2130"):
        assert full_receipt["block_founder_saturation"][b_id]["saturated"] is False
        assert full_receipt["block_founder_saturation"][b_id]["pass"] is True

    # If the scientific canary block (t2130) itself saturates, full_production fails closed.
    for idx in range(CANARY_SEED_COUNT):
        seed = SEED_BASE + idx
        sat_canary_cell = _make_pinned_production_cell(
            base_payload,
            pinned=pinned,
            block_id=CANARY_BLOCK_ID,
            seed=seed,
            pre_day16_infections=int(0.30 * 3711) + idx,
            founder=True,
        )
        write_regime14_cell_payload(
            sat_canary_cell, full_dir / CANARY_BLOCK_ID, CANARY_BLOCK_ID, seed,
        )
    full_bad_canary = validate_directory(
        full_dir, campaign_path=pinned_path, mode="full_production",
    )
    assert full_bad_canary["valid"] is False
    assert any("ADV-152" in err for err in full_bad_canary["errors"])


def test_regime14_adv156_fast_skip_provenance_parity(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify exact 4-field ADV-156 S3 fast-skip parity and fail-closed mismatch detection."""
    campaign = load_regime14_campaign(DEFAULT_REGIME14_CAMPAIGN_REL)
    block = campaign["blocks"][CANARY_BLOCK_ID]
    campaign_dir = REPO_ROOT / "campaigns/covid/regime14_clean_air_bridge_v1"
    argv, _artifact = build_argv(
        SimpleNamespace(block=CANARY_BLOCK_ID, epochs=None),
        block,
        SEED_BASE,
        tmp_path,
    )
    monkeypatch.setenv("CAMPAIGN_IMAGE", f"picard-campaign@{_SYNTH_DIGEST}")
    monkeypatch.setenv("ENGINE_GIT_SHA", _SYNTH_GIT_SHA)
    monkeypatch.setattr(aws_ep, "_engine_tree_sha256", lambda: _SYNTH_TREE_SHA)

    expected = aws_ep._expected_fast_skip_provenance(
        campaign_dir,
        campaign,
        block,
        command=argv,
    )
    expected_design_sha = regime14_design_sha256(DEFAULT_REGIME14_DESIGN_REL)
    assert expected == {
        "image_digest": _SYNTH_DIGEST,
        "engine_git_sha": _SYNTH_GIT_SHA,
        "runtime_tree_sha256": _SYNTH_TREE_SHA,
        "design_sha256": expected_design_sha,
    }

    # Build a synthetic Regime 1.4 JSON artifact augmented through campaign_entrypoint.
    artifact_path = tmp_path / f"cell_{CANARY_BLOCK_ID}_{SEED_BASE}.json"
    artifact_path.write_text(
        json.dumps(
            {
                "campaign_id": CAMPAIGN_ID,
                "block_id": CANARY_BLOCK_ID,
                "design_sha256": expected_design_sha,
                "regime14_design_sha256": expected_design_sha,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    aws_ep._augment_json_artifact_provenance(
        artifact_path,
        block,
        design_sha256=expected_design_sha,
    )
    raw_bytes = artifact_path.read_bytes()

    class _FakeS3:
        def __init__(self, body: bytes) -> None:
            self._body = body

        def get_object(self, *, Bucket: str, Key: str) -> dict[str, Any]:
            return {"Body": io.BytesIO(self._body)}

    # Exact 4/4 parity passes both via S3 metadata and via JSON body fallback.
    meta = aws_ep._s3_upload_metadata(expected)
    assert (
        aws_ep.verify_fast_skip_provenance(
            _FakeS3(raw_bytes),
            "test-bucket",
            "prefix/cell.json",
            {"Metadata": meta},
            expected,
        )
        == []
    )
    assert (
        aws_ep.verify_fast_skip_provenance(
            _FakeS3(raw_bytes),
            "test-bucket",
            "prefix/cell.json",
            {"Metadata": {}},
            expected,
        )
        == []
    )

    # Stale design_sha256 or image_digest MUST fail closed.
    stale_expected = {**expected, "design_sha256": "1" * 64}
    errs = aws_ep.verify_fast_skip_provenance(
        _FakeS3(raw_bytes),
        "test-bucket",
        "prefix/cell.json",
        {"Metadata": meta},
        stale_expected,
    )
    assert any("design_sha256" in e for e in errs)


def test_regime14_launch_gate_tier1_tier15_tier2_preflight(tmp_path: Path) -> None:
    """Verify Tier 1 / Tier 1.5 / Tier 2 launch-gate checks with zero AWS Batch calls."""
    # The committed measured manifest is pinned and passes Tier 1; a synthetic unpinned copy fails closed.
    committed_spec = load_regime14_campaign(DEFAULT_REGIME14_CAMPAIGN_REL)
    campaign_dir = REPO_ROOT / "campaigns/covid/regime14_clean_air_bridge_v1"
    t1_committed = run_tier1_manifest_gate(
        committed_spec,
        CANARY_BLOCK_ID,
        campaign_dir=campaign_dir,
        repo_root=REPO_ROOT,
    )
    assert t1_committed.passed is True, [c for c in t1_committed.checks if not c.passed]
    unpinned_spec = copy.deepcopy(committed_spec)
    unpinned_spec["image_digest"] = None
    unpinned_spec["engine_git_sha"] = None
    unpinned_spec["engine_tree_sha256"] = None
    t1_unpinned = run_tier1_manifest_gate(
        unpinned_spec,
        CANARY_BLOCK_ID,
        campaign_dir=campaign_dir,
        repo_root=REPO_ROOT,
    )
    assert t1_unpinned.passed is False

    # A synthetically pinned copy also passes Tier 1, Tier 1.5, and Tier 2 across all 5 blocks.
    _pinned_path, pinned_spec = _write_pinned_campaign(tmp_path)
    for block_id in pinned_spec["blocks"]:
        t1 = run_tier1_manifest_gate(
            pinned_spec,
            block_id,
            campaign_dir=campaign_dir,
            repo_root=REPO_ROOT,
        )
        assert t1.passed is True, (block_id, [c for c in t1.checks if not c.passed])
        t15 = run_tier15_anticheat_gate(
            pinned_spec,
            block_id,
            campaign_dir=campaign_dir,
            repo_root=REPO_ROOT,
        )
        assert t15.passed is True, (block_id, [c for c in t15.checks if not c.passed])
        t2 = run_tier2_preflight_gate(
            pinned_spec,
            block_id,
            campaign_dir=campaign_dir,
            repo_root=REPO_ROOT,
        )
        assert t2.passed is True, (block_id, [c for c in t2.checks if not c.passed])


def test_evaluate_core_feasibility_thresholds() -> None:
    """Direct unit check of frozen Core feasibility cutoffs (before_share<=0.273, during>=150)."""
    passing = [
        {
            "is_founder": True,
            "biology_seed": SEED_BASE + i,
            "before_share": 0.273,
            "during_passenger": 150.0,
            "capture_serial_icc": 0.67,
            "ignition_day": 9.0,
        }
        for i in range(3)
    ]
    res_ok = evaluate_core_feasibility(passing)
    assert res_ok["before_share_le_0273"] is True
    assert res_ok["during_passenger_ge_150"] is True
    assert res_ok["core_feasibility_pass"] is True
    assert res_ok["core_full_band_pass"] is True

    failing_before = [
        {**row, "before_share": 0.274} for row in passing
    ]
    assert evaluate_core_feasibility(failing_before)["core_feasibility_pass"] is False

    failing_during = [
        {**row, "during_passenger": 149.9} for row in passing
    ]
    assert evaluate_core_feasibility(failing_during)["core_feasibility_pass"] is False

    non_igniting = [
        {key: value for key, value in row.items() if key != "ignition_day"}
        for row in passing[:2]
    ]
    censored = evaluate_core_feasibility([passing[0], *non_igniting])
    assert censored["ignition_day_median"] is None
    assert censored["ignition_day_censored"] is True
    assert censored["n_ignited_founders"] == 1
    assert censored["n_non_igniting_founders"] == 2
    assert censored["ignition_day_le_9"] is False
    assert censored["core_full_band_pass"] is False


def test_regime14_readout_fails_closed_before_scoring_invalid_artifacts(tmp_path: Path) -> None:
    """Malformed artifacts produce validation errors, never scored/feasible rungs."""
    malformed = tmp_path / f"cell_{CANARY_BLOCK_ID}_{SEED_BASE}.json"
    malformed.write_text("{truncated", encoding="utf-8")

    report = reduce_regime14_directory(
        tmp_path,
        validation_mode="smoke",
        require_pinned=False,
    )

    assert report["validation"]["valid"] is False
    assert any("unreadable cell JSON" in err for err in report["validation"]["errors"])
    assert report["blocks"] == {}
    assert report["feasible_rungs_diagnostic"] == []
    assert report["paired_theta_slopes"] == {}


def test_regime14_role_stratified_t4_3way_mece_and_forward_gt_summary() -> None:
    """Verify exact role-stratified T4 (zero in_band), 100%-MECE 3-way split, and forward GT."""
    from campaigns.covid.regime13_clinical_only_bridge_v1.t4_3way_decomposition import (
        score_cell_t4_3way,
    )
    from campaigns.covid.regime14_clean_air_bridge_v1.readout import _summarize_block

    cell = {
        "block_id": CANARY_BLOCK_ID,
        "biology_seed": SEED_BASE,
        "is_founder": True,
        "aboard_total": 3711,
        "infections_before_quarantine": 450,
        "before_share": 0.17,
        "during_passenger": 240.0,
        "capture_serial_icc": 0.78,
        "ignition_day": 6.5,
        "arm_controls": {"subclinical_predicate_mode": LOCKED_SUBCLINICAL_PREDICATE_MODE},
        "campaign_specimen_log": _sample_specimen_log(),
        "infection_truth": {
            "acquisition_epoch_by_agent": {"0": 0, "1": 48, "2": 168},
            "incubation_days_by_agent": {"0": 4.0, "1": 4.0},
        },
        "passive_transmission_tree": [
            {
                "source_agent_id": 0,
                "target_agent_id": 1,
                "epoch": 48,
                "generation": 1,
                "dominant_pathway": "droplet",
                "zone": "PAX_CABIN_101",
            },
            {
                "source_agent_id": 1,
                "target_agent_id": 2,
                "epoch": 168,
                "generation": 2,
                "dominant_pathway": "droplet",
                "zone": "PAX_CABIN_101",
            },
        ],
    }
    summary = _summarize_block(
        CANARY_BLOCK_ID,
        [cell],
        scored_t4_3way=[score_cell_t4_3way(cell)],
    )
    role_t4 = summary["role_stratified_t4_clinical_only"]
    assert "in_band" not in role_t4
    assert role_t4["pooled_in_band_removed"] is True
    assert role_t4["clinical_only_enforced"] is True
    assert role_t4["role_stratified_day31"]["passenger"]["t4_asymptomatic_share_pooled"] == pytest.approx(0.4)
    assert role_t4["role_stratified_day31"]["crew"]["t4_asymptomatic_share_pooled"] == pytest.approx(0.25)

    t4_3way = summary["t4_3way_decomposition"]["founders_only"]["day31_t4_3way"]
    assert t4_3way["passenger"]["numerator_share_sum"] == pytest.approx(1.0)
    assert t4_3way["crew"]["numerator_share_sum"] == pytest.approx(1.0)

    hl = summary["cohort_forward_gt_highlights"]
    assert hl["d0_5"]["overall"]["edge_weighted_mean_days"] == pytest.approx(5.0)
    assert hl["gen_1"]["edge_weighted_mean_days"] == pytest.approx(2.0)
    assert summary["rung_gate_summary"]["cycle10_gates_pass"] is True


def _patch_operational_evidence_refresh(
    monkeypatch: pytest.MonkeyPatch,
    *,
    audit_valid: bool,
    census_objects: list[dict[str, Any]] | None = None,
    image_readback_exact: bool = True,
) -> None:
    monkeypatch.setattr(execution_evidence, "load_spec", lambda: {})
    monkeypatch.setattr(execution_evidence, "read_json", lambda _path: [])
    monkeypatch.setattr(execution_evidence, "batch_manifest", lambda *_args: {
        "totals": {"status_counts": {}},
        "job_definition_image_readback": {"all_images_match_campaign_digest": image_readback_exact},
    })
    monkeypatch.setattr(execution_evidence, "s3_census", lambda *_args: {
        "object_count": len(census_objects or []),
        "objects": census_objects or [],
        "missing_expected_keys": [],
        "unexpected_keys": [],
    })
    monkeypatch.setattr(execution_evidence, "artifact_audit", lambda *_args: {
        "valid": audit_valid,
        "errors": [] if audit_valid else ["missing artifact"],
        "four_field_provenance_parity": {"all_exact": audit_valid},
    })


def test_operational_evidence_failed_refresh_preserves_committed_receipts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_operational_evidence_refresh(monkeypatch, audit_valid=False)
    out_dir = tmp_path / "receipts"
    out_dir.mkdir()
    canonical = out_dir / "operational_artifact_provenance_audit.json"
    canonical.write_text('{"canonical": true}\n', encoding="utf-8")

    rc = execution_evidence.main(["--artifact-root", str(tmp_path), "--out-dir", str(out_dir)])

    assert rc == 2
    assert json.loads(canonical.read_text(encoding="utf-8")) == {"canonical": True}
    assert not (out_dir / "operational_batch_execution_manifest.json").exists()
    assert not (out_dir / "operational_s3_census.json").exists()
    assert not (out_dir / "execution_image_pins.json").exists()


def test_operational_evidence_s3_byte_mismatch_preserves_committed_receipts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    artifact_root = tmp_path / "artifacts"
    local = artifact_root / "block" / "cell.json"
    local.parent.mkdir(parents=True)
    local.write_text('{"local": true}\n', encoding="utf-8")
    census_objects = [{
        "relative_key": "block/cell.json",
        "classification": "operational_primary_json",
        "sha256": "0" * 64,
    }]
    _patch_operational_evidence_refresh(monkeypatch, audit_valid=True, census_objects=census_objects)
    out_dir = tmp_path / "receipts"
    out_dir.mkdir()

    rc = execution_evidence.main(["--artifact-root", str(artifact_root), "--out-dir", str(out_dir)])

    assert rc == 2
    assert not (out_dir / "operational_artifact_provenance_audit.json").exists()


def test_operational_evidence_missing_jobdef_readback_preserves_committed_receipts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_operational_evidence_refresh(monkeypatch, audit_valid=True, image_readback_exact=False)
    out_dir = tmp_path / "receipts"
    out_dir.mkdir()

    rc = execution_evidence.main(["--artifact-root", str(tmp_path), "--out-dir", str(out_dir)])

    assert rc == 2
    assert not (out_dir / "execution_image_pins.json").exists()

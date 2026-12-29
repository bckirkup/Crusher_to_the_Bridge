"""Tests for the C10b Norovirus A3-expedite 3-hull ablation successor campaign.

Covers:
  1. C10b 408-cell 3-hull matrix structure (PI ADV-048 waiver preserved), strict
     seed disjointness against C5/C7, C9, and halted C10 (9301..9330, 9401..9416),
     execution provenance pins, terminal lifecycle status, fresh S3 prefix, and
     governance invariants.
  2. Pre-voyage 0xF00D embarkation-receipt positivity across all 16/16
     FOOD_PARITY_SEEDS (exact item-line concordance, zero outcome peeking, and
     distinct item lines on canary seeds 10153 vs 10263).
  3. Launch Gate Tier 1 (unpinned fail-closed / pinned pass), Tier 1.5(a/b/c),
     and Tier 3 6-block arm enumeration.
  4. Real short-epoch smoke cells for nonfood_primary and BOTH food_only_parity
     canary seeds (10153, 10263), verifying provisioned-lot minting
     (cs_objects_count >= 1, objects_provisioned_lot >= 1), fail-closed
     validate.py lot-minting checks, and reduce.py --smoke-sample output.
"""

from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
C7_DIR = REPO_ROOT / "campaigns/noro/c7_confirmatory"
C9_DIR = REPO_ROOT / "campaigns/noro/c9_orthogonal_ablation"
C10_DIR = REPO_ROOT / "campaigns/noro/c10_a3_expedite_ablation"
C10B_DIR = REPO_ROOT / "campaigns/noro/c10b_a3_expedite_ablation"
C5_CSV = REPO_ROOT / "docs/norovirus/c5_confirmatory_n20_run_summary.csv"
C5_EXPECTED_SHA256 = "35fd164dd496f092fd9849f900c5efbc8feefcd4f472ef47b236cb5ff85d652f"


def _load_isolated(path: Path, name: str) -> Any:
    saved_path = list(sys.path)
    saved_design = sys.modules.get("design")
    saved_reduce = sys.modules.get("reduce")
    try:
        sys.path.insert(0, str(path.parent))
        sys.modules.pop("design", None)
        sys.modules.pop("reduce", None)
        spec = importlib.util.spec_from_file_location(name, path)
        assert spec is not None
        assert spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path[:] = saved_path
        for key, prev in (("design", saved_design), ("reduce", saved_reduce)):
            if prev is not None:
                sys.modules[key] = prev
            else:
                sys.modules.pop(key, None)


def test_c10b_matrix_disjointness_execution_provenance_and_governance() -> None:
    c7_design = _load_isolated(C7_DIR / "design.py", "_test_c7_design_for_c10b")
    c9_design = _load_isolated(C9_DIR / "design.py", "_test_c9_design_for_c10b")
    c10_design = _load_isolated(C10_DIR / "design.py", "_test_c10_design_for_c10b")
    c10b_design = _load_isolated(C10B_DIR / "design.py", "_test_c10b_design")

    assert len(c10b_design.MATRIX) == 408
    assert c10b_design.CANARY_SIZE == 36
    assert len(c10b_design.NONFOOD_FULL_SEEDS) == 30
    assert len(c10b_design.NONFOOD_N2_ENDPOINT_SEEDS) == 15
    assert len(c10b_design.FOOD_PARITY_SEEDS) == 16
    assert len(c10b_design.HULLS) == 3

    # Every coordinate is unique and canary covers all 5 arms, 3 hulls, and both strata
    coords = [c10b_design.matrix_coordinate(c) for c in c10b_design.MATRIX]
    assert len(coords) == len(set(coords))
    canary = c10b_design.MATRIX[: c10b_design.CANARY_SIZE]
    assert {c["arm"]["arm_id"] for c in canary} == set(c10b_design.ARM_BY_ID)
    assert {c["hull"]["hull_label"] for c in canary} == {h["hull_label"] for h in c10b_design.HULLS}
    assert {c["cohort_type"] for c in canary} == {"nonfood_primary", "food_only_parity"}

    # Strict seed disjointness vs C5/C7, C9, AND halted C10
    prior_seeds = (
        set(c7_design.NONFOOD_SEEDS)
        | set(c7_design.FOOD_SEEDS)
        | set(c7_design.PATHOGEN_FREE_SEEDS)
        | set(c9_design.FULL_ARM_SEEDS)
        | set(c10_design.NONFOOD_FULL_SEEDS)
        | set(c10_design.FOOD_PARITY_SEEDS)
    )
    c10b_seeds = set(c10b_design.NONFOOD_FULL_SEEDS) | set(c10b_design.FOOD_PARITY_SEEDS)
    assert prior_seeds.isdisjoint(c10b_seeds)
    assert set(c10b_design.NONFOOD_FULL_SEEDS).isdisjoint(set(c10b_design.FOOD_PARITY_SEEDS))

    # campaign.json has fresh S3 prefix, exact build provenance pins, and preserved PI waiver
    spec = json.loads((C10B_DIR / "campaign.json").read_text(encoding="utf-8"))
    provenance = json.loads(
        (C10B_DIR / "receipts/image_build_provenance.json").read_text(encoding="utf-8"),
    )
    assert spec["name"] == "noro_c10b_a3_expedite_ablation"
    assert spec["s3_prefix"] == "campaign/noro_c10b_a3_expedite_ablation/"
    assert spec["image_digest"] == provenance["image_digest"]
    assert spec["engine_git_sha"] == provenance["source_git_sha"]
    assert spec["engine_tree_sha256"] == provenance["runtime_tree_sha256"]
    assert spec["require_image_digest"] is True
    assert spec["lifecycle_status"] != "declared_pre_execution"
    assert "execution_lock" not in spec

    expected_blocks = {
        "N0_baseline",
        "N1_hand_wash",
        "N2_wet_unit_flush_low",
        "N2_wet_unit_flush_johnson_hi",
        "N3_rot0",
        "food_only_parity",
    }
    assert set(spec["blocks"]) == expected_blocks
    all_block_indices = [idx for b in spec["blocks"].values() for idx in b["seeds"]]
    assert sorted(all_block_indices) == list(range(408))

    manifest = json.loads((C10B_DIR / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["matrix_rows"] == 408
    for doc in (spec, manifest):
        waiver = doc["governance"]["adv048_waiver"]
        assert waiver["waiver_granted"] is True
        assert waiver["supersedes_policy"] == "ADV-048"
        assert waiver["authorized_by"] == "bckirkup"
        assert waiver["authorized_seeds_per_primary_arm_group_hull"] == 30
        assert waiver["authorized_total_cells"] == 408
        screening = doc["governance"]["food_parity_seed_screening"]
        assert screening["rng_stream_key"] == "0xF00D"
        assert screening["zero_outcome_peeking"] is True

    # Core repo invariants preserved
    cfg = yaml.safe_load((REPO_ROOT / "crusher_labs/config.yaml").read_text(encoding="utf-8"))
    assert cfg["transmission"]["sanitary_visit_mode"] == "none"
    assert hashlib.sha256(C5_CSV.read_bytes()).hexdigest() == C5_EXPECTED_SHA256


def test_c10b_full_matrix_execution_receipts_and_reduction_are_committed() -> None:
    """The terminal measured execution is complete, provenance-exact, and gate-failed."""
    spec = json.loads((C10B_DIR / "campaign.json").read_text(encoding="utf-8"))
    assert spec["lifecycle_status"] == "executed_matrix_complete_gate_failed"

    validation = json.loads((C10B_DIR / "receipts/matrix408_validation.json").read_text(encoding="utf-8"))
    assert validation["valid"] is True
    assert validation["cells_present"] == 408
    assert validation["errors"] == []

    manifest = json.loads(
        (C10B_DIR / "receipts/matrix408_batch_execution_manifest.json").read_text(encoding="utf-8"),
    )
    assert manifest["totals"] == {
        "array_count": 12,
        "array_children": 444,
        "children_succeeded": 444,
        "children_failed": 0,
        "retried_children": 0,
    }

    provenance = json.loads(
        (C10B_DIR / "receipts/matrix408_provenance_audit.json").read_text(encoding="utf-8"),
    )
    assert provenance["pass"] is True
    assert provenance["errors"] == []
    assert provenance["artifact_source_counts"] == {
        "operational_canary_reused": 1,
        "scientific_canary_reused": 35,
        "production_executed": 372,
    }

    inventory = json.loads((C10B_DIR / "receipts/matrix408_s3_objects.json").read_text(encoding="utf-8"))
    assert inventory["object_count"] == 816
    assert inventory["cell_json_count"] == 408
    assert inventory["evidence_zip_count"] == 408
    assert inventory["failed_prefix_object_count"] == 0

    evaluation = json.loads(
        (C10B_DIR / "receipts/reduction_matrix408/c10b_a3_expedite_ablation_evaluation.json").read_text(encoding="utf-8"),
    )["evaluation"]
    assert evaluation["matrix_complete"] is True
    assert evaluation["observed_cells"] == 408
    assert evaluation["expected_cells"] == 408
    assert all(not row["arm_gates_pass"] for row in evaluation["arms"].values())
    assert evaluation["food_only_parity_overall"]["pass"] is False

    firewall = json.loads((C10B_DIR / "receipts/firewall_immutability.json").read_text(encoding="utf-8"))
    assert firewall["pass"] is True
    assert firewall["forbidden_source_tree_changes"]["changed_paths"] == []


def test_c10b_all_16_food_parity_seeds_are_receipt_positive_on_0xf00d(tmp_path: Path) -> None:
    """Every C10b FOOD_PARITY_SEEDS entry draws >= 1 infectious receipt on the 0xF00D stream."""
    from engines.transmission_core import _COMMON_SOURCE_STREAM_KEY
    from picard_framework.simulation.ship_simulation import ShipSimulation
    from tools.diag.instrument_common import materialized_picard_spec

    c10b_design = _load_isolated(C10B_DIR / "design.py", "_test_c10b_design_receipt")
    c10b_cell = _load_isolated(C10B_DIR / "cell.py", "_test_c10b_cell_receipt")

    sample_food_cell = next(
        c for c in c10b_design.MATRIX
        if c["cohort_type"] == "food_only_parity"
        and c["hull"]["hull_label"] == "expedition_cruise_450"
    )
    spec = c10b_cell.build_spec(sample_food_cell, tmp_path / "ll.json", epochs_override=1)
    with materialized_picard_spec(spec, REPO_ROOT) as run_spec:
        with contextlib.redirect_stdout(io.StringIO()):
            sim = ShipSimulation(run_spec, display=False)
            sim.initialize()
        tc = sim.tx_core
        pid = c10b_design.PATHOGEN_ID
        observed_items: dict[int, tuple[str, ...]] = {}
        for seed in c10b_design.FOOD_PARITY_SEEDS:
            tc._cs_seed_seq = np.random.SeedSequence(seed, spawn_key=(_COMMON_SOURCE_STREAM_KEY,))
            tc._cs_rng = np.random.default_rng(tc._cs_seed_seq)
            tc._cs_rates = {}
            tc._cs_receipt_counter = 0
            tc._cs_draw_voyage_rates()
            plan = tc._cs_plan_receipt_for_pathogen(
                pid, tc._cs_rates[pid], tc._cs_ps_lot_layer_mode, ["buffet"],
            )
            items = tuple(r["item_label"] for _, r in plan["pending"])
            assert len(items) >= 1, f"seed {seed} is not 0xF00D receipt-positive"
            observed_items[seed] = items

    assert observed_items == c10b_design.FOOD_PARITY_EXPECTED_ITEM_LINES
    c0, c1 = c10b_design.CANARY_FOOD_SEEDS
    assert observed_items[c0] != observed_items[c1]


def test_c10b_launch_gate_tier1_tier15_and_tier3_enumeration() -> None:
    from simulation_utils.launch_gate.tier1_manifest import run_tier1_manifest_gate
    from simulation_utils.launch_gate.tier15_anticheat import run_tier15_anticheat_gate
    from simulation_utils.launch_gate.tier3_dryrun import enumerate_campaign_arms

    spec = json.loads((C10B_DIR / "campaign.json").read_text(encoding="utf-8"))

    # Removing the execution pins still fails closed in Tier 1
    unpinned = dict(spec)
    unpinned["image_digest"] = None
    unpinned["engine_git_sha"] = None
    unpinned["engine_tree_sha256"] = None
    t1_unpinned = run_tier1_manifest_gate(
        unpinned, "N0_baseline", campaign_dir=C10B_DIR, repo_root=REPO_ROOT,
    )
    assert t1_unpinned.passed is False

    # The committed execution-pinned manifest passes Tier 1 and Tier 1.5(a/b/c)
    pinned = dict(spec)
    pinned["lifecycle_status"] = "ready_for_execution"
    pinned.pop("execution_lock", None)
    t1_pinned = run_tier1_manifest_gate(
        pinned, "N0_baseline", campaign_dir=C10B_DIR, repo_root=REPO_ROOT,
    )
    failed_t1 = [(c.name, c.detail) for c in t1_pinned.checks if not c.passed]
    assert t1_pinned.passed is True, failed_t1

    t15 = run_tier15_anticheat_gate(
        pinned, "N0_baseline", campaign_dir=C10B_DIR, repo_root=REPO_ROOT,
    )
    failed_t15 = [(c.name, c.detail) for c in t15.checks if not c.passed]
    assert t15.passed is True, failed_t15

    from simulation_utils.launch_gate.models import bind_epoch_override_argv
    from simulation_utils.launch_gate.tier3_dryrun import _build_reducer_argv

    arm_entries = enumerate_campaign_arms(spec, "N0_baseline")
    assert {arm_id for arm_id, _, _ in arm_entries} == {
        "N0_baseline",
        "N1_hand_wash",
        "N2_wet_unit_flush_low",
        "N2_wet_unit_flush_johnson_hi",
        "N3_rot0",
        "food_only_parity",
    }

    # Tier 2 preflight: bind_epoch_override_argv must discover --epochs-override directly in c10b/cell.py
    worker_text = (C10B_DIR / "cell.py").read_text(encoding="utf-8")
    base_worker_argv = [
        sys.executable, str(C10B_DIR / "cell.py"), "--matrix-index", "0", "--out", "/tmp/c10b_preflight",
    ]
    bound_worker_argv = bind_epoch_override_argv(base_worker_argv, worker_text, epochs=0)
    assert bound_worker_argv is not None
    c10b_cell = _load_isolated(C10B_DIR / "cell.py", "_test_c10b_cell_cli_bind")
    parsed_worker = c10b_cell.parse_args(bound_worker_argv[2:])
    assert parsed_worker.matrix_index == 0
    assert parsed_worker.epochs_override == 0

    # Tier 3 dry-run: _build_reducer_argv must discover --input-dir/--output-dir/--smoke-sample in c10b/reduce.py
    readout_text = (C10B_DIR / "reduce.py").read_text(encoding="utf-8")
    bound_red_argv, uses_smoke = _build_reducer_argv(
        readout_text, Path("/tmp/c10b_cells"), Path("/tmp/c10b_red/receipt.json"), design_rel=None,
    )
    assert bound_red_argv is not None
    assert uses_smoke is True
    c10b_red = _load_isolated(C10B_DIR / "reduce.py", "_test_c10b_red_cli_bind")
    parsed_red = c10b_red.parse_args(bound_red_argv)
    assert parsed_red.input_dir == Path("/tmp/c10b_cells")
    assert parsed_red.out == Path("/tmp/c10b_red")
    assert parsed_red.smoke_sample is True


def test_c10b_real_smoke_cells_lot_minting_validation_and_reduction(tmp_path: Path) -> None:
    """Execute real short-epoch C10b cells for nonfood_primary and BOTH food canary seeds."""
    c10b_design = _load_isolated(C10B_DIR / "design.py", "_test_c10b_design_smoke")
    c10b_cell = _load_isolated(C10B_DIR / "cell.py", "_test_c10b_cell_smoke")
    c10b_val = _load_isolated(C10B_DIR / "validate.py", "_test_c10b_val_smoke")
    c10b_red = _load_isolated(C10B_DIR / "reduce.py", "_test_c10b_red_smoke")

    nonfood_idx = next(
        i for i, c in enumerate(c10b_design.MATRIX)
        if c["cohort_type"] == "nonfood_primary"
        and c["arm"]["arm_id"] == "N0_baseline"
        and c["hull"]["hull_label"] == "expedition_cruise_450"
    )
    food_canary_indices = [
        i for i, c in enumerate(c10b_design.MATRIX[: c10b_design.CANARY_SIZE])
        if c["cohort_type"] == "food_only_parity"
        and c["hull"]["hull_label"] == "expedition_cruise_450"
    ]
    assert len(food_canary_indices) == 2

    out_dir = tmp_path / "cells"
    out_dir.mkdir()
    j_nf, z_nf = c10b_cell.run_cell(nonfood_idx, out_dir, epochs_override=2)
    nf_payload = json.loads(j_nf.read_text(encoding="utf-8"))
    assert z_nf.is_file()
    assert nf_payload["row"]["age_ineligible_reported_count"] == 0
    assert nf_payload["row"]["recon_ok"] is True

    fp_payloads: list[tuple[int, dict[str, Any]]] = []
    for f_idx in food_canary_indices:
        j_fp, z_fp = c10b_cell.run_cell(f_idx, out_dir, epochs_override=2)
        assert z_fp.is_file()
        pay = json.loads(j_fp.read_text(encoding="utf-8"))
        assert pay["row"]["cs_objects_count"] >= 1
        assert pay["diagnostics"]["common_source_telemetry"]["objects_provisioned_lot"] >= 1
        assert pay["row"]["age_ineligible_reported_count"] == 0
        assert pay["row"]["recon_ok"] is True
        fp_payloads.append((f_idx, pay))

    # Single-cell smoke validation passes for nonfood + both food canary cells
    for idx, pay in [(nonfood_idx, nf_payload), *fp_payloads]:
        errs = c10b_val._validate_single_cell(
            idx, pay, expected_image_digest=None, expected_engine_git_sha=None,
            allow_short_epochs=True,
        )
        assert errs == [], errs

    # Fail-closed check: zero provisioned lots on a food_only_parity cell must fail validate.py
    zero_lot_idx, zero_lot_src = fp_payloads[0]
    zero_lot = json.loads(json.dumps(zero_lot_src))
    zero_lot["row"]["cs_objects_count"] = 0
    zero_lot["diagnostics"]["common_source_telemetry"]["objects_provisioned_lot"] = 0
    zero_errs = c10b_val._validate_single_cell(
        zero_lot_idx, zero_lot, expected_image_digest=None, expected_engine_git_sha=None,
        allow_short_epochs=True,
    )
    assert any("cs_objects_count" in e for e in zero_errs)
    assert any("objects_provisioned_lot" in e for e in zero_errs)

    # Execute Tier 3-discovered reducer CLI args end-to-end through c10b_red.main()
    from simulation_utils.launch_gate.tier3_dryrun import _build_reducer_argv

    red_dir = tmp_path / "reduced"
    readout_text = (C10B_DIR / "reduce.py").read_text(encoding="utf-8")
    red_argv, uses_smoke = _build_reducer_argv(
        readout_text, out_dir, red_dir / "receipt.json", design_rel=None,
    )
    assert red_argv is not None
    assert uses_smoke is True
    with contextlib.redirect_stdout(io.StringIO()):
        rc = c10b_red.main([*red_argv, "--permutations", "50"])
    assert rc == 0
    eval_path = red_dir / "c10b_a3_expedite_ablation_evaluation.json"
    assert (red_dir / "c10b_a3_expedite_ablation_run_summary.csv").is_file()
    assert eval_path.is_file()
    report = json.loads(eval_path.read_text(encoding="utf-8"))
    assert report["smoke_sample"] is True
    assert report["evaluation"]["campaign_id"] == "noro_c10b_a3_expedite_ablation"
    assert report["evaluation"]["observed_cells"] == 3
    assert report["evaluation"]["matrix_complete"] is False

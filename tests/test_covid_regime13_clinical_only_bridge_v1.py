"""Tests for COVID Iter 1.2 zero-sim onset-linkage crosswalk and Regime 1.3 clinical_only bridge."""

from __future__ import annotations

import copy
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from campaigns.covid.dp_union_04.runner import preassigned_kagoshima_stratum_for_seed
from campaigns.covid.iteration12_paired_exploratory_v1.onset_linkage_crosswalk import (
    CROSSWALK_SCHEMA,
    reduce_iteration12_onset_crosswalk,
    score_cell_onset_linkage,
)
from campaigns.covid.regime13_clinical_only_bridge_v1 import (
    BLOCK_SPECS,
    CAMPAIGN_ID,
    CANARY_BLOCK_ID,
    LOCKED_DISEMBARKATION,
    LOCKED_SOP_END_DAY,
    LOCKED_SUBCLINICAL_PREDICATE_MODE,
    N_PAIRED_SEEDS,
    SEED_BASE,
    THETA_GRID,
)
from campaigns.covid.regime13_clinical_only_bridge_v1.entry import build_argv
from campaigns.covid.regime13_clinical_only_bridge_v1.readout import reduce_regime13_directory
from campaigns.covid.regime13_clinical_only_bridge_v1.runner import (
    DEFAULT_REGIME13_DESIGN_REL,
    load_regime13_design,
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


def _synthetic_cell(
    *,
    block_id: str,
    seed: int,
    op_t4: float,
    positive_rows: list[dict[str, Any]],
    founder: bool = True,
) -> dict[str, Any]:
    return {
        "block_id": block_id,
        "biology_seed": seed,
        "founder": founder,
        "mizumoto_day31_t4": {"asymptomatic_share": op_t4},
        "onset_record_linkage": {
            "schema": ONSET_RECORD_LINKAGE_SCHEMA,
            "pathogen_id": "sars_cov2_resp",
            "records": [],
            "positive_specimen_rows": positive_rows,
            "positive_specimen_hosts": [],
        },
    }


def test_iter12_onset_linkage_crosswalk_scores_and_pairs_cleanly() -> None:
    legacy_rows = [
        {
            "agent_id": 1, "pathogen_id": "sars_cov2_resp", "role": "passenger",
            "specimen_epoch": 500, "specimen_day": 20, "wave": "pre_wave",
            "dated_onset_recorded_before_specimen_epoch": True,
            "dated_onset_recorded_on_or_before_specimen_epoch": True,
            "dated_onset_occurred_on_or_before_specimen_epoch": True,
        },
        {
            "agent_id": 2, "pathogen_id": "sars_cov2_resp", "role": "crew",
            "specimen_epoch": 520, "specimen_day": 21, "wave": "pre_wave",
            "dated_onset_recorded_before_specimen_epoch": False,
            "dated_onset_recorded_on_or_before_specimen_epoch": True,
            "dated_onset_occurred_on_or_before_specimen_epoch": True,
        },
    ]
    clin_rows = [
        {
            "agent_id": 1, "pathogen_id": "sars_cov2_resp", "role": "passenger",
            "specimen_epoch": 500, "specimen_day": 20, "wave": "pre_wave",
            "dated_onset_recorded_before_specimen_epoch": False,
            "dated_onset_recorded_on_or_before_specimen_epoch": False,
            "dated_onset_occurred_on_or_before_specimen_epoch": True,
        },
        {
            "agent_id": 2, "pathogen_id": "sars_cov2_resp", "role": "crew",
            "specimen_epoch": 520, "specimen_day": 21, "wave": "pre_wave",
            "dated_onset_recorded_before_specimen_epoch": False,
            "dated_onset_recorded_on_or_before_specimen_epoch": False,
            "dated_onset_occurred_on_or_before_specimen_epoch": False,
        },
    ]
    cells_by_block = {
        "subclin_legacy_empirical_t2320": [
            _synthetic_cell(
                block_id="subclin_legacy_empirical_t2320",
                seed=20610101,
                op_t4=0.42,
                positive_rows=legacy_rows,
            ),
        ],
        "subclin_clinical_only_empirical_t2320": [
            _synthetic_cell(
                block_id="subclin_clinical_only_empirical_t2320",
                seed=20610101,
                op_t4=0.30,
                positive_rows=clin_rows,
            ),
        ],
    }
    report = reduce_iteration12_onset_crosswalk(cells_by_block, through_day=31)
    assert report["schema"] == CROSSWALK_SCHEMA
    assert report["zero_new_simulations"] is True
    assert report["firewall"]["theta_selection_performed"] is False
    assert report["firewall"]["mizumoto_day31_t4_contract_unchanged"] is True
    assert report["firewall"]["gm_blind_val_02_sealed"] is True

    contrast = report["paired_contrasts"]["subclinical_predicate_mode"]
    assert contrast["paired_founder_seeds"] == 1
    assert contrast["operational_mizumoto_day31_t4_delta"]["median"] == pytest.approx(-0.12)
    strict_delta = contrast["recorded_onset_variant_deltas"][
        "ship_record_strict_pre_specimen_epoch"
    ]["distinct_host_first_positive"]["median"]
    assert strict_delta == pytest.approx(0.5)


def test_iter12_onset_linkage_crosswalk_fails_closed_when_linkage_missing() -> None:
    with pytest.raises(ValueError, match="onset_record_linkage"):
        score_cell_onset_linkage({"block_id": "x", "biology_seed": 1})


def test_regime13_design_and_campaign_contracts_and_fail_closed_locks() -> None:
    design = load_regime13_design(DEFAULT_REGIME13_DESIGN_REL)
    campaign = load_regime13_campaign(DEFAULT_REGIME13_CAMPAIGN_REL)
    validate_regime13_design_constants(design)
    assert validate_static_campaign_contract(campaign, design, require_pinned=False) == []

    # Fail closed when pins are required (intentionally unpinned pre-execution).
    pin_errors = validate_static_campaign_contract(campaign, design, require_pinned=True)
    assert pin_errors

    assert tuple(design["theta_grid"]) == THETA_GRID
    assert len(BLOCK_SPECS) == 3
    total_cells = sum(len(b["seeds"]) for b in campaign["blocks"].values())
    assert total_cells == 3 * N_PAIRED_SEEDS == 480
    assert campaign["lifecycle_status"] == "declared_pre_execution"
    assert campaign["image_digest"] is None
    assert campaign["engine_git_sha"] is None
    assert campaign["engine_tree_sha256"] is None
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


def test_regime13_short_epoch_local_smoke_end_to_end(tmp_path: Path) -> None:
    out_root = tmp_path / "regime13_smoke"
    for block_id in (
        "clinical_only_end34_disembark_t1944",
        "clinical_only_end34_disembark_t2320",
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
        target = write_regime13_cell_payload(payload, out_root / block_id, block_id, SEED_BASE)
        assert target.is_file()

    val = validate_directory(out_root, allow_short_epochs=True, require_pinned=False)
    assert val["valid"] is True, val["errors"]
    assert val["cells_checked"] == 2

    readout = reduce_regime13_directory(out_root, allow_short_epochs=True, require_pinned=False)
    assert readout["validation"]["valid"] is True
    assert readout["firewall"]["theta_selection_performed"] is False
    assert readout["firewall"]["mizumoto_day31_t4_contract_unchanged"] is True
    assert readout["firewall"]["gm_blind_val_02_sealed"] is True
    assert "low_to_mid" in readout["paired_theta_slopes"]
    assert readout["diagnostic_onset_linkage_crosswalk"] is not None

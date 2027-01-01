"""Frozen contract tests for the COVID DECOMP-02b arm_2_3 theta bracket."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from campaigns.covid.dp_route_decomp_02b_theta_bracket import (
    INTERIOR_THETAS,
    SEED_START,
    SEEDS_PER_THETA,
    TOTAL_CELLS,
)
from campaigns.covid.dp_route_decomp_02b_theta_bracket.readout import _paired_adjacent_diagnostics
from campaigns.covid.dp_route_decomp_02b_theta_bracket.runner import (
    bracket_artifact_name,
    load_bracket_design,
    validate_bracket_coordinate,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
CAMPAIGN_PATH = REPO_ROOT / "campaigns/covid/dp_route_decomp_02b_theta_bracket/campaign.json"
DESIGN_PATH = REPO_ROOT / "campaigns/covid/dp_route_decomp_02b_theta_bracket/design.json"


def test_theta_bracket_frozen_manifest_contract() -> None:
    campaign = json.loads(CAMPAIGN_PATH.read_text(encoding="utf-8"))
    design = json.loads(DESIGN_PATH.read_text(encoding="utf-8"))

    assert campaign["name"] == "covid_dp_route_decomp_02b_theta_bracket"
    assert campaign["status"] == "completed"
    assert campaign["lifecycle_status"] == "executed_matrix_complete"
    assert campaign["campaign_class"] == "exploratory_diagnostic"
    assert campaign["s3_prefix"] == "campaign/covid_dp_route_decomp_02b_theta_bracket/"
    assert campaign["protocols_path"] == "data/config/protocols_covid_dp_dedicated.json"
    assert campaign["require_image_digest"] is True
    assert campaign["runtime_block_args"] is True
    assert campaign["firewall"] == {
        "gm_blind_val_02_sealed": True,
        "forbidden_targets": ["covid.H5", "covid.T3"],
        "theta_selection_performed": False,
    }

    assert design["campaign_id"] == "COVID-DP-ROUTE-DECOMP-02B-THETA-BRACKET-01"
    assert design["arm_id"] == "arm_2_3_agnostic"
    assert design["stratum"] == "ashore"
    assert design["interior_thetas"] == list(INTERIOR_THETAS)
    assert design["theta_reference_endpoints"]["lower"] == pytest.approx(1780.0)
    assert design["theta_reference_endpoints"]["upper"] == pytest.approx(3160.0)
    assert all(1780.0 < theta < 3160.0 for theta in INTERIOR_THETAS)
    assert design["inference_plan"]["theta_selection_performed"] is False

    blocks = campaign["blocks"]
    assert len(blocks) == len(INTERIOR_THETAS) == 12
    assert sum(len(block["seeds"]) for block in blocks.values()) == TOTAL_CELLS == 1920
    expected_thetas = {f"arm_2_3_agnostic_t{int(theta)}_ashore": theta for theta in INTERIOR_THETAS}
    assert {name: block["args"]["theta"] for name, block in blocks.items()} == expected_thetas


def test_theta_bracket_seed_policy_is_paired_fresh_and_exact() -> None:
    campaign = json.loads(CAMPAIGN_PATH.read_text(encoding="utf-8"))
    blocks = campaign["blocks"]
    expected_seeds = list(range(SEED_START, SEED_START + SEEDS_PER_THETA))

    assert all(block["seeds"] == expected_seeds for block in blocks.values())
    assert len(set(expected_seeds)) == SEEDS_PER_THETA == 160

    prior_or_reserved = set(range(20200205, 20200325))
    prior_or_reserved.update(range(20200401, 20201181))
    assert not (set(expected_seeds) & prior_or_reserved)

    for name, block in blocks.items():
        theta = block["args"]["theta"]
        tag = str(int(theta))
        assert name == f"arm_2_3_agnostic_t{tag}_ashore"
        assert block["artifact"] == f"cell_arm_2_3_agnostic_t{tag}_ashore_{{seed}}.json"
        assert bracket_artifact_name("arm_2_3_agnostic", theta, "ashore", expected_seeds[0]) == block["artifact"].format(
            seed=expected_seeds[0],
            platform="diamond_princess",
        )
        if name == "arm_2_3_agnostic_t2425_ashore":
            assert block["prereceipt_canary_sizes"] == [160]
        else:
            assert "prereceipt_canary_sizes" not in block


def test_theta_bracket_coordinate_validation_fail_closed() -> None:
    design = load_bracket_design(DESIGN_PATH)
    valid = {
        "arm_id": "arm_2_3_agnostic",
        "theta": INTERIOR_THETAS[0],
        "seed": SEED_START,
        "stratum": "ashore",
    }
    validate_bracket_coordinate(design, **valid)

    for key, value in (
        ("arm_id", "arm_3_puhach_corr"),
        ("theta", 1780.0),
        ("seed", SEED_START - 1),
        ("stratum", "aboard"),
    ):
        bad = dict(valid)
        bad[key] = value
        with pytest.raises(ValueError):
            validate_bracket_coordinate(design, **bad)


def test_paired_adjacent_diagnostics_empty_cells_fail_closed_shape() -> None:
    rows = _paired_adjacent_diagnostics({}, INTERIOR_THETAS)
    assert len(rows) == len(INTERIOR_THETAS) - 1
    assert rows[0]["theta_lo"] == pytest.approx(INTERIOR_THETAS[0])
    assert rows[0]["theta_hi"] == pytest.approx(INTERIOR_THETAS[1])
    assert rows[0]["metrics"]["capture_serial_icc"]["n_founder_at_both_paired_seeds"] == 0

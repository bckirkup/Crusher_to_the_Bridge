"""Tests for zero-epoch pre-voyage seed banks and importance weighting."""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import math
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import yaml

from picard_framework.analysis.norovirus_receipt_probe import (
    FoodReceiptStreamProbe,
    _draw_spec,
)
from picard_framework.analysis.pre_voyage_seed_bank import (
    NULL_STRATUM,
    ConditionalStratumEstimate,
    SeedScanWindow,
    combine_conditional_estimates,
    multinomial_probability_covariance,
    scan_seed_bank,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
REGIME1_DIR = REPO_ROOT / "campaigns/noro/regime1_exploratory_v1"


def _load_isolated(path: Path, name: str) -> Any:
    saved_path = list(sys.path)
    saved_design = sys.modules.get("design")
    try:
        sys.path.insert(0, str(path.parent))
        sys.modules.pop("design", None)
        spec = importlib.util.spec_from_file_location(name, path)
        assert spec is not None
        assert spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path[:] = saved_path
        if saved_design is not None:
            sys.modules["design"] = saved_design
        else:
            sys.modules.pop("design", None)


def _production_probe() -> FoodReceiptStreamProbe:
    cfg = yaml.safe_load(
        (REPO_ROOT / "crusher_labs/config.yaml").read_text(encoding="utf-8"),
    )
    profiles = json.loads(
        (REPO_ROOT / "data/pathogens/active_profiles.json").read_text(encoding="utf-8"),
    )["pathogens"]
    profile = next(p for p in profiles if p["pathogen_id"] == "norwalk_gi")
    return FoodReceiptStreamProbe.from_transmission_config(
        cfg["transmission"],
        profile,
    )


def test_production_probe_replays_regime1_positive_seed_contract() -> None:
    """The scanner reproduces the committed Regime-1 first-positive scan."""
    design = _load_isolated(
        REGIME1_DIR / "design.py",
        "_test_regime1_design_seed_bank",
    )
    probe = _production_probe()
    observed = {
        seed: probe.probe_seed(seed).detail["positive_item_lines"]
        for seed in design.FOOD_RECEIPT_EXPECTED_ITEM_LINES
    }
    assert observed == {
        seed: list(lines)
        for seed, lines in design.FOOD_RECEIPT_EXPECTED_ITEM_LINES.items()
    }
    null_seed = 21001
    null_result = probe.probe_seed(null_seed)
    assert null_result.stratum == NULL_STRATUM
    assert null_result.draw_count == 7
    assert null_result.negative_draw_count == 7
    assert null_result.positive_draw_sha256 != null_result.negative_draw_sha256


def test_zero_epoch_scanner_matches_live_receipt_planner(tmp_path: Path) -> None:
    """Representative seeds reproduce the engine planner's item-line pending set."""
    from engines.transmission_core import _COMMON_SOURCE_STREAM_KEY
    from picard_framework.simulation.ship_simulation import ShipSimulation
    from tools.diag.instrument_common import materialized_picard_spec

    design = _load_isolated(
        REGIME1_DIR / "design.py",
        "_test_regime1_design_live_receipt_probe",
    )
    cell_module = _load_isolated(
        REGIME1_DIR / "cell.py",
        "_test_regime1_cell_live_receipt_probe",
    )
    sample_cell = next(
        cell for cell in design.MATRIX
        if cell["cohort_type"] == "food_only_receipt_conditioned"
        and cell["hull"]["hull_label"] == "expedition_cruise_450"
    )
    spec = cell_module.build_spec(
        sample_cell,
        tmp_path / "line_list.json",
        epochs_override=1,
    )
    with materialized_picard_spec(spec, REPO_ROOT) as run_spec:
        with contextlib.redirect_stdout(io.StringIO()):
            sim = ShipSimulation(run_spec, display=False)
            sim.initialize()
        probe = FoodReceiptStreamProbe.from_transmission_config(
            sim.cfg["transmission"],
            sim.pathogen_profiles[design.PATHOGEN_ID],
        )
        tc = sim.tx_core
        for seed in (21001, 21377, 21589, 24240):
            tc._cs_seed_seq = np.random.SeedSequence(
                seed,
                spawn_key=(_COMMON_SOURCE_STREAM_KEY,),
            )
            tc._cs_rng = np.random.default_rng(tc._cs_seed_seq)
            tc._cs_rates = {}
            tc._cs_receipt_counter = 0
            tc._cs_draw_voyage_rates()
            plan = tc._cs_plan_receipt_for_pathogen(
                design.PATHOGEN_ID,
                tc._cs_rates[design.PATHOGEN_ID],
                tc._cs_ps_lot_layer_mode,
                ["buffet"],
            )
            live_items = tuple(row["item_label"] for _, row in plan["pending"])
            probed = probe.probe_seed(seed)
            assert tuple(probed.detail["positive_item_lines"]) == live_items
            assert probed.detail["voyage_rate_draws"] == plan["rates"]
            assert probed.detail["q_line_draws"] == plan["specs"]
            assert probed.detail["prevalence_scale_draw"] == plan["scale"]
            live_rows = tuple(plan["rows"])
            probe_rows = tuple(probed.detail["receipt_rows"])
            assert tuple(row["contamination"] for row in probe_rows) == tuple(
                row["contamination"] for row in live_rows
            )
            assert tuple(row["uniform"] for row in probe_rows) == tuple(
                row["contamination_draw_uniform"] for row in live_rows
            )
            assert tuple(row["q_line"] for row in probe_rows) == tuple(
                row["q_line"] for row in live_rows
            )


def test_scan_seed_bank_is_deterministic_and_accounts_for_fixed_windows() -> None:
    probe = _production_probe()
    windows = [
        SeedScanWindow("shellfish", 21370, 21420, 1),
        SeedScanWindow("fresh_produce", 21580, 21600, 1),
        SeedScanWindow("salad_leaf", 24230, 24250, 1),
    ]
    first = scan_seed_bank(
        probe,
        windows,
        bank_id="test-bank",
        bank_version="v1",
    ).manifest
    second = scan_seed_bank(
        probe,
        windows,
        bank_id="test-bank",
        bank_version="v1",
    ).manifest
    assert first == second
    assert [row["selected_seeds"] for row in first["windows"]] == [
        [21377],
        [21589],
        [24240],
    ]
    assert first["zero_epoch_contract"]["outcome_peeking"] == "impossible_by_contract"
    for row in first["windows"]:
        counts = row["stratum_counts"]
        assert sum(counts.values()) == row["candidates_evaluated"]
        assert sum(row["empirical_stratum_rates"].values()) == pytest.approx(1.0)
        assert len(row["scan_draws_sha256"]) == 64
        assert len(row["negative_draws_sha256"]) == 64
        assert row["selected"]
        assert "receipt_rows" not in row["selected"][0]["detail"]
        assert "positive_item_lines" in row["selected"][0]["detail"]
    analytic = first["pooled"]["analytic_stratum_probabilities"]
    assert sum(analytic.values()) == pytest.approx(1.0)
    assert set(analytic) == {
        "shellfish",
        "salad_leaf",
        "fresh_produce",
        NULL_STRATUM,
    }


def test_scan_windows_fail_closed_on_overlap_or_unmet_quota() -> None:
    probe = _production_probe()
    overlapping = [
        SeedScanWindow("shellfish", 100, 200, 0),
        SeedScanWindow("fresh_produce", 200, 300, 0),
    ]
    with pytest.raises(ValueError, match="disjoint"):
        scan_seed_bank(probe, overlapping, bank_id="x", bank_version="v")
    impossible = [SeedScanWindow("shellfish", 21001, 21100, 1)]
    with pytest.raises(ValueError, match="yielded 0 qualifiers"):
        scan_seed_bank(probe, impossible, bank_id="x", bank_version="v")


def _closed_form_probe() -> FoodReceiptStreamProbe:
    return FoodReceiptStreamProbe(
        pathogen_id="norwalk_gi",
        source_id="test_source",
        lot_layer_mode="single_line_receipt",
        preparation_survival_mode="raw_rte_only",
        prevalence_scale_spec=0.5,
        receipts_per_item_line_spec=None,
        q_source_by_item_line={
            "shellfish": {"prevalence": 0.2, "implicated_share": 1.0},
            "salad_leaf": {"prevalence": 0.4, "implicated_share": 1.0},
            "fresh_produce": {"prevalence": 0.6, "implicated_share": 1.0},
        },
        rate_names=(),
        rate_specs={},
    )


def test_canonical_first_analytic_probabilities_closed_form() -> None:
    probabilities = _closed_form_probe().analytic_stratum_probabilities()
    assert probabilities["shellfish"] == pytest.approx(0.1)
    assert probabilities["salad_leaf"] == pytest.approx(0.9 * 0.2)
    assert probabilities["fresh_produce"] == pytest.approx(0.9 * 0.8 * 0.3)
    assert probabilities[NULL_STRATUM] == pytest.approx(0.9 * 0.8 * 0.7)
    assert sum(probabilities.values()) == pytest.approx(1.0)


def test_multi_receipt_analytic_probabilities_fail_closed() -> None:
    probe = replace(
        _closed_form_probe(),
        lot_layer_mode="declared_receipts",
        receipts_per_item_line_spec=2,
    )

    with pytest.raises(ValueError, match="single_line_receipt"):
        probe.analytic_stratum_probabilities()
    with pytest.raises(ValueError, match="single_line_receipt"):
        probe.probe_seed(21001)


def test_fixed_probability_importance_weighting_closed_form() -> None:
    combined = combine_conditional_estimates(
        [
            ConditionalStratumEstimate("positive", 10.0, 0.04),
            ConditionalStratumEstimate(NULL_STRATUM, 2.0, 0.01),
        ],
        {"positive": 0.2, NULL_STRATUM: 0.8},
    )
    assert combined["unconditional_mean"] == pytest.approx(3.6)
    assert combined["variance"] == pytest.approx(0.008)
    assert combined["standard_error"] == pytest.approx(np.sqrt(0.008))


def test_estimated_probability_exact_moment_propagation_closed_form() -> None:
    """Two-stratum Bernoulli-style covariance gives Var(2+8P)=64 Var(P)."""
    covariance = np.asarray([
        [0.0016, -0.0016],
        [-0.0016, 0.0016],
    ])
    combined = combine_conditional_estimates(
        [
            ConditionalStratumEstimate("positive", 10.0, 0.0),
            ConditionalStratumEstimate(NULL_STRATUM, 2.0, 0.0),
        ],
        {"positive": 0.2, NULL_STRATUM: 0.8},
        probability_covariance=covariance,
    )
    assert combined["unconditional_mean"] == pytest.approx(3.6)
    assert combined["variance"] == pytest.approx(0.1024)


def test_importance_weighting_fails_closed_on_incomplete_inputs() -> None:
    estimates = [ConditionalStratumEstimate("positive", 1.0, 0.0)]
    with pytest.raises(ValueError, match="missing conditional estimates"):
        combine_conditional_estimates(
            estimates,
            {"positive": 0.5, NULL_STRATUM: 0.5},
        )
    unknown_estimates = [ConditionalStratumEstimate("extra", 1.0, 0.0)]
    with pytest.raises(ValueError, match="unknown strata"):
        combine_conditional_estimates(
            unknown_estimates,
            {"positive": 1.0},
        )
    with pytest.raises(ValueError, match="sum to 1"):
        combine_conditional_estimates(
            estimates,
            {"positive": 0.5},
        )


def test_multinomial_covariance_is_valid_and_ordered() -> None:
    probabilities, covariance = multinomial_probability_covariance({
        "positive": 2,
        NULL_STRATUM: 8,
    })
    assert probabilities == {"positive": pytest.approx(0.2), NULL_STRATUM: pytest.approx(0.8)}
    assert covariance.shape == (2, 2)
    assert np.allclose(covariance, covariance.T)
    assert np.linalg.eigvalsh(covariance).min() >= -1e-12


def test_scan_seed_bank_validates_window_and_bank_metadata() -> None:
    probe = _production_probe()
    empty_stratum_window = [SeedScanWindow("", 1, 2, 0)]
    reversed_window = [SeedScanWindow("shellfish", 2, 1, 0)]
    negative_quota_window = [SeedScanWindow("shellfish", 1, 2, -1)]
    valid_window = [SeedScanWindow("shellfish", 1, 2, 0)]
    with pytest.raises(ValueError, match="non-empty stratum"):
        scan_seed_bank(probe, empty_stratum_window, bank_id="x", bank_version="v")
    with pytest.raises(ValueError, match="reversed seeds"):
        scan_seed_bank(probe, reversed_window, bank_id="x", bank_version="v")
    with pytest.raises(ValueError, match="negative quota"):
        scan_seed_bank(probe, negative_quota_window, bank_id="x", bank_version="v")
    with pytest.raises(ValueError, match="bank_id and bank_version"):
        scan_seed_bank(probe, valid_window, bank_id="", bank_version="v")


def test_shared_scale_analytic_probabilities_use_exact_raw_moments() -> None:
    probe = replace(
        _closed_form_probe(),
        prevalence_scale_spec=[0.5, 1.0],
        q_source_by_item_line={
            "shellfish": {"prevalence": 1.0, "implicated_share": 1.0},
            "salad_leaf": {"prevalence": 1.0, "implicated_share": 1.0},
            "fresh_produce": {"prevalence": 0.0, "implicated_share": 1.0},
        },
    )
    probabilities = probe.analytic_stratum_probabilities()
    assert probabilities["shellfish"] == pytest.approx(0.75)
    assert probabilities["salad_leaf"] == pytest.approx(0.75 - 7.0 / 12.0)
    assert probabilities[NULL_STRATUM] == pytest.approx(1.0 / 12.0)
    assert probabilities["fresh_produce"] == pytest.approx(0.0)
    assert sum(probabilities.values()) == pytest.approx(1.0)


def test_probe_analytic_fail_closed_and_service_ineligible_contracts() -> None:
    fallback = replace(_closed_form_probe(), q_source_by_item_line=None)
    with pytest.raises(ValueError, match="fallback common q_source"):
        fallback.analytic_stratum_probabilities()

    unsupported = replace(
        _closed_form_probe(),
        prevalence_scale_spec=1.0,
        q_source_by_item_line={
            "shellfish": {"prevalence": 2.0, "implicated_share": 1.0},
        },
    )
    with pytest.raises(ValueError, match="exceeds"):
        unsupported.analytic_stratum_probabilities()

    no_venues = replace(
        _closed_form_probe(),
        prevalence_scale_spec=1.0,
        service_venues_present=False,
    )
    assert no_venues.analytic_stratum_probabilities() == {NULL_STRATUM: 1.0}
    no_venue_result = no_venues.probe_seed(21001)
    assert no_venue_result.stratum == NULL_STRATUM
    assert no_venue_result.detail["positive_item_lines"] == []

    non_service = replace(
        _closed_form_probe(),
        prevalence_scale_spec=1.0,
        q_source_by_item_line={
            "shellfish": {"prevalence": 0.0, "implicated_share": 1.0},
            "deli": {"prevalence": 1.0, "implicated_share": 1.0},
        },
    )
    non_service_result = non_service.probe_seed(21001)
    deli_row = next(
        row for row in non_service_result.detail["receipt_rows"]
        if row["item_line"] == "deli"
    )
    assert deli_row["contamination"] == "rna_positive_noninfectious"
    assert non_service_result.stratum == NULL_STRATUM


def test_probe_configuration_and_draw_edge_contracts() -> None:
    with pytest.raises(ValueError, match="provisioned_source"):
        FoodReceiptStreamProbe.from_transmission_config(
            {"common_source": {"lot_mint_model": "off"}},
            {"common_source_events": {}},
        )

    probe = replace(
        _closed_form_probe(),
        rate_names=("lot_servings", "lot_extent_windows", "q_source"),
        rate_specs={
            "lot_servings": [10.0, 100.0],
            "lot_extent_windows": [2.0, 4.0],
            "q_source": 0.25,
        },
    )
    rng = np.random.default_rng(17)
    loguniform = probe._draw_rate(rng, "lot_servings")
    integer = probe._draw_rate(rng, "lot_extent_windows")
    scalar = probe._draw_rate(rng, "q_source")
    assert 10.0 <= loguniform <= 100.0
    assert integer in {2.0, 3.0, 4.0}
    assert scalar == pytest.approx(0.25)

    degenerate_range_rng = np.random.default_rng(19)
    assert _draw_spec(degenerate_range_rng, [0.5, 0.5]) == pytest.approx(0.5)
    assert degenerate_range_rng.random() != pytest.approx(
        np.random.default_rng(19).random(),
    )
    scalar_rng = np.random.default_rng(19)
    assert _draw_spec(scalar_rng, 0.5) == pytest.approx(0.5)
    assert scalar_rng.random() == pytest.approx(np.random.default_rng(19).random())


def test_importance_weighting_covariance_and_failure_contracts() -> None:
    estimates = [
        ConditionalStratumEstimate("positive", 10.0, 0.04),
        ConditionalStratumEstimate(NULL_STRATUM, 2.0, 0.01),
    ]
    probabilities = {"positive": 0.5, NULL_STRATUM: 0.5}
    estimate_covariance = np.asarray([
        [0.01, 0.01],
        [0.01, 0.04],
    ])
    correlated = combine_conditional_estimates(
        estimates,
        probabilities,
        estimate_covariance=estimate_covariance,
    )
    assert correlated["variance"] == pytest.approx(0.0175)

    duplicate = [estimates[0], estimates[0]]
    with pytest.raises(ValueError, match="duplicate conditional"):
        combine_conditional_estimates(duplicate, probabilities)
    nonfinite = [ConditionalStratumEstimate("positive", math.inf, 0.0), estimates[1]]
    with pytest.raises(ValueError, match="must be finite"):
        combine_conditional_estimates(nonfinite, probabilities)
    negative_variance = [ConditionalStratumEstimate("positive", 1.0, -1.0), estimates[1]]
    with pytest.raises(ValueError, match="non-negative"):
        combine_conditional_estimates(negative_variance, probabilities)
    bad_diagonal = np.asarray([
        [0.05, 0.0],
        [0.0, 0.01],
    ])
    with pytest.raises(ValueError, match="diagonal"):
        combine_conditional_estimates(
            estimates,
            probabilities,
            estimate_covariance=bad_diagonal,
        )


def test_covariance_inputs_fail_closed() -> None:
    estimates = [
        ConditionalStratumEstimate("positive", 10.0, 0.0),
        ConditionalStratumEstimate(NULL_STRATUM, 2.0, 0.0),
    ]
    probabilities = {"positive": 0.5, NULL_STRATUM: 0.5}
    with pytest.raises(ValueError, match="shape"):
        combine_conditional_estimates(
            estimates,
            probabilities,
            probability_covariance=np.asarray([[0.0]]),
        )
    with pytest.raises(ValueError, match="symmetric"):
        combine_conditional_estimates(
            estimates,
            probabilities,
            probability_covariance=np.asarray([[0.0, 0.1], [0.0, 0.0]]),
        )
    with pytest.raises(ValueError, match="positive semidefinite"):
        combine_conditional_estimates(
            estimates,
            probabilities,
            probability_covariance=np.asarray([[1.0, 2.0], [2.0, 1.0]]),
        )
    with pytest.raises(ValueError, match="positive total"):
        multinomial_probability_covariance({"positive": 0, NULL_STRATUM: 0})
    invalid_count_sets = (
        {"positive": -1, NULL_STRATUM: 2},
        {"positive": 1.5, NULL_STRATUM: 2},
        {"positive": True, NULL_STRATUM: 2},
    )
    for counts in invalid_count_sets:
        with pytest.raises(ValueError, match="non-negative integers"):
            multinomial_probability_covariance(counts)

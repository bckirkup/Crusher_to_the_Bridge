"""Tests for Norovirus Option A route-accounting parity, outbreak telemetry, and renewal boarding."""

from __future__ import annotations

import copy
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import pytest

from picard_framework.analysis.boarding_stream_probe import (
    STRATUM_ASYM_ONLY,
    STRATUM_NULL_NO_FOUNDER,
    STRATUM_SYM_FOUNDER,
    BoardingStreamProbe,
)
from picard_framework.analysis.norovirus_a3_food import (
    check_route_accounting_parity,
    evaluate_option_a_food_contract,
    importance_weighted_renewal_a5_with_bootstrap_ci,
    summarize_secondary_fomite_hubs_across_cells,
)
from picard_framework.analysis.pre_voyage_seed_bank import (
    ConditionalStratumEstimate,
    combine_conditional_estimates,
)
from picard_framework.simulation.ship_simulation import ShipSimulation
from tools.diag.instrument_common import materialized_picard_spec

REPO_ROOT = Path(__file__).resolve().parents[1]
CAMPAIGN_DIR = REPO_ROOT / "campaigns" / "noro" / "regime1_option_a_renewal_v1"


def _load_campaign_module(filename: str, mod_name: str) -> Any:
    saved_path = list(sys.path)
    missing = object()
    previous_runtime = sys.modules.get("_runtime", missing)
    sys.modules.pop("_runtime", None)
    try:
        if str(CAMPAIGN_DIR) not in sys.path:
            sys.path.insert(0, str(CAMPAIGN_DIR))
        spec = importlib.util.spec_from_file_location(mod_name, CAMPAIGN_DIR / filename)
        assert spec is not None
        assert spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        sys.modules[mod_name] = mod
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path[:] = saved_path
        if previous_runtime is missing:
            sys.modules.pop("_runtime", None)
        else:
            sys.modules["_runtime"] = previous_runtime


def _norwalk_profile() -> dict[str, Any]:
    profiles = json.loads(
        (REPO_ROOT / "data" / "pathogens" / "active_profiles.json").read_text(encoding="utf-8"),
    )["pathogens"]
    return next(p for p in profiles if p["pathogen_id"] == "norwalk_gi")


def test_norwalk_hvac_airborne_multiplier_preserved() -> None:
    profile = _norwalk_profile()
    rem = profile["route_efficiency_multipliers"]
    assert float(rem["hvac_airborne"]) == pytest.approx(0.2)


def test_boarding_stream_probe_analytic_probabilities_and_observability() -> None:
    profile = _norwalk_profile()
    hulls = (
        ("expedition_cruise_450", 300, 150, True),
        ("classic_cruise_1900", 1350, 560, True),
        ("spirit_cruise_3000", 2100, 900, False),
        ("explorer_seas_06", 3245, 1183, False),
        ("mega_cruise_5000", 5000, 2000, False),
    )
    for hull_label, n_pax, n_crew, expect_null_obs in hulls:
        probe = BoardingStreamProbe.from_pathogen_profile(
            profile, hull_label=hull_label, n_pax=n_pax, n_crew=n_crew,
        )
        probs = probe.analytic_stratum_probabilities()
        assert set(probs) == {
            STRATUM_SYM_FOUNDER,
            STRATUM_ASYM_ONLY,
            STRATUM_NULL_NO_FOUNDER,
        }
        assert sum(probs.values()) == pytest.approx(1.0, abs=1e-12)
        assert probe.null_stratum_observable() is expect_null_obs
        obs_strata = probe.observable_strata()
        assert (STRATUM_NULL_NO_FOUNDER in obs_strata) is expect_null_obs
        ctx = probe.manifest_context()
        assert ctx["rng_stream_key"] == "0xb0ad"
        assert ctx["rng_count_subkey"] == "0xc001"
        res1 = probe.probe_seed(400001)
        res2 = probe.probe_seed(400001)
        assert res1 == res2


def test_check_route_accounting_parity_exact_and_detects_drift() -> None:
    row = {
        "route_count_food": 12,
        "route_count_fomite": 20,
        "route_count_direct_contact": 5,
        "route_count_caregiver": 2,
        "route_count_emesis_aerosol": 1,
        "route_count_flush_aerosol": 0,
        "route_count_hvac_airborne": 0,
        "route_count_droplet": 0,
        "route_count_aerosol": 0,
        "route_count_environmental_source": 0,
        "route_count_other": 0,
    }
    cs = {"infections": 10, "handler_food_infections": 2}
    sf = {
        "total_secondary_events": 28,
        "by_pathway_family": {
            "fomite": {"total": 20, "day3_6": 12},
            "direct_contact": {"total": 5, "day3_6": 2},
            "caregiver": {"total": 2, "day3_6": 1},
            "emesis_aerosol": {"total": 1, "day3_6": 0},
        },
    }
    ok = check_route_accounting_parity(row, cs, sf)
    assert ok["parity_ok"] is True
    assert ok["dropped_events"] == 0
    assert ok["mismatches"] == {}

    broken = check_route_accounting_parity(row, {"infections": 10, "handler_food_infections": 0}, sf)
    assert broken["parity_ok"] is False
    assert broken["dropped_events"] == 2
    assert "food" in broken["mismatches"]


def test_evaluate_option_a_food_contract_uses_real_combine_conditional_estimates() -> None:
    rows = [
        {
            "cohort_type": "food_only_receipt_conditioned",
            "hull_label": "classic_cruise_1900",
            "stratum": "shellfish",
            "vsp_posted": True,
            "pax_reported_ar": 0.04,
            "food3_primary_food_onsets": 80,
            "food3_day0_2_food_onsets": 64,
            "food3_secondary_nonfood_onsets": 40,
            "route_count_food": 80,
            "route_count_fomite": 40,
            "route_count_flush_aerosol": 0,
            "route_count_hvac_airborne": 0,
            "age_ineligible_reported_count": 0,
        },
        {
            "cohort_type": "food_only_receipt_conditioned",
            "hull_label": "classic_cruise_1900",
            "stratum": "salad_leaf",
            "vsp_posted": False,
            "pax_reported_ar": 0.01,
            "food3_primary_food_onsets": 40,
            "food3_day0_2_food_onsets": 32,
            "food3_secondary_nonfood_onsets": 20,
            "route_count_food": 40,
            "route_count_fomite": 20,
            "route_count_flush_aerosol": 0,
            "route_count_hvac_airborne": 0,
            "age_ineligible_reported_count": 0,
        },
        {
            "cohort_type": "food_only_receipt_conditioned",
            "hull_label": "classic_cruise_1900",
            "stratum": "fresh_produce",
            "vsp_posted": False,
            "pax_reported_ar": 0.01,
            "food3_primary_food_onsets": 40,
            "food3_day0_2_food_onsets": 32,
            "food3_secondary_nonfood_onsets": 20,
            "route_count_food": 40,
            "route_count_fomite": 20,
            "route_count_flush_aerosol": 0,
            "route_count_hvac_airborne": 0,
            "age_ineligible_reported_count": 0,
        },
    ]
    parity_ok = [{"parity_ok": True, "dropped_events": 0} for _ in rows]
    real_low_est = combine_conditional_estimates(
        [
            ConditionalStratumEstimate("shellfish", mean=0.45, variance=0.01),
            ConditionalStratumEstimate("salad_leaf", mean=0.30, variance=0.01),
            ConditionalStratumEstimate("fresh_produce", mean=0.25, variance=0.01),
            ConditionalStratumEstimate("null", mean=0.0, variance=0.0),
        ],
        {"shellfish": 0.001, "salad_leaf": 0.0005, "fresh_produce": 0.0005, "null": 0.998},
    )
    assert "unconditional_mean" in real_low_est
    passed = evaluate_option_a_food_contract(
        rows,
        unconditional_posting_estimate=real_low_est,
        parity_checks=parity_ok,
    )
    assert passed["contract_id"] == "FOOD-1-OPTION-A"
    assert passed["pass"] is True
    assert passed["unconditional_posting_mean"] == pytest.approx(real_low_est["unconditional_mean"])
    assert passed["effective_unconditional_posting_ceiling"] == pytest.approx(0.002 * 0.5)
    assert passed["day0_2_food_share"] == pytest.approx(0.8)
    assert passed["crew_only_leaks"] == 0
    assert passed["crew_only_posted_rows_in_food_option_a"] == 0

    # Wrong-key dict must fail closed (never silently accepted).
    wrong_key = evaluate_option_a_food_contract(
        rows,
        unconditional_posting_estimate={"mean": 0.0005},
        parity_checks=parity_ok,
    )
    assert wrong_key["unconditional_posting_mean"] is None
    assert wrong_key["pass"] is False

    real_high_est = combine_conditional_estimates(
        [
            ConditionalStratumEstimate("shellfish", mean=0.90, variance=0.01),
            ConditionalStratumEstimate("salad_leaf", mean=0.80, variance=0.01),
            ConditionalStratumEstimate("fresh_produce", mean=0.70, variance=0.01),
            ConditionalStratumEstimate("null", mean=0.0, variance=0.0),
        ],
        {"shellfish": 0.001, "salad_leaf": 0.0005, "fresh_produce": 0.0005, "null": 0.998},
    )
    failed_posting = evaluate_option_a_food_contract(
        rows,
        unconditional_posting_estimate=real_high_est,
        parity_checks=parity_ok,
    )
    assert failed_posting["pass"] is False
    assert failed_posting["checks"]["unconditional_posting_le_ceiling"] is False

    failed_parity = evaluate_option_a_food_contract(
        rows,
        unconditional_posting_estimate=real_low_est,
        parity_checks=[{"parity_ok": False, "dropped_events": 3}],
    )
    assert failed_parity["pass"] is False
    assert failed_parity["checks"]["route_accounting_parity_exact"] is False


def _synthetic_food_cell_row(cell: dict[str, Any], *, strict_posted: bool) -> dict[str, Any]:
    is_pos = cell["cohort_type"] == "food_only_receipt_conditioned"
    scale = 1 if is_pos else 0
    if strict_posted:
        pax_ar = 0.045
    elif is_pos:
        pax_ar = 0.015
    else:
        pax_ar = 0.0
    return {
        "cohort_type": cell["cohort_type"],
        "stratum": cell["stratum"],
        "seed": cell["seed"],
        "hull_label": cell["hull"]["hull_label"],
        "num_epochs": cell["hull"]["epochs"],
        "n_pax": cell["hull"]["passengers"],
        "n_crew": cell["hull"]["crew"],
        "ever_infected": 40 * scale,
        "ever_ill": 30 * scale,
        "vsp_posted": strict_posted,
        "pax_reported_ar": pax_ar,
        "food3_primary_food_onsets": 25 * scale,
        "food3_day0_2_food_onsets": 20 * scale,
        "food3_secondary_nonfood_onsets": 15 * scale,
        "route_count_food": 25 * scale,
        "route_count_fomite": 15 * scale,
        "route_count_flush_aerosol": 0,
        "age_ineligible_reported_count": 0,
        "route_count_hvac_airborne": 0,
    }


def test_complete_food_stratum_reduction_resolves_option_a_unconditional_posting() -> None:
    design = _load_campaign_module("design.py", "test_noro_opt_a_design_complete_food")
    red_mod = _load_campaign_module("reduce.py", "test_noro_opt_a_red_complete_food")
    rows: list[dict[str, Any]] = []
    parity_checks: list[dict[str, Any]] = []
    pos_seed_rank = {
        seed: idx for idx, seed in enumerate(design.POSITIVE_RECEIPT_SEEDS)
    }
    for cell in design.MATRIX[: design.FOOD_TOTAL_CELL_COUNT]:
        is_pos = cell["cohort_type"] == "food_only_receipt_conditioned"
        strict_posted = is_pos and (pos_seed_rank[int(cell["seed"])] % 5 < 2)
        rows.append(_synthetic_food_cell_row(cell, strict_posted=strict_posted))
        parity_checks.append({"parity_ok": True, "dropped_events": 0})
    report = red_mod.build_food_option_a_report(rows, parity_checks, allow_short_epochs=False)
    contract = report["option_a_contract"]
    assert contract["unconditional_posting_mean"] is not None
    assert 0.0 < contract["unconditional_posting_mean"] <= contract["effective_unconditional_posting_ceiling"]
    assert contract["checks"]["food_block_complete"] is True
    assert contract["checks"]["food_cells_full_length"] is True
    assert contract["checks"]["conditional_posting_le_ceiling"] is True
    assert contract["checks"]["unconditional_posting_le_ceiling"] is True
    assert contract["checks"]["crew_only_leaks_zero"] is True
    assert contract["crew_only_posted_rows_in_food_option_a"] == 0
    assert contract["pass"] is True

    # Pooled replicate counts must count distinct 5-hull seed panels (4/3/3/2), not hull rows (20/15/15/10).
    pooled_post = report["importance_weighted_metrics"]["vsp_posted"]["pooled"]
    assert pooled_post["replicate_unit"] == "distinct_complete_5_hull_seed_panels"
    assert pooled_post["replicate_counts"] == {
        "fresh_produce": 3,
        "null": 2,
        "salad_leaf": 3,
        "shellfish": 4,
    }
    assert all(not seeds for seeds in pooled_post["incomplete_seed_panels"].values())

    # Short-epoch runs withhold pass while keeping provisional metrics.
    short_report = red_mod.build_food_option_a_report(rows, parity_checks, allow_short_epochs=True)
    assert short_report["option_a_contract"]["checks"]["food_cells_full_length"] is False
    assert short_report["option_a_contract"]["pass"] is False

    # Partial Block A (one hull dropped) withholds pass and flags incomplete seed panels.
    partial_rows = [r for r in rows if r["hull_label"] != "mega_cruise_5000"]
    partial_parity = parity_checks[: len(partial_rows)]
    partial_report = red_mod.build_food_option_a_report(
        partial_rows, partial_parity, allow_short_epochs=False,
    )
    assert partial_report["option_a_contract"]["checks"]["food_block_complete"] is False
    assert partial_report["option_a_contract"]["pass"] is False
    partial_pooled = partial_report["importance_weighted_metrics"]["vsp_posted"]["pooled"]
    assert partial_pooled["status"] == "incomplete_conditional_replicates"
    assert len(partial_pooled["incomplete_seed_panels"]["shellfish"]) == 4

    # A single seed across all 5 hulls must count as 1 replicate, never satisfying >=2.
    one_seed_rows = [r for r in rows if r["seed"] == design.POSITIVE_RECEIPT_SEEDS[0]]
    one_seed_report = red_mod.build_food_option_a_report(
        one_seed_rows, parity_checks[: len(one_seed_rows)], allow_short_epochs=False,
    )
    one_pooled = one_seed_report["importance_weighted_metrics"]["vsp_posted"]["pooled"]
    assert one_pooled["replicate_counts"][design.POSITIVE_SEED_TO_STRATUM[design.POSITIVE_RECEIPT_SEEDS[0]]] == 1
    assert one_pooled["status"] == "incomplete_conditional_replicates"


def test_null_only_scientific_receipt_rejected_while_operational_allowed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cell_mod = _load_campaign_module("cell.py", "test_noro_opt_a_cell_null_receipt")
    val_mod = _load_campaign_module("validate.py", "test_noro_opt_a_val_null_receipt")
    out_dir = tmp_path / "null_receipts"
    out_dir.mkdir()
    null_indexes = (50, 55)
    cells: dict[int, dict[str, Any]] = {}
    for idx in null_indexes:
        jp, _ = cell_mod.run_cell(idx, out_dir, epochs_override=2)
        cells[idx] = json.loads(jp.read_text(encoding="utf-8"))

    sci = val_mod.validate_cells(
        cells,
        len(null_indexes),
        expected_indexes=null_indexes,
        allow_short_epochs=True,
        operational_receipt=False,
    )
    assert sci["valid"] is False
    assert sci["canary_cells_validated"] == 0
    assert any("scientific receipt requires" in err for err in sci["errors"])

    ops = val_mod.validate_cells(
        cells,
        len(null_indexes),
        expected_indexes=null_indexes,
        allow_short_epochs=True,
        operational_receipt=True,
    )
    assert ops["valid"] is True, ops["errors"]
    assert "scientific_payload_contract" not in ops

    monkeypatch.setattr(
        val_mod,
        "_load_this_campaign_spec",
        lambda: {"scientific_payload_contract": "crusher/scientific-realization-nondegeneracy/v2"},
    )
    ops_v2 = val_mod.validate_cells(
        cells,
        len(null_indexes),
        expected_indexes=null_indexes,
        allow_short_epochs=True,
        operational_receipt=True,
    )
    assert ops_v2["valid"] is True, ops_v2["errors"]
    assert ops_v2["scientific_payload_contract"] == "crusher/scientific-realization-nondegeneracy/v2"


def test_realization_witness_v2_separates_sparse_outcome_collision(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cell_mod = _load_campaign_module("cell.py", "test_noro_opt_a_cell_realization_v2")
    val_mod = _load_campaign_module("validate.py", "test_noro_opt_a_val_realization_v2")
    out_dir = tmp_path / "realization_v2"
    out_dir.mkdir()

    cells: dict[int, dict[str, Any]] = {}
    json_paths: dict[int, Path] = {}
    for idx in (113, 118):
        json_path, _ = cell_mod.run_cell(idx, out_dir, epochs_override=2)
        json_paths[idx] = json_path
        cells[idx] = json.loads(json_path.read_text(encoding="utf-8"))

    # Controlled sparse-outcome collision: two independent classic asym-only
    # runs retain their distinct attested boarding-count realizations, while
    # the outcome surface of index 118 is set equal to index 113.  This tests
    # the v2 separation invariant without depending on a naturally recurring
    # stochastic two-epoch collision.
    original_row = copy.deepcopy(cells[118]["row"])
    cells[118]["row"] = copy.deepcopy(cells[113]["row"])
    cells[118]["config_witness"] = copy.deepcopy(cells[113]["config_witness"])
    for key in val_mod._base._IDENTITY_ROW_KEYS:
        if key in original_row:
            cells[118]["row"][key] = original_row[key]
    json_paths[118].write_text(json.dumps(cells[118], indent=2) + "\n", encoding="utf-8")
    assert val_mod._base._canonical_scientific_payload(cells[113]) == val_mod._base._canonical_scientific_payload(cells[118])
    assert val_mod._base.canonical_scientific_payload_realization_v2(cells[113]) != val_mod._base.canonical_scientific_payload_realization_v2(cells[118])

    legacy_validation = val_mod.validate_cells(
        cells,
        2,
        expected_indexes=(113, 118),
        allow_short_epochs=True,
        operational_receipt=True,
    )
    assert legacy_validation["valid"] is False
    assert "scientific payload hashes are duplicated across cells" in legacy_validation["errors"]
    assert "scientific_payload_contract" not in legacy_validation

    monkeypatch.setattr(
        val_mod,
        "_load_this_campaign_spec",
        lambda: {"scientific_payload_contract": "crusher/scientific-realization-nondegeneracy/v2"},
    )
    validation = val_mod.validate_cells(
        cells,
        2,
        expected_indexes=(113, 118),
        allow_short_epochs=True,
        operational_receipt=True,
    )
    assert validation["valid"] is True, validation["errors"]
    assert validation["canary_nondegenerate"] is True
    assert validation["scientific_payload_contract"] == "crusher/scientific-realization-nondegeneracy/v2"

    receipt_path = out_dir / "receipt.json"
    monkeypatch.chdir(tmp_path)
    assert val_mod.main([
        "--input-dir", str(out_dir),
        "--expected-count", "2",
        "--output", str(receipt_path),
        "--campaign-queue", "queue",
        "--campaign-s3-prefix", "campaign/test/",
        "--matrix-indexes", "113,118",
        "--operational-receipt",
        "--allow-short-epochs",
    ]) == 0
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    assert receipt["scientific_payload_contract"] == "crusher/scientific-realization-nondegeneracy/v2"

    replayed_identity = copy.deepcopy(cells[118])
    replayed_identity["row"]["seed"] = cells[113]["row"]["seed"]
    replayed_identity["row"]["run_id"] = cells[113]["row"]["run_id"]
    replayed_identity["row"]["wall_clock_s"] = cells[113]["row"]["wall_clock_s"]
    assert val_mod._base.canonical_scientific_payload_realization_v2(replayed_identity) == val_mod._base.canonical_scientific_payload_realization_v2(cells[118])

    duplicate_a = copy.deepcopy(cells[118])
    duplicate_b = copy.deepcopy(cells[118])
    duplicate_b["row"]["seed"] = int(cells[118]["row"]["seed"]) + 1
    duplicate_b["row"]["run_id"] = f"{cells[118]['row']['run_id']}-copy"
    duplicate_b["row"]["wall_clock_s"] = float(cells[118]["row"]["wall_clock_s"]) + 1.0
    monkeypatch.setattr(val_mod._base, "validate_cell_payload", lambda *args, **kwargs: [])
    duplicate_validation = val_mod._base.validate_cells(
        {113: duplicate_a, 118: duplicate_b},
        2,
        expected_indexes=(113, 118),
        operational_receipt=True,
        scientific_payload_canonicalizer=val_mod._base.canonical_scientific_payload_realization_v2,
    )
    assert duplicate_validation["valid"] is False
    assert "scientific payload hashes are duplicated across cells" in duplicate_validation["errors"]
    assert "raw artifact payloads are duplicated across cells" not in duplicate_validation["errors"]
    assert duplicate_validation["scientific_payload_contract"] == "crusher/scientific-realization-nondegeneracy/v2"


def test_mechanism_input_witness_extracts_only_realization_fields() -> None:
    val_mod = _load_campaign_module("validate.py", "test_noro_opt_a_val_witness_fields")
    payload = {
        "diagnostics": {
            "common_source_receipt_planner_witness": {
                "norwalk_gi": {
                    "receipt_rows_sha256": "a" * 64,
                    "positive_receipt_rows_sha256": "b" * 64,
                    "negative_receipt_rows_sha256": "c" * 64,
                    "planner_draws_sha256": "d" * 64,
                    "positive_item_lines": ["shellfish"],
                    "pathogen_id": "norwalk_gi",
                },
            },
            "boarding_count_stream_witness": {
                "rng_stream_key": "0xb0ad",
                "day": 0,
                "n_pax": 300,
                "n_crew": 150,
                "sym_pax": 0,
                "asym_pax": 1,
                "sym_crew": 0,
                "asym_crew": 1,
                "sym_total": 0,
                "asym_total": 2,
                "total_boarded_drawn": 2,
            },
            "initiation_manifest": {
                "boarding": {
                    "norwalk_gi": {
                        "drawn_by_role": {"passenger": 0, "crew": 1},
                        "composition": {"cleared": 1, "never_symptomatic": 1},
                        "preboarding_assessment": {
                            "passenger": {
                                "enabled": False,
                                "eligible": 2,
                                "declared": 1,
                                "screened_out": 0,
                                "preboarding_reportable": 1,
                            },
                            "crew": {
                                "enabled": True,
                                "eligible": 0,
                                "declared": 0,
                                "screened_out": 0,
                                "preboarding_reportable": 0,
                            },
                        },
                    },
                },
            },
        },
    }

    witness = val_mod._base.scientific_mechanism_input_witness(payload)
    receipt = witness["common_source_receipt_planner"]["norwalk_gi"]
    assert receipt == {
        "receipt_rows_sha256": "a" * 64,
        "positive_receipt_rows_sha256": "b" * 64,
        "negative_receipt_rows_sha256": "c" * 64,
        "planner_draws_sha256": "d" * 64,
    }
    boarding = witness["renewal_boarding"]
    assert boarding["count_stream"] == {
        "sym_pax": 0,
        "asym_pax": 1,
        "sym_crew": 0,
        "asym_crew": 1,
        "sym_total": 0,
        "asym_total": 2,
        "total_boarded_drawn": 2,
    }
    realization = boarding["realization"]["norwalk_gi"]
    assert realization["drawn_by_role"] == {"passenger": 0, "crew": 1}
    assert realization["composition"] == {"cleared": 1, "never_symptomatic": 1}
    assert realization["preboarding_assessment"]["passenger"] == {
        "eligible": 2,
        "declared": 1,
        "screened_out": 0,
        "preboarding_reportable": 1,
    }
    assert "enabled" not in realization["preboarding_assessment"]["passenger"]
    assert "rng_stream_key" not in boarding["count_stream"]
    assert "n_pax" not in boarding["count_stream"]


def test_unknown_scientific_payload_contract_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    val_mod = _load_campaign_module("validate.py", "test_noro_opt_a_val_unknown_contract")
    monkeypatch.setattr(
        val_mod,
        "_load_this_campaign_spec",
        lambda: {"scientific_payload_contract": "crusher/unregistered-contract/v0"},
    )
    with pytest.raises(RuntimeError, match="unsupported scientific_payload_contract"):
        val_mod._declared_scientific_payload_canonicalizer()


def test_importance_weighted_renewal_a5_eliminates_2_to_1_stratification_bias() -> None:
    red_mod = _load_campaign_module("reduce.py", "test_noro_opt_a_red_iw_a5")
    design = _load_campaign_module("design.py", "test_noro_opt_a_design_iw_a5")
    exp_probs = design.RENEWAL_BOARDING_BANKS["expedition_cruise_450"]["pooled"][
        "analytic_stratum_probabilities"
    ]
    # 20 sym rows (A5 = 6.0: pax_ar=0.06, crew_ar=0.01) + 10 asym rows (A5 = 2.0: pax_ar=0.02, crew_ar=0.01)
    # Unweighted 2:1 pool would yield (20*18 + 10*6)/(30*300) / (30*1.5/(30*150)) = 4.67.
    # Exact analytic IW uses P(sym)=0.116245 vs P(asym)=0.733949 -> (0.116245*0.06 + 0.733949*0.02) / ((0.116245+0.733949)*0.01) = 2.5469.
    rows: list[dict[str, Any]] = []
    for i in range(20):
        rows.append({
            "cohort_type": "renewal_boarding_primary",
            "hull_label": "expedition_cruise_450",
            "stratum": "sym_founder_present",
            "seed": 400001 + i,
            "vsp_posted": True,
            "n_pax": 300,
            "n_crew": 150,
            "reported_pax": 18,
            "reported_crew": 1.5,
            "a5_posted": 6.0,
            "a3_1_pre_censoring_age_reportable": 0.40,
            "a3_2_onboard_right_censored": 0.35,
            "ever_infected": 40,
            "ever_ill": 30,
        })
    for i in range(10):
        rows.append({
            "cohort_type": "renewal_boarding_primary",
            "hull_label": "expedition_cruise_450",
            "stratum": "asym_only_founder",
            "seed": 402001 + i,
            "vsp_posted": True,
            "n_pax": 300,
            "n_crew": 150,
            "reported_pax": 6,
            "reported_crew": 1.5,
            "a5_posted": 2.0,
            "a3_1_pre_censoring_age_reportable": 0.38,
            "a3_2_onboard_right_censored": 0.31,
            "ever_infected": 20,
            "ever_ill": 12,
        })
    # Use integer counts preserving exact 6.0 and 2.0 ratios (36/300 / 3/150 = 6.0; 12/300 / 3/150 = 2.0).
    for r in rows:
        r["reported_pax"] = 36 if r["stratum"] == "sym_founder_present" else 12
        r["reported_crew"] = 3
    p_sym = float(exp_probs["sym_founder_present"])
    p_asym = float(exp_probs["asym_only_founder"])
    expected_a5 = (p_sym * (36 / 300) + p_asym * (12 / 300)) / ((p_sym + p_asym) * (3 / 150))

    iw = importance_weighted_renewal_a5_with_bootstrap_ci(
        rows,
        {"expedition_cruise_450": exp_probs},
        n_bootstrap=200,
    )
    assert iw["all_hulls_complete"] is True
    assert iw["a5_posted"] == pytest.approx(expected_a5, rel=1e-9)
    assert iw["a5_posted"] < 3.0  # Far below unweighted 2:1 pool (4.67)
    exp_iw = iw["per_hull"]["expedition_cruise_450"]
    assert exp_iw["posterior_posted_weights"]["sym_founder_present"] == pytest.approx(
        p_sym / (p_sym + p_asym),
    )
    assert iw["bootstrap_ci_95"] is not None
    assert iw["bootstrap_ci_95"][0] <= iw["a5_posted"] <= iw["bootstrap_ci_95"][1]

    rep = red_mod.build_renewal_boarding_report(rows, [], n_bootstrap=100)
    assert "importance_weighted_a5_posted" in rep
    assert "complement_weighted_a5_active" not in rep
    exp_rep = rep["per_hull"]["expedition_cruise_450"]
    assert exp_rep["importance_weighted_a5_posted"]["a5_posted"] == pytest.approx(expected_a5)
    assert exp_rep["by_stratum"]["sym_founder_present"]["a5_posted_complement_weighted"] == pytest.approx(6.0)
    assert exp_rep["by_stratum"]["asym_only_founder"]["a5_posted_complement_weighted"] == pytest.approx(2.0)


def test_outbreak_disinfection_telemetry_tracks_active_override(tmp_path: Path) -> None:
    cell_mod = _load_campaign_module("cell.py", "test_noro_opt_a_cell_outbreak")
    design = _load_campaign_module("design.py", "test_noro_opt_a_design_outbreak")
    spec = cell_mod.build_spec(
        design.cell_for_index(60),
        REPO_ROOT / ".tmp_outbreak_tel_ll.json",
        epochs_override=2,
    )
    with materialized_picard_spec(spec, REPO_ROOT) as picard_spec:
        sim = ShipSimulation(picard_spec, display=False)
        sim.initialize()
    tx = sim.tx_core
    zone = str(getattr(sim.engine.agents[0], "location", "dining_buffet"))
    tx._record_secondary_fomite_cascade_event(24, zone, "fomite:norwalk_gi")
    tx.set_outbreak_disinfection(4.29)
    tx._record_secondary_fomite_cascade_event(80, zone, "fomite:norwalk_gi")
    tel = tx.secondary_fomite_cascade_telemetry
    states = tel["by_outbreak_disinfection_state"]
    assert states["routine_only"]["total"] == 1
    assert any(k.startswith("outbreak:") for k in states)
    assert any(k.startswith("outbreak:") for k in tel["by_cleaning_cadence"])
    agg = summarize_secondary_fomite_hubs_across_cells([tel])
    assert agg["by_outbreak_disinfection_state"]["routine_only"]["total"] == 1


def test_live_nonzero_infection_route_accounting_parity(tmp_path: Path) -> None:
    cell_mod = _load_campaign_module("cell.py", "test_noro_opt_a_cell_live_parity")
    out_dir = tmp_path / "live_parity"
    out_dir.mkdir()
    json_path, _ = cell_mod.run_cell(0, out_dir, epochs_override=120)
    artifact = json.loads(json_path.read_text(encoding="utf-8"))
    row = artifact["row"]
    parity = artifact["diagnostics"]["route_accounting_parity"]
    assert int(row["ever_infected"]) > 0
    assert parity["parity_ok"] is True
    assert parity["dropped_events"] == 0
    assert parity["mismatches"] == {}
    assert parity["telemetry_total"] == parity["row_route_total"]


def test_live_nonzero_infection_block_b_renewal_route_accounting_parity(tmp_path: Path) -> None:
    cell_mod = _load_campaign_module("cell.py", "test_noro_opt_a_cell_live_parity_b")
    out_dir = tmp_path / "live_parity_b"
    out_dir.mkdir()
    # Index 63 is Block B expedition_cruise_450 sym_founder_present (boarding_enabled=True, food off).
    json_path, _ = cell_mod.run_cell(63, out_dir, epochs_override=168)
    artifact = json.loads(json_path.read_text(encoding="utf-8"))
    row = artifact["row"]
    parity = artifact["diagnostics"]["route_accounting_parity"]
    assert row["boarding_enabled"] is True
    assert int(row["ever_infected"]) > 0
    assert int(parity["secondary_total"]) > 0
    assert int(parity["food_common_source"]) == 0
    assert parity["parity_ok"] is True
    assert parity["dropped_events"] == 0
    assert parity["mismatches"] == {}
    assert parity["telemetry_total"] == parity["row_route_total"]


def test_campaign_design_and_execution_pins() -> None:
    design = _load_campaign_module("design.py", "test_noro_opt_a_design")
    spec = json.loads((CAMPAIGN_DIR / "campaign.json").read_text(encoding="utf-8"))
    assert len(design.MATRIX) == 220
    assert design.FOOD_POSITIVE_CELL_COUNT == 50
    assert design.FOOD_NULL_CELL_COUNT == 10
    assert design.BOARDING_ACTIVE_CELL_COUNT == 150
    assert design.BOARDING_NULL_CELL_COUNT == 10
    assert spec["lifecycle_status"] == "executed_matrix_complete_gate_failed"
    assert spec["s3_prefix"] == "campaign/noro_regime1_option_a_renewal_v1_post_denominator_repair/"
    assert spec["image_digest"] == "sha256:5e1954dcbdf0231372178f87d8396b9d4a80ad567dc5e2801b6afc59c82180b0"
    assert spec["engine_git_sha"] == "78ae5394ef604425af55a9c3637a90bc601786bf"
    assert spec["engine_tree_sha256"] == "0147266168ff4fdea28cfda79be7b7fb58f6cc37777371df2570f638e6f0ad34"
    assert spec["require_image_digest"] is True
    assert spec["execution_lock"]["production_fanout_authorized"] is True
    assert design.HOLDOUT_PROTECTIONS["day5_cabinmate_or_scored"] is False
    assert design.HOLDOUT_PROTECTIONS["greg_mortimer_sealed"] is True
    assert design.HOLDOUT_PROTECTIONS["production_config_untouched"] is True

    active_order = design.canary_ordered_renewal_active_indexes()
    first24 = [design.cell_for_index(idx) for idx in active_order[:24]]
    assert len({c["hull"]["hull_label"] for c in first24}) == 5
    exp_cells = [c for c in first24 if c["hull"]["hull_label"] == "expedition_cruise_450"]
    assert len(exp_cells) == 20
    assert len({c["seed"] for c in exp_cells}) == 20


def test_option_a_renewal_end_to_end_local_smoke(tmp_path: Path) -> None:
    cell_mod = _load_campaign_module("cell.py", "test_noro_opt_a_cell")
    val_mod = _load_campaign_module("validate.py", "test_noro_opt_a_val")
    red_mod = _load_campaign_module("reduce.py", "test_noro_opt_a_red")
    design = _load_campaign_module("design.py", "test_noro_opt_a_design_smoke")

    out_dir = tmp_path / "cells"
    out_dir.mkdir()
    red_dir = tmp_path / "reduced"
    red_dir.mkdir()

    # 0 = Block A positive (expedition), 50 = Block A null (expedition),
    # 60 = Block B sym_founder_present (expedition), 210 = Block B null_no_founder (expedition).
    for idx in (0, 50, 60, 210):
        json_path, zip_path = cell_mod.run_cell(idx, out_dir, epochs_override=2)
        assert json_path.is_file()
        assert zip_path.is_file()
        artifact = json.loads(json_path.read_text(encoding="utf-8"))
        assert artifact["diagnostics"]["route_accounting_parity"]["parity_ok"] is True
        assert artifact["diagnostics"]["route_accounting_parity"]["dropped_events"] == 0
        if idx in (60, 210):
            witness = artifact["diagnostics"]["boarding_count_stream_witness"]
            expected = design.BOARDING_EXPECTED_DETAIL[
                (artifact["cell"]["hull_label"], int(artifact["cell"]["seed"]))
            ]
            assert witness["sym_pax"] == expected["sym_pax"]
            assert witness["asym_pax"] == expected["asym_pax"]
            assert witness["sym_crew"] == expected["sym_crew"]
            assert witness["asym_crew"] == expected["asym_crew"]

    validation = val_mod.validate_directory(out_dir, allow_short_epochs=True)
    assert validation["valid"] is True, validation["errors"]
    assert validation["cells_checked"] == 4

    reduced = red_mod.reduce_directory(
        out_dir, red_dir, allow_partial=True, allow_short_epochs=True, n_bootstrap=50,
    )
    ev = reduced["evaluation"]
    assert ev["route_accounting_parity_audit"]["all_exact"] is True
    assert ev["route_accounting_parity_audit"]["dropped_events_total"] == 0
    assert ev["food_option_a"]["option_a_contract"]["contract_id"] == "FOOD-1-OPTION-A"
    assert ev["renewal_boarding"]["rows_total"] == 2
    assert "importance_weighted_a5_posted" in ev["renewal_boarding"]
    assert "by_stratum" in ev["renewal_boarding"]["per_hull"]["expedition_cruise_450"]

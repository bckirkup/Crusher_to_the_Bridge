"""Regression tests for Track A Cycle 10 blockers ADV-144/090/117/133 (A-1) and ADV-146/134 (A-2)."""

from __future__ import annotations

import importlib.util
import json
import math
import sys
from pathlib import Path
from typing import Any

import pytest

from picard_framework.analysis.norovirus_a3_food import (
    FOOD_PARITY_MAX_HULL_POSTING_RATE,
    FOOD_PARITY_MAX_POSTING_RATE,
    evaluate_option_a_food_contract,
    importance_weighted_renewal_a5_with_bootstrap_ci,
    is_crew_only_vsp_posting,
    is_strict_vsp_passenger_posted,
    sanitize_json_value,
)
from picard_framework.analysis.pre_voyage_seed_bank import (
    ConditionalStratumEstimate,
    combine_conditional_estimates,
)
from simulation_utils.platform_complement import declared_complement
import tools.reproducibility.noro_option_a_zero_sim_rereduction as rereduction_tool
from tools.reproducibility.noro_option_a_zero_sim_rereduction import (
    DEFAULT_OUTPUT_PATH,
    audit_design_complement_parity,
    build_rereduction_payload,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
V1_DIR = REPO_ROOT / "campaigns" / "noro" / "regime1_option_a_renewal_v1"
V2_DIR = REPO_ROOT / "campaigns" / "noro" / "regime1_option_a_renewal_v2"


def _load_isolated_campaign_module(campaign_dir: Path, filename: str, mod_name: str) -> Any:
    saved_path = list(sys.path)
    saved_runtime = sys.modules.pop("_runtime", None)
    try:
        sys.path.insert(0, str(campaign_dir))
        spec = importlib.util.spec_from_file_location(mod_name, campaign_dir / filename)
        assert spec is not None
        assert spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        sys.modules[mod_name] = mod
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path[:] = saved_path
        sys.modules.pop("_runtime", None)
        if saved_runtime is not None:
            sys.modules["_runtime"] = saved_runtime


def _option_a_food_row(
    cell: dict[str, Any],
    *,
    strict_posted: bool,
    force_crew_leak: bool,
    high_fomite_amplification: bool,
) -> dict[str, Any]:
    is_pos = cell["cohort_type"] == "food_only_receipt_conditioned"
    scale = 1 if is_pos else 0
    vsp_flag = True if force_crew_leak else strict_posted
    if force_crew_leak:
        pax_ar = 0.025
    elif strict_posted:
        pax_ar = 0.06
    else:
        pax_ar = 0.012 * scale
    route_food, route_fomite, sec_onsets = (15, 85, 90) if high_fomite_amplification else (40, 20, 15)
    return {
        "cohort_type": cell["cohort_type"],
        "stratum": cell["stratum"],
        "seed": cell["seed"],
        "hull_label": cell["hull"]["hull_label"],
        "num_epochs": cell["hull"]["epochs"],
        "n_pax": cell["hull"]["passengers"],
        "n_crew": cell["hull"]["crew"],
        "ever_infected": (route_food + route_fomite) * scale,
        "ever_ill": 45 * scale,
        "vsp_posted": vsp_flag,
        "pax_reported_ar": pax_ar,
        "food3_primary_food_onsets": 30 * scale,
        "food3_day0_2_food_onsets": 24 * scale,
        "food3_secondary_nonfood_onsets": sec_onsets * scale,
        "route_count_food": route_food * scale,
        "route_count_fomite": route_fomite * scale,
        "route_count_flush_aerosol": 0,
        "route_count_hvac_airborne": 0,
        "age_ineligible_reported_count": 0,
    }


def _build_option_a_food_block(
    design: Any,
    *,
    post_all_positive: bool,
    inject_crew_only_leak: bool = False,
    high_fomite_amplification: bool = False,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    pos_seed_rank = {seed: idx for idx, seed in enumerate(design.POSITIVE_RECEIPT_SEEDS)}
    rows: list[dict[str, Any]] = []
    parity_checks: list[dict[str, Any]] = []
    for idx, cell in enumerate(design.MATRIX[: design.FOOD_TOTAL_CELL_COUNT]):
        is_pos = cell["cohort_type"] == "food_only_receipt_conditioned"
        strict_posted = is_pos and (post_all_positive or pos_seed_rank[int(cell["seed"])] % 5 < 2)
        rows.append(_option_a_food_row(
            cell,
            strict_posted=strict_posted,
            force_crew_leak=inject_crew_only_leak and is_pos and idx == 0,
            high_fomite_amplification=high_fomite_amplification,
        ))
        parity_checks.append({"parity_ok": True, "dropped_events": 0})
    return rows, parity_checks


def test_strict_vsp_passenger_posting_excludes_crew_only_leaks_in_renewal_a5() -> None:
    probs = {
        "classic_cruise_1900": {
            "sym_founder_present": 0.4,
            "asym_only_founder": 0.6,
        },
    }
    rows = [
        # Crew-only posted leak (pax_ar = 0.0022 < 0.03) MUST be excluded.
        {
            "hull_label": "classic_cruise_1900",
            "stratum": "sym_founder_present",
            "vsp_posted": True,
            "n_pax": 1350,
            "n_crew": 560,
            "reported_pax": 3,
            "reported_crew": 18,
            "pax_reported_ar": 3 / 1350,
            "crew_reported_ar": 18 / 560,
        },
        # Strict passenger-posted row (pax_ar = 0.04 >= 0.03, crew_ar = 0.01 -> A5 = 4.0).
        {
            "hull_label": "classic_cruise_1900",
            "stratum": "sym_founder_present",
            "vsp_posted": True,
            "n_pax": 1350,
            "n_crew": 560,
            "reported_pax": 54,
            "reported_crew": 5.6,
            "pax_reported_ar": 0.04,
            "crew_reported_ar": 0.01,
        },
        # Non-posted asym row.
        {
            "hull_label": "classic_cruise_1900",
            "stratum": "asym_only_founder",
            "vsp_posted": False,
            "n_pax": 1350,
            "n_crew": 560,
            "reported_pax": 1,
            "reported_crew": 0,
            "pax_reported_ar": 1 / 1350,
            "crew_reported_ar": 0.0,
        },
    ]
    rows[1]["reported_crew"] = 7
    expected_a5 = (54 / 1350) / (7 / 560)

    assert is_crew_only_vsp_posting(rows[0]) is True
    assert is_strict_vsp_passenger_posted(rows[0]) is False
    assert is_strict_vsp_passenger_posted(rows[1]) is True

    res = importance_weighted_renewal_a5_with_bootstrap_ci(
        rows, probs, n_bootstrap=300, bootstrap_seed=1701,
    )
    assert res["crew_only_posted_rows_in_renewal_a5"] == 0
    assert res["crew_only_posted_rows_excluded"] == 1
    assert res["strict_posted_rows"] == 1
    assert res["dropped_inf_bootstrap_draws"] == 0
    assert res["a5_posted"] == pytest.approx(expected_a5, rel=1e-9)

    # Hull with ONLY a crew-only leak must report a5_posted=None (never fabricated ratio).
    leak_only = importance_weighted_renewal_a5_with_bootstrap_ci(
        [rows[0], rows[2]], probs, n_bootstrap=200, bootstrap_seed=1701,
    )
    assert leak_only["crew_only_posted_rows_in_renewal_a5"] == 0
    assert leak_only["crew_only_posted_rows_excluded"] == 1
    assert leak_only["a5_posted"] is None
    assert leak_only["per_hull"]["classic_cruise_1900"]["a5_posted"] is None


def test_renewal_a5_bootstrap_retains_zero_crew_inf_draws_without_dropping() -> None:
    probs = {
        "expedition_cruise_450": {
            "sym_founder_present": 0.15,
            "asym_only_founder": 0.70,
        },
    }
    rows = [
        {
            "hull_label": "expedition_cruise_450",
            "stratum": "sym_founder_present",
            "vsp_posted": True,
            "n_pax": 300,
            "n_crew": 150,
            "reported_pax": 13,
            "reported_crew": 0,
            "pax_reported_ar": 13 / 300,
            "crew_reported_ar": 0.0,
        },
        {
            "hull_label": "expedition_cruise_450",
            "stratum": "sym_founder_present",
            "vsp_posted": False,
            "n_pax": 300,
            "n_crew": 150,
            "reported_pax": 1,
            "reported_crew": 0,
            "pax_reported_ar": 1 / 300,
            "crew_reported_ar": 0.0,
        },
        {
            "hull_label": "expedition_cruise_450",
            "stratum": "asym_only_founder",
            "vsp_posted": False,
            "n_pax": 300,
            "n_crew": 150,
            "reported_pax": 0,
            "reported_crew": 0,
            "pax_reported_ar": 0.0,
            "crew_reported_ar": 0.0,
        },
    ]
    res = importance_weighted_renewal_a5_with_bootstrap_ci(
        rows, probs, n_bootstrap=500, bootstrap_seed=42,
    )
    assert math.isinf(res["a5_posted"])
    assert res["a5_posted"] > 0.0
    assert res["dropped_inf_bootstrap_draws"] == 0
    assert res["bootstrap_inf_draws"] > 0
    assert res["bootstrap_ci_95"] is not None
    assert math.isinf(res["bootstrap_ci_95"][0])
    assert math.isinf(res["bootstrap_ci_95"][1])
    hull_res = res["per_hull"]["expedition_cruise_450"]
    assert hull_res["dropped_inf_bootstrap_draws"] == 0
    assert hull_res["bootstrap_inf_draws"] > 0

    sanitized = sanitize_json_value(res)
    encoded = json.dumps(sanitized, allow_nan=False)
    assert '"+inf"' in encoded

    # Mixed finite + zero-crew strict posted rows: some draws finite, some +inf, zero dropped.
    mixed_rows = list(rows)
    mixed_rows.append({
        "hull_label": "expedition_cruise_450",
        "stratum": "sym_founder_present",
        "vsp_posted": True,
        "n_pax": 300,
        "n_crew": 150,
        "reported_pax": 12,
        "reported_crew": 3,
        "pax_reported_ar": 12 / 300,
        "crew_reported_ar": 3 / 150,
    })
    mixed = importance_weighted_renewal_a5_with_bootstrap_ci(
        mixed_rows, probs, n_bootstrap=1000, bootstrap_seed=42,
    )
    assert mixed["dropped_inf_bootstrap_draws"] == 0
    assert mixed["bootstrap_inf_draws"] > 0
    assert mixed["bootstrap_finite_draws"] > 0
    assert math.isfinite(mixed["a5_posted"])
    assert mixed["bootstrap_ci_95"] is not None
    assert math.isfinite(mixed["bootstrap_ci_95"][0])
    assert math.isinf(mixed["bootstrap_ci_95"][1])


def test_cli_output_inside_repo_is_allowed_when_cwd_is_tools(monkeypatch: pytest.MonkeyPatch) -> None:
    assert DEFAULT_OUTPUT_PATH.resolve().is_relative_to(REPO_ROOT)
    output = REPO_ROOT / ".tmp_noro_option_a_cli_output_test.json"
    monkeypatch.chdir(REPO_ROOT / "tools")
    monkeypatch.setattr(
        rereduction_tool,
        "build_rereduction_payload",
        lambda *, n_bootstrap: {
            "schema": "test",
            "n_bootstrap": n_bootstrap,
            "exit_criteria_summary": {},
        },
    )
    try:
        assert rereduction_tool.main(["--output", str(output), "--bootstrap", "1"]) == 0
        written = json.loads(output.read_text(encoding="utf-8"))
        assert written["schema"] == "test"
        assert written["n_bootstrap"] == 1
    finally:
        output.unlink(missing_ok=True)


def test_five_hull_complement_parity_exact_in_option_a_v1_and_v2_designs() -> None:
    for label, camp_dir in (("v1", V1_DIR), ("v2", V2_DIR)):
        design = _load_isolated_campaign_module(
            camp_dir, "design.py", f"test_parity_{label}_design",
        )
        audit = audit_design_complement_parity(design)
        assert audit["hulls_checked"] == 5
        assert audit["pax_complement_parity_err"] == 0
        assert audit["crew_complement_parity_err"] == 0
        classic = design.HULL_BY_LABEL["classic_cruise_1900"]
        decl_pax, decl_crew = declared_complement("classic_cruise_1900")
        assert classic["passengers"] == 1350
        assert classic["passengers"] == decl_pax
        assert classic["crew"] == decl_crew


def test_food_1_option_a_fault_injection_100pct_conditional_posting_fails_closed() -> None:
    """ADV-146 fault-injection test: 100% conditional food posting MUST fail closed."""
    for label, camp_dir in (("v1", V1_DIR), ("v2", V2_DIR)):
        design = _load_isolated_campaign_module(
            camp_dir, "design.py", f"test_fi_{label}_design",
        )
        red_mod = _load_isolated_campaign_module(
            camp_dir, "reduce.py", f"test_fi_{label}_reduce",
        )
        rows, parity = _build_option_a_food_block(design, post_all_positive=True)
        report = red_mod.build_food_option_a_report(rows, parity, allow_short_epochs=False)
        contract = report["option_a_contract"]

        # Unconditional mean equals P(receipt_positive) ~ 0.001942 (< legacy tautological 0.01).
        assert contract["unconditional_posting_mean"] == pytest.approx(
            contract["positive_receipt_probability_mass"],
            rel=1e-9,
        )
        assert contract["unconditional_posting_mean"] < 0.01
        assert contract["effective_unconditional_posting_ceiling"] == pytest.approx(
            contract["positive_receipt_probability_mass"] * FOOD_PARITY_MAX_POSTING_RATE,
            rel=1e-9,
        )
        assert contract["conditional_posting_rate"] == pytest.approx(1.0)
        assert contract["conditional_posting_rate_stratum_weighted"] == pytest.approx(1.0)
        assert contract["max_hull_conditional_posting_rate"] == pytest.approx(1.0)
        assert contract["crew_only_leaks"] == 0
        assert contract["crew_only_posted_rows_in_food_option_a"] == 0
        assert contract["checks"]["conditional_posting_le_ceiling"] is False
        assert contract["checks"]["max_hull_conditional_posting_le_ceiling"] is False
        assert contract["checks"]["unconditional_posting_le_ceiling"] is False
        assert contract["pass"] is False


def test_food_1_option_a_fails_closed_on_crew_leak_and_secondary_fomite_amplification() -> None:
    design = _load_isolated_campaign_module(V2_DIR, "design.py", "test_leak_v2_design")
    red_mod = _load_isolated_campaign_module(V2_DIR, "reduce.py", "test_leak_v2_reduce")

    leak_rows, parity = _build_option_a_food_block(
        design, post_all_positive=False, inject_crew_only_leak=True,
    )
    leak_contract = red_mod.build_food_option_a_report(
        leak_rows, parity, allow_short_epochs=False,
    )["option_a_contract"]
    assert leak_contract["crew_only_leaks"] == 1
    assert leak_contract["crew_only_posted_rows_in_food_option_a"] == 0
    assert leak_contract["checks"]["crew_only_leaks_zero"] is False
    assert leak_contract["pass"] is False

    fomite_rows, parity_f = _build_option_a_food_block(
        design, post_all_positive=False, high_fomite_amplification=True,
    )
    fomite_contract = red_mod.build_food_option_a_report(
        fomite_rows, parity_f, allow_short_epochs=False,
    )["option_a_contract"]
    assert fomite_contract["checks"]["food_route_share_ge_floor"] is False
    assert fomite_contract["checks"]["secondary_fomite_flush_share_le_ceiling"] is False
    assert fomite_contract["secondary_per_primary_ratio"] == pytest.approx(3.0)
    assert fomite_contract["pass"] is False


def test_food_1_option_a_stratum_weighted_day0_2_food_share_overrides_unweighted_bias() -> None:
    # Shellfish carries 80% of positive receipt mass with 0.50 day0-2 share (< 0.65),
    # while salad_leaf and fresh_produce carry 10% each with 0.90 day0-2 share.
    # Unweighted sum: (50 + 90 + 90) / 300 = 0.7667 (would falsely pass!),
    # Stratum-weighted: (0.8*50 + 0.1*90 + 0.1*90) / (0.8*100 + 0.1*100 + 0.1*100) = 0.58 (fails!).
    rows = [
        {
            "cohort_type": "food_only_receipt_conditioned",
            "hull_label": "classic_cruise_1900",
            "stratum": "shellfish",
            "vsp_posted": False,
            "pax_reported_ar": 0.01,
            "food3_primary_food_onsets": 100,
            "food3_day0_2_food_onsets": 50,
            "food3_secondary_nonfood_onsets": 20,
            "route_count_food": 100,
            "route_count_fomite": 20,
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
            "food3_primary_food_onsets": 100,
            "food3_day0_2_food_onsets": 90,
            "food3_secondary_nonfood_onsets": 20,
            "route_count_food": 100,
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
            "food3_primary_food_onsets": 100,
            "food3_day0_2_food_onsets": 90,
            "food3_secondary_nonfood_onsets": 20,
            "route_count_food": 100,
            "route_count_fomite": 20,
            "route_count_flush_aerosol": 0,
            "route_count_hvac_airborne": 0,
            "age_ineligible_reported_count": 0,
        },
    ]
    probs = {"shellfish": 0.0016, "salad_leaf": 0.0002, "fresh_produce": 0.0002, "null": 0.998}
    est = combine_conditional_estimates(
        [
            ConditionalStratumEstimate("shellfish", mean=0.2, variance=0.01),
            ConditionalStratumEstimate("salad_leaf", mean=0.2, variance=0.01),
            ConditionalStratumEstimate("fresh_produce", mean=0.2, variance=0.01),
            ConditionalStratumEstimate("null", mean=0.0, variance=0.0),
        ],
        probs,
    )
    contract = evaluate_option_a_food_contract(
        rows,
        unconditional_posting_estimate=est,
        parity_checks=[{"parity_ok": True, "dropped_events": 0} for _ in rows],
    )
    assert contract["day0_2_food_share_weighting"] == "analytic_positive_stratum_weighted"
    assert contract["day0_2_food_share_unweighted"] == pytest.approx(230 / 300)
    assert contract["day0_2_food_share_stratum_weighted"] == pytest.approx(0.58)
    assert contract["day0_2_food_share"] == pytest.approx(0.58)
    assert contract["checks"]["primary_day0_2_share_ge_floor"] is False
    assert contract["pass"] is False
    assert FOOD_PARITY_MAX_HULL_POSTING_RATE == pytest.approx(0.625)


def test_zero_sim_rereduction_artifact_matches_live_recompute_and_preserves_archived_receipts() -> None:
    assert DEFAULT_OUTPUT_PATH.is_file()
    committed = json.loads(DEFAULT_OUTPUT_PATH.read_text(encoding="utf-8"))
    recomputed = build_rereduction_payload(n_bootstrap=200)

    assert committed["exit_criteria_summary"] == {
        "crew_only_posted_rows_in_renewal_a5": 0,
        "crew_only_posted_rows_in_food_option_a": 0,
        "dropped_inf_bootstrap_draws": 0,
        "pax_complement_parity_err": 0,
        "archived_v1_v2_receipts_unmodified": True,
        "new_simulations_run": 0,
    }
    assert recomputed["exit_criteria_summary"] == committed["exit_criteria_summary"]

    for ver in ("v1", "v2"):
        c_com = committed["campaigns"][ver]
        c_rec = recomputed["campaigns"][ver]
        assert c_com["archived_receipt_provenance"] == c_rec["archived_receipt_provenance"]
        assert c_com["archived_receipt_provenance"]["archived_validation_valid"] is False
        assert c_com["archived_receipt_provenance"]["archived_receipt_files_modified"] is False
        assert c_com["repaired_readout"]["food_option_a"]["option_a_contract"]["pass"] is False
        assert c_com["repaired_readout"]["renewal_boarding"]["importance_weighted_a5_posted"]["a5_posted"] == pytest.approx(
            c_rec["repaired_readout"]["renewal_boarding"]["importance_weighted_a5_posted"]["a5_posted"],
            rel=1e-12,
        )

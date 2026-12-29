"""Tests for Wave 1C Norovirus structural repairs (ADV-133, ADV-134, ADV-114, ADV-117)."""

from __future__ import annotations

import importlib.util
import json
import math
import sys
from pathlib import Path
from typing import Any

import jsonschema
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
R1_DIR = REPO_ROOT / "campaigns" / "noro" / "regime1_exploratory_v1"

from picard_framework.analysis.norovirus_a3_food import (  # noqa: E402
    FOOD_PARITY_MAX_HULL_POSTING_RATE,
    FOOD_PARITY_MAX_POSTING_RATE,
    FOOD_PARITY_MAX_SECONDARY_FOMITE_FLUSH_SHARE,
    FOOD_PARITY_MIN_FOOD_SHARE,
    PROMOTED_NORO_BASELINE_ARM_ID,
    RETIRED_NORO_ARM_IDS,
    aggregate_dual_a3_across_cells,
    complement_weighted_pooled_a5_with_bootstrap_ci,
    compute_dual_a3_estimands,
    compute_food3_telemetry,
    evaluate_food_posting_by_conditioning,
)
from picard_framework.analysis.sentinel.line_list import SentinelLedger  # noqa: E402


def _load_r1_module(filename: str, mod_name: str) -> Any:
    saved_path = list(sys.path)
    saved_design = sys.modules.get("design")
    try:
        sys.path.insert(0, str(R1_DIR))
        sys.modules.pop("design", None)
        spec = importlib.util.spec_from_file_location(mod_name, R1_DIR / filename)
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


def test_adv133_sentinel_ledger_episode_fields_and_schema_validity() -> None:
    """SentinelLedger persists onset_day, recovery_day, episode_age_eligible, reported_by_caregiver."""
    ledger = SentinelLedger(epoch_duration_hours=1.0)
    agents = [
        {
            "agent_id": 1,
            "is_crew": False,
            "infected": True,
            'symptom_presentation': 'mild',
            "pathogen_infections": {
                "norwalk_gi": {
                    "infected": True,
                    "illness": "SYMPTOMATIC",
                    "recovery_day": 3.5,
                    "symptom_tier": "moderate",
                },
            },
        },
        {
            "agent_id": 2,
            "is_crew": False,
            "infected": True,
            'symptom_presentation': 'mild',
            "pathogen_infections": {
                "norwalk_gi": {
                    "infected": True,
                    "illness": "SYMPTOMATIC",
                    "recovery_day": 8.5,
                    "symptom_tier": "mild",
                },
            },
        },
    ]
    ledger.observe_epoch(
        24,
        agents,
        detections={'sick_call': [1]},
        dominant_routes={1: "food", 2: "fomite"},
        age_eligible_ids=[1],
        age_eligibility_by_agent={1: True, 2: False},
        caregiver_reported_ids=[1],
    )
    bundle = ledger.to_payload(voyage_id="adv133-test", ship_id="expedition_cruise_450", n_passengers=300, n_crew=150)
    schema = json.loads(
        (REPO_ROOT / "schemas" / "sentinel_observations.schema.json").read_text(encoding="utf-8"),
    )
    jsonschema.validate(instance=bundle, schema=schema)
    cases = {int(c["person_id"]): c for c in bundle["clinical_cases"]}
    assert cases[1]["onset_day"] == pytest.approx(1.0)
    assert cases[1]["recovery_day"] == pytest.approx(3.5)
    assert cases[1]["episode_age_eligible"] is True
    assert cases[1]["reported_by_caregiver"] is True
    assert cases[2]["episode_age_eligible"] is False
    assert cases[2]["reported_by_caregiver"] is False

    dual = compute_dual_a3_estimands(bundle, voyage_days=7.0)
    assert dual["a3_1_pre_censoring_age_reportable"] == pytest.approx(1.0)
    assert dual["a3_1_uncensored_all_symptomatic"] == pytest.approx(1.0)
    assert dual["a3_2_onboard_right_censored"] == pytest.approx(0.5)
    assert dual["counts"]["right_censored_total"] == 1
    assert dual["counts"]["reported_by_caregiver"] == 1


def test_adv133_dual_a3_algebraic_decomposition() -> None:
    """Dual A3-1 vs A3-2 separates AGE-eligibility and voyage-end right-censoring cleanly."""
    cases = [
        {"person_id": "1", "onset_day": 1.0, "recovery_day": 3.0, "episode_age_eligible": True, "report_epoch": 30, "reported_by_caregiver": False},
        {"person_id": "2", "onset_day": 1.5, "recovery_day": 4.0, "episode_age_eligible": True, "report_epoch": None, "reported_by_caregiver": False},
        {"person_id": "3", "onset_day": 2.0, "recovery_day": 4.5, "episode_age_eligible": False, "report_epoch": None, "reported_by_caregiver": False},
        {"person_id": "4", "onset_day": 6.5, "recovery_day": 8.5, "episode_age_eligible": True, "report_epoch": None, "reported_by_caregiver": False},
    ]
    est = compute_dual_a3_estimands(cases, voyage_days=7.0)
    assert est["a3_1_pre_censoring_age_reportable"] == pytest.approx(0.5)
    assert est["a3_1_uncensored_all_symptomatic"] == pytest.approx(1.0 / 3.0)
    assert est["a3_2_onboard_right_censored"] == pytest.approx(0.25)
    assert est["censoring_delta"] == pytest.approx(0.25 - 1.0 / 3.0)
    assert est["age_eligibility_delta"] == pytest.approx(1.0 / 3.0 - 0.5)

    pooled = aggregate_dual_a3_across_cells([est, est])
    assert pooled["a3_1_pre_censoring_age_reportable"]["pooled"] == pytest.approx(0.5)
    assert pooled["a3_2_onboard_right_censored"]["pooled"] == pytest.approx(0.25)


def test_adv134_food3_telemetry_and_conditioning_split() -> None:
    """FOOD-3 telemetry tracks lots/servings/Day0-2 share/hubs and keeps hard parity gates."""
    cs_tel = {
        "lots_minted": 2,
        "lots_minted_by_item_line": {"shellfish": 2},
        "servings_served": 140,
        "servings_served_provisioned_lot": 140,
        "servings_served_ill_handler": 0,
        "servings_served_ill_diner": 0,
        "objects_minted": 2,
        "objects_provisioned_lot": 2,
        "exposures": 140,
        "infections": 12,
    }
    sf_tel = {
        "total_secondary_events": 10,
        "day3_6_secondary_events": 8,
        "total_fomite_flush_events": 7,
        "day3_6_fomite_flush_events": 6,
        "by_spatial_hub": {
            "sanitary_passenger": {
                "total": 5,
                "day3_6": 4,
                "fomite_zone_class": "sanitary",
                "routine_events_per_day": 6.0,
                "routine_coverage": 0.9,
            },
            "dining_buffet": {
                "total": 2,
                "day3_6": 2,
                "fomite_zone_class": "dining",
                "routine_events_per_day": 3.0,
                "routine_coverage": 0.8,
            },
        },
        "by_cleaning_cadence": {"6.00/day|cov=0.90": {"total": 5, "day3_6": 4}},
        "by_pathway": {"fomite": {"total": 7, "day3_6": 6}},
    }
    cases = [
        {"dominant_route": "food", "onset_day": 1.0},
        {"dominant_route": "food", "onset_day": 2.0},
        {"dominant_route": "food", "onset_day": 4.0},
        {"dominant_route": "fomite", "onset_day": 4.5},
        {"dominant_route": "fomite", "onset_day": 5.0},
        {"dominant_route": "fomite", "onset_day": 5.5},
    ]
    f3 = compute_food3_telemetry(cs_tel, sf_tel, cases)
    assert f3["lots_minted"] == 2
    assert f3["servings_served"] == 140
    assert f3["primary_food_onsets"] == 3
    assert f3["day0_2_food_share"] == pytest.approx(2.0 / 3.0)
    assert f3["secondary_per_primary_ratio"] == pytest.approx(1.0)
    ranked = f3["secondary_fomite_cascade"]["ranked_spatial_hubs"]
    assert ranked[0]["spatial_hub"] == "sanitary_passenger"
    assert ranked[0]["day3_6_share"] == pytest.approx(4.0 / 6.0)

    # Hard gates remain unchanged
    assert FOOD_PARITY_MAX_POSTING_RATE == pytest.approx(0.50)
    assert FOOD_PARITY_MAX_HULL_POSTING_RATE == pytest.approx(0.625)
    assert FOOD_PARITY_MIN_FOOD_SHARE == pytest.approx(0.35)
    assert FOOD_PARITY_MAX_SECONDARY_FOMITE_FLUSH_SHARE == pytest.approx(0.55)

    rows = [
        {
            "cohort_type": "food_only_unconditional",
            "food_receipt_conditioned": False,
            "hull_label": "expedition_cruise_450",
            "vsp_posted": False,
            "pax_reported_ar": 0.0,
            "age_ineligible_reported_count": 0,
            "route_count_food": 5,
            "route_count_fomite": 2,
            "route_count_flush_aerosol": 0,
            "route_count_hvac_airborne": 0,
            "food3_lots_minted": 0,
            "food3_servings_served": 0,
            "food3_primary_food_onsets": 0,
            "food3_day0_2_food_onsets": 0,
            "food3_secondary_nonfood_onsets": 0,
        },
        {
            "cohort_type": "food_only_receipt_conditioned",
            "food_receipt_conditioned": True,
            "hull_label": "expedition_cruise_450",
            "vsp_posted": True,
            "pax_reported_ar": 0.05,
            "age_ineligible_reported_count": 0,
            "route_count_food": 10,
            "route_count_fomite": 40,
            "route_count_flush_aerosol": 0,
            "route_count_hvac_airborne": 0,
            "food3_lots_minted": 1,
            "food3_servings_served": 50,
            "food3_primary_food_onsets": 10,
            "food3_day0_2_food_onsets": 8,
            "food3_secondary_nonfood_onsets": 40,
        },
    ]
    split = evaluate_food_posting_by_conditioning(rows)
    assert split["unconditional"]["posting_rate"] == pytest.approx(0.0)
    assert split["unconditional"]["pass"] is True
    assert split["receipt_conditioned_0xF00D"]["posting_rate"] == pytest.approx(1.0)
    assert split["receipt_conditioned_0xF00D"]["pass"] is False


def test_adv117_complement_weighted_pooled_a5_bootstrap_retains_inf() -> None:
    """Complement-weighted pooled A5 + deterministic seed-cluster bootstrap retains +inf."""
    rows = [
        {"seed": 1, "vsp_posted": True, "pax_reported_ar": 0.06, "reported_pax": 18, "n_pax": 300, "reported_crew": 3, "n_crew": 150},
        {"seed": 2, "vsp_posted": True, "pax_reported_ar": 0.05, "reported_pax": 15, "n_pax": 300, "reported_crew": 2, "n_crew": 150},
        {"seed": 3, "vsp_posted": True, "pax_reported_ar": 0.04, "reported_pax": 12, "n_pax": 300, "reported_crew": 0, "n_crew": 150},
    ]
    r1 = complement_weighted_pooled_a5_with_bootstrap_ci(rows, n_bootstrap=500, seed=117001)
    r2 = complement_weighted_pooled_a5_with_bootstrap_ci(rows, n_bootstrap=500, seed=117001)
    assert r1["zero_crew_posted_rows"] == 1
    assert r1["n_clusters"] == 3
    # (45/900) / (5/450) = 0.05 / 0.011111... = 4.5
    assert r1["point_estimate"] == pytest.approx(4.5)
    assert r1["ci_95"] == r2["ci_95"]
    assert r1["ci_95"] is not None
    assert r1["ci_95"][0] <= r1["point_estimate"]

    # All-zero-crew posted rows yield +inf point estimate & +inf CI (never silently dropped)
    all_zero = [
        {"seed": 10, "vsp_posted": True, "pax_reported_ar": 0.04, "reported_pax": 12, "n_pax": 300, "reported_crew": 0, "n_crew": 150},
    ]
    r_inf = complement_weighted_pooled_a5_with_bootstrap_ci(all_zero, n_bootstrap=100, seed=1)
    assert math.isinf(r_inf["point_estimate"])
    assert r_inf["bootstrap_inf_fraction"] == pytest.approx(1.0)


def test_adv117_harmonize_crew_heads_dry_run_and_fail_closed_apply(monkeypatch: pytest.MonkeyPatch) -> None:
    """Crew head harmonization passes VSP + CONTAM emission dry-run and fails closed without contamx3."""
    import scripts.harmonize_crew_sanitary_heads as hmod

    for pid in ("classic_cruise_1900", "spirit_cruise_3000", "explorer_seas_06"):
        res = hmod.dry_run_platform(pid)
        assert res["dry_run_ok"] is True
        assert res["vsp_errors"] == []
        assert res["contam_emission_errors"] == []
        assert res["after"]["crew_per_wc"] <= 50.0

    monkeypatch.setattr(hmod, "find_contamx", lambda: None)
    assert hmod.apply_and_recommission(["classic_cruise_1900"]) == 2


def test_adv114_promoted_arm_registry_and_gi_specificity_validation() -> None:
    """N1_hand_wash is promoted baseline, N3_rot0 retired, and gi_specificity validates bounds."""
    assert PROMOTED_NORO_BASELINE_ARM_ID == "N1_hand_wash"
    assert "N3_rot0" in RETIRED_NORO_ARM_IDS

    r1_design = _load_r1_module("design.py", "_test_r1_design_adv114")
    assert r1_design.BASELINE_ARM_ID == "N1_hand_wash"
    assert "N3_rot0" not in r1_design.ARM_BY_ID
    assert "N1_hw_gi_spec_098" in r1_design.ARM_BY_ID

    from picard_framework.simulation.ship_simulation import ShipSimulation

    dummy = object.__new__(ShipSimulation)
    dummy.seed = 42
    dummy._gi_specificity_rng = None
    spec_default, rng_default = dummy._resolve_gi_specificity({})
    assert spec_default == pytest.approx(1.0)
    assert rng_default is None
    spec_low, rng_low = dummy._resolve_gi_specificity({"syndromic": {"gi_specificity": 0.98}})
    assert spec_low == pytest.approx(0.98)
    assert rng_low is not None
    with pytest.raises(ValueError):
        dummy._resolve_gi_specificity({"syndromic": {"gi_specificity": 1.2}})
    with pytest.raises(ValueError):
        dummy._resolve_gi_specificity({"syndromic": {"gi_specificity": True}})


def test_regime1_noro_cell_and_reduce_smoke(tmp_path: Path) -> None:
    """End-to-end 2-epoch smoke of Regime 1 Noro cell runner and reducer."""
    r1_design = _load_r1_module("design.py", "_test_r1_design_smoke")
    r1_cell = _load_r1_module("cell.py", "_test_r1_cell_smoke")
    r1_reduce = _load_r1_module("reduce.py", "_test_r1_reduce_smoke")

    nf_idx = next(
        i for i, c in enumerate(r1_design.MATRIX)
        if c["cohort_type"] == "nonfood_primary"
        and c["arm"]["arm_id"] == "N1_hw_gi_spec_098"
        and c["hull"]["hull_label"] == "expedition_cruise_450"
    )
    food_idx = next(
        i for i, c in enumerate(r1_design.MATRIX)
        if c["cohort_type"] == "food_only_receipt_conditioned"
        and c["hull"]["hull_label"] == "expedition_cruise_450"
    )
    cell_out = tmp_path / "cells"
    cell_out.mkdir()
    j1, _ = r1_cell.run_cell(nf_idx, cell_out, epochs_override=2)
    j2, _ = r1_cell.run_cell(food_idx, cell_out, epochs_override=2)

    p1 = json.loads(j1.read_text(encoding="utf-8"))
    p2 = json.loads(j2.read_text(encoding="utf-8"))
    assert p1["row"]["day5_cabinmate_or_scored"] is False
    assert p1["row"]["gi_specificity"] == pytest.approx(0.98)
    assert "dual_a3_estimands" in p1["diagnostics"]
    assert "food3_telemetry" in p2["diagnostics"]
    assert p2["diagnostics"]["food3_telemetry"]["lots_minted"] >= 0

    red_out = tmp_path / "reduced"
    report = r1_reduce.reduce_directory(
        cell_out, red_out, allow_partial=True, allow_short_epochs=True, n_bootstrap=50,
    )
    ev = report["evaluation"]
    assert ev["promoted_baseline_arm_id"] == "N1_hand_wash"
    assert "N3_rot0" in ev["retired_arm_ids"]
    assert ev["observed_cells"] == 2
    assert ev["food_posting_by_conditioning"]["receipt_conditioned_0xF00D"]["rows"] == 1

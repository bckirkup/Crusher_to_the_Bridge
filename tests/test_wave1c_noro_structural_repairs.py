"""Tests for Wave 1C Norovirus structural repairs (ADV-133, ADV-134, ADV-114, ADV-117)."""

from __future__ import annotations

import copy
import importlib.util
import json
import math
import sys
import zipfile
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
    summarize_secondary_fomite_hubs_across_cells,
)
from picard_framework.analysis.sentinel.line_list import SentinelLedger  # noqa: E402

_CAMPAIGN_LOCAL_MODULES = ("design", "reduce", "cell", "validate", "entry")


def _load_campaign_module(campaign_dir: Path, filename: str, mod_name: str) -> Any:
    saved_path = list(sys.path)
    saved_mods = {k: sys.modules.get(k) for k in _CAMPAIGN_LOCAL_MODULES}
    try:
        sys.path.insert(0, str(campaign_dir))
        for k in _CAMPAIGN_LOCAL_MODULES:
            sys.modules.pop(k, None)
        spec = importlib.util.spec_from_file_location(mod_name, campaign_dir / filename)
        assert spec is not None
        assert spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path[:] = saved_path
        for k, prev in saved_mods.items():
            if prev is not None:
                sys.modules[k] = prev
            else:
                sys.modules.pop(k, None)


def _load_r1_module(filename: str, mod_name: str) -> Any:
    return _load_campaign_module(R1_DIR, filename, mod_name)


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
    """Dual A3-1 vs A3-2 uses voyage-clock recovery (onset_day + recovery_day) and sick_call only."""
    cases = [
        # onset 1.0 + duration 2.0 = 3.0 <= 7.0 -> uncensored, AGE-eligible, sick_call
        {"person_id": "1", "onset_day": 1.0, "recovery_day": 2.0, "episode_age_eligible": True, "reported_via": "sick_call", "report_epoch": 30, "reported_by_caregiver": False},
        # onset 1.5 + duration 2.5 = 4.0 <= 7.0 -> uncensored, AGE-eligible, screening ONLY (must NOT count in A3)
        {"person_id": "2", "onset_day": 1.5, "recovery_day": 2.5, "episode_age_eligible": True, "reported_via": "screening", "report_epoch": 40, "reported_by_caregiver": False},
        # onset 2.0 + duration 2.5 = 4.5 <= 7.0 -> uncensored, AGE-ineligible, cascade ONLY (must NOT count in A3)
        {"person_id": "3", "onset_day": 2.0, "recovery_day": 2.5, "episode_age_eligible": False, "reported_via": "cascade", "report_epoch": 50, "reported_by_caregiver": False},
        # Late onset: onset 6.5 + duration 2.0 = 8.5 > 7.0 -> RIGHT-CENSORED even though duration 2.0 < 7.0
        {"person_id": "4", "onset_day": 6.5, "recovery_day": 2.0, "episode_age_eligible": True, "reported_via": "unreported", "report_epoch": None, "reported_by_caregiver": False},
    ]
    est = compute_dual_a3_estimands(cases, voyage_days=7.0)
    assert est["counts"]["uncensored_total"] == 3
    assert est["counts"]["right_censored_total"] == 1
    assert est["counts"]["reported_total"] == 1
    assert est["a3_1_pre_censoring_age_reportable"] == pytest.approx(0.5)
    assert est["a3_1_uncensored_all_symptomatic"] == pytest.approx(1.0 / 3.0)
    assert est["a3_2_onboard_right_censored"] == pytest.approx(0.25)
    assert est["censoring_delta"] == pytest.approx(0.25 - 1.0 / 3.0)
    assert est["age_eligibility_delta"] == pytest.approx(1.0 / 3.0 - 0.5)

    # Fractional voyage cutoff: 176 hourly epochs = 7.333333 days (must NOT be rounded up to 8.0)
    frac_case = [
        {"person_id": "5", "onset_day": 5.5, "recovery_day": 2.0, "episode_age_eligible": True, "reported_via": "unreported", "report_epoch": None},
    ]
    est_frac = compute_dual_a3_estimands(frac_case, voyage_days=176.0 / 24.0)
    assert est_frac["counts"]["right_censored_total"] == 1
    assert est_frac["counts"]["uncensored_total"] == 0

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


def _build_adv134_telemetry_core() -> Any:
    import numpy as np

    from engines.sim_clock import HOURS, SimClock
    from engines.transmission_core import TransmissionCore, TransmissionRuntime

    cfg = {
        "transmission": {
            "surface_cleaning": {
                "enabled": True,
                "routine": {
                    "coverage": 0.8,
                    "events_per_day": 2.0,
                    "by_zone_class": {
                        "sanitary": {"coverage": 0.9, "events_per_day": 6.0},
                        "dining": {"coverage": 0.7, "events_per_day": 3.0},
                    },
                },
            },
        },
    }
    core = TransmissionCore(
        rng=np.random.default_rng(11),
        zone_volumes={"Sanitary_PAX": 30.0, "Sanitary_CREW": 30.0, "Dining_Main": 500.0},
        zone_types={
            "Sanitary_PAX": "Sanitary",
            "Sanitary_CREW": "Sanitary",
            "Dining_Main": "Dining",
        },
        cfg=cfg,
        runtime=TransmissionRuntime(clock=SimClock(mode=HOURS)),
    )
    core.set_zone_metadata([
        {"id": "Sanitary_PAX", "zone_function": "sanitary_passenger"},
        {"id": "Sanitary_CREW", "zone_function": "sanitary_crew"},
        {"id": "Dining_Main", "zone_function": "dining_buffet"},
    ])
    return core


def test_adv134_pathway_key_construction_and_family_contract() -> None:
    """The dose ledger constructs `<pathway>:<pathogen_id>` keys whose family is pathway-independent of pathogen id."""
    from engines.transmission_core import TransmissionCore, pathway_family_from_key

    merged: dict[int, dict[str, float]] = {}
    TransmissionCore._merge_pathogen_pathway_doses(
        {7: {"fomite": 2.0, "flush_aerosol": 1.0}},
        "other_enteric",
        merged,
    )
    assert merged[7]["fomite:other_enteric"] == pytest.approx(2.0)
    assert merged[7]["flush_aerosol:other_enteric"] == pytest.approx(1.0)
    assert pathway_family_from_key("fomite:other_enteric") == "fomite"
    assert pathway_family_from_key("flush_aerosol:other_enteric") == "flush_aerosol"
    assert pathway_family_from_key("fomite") == "fomite"


def test_adv134_suffixed_fomite_flush_events_populate_family_spatial_zone_and_cadence() -> None:
    """Pathogen-suffixed fomite/flush keys classify by family without losing raw-key provenance."""
    core = _build_adv134_telemetry_core()
    events = [
        (72, "Sanitary_PAX", "fomite:norwalk_gi"),
        (80, "Sanitary_PAX", "flush_aerosol:norwalk_gi"),
        (10, "Sanitary_CREW", "fomite:other_enteric"),
        (80, "Dining_Main", "direct_contact:norwalk_gi"),
        (80, "Dining_Main", "food:norwalk_gi"),
        (80, "Dining_Main", "common_source_food:norwalk_gi"),
        (80, "Dining_Main", "emesis_aerosol:norwalk_gi"),
        (80, "Dining_Main", "hvac_airborne:norwalk_gi"),
    ]
    for epoch, zone, pathway in events:
        core._record_secondary_fomite_cascade_event(epoch, zone, pathway)

    tel = core.secondary_fomite_cascade_telemetry
    assert tel["total_secondary_events"] == 6
    assert tel["day3_6_secondary_events"] == 5
    assert tel["total_fomite_flush_events"] == 3
    assert tel["day3_6_fomite_flush_events"] == 2

    raw = tel["by_pathway"]
    assert raw["fomite:norwalk_gi"] == {"total": 1, "day3_6": 1}
    assert raw["fomite:other_enteric"] == {"total": 1, "day3_6": 0}
    assert raw["flush_aerosol:norwalk_gi"] == {"total": 1, "day3_6": 1}
    assert raw["hvac_airborne:norwalk_gi"] == {"total": 1, "day3_6": 1}
    assert "food:norwalk_gi" not in raw
    assert "common_source_food:norwalk_gi" not in raw

    families = tel["by_pathway_family"]
    assert families["fomite"] == {"total": 2, "day3_6": 1}
    assert families["flush_aerosol"] == {"total": 1, "day3_6": 1}
    assert families["direct_contact"] == {"total": 1, "day3_6": 1}
    assert families["emesis_aerosol"] == {"total": 1, "day3_6": 1}
    assert families["hvac_airborne"] == {"total": 1, "day3_6": 1}
    assert "food" not in families
    assert "common_source_food" not in families

    hubs = tel["by_spatial_hub"]
    assert hubs["sanitary_passenger"]["total"] == 2
    assert hubs["sanitary_passenger"]["day3_6"] == 2
    assert hubs["sanitary_crew"]["total"] == 1
    assert hubs["sanitary_crew"]["day3_6"] == 0
    assert "dining_buffet" not in hubs

    zones = tel["by_zone"]
    assert zones["Sanitary_PAX"] == {"total": 2, "day3_6": 2, "spatial_hub": "sanitary_passenger"}
    assert zones["Sanitary_CREW"] == {"total": 1, "day3_6": 0, "spatial_hub": "sanitary_crew"}
    assert "Dining_Main" not in zones

    cadences = tel["by_cleaning_cadence"]
    assert cadences == {"6.00/day|cov=0.90": {"total": 3, "day3_6": 2}}

    food3 = compute_food3_telemetry({}, tel, [])
    propagated = food3["secondary_fomite_cascade"]
    assert propagated["by_pathway_family"]["fomite"] == {"total": 2, "day3_6": 1}
    assert propagated["ranked_spatial_hubs"][0]["spatial_hub"] == "sanitary_passenger"

    pooled = summarize_secondary_fomite_hubs_across_cells([tel, tel])
    assert pooled["by_pathway_family"]["fomite"] == {"total": 4, "day3_6": 2}
    assert pooled["total_fomite_flush_events"] == 6
    assert pooled["day3_6_fomite_flush_events"] == 4


def test_adv134_bare_fomite_flush_keys_remain_supported() -> None:
    """Legacy default-pathogen bare keys remain part of the telemetry contract."""
    core = _build_adv134_telemetry_core()
    core._record_secondary_fomite_cascade_event(72, "Sanitary_PAX", "fomite")
    core._record_secondary_fomite_cascade_event(80, "Sanitary_PAX", "flush_aerosol")

    tel = core.secondary_fomite_cascade_telemetry
    assert tel["total_fomite_flush_events"] == 2
    assert tel["day3_6_fomite_flush_events"] == 2
    assert tel["by_pathway"]["fomite"] == {"total": 1, "day3_6": 1}
    assert tel["by_pathway"]["flush_aerosol"] == {"total": 1, "day3_6": 1}
    assert tel["by_pathway_family"]["fomite"] == {"total": 1, "day3_6": 1}
    assert tel["by_pathway_family"]["flush_aerosol"] == {"total": 1, "day3_6": 1}


def test_adv134_legacy_telemetry_fails_closed_and_reduce_marks_unavailable() -> None:
    """Legacy pre-repair telemetry neither publishes a partial reclassification nor crashes unrelated reduction."""
    archived = {
        "total_secondary_events": 6,
        "day3_6_secondary_events": 4,
        "total_fomite_flush_events": 0,
        "day3_6_fomite_flush_events": 0,
        "by_pathway": {
            "fomite:norwalk_gi": {"total": 2, "day3_6": 1},
            "food:norwalk_gi": {"total": 1, "day3_6": 1},
        },
    }

    propagated = compute_food3_telemetry({}, archived, [])["secondary_fomite_cascade"]
    assert "by_pathway_family" not in propagated
    with pytest.raises(ValueError, match="by_pathway_family"):
        summarize_secondary_fomite_hubs_across_cells([archived])

    r1_reduce = _load_r1_module("reduce.py", "_test_r1_reduce_adv134_legacy")
    marked = r1_reduce._summarize_cascade_or_mark_legacy([archived])
    assert marked["status"] == "unavailable_legacy_pre_repair"
    assert marked["legacy_pre_repair_cells"] == 1
    assert marked["spatial_cadence_recompute_possible"] is False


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

    for pid in (
        "classic_cruise_1900",
        "spirit_cruise_3000",
        "explorer_seas_06",
        "diamond_princess",
    ):
        res = hmod.dry_run_platform(pid)
        assert res["dry_run_ok"] is True
        assert res["vsp_errors"] == []
        assert res["contam_emission_errors"] == []
        assert 38.0 <= res["after"]["crew_per_wc"] <= 50.0

    monkeypatch.setattr(hmod, "find_contamx", lambda: None)
    assert hmod.apply_and_recommission(["classic_cruise_1900"]) == 2


def test_adv158_diamond_princess_crew_heads_harmonized_and_medical_preserved() -> None:
    """ADV-158 locks diamond_princess crew heads into [38, 50] crew/WC without medical sharing."""
    import scripts.harmonize_crew_sanitary_heads as hmod

    # Preserve PR #1633 crew head block counts on mid/large canonical hulls.
    expected_blocks = {
        "classic_cruise_1900": (8, 12),
        "spirit_cruise_3000": (10, 22),
        "explorer_seas_06": (12, 28),
        "diamond_princess": (12, 24),
        "mega_cruise_5000": (19, 43),
    }
    for pid, (exp_blocks, exp_wcs) in expected_blocks.items():
        pdir = REPO_ROOT / "data" / "platforms" / pid
        spatial = json.loads((pdir / "spatial_layout.json").read_text(encoding="utf-8"))
        airflow = json.loads((pdir / "air_flow_paths.json").read_text(encoding="utf-8"))
        crew_n = int(spatial["nominal_complement"]["crew"])
        metrics = hmod.summarize_crew_head_metrics(spatial, crew_n)
        assert metrics["crew_head_blocks"] == exp_blocks, pid
        assert metrics["crew_wcs"] == exp_wcs, pid
        assert 38.0 <= metrics["crew_per_wc"] <= 50.0, pid
        assert hmod.validate_vsp_and_airflow_invariants(pid, spatial, airflow) == [], pid

    # Diamond Princess preserves deck-4 medical heads serving MedicalCenter/IsolWard
    # and sits inside [38, 50] crew/WC for both nominal (1,100) and 2020 (1,045) crew.
    dp_spatial = json.loads(
        (REPO_ROOT / "data" / "platforms" / "diamond_princess" / "spatial_layout.json")
        .read_text(encoding="utf-8"),
    )
    zones = {z["id"]: z for z in dp_spatial["zones"]}
    for zid in ("HD_4G_M", "HD_4G_F"):
        assert zones[zid]["zone_function"] == "sanitary_medical"
        assert set(zones[zid]["serves"]) == {"MedicalCenter", "IsolWard"}
    assert 38.0 <= (1045.0 / 24.0) <= 50.0
    assert 38.0 <= (1100.0 / 24.0) <= 50.0


def test_adv149_mega_cruise_berthing_and_public_entertainment_lock() -> None:
    """ADV-149 reconciles mega_cruise_5000 crew berthing and public_entertainment hub scaling."""
    import scripts.generate_mega_cruise_cabin_layout as mega_mod

    pdir = REPO_ROOT / "data" / "platforms" / "mega_cruise_5000"
    spatial = json.loads((pdir / "spatial_layout.json").read_text(encoding="utf-8"))
    airflow = json.loads((pdir / "air_flow_paths.json").read_text(encoding="utf-8"))

    # Crew berthing matches modern large/extra-large/mega cruise rule (3 base; 2 eng/med).
    crew_corridors = [z for z in spatial["zones"] if z.get("zone_function") == "cabin_crew"]
    assert len(crew_corridors) == 12
    for corr in crew_corridors:
        assert corr["cabin_size"] == 3
        assert corr["cabin_size_by_class"] == {"crew_engineering": 2, "crew_medical": 2}

    # Public entertainment scaling matches mid/large cruise band with conserved deck volume/occ.
    pe_zones = [z for z in spatial["zones"] if z.get("zone_function") == "public_entertainment"]
    pax = int(spatial["nominal_complement"]["passengers"])
    assert len(pe_zones) == 22
    assert pax / len(pe_zones) <= 250.0
    total_pe_area = sum(float(z["floor_area_m2"]) for z in pe_zones)
    total_pe_vol = sum(float(z["volume_m3"]) for z in pe_zones)
    total_pe_occ = sum(int(z["max_occupancy"]) for z in pe_zones)
    assert total_pe_occ == 5580
    assert total_pe_vol == pytest.approx(61770.0, abs=1e-6)
    assert 1.5 <= (total_pe_area / total_pe_occ) <= 2.0
    for z in pe_zones:
        assert z["floor_area_m2"] * z["ceiling_height_m"] == pytest.approx(
            z["volume_m3"], rel=1e-6,
        )

    # Idempotency: re-applying reconciliation yields identical spatial & airflow JSON.
    re_spatial, re_airflow = mega_mod.reconcile_committed_mega_platform(spatial, airflow)
    assert re_spatial == spatial
    assert re_airflow == airflow


def test_adv149_mega_regeneration_preserves_locked_sanitary_inventory() -> None:
    """Regenerating mega_cruise_5000 preserves all 63 committed sanitary IDs, fixtures, and AHUs."""
    import scripts.generate_mega_cruise_cabin_layout as mega_mod

    legacy_dir = REPO_ROOT / "data" / "platforms" / "messy_cruise_500"
    committed_dir = REPO_ROOT / "data" / "platforms" / "mega_cruise_5000"
    legacy_spatial = json.loads((legacy_dir / "spatial_layout.json").read_text(encoding="utf-8"))
    legacy_airflow = json.loads((legacy_dir / "air_flow_paths.json").read_text(encoding="utf-8"))
    committed_spatial = json.loads((committed_dir / "spatial_layout.json").read_text(encoding="utf-8"))
    committed_airflow = json.loads((committed_dir / "air_flow_paths.json").read_text(encoding="utf-8"))

    gen_spatial = mega_mod.build_spatial_layout(legacy_spatial)
    gen_zone_ids = {z["id"] for z in gen_spatial["zones"]}
    gen_airflow = mega_mod.build_air_flow_paths(
        legacy_airflow, gen_zone_ids, legacy_layout=legacy_spatial,
    )

    assert gen_zone_ids == {z["id"] for z in committed_spatial["zones"]}

    gen_san = {z["id"]: z for z in gen_spatial["zones"] if z.get("type") == "Sanitary"}
    com_san = {z["id"]: z for z in committed_spatial["zones"] if z.get("type") == "Sanitary"}
    assert len(gen_san) == 63
    assert set(gen_san) == set(com_san)
    assert "HD_4E_F" in gen_san
    for hid, com_zone in com_san.items():
        gen_zone = gen_san[hid]
        assert gen_zone["max_occupancy"] == com_zone["max_occupancy"], hid
        assert gen_zone["volume_m3"] == pytest.approx(com_zone["volume_m3"]), hid
        assert set(gen_zone["serves"]) == set(com_zone["serves"]), hid

    gen_head_ahus = {g["id"] for g in gen_airflow["hvac_zones"] if str(g["id"]).startswith("AHU_HD_")}
    com_head_ahus = {g["id"] for g in committed_airflow["hvac_zones"] if str(g["id"]).startswith("AHU_HD_")}
    assert gen_head_ahus == com_head_ahus
    gen_makeup = {
        c["to"]: float(c["flow_rate_m3h"])
        for c in gen_airflow["cross_zone_links"]
        if c.get("path") == "Sanitary_Makeup"
    }
    com_makeup = {
        c["to"]: float(c["flow_rate_m3h"])
        for c in committed_airflow["cross_zone_links"]
        if c.get("path") == "Sanitary_Makeup"
    }
    assert set(gen_makeup) == set(com_makeup)
    for target, flow in com_makeup.items():
        assert gen_makeup[target] == pytest.approx(flow), target


def test_adv117_spirit_preserves_medical_heads_and_detects_isolation_gap() -> None:
    """Spirit officer-mess harmonization must not consume the MedCenter/IsolWard heads."""
    import scripts.harmonize_crew_sanitary_heads as hmod

    src_dir = REPO_ROOT / "data" / "platforms" / "spirit_cruise_3000"
    spatial = json.loads((src_dir / "spatial_layout.json").read_text(encoding="utf-8"))
    airflow = json.loads((src_dir / "air_flow_paths.json").read_text(encoding="utf-8"))
    new_spatial, new_airflow = hmod.build_harmonized_platform_data(
        "spirit_cruise_3000", spatial, airflow,
    )
    zones = {z["id"]: z for z in new_spatial["zones"]}
    for zid in ("HD_2C_M", "HD_2C_F"):
        assert zones[zid]["zone_function"] == "sanitary_medical"
        assert set(zones[zid]["serves"]) == {"MedCenter", "IsolWard"}
    for zid in ("HD_2O_M", "HD_2O_F"):
        assert zones[zid]["zone_function"] == "sanitary_crew"
        assert zones[zid]["serves"] == ["CrewMessOff"]
    assert hmod.validate_vsp_and_airflow_invariants(
        "spirit_cruise_3000", new_spatial, new_airflow,
    ) == []

    broken_spatial = copy.deepcopy(new_spatial)
    for zone in broken_spatial["zones"]:
        if zone["id"] in {"HD_2C_M", "HD_2C_F"}:
            zone["type"] = "Crew"
    errors = hmod.validate_vsp_and_airflow_invariants(
        "spirit_cruise_3000", broken_spatial, new_airflow,
    )
    assert any("IsolWard has no mapped sanitary zone" in error for error in errors)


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
    j1, z1 = r1_cell.run_cell(nf_idx, cell_out, epochs_override=2)
    j2, z2 = r1_cell.run_cell(food_idx, cell_out, epochs_override=2)

    p1 = json.loads(j1.read_text(encoding="utf-8"))
    p2 = json.loads(j2.read_text(encoding="utf-8"))
    assert p1["row"]["run_id"] == r1_design.run_id_for_cell(r1_design.cell_for_index(nf_idx))
    assert p1["row"]["run_id"] == z1.stem
    assert p2["row"]["run_id"] == r1_design.run_id_for_cell(r1_design.cell_for_index(food_idx))
    assert p2["row"]["run_id"] == z2.stem
    assert p1["row"]["day5_cabinmate_or_scored"] is False
    assert p1["row"]["gi_specificity"] == pytest.approx(0.98)
    assert p1["diagnostics"]["dual_a3_estimands"]["voyage_days"] == pytest.approx(2.0 / 24.0, abs=1e-6)
    assert "food3_telemetry" in p2["diagnostics"]
    assert p2["diagnostics"]["food3_telemetry"]["lots_minted"] >= 0
    for zip_path in (z1, z2):
        with zipfile.ZipFile(zip_path) as zf:
            assert "receipt_planner_witness.json" in zf.namelist()
            planner_witness = json.loads(zf.read("receipt_planner_witness.json"))
        witness = planner_witness[r1_design.PATHOGEN_ID]
        assert witness["planner_executed"] is True
        assert witness["n_positive_receipts"] + witness["n_negative_receipts"] == witness["n_receipts"]
        assert len(witness["negative_receipt_rows_sha256"]) == 64
    food_witness = p2["diagnostics"]["common_source_receipt_planner_witness"][r1_design.PATHOGEN_ID]
    assert food_witness["n_positive_receipts"] >= 1
    assert food_witness["n_lots_realized"] >= 1

    r1_validate = _load_r1_module("validate.py", "_test_r1_validate_smoke")
    val_report = r1_validate.validate_directory(cell_out, allow_short_epochs=True)
    assert val_report["valid"] is True
    assert val_report["errors"] == []

    red_out = tmp_path / "reduced"
    report = r1_reduce.reduce_directory(
        cell_out, red_out, allow_partial=True, allow_short_epochs=True, n_bootstrap=50,
    )
    ev = report["evaluation"]
    assert ev["promoted_baseline_arm_id"] == "N1_hand_wash"
    assert "N3_rot0" in ev["retired_arm_ids"]
    assert ev["observed_cells"] == 2
    assert ev["food_posting_by_conditioning"]["receipt_conditioned_0xF00D"]["rows"] == 1


# ── PR #1632 review regressions ──────────────────────────────────────────


def test_pr1632_common_source_telemetry_stays_all_zero_ints() -> None:
    """TransmissionCore.common_source_telemetry holds strictly integer zeros when mode is off."""
    import numpy as np

    from engines.transmission_core import TransmissionCore

    core = TransmissionCore(
        rng=np.random.default_rng(7),
        zone_volumes={"Dining_1": 500.0},
        pathogen_profiles={},
    )
    for v in core.common_source_telemetry.values():
        assert isinstance(v, (int, float))
        assert not isinstance(v, bool)
        assert v == 0
    assert core.common_source_lots_by_item_line == {}


def test_pr1632_regime1_campaign_registration_and_pre_execution_lock() -> None:
    """Regime 1 campaign.json registers all 580 cells with immutable pins and fails closed unpinned."""
    from importlib.machinery import SourceFileLoader

    cli_loader = SourceFileLoader("_test_campaign_cli_r1", str(REPO_ROOT / "scripts" / "campaign"))
    cli_spec = importlib.util.spec_from_loader(cli_loader.name, cli_loader)
    assert cli_spec is not None
    assert cli_spec.loader is not None
    cli_mod = importlib.util.module_from_spec(cli_spec)
    cli_spec.loader.exec_module(cli_mod)

    directory, spec = cli_mod._load_spec("noro/regime1_exploratory_v1")
    assert directory == R1_DIR
    assert spec["name"] == "noro_regime1_exploratory_v1"
    assert spec["lifecycle_status"] == "executed_matrix_complete_gate_failed"
    assert spec["image_digest"] == "sha256:dda165a03506c0d799aa84ef1184022c79ba17f8da66eefbc0cccff96daaf090"
    assert spec["engine_git_sha"] == "d48b5a224b5dc46a4136f7c6ddc521a7c31e1c26"
    assert spec["engine_tree_sha256"] == "9f3ffbc2ac63990703b51bd770c34cb081dcbacccc8a5fa2076293cb273329e9"
    all_seeds = [s for blk in spec["blocks"].values() for s in blk["seeds"]]
    assert sorted(all_seeds) == list(range(580))
    with pytest.raises(SystemExit, match="executed_matrix_complete_gate_failed"):
        cli_mod._render_jobdef(spec, "123456789012", "us-east-1")

    submittable = copy.deepcopy(spec)
    submittable["lifecycle_status"] = "active"
    rendered = cli_mod._render_jobdef(submittable, "123456789012", "us-east-1")
    assert rendered["containerProperties"]["image"].endswith("@" + spec["image_digest"])

    unpinned = copy.deepcopy(submittable)
    unpinned["image_digest"] = None
    unpinned["engine_git_sha"] = None
    unpinned["engine_tree_sha256"] = None
    with pytest.raises(SystemExit, match="image_digest is required"):
        cli_mod._render_jobdef(unpinned, "123456789012", "us-east-1")


def test_pr1632_harmonize_apply_rolls_back_on_commissioning_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Failed ContamX commissioning restores spatial_layout, air_flow_paths, and contam/ intact."""
    import shutil
    import subprocess as sp

    import scripts.harmonize_crew_sanitary_heads as hmod

    fake_root = tmp_path / "repo"
    pid = "classic_cruise_1900"
    src_platform = REPO_ROOT / "data" / "platforms" / pid
    dst_platform = fake_root / "data" / "platforms" / pid
    dst_platform.parent.mkdir(parents=True)
    shutil.copytree(src_platform, dst_platform)

    orig_spatial = (dst_platform / "spatial_layout.json").read_bytes()
    orig_airflow = (dst_platform / "air_flow_paths.json").read_bytes()
    orig_contam_files = {
        p.relative_to(dst_platform / "contam"): p.read_bytes()
        for p in sorted((dst_platform / "contam").rglob("*"))
        if p.is_file()
    }

    monkeypatch.setattr(hmod, "REPO_ROOT", fake_root)
    monkeypatch.setattr(hmod, "find_contamx", lambda: Path("/fake/contamx3"))
    monkeypatch.setattr(hmod, "dry_run_platform", lambda _pid: {"dry_run_ok": True})

    def _failing_run(cmd: list[str], *, check: bool = True) -> None:
        del check
        # Simulate first command mutating contam/, then failing on validation.
        (dst_platform / "contam" / "spurious_unverified.prj").write_text("bad", encoding="utf-8")
        raise sp.CalledProcessError(returncode=1, cmd=cmd)

    monkeypatch.setattr(hmod.subprocess, "run", _failing_run)
    with pytest.raises(sp.CalledProcessError):
        hmod.apply_and_recommission([pid])

    assert (dst_platform / "spatial_layout.json").read_bytes() == orig_spatial
    assert (dst_platform / "air_flow_paths.json").read_bytes() == orig_airflow
    restored_contam = {
        p.relative_to(dst_platform / "contam"): p.read_bytes()
        for p in sorted((dst_platform / "contam").rglob("*"))
        if p.is_file()
    }
    assert restored_contam == orig_contam_files


def test_pr1632_c10_vs_c10b_food_conditioning_and_diagnostics_hydration() -> None:
    """C10 legacy parity rows classify unconditional; C10b classify 0xF00D; both hydrate diagnostics."""
    c10_dir = REPO_ROOT / "campaigns" / "noro" / "c10_a3_expedite_ablation"
    c10b_dir = REPO_ROOT / "campaigns" / "noro" / "c10b_a3_expedite_ablation"
    c10_red = _load_campaign_module(c10_dir, "reduce.py", "_test_c10_red_pr1632")
    c10b_red = _load_campaign_module(c10b_dir, "reduce.py", "_test_c10b_red_pr1632")

    legacy_row = {
        "arm_id": "N0_baseline",
        "cohort_type": "food_only_parity",
        "hull_label": "expedition_cruise_450",
        "seed": 9401,
        "num_epochs": 168,
        "vsp_posted": False,
        "pax_reported_ar": 0.0,
        "age_ineligible_reported_count": 0,
        "route_count_food": 6,
        "route_count_fomite": 2,
        "route_count_flush_aerosol": 0,
        "route_count_hvac_airborne": 0,
    }
    diag = {
        "food3_telemetry": {
            "lots_minted": 2,
            "servings_served": 80,
            "primary_food_onsets": 6,
            "day0_2_food_onsets": 5,
            "secondary_nonfood_onsets": 2,
        },
    }

    # Without campaign hint, bare food_only_parity is never mislabeled 0xF00D.
    bare = evaluate_food_posting_by_conditioning([legacy_row], diagnostics_by_row=[diag])
    assert bare["receipt_conditioned_0xF00D"]["rows"] == 0
    assert bare["unconditional"]["rows"] == 0
    assert bare["unspecified"]["rows"] == 1
    assert bare["unspecified"]["food3_summary"]["lots_minted_total"] == 2
    assert bare["unspecified"]["food3_summary"]["servings_served_total"] == 80

    # C10 reducer labels unscreened parity rows unconditional and hydrates food3 counts.
    ev_c10 = c10_red.evaluate_ablation([legacy_row], n_permutations=10, diagnostics_by_row=[diag])
    c10_food = ev_c10["wave1c_diagnostics"]["food_posting_by_conditioning"]
    assert c10_food["unconditional"]["rows"] == 1
    assert c10_food["receipt_conditioned_0xF00D"]["rows"] == 0
    assert c10_food["unconditional"]["food3_summary"]["lots_minted_total"] == 2
    assert c10_food["unconditional"]["food3_summary"]["servings_served_total"] == 80

    # C10b reducer labels 0xF00D-screened parity rows receipt_conditioned_0xF00D and hydrates counts.
    ev_c10b = c10b_red.evaluate_ablation([legacy_row], n_permutations=10, diagnostics_by_row=[diag])
    c10b_food = ev_c10b["wave1c_diagnostics"]["food_posting_by_conditioning"]
    assert c10b_food["receipt_conditioned_0xF00D"]["rows"] == 1
    assert c10b_food["unconditional"]["rows"] == 0
    assert c10b_food["receipt_conditioned_0xF00D"]["food3_summary"]["lots_minted_total"] == 2
    assert c10b_food["receipt_conditioned_0xF00D"]["food3_summary"]["primary_food_onsets_total"] == 6


def test_pr1632_gi_specificity_reconciliation_preserves_genuine_and_apparent_tallies() -> None:
    """GI noise false positives inflate apparent posting while reconciling genuine sick calls."""
    import numpy as np

    c5_cell = _load_campaign_module(
        REPO_ROOT / "campaigns" / "noro" / "c5_confirmatory_n20",
        "cell.py",
        "_test_c5_cell_pr1632",
    )
    _reconciliation = c5_cell._reconciliation
    from orchestrator_init import update_ever_reported_ids
    from orchestrator_record import _summary_counts
    from orchestrator_types import SimulationState

    state = SimulationState()
    # Agent 1: healthy passenger who has a GI background noise visit on epoch 1,
    # then later becomes genuinely symptomatic and sick-calls on epoch 2.
    # Agent 2: healthy passenger with GI noise false positive who stays healthy.
    agents_e1 = [
        {
            "agent_id": 1,
            "role": "passenger",
            "infection_state": "susceptible",
            "symptom_presentation": "asymptomatic",
        },
        {
            "agent_id": 2,
            "role": "passenger",
            "infection_state": "susceptible",
            "symptom_presentation": "asymptomatic",
        },
    ]
    syn_e1 = {
        "true_positive_ids": [],
        "noise_ids": [1, 2],
        "noise_reasons": [{"agent_id": 1, "reason": "seasickness"}, {"agent_id": 2, "syndrome": "gastrointestinal"}],
        "sick_call_count": 2,
    }
    update_ever_reported_ids(
        agents_e1,
        syn_e1,
        state.ever_reported_ids,
        state.ever_reported_noise_ids,
        ever_genuine_reported_ids=state.ever_genuine_reported_ids,
        gi_specificity=0.0,
        gi_noise_misclassification_ids=state.ever_gi_noise_misclassification_ids,
        rng=np.random.default_rng(1),
    )
    assert state.ever_reported_ids == {1, 2}
    assert state.ever_gi_noise_misclassification_ids == {1, 2}
    assert state.ever_genuine_reported_ids == set()

    # Epoch 2: Agent 1 now catches norovirus and submits a genuine sick call.
    agents_e2 = [
        {
            "agent_id": 1,
            "role": "passenger",
            "infection_state": "infected",
            "symptom_presentation": "symptomatic",
        },
        {
            "agent_id": 2,
            "role": "passenger",
            "infection_state": "susceptible",
            "symptom_presentation": "asymptomatic",
        },
    ]
    syn_e2 = {
        "true_positive_ids": [1],
        "noise_ids": [],
        "noise_reasons": [],
        "sick_call_count": 1,
    }
    update_ever_reported_ids(
        agents_e2,
        syn_e2,
        state.ever_reported_ids,
        state.ever_reported_noise_ids,
        ever_genuine_reported_ids=state.ever_genuine_reported_ids,
        gi_specificity=0.0,
        gi_noise_misclassification_ids=state.ever_gi_noise_misclassification_ids,
        rng=np.random.default_rng(2),
    )
    assert state.ever_reported_ids == {1, 2}
    assert state.ever_genuine_reported_ids == {1}

    class _DummyEngine:
        agents: list[Any] = []

    summary = _summary_counts(agents_e2, _DummyEngine(), state, syn_e2)
    assert summary["cumulative_reported_cases_passenger"] == 2
    assert summary["cumulative_genuine_reported_cases_passenger"] == 1
    assert summary["cumulative_gi_noise_misclassifications"] == 2

    line_list = {
        "clinical_cases": [
            {"person_id": "1", "crew": False, "reported_via": "sick_call", "onset_epoch": 2, "report_epoch": 2},
        ],
    }
    recon = _reconciliation(line_list, summary, {"passenger": 0, "crew": 0})
    assert recon["reconciled"] is True

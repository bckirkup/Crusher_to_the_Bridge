#!/usr/bin/env python3
"""Frozen P2-4 single-operating-point verification design matrix."""

from __future__ import annotations

from typing import Any

PATHOGEN_ID = "norwalk_gi"
BUNDLE_ID = "norwalk_only"

ARMS: tuple[dict[str, Any], ...] = (
    {
        "arm_id": "arm_0_shipped_baseline",
        "sanitary_visit_mode": "none",
        "dining_rotation_probability": 0.0,
        "emesis_detectable_min_episodes": 3,
    },
    {
        "arm_id": "arm_1_dw_rot0_k3",
        "sanitary_visit_mode": "dwell_weighted",
        "dining_rotation_probability": 0.0,
        "emesis_detectable_min_episodes": 3,
    },
    {
        "arm_id": "arm_2_dw_rot03_k3",
        "sanitary_visit_mode": "dwell_weighted",
        "dining_rotation_probability": 0.3,
        "emesis_detectable_min_episodes": 3,
    },
    {
        "arm_id": "arm_3_dw_rot0_k1",
        "sanitary_visit_mode": "dwell_weighted",
        "dining_rotation_probability": 0.0,
        "emesis_detectable_min_episodes": 1,
    },
    {
        "arm_id": "arm_4_dw_rot03_k1",
        "sanitary_visit_mode": "dwell_weighted",
        "dining_rotation_probability": 0.3,
        "emesis_detectable_min_episodes": 1,
    },
)

HULLS: tuple[dict[str, Any], ...] = (
    {
        "hull_label": "classic_cruise_1900",
        "platform_id": "classic_cruise_1900",
        "provenance_badge": "Fleet Reference",
        "passengers": 1350,
        "crew": 560,
        "epochs": 168,
    },
    {
        "hull_label": "mega_cruise_5000",
        "platform_id": "mega_cruise_5000",
        "provenance_badge": "Fleet Mega Reference",
        "passengers": 5000,
        "crew": 2000,
        "epochs": 168,
    },
    {
        "hull_label": "explorer_seas_06",
        "platform_id": "explorer_seas_06",
        "provenance_badge": "[In-Sample Diagnostic]",
        "passengers": 3245,
        "crew": 1183,
        "epochs": 176,
    },
    {
        "hull_label": "isakbaeva_c1",
        "platform_id": "spirit_cruise_3000",
        "provenance_badge": "[Untouched Holdout]",
        "passengers": 2318,
        "crew": 988,
        "epochs": 168,
    },
)

NONFOOD_SEEDS = tuple(range(8105, 8115))
FOOD_SEEDS = (1021, 1883, 2960, 2964, 2989, 3643, 3669, 4066)
PATHOGEN_FREE_SEEDS = tuple(range(9101, 9111))

EXPLICIT_SEED = {
    "pathogen": PATHOGEN_ID,
    "count": 5,
    "role": "passenger",
    "epoch": 0,
    "onset_day": -1.0,
    "infection_age_days": 2.2,
    "measurement_note": (
        "five explicit symptomatic infectious passenger introductions, "
        "copied from the frozen P7 design"
    ),
}

SCHEMA_COLUMNS = [
    "run_id", "arm_id", "cohort_type", "hull_label", "platform_id",
    "provenance_badge", "pathogen", "pathogen_id", "seed", "num_epochs",
    "surveillance_strategy", "dose_adjustment", "vsp_lockdown_threshold",
    "sanitary_visit_mode", "dining_rotation_probability",
    "emesis_detectable_min_episodes", "prevalence_scale", "outbreak_occurred",
    "vsp_posted", "epidemic_took_off", "first_vsp_epoch", "max_trigger_status",
    "final_trigger_status", "n_pax", "n_crew", "n_hotel_stewards",
    "ever_infected", "ever_infected_pax", "ever_infected_crew", "ever_ill",
    "ever_ill_pax", "ever_ill_crew", "reported_total", "reported_pax",
    "reported_crew", "pax_reported_ar", "crew_reported_ar",
    "a2_onboard_presentation", "a5_posted", "a5_raw", "gi_onsets_day7_pax",
    "gi_onsets_day7_crew", "infirmary_ex_decl_pax", "infirmary_crew", "recon_ok",
    "cabinmate_sar_strict_temporal", "cabinmate_sar_any_additional",
    "strict_secondary_cases", "strict_at_risk_cabinmates",
    "affected_multi_berth_cabins", "sukhrie_r_sym", "sukhrie_r_asym",
    "sukhrie_r_asym_over_r_sym", "sukhrie_within_upper_bound",
    "sukhrie_sec_sym", "sukhrie_sec_asym_only",
    "sukhrie_sec_recovered_shedding", "sukhrie_sec_unknown", "sukhrie_sym_hosts",
    "sukhrie_asym_hosts", "galley_crew_cabin_deliveries",
    "galley_crew_emesis_cleanups", "service_deliveries",
    "cleanup_steward_responses", "food_dominant_infections",
    "fomite_dominant_infections", "direct_contact_dominant_infections",
    "caregiver_dominant_infections", "aerosol_dominant_infections",
    "cs_objects_count", "stoplight_alert_fired",
    "stoplight_syndromic_amber_fired", "stoplight_syndromic_red_fired",
    "stoplight_env_amber_or_red_fired",
    "stoplight_clinical_amber_or_red_fired", "stoplight_amber_fired",
    "stoplight_red_fired", "vsp_731_violations", "wall_clock_s",
]

# ADV-094: Additive telemetry columns emitted by new cell runs while keeping
# SCHEMA_COLUMNS backward-compatible with legacy 79-column receipts.
EXTENDED_TELEMETRY_COLUMNS = [
    "resolved_a2_clinical_fraction",
    "sukhrie_sec_incubating_source",
    "sukhrie_incubating_hosts",
]

# Wave 3 confirmatory draw readiness: small expedition cruise hull metadata
# (verified against data/platforms/expedition_cruise_450/deck_manifest.json).
EXPEDITION_CONFIRMATORY_HULL: dict[str, Any] = {
    "hull_label": "expedition_cruise_450",
    "platform_id": "expedition_cruise_450",
    "provenance_badge": "Fleet Expedition Reference",
    "passengers": 300,
    "crew": 150,
    "epochs": 168,
}


def _nonfood_cells() -> list[dict[str, Any]]:
    cells = []
    for seed in NONFOOD_SEEDS:
        for arm in ARMS:
            for hull in HULLS:
                cells.append({
                    "cohort_type": "nonfood_explicit5",
                    "seed": seed,
                    "prevalence_scale": 0.0,
                    "explicit_seeds": [dict(EXPLICIT_SEED)],
                    "arm": arm,
                    "hull": hull,
                })
    return cells


def _food_cells() -> list[dict[str, Any]]:
    cells = []
    for seed in FOOD_SEEDS:
        for arm in ARMS:
            for hull in HULLS:
                cells.append({
                    "cohort_type": "food_only_minted8",
                    "seed": seed,
                    "prevalence_scale": 0.1,
                    "explicit_seeds": [],
                    "arm": arm,
                    "hull": hull,
                })
    return cells


def _pathogen_free_cells() -> list[dict[str, Any]]:
    cells = []
    for seed in PATHOGEN_FREE_SEEDS:
        for hull in HULLS:
            cells.append({
                "cohort_type": "pathogen_free_fwer",
                "seed": seed,
                "prevalence_scale": 0.0,
                "explicit_seeds": [],
                "arm": ARMS[0],
                "hull": hull,
            })
    return cells


MATRIX = _nonfood_cells() + _food_cells() + _pathogen_free_cells()


def cell_for_index(index: int) -> dict[str, Any]:
    if index < 0 or index >= len(MATRIX):
        raise IndexError(f"matrix index {index} outside 0..{len(MATRIX) - 1}")
    return MATRIX[index]


def run_id_for_cell(cell: dict[str, Any]) -> str:
    arm = cell["arm"]["arm_id"]
    hull = cell["hull"]["hull_label"]
    return f"{cell['cohort_type']}__{arm}__{hull}__s{cell['seed']}"

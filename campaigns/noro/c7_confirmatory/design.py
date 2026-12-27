"""Frozen design matrix for the powered C7 Norovirus confirmatory battery (ADV-102/103).

315 cells total across 1 pre-registered multi-route arm (M = 1, holm_family_size = 1):
  - nonfood_primary:    45 seeds x 5 canonical cruise hulls = 225 cells
                        (exact binomial power for C3 Explorer takeoff H0: p <= 0.25
                         at alpha = 0.05 one-sided: 86.98% at p1 = 0.45, 96.38% at p1 = 0.50)
  - food_only_parity:    8 seeds x 5 canonical cruise hulls =  40 cells (includes expedition_cruise_450)
  - pathogen_free_null: 10 seeds x 5 canonical cruise hulls =  50 cells (includes expedition_cruise_450)
"""

from __future__ import annotations

from typing import Any

CAMPAIGN_ID = "noro_c7_confirmatory"
CELL_SCHEMA = "crusher/c7-confirmatory-cell/v1"
PATHOGEN_ID = "norwalk_gi"
PATHOGEN_PROFILE = "norovirus"
BUNDLE_ID = "norwalk_only"

ARMS: tuple[dict[str, Any], ...] = (
    {
        "arm_id": "arm_c7_dw_rot0_k1_multiroute",
        "sanitary_visit_mode": "dwell_weighted",
        "dining_rotation_probability": 0.0,
        "emesis_detectable_min_episodes": 1,
        "flush_aerosol_fraction": 2e-6,
        "flush_aerosol_exhaust_overboard": True,
        "sanitary_exit_hand_wash": True,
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
    {
        "hull_label": "expedition_cruise_450",
        "platform_id": "expedition_cruise_450",
        "provenance_badge": "Fleet Expedition Reference",
        "passengers": 300,
        "crew": 150,
        "epochs": 168,
    },
)

HULL_BY_LABEL = {hull["hull_label"]: hull for hull in HULLS}
MEGA_HULL_LABEL = "mega_cruise_5000"
EXPLORER_HULL_LABEL = "explorer_seas_06"
ISAKBAEVA_HULL_LABEL = "isakbaeva_c1"
EXPEDITION_HULL_LABEL = "expedition_cruise_450"
FLEET_A5_HULL_LABELS = (
    "classic_cruise_1900",
    "mega_cruise_5000",
    "isakbaeva_c1",
)
FOOD_HULLS = HULLS
PATHOGEN_FREE_HULLS = HULLS

NONFOOD_SEEDS = tuple(range(8105, 8150))  # 45 seeds/hull
FOOD_SEEDS = (1021, 1883, 2960, 2964, 2989, 3643, 3669, 4066)  # 8 seeds/hull
PATHOGEN_FREE_SEEDS = tuple(range(9101, 9111))  # 10 seeds/hull

CANARY_SIZE = 20
PRERECEIPT_CANARY_SIZES = (CANARY_SIZE,)
CANARY_NONFOOD_SEEDS = (8105, 8106)
CANARY_NONFOOD_SEED = 8105
CANARY_FOOD_SEED = 1021
CANARY_PATHOGEN_FREE_SEED = 9101

EXPLICIT_SEED: dict[str, Any] = {
    "pathogen": PATHOGEN_ID,
    "count": 5,
    "role": "passenger",
    "epoch": 0,
    "onset_day": -1.0,
    "infection_age_days": 2.2,
    "measurement_note": (
        "five explicit symptomatic infectious passenger introductions, "
        "matching the frozen P2-4/P7/C5 pattern"
    ),
}

SCHEMA_COLUMNS = [
    "run_id", "arm_id", "cohort_type", "hull_label", "platform_id",
    "provenance_badge", "pathogen", "pathogen_id", "seed", "num_epochs",
    "surveillance_strategy", "dose_adjustment", "vsp_lockdown_threshold",
    "sanitary_visit_mode", "dining_rotation_probability",
    "emesis_detectable_min_episodes", "flush_aerosol_fraction",
    "flush_aerosol_exhaust_overboard", "sanitary_exit_hand_wash",
    "prevalence_scale", "outbreak_occurred",
    "vsp_posted", "epidemic_took_off", "first_vsp_epoch", "max_trigger_status",
    "final_trigger_status", "n_pax", "n_crew", "n_hotel_stewards",
    "ever_infected", "ever_infected_pax", "ever_infected_crew", "ever_ill",
    "ever_ill_pax", "ever_ill_crew", "reported_total", "reported_pax",
    "reported_crew", "pax_reported_ar", "crew_reported_ar",
    "a2_onboard_presentation", "a3_runtime", "a5_posted", "a5_raw",
    "gi_onsets_day7_pax", "gi_onsets_day7_crew", "infirmary_ex_decl_pax",
    "infirmary_crew", "recon_ok", "cabinmate_sar_strict_temporal",
    "cabinmate_sar_any_additional", "day5_cabinmate_or_scored", "strict_secondary_cases",
    "strict_at_risk_cabinmates", "affected_multi_berth_cabins",
    "resolved_a2_clinical_fraction", "sukhrie_r_sym", "sukhrie_r_asym",
    "sukhrie_r_asym_over_r_sym", "sukhrie_within_upper_bound",
    "sukhrie_sec_sym", "sukhrie_sec_asym_only",
    "sukhrie_sec_incubating_source", "sukhrie_sec_recovered_shedding",
    "sukhrie_sec_unknown", "sukhrie_total_human_secondaries",
    "sukhrie_sym_hosts", "sukhrie_asym_hosts", "sukhrie_incubating_hosts",
    "galley_crew_cabin_deliveries", "galley_crew_emesis_cleanups",
    "service_deliveries", "cleanup_steward_responses",
    "food_dominant_infections", "fomite_dominant_infections",
    "direct_contact_dominant_infections", "caregiver_dominant_infections",
    "aerosol_dominant_infections", "route_count_direct_contact",
    "route_count_caregiver", "route_count_fomite", "route_count_food",
    "route_count_aerosol", "route_count_droplet",
    "route_count_hvac_airborne", "route_count_emesis_aerosol",
    "route_count_flush_aerosol", "route_count_environmental_source",
    "route_count_other", "cs_objects_count", "stoplight_alert_fired",
    "stoplight_syndromic_amber_fired", "stoplight_syndromic_red_fired",
    "stoplight_env_amber_or_red_fired",
    "stoplight_clinical_amber_or_red_fired", "stoplight_amber_fired",
    "stoplight_red_fired", "vsp_731_violations", "wall_clock_s",
]

# Step 1 S1-B (ADV-113 / ADV-127 / ADV-015): Additive operational telemetry
# columns emitted by C7 cell runs and exported in run_summary.csv while keeping
# SCHEMA_COLUMNS backward-compatible with completed Wave 3 receipts.
EXTENDED_OPERATIONAL_TELEMETRY_COLUMNS = [
    "n_crew_bridge",
    "crew_duty_exclusion_enabled",
    "crew_duty_exclusion_excluded_hosts",
    "crew_duty_exclusion_food_hosts",
    "crew_duty_exclusion_nonfood_hosts",
    "crew_duty_exclusion_refused_events",
    "crew_duty_exclusion_released_events",
    "crew_duty_exclusion_off_duty_at_end",
    "steward_deliveries_per_steward_day",
    "steward_cleanups_per_steward_day",
    "steward_mlc_load_hours_per_steward_day",
    "steward_mlc_14h_utilization",
    "steward_mlc_14h_exceeded",
]
CSV_SCHEMA_COLUMNS = [*SCHEMA_COLUMNS, *EXTENDED_OPERATIONAL_TELEMETRY_COLUMNS]

HOLDOUT_PROTECTIONS: dict[str, Any] = {
    "covid_h5_read_or_scored": False,
    "covid_t3_read_or_scored": False,
    "greg_mortimer_read_or_scored_or_executed": False,
    "isakbaeva_day5_cabinmate_or_scored": False,
    "c5_confirmatory_n20_run_summary_immutable": True,
    "parameters_fitted_to_validation_anchors": False,
}


def _cell(
    seed: int,
    arm: dict[str, Any],
    hull: dict[str, Any],
    cohort_type: str,
    prevalence_scale: float,
    explicit_seeds: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "seed": seed,
        "arm": arm,
        "hull": hull,
        "cohort_type": cohort_type,
        "prevalence_scale": prevalence_scale,
        "explicit_seeds": explicit_seeds,
    }


def _nonfood_cells() -> list[dict[str, Any]]:
    return [
        _cell(seed, arm, hull, "nonfood_primary", 0.0, [EXPLICIT_SEED])
        for seed in NONFOOD_SEEDS
        for arm in ARMS
        for hull in HULLS
    ]


def _food_cells() -> list[dict[str, Any]]:
    return [
        _cell(seed, arm, hull, "food_only_parity", 0.1, [])
        for seed in FOOD_SEEDS
        for arm in ARMS
        for hull in FOOD_HULLS
    ]


def _pathogen_free_cells() -> list[dict[str, Any]]:
    return [
        _cell(seed, arm, hull, "pathogen_free_null", 0.0, [])
        for seed in PATHOGEN_FREE_SEEDS
        for arm in ARMS
        for hull in PATHOGEN_FREE_HULLS
    ]


def _canary_first_order(
    nonfood: list[dict[str, Any]],
    food: list[dict[str, Any]],
    pathogen_free: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    canary_nonfood = [c for c in nonfood if c["seed"] in CANARY_NONFOOD_SEEDS]
    canary_food = [c for c in food if c["seed"] == CANARY_FOOD_SEED]
    canary_null = [c for c in pathogen_free if c["seed"] == CANARY_PATHOGEN_FREE_SEED]
    rest_nonfood = [c for c in nonfood if c["seed"] not in CANARY_NONFOOD_SEEDS]
    rest_food = [c for c in food if c["seed"] != CANARY_FOOD_SEED]
    rest_null = [c for c in pathogen_free if c["seed"] != CANARY_PATHOGEN_FREE_SEED]
    return (
        canary_nonfood
        + canary_food
        + canary_null
        + rest_nonfood
        + rest_food
        + rest_null
    )


MATRIX = _canary_first_order(_nonfood_cells(), _food_cells(), _pathogen_free_cells())
MATRIX_TOKENS = tuple(range(len(MATRIX)))

assert len(MATRIX) == 315
assert len([c for c in MATRIX if c["cohort_type"] == "nonfood_primary"]) == 225
assert len([c for c in MATRIX if c["cohort_type"] == "food_only_parity"]) == 40
assert len([c for c in MATRIX if c["cohort_type"] == "pathogen_free_null"]) == 50


def matrix_coordinate(cell: dict[str, Any]) -> tuple[str, str, str, int]:
    return (
        cell["cohort_type"],
        cell["arm"]["arm_id"],
        cell["hull"]["hull_label"],
        cell["seed"],
    )


def cell_for_index(index: int) -> dict[str, Any]:
    if index < 0 or index >= len(MATRIX):
        raise IndexError(f"matrix index {index} outside 0..{len(MATRIX) - 1}")
    return MATRIX[index]


def run_id_for_cell(cell: dict[str, Any]) -> str:
    arm = cell["arm"]["arm_id"]
    hull = cell["hull"]["hull_label"]
    return f"{cell['cohort_type']}__{arm}__{hull}__s{cell['seed']}"

"""Frozen design matrix for the bounded C9 Norovirus orthogonal ablation (<= 160 cells).

Exploratory diagnostic ablation across 2 canonical cruise hulls
(``explorer_seas_06`` and ``mega_cruise_5000``), 40 cells/arm = 160 cells total:
  - N0_baseline (40 cells = 20 CRN seeds x 2 hulls):
      sanitary_visit_mode="dwell_weighted", dining_rotation_probability=0.3,
      emesis_detectable_min_episodes=3, flush_aerosol_fraction=0.0,
      flush_cabin_wet_unit_exhaust=False, sanitary_exit_hand_wash=False
  - N1_hand_wash (40 cells = 20 CRN seeds x 2 hulls):
      N0 + enteric-scoped sanitary_exit_hand_wash=True only
  - N2_wet_unit_flush_low / N2_wet_unit_flush_high (40 cells total = 10 CRN seeds x 2 endpoints x 2 hulls):
      N0 + flush_cabin_wet_unit_exhaust=True + flush_aerosol_exhaust_overboard=True
      sweeping the registered Johnson/Boles bracket endpoints {1e-9, 1e-3}
      (never adopts an unregistered single point inside the frozen [1e-9, 1e-3] span)
  - N3_rot0 (40 cells = 20 CRN seeds x 2 hulls):
      N0 + dining_rotation_probability=0.0 contrast vs 0.3

This is an exploratory_diagnostic orthogonal ablation (NOT a 315-cell confirmatory
promotion bundle). Shared parameter keys (flush_cabin_wet_unit_exhaust,
flush_aerosol_fraction, sanitary_exit_hand_wash, dining_rotation_probability)
are coordinated with Track 2A-1.
"""

from __future__ import annotations

from typing import Any

CAMPAIGN_ID = "noro_c9_orthogonal_ablation"
CAMPAIGN_CLASS = "exploratory_diagnostic"
CELL_SCHEMA = "crusher/c9-orthogonal-ablation-cell/v1"
PATHOGEN_ID = "norwalk_gi"
PATHOGEN_PROFILE = "norovirus"
BUNDLE_ID = "norwalk_only"

# Registered Johnson (2013) / Boles (2021) sweep bracket endpoints (docs/norovirus/flush_aerosolisation_v1.md).
FLUSH_AEROSOL_BRACKET_LOW = 1e-9
FLUSH_AEROSOL_BRACKET_HIGH = 1e-3

ARMS: tuple[dict[str, Any], ...] = (
    {
        "arm_id": "N0_baseline",
        "group": "N0",
        "label": "Baseline (dwell_weighted, rot=0.3, k=3, flush=0, hw=False)",
        "sanitary_visit_mode": "dwell_weighted",
        "dining_rotation_probability": 0.3,
        "emesis_detectable_min_episodes": 3,
        "flush_aerosol_fraction": 0.0,
        "flush_aerosol_exhaust_overboard": True,
        "flush_cabin_wet_unit_exhaust": False,
        "sanitary_exit_hand_wash": False,
    },
    {
        "arm_id": "N1_hand_wash",
        "group": "N1",
        "label": "+hand_wash (enteric-scoped sanitary_exit_hand_wash=True)",
        "sanitary_visit_mode": "dwell_weighted",
        "dining_rotation_probability": 0.3,
        "emesis_detectable_min_episodes": 3,
        "flush_aerosol_fraction": 0.0,
        "flush_aerosol_exhaust_overboard": True,
        "flush_cabin_wet_unit_exhaust": False,
        "sanitary_exit_hand_wash": True,
    },
    {
        "arm_id": "N2_wet_unit_flush_low",
        "group": "N2",
        "label": "+wet_unit_flush Johnson lower bracket (1e-9, cabin wet-unit exhaust=True)",
        "sanitary_visit_mode": "dwell_weighted",
        "dining_rotation_probability": 0.3,
        "emesis_detectable_min_episodes": 3,
        "flush_aerosol_fraction": 1e-9,
        "flush_aerosol_exhaust_overboard": True,
        "flush_cabin_wet_unit_exhaust": True,
        "sanitary_exit_hand_wash": False,
    },
    {
        "arm_id": "N2_wet_unit_flush_high",
        "group": "N2",
        "label": "+wet_unit_flush Boles upper bracket (1e-3, cabin wet-unit exhaust=True)",
        "sanitary_visit_mode": "dwell_weighted",
        "dining_rotation_probability": 0.3,
        "emesis_detectable_min_episodes": 3,
        "flush_aerosol_fraction": 1e-3,
        "flush_aerosol_exhaust_overboard": True,
        "flush_cabin_wet_unit_exhaust": True,
        "sanitary_exit_hand_wash": False,
    },
    {
        "arm_id": "N3_rot0",
        "group": "N3",
        "label": "+rot0 (dining_rotation_probability=0.0 contrast vs 0.3)",
        "sanitary_visit_mode": "dwell_weighted",
        "dining_rotation_probability": 0.0,
        "emesis_detectable_min_episodes": 3,
        "flush_aerosol_fraction": 0.0,
        "flush_aerosol_exhaust_overboard": True,
        "flush_cabin_wet_unit_exhaust": False,
        "sanitary_exit_hand_wash": False,
    },
)

ARM_BY_ID = {arm["arm_id"]: arm for arm in ARMS}
BASELINE_ARM_ID = "N0_baseline"

HULLS: tuple[dict[str, Any], ...] = (
    {
        "hull_label": "explorer_seas_06",
        "platform_id": "explorer_seas_06",
        "provenance_badge": "[In-Sample Diagnostic]",
        "passengers": 3245,
        "crew": 1183,
        "epochs": 176,
    },
    {
        "hull_label": "mega_cruise_5000",
        "platform_id": "mega_cruise_5000",
        "provenance_badge": "Fleet Mega Reference",
        "passengers": 5000,
        "crew": 2000,
        "epochs": 168,
    },
)

HULL_BY_LABEL = {hull["hull_label"]: hull for hull in HULLS}
EXPLORER_HULL_LABEL = "explorer_seas_06"
MEGA_HULL_LABEL = "mega_cruise_5000"

FULL_ARM_SEEDS: tuple[int, ...] = tuple(range(9201, 9221))  # 20 CRN seeds/hull
BRACKET_ENDPOINT_SEEDS: tuple[int, ...] = tuple(range(9201, 9211))  # 10 CRN seeds/hull/endpoint (20/hull in N2)
CANARY_SEEDS: tuple[int, ...] = (9201, 9202)
CANARY_SIZE = len(CANARY_SEEDS) * len(ARMS) * len(HULLS)  # 20 cells (2 CRN seeds x 5 arm specs x 2 hulls)
PRERECEIPT_CANARY_SIZES = (CANARY_SIZE,)

SEEDS_BY_ARM_ID: dict[str, tuple[int, ...]] = {
    "N0_baseline": FULL_ARM_SEEDS,
    "N1_hand_wash": FULL_ARM_SEEDS,
    "N2_wet_unit_flush_low": BRACKET_ENDPOINT_SEEDS,
    "N2_wet_unit_flush_high": BRACKET_ENDPOINT_SEEDS,
    "N3_rot0": FULL_ARM_SEEDS,
}

EXPLICIT_SEED: dict[str, Any] = {
    "pathogen": PATHOGEN_ID,
    "count": 5,
    "role": "passenger",
    "epoch": 0,
    "onset_day": -1.0,
    "infection_age_days": 2.2,
    "measurement_note": (
        "five explicit symptomatic infectious passenger introductions, "
        "matching the frozen P2-4/P7/C5/C7 pattern"
    ),
}

SCHEMA_COLUMNS = [
    "run_id", "arm_id", "arm_group", "cohort_type", "hull_label", "platform_id",
    "provenance_badge", "pathogen", "pathogen_id", "seed", "num_epochs",
    "surveillance_strategy", "dose_adjustment", "vsp_lockdown_threshold",
    "sanitary_visit_mode", "dining_rotation_probability",
    "emesis_detectable_min_episodes", "flush_aerosol_fraction",
    "flush_aerosol_exhaust_overboard", "flush_cabin_wet_unit_exhaust",
    "sanitary_exit_hand_wash", "prevalence_scale", "outbreak_occurred",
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


def _ablation_cell(seed: int, arm: dict[str, Any], hull: dict[str, Any]) -> dict[str, Any]:
    return {
        "seed": seed,
        "arm": arm,
        "hull": hull,
        "ablation_stratum": "nonfood_ablation",
        "prevalence_scale": 0.0,
        "explicit_seeds": [EXPLICIT_SEED],
    }


def _arm_non_canary_cells(arm: dict[str, Any], canary_seeds: set[int]) -> list[dict[str, Any]]:
    return [
        _ablation_cell(seed, arm, hull)
        for seed in SEEDS_BY_ARM_ID[arm["arm_id"]]
        if seed not in canary_seeds
        for hull in HULLS
    ]


def _build_matrix() -> list[dict[str, Any]]:
    canary = [
        _ablation_cell(seed, arm, hull)
        for seed in CANARY_SEEDS
        for arm in ARMS
        for hull in HULLS
    ]
    canary_seed_set = set(CANARY_SEEDS)
    rest: list[dict[str, Any]] = []
    for arm in ARMS:
        rest.extend(_arm_non_canary_cells(arm, canary_seed_set))
    return canary + rest


MATRIX: list[dict[str, Any]] = _build_matrix()
MATRIX_TOKENS: tuple[int, ...] = tuple(range(len(MATRIX)))

assert len(MATRIX) == 160
assert CANARY_SIZE == 20
assert len([c for c in MATRIX if c["arm"]["group"] == "N0"]) == 40
assert len([c for c in MATRIX if c["arm"]["group"] == "N1"]) == 40
assert len([c for c in MATRIX if c["arm"]["group"] == "N2"]) == 40
assert len([c for c in MATRIX if c["arm"]["group"] == "N3"]) == 40


def matrix_coordinate(cell: dict[str, Any]) -> tuple[str, str, str, int]:
    return (
        "nonfood_primary",
        cell["arm"]["arm_id"],
        cell["hull"]["hull_label"],
        int(cell["seed"]),
    )


def cell_for_index(index: int) -> dict[str, Any]:
    if index < 0 or index >= len(MATRIX):
        raise IndexError(f"matrix index {index} outside 0..{len(MATRIX) - 1}")
    return MATRIX[index]


def run_id_for_cell(cell: dict[str, Any]) -> str:
    arm = cell["arm"]["arm_id"]
    hull = cell["hull"]["hull_label"]
    return f"nonfood_primary__{arm}__{hull}__s{cell['seed']}"

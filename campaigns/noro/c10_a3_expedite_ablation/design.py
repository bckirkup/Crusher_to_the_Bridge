"""Frozen design matrix for the C10 Norovirus A3-expedite 3-hull ablation (408 cells).

Exploratory diagnostic ablation validating the Option A1-expedite VSP_AGE
reporting fix across 3 canonical cruise hulls (``explorer_seas_06``,
``mega_cruise_5000``, and ``expedition_cruise_450``) with fixed arms only
(retiring C9-falsified Boles 1e-3 flush aerosol) plus restored
``food_only_parity``:

  - nonfood_primary (360 cells = 90 cells/arm-group = 30 cells/arm-group/hull):
      * N0_baseline (90 cells = 30 CRN seeds x 3 hulls; PI ADV-048 waiver):
          sanitary_visit_mode="dwell_weighted", dining_rotation_probability=0.3,
          emesis_detectable_min_episodes=3, flush_aerosol_fraction=0.0,
          flush_cabin_wet_unit_exhaust=False, sanitary_exit_hand_wash=False
      * N1_hand_wash (90 cells = 30 CRN seeds x 3 hulls; PI ADV-048 waiver):
          N0 + enteric-scoped sanitary_exit_hand_wash=True only
      * N2_wet_unit_flush_low / N2_wet_unit_flush_johnson_hi (90 cells = 15 CRN seeds x 2 endpoints x 3 hulls; PI ADV-048 waiver):
          N0 + flush_cabin_wet_unit_exhaust=True + flush_aerosol_exhaust_overboard=True
          sweeping the Johnson et al. (2013) flushometer droplet-nuclei endpoints
          {1e-9, 8e-8} inside the frozen [1e-9, 1e-3] sweep-only bracket while
          retiring the C9-falsified Boles (2021) 1e-3 upper endpoint
      * N3_rot0 (90 cells = 30 CRN seeds x 3 hulls; PI ADV-048 waiver):
          N0 + dining_rotation_probability=0.0 contrast vs 0.3
  - food_only_parity (48 cells = 16 fresh seeds x 3 hulls on N0_baseline):
      prevalence_scale=0.1, explicit_seeds=[]

This is an exploratory_diagnostic campaign (NOT a confirmatory promotion bundle).
``mega_cruise_5000`` A5_posted is reported as diagnostic-only pending the
separate ADV-117 crew sanitary-head layout PR.
"""

from __future__ import annotations

from typing import Any

CAMPAIGN_ID = "noro_c10_a3_expedite_ablation"
CAMPAIGN_CLASS = "exploratory_diagnostic"
CELL_SCHEMA = "crusher/c10-a3-expedite-ablation-cell/v1"
PATHOGEN_ID = "norwalk_gi"
PATHOGEN_PROFILE = "norovirus"
BUNDLE_ID = "norwalk_only"

# Registered Johnson et al. (2013) flushometer droplet-nuclei endpoints
# (docs/parameter_provenance_register.md; strictly inside frozen [1e-9, 1e-3]
# sweep-only bracket while retiring C9-falsified Boles 1e-3).
FLUSH_AEROSOL_JOHNSON_LOW = 1e-9
FLUSH_AEROSOL_JOHNSON_HIGH = 8e-8

ARMS: tuple[dict[str, Any], ...] = (
    {
        "arm_id": "N0_baseline",
        "group": "N0",
        "label": "Baseline (Option A1-expedite, dwell_weighted, rot=0.3, k=3, flush=0, hw=False)",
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
        "label": "+wet_unit_flush Johnson lower endpoint (1e-9, cabin wet-unit exhaust=True)",
        "sanitary_visit_mode": "dwell_weighted",
        "dining_rotation_probability": 0.3,
        "emesis_detectable_min_episodes": 3,
        "flush_aerosol_fraction": FLUSH_AEROSOL_JOHNSON_LOW,
        "flush_aerosol_exhaust_overboard": True,
        "flush_cabin_wet_unit_exhaust": True,
        "sanitary_exit_hand_wash": False,
    },
    {
        "arm_id": "N2_wet_unit_flush_johnson_hi",
        "group": "N2",
        "label": "+wet_unit_flush Johnson upper endpoint (8e-8, cabin wet-unit exhaust=True)",
        "sanitary_visit_mode": "dwell_weighted",
        "dining_rotation_probability": 0.3,
        "emesis_detectable_min_episodes": 3,
        "flush_aerosol_fraction": FLUSH_AEROSOL_JOHNSON_HIGH,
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
        "a5_diagnostic_only": False,
    },
    {
        "hull_label": "mega_cruise_5000",
        "platform_id": "mega_cruise_5000",
        "provenance_badge": "Fleet Mega Reference",
        "passengers": 5000,
        "crew": 2000,
        "epochs": 168,
        "a5_diagnostic_only": True,
    },
    {
        "hull_label": "expedition_cruise_450",
        "platform_id": "expedition_cruise_450",
        "provenance_badge": "Fleet Expedition Reference",
        "passengers": 300,
        "crew": 150,
        "epochs": 168,
        "a5_diagnostic_only": False,
    },
)

HULL_BY_LABEL = {hull["hull_label"]: hull for hull in HULLS}
EXPLORER_HULL_LABEL = "explorer_seas_06"
MEGA_HULL_LABEL = "mega_cruise_5000"
EXPEDITION_HULL_LABEL = "expedition_cruise_450"
PRIMARY_A5_HULL_LABELS: tuple[str, ...] = (EXPLORER_HULL_LABEL, EXPEDITION_HULL_LABEL)
DIAGNOSTIC_A5_HULL_LABELS: tuple[str, ...] = (MEGA_HULL_LABEL,)

# Fresh seed pools strictly disjoint from C5/C7 (8105..8149, 1021..4066, 9101..9110) and C9 (9201..9220).
NONFOOD_FULL_SEEDS: tuple[int, ...] = tuple(range(9301, 9331))        # 30 CRN seeds/hull (PI ADV-048 waiver)
NONFOOD_N2_ENDPOINT_SEEDS: tuple[int, ...] = tuple(range(9301, 9316))  # 15 CRN seeds/hull/endpoint (30/hull in N2; PI ADV-048 waiver)
FOOD_PARITY_SEEDS: tuple[int, ...] = tuple(range(9401, 9417))          # 16 fresh seeds/hull on N0_baseline

CANARY_NONFOOD_SEEDS: tuple[int, ...] = (9301, 9302)
CANARY_FOOD_SEEDS: tuple[int, ...] = (9401, 9402)
CANARY_SIZE = (
    len(CANARY_NONFOOD_SEEDS) * len(ARMS) * len(HULLS)
    + len(CANARY_FOOD_SEEDS) * len(HULLS)
)  # 30 nonfood + 6 food_only_parity = 36 cells
PER_BLOCK_CANARY_SIZE = len(CANARY_NONFOOD_SEEDS) * len(HULLS)  # 6 cells/block (2 seeds x 3 hulls)
PRERECEIPT_CANARY_SIZES = (PER_BLOCK_CANARY_SIZE, CANARY_SIZE)

SEEDS_BY_ARM_ID: dict[str, tuple[int, ...]] = {
    "N0_baseline": NONFOOD_FULL_SEEDS,
    "N1_hand_wash": NONFOOD_FULL_SEEDS,
    "N2_wet_unit_flush_low": NONFOOD_N2_ENDPOINT_SEEDS,
    "N2_wet_unit_flush_johnson_hi": NONFOOD_N2_ENDPOINT_SEEDS,
    "N3_rot0": NONFOOD_FULL_SEEDS,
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
        "matching the frozen P2-4/P7/C5/C7/C9 pattern"
    ),
}

C10_A3_EXPEDITE_TELEMETRY_COLUMNS = [
    "age_eligible_count",
    "age_ineligible_reported_count",
    "caregiver_expedited_reports",
    "ever_true_positive_syndromic",
]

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
    *C10_A3_EXPEDITE_TELEMETRY_COLUMNS,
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


def _nonfood_cell(seed: int, arm: dict[str, Any], hull: dict[str, Any]) -> dict[str, Any]:
    return {
        "seed": seed,
        "arm": arm,
        "hull": hull,
        "cohort_type": "nonfood_primary",
        "prevalence_scale": 0.0,
        "explicit_seeds": [EXPLICIT_SEED],
    }


def _food_parity_cell(seed: int, hull: dict[str, Any]) -> dict[str, Any]:
    return {
        "seed": seed,
        "arm": ARM_BY_ID[BASELINE_ARM_ID],
        "hull": hull,
        "cohort_type": "food_only_parity",
        "prevalence_scale": 0.1,
        "explicit_seeds": [],
    }


def _arm_non_canary_cells(arm: dict[str, Any], canary_seeds: set[int]) -> list[dict[str, Any]]:
    return [
        _nonfood_cell(seed, arm, hull)
        for seed in SEEDS_BY_ARM_ID[arm["arm_id"]]
        if seed not in canary_seeds
        for hull in HULLS
    ]


def _build_matrix() -> list[dict[str, Any]]:
    canary_nonfood = [
        _nonfood_cell(seed, arm, hull)
        for seed in CANARY_NONFOOD_SEEDS
        for arm in ARMS
        for hull in HULLS
    ]
    canary_food = [
        _food_parity_cell(seed, hull)
        for seed in CANARY_FOOD_SEEDS
        for hull in HULLS
    ]
    canary_nonfood_set = set(CANARY_NONFOOD_SEEDS)
    canary_food_set = set(CANARY_FOOD_SEEDS)
    rest_nonfood: list[dict[str, Any]] = []
    for arm in ARMS:
        rest_nonfood.extend(_arm_non_canary_cells(arm, canary_nonfood_set))
    rest_food = [
        _food_parity_cell(seed, hull)
        for seed in FOOD_PARITY_SEEDS
        if seed not in canary_food_set
        for hull in HULLS
    ]
    return canary_nonfood + canary_food + rest_nonfood + rest_food


MATRIX: list[dict[str, Any]] = _build_matrix()
MATRIX_TOKENS: tuple[int, ...] = tuple(range(len(MATRIX)))

assert len(MATRIX) == 408
assert CANARY_SIZE == 36
assert len([c for c in MATRIX if c["cohort_type"] == "nonfood_primary"]) == 360
assert len([c for c in MATRIX if c["cohort_type"] == "food_only_parity"]) == 48
assert len([c for c in MATRIX if c["cohort_type"] == "nonfood_primary" and c["arm"]["group"] == "N0"]) == 90
assert len([c for c in MATRIX if c["cohort_type"] == "nonfood_primary" and c["arm"]["group"] == "N1"]) == 90
assert len([c for c in MATRIX if c["cohort_type"] == "nonfood_primary" and c["arm"]["group"] == "N2"]) == 90
assert len([c for c in MATRIX if c["cohort_type"] == "nonfood_primary" and c["arm"]["group"] == "N3"]) == 90


def block_indices_by_arm_stratum() -> dict[str, list[int]]:
    """Partition MATRIX indices into 6 disjoint arm/stratum blocks (canary indices first)."""
    blocks: dict[str, list[int]] = {arm["arm_id"]: [] for arm in ARMS}
    blocks["food_only_parity"] = []
    for idx, cell in enumerate(MATRIX):
        key = "food_only_parity" if cell["cohort_type"] == "food_only_parity" else cell["arm"]["arm_id"]
        blocks[key].append(idx)
    return blocks


def matrix_coordinate(cell: dict[str, Any]) -> tuple[str, str, str, int]:
    return (
        str(cell["cohort_type"]),
        str(cell["arm"]["arm_id"]),
        str(cell["hull"]["hull_label"]),
        int(cell["seed"]),
    )


def cell_for_index(index: int) -> dict[str, Any]:
    if index < 0 or index >= len(MATRIX):
        raise IndexError(f"matrix index {index} outside 0..{len(MATRIX) - 1}")
    return MATRIX[index]


def run_id_for_cell(cell: dict[str, Any]) -> str:
    cohort = cell["cohort_type"]
    arm = cell["arm"]["arm_id"]
    hull = cell["hull"]["hull_label"]
    return f"{cohort}__{arm}__{hull}__s{cell['seed']}"

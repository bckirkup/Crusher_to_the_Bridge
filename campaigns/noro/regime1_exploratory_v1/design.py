"""Regime 1 exploratory multi-hull Norovirus design matrix (580 cells).

Structural Epoch Reset campaign (post-PR #1629: variable cabin occupancy,
always-on age-segregated rhythm, fixed numeric-band CAREGIVER-01) implementing
Wave 1C structural repairs:
  - ADV-114: Promotes ``N1_hand_wash`` (``sanitary_exit_hand_wash=True``) as
    baseline, retires ``N3_rot0``, and includes a ``gi_specificity=0.98``
    sensitivity arm alongside Johnson (2013) flushometer upper endpoint (8e-8).
  - ADV-133: Emits dual ``A3-1`` (pre-censoring AGE-reportable & uncensored
    all-symptomatic) and ``A3-2`` (voyage-end right-censored onboard diagnostic)
    with zero hazard retuning.
  - ADV-134: Separates ``food_only_unconditional`` vs. ``food_only_receipt_conditioned``
    (``0xF00D``) strata on ``N1_hand_wash`` with full ``FOOD-3`` object-level
    telemetry and Days 3-6 secondary fomite spatial-hub decomposition, without
    relaxing frozen ``food_only_parity`` gates.
  - ADV-117: Covers all 5 canonical cruise hulls and reports complement-weighted
    pooled ``A5_posted`` + deterministic seed-cluster bootstrap 95% CI.
"""

from __future__ import annotations

from typing import Any

CAMPAIGN_ID = "noro_regime1_exploratory_v1"
CAMPAIGN_CLASS = "exploratory_diagnostic"
CELL_SCHEMA = "crusher/noro-regime1-exploratory-v1-cell/v1"
PATHOGEN_ID = "norwalk_gi"
PATHOGEN_PROFILE = "norovirus"
BUNDLE_ID = "norwalk_only"

BASELINE_ARM_ID = "N1_hand_wash"
RETIRED_ARM_IDS: tuple[str, ...] = ("N3_rot0",)
FLUSH_AEROSOL_JOHNSON_HIGH = 8e-8

ARMS: tuple[dict[str, Any], ...] = (
    {
        "arm_id": "N1_hand_wash",
        "group": "N1",
        "label": "Promoted baseline (N1_hand_wash, dwell_weighted, rot=0.3, k=3, gi_spec=1.0)",
        "sanitary_visit_mode": "dwell_weighted",
        "dining_rotation_probability": 0.3,
        "emesis_detectable_min_episodes": 3,
        "flush_aerosol_fraction": 0.0,
        "flush_aerosol_exhaust_overboard": True,
        "flush_cabin_wet_unit_exhaust": False,
        "sanitary_exit_hand_wash": True,
        "gi_specificity": 1.0,
    },
    {
        "arm_id": "N1_hw_gi_spec_098",
        "group": "N1_GI",
        "label": "ADV-114 specificity sensitivity (N1_hand_wash + syndromic.gi_specificity=0.98)",
        "sanitary_visit_mode": "dwell_weighted",
        "dining_rotation_probability": 0.3,
        "emesis_detectable_min_episodes": 3,
        "flush_aerosol_fraction": 0.0,
        "flush_aerosol_exhaust_overboard": True,
        "flush_cabin_wet_unit_exhaust": False,
        "sanitary_exit_hand_wash": True,
        "gi_specificity": 0.98,
    },
    {
        "arm_id": "N2_hw_flush_johnson_hi",
        "group": "N2",
        "label": "N1_hand_wash + Johnson (2013) flushometer upper endpoint (8e-8, wet-unit exhaust)",
        "sanitary_visit_mode": "dwell_weighted",
        "dining_rotation_probability": 0.3,
        "emesis_detectable_min_episodes": 3,
        "flush_aerosol_fraction": FLUSH_AEROSOL_JOHNSON_HIGH,
        "flush_aerosol_exhaust_overboard": True,
        "flush_cabin_wet_unit_exhaust": True,
        "sanitary_exit_hand_wash": True,
        "gi_specificity": 1.0,
    },
)

ARM_BY_ID: dict[str, dict[str, Any]] = {arm["arm_id"]: arm for arm in ARMS}

HULLS: tuple[dict[str, Any], ...] = (
    {
        "hull_label": "expedition_cruise_450",
        "platform_id": "expedition_cruise_450",
        "provenance_badge": "Fleet Expedition Reference (Small-Crew Bootstrap A5)",
        "passengers": 300,
        "crew": 150,
        "epochs": 168,
    },
    {
        "hull_label": "classic_cruise_1900",
        "platform_id": "classic_cruise_1900",
        "provenance_badge": "Fleet Classic Reference",
        "passengers": 1340,
        "crew": 560,
        "epochs": 168,
    },
    {
        "hull_label": "spirit_cruise_3000",
        "platform_id": "spirit_cruise_3000",
        "provenance_badge": "Fleet Spirit Reference",
        "passengers": 2100,
        "crew": 900,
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
        "hull_label": "mega_cruise_5000",
        "platform_id": "mega_cruise_5000",
        "provenance_badge": "Fleet Mega Reference",
        "passengers": 5000,
        "crew": 2000,
        "epochs": 168,
    },
)

HULL_BY_LABEL: dict[str, dict[str, Any]] = {h["hull_label"]: h for h in HULLS}

# Canonical pre-receipt progression.  The first five entries of each block are
# the original operational canary shape (one seed across all five hulls).  The
# promoted baseline block then extends its first hull with enough additional
# seeds to give the aggregate scientific receipt 20 independent seeds at one
# parameter cell without changing the frozen 580-cell coordinate matrix.
OPERATIONAL_CANARY_ARRAY_SIZE = 5
SCIENTIFIC_CANARY_BLOCK = "N1_hand_wash"
SCIENTIFIC_CANARY_ARRAY_SIZE = 24
SCIENTIFIC_CANARY_HULL_LABEL = HULLS[0]["hull_label"]
LAUNCHER_MIN_CANARY_CELLS = 20

# Fresh seed pools strictly disjoint from C5/C7, C9, C10 (9301..9416), and C10b (9501..20593).
NONFOOD_FULL_SEEDS: tuple[int, ...] = tuple(range(11001, 11031))       # 30 CRN seeds/hull
NONFOOD_FLUSH_SEEDS: tuple[int, ...] = tuple(range(11001, 11021))      # 20 CRN seeds/hull
FOOD_UNCONDITIONAL_SEEDS: tuple[int, ...] = tuple(range(12001, 12021)) # 20 unscreened seeds/hull

# Pre-voyage 0xF00D receipt-positive seeds (first 16 positive in 21001..27509; zero epochs run).
FOOD_RECEIPT_EXPECTED_ITEM_LINES: dict[int, tuple[str, ...]] = {
    21377: ("shellfish",),
    21589: ("fresh_produce",),
    22040: ("shellfish",),
    22387: ("shellfish",),
    22908: ("shellfish",),
    23995: ("shellfish",),
    24240: ("salad_leaf",),
    24381: ("shellfish",),
    24699: ("shellfish",),
    26009: ("shellfish",),
    26824: ("shellfish",),
    26826: ("shellfish",),
    26846: ("salad_leaf",),
    27038: ("shellfish",),
    27152: ("salad_leaf",),
    27509: ("shellfish",),
}
FOOD_RECEIPT_SEEDS: tuple[int, ...] = tuple(FOOD_RECEIPT_EXPECTED_ITEM_LINES)

SEEDS_BY_ARM_ID: dict[str, tuple[int, ...]] = {
    "N1_hand_wash": NONFOOD_FULL_SEEDS,
    "N1_hw_gi_spec_098": NONFOOD_FULL_SEEDS,
    "N2_hw_flush_johnson_hi": NONFOOD_FLUSH_SEEDS,
}

EXPLICIT_SEED: dict[str, Any] = {
    "pathogen": PATHOGEN_ID,
    "count": 5,
    "role": "passenger",
    "epoch": 0,
    "onset_day": -1.0,
    "infection_age_days": 2.2,
    "measurement_note": "five explicit symptomatic infectious passenger introductions",
}

HOLDOUT_PROTECTIONS: dict[str, Any] = {
    "day5_cabinmate_or_scored": False,
    "c5_confirmatory_read_prohibited": True,
    "greg_mortimer_sealed": True,
    "production_config_untouched": True,
}

WAVE1C_CSV_COLUMNS: list[str] = [
    "run_id", "arm_id", "arm_group", "cohort_type", "food_receipt_conditioned",
    "hull_label", "platform_id", "seed", "num_epochs", "sanitary_exit_hand_wash",
    "gi_specificity", "cumulative_gi_noise_misclassifications",
    "flush_aerosol_fraction", "prevalence_scale", "vsp_posted", "n_pax", "n_crew",
    "ever_infected", "ever_ill", "reported_total", "reported_pax", "reported_crew",
    "pax_reported_ar", "crew_reported_ar", "a3_runtime", "a5_posted",
    "a3_1_pre_censoring_age_reportable", "a3_1_uncensored_all_symptomatic",
    "a3_2_onboard_right_censored", "a3_2_onboard_age_reportable",
    "age_eligible_count", "age_ineligible_reported_count", "caregiver_expedited_reports",
    "food3_lots_minted", "food3_servings_served", "food3_primary_food_onsets",
    "food3_day0_2_food_onsets", "food3_day0_2_food_share",
    "food3_secondary_nonfood_onsets", "food3_secondary_per_primary_ratio",
    "day3_6_fomite_flush_events", "route_count_food", "route_count_fomite",
    "route_count_flush_aerosol", "route_count_hvac_airborne",
    "route_count_direct_contact", "route_count_caregiver",
    "route_count_aerosol", "route_count_droplet", "route_count_emesis_aerosol",
    "route_count_environmental_source", "route_count_other",
    "day5_cabinmate_or_scored", "vsp_731_violations", "recon_ok", "wall_clock_s",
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


def _build_matrix() -> list[dict[str, Any]]:
    cells: list[dict[str, Any]] = []
    for arm in ARMS:
        for seed in SEEDS_BY_ARM_ID[arm["arm_id"]]:
            for hull in HULLS:
                cells.append({
                    "seed": int(seed),
                    "arm": arm,
                    "hull": hull,
                    "cohort_type": "nonfood_primary",
                    "food_receipt_conditioned": False,
                    "prevalence_scale": 0.0,
                    "explicit_seeds": [EXPLICIT_SEED],
                })
    base_arm = ARM_BY_ID[BASELINE_ARM_ID]
    for seed in FOOD_UNCONDITIONAL_SEEDS:
        for hull in HULLS:
            cells.append({
                "seed": int(seed),
                "arm": base_arm,
                "hull": hull,
                "cohort_type": "food_only_unconditional",
                "food_receipt_conditioned": False,
                "prevalence_scale": 0.1,
                "explicit_seeds": [],
            })
    for seed in FOOD_RECEIPT_SEEDS:
        for hull in HULLS:
            cells.append({
                "seed": int(seed),
                "arm": base_arm,
                "hull": hull,
                "cohort_type": "food_only_receipt_conditioned",
                "food_receipt_conditioned": True,
                "prevalence_scale": 0.1,
                "explicit_seeds": [],
            })
    return cells


MATRIX: list[dict[str, Any]] = _build_matrix()
assert len(MATRIX) == 580


def cell_for_index(index: int) -> dict[str, Any]:
    if index < 0 or index >= len(MATRIX):
        raise IndexError(f"Regime 1 Noro matrix index {index} out of range 0..{len(MATRIX) - 1}")
    return MATRIX[index]


def matrix_coordinate(cell: dict[str, Any]) -> tuple[str, str, str, int]:
    return (
        str(cell["cohort_type"]),
        str(cell["arm"]["arm_id"]),
        str(cell["hull"]["hull_label"]),
        int(cell["seed"]),
    )


def run_id_for_cell(cell: dict[str, Any]) -> str:
    return (
        f"r1noro_{cell['cohort_type']}_{cell['arm']['arm_id']}_"
        f"{cell['hull']['hull_label']}_s{int(cell['seed'])}"
    )

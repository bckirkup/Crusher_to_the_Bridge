"""Declared post-#1646 receipt-conditioned Norovirus diagnostic design matrix.

The matrix reuses the frozen Regime 1 ``N1_hand_wash`` mechanism arm and all
five canonical cruise hulls, but replaces unscreened food seeds with a fresh
versioned pre-voyage ``0xF00D`` seed bank.  Positive seeds are round-robined
across item lines, then matrix order is seed-major and hull-minor so the first
24 positive-block array indices contain 20 independent seeds at the first hull,
matching the launcher's scientific-canary contract while witnessing all three
active item lines.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

CAMPAIGN_ID = "noro_regime1_post1646_receipt_diagnostic_v1"
CAMPAIGN_CLASS = "exploratory_diagnostic"
CELL_SCHEMA = "crusher/noro-regime1-post1646-receipt-diagnostic-v1-cell/v1"
PATHOGEN_ID = "norwalk_gi"
PATHOGEN_PROFILE = "norovirus"
BUNDLE_ID = "norwalk_only"
BASELINE_ARM_ID = "N1_hand_wash"
RETIRED_ARM_IDS: tuple[str, ...] = ("N3_rot0",)

ARMS: tuple[dict[str, Any], ...] = (
    {
        "arm_id": "N1_hand_wash",
        "group": "N1",
        "label": "Promoted baseline (N1_hand_wash, dwell_weighted, rot=0.3, k=3, default gi specificity)",
        "sanitary_visit_mode": "dwell_weighted",
        "dining_rotation_probability": 0.3,
        "emesis_detectable_min_episodes": 3,
        "flush_aerosol_fraction": 0.0,
        "flush_aerosol_exhaust_overboard": True,
        "flush_cabin_wet_unit_exhaust": False,
        "sanitary_exit_hand_wash": True,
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

OPERATIONAL_CANARY_ARRAY_SIZE = 5
SCIENTIFIC_CANARY_BLOCK = "food_receipt_positive"
SCIENTIFIC_CANARY_ARRAY_SIZE = 24
SCIENTIFIC_CANARY_HULL_LABEL = HULLS[0]["hull_label"]
LAUNCHER_MIN_CANARY_CELLS = 20

_SEED_BANK_PATH = Path(__file__).with_name("seed_bank.json")
SEED_BANK: dict[str, Any] = json.loads(_SEED_BANK_PATH.read_text(encoding="utf-8"))
SEED_BANK_SHA256 = str(SEED_BANK["manifest_sha256"])

POSITIVE_STRATA: tuple[str, ...] = ("shellfish", "salad_leaf", "fresh_produce")
NULL_STRATUM = "null"


def _window(stratum: str) -> dict[str, Any]:
    matches = [window for window in SEED_BANK["windows"] if window["stratum"] == stratum]
    if len(matches) != 1:
        raise ValueError(f"seed bank must contain exactly one {stratum!r} window")
    return matches[0]


RECEIPT_POSITIVE_SEEDS_BY_STRATUM: dict[str, tuple[int, ...]] = {
    stratum: tuple(int(seed) for seed in _window(stratum)["selected_seeds"])
    for stratum in POSITIVE_STRATA
}
NULL_RECEIPT_SEEDS: tuple[int, ...] = tuple(
    int(seed) for seed in _window(NULL_STRATUM)["selected_seeds"]
)


def _interleaved_positive_seeds() -> tuple[int, ...]:
    """Round-robin strata so bounded canaries witness every active item line."""
    max_count = max(len(RECEIPT_POSITIVE_SEEDS_BY_STRATUM[stratum]) for stratum in POSITIVE_STRATA)
    return tuple(
        RECEIPT_POSITIVE_SEEDS_BY_STRATUM[stratum][position]
        for position in range(max_count)
        for stratum in POSITIVE_STRATA
        if position < len(RECEIPT_POSITIVE_SEEDS_BY_STRATUM[stratum])
    )


POSITIVE_RECEIPT_SEEDS: tuple[int, ...] = _interleaved_positive_seeds()
POSITIVE_SEED_TO_STRATUM: dict[int, str] = {
    seed: stratum
    for stratum, seeds in RECEIPT_POSITIVE_SEEDS_BY_STRATUM.items()
    for seed in seeds
}
NULL_SEED_SET: frozenset[int] = frozenset(NULL_RECEIPT_SEEDS)

FOOD_RECEIPT_EXPECTED_ITEM_LINES: dict[int, tuple[str, ...]] = {
    int(selected["seed"]): tuple(str(line) for line in selected["detail"]["positive_item_lines"])
    for stratum in POSITIVE_STRATA
    for selected in _window(stratum)["selected"]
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


def _receipt_cell(seed: int, stratum: str, hull: dict[str, Any]) -> dict[str, Any]:
    cohort_type = (
        "food_only_receipt_null" if stratum == NULL_STRATUM else "food_only_receipt_conditioned"
    )
    return {
        "seed": int(seed),
        "receipt_stratum": stratum,
        "arm": ARM_BY_ID[BASELINE_ARM_ID],
        "hull": hull,
        "cohort_type": cohort_type,
        "food_receipt_conditioned": True,
        "prevalence_scale": 0.1,
        "explicit_seeds": [],
    }


def _build_matrix() -> list[dict[str, Any]]:
    cells: list[dict[str, Any]] = []
    for seed in POSITIVE_RECEIPT_SEEDS:
        for hull in HULLS:
            cells.append(_receipt_cell(seed, POSITIVE_SEED_TO_STRATUM[seed], hull))
    for seed in NULL_RECEIPT_SEEDS:
        for hull in HULLS:
            cells.append(_receipt_cell(seed, NULL_STRATUM, hull))
    return cells


MATRIX: list[dict[str, Any]] = _build_matrix()
assert len(MATRIX) == 185
POSITIVE_CELL_COUNT = len(POSITIVE_RECEIPT_SEEDS) * len(HULLS)
NULL_CELL_COUNT = len(NULL_RECEIPT_SEEDS) * len(HULLS)
assert POSITIVE_CELL_COUNT == 160
assert NULL_CELL_COUNT == 25


def cell_for_index(index: int) -> dict[str, Any]:
    if index < 0 or index >= len(MATRIX):
        raise IndexError(
            f"post-#1646 receipt diagnostic matrix index {index} out of range 0..{len(MATRIX) - 1}",
        )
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
        f"r1postdiag_{cell['cohort_type']}_{cell['receipt_stratum']}_"
        f"{cell['hull']['hull_label']}_s{int(cell['seed'])}"
    )


def canary_ordered_positive_indexes() -> list[int]:
    """Order positive indexes as 5 operational hull cells then first-hull seeds.

    The first 24 entries are indices 0..4 plus 5,10,...,95.  Those contain one
    seed across all five hulls for operational shape and twenty independent
    seeds on ``expedition_cruise_450`` for the scientific receipt.
    """
    first_seed_all_hulls = list(range(len(HULLS)))
    later_first_hull = [seed_position * len(HULLS) for seed_position in range(1, 20)]
    priority = first_seed_all_hulls + later_first_hull
    remainder = [index for index in range(POSITIVE_CELL_COUNT) if index not in set(priority)]
    return priority + remainder


def canary_ordered_null_indexes() -> list[int]:
    return list(range(POSITIVE_CELL_COUNT, POSITIVE_CELL_COUNT + NULL_CELL_COUNT))

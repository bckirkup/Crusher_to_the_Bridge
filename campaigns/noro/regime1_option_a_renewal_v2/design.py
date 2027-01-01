"""Declared Norovirus Option A + renewal-boarding v2 successor design matrix.

Fresh-seed 220-cell closure replication across all 5 canonical cruise hulls on
the promoted ``N1_hand_wash`` baseline (``gi_specificity = 1.0``,
``crusher_labs/config.yaml`` untouched,
``norwalk_gi.route_efficiency_multipliers.hvac_airborne = 0.20`` preserved).
It is not an exact-seed rerun of the gate-failed v1 production leg.

- Block A (60 cells, indices 0..59): fresh disjoint zero-epoch ``0xF00D`` food
  receipt bank (4 shellfish, 3 salad_leaf, 3 fresh_produce = 10 positive + 2
  null seeds x 5 hulls) verifying exact cross-channel route accounting parity
  and evaluating the Option A ``FOOD-1-OPTION-A`` contract alongside the frozen
  legacy ``food_only_parity`` readout.
- Block B (160 cells, indices 60..219): fresh disjoint zero-epoch hull-indexed
  ``0xB0AD`` renewal boarding count-stream bank (``common_source.mode = "off"``,
  ``boarding.enabled = True``, ``explicit_seeds = []``): 20 ``sym_founder_present``
  + 10 ``asym_only_founder`` per hull (150 active cells, indices 60..209) plus
  5 ``null_no_founder`` controls on hulls where ``P(null_no_founder) > 1e-4``
  (``expedition_cruise_450`` and ``classic_cruise_1900``, 10 null cells,
  indices 210..219).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

CAMPAIGN_ID = "noro_regime1_option_a_renewal_v2"
CAMPAIGN_CLASS = "exploratory_diagnostic"
CELL_SCHEMA = "crusher/noro-regime1-option-a-renewal-v2-cell/v1"
SCIENTIFIC_PAYLOAD_CONTRACT = "crusher/scientific-realization-nondegeneracy/v2"
PATHOGEN_ID = "norwalk_gi"
PATHOGEN_PROFILE = "norovirus"
BUNDLE_ID = "norwalk_only"
BASELINE_ARM_ID = "N1_hand_wash"
RETIRED_ARM_IDS: tuple[str, ...] = ("N3_rot0",)
EXPECTED_HVAC_AIRBORNE_MULTIPLIER = 0.2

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
SCIENTIFIC_CANARY_BLOCK = "renewal_boarding_active"
SCIENTIFIC_CANARY_ARRAY_SIZE = 24
SCIENTIFIC_CANARY_HULL_LABEL = HULLS[0]["hull_label"]
LAUNCHER_MIN_CANARY_CELLS = 20

_SEED_BANK_PATH = Path(__file__).with_name("seed_bank.json")
SEED_BANK_BUNDLE: dict[str, Any] = json.loads(_SEED_BANK_PATH.read_text(encoding="utf-8"))
SEED_BANK_BUNDLE_SHA256 = str(SEED_BANK_BUNDLE["bundle_sha256"])
SEED_BANK: dict[str, Any] = dict(SEED_BANK_BUNDLE["food_receipt_bank"])
SEED_BANK_SHA256 = str(SEED_BANK["manifest_sha256"])
RENEWAL_BOARDING_BANKS: dict[str, dict[str, Any]] = dict(
    SEED_BANK_BUNDLE["renewal_boarding_banks"],
)

FOOD_POSITIVE_STRATA: tuple[str, ...] = ("shellfish", "salad_leaf", "fresh_produce")
FOOD_NULL_STRATUM = "null"
BOARDING_ACTIVE_STRATA: tuple[str, ...] = ("sym_founder_present", "asym_only_founder")
BOARDING_NULL_STRATUM = "null_no_founder"


def _bank_window(bank: dict[str, Any], stratum: str) -> dict[str, Any] | None:
    matches = [window for window in bank["windows"] if window["stratum"] == stratum]
    if not matches:
        return None
    if len(matches) != 1:
        raise ValueError(f"seed bank must contain at most one {stratum!r} window")
    return matches[0]


def _required_window(bank: dict[str, Any], stratum: str) -> dict[str, Any]:
    window = _bank_window(bank, stratum)
    if window is None:
        raise ValueError(f"seed bank missing required {stratum!r} window")
    return window


RECEIPT_POSITIVE_SEEDS_BY_STRATUM: dict[str, tuple[int, ...]] = {
    stratum: tuple(int(seed) for seed in _required_window(SEED_BANK, stratum)["selected_seeds"])
    for stratum in FOOD_POSITIVE_STRATA
}
NULL_RECEIPT_SEEDS: tuple[int, ...] = tuple(
    int(seed) for seed in _required_window(SEED_BANK, FOOD_NULL_STRATUM)["selected_seeds"]
)


def _interleaved_food_positive_seeds() -> tuple[int, ...]:
    max_count = max(
        len(RECEIPT_POSITIVE_SEEDS_BY_STRATUM[stratum])
        for stratum in FOOD_POSITIVE_STRATA
    )
    return tuple(
        RECEIPT_POSITIVE_SEEDS_BY_STRATUM[stratum][pos]
        for pos in range(max_count)
        for stratum in FOOD_POSITIVE_STRATA
        if pos < len(RECEIPT_POSITIVE_SEEDS_BY_STRATUM[stratum])
    )


POSITIVE_RECEIPT_SEEDS: tuple[int, ...] = _interleaved_food_positive_seeds()
POSITIVE_SEED_TO_STRATUM: dict[int, str] = {
    seed: stratum
    for stratum, seeds in RECEIPT_POSITIVE_SEEDS_BY_STRATUM.items()
    for seed in seeds
}
NULL_SEED_SET: frozenset[int] = frozenset(NULL_RECEIPT_SEEDS)

FOOD_RECEIPT_EXPECTED_ITEM_LINES: dict[int, tuple[str, ...]] = {
    int(selected["seed"]): tuple(str(line) for line in selected["detail"]["positive_item_lines"])
    for stratum in FOOD_POSITIVE_STRATA
    for selected in _required_window(SEED_BANK, stratum)["selected"]
}

BOARDING_EXPECTED_DETAIL: dict[tuple[str, int], dict[str, Any]] = {
    (hull_label, int(selected["seed"])): dict(selected["detail"])
    for hull_label, bank in RENEWAL_BOARDING_BANKS.items()
    for window in bank["windows"]
    for selected in window["selected"]
}

HOLDOUT_PROTECTIONS: dict[str, Any] = {
    "day5_cabinmate_or_scored": False,
    "c5_confirmatory_read_prohibited": True,
    "greg_mortimer_sealed": True,
    "production_config_untouched": True,
}

WAVE1C_CSV_COLUMNS: list[str] = [
    "run_id", "arm_id", "arm_group", "cohort_type", "food_receipt_conditioned",
    "boarding_enabled", "stratum", "hull_label", "platform_id", "seed",
    "num_epochs", "sanitary_exit_hand_wash", "gi_specificity",
    "cumulative_gi_noise_misclassifications", "flush_aerosol_fraction",
    "prevalence_scale", "vsp_posted", "n_pax", "n_crew", "ever_infected",
    "ever_ill", "reported_total", "reported_pax", "reported_crew",
    "pax_reported_ar", "crew_reported_ar", "a3_runtime", "a5_posted",
    "a3_1_pre_censoring_age_reportable", "a3_1_uncensored_all_symptomatic",
    "a3_2_onboard_right_censored", "a3_2_onboard_age_reportable",
    "age_eligible_count", "age_ineligible_reported_count",
    "caregiver_expedited_reports", "food3_lots_minted",
    "food3_servings_served", "food3_primary_food_onsets",
    "food3_day0_2_food_onsets", "food3_day0_2_food_share",
    "food3_secondary_nonfood_onsets", "food3_secondary_per_primary_ratio",
    "day3_6_fomite_flush_events", "food_handler_infections",
    "route_parity_ok", "route_parity_dropped_events",
    "route_count_food", "route_count_fomite", "route_count_flush_aerosol",
    "route_count_hvac_airborne", "route_count_direct_contact",
    "route_count_caregiver", "route_count_aerosol", "route_count_droplet",
    "route_count_emesis_aerosol", "route_count_environmental_source",
    "route_count_other", "day5_cabinmate_or_scored", "vsp_731_violations",
    "recon_ok", "wall_clock_s",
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


def _food_cell(seed: int, stratum: str, hull: dict[str, Any]) -> dict[str, Any]:
    cohort_type = (
        "food_only_receipt_null"
        if stratum == FOOD_NULL_STRATUM
        else "food_only_receipt_conditioned"
    )
    return {
        "seed": int(seed),
        "stratum": stratum,
        "receipt_stratum": stratum,
        "arm": ARM_BY_ID[BASELINE_ARM_ID],
        "hull": hull,
        "cohort_type": cohort_type,
        "food_receipt_conditioned": True,
        "boarding_enabled": False,
        "common_source_mode": "on",
        "prevalence_scale": 0.1,
        "explicit_seeds": [],
    }


def _boarding_cell(seed: int, stratum: str, hull: dict[str, Any]) -> dict[str, Any]:
    cohort_type = (
        "renewal_boarding_null"
        if stratum == BOARDING_NULL_STRATUM
        else "renewal_boarding_primary"
    )
    return {
        "seed": int(seed),
        "stratum": stratum,
        "boarding_stratum": stratum,
        "arm": ARM_BY_ID[BASELINE_ARM_ID],
        "hull": hull,
        "cohort_type": cohort_type,
        "food_receipt_conditioned": False,
        "boarding_enabled": True,
        "common_source_mode": "off",
        "prevalence_scale": 0.0,
        "explicit_seeds": [],
    }


def _build_matrix() -> list[dict[str, Any]]:
    cells: list[dict[str, Any]] = []
    for seed in POSITIVE_RECEIPT_SEEDS:
        for hull in HULLS:
            cells.append(_food_cell(seed, POSITIVE_SEED_TO_STRATUM[seed], hull))
    for seed in NULL_RECEIPT_SEEDS:
        for hull in HULLS:
            cells.append(_food_cell(seed, FOOD_NULL_STRATUM, hull))
    for hull in HULLS:
        bank = RENEWAL_BOARDING_BANKS[hull["hull_label"]]
        for stratum in BOARDING_ACTIVE_STRATA:
            for seed in _required_window(bank, stratum)["selected_seeds"]:
                cells.append(_boarding_cell(int(seed), stratum, hull))
    for hull in HULLS:
        bank = RENEWAL_BOARDING_BANKS[hull["hull_label"]]
        null_window = _bank_window(bank, BOARDING_NULL_STRATUM)
        if null_window is not None:
            for seed in null_window["selected_seeds"]:
                cells.append(_boarding_cell(int(seed), BOARDING_NULL_STRATUM, hull))
    return cells


MATRIX: list[dict[str, Any]] = _build_matrix()
FOOD_POSITIVE_CELL_COUNT = len(POSITIVE_RECEIPT_SEEDS) * len(HULLS)
FOOD_NULL_CELL_COUNT = len(NULL_RECEIPT_SEEDS) * len(HULLS)
FOOD_TOTAL_CELL_COUNT = FOOD_POSITIVE_CELL_COUNT + FOOD_NULL_CELL_COUNT
BOARDING_ACTIVE_CELL_COUNT = sum(
    1 for cell in MATRIX if cell["cohort_type"] == "renewal_boarding_primary"
)
BOARDING_NULL_CELL_COUNT = sum(
    1 for cell in MATRIX if cell["cohort_type"] == "renewal_boarding_null"
)
assert len(MATRIX) == 220
assert FOOD_POSITIVE_CELL_COUNT == 50
assert FOOD_NULL_CELL_COUNT == 10
assert BOARDING_ACTIVE_CELL_COUNT == 150
assert BOARDING_NULL_CELL_COUNT == 10


def cell_for_index(index: int) -> dict[str, Any]:
    if index < 0 or index >= len(MATRIX):
        raise IndexError(
            f"Option A renewal matrix index {index} out of range 0..{len(MATRIX) - 1}",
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
        f"r1optv2_{cell['cohort_type']}_{cell['stratum']}_"
        f"{cell['hull']['hull_label']}_s{int(cell['seed'])}"
    )


def canary_ordered_food_positive_indexes() -> list[int]:
    return list(range(FOOD_POSITIVE_CELL_COUNT))


def canary_ordered_food_null_indexes() -> list[int]:
    return list(range(FOOD_POSITIVE_CELL_COUNT, FOOD_TOTAL_CELL_COUNT))


def canary_ordered_renewal_active_indexes() -> list[int]:
    """Order renewal-active indexes so first 24 cover 5 hulls + 20 first-hull sym seeds."""
    start = FOOD_TOTAL_CELL_COUNT
    per_hull = 30
    first_each_hull = [start + hull_idx * per_hull for hull_idx in range(len(HULLS))]
    later_first_hull = [start + offset for offset in range(1, 20)]
    priority = first_each_hull + later_first_hull
    priority_set = set(priority)
    remainder = [
        idx
        for idx in range(start, start + BOARDING_ACTIVE_CELL_COUNT)
        if idx not in priority_set
    ]
    return priority + remainder


def canary_ordered_renewal_null_indexes() -> list[int]:
    start = FOOD_TOTAL_CELL_COUNT + BOARDING_ACTIVE_CELL_COUNT
    return list(range(start, start + BOARDING_NULL_CELL_COUNT))

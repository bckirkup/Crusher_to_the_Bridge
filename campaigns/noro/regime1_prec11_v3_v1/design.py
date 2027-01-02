"""Declared Norovirus Pre-C11 nondegeneracy/v3 two-stage campaign design matrix.

Built on the locked Wave 0 5-hull fleet (PR #1674, via ``declared_complement``)
and the merged Wave 1 Track A physics/contract stack (PRs #1676 & #1678):
- Promoted ``N1_hand_wash`` baseline with PR #1629 variable cabin occupancy
  (``dp_mean_matched_rank_stratified_v1``) wired onto ``ship_graph.agent_classes``
  without modifying ``data/platforms/`` or ``crusher_labs/config.yaml``.
- Grade-B ``hvac_airborne = 0.20`` and ``emesis_aerosol = 0.20`` preserved
  untouched; ``emesis_aerosol`` carried forward as telemetry-only per PR #1678
  (``ADV-149``, 0.0315% post-fix across 3,171 routed infections).
- Predeclared ``scientific_payload_contract =
  "crusher/scientific-realization-nondegeneracy/v3"`` (``ADV-145``).
- Explicit two-stage AWS architecture with invariant Stage 2a index prefixes:
  - Stage 2a Scientific Canary (74 cells across all 5 hulls, all food strata,
    and pathogen-free nulls; 20 active seeds on ``expedition_cruise_450``
    satisfying the launcher ``>= 20`` floor at one parameter cell).
  - Stage 2b Powered 5-Hull Production (configurable per-hull ``N`` drawn from
    the pre-banked zero-epoch seed pool of 80 sym + 40 asym per hull, default
    268 total cells = 50 food positive + 10 food null + 10 boarding null +
    198 boarding active).
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from picard_framework.analysis.cabin_occupancy_wiring import (
    EMPIRICAL_DP_PAX_LOCKED_CREW_PROFILE,
)
from simulation_utils.platform_complement import declared_complement

CAMPAIGN_ID = "noro_regime1_prec11_v3_v1"
CAMPAIGN_CLASS = "exploratory_diagnostic"
CELL_SCHEMA = "crusher/noro-regime1-prec11-v3-v1-cell/v1"
SCIENTIFIC_PAYLOAD_CONTRACT = "crusher/scientific-realization-nondegeneracy/v3"
PATHOGEN_ID = "norwalk_gi"
PATHOGEN_PROFILE = "norovirus"
BUNDLE_ID = "norwalk_only"
BASELINE_ARM_ID = "N1_hand_wash"
RETIRED_ARM_IDS: tuple[str, ...] = ("N3_rot0",)
EXPECTED_HVAC_AIRBORNE_MULTIPLIER = 0.2
EXPECTED_EMESIS_AEROSOL_MULTIPLIER = 0.2
CABIN_OCCUPANCY_PROFILE = EMPIRICAL_DP_PAX_LOCKED_CREW_PROFILE
EMESIS_AEROSOL_CONTRACT = "telemetry_only_per_adv149"

ARMS: tuple[dict[str, Any], ...] = (
    {
        "arm_id": "N1_hand_wash",
        "group": "N1",
        "label": (
            "Promoted Wave 1 baseline (N1_hand_wash, dwell_weighted, rot=0.3, "
            "k=3, gi_spec=1.0, PR #1629 pax variable + ADV-165 locked hull crew berthing)"
        ),
        "sanitary_visit_mode": "dwell_weighted",
        "dining_rotation_probability": 0.3,
        "emesis_detectable_min_episodes": 3,
        "flush_aerosol_fraction": 0.0,
        "flush_aerosol_exhaust_overboard": True,
        "flush_cabin_wet_unit_exhaust": False,
        "sanitary_exit_hand_wash": True,
        "gi_specificity": 1.0,
        "cabin_occupancy_profile": CABIN_OCCUPANCY_PROFILE,
    },
)
ARM_BY_ID: dict[str, dict[str, Any]] = {arm["arm_id"]: arm for arm in ARMS}


def _hull_entry(hull_label: str, provenance_badge: str, epochs: int) -> dict[str, Any]:
    passengers, crew = declared_complement(hull_label)
    return {
        "hull_label": hull_label,
        "platform_id": hull_label,
        "provenance_badge": provenance_badge,
        "passengers": passengers,
        "crew": crew,
        "epochs": epochs,
    }


HULLS: tuple[dict[str, Any], ...] = (
    _hull_entry(
        "expedition_cruise_450",
        "Fleet Expedition Reference (Small-Crew Bootstrap A5)",
        168,
    ),
    _hull_entry(
        "classic_cruise_1900",
        "Fleet Classic Reference",
        168,
    ),
    _hull_entry(
        "spirit_cruise_3000",
        "Fleet Spirit Reference",
        168,
    ),
    _hull_entry(
        "explorer_seas_06",
        "[In-Sample Diagnostic]",
        176,
    ),
    _hull_entry(
        "mega_cruise_5000",
        "Fleet Mega Reference",
        168,
    ),
)
HULL_BY_LABEL: dict[str, dict[str, Any]] = {h["hull_label"]: h for h in HULLS}

OPERATIONAL_CANARY_ARRAY_SIZE = 5
SCIENTIFIC_CANARY_BLOCK = "renewal_boarding_active"
SCIENTIFIC_CANARY_ARRAY_SIZE = 32
SCIENTIFIC_CANARY_HULL_LABEL = HULLS[0]["hull_label"]
LAUNCHER_MIN_CANARY_CELLS = 20

STAGE2A_FOOD_POSITIVE_SEEDS = 6  # 2 shellfish + 2 salad_leaf + 2 fresh_produce -> 30 cells
STAGE2A_FOOD_NULL_SEEDS = 2  # 2 null seeds x 5 hulls -> 10 cells
STAGE2A_BOARDING_NULL_PER_OBSERVABLE_HULL = 1  # 1 expedition + 1 classic -> 2 cells
STAGE2A_BOARDING_ALLOCATION: dict[str, dict[str, int]] = {
    "expedition_cruise_450": {"sym_founder_present": 12, "asym_only_founder": 8},
    "classic_cruise_1900": {"sym_founder_present": 2, "asym_only_founder": 1},
    "spirit_cruise_3000": {"sym_founder_present": 2, "asym_only_founder": 1},
    "explorer_seas_06": {"sym_founder_present": 2, "asym_only_founder": 1},
    "mega_cruise_5000": {"sym_founder_present": 2, "asym_only_founder": 1},
}
STAGE2A_BLOCK_SIZES: dict[str, int] = {
    "food_receipt_positive": STAGE2A_FOOD_POSITIVE_SEEDS * len(HULLS),
    "food_receipt_null": STAGE2A_FOOD_NULL_SEEDS * len(HULLS),
    "renewal_boarding_active": sum(
        sum(counts.values()) for counts in STAGE2A_BOARDING_ALLOCATION.values()
    ),
    "renewal_boarding_null": STAGE2A_BOARDING_NULL_PER_OBSERVABLE_HULL * 2,
}
STAGE2A_TOTAL_CELLS = sum(STAGE2A_BLOCK_SIZES.values())

DEFAULT_STAGE2B_BOARDING_ALLOCATION: dict[str, dict[str, int]] = {
    "expedition_cruise_450": {"sym_founder_present": 40, "asym_only_founder": 20},
    "classic_cruise_1900": {"sym_founder_present": 28, "asym_only_founder": 14},
    "spirit_cruise_3000": {"sym_founder_present": 24, "asym_only_founder": 12},
    "explorer_seas_06": {"sym_founder_present": 20, "asym_only_founder": 10},
    "mega_cruise_5000": {"sym_founder_present": 20, "asym_only_founder": 10},
}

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


BANKED_BOARDING_CAPACITY_BY_HULL: dict[str, dict[str, int]] = {
    hull["hull_label"]: {
        stratum: len(_required_window(RENEWAL_BOARDING_BANKS[hull["hull_label"]], stratum)["selected_seeds"])
        for stratum in BOARDING_ACTIVE_STRATA
    }
    for hull in HULLS
}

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

ADV127_TELEMETRY_COLUMNS: tuple[str, ...] = (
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
)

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
    *ADV127_TELEMETRY_COLUMNS,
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
        "cabin_occupancy_profile": CABIN_OCCUPANCY_PROFILE,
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
        "cabin_occupancy_profile": CABIN_OCCUPANCY_PROFILE,
    }


def coerce_boarding_allocation_document(raw: Any) -> dict[str, dict[str, int]]:
    """Validate a raw Stage 2b allocation document or bare allocation mapping."""
    if not isinstance(raw, Mapping):
        raise ValueError("boarding allocation JSON must be an object")
    allocation = raw.get("boarding_allocation", raw)
    if not isinstance(allocation, Mapping):
        raise ValueError("boarding allocation must be an object")
    return validate_boarding_allocation(allocation)


def load_boarding_allocation_json(path: str | Path) -> dict[str, dict[str, int]]:
    """Load and validate an allocation document or enclosing Stage 2a receipt."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(raw, Mapping) and "boarding_allocation" not in raw:
        gate = raw.get("stage2a_decision_gate")
        sizing = gate.get("stage2b_replicate_sizing") if isinstance(gate, Mapping) else None
        if isinstance(sizing, Mapping) and "recommended_stage2b_boarding_allocation" in sizing:
            raw = sizing["recommended_stage2b_boarding_allocation"]
    return coerce_boarding_allocation_document(raw)


def validate_boarding_allocation(
    allocation: Mapping[str, Mapping[str, int]],
) -> dict[str, dict[str, int]]:
    """Validate configurable per-hull Stage 2b boarding counts against Stage 2a and bank caps."""
    expected_hulls = {hull["hull_label"] for hull in HULLS}
    unknown_hulls = sorted(set(allocation) - expected_hulls)
    if unknown_hulls:
        raise ValueError(f"boarding allocation has unknown hulls {unknown_hulls!r}")
    normalized: dict[str, dict[str, int]] = {}
    for hull in HULLS:
        hull_label = hull["hull_label"]
        if hull_label not in allocation:
            raise ValueError(f"boarding allocation missing hull {hull_label!r}")
        raw_counts = allocation[hull_label]
        if not isinstance(raw_counts, Mapping):
            raise ValueError(f"boarding allocation for {hull_label!r} must be an object")
        unknown_strata = sorted(set(raw_counts) - set(BOARDING_ACTIVE_STRATA))
        if unknown_strata:
            raise ValueError(f"boarding allocation for {hull_label!r} has unknown strata {unknown_strata!r}")
        hull_norm: dict[str, int] = {}
        for stratum in BOARDING_ACTIVE_STRATA:
            if stratum not in raw_counts:
                raise ValueError(f"boarding allocation for {hull_label!r} missing {stratum!r}")
            raw_count = raw_counts[stratum]
            if isinstance(raw_count, bool) or not isinstance(raw_count, int):
                raise ValueError(f"boarding allocation for {hull_label!r}.{stratum} must be an integer")
            count = raw_count
            floor = STAGE2A_BOARDING_ALLOCATION[hull_label][stratum]
            cap = BANKED_BOARDING_CAPACITY_BY_HULL[hull_label][stratum]
            if count < floor or count > cap:
                raise ValueError(
                    f"{hull_label}.{stratum}={count} outside [{floor}, {cap}]",
                )
            hull_norm[stratum] = count
        normalized[hull_label] = hull_norm
    return normalized


def _interleaved_boarding_null_cells() -> list[dict[str, Any]]:
    observable: list[tuple[dict[str, Any], list[int]]] = []
    for hull in HULLS:
        null_window = _bank_window(RENEWAL_BOARDING_BANKS[hull["hull_label"]], BOARDING_NULL_STRATUM)
        if null_window is not None:
            observable.append((hull, [int(s) for s in null_window["selected_seeds"]]))
    max_len = max((len(seeds) for _, seeds in observable), default=0)
    cells: list[dict[str, Any]] = []
    for pos in range(max_len):
        for hull, seeds in observable:
            if pos < len(seeds):
                cells.append(_boarding_cell(seeds[pos], BOARDING_NULL_STRATUM, hull))
    return cells


def _ordered_boarding_active_cells(
    allocation: Mapping[str, Mapping[str, int]],
) -> list[dict[str, Any]]:
    """Order renewal-boarding active cells with an invariant Stage 2a prefix.

    - Positions 0..4: first ``sym_founder_present`` seed on each of the 5 hulls
      (5-cell operational smoke covering all 5 hulls).
    - Positions 5..31: remaining Stage 2a canary cells (bringing
      ``expedition_cruise_450`` to 12 sym + 8 asym = 20 active seeds and each
      other hull to 2 sym + 1 asym = 3 active seeds).
    - Positions 32..: Stage 2b production expansion cells appended strictly
      after the Stage 2a prefix so scaling per-hull ``N`` never shifts any
      Stage 2a matrix index.
    """
    norm = validate_boarding_allocation(allocation)
    cells: list[dict[str, Any]] = []
    used: dict[tuple[str, str], int] = {}

    for hull in HULLS:
        label = hull["hull_label"]
        sym_seeds = _required_window(RENEWAL_BOARDING_BANKS[label], "sym_founder_present")["selected_seeds"]
        cells.append(_boarding_cell(int(sym_seeds[0]), "sym_founder_present", hull))
        used[(label, "sym_founder_present")] = 1
        used[(label, "asym_only_founder")] = 0

    for hull in HULLS:
        label = hull["hull_label"]
        bank = RENEWAL_BOARDING_BANKS[label]
        for stratum in BOARDING_ACTIVE_STRATA:
            target = STAGE2A_BOARDING_ALLOCATION[label][stratum]
            start = used[(label, stratum)]
            seeds = _required_window(bank, stratum)["selected_seeds"]
            for seed in seeds[start:target]:
                cells.append(_boarding_cell(int(seed), stratum, hull))
            used[(label, stratum)] = target

    for hull in HULLS:
        label = hull["hull_label"]
        bank = RENEWAL_BOARDING_BANKS[label]
        for stratum in BOARDING_ACTIVE_STRATA:
            target = norm[label][stratum]
            start = used[(label, stratum)]
            seeds = _required_window(bank, stratum)["selected_seeds"]
            for seed in seeds[start:target]:
                cells.append(_boarding_cell(int(seed), stratum, hull))
            used[(label, stratum)] = target

    return cells


def build_matrix(
    boarding_allocation: Mapping[str, Mapping[str, int]] | None = None,
) -> list[dict[str, Any]]:
    """Build the full Pre-C11 v3 matrix for default or Stage-2a-sized per-hull counts."""
    alloc = DEFAULT_STAGE2B_BOARDING_ALLOCATION if boarding_allocation is None else boarding_allocation
    cells: list[dict[str, Any]] = []
    for seed in POSITIVE_RECEIPT_SEEDS:
        for hull in HULLS:
            cells.append(_food_cell(seed, POSITIVE_SEED_TO_STRATUM[seed], hull))
    for seed in NULL_RECEIPT_SEEDS:
        for hull in HULLS:
            cells.append(_food_cell(seed, FOOD_NULL_STRATUM, hull))
    cells.extend(_interleaved_boarding_null_cells())
    cells.extend(_ordered_boarding_active_cells(alloc))
    return cells


MATRIX: list[dict[str, Any]] = build_matrix()
FOOD_POSITIVE_CELL_COUNT = len(POSITIVE_RECEIPT_SEEDS) * len(HULLS)
FOOD_NULL_CELL_COUNT = len(NULL_RECEIPT_SEEDS) * len(HULLS)
FOOD_TOTAL_CELL_COUNT = FOOD_POSITIVE_CELL_COUNT + FOOD_NULL_CELL_COUNT
BOARDING_NULL_CELL_COUNT = sum(
    1 for cell in MATRIX if cell["cohort_type"] == "renewal_boarding_null"
)
BOARDING_ACTIVE_CELL_COUNT = sum(
    1 for cell in MATRIX if cell["cohort_type"] == "renewal_boarding_primary"
)

if len(MATRIX) != 268:
    raise RuntimeError(f"unexpected default Pre-C11 v3 matrix size: {len(MATRIX)}")
if FOOD_POSITIVE_CELL_COUNT != 50 or FOOD_NULL_CELL_COUNT != 10:
    raise RuntimeError("unexpected Block A food cell counts")
if BOARDING_NULL_CELL_COUNT != 10 or BOARDING_ACTIVE_CELL_COUNT != 198:
    raise RuntimeError("unexpected Block B boarding cell counts")
if STAGE2A_TOTAL_CELLS != 74:
    raise RuntimeError(f"unexpected Stage 2a canary cell count: {STAGE2A_TOTAL_CELLS}")


def cell_for_index(index: int, matrix: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    active_matrix = MATRIX if matrix is None else matrix
    if index < 0 or index >= len(active_matrix):
        raise IndexError(
            f"Pre-C11 v3 matrix index {index} out of range 0..{len(active_matrix) - 1}",
        )
    return active_matrix[index]


def matrix_coordinate(cell: dict[str, Any]) -> tuple[str, str, str, int]:
    return (
        str(cell["cohort_type"]),
        str(cell["arm"]["arm_id"]),
        str(cell["hull"]["hull_label"]),
        int(cell["seed"]),
    )


def run_id_for_cell(cell: dict[str, Any]) -> str:
    return (
        f"r1prec11v3_{cell['cohort_type']}_{cell['stratum']}_"
        f"{cell['hull']['hull_label']}_s{int(cell['seed'])}"
    )


def block_seed_indexes(
    boarding_allocation: Mapping[str, Mapping[str, int]] | None = None,
) -> dict[str, list[int]]:
    """Return ordered matrix index lists per campaign block for default or custom Stage 2b sizing."""
    active_matrix = MATRIX if boarding_allocation is None else build_matrix(boarding_allocation)
    food_pos_end = FOOD_POSITIVE_CELL_COUNT
    food_null_end = FOOD_TOTAL_CELL_COUNT
    boarding_null_end = food_null_end + BOARDING_NULL_CELL_COUNT
    return {
        "food_receipt_positive": list(range(0, food_pos_end)),
        "food_receipt_null": list(range(food_pos_end, food_null_end)),
        "renewal_boarding_null": list(range(food_null_end, boarding_null_end)),
        "renewal_boarding_active": list(range(boarding_null_end, len(active_matrix))),
    }


def stage2a_canary_indexes() -> tuple[int, ...]:
    """Return the exact 74 invariant Stage 2a Scientific Canary matrix indexes."""
    blocks = block_seed_indexes()
    indexes: list[int] = []
    for block_name, size in STAGE2A_BLOCK_SIZES.items():
        indexes.extend(blocks[block_name][:size])
    return tuple(sorted(indexes))

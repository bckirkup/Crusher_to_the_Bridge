"""Pre-registered 24-cell paired AWS mechanistic ablation campaign design.

Follows PR #1686 (NORO-REGIME1-PREC11-V3-STAGE2A-FORENSIC-01):
- Food leg (12 cells, indices 0..11): 4 contrasting Stage 2a posted
  receipt-positive (stratum, hull, seed) anchors across salad_leaf and
  fresh_produce on explorer_seas_06 and mega_cruise_5000 x 3 paired
  treatments (baseline_full_cascade, ablation_primary_only,
  ablation_unity_disinfection_zero_refuge).
- Renewal leg (12 cells, indices 12..23): 6 pre-banked sym_founder_present
  (hull, seed) anchors (3 explorer_seas_06, 3 mega_cruise_5000) drawn from
  Stage 2a's locked seed_bank.json x 2 paired founder treatments
  (renewal_crew_inclusive vs renewal_pax_only).

Non-operating structural ablation flags default strictly to False and are
explicitly flagged as non-operating mechanism-only controls that fail closed
against FOOD-1-OPTION-A and Stage 2b operating gates.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from picard_framework.analysis.cabin_occupancy_wiring import (
    EMPIRICAL_DP_PAX_LOCKED_CREW_PROFILE,
)
from simulation_utils.platform_complement import declared_complement

CAMPAIGN_ID = "noro_regime1_prec11_v3_ablation_v1"
CAMPAIGN_CLASS = "exploratory_diagnostic"
CELL_SCHEMA = "crusher/noro-regime1-prec11-v3-ablation-v1-cell/v1"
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

NON_OPERATING_ABLATION_FLAGS: tuple[str, ...] = (
    "non_operating_disable_secondary_transmission",
    "non_operating_unity_disinfection_zero_refuge",
    "non_operating_zero_crew_renewal_founders",
)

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

_BASE_N1_ARM: dict[str, Any] = {
    "sanitary_visit_mode": "dwell_weighted",
    "dining_rotation_probability": 0.3,
    "emesis_detectable_min_episodes": 3,
    "flush_aerosol_fraction": 0.0,
    "flush_aerosol_exhaust_overboard": True,
    "flush_cabin_wet_unit_exhaust": False,
    "sanitary_exit_hand_wash": True,
    "gi_specificity": 1.0,
    "cabin_occupancy_profile": CABIN_OCCUPANCY_PROFILE,
}

ARMS: tuple[dict[str, Any], ...] = (
    {
        **_BASE_N1_ARM,
        "arm_id": "N1_hand_wash",
        "group": "N1",
        "label": "Operating Wave 1 baseline (N1_hand_wash, observational telemetry only)",
        "non_operating_disable_secondary_transmission": False,
        "non_operating_unity_disinfection_zero_refuge": False,
        "non_operating_zero_crew_renewal_founders": False,
        "operating_gate_eligible": True,
    },
    {
        **_BASE_N1_ARM,
        "arm_id": "N1_ablation_primary_only",
        "group": "N1_ablation_food",
        "label": "Non-operating diagnostic ablation: primary food exposure only (secondary transmission disabled)",
        "non_operating_disable_secondary_transmission": True,
        "non_operating_unity_disinfection_zero_refuge": False,
        "non_operating_zero_crew_renewal_founders": False,
        "operating_gate_eligible": False,
    },
    {
        **_BASE_N1_ARM,
        "arm_id": "N1_ablation_unity_disinfection_zero_refuge",
        "group": "N1_ablation_food",
        "label": "Non-operating diagnostic ablation: unity disinfection coverage / zero ADV-148 refuge",
        "non_operating_disable_secondary_transmission": False,
        "non_operating_unity_disinfection_zero_refuge": True,
        "non_operating_zero_crew_renewal_founders": False,
        "operating_gate_eligible": False,
    },
    {
        **_BASE_N1_ARM,
        "arm_id": "N1_ablation_pax_only_founders",
        "group": "N1_ablation_renewal",
        "label": "Non-operating diagnostic ablation: passenger-only renewal founders (zero crew founders)",
        "non_operating_disable_secondary_transmission": False,
        "non_operating_unity_disinfection_zero_refuge": False,
        "non_operating_zero_crew_renewal_founders": True,
        "operating_gate_eligible": False,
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
    _hull_entry("explorer_seas_06", "[In-Sample Diagnostic]", 176),
    _hull_entry("mega_cruise_5000", "Fleet Mega Reference", 168),
)
HULL_BY_LABEL: dict[str, dict[str, Any]] = {h["hull_label"]: h for h in HULLS}

STAGE2A_SEED_BANK_RELPATH = "campaigns/noro/regime1_prec11_v3_v1/seed_bank.json"
_STAGE2A_SEED_BANK_PATH = Path(__file__).resolve().parents[1] / "regime1_prec11_v3_v1" / "seed_bank.json"
SEED_BANK_BUNDLE: dict[str, Any] = json.loads(_STAGE2A_SEED_BANK_PATH.read_text(encoding="utf-8"))
SEED_BANK_BUNDLE_SHA256 = str(SEED_BANK_BUNDLE["bundle_sha256"])
SEED_BANK: dict[str, Any] = dict(SEED_BANK_BUNDLE["food_receipt_bank"])
SEED_BANK_SHA256 = str(SEED_BANK["manifest_sha256"])
RENEWAL_BOARDING_BANKS: dict[str, dict[str, Any]] = dict(
    SEED_BANK_BUNDLE["renewal_boarding_banks"],
)

FOOD_ANCHORS: tuple[dict[str, Any], ...] = (
    {
        "pair_id": "food_pair_01_salad_explorer_s640446",
        "stratum": "salad_leaf",
        "hull_label": "explorer_seas_06",
        "seed": 640446,
        "stage2a_reference_run_id": (
            "r1prec11v3_food_only_receipt_conditioned_salad_leaf_explorer_seas_06_s640446"
        ),
    },
    {
        "pair_id": "food_pair_02_salad_mega_s643523",
        "stratum": "salad_leaf",
        "hull_label": "mega_cruise_5000",
        "seed": 643523,
        "stage2a_reference_run_id": (
            "r1prec11v3_food_only_receipt_conditioned_salad_leaf_mega_cruise_5000_s643523"
        ),
    },
    {
        "pair_id": "food_pair_03_produce_explorer_s683108",
        "stratum": "fresh_produce",
        "hull_label": "explorer_seas_06",
        "seed": 683108,
        "stage2a_reference_run_id": (
            "r1prec11v3_food_only_receipt_conditioned_fresh_produce_explorer_seas_06_s683108"
        ),
    },
    {
        "pair_id": "food_pair_04_produce_mega_s685655",
        "stratum": "fresh_produce",
        "hull_label": "mega_cruise_5000",
        "seed": 685655,
        "stage2a_reference_run_id": (
            "r1prec11v3_food_only_receipt_conditioned_fresh_produce_mega_cruise_5000_s685655"
        ),
    },
)

FOOD_TREATMENTS: tuple[tuple[str, str], ...] = (
    ("baseline_full_cascade", "N1_hand_wash"),
    ("ablation_primary_only", "N1_ablation_primary_only"),
    ("ablation_unity_disinfection_zero_refuge", "N1_ablation_unity_disinfection_zero_refuge"),
)

RENEWAL_ANCHORS: tuple[dict[str, Any], ...] = (
    {
        "pair_id": "renewal_pair_01_explorer_s890004",
        "stratum": "sym_founder_present",
        "hull_label": "explorer_seas_06",
        "seed": 890004,
    },
    {
        "pair_id": "renewal_pair_02_explorer_s890017",
        "stratum": "sym_founder_present",
        "hull_label": "explorer_seas_06",
        "seed": 890017,
    },
    {
        "pair_id": "renewal_pair_03_explorer_s890021",
        "stratum": "sym_founder_present",
        "hull_label": "explorer_seas_06",
        "seed": 890021,
    },
    {
        "pair_id": "renewal_pair_04_mega_s900001",
        "stratum": "sym_founder_present",
        "hull_label": "mega_cruise_5000",
        "seed": 900001,
    },
    {
        "pair_id": "renewal_pair_05_mega_s900005",
        "stratum": "sym_founder_present",
        "hull_label": "mega_cruise_5000",
        "seed": 900005,
    },
    {
        "pair_id": "renewal_pair_06_mega_s900008",
        "stratum": "sym_founder_present",
        "hull_label": "mega_cruise_5000",
        "seed": 900008,
    },
)

RENEWAL_TREATMENTS: tuple[tuple[str, str], ...] = (
    ("renewal_crew_inclusive", "N1_hand_wash"),
    ("renewal_pax_only", "N1_ablation_pax_only_founders"),
)


def _index_food_bank_details() -> dict[int, dict[str, Any]]:
    details: dict[int, dict[str, Any]] = {}
    for window in SEED_BANK["windows"]:
        for item in window.get("selected", []):
            details[int(item["seed"])] = dict(item)
    return details


def _index_boarding_bank_details() -> dict[tuple[str, int], dict[str, Any]]:
    details: dict[tuple[str, int], dict[str, Any]] = {}
    for hull_label, bank in RENEWAL_BOARDING_BANKS.items():
        for window in bank["windows"]:
            for item in window.get("selected", []):
                details[(str(hull_label), int(item["seed"]))] = dict(item["detail"])
    return details


FOOD_EXPECTED_SELECTED: dict[int, dict[str, Any]] = _index_food_bank_details()
BOARDING_EXPECTED_DETAIL: dict[tuple[str, int], dict[str, Any]] = _index_boarding_bank_details()


def _cell_ablation_flags(arm: dict[str, Any]) -> dict[str, bool]:
    return {flag: bool(arm[flag]) for flag in NON_OPERATING_ABLATION_FLAGS}


def _build_food_cells(start_index: int) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    idx = start_index
    for anchor in FOOD_ANCHORS:
        seed = int(anchor["seed"])
        if seed not in FOOD_EXPECTED_SELECTED:
            raise ValueError(f"food anchor seed {seed} absent from Stage 2a seed bank")
        expected_item = FOOD_EXPECTED_SELECTED[seed]
        if str(expected_item["stratum"]) != str(anchor["stratum"]):
            raise ValueError(f"food anchor seed {seed} stratum mismatch")
        hull = HULL_BY_LABEL[str(anchor["hull_label"])]
        for treatment_id, arm_id in FOOD_TREATMENTS:
            arm = ARM_BY_ID[arm_id]
            flags = _cell_ablation_flags(arm)
            rows.append(
                {
                    "matrix_index": idx,
                    "block_name": "food_mechanistic_ablation",
                    "leg": "food_mechanistic_ablation",
                    "pair_id": str(anchor["pair_id"]),
                    "treatment_id": treatment_id,
                    "cohort_type": "food_only_receipt_conditioned",
                    "food_receipt_conditioned": True,
                    "boarding_enabled": False,
                    "common_source_mode": "on",
                    "prevalence_scale": 0.1,
                    "stratum": str(anchor["stratum"]),
                    "hull": hull,
                    "arm": arm,
                    "seed": seed,
                    "explicit_seeds": None,
                    "cabin_occupancy_profile": CABIN_OCCUPANCY_PROFILE,
                    "diagnostic_ablations": flags,
                    "any_non_operating_ablation": any(flags.values()),
                    "operating_gate_eligible": bool(arm["operating_gate_eligible"]),
                    "stage2a_reference_run_id": str(anchor["stage2a_reference_run_id"]),
                }
            )
            idx += 1
    return rows


def _build_renewal_cells(start_index: int) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    idx = start_index
    for anchor in RENEWAL_ANCHORS:
        hull_label = str(anchor["hull_label"])
        seed = int(anchor["seed"])
        if (hull_label, seed) not in BOARDING_EXPECTED_DETAIL:
            raise ValueError(f"renewal anchor ({hull_label}, {seed}) absent from Stage 2a seed bank")
        hull = HULL_BY_LABEL[hull_label]
        for treatment_id, arm_id in RENEWAL_TREATMENTS:
            arm = ARM_BY_ID[arm_id]
            flags = _cell_ablation_flags(arm)
            rows.append(
                {
                    "matrix_index": idx,
                    "block_name": "renewal_founder_ablation",
                    "leg": "renewal_founder_ablation",
                    "pair_id": str(anchor["pair_id"]),
                    "treatment_id": treatment_id,
                    "cohort_type": "renewal_boarding_primary",
                    "food_receipt_conditioned": False,
                    "boarding_enabled": True,
                    "common_source_mode": "off",
                    "prevalence_scale": 0.0,
                    "stratum": str(anchor["stratum"]),
                    "hull": hull,
                    "arm": arm,
                    "seed": seed,
                    "explicit_seeds": None,
                    "cabin_occupancy_profile": CABIN_OCCUPANCY_PROFILE,
                    "diagnostic_ablations": flags,
                    "any_non_operating_ablation": any(flags.values()),
                    "operating_gate_eligible": bool(arm["operating_gate_eligible"]),
                    "stage2a_reference_run_id": None,
                }
            )
            idx += 1
    return rows


def build_matrix() -> list[dict[str, Any]]:
    """Build the immutable 24-cell paired mechanistic ablation matrix."""
    food_rows = _build_food_cells(0)
    renewal_rows = _build_renewal_cells(len(food_rows))
    matrix = food_rows + renewal_rows
    if len(matrix) != 24:
        raise RuntimeError(f"ablation campaign must contain exactly 24 cells (got {len(matrix)})")
    return matrix


MATRIX: list[dict[str, Any]] = build_matrix()


def cell_for_index(index: int) -> dict[str, Any]:
    """Return the matrix cell at ``index`` or fail closed."""
    if not (0 <= index < len(MATRIX)):
        raise IndexError(f"matrix index {index} out of range 0..{len(MATRIX) - 1}")
    return MATRIX[index]


def run_id_for_cell(cell: dict[str, Any]) -> str:
    """Stable unique run_id per ablation cell."""
    return (
        f"r1prec11v3_abl_{cell['leg']}_{cell['treatment_id']}_"
        f"{cell['stratum']}_{cell['hull']['hull_label']}_s{int(cell['seed'])}"
    )


def block_seed_indexes() -> dict[str, list[int]]:
    """Return matrix index lists grouped by campaign block."""
    grouped: dict[str, list[int]] = {
        "food_mechanistic_ablation": [],
        "renewal_founder_ablation": [],
    }
    for cell in MATRIX:
        grouped[str(cell["block_name"])].append(int(cell["matrix_index"]))
    return grouped

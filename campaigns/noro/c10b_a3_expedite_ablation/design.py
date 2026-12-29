"""Frozen design matrix for the C10b Norovirus A3-expedite 3-hull ablation (408 cells).

Successor to halted ``noro_c10_a3_expedite_ablation`` (PR #1619,
``executed_canary_failed_halted_preproduction``) with pre-voyage ``0xF00D``
embarkation-receipt-screened ``food_only_parity`` seeds and fresh disjoint
``nonfood_primary`` CRN seeds:

  - nonfood_primary (360 cells = 90 cells/arm-group = 30 cells/arm-group/hull):
      Fresh CRN seeds 9501..9530 (9501..9515 per N2 Johnson endpoint), strictly
      disjoint from C5/C7, C9, and halted C10 (9301..9330, 9401..9416), under
      the preserved retroactive PI ADV-048 primary-arm waiver (bckirkup,
      2026-12-28).
  - food_only_parity (48 cells = 16 screened receipt-positive seeds x 3 hulls
      on N0_baseline, prevalence_scale=0.1, explicit_seeds=[]):
      First 16 fresh disjoint seeds >= 10001 that draw >= 1 service-eligible
      infectious embarkation receipt on the dedicated ``0xF00D`` provisioning
      stream (scanned 10001..20593; zero simulation epochs run; zero outcome
      peeking — matching C5/C7's exact pre-voyage receipt-conditioning rule).
      Item-line mix: 10 shellfish, 4 fresh_produce, 2 salad_leaf.
      Canary food seeds (10153: salad_leaf, 10263: shellfish) span two distinct
      contaminated item lines.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]


def _load_c10_design() -> Any:
    target = _REPO_ROOT / "campaigns" / "noro" / "c10_a3_expedite_ablation" / "design.py"
    spec = importlib.util.spec_from_file_location("_c10_design_shared_for_c10b", target)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"failed to load sibling C10 design from {target}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_C10 = _load_c10_design()

CAMPAIGN_ID = "noro_c10b_a3_expedite_ablation"
PREDECESSOR_CAMPAIGN_ID = "noro_c10_a3_expedite_ablation"
CAMPAIGN_CLASS = _C10.CAMPAIGN_CLASS
CELL_SCHEMA = "crusher/c10b-a3-expedite-ablation-cell/v1"
PATHOGEN_ID = _C10.PATHOGEN_ID
PATHOGEN_PROFILE = _C10.PATHOGEN_PROFILE
BUNDLE_ID = _C10.BUNDLE_ID

FLUSH_AEROSOL_JOHNSON_LOW = _C10.FLUSH_AEROSOL_JOHNSON_LOW
FLUSH_AEROSOL_JOHNSON_HIGH = _C10.FLUSH_AEROSOL_JOHNSON_HIGH

ARMS: tuple[dict[str, Any], ...] = _C10.ARMS
ARM_BY_ID: dict[str, dict[str, Any]] = _C10.ARM_BY_ID
BASELINE_ARM_ID: str = _C10.BASELINE_ARM_ID

HULLS: tuple[dict[str, Any], ...] = _C10.HULLS
HULL_BY_LABEL: dict[str, dict[str, Any]] = _C10.HULL_BY_LABEL
EXPLORER_HULL_LABEL: str = _C10.EXPLORER_HULL_LABEL
MEGA_HULL_LABEL: str = _C10.MEGA_HULL_LABEL
EXPEDITION_HULL_LABEL: str = _C10.EXPEDITION_HULL_LABEL
PRIMARY_A5_HULL_LABELS: tuple[str, ...] = _C10.PRIMARY_A5_HULL_LABELS
DIAGNOSTIC_A5_HULL_LABELS: tuple[str, ...] = _C10.DIAGNOSTIC_A5_HULL_LABELS

# Fresh seed pools strictly disjoint from C5/C7, C9, and halted C10 (9301..9330, 9401..9416).
NONFOOD_FULL_SEEDS: tuple[int, ...] = tuple(range(9501, 9531))
NONFOOD_N2_ENDPOINT_SEEDS: tuple[int, ...] = tuple(range(9501, 9516))

# Pre-voyage 0xF00D receipt-positive seeds (first 16 positive in 10001..20593; zero outcome peeking).
FOOD_PARITY_EXPECTED_ITEM_LINES: dict[int, tuple[str, ...]] = {
    10153: ("salad_leaf",),
    10263: ("shellfish",),
    10758: ("fresh_produce",),
    11360: ("shellfish",),
    12053: ("shellfish",),
    12198: ("shellfish",),
    12577: ("shellfish",),
    15081: ("shellfish",),
    17912: ("shellfish",),
    18743: ("fresh_produce",),
    19244: ("shellfish",),
    19263: ("fresh_produce",),
    19439: ("shellfish",),
    19668: ("fresh_produce",),
    20493: ("shellfish",),
    20593: ("salad_leaf",),
}
FOOD_PARITY_SEEDS: tuple[int, ...] = tuple(FOOD_PARITY_EXPECTED_ITEM_LINES)
FOOD_PARITY_SCAN_RANGE: tuple[int, int] = (10001, 20593)

CANARY_NONFOOD_SEEDS: tuple[int, ...] = (9501, 9502)
CANARY_FOOD_SEEDS: tuple[int, ...] = (10153, 10263)
CANARY_SIZE = (
    len(CANARY_NONFOOD_SEEDS) * len(ARMS) * len(HULLS)
    + len(CANARY_FOOD_SEEDS) * len(HULLS)
)  # 30 nonfood + 6 food_only_parity = 36 cells
PER_BLOCK_CANARY_SIZE = len(CANARY_NONFOOD_SEEDS) * len(HULLS)  # 6 cells/block
PRERECEIPT_CANARY_SIZES = (PER_BLOCK_CANARY_SIZE, CANARY_SIZE)

SEEDS_BY_ARM_ID: dict[str, tuple[int, ...]] = {
    "N0_baseline": NONFOOD_FULL_SEEDS,
    "N1_hand_wash": NONFOOD_FULL_SEEDS,
    "N2_wet_unit_flush_low": NONFOOD_N2_ENDPOINT_SEEDS,
    "N2_wet_unit_flush_johnson_hi": NONFOOD_N2_ENDPOINT_SEEDS,
    "N3_rot0": NONFOOD_FULL_SEEDS,
}

EXPLICIT_SEED: dict[str, Any] = _C10.EXPLICIT_SEED
C10_A3_EXPEDITE_TELEMETRY_COLUMNS: list[str] = list(_C10.C10_A3_EXPEDITE_TELEMETRY_COLUMNS)
SCHEMA_COLUMNS: list[str] = list(_C10.SCHEMA_COLUMNS)
EXTENDED_OPERATIONAL_TELEMETRY_COLUMNS: list[str] = list(
    _C10.EXTENDED_OPERATIONAL_TELEMETRY_COLUMNS,
)
CSV_SCHEMA_COLUMNS: list[str] = list(_C10.CSV_SCHEMA_COLUMNS)
HOLDOUT_PROTECTIONS: dict[str, Any] = dict(_C10.HOLDOUT_PROTECTIONS)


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


def _food_cells(seeds: tuple[int, ...], exclude: set[int]) -> list[dict[str, Any]]:
    return [
        _food_parity_cell(seed, hull)
        for seed in seeds
        if seed not in exclude
        for hull in HULLS
    ]


def _build_matrix() -> list[dict[str, Any]]:
    canary_nf_set = set(CANARY_NONFOOD_SEEDS)
    canary_fp_set = set(CANARY_FOOD_SEEDS)
    canary_nonfood = [
        _nonfood_cell(seed, arm, hull)
        for seed in CANARY_NONFOOD_SEEDS
        for arm in ARMS
        for hull in HULLS
    ]
    rest_nonfood: list[dict[str, Any]] = []
    for arm in ARMS:
        rest_nonfood.extend(_arm_non_canary_cells(arm, canary_nf_set))
    return (
        canary_nonfood
        + _food_cells(CANARY_FOOD_SEEDS, set())
        + rest_nonfood
        + _food_cells(FOOD_PARITY_SEEDS, canary_fp_set)
    )


MATRIX: list[dict[str, Any]] = _build_matrix()
MATRIX_TOKENS: tuple[int, ...] = tuple(range(len(MATRIX)))

assert len(MATRIX) == 408
assert CANARY_SIZE == 36
assert len([c for c in MATRIX if c["cohort_type"] == "nonfood_primary"]) == 360
assert len([c for c in MATRIX if c["cohort_type"] == "food_only_parity"]) == 48


def block_indices_by_arm_stratum() -> dict[str, list[int]]:
    """Partition MATRIX indices into 6 disjoint arm/stratum blocks (canary indices first)."""
    blocks: dict[str, list[int]] = {arm["arm_id"]: [] for arm in ARMS}
    blocks["food_only_parity"] = []
    for idx, cell in enumerate(MATRIX):
        key = (
            "food_only_parity"
            if cell["cohort_type"] == "food_only_parity"
            else cell["arm"]["arm_id"]
        )
        blocks[key].append(idx)
    return blocks


def matrix_coordinate(cell: dict[str, Any]) -> tuple[str, str, str, int]:
    return _C10.matrix_coordinate(cell)


def cell_for_index(index: int) -> dict[str, Any]:
    if index < 0 or index >= len(MATRIX):
        raise IndexError(f"matrix index {index} outside 0..{len(MATRIX) - 1}")
    return MATRIX[index]


def run_id_for_cell(cell: dict[str, Any]) -> str:
    return _C10.run_id_for_cell(cell)

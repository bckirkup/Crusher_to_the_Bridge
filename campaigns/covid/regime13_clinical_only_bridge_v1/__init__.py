"""Frozen constants for the Regime 1.3 COVID clinical_only 3-theta bridge campaign.

Locks ``subclinical_predicate_mode = "clinical_only"`` (retiring ``"legacy"``),
empirical variable DP cabin occupancy (``dp_mean_matched_rank_stratified_v1``),
``SOP-017-DEDDEPT end_day = 34``, and ``dp_feb19_21_disembarkation = True``
across 3 CRN-paired theta rungs ``{1944, 2320, 2768}`` x ``N = 160`` fresh seeds
(``20620101..20620260``, exact 80 ashore / 80 aboard Kagoshima parity balance)
for 480 total cells.

No ad-hoc crew workplace contact-tracing rule is added (pre-wave crew positives
under ``clinical_only`` already exceed NIID 82), retired Pass-1 levers remain
excluded, and ``onset_record_linkage`` is emitted strictly as an additive
diagnostic crosswalk (never substituting for frozen ``mizumoto_day31_t4``).
"""

from __future__ import annotations

from campaigns.covid.regime1_exploratory_v1 import (
    BASE_ARM_CONTROLS as _REGIME1_BASE_ARM_CONTROLS,
)
from campaigns.covid.regime1_exploratory_v1 import (
    EMPIRICAL_DP_PROFILE_ID,
)

CAMPAIGN_ID = "COVID-REGIME13-CLINICAL-ONLY-BRIDGE-V1"
CAMPAIGN_NAME = "covid_regime13_clinical_only_bridge_v1"
PATHOGEN_ID = "sars_cov2_resp"
ARM_ID = "arm_2_3_agnostic"
STRATUM = "seed_parity_balanced"
PROTOCOLS_PATH = "data/config/protocols_covid_dp_dedicated.json"
SCHEDULED_PROTOCOL_ID = "SOP-017-DEDDEPT"
PRODUCTION_NUM_EPOCHS = 840
EPOCH_DURATION_HOURS = 1.0

LOCKED_SUBCLINICAL_PREDICATE_MODE = "clinical_only"
RETIRED_SUBCLINICAL_PREDICATE_MODES: tuple[str, ...] = ("legacy",)
LOCKED_SOP_END_DAY = 34
LOCKED_DISEMBARKATION = True
THETA_GRID: tuple[float, ...] = (1944.0, 2320.0, 2768.0)
REFERENCE_THETA = 2320.0
CANARY_BLOCK_ID = "clinical_only_end34_disembark_t2320"

SEED_BASE = 20620101
N_PAIRED_SEEDS = 160
SEEDS = range(SEED_BASE, SEED_BASE + N_PAIRED_SEEDS)

BASE_ARM_CONTROLS = {
    **_REGIME1_BASE_ARM_CONTROLS,
    "subclinical_predicate_mode": LOCKED_SUBCLINICAL_PREDICATE_MODE,
}

SATURATION_CANARY_AGGREGATION_CONTRACT = {
    "statistic": "cohort_median",
    "ceiling": 0.25,
    "completeness": "all_validated_cohort_cells_required",
    "single_cell_semantics": "median_equals_cell_value",
    "upper_tail_fields": "diagnostic_only",
    "catastrophic_single_cell_ceiling": None,
}


def _block(block_id: str, *, theta: float, arm_label: str) -> dict[str, object]:
    return {
        "block_id": block_id,
        "contrast_id": "clinical_only_theta_bridge",
        "arm_label": arm_label,
        "arm_id": ARM_ID,
        "theta": float(theta),
        "kagoshima_stratum": STRATUM,
        "seeds": list(SEEDS),
        "subclinical_predicate_mode": LOCKED_SUBCLINICAL_PREDICATE_MODE,
        "dp_feb19_21_disembarkation": LOCKED_DISEMBARKATION,
        "sop017_deddept_end_day": LOCKED_SOP_END_DAY,
        "dp_pass1_never_swabbed_only": False,
        "oa_fraction": None,
        "balcony_ach": None,
        "occupancy_mode": "empirical_dp_variable",
        "cabin_occupancy_profile": EMPIRICAL_DP_PROFILE_ID,
    }


BLOCK_SPECS = {
    "clinical_only_end34_disembark_t1944": _block(
        "clinical_only_end34_disembark_t1944",
        theta=1944.0,
        arm_label="clinical_only_end34_disembark_theta_1944",
    ),
    "clinical_only_end34_disembark_t2320": _block(
        "clinical_only_end34_disembark_t2320",
        theta=2320.0,
        arm_label="clinical_only_end34_disembark_theta_2320",
    ),
    "clinical_only_end34_disembark_t2768": _block(
        "clinical_only_end34_disembark_t2768",
        theta=2768.0,
        arm_label="clinical_only_end34_disembark_theta_2768",
    ),
}

THETA_SLOPE_PAIRINGS = {
    "low_to_mid": {
        "reference": "clinical_only_end34_disembark_t1944",
        "treatment": "clinical_only_end34_disembark_t2320",
        "direction": "theta_2320_minus_theta_1944",
    },
    "mid_to_high": {
        "reference": "clinical_only_end34_disembark_t2320",
        "treatment": "clinical_only_end34_disembark_t2768",
        "direction": "theta_2768_minus_theta_2320",
    },
    "low_to_high": {
        "reference": "clinical_only_end34_disembark_t1944",
        "treatment": "clinical_only_end34_disembark_t2768",
        "direction": "theta_2768_minus_theta_1944",
    },
}

__all__ = [
    "ARM_ID",
    "BASE_ARM_CONTROLS",
    "BLOCK_SPECS",
    "CAMPAIGN_ID",
    "CAMPAIGN_NAME",
    "CANARY_BLOCK_ID",
    "EMPIRICAL_DP_PROFILE_ID",
    "EPOCH_DURATION_HOURS",
    "LOCKED_DISEMBARKATION",
    "LOCKED_SOP_END_DAY",
    "LOCKED_SUBCLINICAL_PREDICATE_MODE",
    "N_PAIRED_SEEDS",
    "PATHOGEN_ID",
    "PRODUCTION_NUM_EPOCHS",
    "PROTOCOLS_PATH",
    "REFERENCE_THETA",
    "RETIRED_SUBCLINICAL_PREDICATE_MODES",
    "SATURATION_CANARY_AGGREGATION_CONTRACT",
    "SCHEDULED_PROTOCOL_ID",
    "SEED_BASE",
    "SEEDS",
    "STRATUM",
    "THETA_GRID",
    "THETA_SLOPE_PAIRINGS",
]

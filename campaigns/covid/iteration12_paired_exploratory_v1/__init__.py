"""Frozen constants for the paired Iteration 1.2 COVID exploratory campaign."""

from __future__ import annotations

from campaigns.covid.regime1_exploratory_v1 import (
    BASE_ARM_CONTROLS as _REGIME1_BASE_ARM_CONTROLS,
)
from campaigns.covid.regime1_exploratory_v1 import (
    EMPIRICAL_DP_PROFILE_ID,
)

CAMPAIGN_ID = "COVID-ITERATION12-PAIRED-EXPLORATORY-V1"
CAMPAIGN_NAME = "covid_iteration12_paired_exploratory_v1"
PATHOGEN_ID = "sars_cov2_resp"
ARM_ID = "arm_2_3_agnostic"
STRATUM = "seed_parity_balanced"
PROTOCOLS_PATH = "data/config/protocols_covid_dp_dedicated.json"
SCHEDULED_PROTOCOL_ID = "SOP-017-DEDDEPT"
PRODUCTION_NUM_EPOCHS = 840
EPOCH_DURATION_HOURS = 1.0
REFERENCE_THETA = 2320.0
SEED_BASE = 20610101
N_PAIRED_SEEDS = 160
SEEDS = range(SEED_BASE, SEED_BASE + N_PAIRED_SEEDS)
BASE_ARM_CONTROLS = dict(_REGIME1_BASE_ARM_CONTROLS)
SYMMETRIC_DISEMBARKATION_SOP_END_DAY = 34
DEFAULT_SOP_END_DAY = 30
SATURATION_CANARY_AGGREGATION_CONTRACT = {
    "statistic": "cohort_median",
    "ceiling": 0.25,
    "completeness": "all_validated_cohort_cells_required",
    "single_cell_semantics": "median_equals_cell_value",
    "upper_tail_fields": "diagnostic_only",
    "catastrophic_single_cell_ceiling": None,
}
SUBCLINICAL_CONTRAST_ID = "subclinical_predicate_mode"
C1SYM_CONTRAST_ID = "c1_symmetric_sop_end34"


def _block(
    block_id: str,
    *,
    contrast_id: str,
    arm_label: str,
    subclinical_predicate_mode: str,
    dp_feb19_21_disembarkation: bool,
    sop017_deddept_end_day: int,
) -> dict[str, object]:
    return {
        "block_id": block_id,
        "contrast_id": contrast_id,
        "arm_label": arm_label,
        "arm_id": ARM_ID,
        "theta": REFERENCE_THETA,
        "kagoshima_stratum": STRATUM,
        "seeds": list(SEEDS),
        "subclinical_predicate_mode": subclinical_predicate_mode,
        "dp_feb19_21_disembarkation": dp_feb19_21_disembarkation,
        "sop017_deddept_end_day": sop017_deddept_end_day,
        "dp_pass1_never_swabbed_only": False,
        "oa_fraction": None,
        "balcony_ach": None,
        "occupancy_mode": "empirical_dp_variable",
        "cabin_occupancy_profile": EMPIRICAL_DP_PROFILE_ID,
    }


BLOCK_SPECS = {
    "subclin_legacy_empirical_t2320": _block(
        "subclin_legacy_empirical_t2320",
        contrast_id=SUBCLINICAL_CONTRAST_ID,
        arm_label="legacy_subclinical_predicate",
        subclinical_predicate_mode="legacy",
        dp_feb19_21_disembarkation=False,
        sop017_deddept_end_day=DEFAULT_SOP_END_DAY,
    ),
    "subclin_clinical_only_empirical_t2320": _block(
        "subclin_clinical_only_empirical_t2320",
        contrast_id=SUBCLINICAL_CONTRAST_ID,
        arm_label="clinical_only_subclinical_predicate",
        subclinical_predicate_mode="clinical_only",
        dp_feb19_21_disembarkation=False,
        sop017_deddept_end_day=DEFAULT_SOP_END_DAY,
    ),
    "c1sym_disembark_off_end34_empirical_t2320": _block(
        "c1sym_disembark_off_end34_empirical_t2320",
        contrast_id=C1SYM_CONTRAST_ID,
        arm_label="disembark_off_sop_end34",
        subclinical_predicate_mode="legacy",
        dp_feb19_21_disembarkation=False,
        sop017_deddept_end_day=SYMMETRIC_DISEMBARKATION_SOP_END_DAY,
    ),
    "c1sym_disembark_on_end34_empirical_t2320": _block(
        "c1sym_disembark_on_end34_empirical_t2320",
        contrast_id=C1SYM_CONTRAST_ID,
        arm_label="disembark_on_sop_end34",
        subclinical_predicate_mode="legacy",
        dp_feb19_21_disembarkation=True,
        sop017_deddept_end_day=SYMMETRIC_DISEMBARKATION_SOP_END_DAY,
    ),
}

BLOCK_PAIRINGS = {
    SUBCLINICAL_CONTRAST_ID: {
        "reference": "subclin_legacy_empirical_t2320",
        "treatment": "subclin_clinical_only_empirical_t2320",
        "direction": "clinical_only_minus_legacy",
    },
    C1SYM_CONTRAST_ID: {
        "reference": "c1sym_disembark_off_end34_empirical_t2320",
        "treatment": "c1sym_disembark_on_end34_empirical_t2320",
        "direction": "disembark_on_minus_off",
    },
}

OBSERVATION_SPECIMEN_TUPLE_SCHEMA = (
    "simulated_day",
    "channel",
    "wave",
    "tier",
    "indication",
    "host_id",
    "host_role",
    "infection_acquisition_day_or_uninfected",
    "days_since_infection_at_draw",
    "declared_assay_sensitivity_at_age",
    "assay_positive",
    "already_laboratory_confirmed",
    "prior_negative_specimen",
    "counted_in_published_capacity",
    "infection_status",
)

PRIMARY_TESTS = (
    {
        "id": "subclin_passenger_day31_t4_sign",
        "contrast_id": SUBCLINICAL_CONTRAST_ID,
        "endpoint": "passenger_day31_t4",
        "estimand": "paired sign of passenger Day-31 T4, clinical_only minus legacy",
    },
    {
        "id": "subclin_crew_day31_t4_sign",
        "contrast_id": SUBCLINICAL_CONTRAST_ID,
        "endpoint": "crew_day31_t4",
        "estimand": "paired sign of crew Day-31 T4, clinical_only minus legacy",
    },
    {
        "id": "c1sym_before_share_sign",
        "contrast_id": C1SYM_CONTRAST_ID,
        "endpoint": "before_share",
        "estimand": "paired sign of lag-0d before_share, disembarkation on minus off under symmetric SOP end_day 34",
    },
    {
        "id": "c1sym_during_passenger_sign",
        "contrast_id": C1SYM_CONTRAST_ID,
        "endpoint": "during_passenger",
        "estimand": "paired sign of during_passenger, disembarkation on minus off under symmetric SOP end_day 34",
    },
)

__all__ = [
    "ARM_ID",
    "BASE_ARM_CONTROLS",
    "BLOCK_PAIRINGS",
    "BLOCK_SPECS",
    "C1SYM_CONTRAST_ID",
    "CAMPAIGN_ID",
    "CAMPAIGN_NAME",
    "DEFAULT_SOP_END_DAY",
    "EMPIRICAL_DP_PROFILE_ID",
    "EPOCH_DURATION_HOURS",
    "N_PAIRED_SEEDS",
    "OBSERVATION_SPECIMEN_TUPLE_SCHEMA",
    "PATHOGEN_ID",
    "PRIMARY_TESTS",
    "PRODUCTION_NUM_EPOCHS",
    "PROTOCOLS_PATH",
    "REFERENCE_THETA",
    "SATURATION_CANARY_AGGREGATION_CONTRACT",
    "SCHEDULED_PROTOCOL_ID",
    "SEED_BASE",
    "SEEDS",
    "STRATUM",
    "SUBCLINICAL_CONTRAST_ID",
    "SYMMETRIC_DISEMBARKATION_SOP_END_DAY",
]

"""Frozen constants for the Regime 1.4 COVID clean-air 5-theta bridge campaign.

Built on the locked Wave 0 ``diamond_princess`` hull (PR #1674) and merged
Wave 1 Track B stack (PR #1677):
  - ``subclinical_predicate_mode = "clinical_only"`` (``"legacy"`` retired)
  - ``occupancy_mode = "empirical_dp_variable"`` (``dp_mean_matched_rank_stratified_v1``)
  - ``sop017_deddept_end_day = 34``
  - ``dp_feb19_21_disembarkation = True``
  - Promoted Puhach defaults (``within_host_correlation = 0.5``,
    ``puhach_viable_exponent = 0.2403``)
  - Repaired ``ADV-151`` intra-room clean-air removal / HVAC mass balance
  - Repaired ``ADV-154`` ``_onset_relative_day()`` viral-load indexing

Spans a 5-rung CRN-paired ``theta`` bracket ``{1944, 2130, 2320, 2550, 2768}``
x ``N = 160`` fresh seeds (``20630101..20630260``, exact 80 ashore / 80 aboard
Kagoshima parity balance) = ``800`` total cells to capture any post-``ADV-151``
clean-air shift in a single AWS pass, plus a 20-seed scientific canary anchored
at interior non-saturated ``theta = 2130`` (``clean_air_end34_disembark_t2130``,
exact 10 ashore / 10 aboard balance; re-anchored from ``t2320``, which
saturated at 35.4% in Regime 1.3 and 0.305 on seed 20630101 in PR #1684).

Cycle 10 governance locks:
  - Role-stratified ``clinical_only`` Day-31 ``T4`` diagnostics with 3-way
    numerator decomposition (zero legacy pooled ``in_band: true`` flags, zero
    tautological ``onset_record_linkage`` bounds).
  - Founder-conditional pre-Day-16 saturation gating
    (``founder_median < 0.25`` and ``P(> 0.25 | founder) <= 0.20``, replacing
    all-cell median dilution) enforced on powered cohorts (``scientific_canary``
    at ``N = 20`` and reported per-block at ``full_production`` ``N = 160``/rung),
    separated from ``n = 1`` operational smoke (infrastructure, provenance,
    duration, locked controls, and telemetry checks with diagnostic saturation),
    alongside frozen Core feasibility checks (``before_share <= 0.273``,
    ``during_passenger >= 150``).
  - Realized backward (``d0_15``) + cohort-forward (``d0_5``, ``d6_10``,
    ``gen_1``) GT telemetry and ``ADV-156`` 4-field provenance-verified S3
    fast-skip compatibility.
"""

from __future__ import annotations

from campaigns.covid.dp_union_04.readout import (
    BEFORE_SHARE_BAND,
    CAPTURE_SERIAL_FLOOR,
    DURING_PASSENGER_BAND,
    FOUNDER_SATURATION_TAIL_PROB_CEILING,
    IGNITION_DAY_MAX,
    SATURATED_PRE_DAY16_ATTACK_RATE,
)
from campaigns.covid.regime1_exploratory_v1 import (
    BASE_ARM_CONTROLS as _REGIME1_BASE_ARM_CONTROLS,
)
from campaigns.covid.regime1_exploratory_v1 import (
    EMPIRICAL_DP_PROFILE_ID,
)

CAMPAIGN_ID = "COVID-REGIME14-CLEAN-AIR-BRIDGE-V1"
CAMPAIGN_NAME = "covid_regime14_clean_air_bridge_v1"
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
LOCKED_WITHIN_HOST_CORRELATION = 0.5
LOCKED_PUHACH_VIABLE_EXPONENT = 0.2403

THETA_GRID: tuple[float, ...] = (1944.0, 2130.0, 2320.0, 2550.0, 2768.0)
REFERENCE_THETA = 2320.0
CANARY_THETA = 2130.0
CANARY_BLOCK_ID = "clean_air_end34_disembark_t2130"
CANARY_SEED_COUNT = 20

# Fresh disjoint CRN seed pool (Regime 1: 20600101, Iter 1.2: 20610101, Regime 1.3: 20620101).
SEED_BASE = 20630101
N_PAIRED_SEEDS = 160
SEEDS = range(SEED_BASE, SEED_BASE + N_PAIRED_SEEDS)

BASE_ARM_CONTROLS = {
    **_REGIME1_BASE_ARM_CONTROLS,
    "subclinical_predicate_mode": LOCKED_SUBCLINICAL_PREDICATE_MODE,
    "puhach_viable_exponent": LOCKED_PUHACH_VIABLE_EXPONENT,
    "within_host_correlation": LOCKED_WITHIN_HOST_CORRELATION,
}

SATURATION_CANARY_AGGREGATION_CONTRACT = {
    "statistic": "founder_conditional_pre_day16_attack_rate",
    "ceiling": float(SATURATED_PRE_DAY16_ATTACK_RATE),
    "founder_tail_prob_ceiling": float(FOUNDER_SATURATION_TAIL_PROB_CEILING),
    "gating_rule": (
        f"founder_median < {SATURATED_PRE_DAY16_ATTACK_RATE} and "
        f"P(pre_day16_ar > {SATURATED_PRE_DAY16_ATTACK_RATE} | founder) <= "
        f"{FOUNDER_SATURATION_TAIL_PROB_CEILING}"
    ),
    "completeness": "all_validated_cohort_cells_required",
    "no_founder_fallback": "cohort_median_lt_ceiling_only_when_n_founders_eq_0",
    "all_cell_median_role": "diagnostic_only_never_overrides_founder_gate",
}

CORE_FEASIBILITY_CONTRACT = {
    "before_share_ceiling": float(BEFORE_SHARE_BAND[1]),
    "before_share_band": [float(BEFORE_SHARE_BAND[0]), float(BEFORE_SHARE_BAND[1])],
    "during_passenger_floor": float(DURING_PASSENGER_BAND[0]),
    "during_passenger_band": [
        float(DURING_PASSENGER_BAND[0]),
        float(DURING_PASSENGER_BAND[1]),
    ],
    "capture_serial_floor_diagnostic": float(CAPTURE_SERIAL_FLOOR),
    "ignition_day_max_diagnostic": float(IGNITION_DAY_MAX),
}


def _block(block_id: str, *, theta: float, arm_label: str) -> dict[str, object]:
    return {
        "block_id": block_id,
        "contrast_id": "clean_air_theta_bridge",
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
    "clean_air_end34_disembark_t1944": _block(
        "clean_air_end34_disembark_t1944",
        theta=1944.0,
        arm_label="clean_air_end34_disembark_theta_1944",
    ),
    "clean_air_end34_disembark_t2130": _block(
        "clean_air_end34_disembark_t2130",
        theta=2130.0,
        arm_label="clean_air_end34_disembark_theta_2130",
    ),
    "clean_air_end34_disembark_t2320": _block(
        "clean_air_end34_disembark_t2320",
        theta=2320.0,
        arm_label="clean_air_end34_disembark_theta_2320",
    ),
    "clean_air_end34_disembark_t2550": _block(
        "clean_air_end34_disembark_t2550",
        theta=2550.0,
        arm_label="clean_air_end34_disembark_theta_2550",
    ),
    "clean_air_end34_disembark_t2768": _block(
        "clean_air_end34_disembark_t2768",
        theta=2768.0,
        arm_label="clean_air_end34_disembark_theta_2768",
    ),
}

THETA_SLOPE_PAIRINGS = {
    "t1944_to_t2130": {
        "reference": "clean_air_end34_disembark_t1944",
        "treatment": "clean_air_end34_disembark_t2130",
        "direction": "theta_2130_minus_theta_1944",
    },
    "t2130_to_t2320": {
        "reference": "clean_air_end34_disembark_t2130",
        "treatment": "clean_air_end34_disembark_t2320",
        "direction": "theta_2320_minus_theta_2130",
    },
    "t2320_to_t2550": {
        "reference": "clean_air_end34_disembark_t2320",
        "treatment": "clean_air_end34_disembark_t2550",
        "direction": "theta_2550_minus_theta_2320",
    },
    "t2550_to_t2768": {
        "reference": "clean_air_end34_disembark_t2550",
        "treatment": "clean_air_end34_disembark_t2768",
        "direction": "theta_2768_minus_theta_2550",
    },
    "low_to_mid": {
        "reference": "clean_air_end34_disembark_t1944",
        "treatment": "clean_air_end34_disembark_t2320",
        "direction": "theta_2320_minus_theta_1944",
    },
    "mid_to_high": {
        "reference": "clean_air_end34_disembark_t2320",
        "treatment": "clean_air_end34_disembark_t2768",
        "direction": "theta_2768_minus_theta_2320",
    },
    "low_to_high": {
        "reference": "clean_air_end34_disembark_t1944",
        "treatment": "clean_air_end34_disembark_t2768",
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
    "CANARY_SEED_COUNT",
    "CANARY_THETA",
    "CORE_FEASIBILITY_CONTRACT",
    "EMPIRICAL_DP_PROFILE_ID",
    "EPOCH_DURATION_HOURS",
    "LOCKED_DISEMBARKATION",
    "LOCKED_PUHACH_VIABLE_EXPONENT",
    "LOCKED_SOP_END_DAY",
    "LOCKED_SUBCLINICAL_PREDICATE_MODE",
    "LOCKED_WITHIN_HOST_CORRELATION",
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

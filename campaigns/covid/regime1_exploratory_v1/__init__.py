"""Regime 1 Wave 1B exploratory SARS-CoV-2 campaign on Diamond Princess.

Covers three pre-registered exploratory contrasts on the post-PR-#1629/#1631
engine (zero target-fitting, zero holdout access):
  1. ``disembarkation`` (ADV-137): standalone repaired Feb 19-21 disembarkation
     paired contrast (N = 160 paired seeds/arm, founder-anchored, on
     ``arm_2_3_agnostic``, excluding retired Pass-1 levers).
  2. ``ventilation`` (ADV-139): 2 x 2 winter ventilation sensitivity
     (``oa_fraction`` in {0.2, 1.0} x ``balcony_ach`` in {0.0, 4.0}, N = 100
     paired seeds/arm).
  3. ``occupancy_rhythm_bridge``: paired exploratory bridge contrasting legacy
     fixed-berth (2-berth pax / 3-berth crew) vs. empirical Diamond Princess
     variable cabin occupancy (1-4 pax / 1-3 crew) with always-on
     age-segregated rhythm and repaired ``CAREGIVER-01`` across three interior
     theta rungs (1944, 2320, 2768; N = 80 paired seeds/arm/rung), reporting
     role-stratified passenger vs. crew Day-31 T4, capture, realized D0-15
     generation time, and implied theta shifts.
"""

from __future__ import annotations

from typing import Any

CAMPAIGN_ID = "COVID-REGIME1-EXPLORATORY-V1"
CAMPAIGN_NAME = "covid_regime1_exploratory_v1"
CAMPAIGN_CLASS = "exploratory_diagnostic"
PATHOGEN_ID = "sars_cov2_resp"
PROTOCOLS_PATH = "data/config/protocols_covid_dp_dedicated.json"
SCHEDULED_PROTOCOL_ID = "SOP-017-DEDDEPT"
STRATUM = "ashore"
ARM_ID = "arm_2_3_agnostic"

SEED_BASE = 20600101
CONTRAST1_N_SEEDS = 160
CONTRAST2_N_SEEDS = 100
CONTRAST3_N_SEEDS = 80

CONTRAST1_SEEDS: tuple[int, ...] = tuple(range(SEED_BASE, SEED_BASE + CONTRAST1_N_SEEDS))
CONTRAST2_SEEDS: tuple[int, ...] = tuple(range(SEED_BASE, SEED_BASE + CONTRAST2_N_SEEDS))
CONTRAST3_SEEDS: tuple[int, ...] = tuple(range(SEED_BASE, SEED_BASE + CONTRAST3_N_SEEDS))

REFERENCE_THETA = 2320.0
BRIDGE_THETAS: tuple[float, ...] = (1944.0, 2320.0, 2768.0)

BOOTSTRAP_RESAMPLES = 2000
BOOTSTRAP_SEED = 20261229

BASE_ARM_CONTROLS: dict[str, Any] = {
    "pcr_sensitivity_mode": "ct_coupled_probit",
    "pcr_ct_coupled": True,
    "post_day21_rna_clearance_tail": True,
    "puhach_viable_exponent": 0.2403,
    "within_host_correlation": 0.5,
}

RETIRED_PASS1_LEVERS: tuple[str, ...] = (
    "dp_pass1_never_swabbed_only",
)

# Empirical Diamond Princess 1-4 pax occupancy (realized mean ~2.02 across 1,318
# cabins vs. Jenness et al. 2021 empirical 1.99 across 1,337 cabins; Expert
# Taskforce 2020 1/2/3/4-person cabin stratification) and 1-3 crew occupancy
# (realized mean ~2.01 across 519 cabins; consensus_tranche_35_crew_berthing.md).
EMPIRICAL_DP_PAX_OCCUPANCY: dict[str, float] = {
    "1": 0.10,
    "2": 0.76,
    "3": 0.10,
    "4": 0.04,
}
EMPIRICAL_DP_CREW_OCCUPANCY: dict[str, float] = {
    "1": 0.15,
    "2": 0.65,
    "3": 0.20,
}

OCCUPANCY_MODES: tuple[str, ...] = (
    "legacy_fixed_berth",
    "empirical_dp_variable",
)



def _make_block_spec(
    block_id: str,
    *,
    contrast_id: str,
    arm_label: str,
    theta: float,
    seeds: tuple[int, ...],
    dp_feb19_21_disembarkation: bool = False,
    oa_fraction: float | None = None,
    balcony_ach: float | None = None,
    occupancy_mode: str = "legacy_fixed_berth",
) -> dict[str, Any]:
    return {
        "block_id": block_id,
        "contrast_id": contrast_id,
        "arm_label": arm_label,
        "arm_id": ARM_ID,
        "theta": float(theta),
        "kagoshima_stratum": STRATUM,
        "seeds": list(seeds),
        "dp_feb19_21_disembarkation": bool(dp_feb19_21_disembarkation),
        "dp_pass1_never_swabbed_only": False,
        "oa_fraction": None if oa_fraction is None else float(oa_fraction),
        "balcony_ach": None if balcony_ach is None else float(balcony_ach),
        "occupancy_mode": str(occupancy_mode),
    }


BLOCK_SPECS: dict[str, dict[str, Any]] = {
    # Contrast 1 (ADV-137): Standalone repaired Feb 19-21 disembarkation (N=160 paired)
    "c1_disembark_off_t2320": _make_block_spec(
        "c1_disembark_off_t2320",
        contrast_id="disembarkation",
        arm_label="disembark_off",
        theta=REFERENCE_THETA,
        seeds=CONTRAST1_SEEDS,
        dp_feb19_21_disembarkation=False,
    ),
    "c1_disembark_on_t2320": _make_block_spec(
        "c1_disembark_on_t2320",
        contrast_id="disembarkation",
        arm_label="disembark_on",
        theta=REFERENCE_THETA,
        seeds=CONTRAST1_SEEDS,
        dp_feb19_21_disembarkation=True,
    ),
    # Contrast 2 (ADV-139): 2 x 2 winter ventilation sensitivity (N=100 paired)
    "c2_vent_oa02_balc0_t2320": _make_block_spec(
        "c2_vent_oa02_balc0_t2320",
        contrast_id="ventilation",
        arm_label="oa02_balc0",
        theta=REFERENCE_THETA,
        seeds=CONTRAST2_SEEDS,
        oa_fraction=0.2,
        balcony_ach=0.0,
    ),
    "c2_vent_oa02_balc4_t2320": _make_block_spec(
        "c2_vent_oa02_balc4_t2320",
        contrast_id="ventilation",
        arm_label="oa02_balc4",
        theta=REFERENCE_THETA,
        seeds=CONTRAST2_SEEDS,
        oa_fraction=0.2,
        balcony_ach=4.0,
    ),
    "c2_vent_oa10_balc0_t2320": _make_block_spec(
        "c2_vent_oa10_balc0_t2320",
        contrast_id="ventilation",
        arm_label="oa10_balc0",
        theta=REFERENCE_THETA,
        seeds=CONTRAST2_SEEDS,
        oa_fraction=1.0,
        balcony_ach=0.0,
    ),
    "c2_vent_oa10_balc4_t2320": _make_block_spec(
        "c2_vent_oa10_balc4_t2320",
        contrast_id="ventilation",
        arm_label="oa10_balc4",
        theta=REFERENCE_THETA,
        seeds=CONTRAST2_SEEDS,
        oa_fraction=1.0,
        balcony_ach=4.0,
    ),
    # Contrast 3: Paired legacy fixed-berth vs. empirical DP variable occupancy bridge
    "c3_bridge_legacy_t1944": _make_block_spec(
        "c3_bridge_legacy_t1944",
        contrast_id="occupancy_rhythm_bridge",
        arm_label="legacy_fixed_berth",
        theta=1944.0,
        seeds=CONTRAST3_SEEDS,
        occupancy_mode="legacy_fixed_berth",
    ),
    "c3_bridge_legacy_t2320": _make_block_spec(
        "c3_bridge_legacy_t2320",
        contrast_id="occupancy_rhythm_bridge",
        arm_label="legacy_fixed_berth",
        theta=2320.0,
        seeds=CONTRAST3_SEEDS,
        occupancy_mode="legacy_fixed_berth",
    ),
    "c3_bridge_legacy_t2768": _make_block_spec(
        "c3_bridge_legacy_t2768",
        contrast_id="occupancy_rhythm_bridge",
        arm_label="legacy_fixed_berth",
        theta=2768.0,
        seeds=CONTRAST3_SEEDS,
        occupancy_mode="legacy_fixed_berth",
    ),
    "c3_bridge_empirical_t1944": _make_block_spec(
        "c3_bridge_empirical_t1944",
        contrast_id="occupancy_rhythm_bridge",
        arm_label="empirical_dp_variable",
        theta=1944.0,
        seeds=CONTRAST3_SEEDS,
        occupancy_mode="empirical_dp_variable",
    ),
    "c3_bridge_empirical_t2320": _make_block_spec(
        "c3_bridge_empirical_t2320",
        contrast_id="occupancy_rhythm_bridge",
        arm_label="empirical_dp_variable",
        theta=2320.0,
        seeds=CONTRAST3_SEEDS,
        occupancy_mode="empirical_dp_variable",
    ),
    "c3_bridge_empirical_t2768": _make_block_spec(
        "c3_bridge_empirical_t2768",
        contrast_id="occupancy_rhythm_bridge",
        arm_label="empirical_dp_variable",
        theta=2768.0,
        seeds=CONTRAST3_SEEDS,
        occupancy_mode="empirical_dp_variable",
    ),
}

__all__ = [
    "ARM_ID",
    "BASE_ARM_CONTROLS",
    "BLOCK_SPECS",
    "BOOTSTRAP_RESAMPLES",
    "BOOTSTRAP_SEED",
    "BRIDGE_THETAS",
    "CAMPAIGN_CLASS",
    "CAMPAIGN_ID",
    "CAMPAIGN_NAME",
    "CONTRAST1_N_SEEDS",
    "CONTRAST1_SEEDS",
    "CONTRAST2_N_SEEDS",
    "CONTRAST2_SEEDS",
    "CONTRAST3_N_SEEDS",
    "CONTRAST3_SEEDS",
    "EMPIRICAL_DP_CREW_OCCUPANCY",
    "EMPIRICAL_DP_PAX_OCCUPANCY",
    "OCCUPANCY_MODES",
    "PATHOGEN_ID",
    "PROTOCOLS_PATH",
    "REFERENCE_THETA",
    "RETIRED_PASS1_LEVERS",
    "SCHEDULED_PROTOCOL_ID",
    "SEED_BASE",
    "STRATUM",
]

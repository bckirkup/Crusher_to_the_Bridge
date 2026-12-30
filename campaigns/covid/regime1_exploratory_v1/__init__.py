"""Regime 1 Wave 1B exploratory SARS-CoV-2 campaign on Diamond Princess.

Covers three pre-registered exploratory contrasts on the post-PR-#1629/#1631
engine (zero target-fitting, zero holdout access):
  1. ``disembarkation`` (ADV-137): standalone repaired Feb 19-21 disembarkation
     paired contrast (N = 160 paired seeds/arm, founder-anchored, on
     ``arm_2_3_agnostic``, excluding retired Pass-1 levers).
  2. ``ventilation`` (ADV-139): 2 x 2 winter ventilation sensitivity
     (``oa_fraction`` in {0.2, 1.0} x ``balcony_ach`` in {0.0, 4.0}, N = 100
     paired seeds/arm).
  3. ``occupancy_rhythm_bridge``: paired exploratory bridge contrasting the
     legacy fixed-berth allocator (nominal 2-berth pax / 3-berth crew) vs. empirical Diamond Princess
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
# Frozen deterministic Kagoshima pre-stratification mode. The zero-based seed
# index alternates ashore/aboard, exactly balancing every even-sized block while
# preserving common-random-number pairing across arms.
STRATUM = "seed_parity_balanced"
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
PRODUCTION_NUM_EPOCHS = 840
EPOCH_DURATION_HOURS = 1.0
BASELINE_BALCONY_ACH = 4.0

BOOTSTRAP_RESAMPLES = 2000
BOOTSTRAP_SEED = 20261229

BASE_ARM_CONTROLS: dict[str, Any] = {
    "subclinical_predicate_mode": "legacy",
    "dp_pass1_never_swabbed_only": False,
    "dp_pass1_retest_deferral_only": False,
    "dp_pass1_crew_tier_exclusion_only": False,
    "pcr_sensitivity_mode": "ct_coupled_probit",
    "pcr_ct_coupled": True,
    "post_day21_rna_clearance_tail": True,
    "puhach_viable_exponent": 0.2403,
    "within_host_correlation": 0.5,
}

# All Pass-1 mechanism levers are excluded from this agnostic-arm campaign,
# even though the decoupled levers remain available to their own counterfactual
# campaign. They must stay explicitly false rather than silently re-entering
# through a copied block specification.
RETIRED_PASS1_LEVERS: tuple[str, ...] = (
    "dp_pass1_never_swabbed_only",
    "dp_pass1_retest_deferral_only",
    "dp_pass1_crew_tier_exclusion_only",
)

# Diamond Princess cabin occupancy is not a measured marginal distribution in
# the retrieved literature. The measured constraints are mean persons/cabin
# 1.98 (range 1-4) for passengers and 1.73 (range 1-3) for crew (Moriarty et
# al. 2020 MMWR table, DOI 10.15585/mmwr.mm6912e3, Grade B) and Tsuboi et al. 2020's
# double-room person shares 89.8% passengers / 79.7% crew (Results, Grade A for
# those shares on this ship). Jenness et al. 2021 independently reports mean
# 1.99 across 1,337 passenger cabins. No paper retrieved here reports the full
# 1/2/3/4 cabin-count marginal or a department-by-rank crew census.
#
# These weights are therefore a Grade C inverse-rounded structural
# approximation: they are chosen only so the deterministic zero-RNG allocator
# realizes approximately the independent occupancy constraints on this frozen
# platform. They are not fitted to any outbreak trajectory or target output.
# Bridge and medical officers are single-occupancy, the minimum rank
# stratification licensed by the crew-berthing review; all other crew classes
# share the non-officer distribution. The per-cell witness records the realized
# integer histogram so the approximation remains visible rather than hidden.
EMPIRICAL_DP_PROFILE_ID = "dp_mean_matched_rank_stratified_v1"
LEGACY_OCCUPANCY_PROFILE_ID = "legacy_fixed_berth"
EMPIRICAL_DP_PAX_OCCUPANCY: dict[str, float] = {
    "1": 0.04859724,
    "2": 0.89702248,
    "3": 0.02171287,
    "4": 0.03266741,
}
EMPIRICAL_DP_SINGLE_OCCUPANCY_CREW_CLASSES: tuple[str, ...] = (
    "crew_bridge",
    "crew_medical",
)
EMPIRICAL_DP_NON_OFFICER_CREW_OCCUPANCY: dict[str, float] = {
    "1": 0.20973152,
    "2": 0.76163894,
    "3": 0.02862954,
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
        "cabin_occupancy_profile": (
            EMPIRICAL_DP_PROFILE_ID
            if str(occupancy_mode) == "empirical_dp_variable"
            else LEGACY_OCCUPANCY_PROFILE_ID
        ),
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
    "EMPIRICAL_DP_NON_OFFICER_CREW_OCCUPANCY",
    "EMPIRICAL_DP_PAX_OCCUPANCY",
    "EMPIRICAL_DP_PROFILE_ID",
    "EMPIRICAL_DP_SINGLE_OCCUPANCY_CREW_CLASSES",
    "EPOCH_DURATION_HOURS",
    "LEGACY_OCCUPANCY_PROFILE_ID",
    "OCCUPANCY_MODES",
    "PATHOGEN_ID",
    "PRODUCTION_NUM_EPOCHS",
    "PROTOCOLS_PATH",
    "REFERENCE_THETA",
    "RETIRED_PASS1_LEVERS",
    "SCHEDULED_PROTOCOL_ID",
    "SEED_BASE",
    "STRATUM",
]

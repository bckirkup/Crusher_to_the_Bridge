"""COVID-DP-ROUTE-DECOMP-02b-v6 orthogonal factorial campaign package."""

from __future__ import annotations

CAMPAIGN_ID = "COVID-DP-ROUTE-DECOMP-02b-v6"
PRIMARY_THETAS: tuple[float, ...] = (3160.0, 5620.0)
FACTORIAL_ARMS: tuple[str, ...] = (
    "arm_0_control",
    "arm_1a_subclinical",
    "arm_1b_dp_seam",
    "arm_2_ct_pcr_tail",
    "arm_3_puhach_corr",
)
SENSITIVITY_ARMS: tuple[str, ...] = (
    "sens_puhach_correlated_bursts",
    "sens_exponential_dose_response",
    "sens_day7_viable_cutoff",
    "sens_zhou_mask_rna",
    "sens_davies_flat_adult_susceptibility",
)
SHARED_PARAMETER_TOKENS: tuple[str, ...] = (
    "subclinical_predicate_mode",
    "dp_pass1_never_swabbed_only",
    "dp_feb19_21_disembarkation",
    "pcr_sensitivity_mode",
    "pcr_ct_coupled",
    "post_day21_rna_clearance_tail",
    "puhach_viable_exponent",
    "within_host_correlation",
)
DP_TO_GM_TRANSFER_MATRIX: dict[str, str] = {
    "arm_0_control": "baseline_reference",
    "arm_1a_subclinical": "ship_agnostic",
    "arm_1b_dp_seam": "dp_specific_seam",
    "arm_2_ct_pcr_tail": "ship_agnostic",
    "arm_3_puhach_corr": "ship_agnostic",
}

__all__ = [
    "CAMPAIGN_ID",
    "PRIMARY_THETAS",
    "FACTORIAL_ARMS",
    "SENSITIVITY_ARMS",
    "SHARED_PARAMETER_TOKENS",
    "DP_TO_GM_TRANSFER_MATRIX",
]

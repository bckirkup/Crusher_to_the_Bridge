"""Constants for the COVID DECOMP-02b arm_2_3 intermediate-theta bracket."""

CAMPAIGN_ID = "COVID-DP-ROUTE-DECOMP-02B-THETA-BRACKET-01"
ARM_ID = "arm_2_3_agnostic"
STRATUM = "ashore"
INTERIOR_THETAS = (
    1860.0,
    1944.0,
    2032.0,
    2124.0,
    2220.0,
    2320.0,
    2425.0,
    2534.0,
    2648.0,
    2768.0,
    2893.0,
    3024.0,
)
BRACKET_ENDPOINTS = (1780.0, 3160.0)
SEED_START = 20300101
SEEDS_PER_THETA = 160
SEEDS = tuple(range(SEED_START, SEED_START + SEEDS_PER_THETA))
TOTAL_CELLS = len(INTERIOR_THETAS) * SEEDS_PER_THETA
BOOTSTRAP_RESAMPLES = 2000
BOOTSTRAP_SEED = 20261228

ARM_CONTROLS = {
    "pcr_sensitivity_mode": "ct_coupled_probit",
    "pcr_ct_coupled": True,
    "post_day21_rna_clearance_tail": True,
    "puhach_viable_exponent": 0.2403,
    "within_host_correlation": 0.5,
}

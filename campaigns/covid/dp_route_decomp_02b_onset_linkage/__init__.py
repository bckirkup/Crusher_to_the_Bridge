"""Constants for the paired COVID onset-record linkage instrumentation rerun."""

CAMPAIGN_ID = "COVID-DP-ROUTE-DECOMP-02B-ONSET-LINKAGE-01"
ARM_ID = "arm_2_3_agnostic"
STRATUM = "ashore"
INTERIOR_THETAS = (2220.0, 2320.0, 2425.0)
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

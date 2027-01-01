"""Frozen constants for the DECOMP-02b Pass-1/disembarkation ablation."""

CAMPAIGN_ID = "COVID-DP-ROUTE-DECOMP-02B-PASS1-ABLATION-01"
CAMPAIGN_NAME = "covid_dp_route_decomp_02b_pass1_ablation"
PATHOGEN_ID = "sars_cov2_resp"
STRATUM = "ashore"
INTERIOR_THETAS = (2220.0, 2320.0, 2425.0)
SEED_START = 20400101
SEEDS_PER_THETA = 160
SEEDS = tuple(range(SEED_START, SEED_START + SEEDS_PER_THETA))
TOTAL_CELLS = len(INTERIOR_THETAS) * len(SEEDS) * 3

CONTROL_ARM_ID = "arm_2_3_control"
PASS1_ONLY_ARM_ID = "arm_2_3_pass1_only"
PASS1_DISEMBARK_ARM_ID = "arm_2_3_pass1_disembark"
ARM_IDS = (CONTROL_ARM_ID, PASS1_ONLY_ARM_ID, PASS1_DISEMBARK_ARM_ID)

ARM_2_3_CONTROLS = {
    "subclinical_predicate_mode": "legacy",
    "pcr_sensitivity_mode": "ct_coupled_probit",
    "pcr_ct_coupled": True,
    "post_day21_rna_clearance_tail": True,
    "puhach_viable_exponent": 0.2403,
    "within_host_correlation": 0.5,
}
PASS1_ONLY_CONTROLS = {
    **ARM_2_3_CONTROLS,
    "dp_pass1_never_swabbed_only": True,
}
PASS1_DISEMBARK_CONTROLS = {
    **PASS1_ONLY_CONTROLS,
    "dp_feb19_21_disembarkation": True,
}
ARM_CONTROLS = {
    CONTROL_ARM_ID: ARM_2_3_CONTROLS,
    PASS1_ONLY_ARM_ID: PASS1_ONLY_CONTROLS,
    PASS1_DISEMBARK_ARM_ID: PASS1_DISEMBARK_CONTROLS,
}
# The frozen legacy triage baseline is injected internally by the runner and
# deliberately remains absent from executable campaign argv, where any
# Arm-1a triage token is forbidden.
NON_SERIALIZED_FROZEN_CONTROL_TOKENS = ("subclinical_predicate_mode",)
EXPECTED_ARM_ECHO = {
    CONTROL_ARM_ID: {
        "subclinical_predicate_mode": "legacy",
        "dp_pass1_never_swabbed_only": False,
        "dp_feb19_21_disembarkation": False,
        **ARM_2_3_CONTROLS,
    },
    PASS1_ONLY_ARM_ID: {
        "subclinical_predicate_mode": "legacy",
        "dp_pass1_never_swabbed_only": True,
        "dp_feb19_21_disembarkation": False,
        **ARM_2_3_CONTROLS,
    },
    PASS1_DISEMBARK_ARM_ID: {
        "subclinical_predicate_mode": "legacy",
        "dp_pass1_never_swabbed_only": True,
        "dp_feb19_21_disembarkation": True,
        **ARM_2_3_CONTROLS,
    },
}
TRANSFER_CLASSES = {
    CONTROL_ARM_ID: "ship_agnostic",
    PASS1_ONLY_ARM_ID: "dp_specific_seam",
    PASS1_DISEMBARK_ARM_ID: "dp_specific_seam",
}
TRANSFER_CLASS_PASS = {
    CONTROL_ARM_ID: True,
    PASS1_ONLY_ARM_ID: False,
    PASS1_DISEMBARK_ARM_ID: False,
}

CANARY_BLOCK = "arm_2_3_pass1_only_t2320_ashore"
CANARY_SEEDS = SEEDS[:20]
CONTRASTS = (
    ("pass1_only_vs_control", PASS1_ONLY_ARM_ID, CONTROL_ARM_ID),
    ("pass1_disembark_vs_pass1_only", PASS1_DISEMBARK_ARM_ID, PASS1_ONLY_ARM_ID),
    ("pass1_disembark_vs_control", PASS1_DISEMBARK_ARM_ID, CONTROL_ARM_ID),
)
CONTRAST_METRICS = (
    "t4_asymptomatic_share",
    "capture_serial_icc",
    "during_passenger",
    "before_share_lag_0d",
)
HOLM_FAMILY_SIZE = len(CONTRASTS) * len(CONTRAST_METRICS) * len(INTERIOR_THETAS)
BOOTSTRAP_RESAMPLES = 2000
BOOTSTRAP_SEED = 20261228

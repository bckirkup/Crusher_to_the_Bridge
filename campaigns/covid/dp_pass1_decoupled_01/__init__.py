"""Frozen constants for the decoupled Diamond Princess Pass-1 mechanism contrast."""

CAMPAIGN_ID = "COVID-DP-PASS1-DECOUPLED-01"
CAMPAIGN_NAME = "covid_dp_pass1_decoupled_01"
CONTROL_CAMPAIGN_ID = "COVID-DP-ROUTE-DECOMP-02B-ONSET-LINKAGE-01"
CONTROL_ARM_ID = "arm_2_3_agnostic"
CONTROL_S3_PREFIX = "campaign/covid_dp_route_decomp_02b_onset_linkage/"
CONTROL_SOURCE_SHA = "47facb34e498c0ecfde939ec1a6c97cd9f03cb8e"
CONTROL_IMAGE_DIGEST = "sha256:6ff5cff476b2ccdd2df30108191bd489f55745fe9207aed0669458b05e3ecabc"
CONTROL_ENGINE_TREE_SHA256 = "2e62cff1ef15d54ad72d69dba1c15f33cb70a386f3f6227a63b2f6401e73aeff"

RETEST_DEFERRAL_ARM_ID = "arm_2_3_pass1_retest_deferral"
CREW_EXCLUSION_ARM_ID = "arm_2_3_pass1_crew_exclusion"
TREATMENT_ARM_IDS = (RETEST_DEFERRAL_ARM_ID, CREW_EXCLUSION_ARM_ID)
ARM_IDS = (*TREATMENT_ARM_IDS, CONTROL_ARM_ID)

STRATUM = "ashore"
INTERIOR_THETAS = (2220.0, 2320.0, 2425.0)
SEED_START = 20300101
SEEDS_PER_THETA = 160
SEEDS = tuple(range(SEED_START, SEED_START + SEEDS_PER_THETA))
PRODUCTION_CELLS_PER_ARM = len(INTERIOR_THETAS) * SEEDS_PER_THETA
CANARY_THETA = 2425.0
CANARY_SIZE = 20
CANARY_SEEDS = SEEDS[:CANARY_SIZE]
OPERATIONAL_CANARY_INDEX = 20
OPERATIONAL_CANARY_SEED = SEEDS[OPERATIONAL_CANARY_INDEX]

ARM_2_3_CONTROLS = {
    "subclinical_predicate_mode": "legacy",
    "pcr_sensitivity_mode": "ct_coupled_probit",
    "pcr_ct_coupled": True,
    "post_day21_rna_clearance_tail": True,
    "puhach_viable_exponent": 0.2403,
    "within_host_correlation": 0.5,
}
RETEST_DEFERRAL_TOKEN = "dp_pass1_retest_deferral_only"
CREW_EXCLUSION_TOKEN = "dp_pass1_crew_tier_exclusion_only"
LEGACY_COMPOSITE_TOKEN = "dp_pass1_never_swabbed_only"
ARM_MECHANISM_TOKENS = {
    RETEST_DEFERRAL_ARM_ID: RETEST_DEFERRAL_TOKEN,
    CREW_EXCLUSION_ARM_ID: CREW_EXCLUSION_TOKEN,
}
ARM_CONTROLS = {
    RETEST_DEFERRAL_ARM_ID: {**ARM_2_3_CONTROLS, RETEST_DEFERRAL_TOKEN: True},
    CREW_EXCLUSION_ARM_ID: {**ARM_2_3_CONTROLS, CREW_EXCLUSION_TOKEN: True},
}
FORBIDDEN_TREATMENT_OVERRIDES = (
    LEGACY_COMPOSITE_TOKEN,
    "subclinical_predicate_mode",
    "dp_feb19_21_disembarkation",
)

# Archived control measurements supplied by the canonical onset-linkage readout.
CONTROL_MEASURED = {
    "2220": {
        "capture_founder_median": 0.7579649389842193,
        "capture_founder_pooled": 0.7532762416293035,
        "t4_founder_median": 0.42908977814638194,
        "t4_founder_pooled": 0.4262892239337461,
    },
    "2320": {
        "capture_founder_median": 0.7552380952380953,
        "capture_founder_pooled": 0.7533136408392032,
        "t4_founder_median": 0.42545871559633025,
        "t4_founder_pooled": 0.4260894855271013,
    },
    "2425": {
        "capture_founder_median": 0.7548224182757473,
        "capture_founder_pooled": 0.7448301590022283,
        "t4_founder_median": 0.42922904151966856,
        "t4_founder_pooled": 0.4286311962606036,
    },
}
T4_TARGET_RANGE = (0.44, 0.50)
CAPTURE_SERIAL_FLOOR = 0.67

BASE_EXPECTED_ECHO = {
    "subclinical_predicate_mode": "legacy",
    LEGACY_COMPOSITE_TOKEN: False,
    RETEST_DEFERRAL_TOKEN: False,
    CREW_EXCLUSION_TOKEN: False,
    "dp_feb19_21_disembarkation": False,
    **ARM_2_3_CONTROLS,
}
EXPECTED_ARM_ECHO = {
    RETEST_DEFERRAL_ARM_ID: {**BASE_EXPECTED_ECHO, RETEST_DEFERRAL_TOKEN: True},
    CREW_EXCLUSION_ARM_ID: {**BASE_EXPECTED_ECHO, CREW_EXCLUSION_TOKEN: True},
}
TRANSFER_CLASSES = {
    RETEST_DEFERRAL_ARM_ID: "dp_specific_seam",
    CREW_EXCLUSION_ARM_ID: "dp_specific_seam",
}
TRANSFER_CLASS_PASS = {
    RETEST_DEFERRAL_ARM_ID: False,
    CREW_EXCLUSION_ARM_ID: False,
}
CONTRAST_METRICS = ("t4_asymptomatic_share", "capture_serial_icc")
HOLM_FAMILY_SIZE = len(TREATMENT_ARM_IDS) * len(CONTRAST_METRICS) * len(INTERIOR_THETAS)
BOOTSTRAP_RESAMPLES = 10000
BOOTSTRAP_SEED_BASE = 20300101
PERMUTATION_SEED = 20200701

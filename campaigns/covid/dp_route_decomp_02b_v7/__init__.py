"""COVID-DP-ROUTE-DECOMP-02b-v7 ship-agnostic combination factorial campaign package."""

from __future__ import annotations

CAMPAIGN_ID = "COVID-DP-ROUTE-DECOMP-02b-v7"
THETA_LATTICE: tuple[float, ...] = (1000.0, 1780.0, 3160.0, 5620.0, 10000.0)

ARMS: tuple[str, ...] = (
    "arm_0_control",
    "arm_1a_subclinical",
    "arm_2_ct_pcr_tail",
    "arm_3_puhach_corr",
    "arm_2_3_agnostic",
    "arm_1a_2_3_agnostic",
    "arm_1a_1b_2_3_full",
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
    "arm_2_ct_pcr_tail": "ship_agnostic",
    "arm_3_puhach_corr": "ship_agnostic",
    "arm_2_3_agnostic": "ship_agnostic",
    "arm_1a_2_3_agnostic": "ship_agnostic",
    "arm_1a_1b_2_3_full": "dp_specific_seam",
}

SEED_RANGES_BY_THETA: dict[str, tuple[int, int]] = {
    "1000": (20200701, 20200780),
    "1780": (20200801, 20200880),
    "3160": (20200901, 20200980),
    "5620": (20201001, 20201080),
    "10000": (20201101, 20201180),
}

SEEDS_PER_BLOCK = 80

# Exact pre-registered pruned schedule: (arm_id, theta, stratum) -> 20 blocks x 80 seeds = 1,600 cells.
# Zero-founder 3160 blocks on arm_0_control and arm_1a_subclinical are pruned.
ARM_SCHEDULE: tuple[tuple[str, float, str], ...] = (
    # arm_0_control: ashore at {5620, 10000} (160 cells)
    ("arm_0_control", 5620.0, "ashore"),
    ("arm_0_control", 10000.0, "ashore"),
    # arm_1a_subclinical: ashore at {5620, 10000} (160 cells)
    ("arm_1a_subclinical", 5620.0, "ashore"),
    ("arm_1a_subclinical", 10000.0, "ashore"),
    # arm_2_ct_pcr_tail: ashore at {5620, 10000} (160 cells)
    ("arm_2_ct_pcr_tail", 5620.0, "ashore"),
    ("arm_2_ct_pcr_tail", 10000.0, "ashore"),
    # arm_3_puhach_corr: ashore at {1000, 1780, 3160} (240 cells)
    ("arm_3_puhach_corr", 1000.0, "ashore"),
    ("arm_3_puhach_corr", 1780.0, "ashore"),
    ("arm_3_puhach_corr", 3160.0, "ashore"),
    # arm_2_3_agnostic: ashore at {1000, 1780, 3160} (240 cells)
    ("arm_2_3_agnostic", 1000.0, "ashore"),
    ("arm_2_3_agnostic", 1780.0, "ashore"),
    ("arm_2_3_agnostic", 3160.0, "ashore"),
    # arm_1a_2_3_agnostic: ashore at {1000, 1780, 3160} + targeted paired aboard at {1780, 3160} (400 cells)
    ("arm_1a_2_3_agnostic", 1000.0, "ashore"),
    ("arm_1a_2_3_agnostic", 1780.0, "ashore"),
    ("arm_1a_2_3_agnostic", 1780.0, "aboard"),
    ("arm_1a_2_3_agnostic", 3160.0, "ashore"),
    ("arm_1a_2_3_agnostic", 3160.0, "aboard"),
    # arm_1a_1b_2_3_full: ashore at {1000, 1780, 3160} (240 cells)
    ("arm_1a_1b_2_3_full", 1000.0, "ashore"),
    ("arm_1a_1b_2_3_full", 1780.0, "ashore"),
    ("arm_1a_1b_2_3_full", 3160.0, "ashore"),
)

ARM_DEFAULT_CONTROLS: dict[str, dict[str, object]] = {
    "arm_0_control": {},
    "arm_1a_subclinical": {
        "subclinical_predicate_mode": "clinical_only",
    },
    "arm_2_ct_pcr_tail": {
        "pcr_sensitivity_mode": "ct_coupled_probit",
        "pcr_ct_coupled": True,
        "post_day21_rna_clearance_tail": True,
    },
    "arm_3_puhach_corr": {
        "puhach_viable_exponent": 0.2403,
        "within_host_correlation": 0.5,
    },
    "arm_2_3_agnostic": {
        "pcr_sensitivity_mode": "ct_coupled_probit",
        "pcr_ct_coupled": True,
        "post_day21_rna_clearance_tail": True,
        "puhach_viable_exponent": 0.2403,
        "within_host_correlation": 0.5,
    },
    "arm_1a_2_3_agnostic": {
        "subclinical_predicate_mode": "clinical_only",
        "pcr_sensitivity_mode": "ct_coupled_probit",
        "pcr_ct_coupled": True,
        "post_day21_rna_clearance_tail": True,
        "puhach_viable_exponent": 0.2403,
        "within_host_correlation": 0.5,
    },
    "arm_1a_1b_2_3_full": {
        "subclinical_predicate_mode": "clinical_only",
        "dp_pass1_never_swabbed_only": True,
        "dp_feb19_21_disembarkation": True,
        "pcr_sensitivity_mode": "ct_coupled_probit",
        "pcr_ct_coupled": True,
        "post_day21_rna_clearance_tail": True,
        "puhach_viable_exponent": 0.2403,
        "within_host_correlation": 0.5,
    },
}

# Primary pre-registered paired-CRN factorial attribution contrasts (Holm m=6 preserved):
# (contrast_id, treatment_arm, reference_arm, thetas, stratum)
FACTORIAL_ATTRIBUTION_CONTRASTS: tuple[tuple[str, str, str, tuple[float, ...], str], ...] = (
    ("arm_1a_vs_arm_0", "arm_1a_subclinical", "arm_0_control", (5620.0, 10000.0), "ashore"),
    ("arm_2_vs_arm_0", "arm_2_ct_pcr_tail", "arm_0_control", (5620.0, 10000.0), "ashore"),
    ("arm_2_3_vs_arm_3", "arm_2_3_agnostic", "arm_3_puhach_corr", (1000.0, 1780.0, 3160.0), "ashore"),
    ("arm_1a_2_3_vs_arm_2_3", "arm_1a_2_3_agnostic", "arm_2_3_agnostic", (1000.0, 1780.0, 3160.0), "ashore"),
    ("arm_1a_2_3_vs_arm_3", "arm_1a_2_3_agnostic", "arm_3_puhach_corr", (1000.0, 1780.0, 3160.0), "ashore"),
    ("arm_1a_1b_2_3_vs_arm_1a_2_3", "arm_1a_1b_2_3_full", "arm_1a_2_3_agnostic", (1000.0, 1780.0, 3160.0), "ashore"),
)

KAGOSHIMA_PAIRED_CONTRAST_ARM = "arm_1a_2_3_agnostic"
KAGOSHIMA_PAIRED_CONTRAST_THETAS: tuple[float, ...] = (1780.0, 3160.0)

RESERVED_PRIOR_SEED_POOLS: dict[str, frozenset[int]] = {
    "v5": frozenset(range(20200205, 20200225)) | frozenset({20200323}),
    "v6": frozenset(range(20200401, 20200606)),
    "dp_union_04_reserve": frozenset(range(20200225, 20200325)),
    "external_val_02_sealed": frozenset(range(20200205, 20200255)),
}

__all__ = [
    "CAMPAIGN_ID",
    "THETA_LATTICE",
    "ARMS",
    "SHARED_PARAMETER_TOKENS",
    "DP_TO_GM_TRANSFER_MATRIX",
    "SEED_RANGES_BY_THETA",
    "SEEDS_PER_BLOCK",
    "ARM_SCHEDULE",
    "ARM_DEFAULT_CONTROLS",
    "FACTORIAL_ATTRIBUTION_CONTRASTS",
    "KAGOSHIMA_PAIRED_CONTRAST_ARM",
    "KAGOSHIMA_PAIRED_CONTRAST_THETAS",
    "RESERVED_PRIOR_SEED_POOLS",
]

# COVID-DP-ROUTE-DECOMP-02b-v7 Ship-Agnostic Combination Factorial Design

## Overview

- **Campaign ID:** `COVID-DP-ROUTE-DECOMP-02b-v7` (`status: pre_registered_unexecuted`, `campaign_class: exploratory_diagnostic`).
- **Objective:** Evolve cleanly from `DECOMP-02b-v6` to evaluate the single-mechanism and combined **ship-agnostic** candidate arms (`Arm 2+3`, `Arm 1a+2+3`) against clean `Arm 0`, individual components (`Arm 1a`, `Arm 2`, `Arm 3`), and the DP-specific seam full stack (`Arm 1a+1b+2+3`) across a shifted five-rung `theta` lattice (`{1000, 1780, 3160, 5620, 10000}`) using the statistically optimal **20 pruned blocks × `n = 80` fresh disjoint biology seeds = 1,600 cells** design (pruning the two zero-founder `3160` blocks `arm_0_control_t3160_ashore` and `arm_1a_subclinical_t3160_ashore`).
- **Protocol Binding:** `protocols_path = "data/config/protocols_covid_dp_dedicated.json"`, `scheduled_protocol_id = "SOP-017-DEDDEPT"`.
- **Total Cell Budget:** **1,600 cells** across **20 pruned blocks** (`80` seeds/block; `400` unique fresh biology seeds total, strict CRN pairing within each `theta` rung):
  - `theta = 1000.0`: `20200701..20200780` (`n = 80`)
  - `theta = 1780.0`: `20200801..20200880` (`n = 80`)
  - `theta = 3160.0`: `20200901..20200980` (`n = 80`)
  - `theta = 5620.0`: `20201001..20201080` (`n = 80`)
  - `theta = 10000.0`: `20201101..20201180` (`n = 80`)
- **Zero Seed Overlap:** Programmatically verified disjoint from `v5` (`20200205..20200224`, `20200323`), `v6` (`20200401..20200605`), `DP-UNION-04` reserve (`20200225..20200324`), and sealed `GM-BLIND-VAL-02` (`20200205..20200254`).

## 7 Arms, Pruned 20-Block Schedule & Pre-Registered `DP -> GM` Transfer Matrix

All parameter tokens are strictly drawn from the 8 pre-registered Grade-A/B tokens in `docs/parameter_provenance_register.md` (lines 1088–1095); zero new tuning knobs are introduced.

| Arm ID | Active Pre-Registered Tokens | Scheduled Thetas & Strata | Blocks / Cells | `DP -> GM` Transfer |
|---|---|---|---|---|
| `arm_0_control` | *(baseline defaults)* | `ashore`: `{5620, 10000}` | `2` / `160` | `baseline_reference` (`false`) |
| `arm_1a_subclinical` | `subclinical_predicate_mode="clinical_only"` | `ashore`: `{5620, 10000}` | `2` / `160` | `ship_agnostic` (`true`) |
| `arm_2_ct_pcr_tail` | `pcr_sensitivity_mode="ct_coupled_probit"`, `pcr_ct_coupled=true`, `post_day21_rna_clearance_tail=true` | `ashore`: `{5620, 10000}` | `2` / `160` | `ship_agnostic` (`true`) |
| `arm_3_puhach_corr` | `puhach_viable_exponent=0.2403`, `within_host_correlation=0.5` | `ashore`: `{1000, 1780, 3160}` | `3` / `240` | `ship_agnostic` (`true`) |
| `arm_2_3_agnostic` | Arm 2 + Arm 3 tokens | `ashore`: `{1000, 1780, 3160}` | `3` / `240` | `ship_agnostic` (`true`) |
| `arm_1a_2_3_agnostic` | Arm 1a + Arm 2 + Arm 3 tokens (full ship-agnostic candidate) | `ashore`: `{1000, 1780, 3160}` + paired `aboard`: `{1780, 3160}` | `5` / `400` | `ship_agnostic` (`true`) |
| `arm_1a_1b_2_3_full` | Arm 1a + Arm 1b (`dp_pass1_never_swabbed_only=true`, `dp_feb19_21_disembarkation=true`) + Arm 2 + Arm 3 | `ashore`: `{1000, 1780, 3160}` | `3` / `240` | `dp_specific_seam` (`false`) |
| **Total** | | *(pruned `arm_0_control_t3160_ashore`, `arm_1a_subclinical_t3160_ashore`)* | **20** / **1,600** | |

## Governance & `ADV-048` Seed-Cap Waiver

- **Explicit PI Authorization (`ADV-048` Waiver):** `n = 80` fresh disjoint biology seeds per block (**1,600 cells** total across **20 pruned blocks**, `400` unique biology seeds) was explicitly authorized by the Principal Investigator (`bckirkup`, `2026-12-27`) to supersede the default `ADV-048` 24-seed per-block cap for statistically optimal AWS factorial attribution under Holm-Bonferroni FWER control (`m = 6`).
- **Preserved Firewall & Provenance Invariants:** Under this waiver, `gm_blind_val_02` remains strictly sealed, `covid.H5` and `covid.T3` remain strictly blocked/unscored, `theta_selection_performed` remains `false`, and all 8 parameter tokens remain strictly Grade-A/B pre-registered (`design.json -> governance.adv048_waiver`).

## Paired-CRN Factorial Attribution Contrasts, Tier 1 Power & Inference Hierarchy

Strict Common Random Numbers (CRN) pairing within each `theta` rung separates primary confirmatory attribution from secondary effect-magnitude sensitivity while preserving the pre-registered Holm-Bonferroni family size (`m = 6` for factorial attribution contrasts, `m = 2` for targeted Kagoshima contrasts) even on single-theta subsets or incomplete data (unscheduled/unavailable hypotheses count as non-rejections without emitting invented raw p-values):

- **Primary Inference (Bound to Tier 1 Binomial Power + Holm-Bonferroni):** Exact two-sided binomial sign test (`two_sided_sign_test`, `p0 = 0.5`) on shared-seed paired CRN differences, matching Tier 1 `validate_preregistered_power` 1:1 with Holm-Bonferroni FWER control (`alpha = 0.05`, preserved family size `m = 6` for factorial contrasts and `m = 2` for Kagoshima):
  - Single-theta factorial attribution (`n = 80`, `p1 = 0.70`, `m = 6`): exact power `80.46%`.
  - Two-theta pooled factorial attribution (`n = 160`, `p1 = 0.65`, `m = 6`): exact power `85.91%`.
  - Three-theta pooled factorial attribution (`n = 240`, `p1 = 0.62`, `m = 6`): exact power `86.49%`.
  - Kagoshima paired CRN single-theta (`n = 80`, `p1 = 0.70`, `m = 2`): exact power `90.84%`.
  - Kagoshima paired CRN two-theta pooled (`n = 160`, `p1 = 0.65`, `m = 2`): exact power `94.11%`.
- **Secondary / Effect-Magnitude Sensitivity Inference:** Exact/Monte Carlo paired sign-flip permutation test on mean paired CRN differences (`observed_mean_delta`, `observed_median_delta`), reported alongside the primary sign test with its own Holm-Bonferroni sensitivity adjustment at the same preserved family size (`m = 6` / `m = 2`).

1. `arm_1a_vs_arm_0`: `arm_1a_subclinical` vs `arm_0_control` (`ashore`) at `{5620, 10000}` (`n = 80`/theta, `n = 160` pooled).
2. `arm_2_vs_arm_0`: `arm_2_ct_pcr_tail` vs `arm_0_control` (`ashore`) at `{5620, 10000}` (`n = 80`/theta, `n = 160` pooled).
3. `arm_2_3_vs_arm_3`: `arm_2_3_agnostic` vs `arm_3_puhach_corr` (`ashore`) at `{1000, 1780, 3160}` (`n = 80`/theta, `n = 240` pooled).
4. `arm_1a_2_3_vs_arm_2_3`: `arm_1a_2_3_agnostic` vs `arm_2_3_agnostic` (`ashore`) at `{1000, 1780, 3160}` (`n = 80`/theta, `n = 240` pooled).
5. `arm_1a_2_3_vs_arm_3`: `arm_1a_2_3_agnostic` vs `arm_3_puhach_corr` (`ashore`) at `{1000, 1780, 3160}` (`n = 80`/theta, `n = 240` pooled).
6. `arm_1a_1b_2_3_vs_arm_1a_2_3`: `arm_1a_1b_2_3_full` vs `arm_1a_2_3_agnostic` (`ashore`) at `{1000, 1780, 3160}` (`n = 80`/theta, `n = 240` pooled).
7. **Targeted Kagoshima paired contrast:** `aboard` vs `ashore` on `arm_1a_2_3_agnostic` at `{1780, 3160}` (`n = 80`/theta, `n = 160` pooled; identical seeds `20200801..20200880` and `20200901..20200980` across strata).

## Frozen Thresholds (Zero Goalpost Shifts) & Cycle 8 Firewall Locks

Verified programmatically by `validator.py` against `picard_framework/runs/covid_dp_union_04_design.json`:
- `capture_serial_icc >= 0.67`, `during_passenger in [150, 350]` (Days 16–30), `before_share in [0.073, 0.273]` (`lag_0d` primary), `ignition_mass = 50` by `day_max = 9`, `crew_exemption_window in [0.20, 0.30]`, `founder_min_cells >= 20`.
- `T4` strictly Day-31 Mizumoto `[0.44, 0.50]` (`through_day <= 31`, Day-34 `crew_wave` strictly excluded).
- `gm_blind_val_02_sealed: true`, `covid.H5` and `covid.T3` strictly forbidden/unscored, `theta_selection_performed: false`, live `ADV-123` telemetry required on every cell.


## Execution status addendum (2026-12-28)

The frozen campaign was executed after the manifest was written. This addendum records post-execution state only and does not amend the pre-registered design, thresholds, seed plan, or inference hierarchy.

- Frozen source commit: `cd570e9a6a7ff4a9418b0e1b2b2065890ce0f6ac`.
- Immutable image digest: `sha256:089dee73cdc5e36ff43c81f93930519d198adcb1297e17b18296aba6f0335782`.
- Built `/etc/crusher_engine_tree_sha256`: `077a28056957c6bbde6d5d5b7547a699687988d5a1c85e5e6b772f1fe68a4215`.
- AWS execution: `1600/1600` coordinate artifacts, zero missing/failed children, zero retry attempts, and exact provenance parity on `1600/1600` artifacts.
- Canonical receipts: `receipts/full_readout_1600.json`, `receipts/validator_post_execution.json`, `receipts/batch_execution_manifest.json`, `receipts/provenance_audit_1600.json`, and `receipts/firewall_immutability_locks.json`.
- Canonical execution ledger: `docs/ledger/STEP3-COVID-DECOMP-V7-EXECUTION-01.md`.
- Measured decision: `0/20` blocks admissible; no theta selection, promotion, `DP-UNION-04`, `covid.H5`/`covid.T3` scoring, or *Greg Mortimer* execution occurred.

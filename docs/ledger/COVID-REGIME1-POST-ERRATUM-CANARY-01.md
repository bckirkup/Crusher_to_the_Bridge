# COVID-REGIME1-POST-ERRATUM-CANARY-01
**Date:** 2026-12-30
**Commit:** dbc29618ee07b5ba17cefbc398b77d53071a97fb
**Pathogens:** sars_cov2_resp
**Status:** measured
**Measured at:** 88b72891d18595e7b36b47d77216253af6f25504

Measured fresh execution of the bounded post-erratum pre-production canary sequence for `covid_regime1_exploratory_v1`. This is not a production fan-out, theta selection, parameter fit, certification, or held-out-anchor score. No `crusher_labs/`, `engines/`, or `data/` files were edited.

## Verdict

**The fresh post-erratum operational and 20-cell scientific canaries pass their canonical receipts; production fan-out remains unauthorized.** The exact corrected `diamond_princess` post-erratum image executed under AWS Batch, all 20 canonical artifacts are full-duration and nondegenerate, realized-platform evidence matches the corrected declaration on `20/20` cells, scalar controls resolved, and zero infrastructure failures were classified. The scientific cohort-median pre-Day-16 attack-rate proxy is `0.1542710859606575 <= 0.25`; maximum and upper-tail fields are diagnostics only. No pre-production blocker was measured in this bounded sequence.

## Frozen execution provenance

- Frozen source revision at preflight: clean `origin/main` `dbc29618ee07b5ba17cefbc398b77d53071a97fb`.
- Immutable image: `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:130ebdbb7157ab452c010f81a0154a3b8022cff81bdffa284f85b3a2224ee657`.
- Engine/source SHA inside image: `88b72891d18595e7b36b47d77216253af6f25504`.
- Runtime tree SHA-256: `b673b665306051d50947fbd2c998d4456729d1807dbc2c161f29d483956f5415`.
- Frozen design SHA-256 measured by the validator: `61a3918b3b7890c1502c3c746df90cec882fbbe684de2f6b5ba12f3775dc2c90`.
- AWS account `994254241749`, region `us-east-1`, queue `picard-campaign-queue`, bucket `crusherbucket-994254241749-us-east-1-an`, fresh prefix `campaign/covid_regime1_exploratory_v1_platform_erratum_20261230/`.
- Canonical block/cohort: `c3_bridge_empirical_t2320`, first 20 seeds `20600101`–`20600120`.
- Canonical block args hash: `0d96ad8123458104a743420b3823acd999e6fd01bd986a47f6eb2bda930e0acb`.
- Legacy prefix `campaign/covid_regime1_exploratory_v1/` was neither read for completion nor written.

## Preflight and canary execution

The campaign design rendered exactly 12 blocks, 1,200 production cells, and 840 epochs. Representative digest-only dry-run jobdef rendering passed the launch gate for `c3_bridge_empirical_t2320`, `c1_disembark_on_t2320`, and `c2_vent_oa02_balc4_t2320`, used the immutable digest rather than a bare tag, and rendered the fresh post-erratum S3 prefix. The fresh prefix was empty before the operational canary.

AWS submissions through `scripts/campaign submit`:

| Stage | Job definition revision | AWS Batch job ID | Final status |
|---|---:|---|---|
| operational canary | 3 | `65758dad-9387-494f-8073-080c76c509e9` | SUCCEEDED |
| scientific canary | 4 | parent `e38d55d1-bd5b-48d4-9dc0-ed04b7c99b15`; children `:0`–`:19` | 20/20 SUCCEEDED |

The operational canary succeeded in one 383.423-second attempt with classification `1 ok` and zero Spot reclaim, OOM, timeout, or other failure. The scientific array had 20/20 attempts classified `ok`, likewise with zero failures. Scientific child index 0 completed in 0.983 seconds by same-key completion-marker reuse of the operational artifact under the same fresh namespace and pinned provenance; children `:1` through `:19` newly executed with mean duration 434.874 seconds. The parent-array submit-to-last-child-stop wall clock was 1,155.749 seconds including Spot capacity startup. The artifacts total 165,299,230 bytes across exactly 20 objects.

Machine evidence:

- `campaigns/covid/regime1_exploratory_v1/receipts/operational_canary_validation_platform_erratum_20261230.json`
- `campaigns/covid/regime1_exploratory_v1/receipts/scientific_canary_validation_platform_erratum_20261230.json`
- `campaigns/covid/regime1_exploratory_v1/receipts/batch_execution_manifest_platform_erratum_20261230.json`
- `campaigns/covid/regime1_exploratory_v1/receipts/scientific_cohort_summary_platform_erratum_20261230.json`
- `campaigns/covid/regime1_exploratory_v1/receipts/operational_failure_classification_platform_erratum_20261230.json`
- `campaigns/covid/regime1_exploratory_v1/receipts/scientific_failure_classification_platform_erratum_20261230.json`
- `docs/covid/covid_regime1_exploratory_v1_platform_erratum_canary_readout.md`

## Measured validation outcome

`operational_canary_validation_platform_erratum_20261230.json` reports `valid: true`, `errors: []`, one cell, full 840 one-hour epochs, pre-Day-16 attack-rate proxy `0.10051199137698734`, and exact contract/provenance matches.

`scientific_canary_validation_platform_erratum_20261230.json` reports:

- `valid: true`, `errors: []`;
- `cells_present: 20`, exact frozen first-20 cohort, no missing, invalid, duplicate, or extra valid cells;
- `canary_cells_validated: 20`, `canary_nondegenerate: true`;
- `20/20` full-duration cells and `20/20` saturation-evidence cells;
- cohort median pre-Day-16 attack-rate proxy `0.1542710859606575 <= 0.25`;
- diagnostic maximum `0.2783616275936405`, diagnostic upper-tail count `2`, and diagnostic upper-tail seeds `[20600112, 20600117]`;
- exact image/source/tree/queue/prefix pins.

Across the cohort the pre-Day-16 proxy had min/median/mean/max `0.000269 / 0.154271 / 0.146888 / 0.278362`; every cell had nonzero `infections_total` and nonzero aboard-window acquisitions. Witness realization was uniform on `20/20` cells for `diamond_princess` platform evidence, empirical occupancy mode/profile, active age-gated rhythm, active CAREGIVER-01 (`mode=on`, tending enabled), exact emission and syndromic/PCR scalar controls, configured and verified Kagoshima stratification, inherited C3 ventilation (`balcony_ach=4.0`, no global OA override), and common-mode disembarkation milestones `{16,25,28}`.

## Timing and cost inference

Measured timing is separated from estimate in the readout. The measured mean duration of the 19 newly executed scientific cells is 434.874 seconds. Inference from that mean gives 144.958 cell-hours for 1,200 production cells and an ideal 67.9-minute compute floor at the estimated maximum effective concurrency of 128 memory-binpacked cells. A practical planning ETA is roughly 80–120 minutes after allowing for the measured cold-start overhead, per-array orchestration, whole-instance underutilization, and possible Spot retries. Ideal compute cost is estimated at `$5.07–$8.57` Spot-average or `$12.32–$14.88` on-demand-equivalent before retry/underutilization overhead. These are estimates, not AWS-metered costs or guarantees.

## Governance invariants

No production array or full sweep was submitted. `execution_lock.production_fanout_authorized` remains `false`. `crusher_labs/config.yaml` was not modified. No sealed or held-out anchor — including `covid.H5` or either *Greg Mortimer* blind-validation campaign — was accessed, scored, fitted, or otherwise touched. No engine/campaign-code repair is bundled with this measurement.

## Interpretation and next decision

The measured result is a **passing pre-production canary receipt**, not a 1,200-cell scientific verdict. It establishes that the corrected post-erratum image, fresh artifact namespace, AWS Batch execution chain, scalar transport, artifact schema, witness chain, nondegeneracy validation, failure classification, and canonical receipt emission are operational for the measured canary cells. It does not itself authorize production.

The upper-tail seeds remain diagnostics under the frozen cohort-median contract. Whether their moderate `.25`-to-`.50` pre-Day-16 attack rates reflect stochastic tail behavior, regime structure, founder/seed structure, or an engine defect remains a hypothesis not resolved by this canary. If upper-tail frequency is itself a production concern, it requires its own explicit pre-registered objective; the repaired median gate deliberately does not encode one.

The single open decision is whether a human authorizes the separately bounded production fan-out decision process for the 1,200-cell design, with `execution_lock.production_fanout_authorized` still false until that authorization. No production submission is licensed by this ledger entry.

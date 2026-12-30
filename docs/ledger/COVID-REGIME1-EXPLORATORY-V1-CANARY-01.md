# COVID-REGIME1-EXPLORATORY-V1-CANARY-01
**Date:** 2026-12-30
**Commit:** 9c83e4150c66355285550f7d3262f71564420ed3
**Pathogens:** sars_cov2_resp
**Status:** measured
**Measured at:** d48b5a224b5dc46a4136f7c6ddc521a7c31e1c26

Measured execution of the frozen pre-production canary sequence for `covid_regime1_exploratory_v1`. This is not a production fan-out, theta selection, parameter fit, certification, or held-out-anchor score. No `crusher_labs/`, `engines/`, or `data/` files were edited.

**Supersession note (2026-12-30):** the historical receipt and execution facts below remain unchanged, but the interpretation of the saturation halt is superseded as an estimator/design-contract defect by [`COVID-REGIME1-SATURATION-ESTIMATOR-REPAIR-01`](COVID-REGIME1-SATURATION-ESTIMATOR-REPAIR-01.md). This note does not rewrite what the pre-repair validator measured under its then-coded cohort-max rule.

## Verdict

**Regime 1 exploratory production fan-out is halted because the frozen 20-cell scientific canary failed its saturation gate.** The one-cell operational canary passed, and all 20 scientific-canary children succeeded with exact pinned image/source/tree/Batch provenance, complete full-duration artifacts, correct witness realization, and nondegenerate scientifically active payloads. The halt is scientific rather than infrastructural: the maximum pre-Day-16 attack-rate proxy was `0.2783616275936405`, above the frozen `0.25` ceiling. Because the canonical scientific receipt is `valid: false`, production arrays were not submitted and the 1,200-cell matrix is unmeasured.

## Frozen execution provenance

- Frozen source revision at preflight: clean `origin/main` `9c83e4150c66355285550f7d3262f71564420ed3`.
- Immutable image: `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:dda165a03506c0d799aa84ef1184022c79ba17f8da66eefbc0cccff96daaf090`.
- Engine/source SHA inside image: `d48b5a224b5dc46a4136f7c6ddc521a7c31e1c26`.
- Runtime tree SHA-256: `9f3ffbc2ac63990703b51bd770c34cb081dcbacccc8a5fa2076293cb273329e9`.
- AWS account `994254241749`, region `us-east-1`, queue `picard-campaign-queue`, compute environment `picard-abm-campaign-spot`, bucket `crusherbucket-994254241749-us-east-1-an`, prefix `campaign/covid_regime1_exploratory_v1/`.
- Canonical block/cohort: `c3_bridge_empirical_t2320`, first 20 seeds `20600101`–`20600120`.
- Canonical block args hash: `0d96ad8123458104a743420b3823acd999e6fd01bd986a47f6eb2bda930e0acb`.

## Preflight and canary execution

The campaign design rendered exactly 12 blocks, 1,200 production cells, and 840 epochs. Representative digest-only dry-run jobdef rendering passed the launch gate and used the immutable digest, never a bare tag. The target S3 prefix was empty before the operational canary.

AWS submissions through `scripts/campaign submit`:

| Stage | Job definition revision | AWS Batch job ID | Final status |
|---|---:|---|---|
| operational canary | 1 | `e8a4322b-8ec0-46d8-be83-80eaba3206fe` | SUCCEEDED |
| scientific canary | 2 | parent `4d770e80-023a-4e84-b3fd-d8af603bc054`; children `:0`–`:19` | 20/20 SUCCEEDED |

The operational canary consumed one classified Spot-reclaim retry before a 384.852-second successful attempt. The scientific array had 20/20 attempts classified `ok`, with zero OOM, timeout, Spot-reclaim, or other failures. Scientific child index 0 completed in 1.157 seconds by same-key completion-marker reuse of the operational artifact under the same immutable image/provenance; the other 19 children newly executed with mean duration 455.889 seconds. The artifacts total 165,299,136 bytes across 20 objects.

Machine evidence:

- `campaigns/covid/regime1_exploratory_v1/receipts/operational_canary_validation.json`
- `campaigns/covid/regime1_exploratory_v1/receipts/scientific_canary_validation.json`
- `campaigns/covid/regime1_exploratory_v1/receipts/batch_execution_manifest.json`
- `campaigns/covid/regime1_exploratory_v1/receipts/scientific_cohort_summary.json`
- `campaigns/covid/regime1_exploratory_v1/receipts/operational_failure_classification.json`
- `campaigns/covid/regime1_exploratory_v1/receipts/scientific_failure_classification.json`
- `docs/covid/covid_regime1_exploratory_v1_canary_readout.md`

## Measured validation outcome

`operational_canary_validation.json` reports `valid: true`, `errors: []`, one cell, full 840 one-hour epochs, pre-Day-16 attack-rate proxy `0.10051199137698734`, and exact contract/provenance matches.

`scientific_canary_validation.json` reports:

- `valid: false`;
- sole error `canonical canary saturation burnout: pre-Day-16 AR 0.2783616275936405 > 0.25`;
- `cells_present: 20`, `canary_cells_validated: 20`, exact first-20 canonical cohort, no missing or invalid cells;
- `canary_nondegenerate: true`;
- `20/20` full-duration cells and `20/20` saturation-evidence cells;
- exact image/source/tree/queue/prefix pins.

Two seeds exceeded the frozen ceiling: `20600112` at `0.2743195904` and `20600117` at `0.2783616276`. Across the cohort the pre-Day-16 proxy had min/median/mean/max `0.000269 / 0.154271 / 0.146888 / 0.278362`; every cell had nonzero `infections_total` and nonzero aboard-window acquisitions.

Witness realization was uniform on 20/20 cells for empirical occupancy mode/profile, active age-gated rhythm, active CAREGIVER-01 (`mode=on`, tending enabled), exact emission and syndromic/PCR scalar controls, configured and verified Kagoshima stratification, inherited C3 ventilation (`balcony_ach=4.0`, no global OA override), and common-mode disembarkation milestones `{16,25,28}`.

## Governance invariants

No production array or full sweep was submitted. `crusher_labs/config.yaml` was not modified. No sealed or held-out anchor — including `covid.H5` or either *Greg Mortimer* blind-validation campaign — was accessed, scored, fitted, or otherwise touched. No engine/code repair is bundled with this measurement.

## Interpretation and next decision

The measured result is a **pre-production canary failure**, not a 1,200-cell scientific verdict. It licenses no conclusion about the complete Regime 1 exploratory surface. It does establish that the AWS execution machinery, immutable image pinning, scalar transport, artifact schema, witness chain, nondegeneracy validation, failure classification, and canonical receipt emission are operational for the measured canary cells.

The canary does not establish whether the observed saturation is an engine defect, a design-regime property, or a founder/seed-structure effect. Those remain hypotheses requiring a separate bounded diagnostic decision. The single open decision is how to diagnose or re-freeze the saturation regime before any successor submission. The current campaign may not be production-submitted as-is, and the existing `campaign/covid_regime1_exploratory_v1/` S3 prefix must not be overwritten or mixed with a successor run.

# NORO-REGIME1-POST1646-RECEIPT-CANARY-01
**Date:** 2026-12-30
**Commit:** a5a9e3063140be8d8ae49d8671769ff1c839a888
**Pathogens:** norwalk_gi
**Status:** measured
**Measured at:** a5a9e3063140be8d8ae49d8671769ff1c839a888

Measured pre-production execution of the frozen `noro/regime1_post1646_receipt_diagnostic_v1` diagnostic campaign. This is not a production sweep, confirmatory promotion, certification, parameter fit, target fit, or held-out-anchor score. No `crusher_labs/`, `engines/`, `data/`, workflow, COVID, or campaign-code files were edited.

## Verdict

**The canonical operational and aggregate scientific canaries pass, and no execution/provenance/output-contract pre-production blocker was measured.** The operational receipts are `valid: true` for `1/1` positive, `1/1` null, `5/5` positive array cohort, and `5/5` null array cohort. The aggregate scientific receipt is `valid: true` for exactly `29/29` unique canary artifacts with `errors: []`, `canary_cells_validated: 20`, and `canary_nondegenerate: true`. Production arrays were not submitted; the full 185-cell diagnostic remains unmeasured.

The partial frozen food hard gate does **not** pass: receipt-conditioned posting is `13/24 = 0.541667` versus ceiling `0.5`, maximum hull posting `1.0` versus ceiling `0.625`, food-route share `0.183372` versus floor `0.35`, and secondary fomite+flush share `0.668618` versus ceiling `0.55`. Crew-only leaks, AGE-ineligible reports, and HVAC-food attribution are zero/pass. This is a measured scientific gate outcome, not a proven runtime defect.

## Frozen execution provenance

- Frozen live `origin/main` verified before submission: `a5a9e3063140be8d8ae49d8671769ff1c839a888`.
- Immutable image: `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:aa7005115f6aa51ee169a6061bfba9c35f81e3ab94e1ede74adab1e2078d71be`.
- Engine/source SHA inside image: `4f0e75e467bfa5d5ee07df6568bfe6a38033081c`.
- Runtime tree SHA-256: `c9ad2e7d9edd599ae6180b2f63dd69a18791339af7d338121996f53893a51b56`.
- AWS account `994254241749`, region `us-east-1`, queue `picard-campaign-queue`, compute environment `picard-abm-campaign-spot`, bucket `crusherbucket-994254241749-us-east-1-an`, prefix `campaign/noro_regime1_post1646_receipt_diagnostic_v1/`.
- Job-definition family `picard-noro-regime1-post1646-receipt-diagnostic-v1`, revisions 1–5; every revision uses the immutable digest above.
- Post-pin main changes do not invalidate the pinned norovirus runtime/canary lineage: PR #1653 did not modify this campaign or `deploy/aws/campaign_entrypoint.py`; its launcher changes are additive/stricter validation and its schedule change is additive and unconsumed by the pinned runtime. Executable design/cell/seed-bank files were unchanged between the pinned source SHA and the pin merge.

## Preflight and canary execution

The campaign describe output matched the frozen design: positive `160` plus null `25` = `185` cells, epochs argument `176`. Representative digest-only dry-run rendering used the immutable digest; no bare mutable tag was used. A deliberate non-canary submission probe failed closed before job-definition registration. The launch gate passed each authorized canary submission.

AWS submissions through `scripts/campaign submit`:

| Stage | Block | Jobdef revision | AWS Batch job ID | Final status |
|---|---|---:|---|---|
| operational single | `food_receipt_positive` index 0 | 1 | `93f73992-aa7e-4029-bb1c-5fef49e15c0e` | SUCCEEDED |
| operational single | `food_receipt_null` index 0 | 2 | `b31d7574-7e69-428c-b40c-7f9bce6f9551` | SUCCEEDED |
| operational size-5 array | `food_receipt_positive` | 3 | `cf27533a-6120-40a1-a162-71304a4a6e71` | 5/5 SUCCEEDED |
| operational size-5 array | `food_receipt_null` | 4 | `04447c5a-26b5-4689-8189-980b73b53662` | 5/5 SUCCEEDED |
| scientific size-24 array | `food_receipt_positive` | 5 | `60241c07-4fab-43a1-8083-469e36754d19` | 24/24 SUCCEEDED |

Across the bounded sequence, `36/36` final child jobs succeeded in `36` total attempts. There were zero retries, final failures, Spot reclaims, OOM classifications, timeouts, or other failures. End-to-end elapsed wall clock was `976.029` seconds.

Seven duplicate child submissions exercised deterministic completion-marker reuse as designed: positive size-5 index 0 reused the positive single artifact, null size-5 index 0 reused the null single artifact, and scientific indexes 0–4 reused the first five positive artifacts. Each reuse has exact CloudWatch `SKIP ... already uploaded` evidence and artifact provenance pointing to the earlier executing job. The canonical artifact set is therefore `29` newly executed unique cells, not 36.

## Artifact and witness realization

S3 contains exactly 58 objects under the campaign prefix: 29 compact cell JSONs plus 29 evidence zips, totaling 2,126,416 bytes. There are zero failure-prefix objects and zero unexpected objects. Expected matrix indexes are complete (`missing_indexes: []`, `extra_indexes: []`); exact keys are in the execution manifest.

All 29 artifacts carry the exact pinned image digest, source SHA, runtime tree SHA, queue, compute environment, and Batch provenance. Every evidence zip contains `run_spec.json`, `summary.json`, and `timeseries.json`; every timeseries length equals the artifact epoch count. Reconciliation passed in `29/29`; `day5_cabinmate_or_scored` is `False` in `29/29`; AGE-ineligible reports are zero in `29/29`; VSP §7.3.1 violations are zero in `29/29`. Raw artifact hashes are unique in `29/29`.

The scientific reference cell is exactly 20 independent positive seeds at `expedition_cruise_450`, with canonical-first item-line counts shellfish 7, salad leaf 7, and fresh produce 6. The positive cohort has planner execution, positive receipts, realized lots, provisioned objects, and nonzero food exposures in `24/24` cells; totals are 24 receipts, 24 lots, 2,790 provisioned-lot servings, 13,040 exposures, 753 food infections, and 572 primary food onsets. Null controls have planner execution and unique negative digests in `5/5` cells, with zero positive receipts, lots, exposures, infections, illness, and reports; their all-zero scientific outcomes are designed null behavior rather than improper degeneracy.

## Timing and production ETA inference

Measured positive/null inner wall-clock means by hull are 11.52/5.4 s (`expedition_cruise_450`, positive n=20/null n=1), 84.4/22.0 s (`classic_cruise_1900`), 109.1/35.3 s (`spirit_cruise_3000`), 192.6/55.4 s (`explorer_seas_06`), and 306.7/93.9 s (`mega_cruise_5000`); non-expedition means rest on one canary cell per type. The 29 newly executed cells consumed 0.315333 inner cell-hours and 0.352425 successful Batch slot-hours (11.76% container/upload overhead); seven no-op reuse children consumed 0.002694 slot-hours. Spot-reclaim loss was zero.

Scaling measured per-hull/type means to the frozen 185-cell production design gives an inferred central estimate of 6.555 inner cell-hours or 7.326 successful Batch slot-hours as if fresh. Since 29 unique canary artifacts already exist under the same production prefix, the remaining 156 unique cells are inferred at 6.240 inner cell-hours or 6.974 successful slot-hours. At an assumed effective concurrency of 100, compute-limited remaining wall time is about 4.2 minutes before scaling/reclaim effects, with a practical planning range of 5–20 minutes. Using the repository's reference Spot assumption of `$0.02–$0.04` per vCPU-hour (not a live measured price), direct child-slot cost is about `$0.139–$0.279` remaining or `$0.147–$0.293` fresh, before the memory-packing adjustment documented in the readout. These are inference, not measured production facts; production was not run, so ETA/cost accuracy is unmeasured.

## Governance invariants

`crusher_labs/config.yaml` remains unchanged. No COVID, flu, or Norovirus confirmatory promotion was triggered. No `covid.H5`, *Greg Mortimer*, Isakbaeva Day-5 cabinmate OR, Park surface-gradient comparator, `docs/norovirus/c5_confirmatory_n20_run_summary.csv`, or other held-out anchor was accessed, scored, or used. No target fitting occurred. No production or non-canary array was submitted. No image was built or pushed.

Machine evidence:

- `campaigns/noro/regime1_post1646_receipt_diagnostic_v1/receipts/operational_positive_single_validation.json`
- `campaigns/noro/regime1_post1646_receipt_diagnostic_v1/receipts/operational_null_single_validation.json`
- `campaigns/noro/regime1_post1646_receipt_diagnostic_v1/receipts/operational_positive_array5_validation.json`
- `campaigns/noro/regime1_post1646_receipt_diagnostic_v1/receipts/operational_null_array5_validation.json`
- `campaigns/noro/regime1_post1646_receipt_diagnostic_v1/receipts/scientific_canary_validation.json`
- `campaigns/noro/regime1_post1646_receipt_diagnostic_v1/receipts/scientific_canary_reduction.json`
- `campaigns/noro/regime1_post1646_receipt_diagnostic_v1/receipts/scientific_canary_summary.csv`
- `campaigns/noro/regime1_post1646_receipt_diagnostic_v1/receipts/canary_execution_manifest.json`
- `campaigns/noro/regime1_post1646_receipt_diagnostic_v1/receipts/canary_failure_classification.json`
- `campaigns/noro/regime1_post1646_receipt_diagnostic_v1/receipts/canary_completion_marker_reuse.json`
- `campaigns/noro/regime1_post1646_receipt_diagnostic_v1/receipts/canary_artifact_audit.json`
- `campaigns/noro/regime1_post1646_receipt_diagnostic_v1/receipts/canary_cost_eta_receipt.json`
- `docs/norovirus/regime1_post1646_receipt_diagnostic_v1_canary_readout.md`

## Interpretation and next decision

The measured result licenses execution/provenance/output-contract readiness for the frozen post-#1646 receipt diagnostic and proves that the pinned runtime executes the repaired receipt-positive chain while null controls remain clean. It does not license any scientific conclusion about the full 185-cell surface, any operating-point promotion, or any confirmatory claim. The single open decision is whether the measured partial food-parity gate failure changes the owner's authorization decision for the frozen 185-cell diagnostic production arrays.

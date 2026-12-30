# NORO-REGIME1-EXPLORATORY-CANARY-01

**Date:** 2026-12-30
**Commit:** 9c83e4150c66355285550f7d3262f71564420ed3
**Pathogens:** norwalk_gi
**Status:** measured
**Measured at:** 9c83e4150c66355285550f7d3262f71564420ed3

Measured pre-production execution of the frozen `noro/regime1_exploratory_v1` exploratory campaign. This is not a production sweep, confirmatory promotion, theta lock, certification, parameter fit, or held-out-anchor score. No `crusher_labs/`, `engines/`, `data/`, or workflow files were edited.

## Verdict

**The canonical operational and aggregate scientific canaries pass, and no pre-production blocker was measured.** The operational receipt is `valid: true` for `1/1` cell with `errors: []`; the aggregate scientific receipt is `valid: true` for exactly `44/44` unique canary artifacts with `errors: []`, `canary_cells_validated: 20`, and `canary_nondegenerate: true`. Production arrays were not submitted; the 580-cell matrix remains unmeasured.

## Frozen execution provenance

- Frozen live `origin/main` verified before submission: `9c83e4150c66355285550f7d3262f71564420ed3`.
- Immutable image: `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:dda165a03506c0d799aa84ef1184022c79ba17f8da66eefbc0cccff96daaf090`.
- Engine/source SHA inside image: `d48b5a224b5dc46a4136f7c6ddc521a7c31e1c26`.
- Runtime tree SHA-256: `9f3ffbc2ac63990703b51bd770c34cb081dcbacccc8a5fa2076293cb273329e9`.
- AWS account `994254241749`, region `us-east-1`, queue `picard-campaign-queue`, compute environment `picard-abm-campaign-spot`, bucket `crusherbucket-994254241749-us-east-1-an`, prefix `campaign/noro_regime1_exploratory_v1/`.
- Job-definition family `picard-noro-regime1-exploratory-v1`, revisions 1–7; every revision uses the immutable digest above.

## Preflight and canary execution

The campaign describe output matched the frozen design: block counts `150 + 150 + 100 + 100 + 80 = 580`, epochs argument `176`. Representative digest-only dry-run rendering used the immutable digest; no bare mutable tag was used. The launch gate passed each submission.

AWS submissions through `scripts/campaign submit`:

| Stage | Block | Jobdef revision | AWS Batch job ID | Final status |
|---|---|---:|---|---|
| operational canary | `N1_hand_wash` index 0 | 1 | `2b9454ca-998b-48c8-8b80-e3f6dd5800ff` | SUCCEEDED |
| operational size-5 array | `N1_hand_wash` | 2 | `7f1ac985-fad8-4ab8-bf47-e19ce04288af` | 5/5 SUCCEEDED |
| operational size-5 array | `N1_hw_gi_spec_098` | 3 | `76535dec-21bb-441c-8f8a-5fa48dfb4ee8` | 5/5 SUCCEEDED |
| operational size-5 array | `N2_hw_flush_johnson_hi` | 4 | `97a7705f-b3a8-4ede-bd4e-3aca4c676c99` | 5/5 SUCCEEDED |
| operational size-5 array | `food_only_unconditional` | 5 | `a6e99a0b-020c-41e0-802d-71d1d9d68cf8` | 5/5 SUCCEEDED |
| operational size-5 array | `food_only_receipt_conditioned` | 6 | `03085d01-8398-4527-b0fb-e5a4d39dbc8d` | 5/5 SUCCEEDED |
| scientific size-24 array | `N1_hand_wash` | 7 | `8e664690-795c-4d59-bf36-d43a2dda71cf` | 24/24 SUCCEEDED |

The operational child was classified `ok` on its only attempt. Across declared arrays, 49/49 final children succeeded. Thirteen initial attempts were classified as Spot host termination and retried successfully; there were zero OOM classifications, zero timeouts, zero other failures, and zero final failed children. Six intentionally overlapping N1 baseline child submissions reused existing completion markers as designed (N1 size-5 index 0 and scientific indexes 0–4), so the canonical artifact set is the expected 44 unique cells.

## Artifact and witness realization

S3 contains exactly 88 objects under the campaign prefix: 44 compact cell JSONs plus 44 evidence zips, totaling 3,848,299 bytes. There are zero failure-prefix objects and zero unexpected objects. Expected matrix indexes are complete (`missing_indexes: []`, `extra_indexes: []`). Every evidence zip contains `run_spec.json`, `summary.json`, and `timeseries.json`; every timeseries length equals the artifact epoch count.

All 44 artifacts carry the exact pinned image digest, source SHA, runtime tree SHA, queue, compute environment, and Batch provenance. All five hulls and all five declared blocks were exercised. Config witnesses matched expected values in 44/44 cells; reconciliation passed in 44/44; `day5_cabinmate_or_scored` is `False` in 44/44; AGE-ineligible reports are zero in 44/44; VSP §7.3.1 violations are zero in 44/44; audit epoch and violation counts agree in 44/44.

The canonical scientific reference cell `(nonfood_primary, N1_hand_wash, expedition_cruise_450)` has 20 distinct seeds `11001–11020`, with measured `ever_infected` range 11–108 and reported-total range 3–29. The receipt-conditioned food stratum minted one shellfish lot on every hull and produced primary food onsets on every hull. The first unconditional food-only seed minted no lot and produced zero infections on all five hulls; that is disclosed as a measured zero-inflated outcome, not a validator failure or proven defect.

## Timing and production ETA inference

Measured inner wall-clock means by hull were 16.3 s (`expedition_cruise_450`, n=24), 66.2 s (`classic_cruise_1900`, n=5), 117.7 s (`spirit_cruise_3000`, n=5), 183.9 s (`explorer_seas_06`, n=5), and 354.9 s (`mega_cruise_5000`, n=5). The complete canary sequence elapsed 1,191.312 s from operational submission creation to the last array-child stop. The 44 unique artifacts consumed 1.112 inner cell-hours and 1.178 successful Batch slot-hours; Spot-reclaimed initial attempts lost another 0.392 slot-hours.

Scaling measured per-hull/type means to the frozen 580-cell production design gives an inferred central estimate of 23.786 inner cell-hours or 25.189 successful Batch slot-hours. A sensitivity case treating all unconditional food cells as receipt-like gives 27.996 inner cell-hours or 29.648 successful slot-hours. Most non-expedition per-arm/hull means rest on one canary cell, so this is preliminary. At an assumed effective concurrency of 100 children, inferred compute-limited wall time is about 15.1–17.8 minutes before reclaim losses or 20.2–23.7 minutes if the canary retry ratio repeats; the practical planning range including cold Spot scaling is 15–45 minutes. Using the repository's reference Spot assumption of `$0.02–$0.04` per vCPU-hour (not a live measured price), direct child-slot cost is about `$0.50–$1.58` across the central/upper and no-reclaim/retry scenarios, before the memory-packing adjustment documented in the readout. These are inference, not measured production facts.

## Governance invariants

`crusher_labs/config.yaml` remains unchanged. No COVID, flu, or Norovirus confirmatory promotion was triggered. No `covid.H5`, *Greg Mortimer*, Isakbaeva Day-5 cabinmate OR, Park surface-gradient comparator, or other held-out anchor was accessed, scored, or used. No target fitting occurred. No production or non-canary array was submitted.

Machine evidence:

- `campaigns/noro/regime1_exploratory_v1/receipts/operational_canary_validation.json`
- `campaigns/noro/regime1_exploratory_v1/receipts/scientific_canary_validation.json`
- `campaigns/noro/regime1_exploratory_v1/receipts/canary_execution_manifest.json`
- `campaigns/noro/regime1_exploratory_v1/receipts/canary_failure_classification.json`
- `docs/norovirus/regime1_exploratory_v1_canary_readout.md`

## Interpretation and next decision

The measured result licenses execution/provenance/output-contract readiness for the frozen exploratory design. It does not license any scientific conclusion about the full 580-cell surface, any operating-point promotion, or any confirmatory claim. The single open decision is whether to authorize the frozen 580-cell production sweep as-is in a successor bounded execution session.

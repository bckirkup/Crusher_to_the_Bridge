# Post-#1646 Regime 1 receipt-diagnostic pre-production canary readout

> **Status:** measured pre-production canary; production arrays were not submitted.
>
> **Provenance tiers (`ADV-043`):** `[In-Sample Diagnostic]` for `explorer_seas_06` hull/machinery evidence; `[Context-Only]` for the other generic fleet-archetype hulls. This is execution and diagnostic-machinery evidence for the frozen post-#1646 receipt design, not a confirmatory operating-point measurement, certification, target fit, or held-out-anchor comparison.

**Measured at:** live `origin/main` `a5a9e3063140be8d8ae49d8671769ff1c839a888`; immutable image
`994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:aa7005115f6aa51ee169a6061bfba9c35f81e3ab94e1ede74adab1e2078d71be`;
engine/source SHA `4f0e75e467bfa5d5ee07df6568bfe6a38033081c`; runtime tree SHA-256
`c9ad2e7d9edd599ae6180b2f63dd69a18791339af7d338121996f53893a51b56`.
AWS account `994254241749`, region `us-east-1`, queue `picard-campaign-queue`, compute environment
`picard-abm-campaign-spot`, prefix `s3://crusherbucket-994254241749-us-east-1-an/campaign/noro_regime1_post1646_receipt_diagnostic_v1/`.
No engine, campaign-code, workflow, COVID-file, or `crusher_labs/config.yaml` change was made.

## Verdict

**PASS for pre-production execution readiness; the partial food-parity gate does not pass.** The four operational receipts are `valid: true` (`1/1` positive, `1/1` null, `5/5` positive array cohort, `5/5` null array cohort), and the aggregate scientific receipt is `valid: true` for exactly `29` unique canary artifacts with `errors: []`, `canary_cells_validated: 20`, and `canary_nondegenerate: true`. The pinned image executed and witnessed the repaired receipt-positive food chain; null controls executed the planner and remained exactly zero.

The canonical partial reduction nevertheless measures `pass: false` for the frozen receipt-conditioned food hard gate: posting rate `13/24 = 0.541667` above the `0.5` ceiling, maximum hull posting `1.0` above the `0.625` ceiling, food-route share `0.183372` below the `0.35` floor, and secondary fomite+flush share `0.668618` above the `0.55` ceiling. Crew-only leaks, AGE-ineligible reports, and HVAC-food attribution are all zero/pass. This is a measured scientific gate outcome on a partial canary, not a proven runtime defect. The full 185-cell diagnostic remains unmeasured, and production arrays remain unsubmitted.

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

## Frozen preflight and post-pin lineage

Measured before submission:

- `scripts/campaign describe noro/regime1_post1646_receipt_diagnostic_v1` reported the exact frozen design: `160` positive + `25` null = `185` cells, epochs argument `176`.
- Representative digest-only dry-run rendering used the immutable digest above. No bare mutable tag was used.
- A deliberate non-canary submission probe failed closed before job-definition registration with the required receipt error; no non-canary Batch job was submitted.
- Job-definition revisions 1–5 are active and all resolve to the same pinned digest.
- Live `origin/main` remained `a5a9e3063140be8d8ae49d8671769ff1c839a888` before submission. Post-pin PR #1653 did not modify this norovirus campaign or `deploy/aws/campaign_entrypoint.py`; its `scripts/campaign` changes are additive/stricter source-pin validation, and its `engines/scenario_schedule.py` change is an additive explicit schedule helper not consumed by the pinned runtime. Between the pinned source SHA and the pin merge, executable design/cell/seed-bank files were unchanged. The pinned norovirus runtime/canary lineage is therefore not invalidated.

## AWS Batch execution

| Stage | Block | Children | Jobdef revision | AWS Batch job ID | Final status |
|---|---|---:|---:|---|---|
| operational single | `food_receipt_positive` index 0 | 1 | 1 | `93f73992-aa7e-4029-bb1c-5fef49e15c0e` | SUCCEEDED |
| operational single | `food_receipt_null` index 0 | 1 | 2 | `b31d7574-7e69-428c-b40c-7f9bce6f9551` | SUCCEEDED |
| operational size-5 array | `food_receipt_positive` | 5 | 3 | `cf27533a-6120-40a1-a162-71304a4a6e71` | 5/5 SUCCEEDED |
| operational size-5 array | `food_receipt_null` | 5 | 4 | `04447c5a-26b5-4689-8189-980b73b53662` | 5/5 SUCCEEDED |
| scientific size-24 array | `food_receipt_positive` | 24 | 5 | `60241c07-4fab-43a1-8083-469e36754d19` | 24/24 SUCCEEDED |

Failure classification was mechanistic, not eyeballed. Across the complete bounded sequence there were `36/36` final child jobs succeeded, `36` total attempts, `0` retried attempts, `0` final failures, `0` Spot reclaims, `0` OOM classifications, and `0` timeouts. The end-to-end sequence elapsed `976.029` seconds (16.3 minutes) from first submission creation at `2026-12-31T02:10:00.741Z` to the last child stop at `2026-12-31T02:26:16.770Z`.

Completion-marker reuse is exact and accounted for. The positive size-5 array index 0 reused the positive single-cell artifact; the null size-5 array index 0 reused the null single-cell artifact; scientific array indexes 0–4 reused the first five positive artifacts. Each reused child emitted the exact CloudWatch line `SKIP campaign/noro_regime1_post1646_receipt_diagnostic_v1/... already uploaded`, and artifact Batch provenance points to the earlier executing job. Thus `36` final child jobs comprise `29` newly executed cells plus `7` proven no-op completion-marker children, not 36 new simulations. There were zero unexplained skips and zero unexpected skips.

## Artifact, seed-bank, and provenance contract

Measured across all 29 artifacts:

- S3 contains exactly `58` objects: `29` compact cell JSONs plus `29` evidence zips, totaling `2,126,416` bytes. There are zero failure-prefix objects and zero unexpected object shapes. Exact per-cell keys are in `canary_execution_manifest.json`.
- Expected matrix indexes are complete: positive indexes `0,1,2,3,4,5,10,15,20,25,30,35,40,45,50,55,60,65,70,75,80,85,90,95` plus null indexes `160,161,162,163,164`; `missing_indexes: []`, `extra_indexes: []`.
- Every evidence zip contains `run_spec.json`, `summary.json`, and `timeseries.json`; every timeseries length equals the artifact epoch count. Expedition/classic/spirit/mega rows ran 168 epochs and Explorer rows ran 176 epochs, as designed.
- Every artifact carries the exact pinned image digest, engine/source SHA, runtime tree SHA, queue, compute environment, and Batch provenance. Instance types observed were `c7a.4xlarge` (19 cells) and `c7i.4xlarge` (10).
- Config witnesses matched expected values exactly; reconciliation passed in `29/29`; `day5_cabinmate_or_scored` is `False` in `29/29`; AGE-ineligible reports are zero in `29/29`; VSP §7.3.1 violations are zero in `29/29`.
- Raw artifact hashes are unique in `29/29`. The seed bank deterministically regenerates to manifest SHA-256 `b5332c99555d4c37a30eab370ae7b6dab2ae5e65abef7a5940a7e3079f32e016`; scan windows `30001–190000` are disjoint from the withdrawn Regime 1 production scan window `21001–27509` and are internally disjoint by stratum.

The canonical scientific reference cell `(food_only_receipt_conditioned, N1_hand_wash, expedition_cruise_450)` has exactly 20 independent seeds, with canonical-first item-line witnessing `shellfish=7`, `salad_leaf=7`, and `fresh_produce=6`. Its measured `ever_infected` range is `0–145` (median `53.5`) and reported-total range `0–35` (median `14.0`). One positive-receipt reference cell (matrix index 70) minted/realized its lot and recorded nonzero exposure but zero infections; this is an independent stochastic outcome within a nondegenerate 20-seed cell, not improper degeneracy.

## Receipt chain witness

Positive cohort measured facts across `24/24` cells:

- planner executed in `24/24`;
- positive receipts total `24` and positive receipt digests are unique;
- realized lots total `24`, lots minted total `24`, provisioned objects total `24`;
- provisioned-lot servings total `2,790`;
- food exposures total `13,040` and are nonzero in `24/24` cells;
- food infections total `753` and are nonzero in `23/24` cells;
- primary food onsets total `572` and are nonzero in `21/24` cells;
- canonical reduction totals `18,664` servings, `385/572 = 67.3%` primary food onsets on days 0–2, `2,150` secondary nonfood onsets, and `3.758741` secondary nonfood onsets per primary food onset.

Null cohort measured facts across `5/5` cells:

- planner executed in `5/5` with unique negative-receipt digests;
- positive receipts `0`, realized lots `0`, minted lots `0`, food exposures `0`, food infections `0`, `ever_infected=0`, `ever_ill=0`, and reported total `0` in every null cell;
- the all-zero scientific outcomes are therefore the designed null-control behavior, witnessed by exact coordinates, unique raw artifacts, and unique negative-draw digests rather than treated as payload degeneracy.

## Partial frozen-gate outcome

The reducer correctly treats this as a partial `29/185` canary. Null controls are excluded from the receipt-positive posting estimand, and receipt importance weighting is intentionally `incomplete_conditional_replicates` on every hull because the canary does not contain the full conditional/null replicate census. The inherited nonfood A3/A5 sections are empty by design because this diagnostic campaign has no `nonfood_primary` cells.

The measured receipt-conditioned food hard-gate surface is:

| Clause | Measured | Threshold | Result |
|---|---:|---:|---|
| posting rate | `0.541667` (`13/24`) | `<= 0.5` | fail |
| max hull posting rate | `1.0` | `<= 0.625` | fail |
| food-route share | `0.183372` | `>= 0.35` | fail |
| secondary fomite+flush share | `0.668618` | `<= 0.55` | fail |
| crew-only leaks | `0` | `0` | pass |
| AGE-ineligible reports | `0` | `0` | pass |
| HVAC food attribution | `0` | `0` | pass |

Per-hull posting rates are expedition `0.55` (20 cells), classic `1.0` (1), spirit `0.0` (1), Explorer `1.0` (1), and mega `0.0` (1). The non-expedition rates rest on one positive canary cell per hull, so they are execution/scientific-canary evidence rather than powered hull-level estimates.

## Wall-clock timing

Artifact inner wall-clock includes simulation execution, not queueing or container startup.

| Hull | Positive canary n | Positive mean s | Null canary n | Null mean s | Estimated full-matrix inner cell-hours |
|---|---:|---:|---:|---:|---:|
| `expedition_cruise_450` | 20 | 11.52 | 1 | 5.4 | 0.110 |
| `classic_cruise_1900` | 1 | 84.4 | 1 | 22.0 | 0.781 |
| `spirit_cruise_3000` | 1 | 109.1 | 1 | 35.3 | 1.019 |
| `explorer_seas_06` | 1 | 192.6 | 1 | 55.4 | 1.789 |
| `mega_cruise_5000` | 1 | 306.7 | 1 | 93.9 | 2.857 |

Measured canary consumption:

- `29` newly executed unique cells consumed `0.315333` inner cell-hours.
- Successful Batch occupation for those cells was `0.352425` slot-hours, a measured `11.76%` container/upload overhead over inner wall-clock.
- The seven reused no-op children occupied `0.002694` slot-hours.
- Spot-reclaim lost time was exactly zero because there were no reclaims.

## Costed production ETA estimate

These are inference from the canary measurements, not measured production facts. The estimate is especially uncertain because larger hulls have only one positive and one null canary cell each.

The production design has `32` positive plus `5` null cells per hull. Scaling the measured per-hull positive/null means gives **6.555 inner cell-hours** for all 185 cells, or **7.326 successful Batch slot-hours** after applying the measured `11.76%` overhead. Because `29` unique canary cells already exist under the production prefix, the remaining `156` unique cells are estimated at **6.240 inner cell-hours / 6.974 successful slot-hours** if production reuse is allowed to use the same completion markers.

At an assumed effective concurrency of 100 children, compute-limited wall time for the remaining cells is approximately **4.2 minutes**, excluding Spot capacity scaling, array placement, retries, and instance memory packing. A practical planning range including cold Spot scaling is **5–20 minutes** after submission. The compute environment maximum is 256 vCPU; with 1 vCPU/4096 MiB children on roughly 2 GiB/vCPU instance families, memory packing bounds sustained concurrency to at most about 128 children even before operating-system overhead.

Using the repository's reference Spot assumption of `$0.02–$0.04` per vCPU-hour (not a live measured price), direct child-slot cost is approximately **$0.139–$0.279** for the remaining 156 cells or **$0.147–$0.293** for the full matrix as if fresh. Memory packing can leave up to half the nominal vCPU capacity unusable, so realized instance-hour cost may be up to roughly twice those direct slot-hour figures. S3 storage/request cost is negligible at the measured 2.1 MB canary scale. Production was not run, so the accuracy of this ETA/cost estimate against production reality is unmeasured.

## Measured facts vs inference

**Measured facts**

- Exact pinned image, source SHA, tree SHA, queue, prefix, and compute environment matched in all 29 artifacts.
- Operational receipts are valid `1/1`, `1/1`, `5/5`, and `5/5`; the aggregate scientific receipt is valid `29/29` with `canary_cells_validated=20`, `canary_nondegenerate=true`, and `errors=[]`.
- The exact scientific cohort is 24 positive plus 5 null unique cells; raw artifact uniqueness is `29/29`.
- Positive receipt lots, provisioned objects, servings, and exposures are present in every positive cell; null controls are exactly zero by design.
- There were zero final Batch failures, retries, Spot reclaims, OOMs, timeouts, failure-prefix objects, unexplained skips, or unexpected skips.
- The frozen partial food hard gate fails the four clauses enumerated above while passing the crew-leak, AGE-eligibility, and HVAC-zero clauses.
- No production or non-canary array was submitted; no COVID submission occurred; no image was built or pushed; no held-out anchor was accessed or scored.

**Inference / hypothesis**

- The production diagnostic is computationally small, dominated by mega/Explorer cells, with a central remaining-compute estimate of about 6.97 slot-hours and a 5–20 minute practical wall-clock planning range at campaign-queue scale.
- The persistent secondary fomite+flush amplification measured here is consistent with the pre-#1646 receipt-conditioned food-parity failure mode, but this partial canary does not attribute causality or prove a code defect.
- No execution/provenance/output-contract defect requiring repair before production was measured. The open decision is whether the measured partial gate failure changes the owner's production authorization decision for the frozen 185-cell diagnostic.

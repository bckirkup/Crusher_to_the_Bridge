# Post-#1646 Regime 1 receipt-diagnostic production readout

> **Status:** measured full 185-cell exploratory production diagnostic. This is not a confirmatory validation claim, operating-point promotion, parameter fit, target fit, or held-out-anchor comparison.
>
> **Provenance tiers (`ADV-043`):** `[In-Sample Diagnostic]` for `explorer_seas_06` hull/machinery evidence; `[Context-Only]` for the other generic fleet-archetype hulls.

**Measured at:** immutable image
`994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:aa7005115f6aa51ee169a6061bfba9c35f81e3ab94e1ede74adab1e2078d71be`;
engine/source SHA `4f0e75e467bfa5d5ee07df6568bfe6a38033081c`; runtime tree SHA-256
`c9ad2e7d9edd599ae6180b2f63dd69a18791339af7d338121996f53893a51b56`.
The preflight live `origin/main` was `e8eef20cb7ec04e70fa848d232f5361383a55eb6`; post-pin main changes were reviewed and did not invalidate the pinned norovirus lineage. AWS account `994254241749`, region `us-east-1`, queue `picard-campaign-queue`, compute environment `picard-abm-campaign-spot`, prefix `s3://crusherbucket-994254241749-us-east-1-an/campaign/noro_regime1_post1646_receipt_diagnostic_v1/`.

## Verdict

**Execution, provenance, completion, output contract, positive-chain witness completeness, and null-control witnessing pass; the frozen full-matrix scientific hard gate fails.** The canonical full-production validator is `valid: true` for exactly `185/185` cells with `errors: []` and `warnings: []`. The canonical reducer observes `185/185` expected cells. AWS Batch final children succeeded `185/185` in `185` total attempts, with zero final failures, retries, Spot reclaims, OOM classifications, timeouts, or other failures.

The full receipt-conditioned food hard gate is `pass: false`: posting `115/160 = 0.71875` versus ceiling `0.5`, maximum hull posting `0.84375` versus ceiling `0.625`, food-route share `0.16417217175887697` versus floor `0.35`, secondary fomite+flush share `0.6884599504541701` versus ceiling `0.55`, and `crew_only_leaks = 1` versus required zero. AGE-ineligible reports are zero and cumulative HVAC-food route attribution is zero/pass. This is a measured scientific outcome of the frozen exploratory design, not by itself proof of a runtime defect.

Machine evidence:

- `campaigns/noro/regime1_post1646_receipt_diagnostic_v1/receipts/production_preflight_authorization.json`
- `campaigns/noro/regime1_post1646_receipt_diagnostic_v1/receipts/production_execution_manifest.json`
- `campaigns/noro/regime1_post1646_receipt_diagnostic_v1/receipts/production_failure_classification.json`
- `campaigns/noro/regime1_post1646_receipt_diagnostic_v1/receipts/production_completion_marker_reuse.json`
- `campaigns/noro/regime1_post1646_receipt_diagnostic_v1/receipts/production_artifact_audit.json`
- `campaigns/noro/regime1_post1646_receipt_diagnostic_v1/receipts/full_production_validation.json`
- `campaigns/noro/regime1_post1646_receipt_diagnostic_v1/receipts/full_production_reduction.json`
- `campaigns/noro/regime1_post1646_receipt_diagnostic_v1/receipts/full_production_summary.csv`
- `campaigns/noro/regime1_post1646_receipt_diagnostic_v1/receipts/production_cost_eta_accuracy.json`

## Owner authorization and scope

The recorded owner authorization is verbatim: **“Run the full 185-cell diagnostic as an exploratory measurement.”** The authorization was recorded before submission in `production_preflight_authorization.json`, explicitly despite the canary's measured partial hard-gate failure. This leg did not redesign the campaign, relax gates, tune constants, repair code, submit COVID work, access sealed/holdout anchors, modify `crusher_labs/config.yaml`, use local long simulations as a substitute for Batch, or merge anything.

## Frozen preflight and lineage

Measured before submission:

- Worktree was clean and live `origin/main` was `e8eef20cb7ec04e70fa848d232f5361383a55eb6`.
- Campaign describe/dry-run shape matched the frozen design: `160` positive + `25` null = `185` cells, epochs argument `176`.
- Digest-only rendering used the immutable digest above; no bare mutable tag was submitted.
- The canonical scientific canary receipt pin matched queue, prefix, image digest, engine SHA, and runtime tree SHA: `valid=true`, `errors=[]`, `cells_present=29`, `canary_cells_validated=20`, `canary_nondegenerate=true`.
- The launch gate passed both authorized submissions.
- AWS caller identity was an assumed-role ARN for `picard-deploy-role`; queue and compute environment were `ENABLED`/`VALID`.
- The deterministic seed bank regenerates exactly, manifest SHA-256 `b5332c99555d4c37a30eab370ae7b6dab2ae5e65abef7a5940a7e3079f32e016`.
- Post-pin main changes were COVID/runtime/campaign work and norovirus documentation/pin metadata; no measured invalidation of the pinned norovirus runtime or canary lineage was found.

## AWS Batch production execution

| Block | Array size | Jobdef revision | AWS Batch job ID | Job name | Parent created UTC | Final status |
|---|---:|---:|---|---|---|---|
| `food_receipt_positive` | 160 | 6 | `6513cc91-ce9d-491d-959a-010c32601b56` | `picard-noro-regime1-post1646-receipt-diagnostic-v1-food_receipt_positive-20261231-033852` | `2026-12-31T03:38:53.788Z` | parent SUCCEEDED; 160/160 children SUCCEEDED |
| `food_receipt_null` | 25 | 7 | `e560fbdc-c4c3-4939-824b-ece2fa7a3b90` | `picard-noro-regime1-post1646-receipt-diagnostic-v1-food_receipt_null-20261231-033926` | `2026-12-31T03:39:27.522Z` | parent SUCCEEDED; 25/25 children SUCCEEDED |

The recorded submission timestamps are AWS Batch parent `createdAt` values. Array positions map exactly to matrix indexes as recorded per child in `production_execution_manifest.json`.

Mechanistic failure classification using `deploy/aws/classify_batch_failures.py` measured:

| Class | Attempts | Children with class |
|---|---:|---:|
| `ok` | 185 | 185 |
| final `FAILED` | 0 | 0 |
| retry | 0 | 0 |
| Spot reclaim | 0 | 0 |
| OOM | 0 | 0 |
| timeout | 0 | 0 |
| other | 0 | 0 |

## Completion-marker reuse and artifact lineage

Exactly `29` canary artifacts were reused as designed: `24` positive plus `5` null. Each reused production child has exact CloudWatch `SKIP ... already uploaded` evidence, no new upload evidence, and artifact Batch provenance pointing to the canonical canary executing job. The other `156` children have CloudWatch upload evidence and artifact provenance pointing to the production child itself. There were zero unexplained skips, zero unexpected skips, zero unverified execution lineages, and zero cases of re-executing a cell whose canary completion marker existed.

Therefore:

**`185` final child jobs = `156` newly executed unique cells + `29` proven completion-marker no-op children.**

The reused cells are not counted as newly executed compute. Exact per-child lineage, log streams, artifact hashes, S3 keys, and origin job IDs are in `production_completion_marker_reuse.json` and `production_execution_manifest.json`.

## Artifact census and output contract

Measured across S3 and downloaded artifacts:

- Exactly `370` objects under the production prefix: `185` compact cell JSONs plus `185` evidence zips.
- Total S3 object bytes: `21,765,959`.
- Missing expected keys: `0`; unexpected keys: `0`; failure-prefix objects: `0`.
- Unique matrix indexes: `185/185`; missing indexes `[]`; extra indexes `[]`.
- Raw compact artifact SHA-256 hashes unique: `185/185`; evidence zip SHA-256 hashes unique: `185/185`.
- Every artifact carries the exact pinned image digest, source SHA, runtime tree SHA, queue, compute environment, and Batch provenance; provenance mismatches: `0`.
- Every evidence zip contains `run_spec.json`, `summary.json`, and `timeseries.json`; zip contract errors/missing members: `0`.
- Every timeseries length equals the artifact epoch count; mismatches: `0`.
- Instance types observed: `c7a.4xlarge` 36 cells, `c7i.4xlarge` 61, `c7i.8xlarge` 21, and `c7i.12xlarge` 67. CPU models observed: AMD EPYC 9R14 36 cells and Intel Xeon Platinum 8488C 149.

Canonical validation additionally measures exact schema/coordinate/pin compliance, reconciliation pass, no Day-5 cabinmate-OR scoring, zero AGE-ineligible reports, zero VSP §7.3.1 violations, and the scoped null-control uniqueness witness. The full validation is `valid=true`; `canary_cells_validated=32` now reflects all 32 independent positive reference-hull seeds in the full matrix, and `canary_nondegenerate=true`.

## Item-line and hull coverage

Each of the five hulls has exactly `32` positive and `5` null cells. Positive conditional strata per hull are exactly `shellfish=11`, `salad_leaf=11`, and `fresh_produce=10`; positive item-line mismatches: `0`.

| Hull | Positive cells | Null cells | Positive stratum census | Epoch count |
|---|---:|---:|---|---:|
| `expedition_cruise_450` | 32 | 5 | shellfish 11 / salad leaf 11 / fresh produce 10 | 168 |
| `classic_cruise_1900` | 32 | 5 | shellfish 11 / salad leaf 11 / fresh produce 10 | 168 |
| `spirit_cruise_3000` | 32 | 5 | shellfish 11 / salad leaf 11 / fresh produce 10 | 168 |
| `explorer_seas_06` | 32 | 5 | shellfish 11 / salad leaf 11 / fresh produce 10 | 176 |
| `mega_cruise_5000` | 32 | 5 | shellfish 11 / salad leaf 11 / fresh produce 10 | 168 |

The canonical positive reference cell `(food_only_receipt_conditioned, N1_hand_wash, expedition_cruise_450)` has 32 independent seeds. Its measured `ever_infected` range is `0–145` with median `57.5`; reported-total range is `0–35` with median `11.0`. One reference seed has zero infection and five have zero reports; these are independent stochastic outcomes inside a nondegenerate 32-seed cell, not payload duplication or improper degeneracy.

## Positive receipt-chain witness

Measured across all `160/160` positive cells:

- planner executed: `160/160`;
- positive receipts total `160`, nonzero in `160/160` cells;
- realized lots total `160`, nonzero in `160/160` cells;
- minted lots total `160`;
- provisioned objects total `160`, nonzero in `160/160` cells;
- provisioned-lot servings total `58,668`, nonzero in `160/160` cells;
- food exposures total `354,540`, nonzero in `160/160` cells;
- food infections total `15,249`, nonzero in `159/160` cells;
- primary food onsets total `12,066`, nonzero in `156/160` cells;
- cumulative food-route count total `15,905`.

The single zero-food-infection positive cell is matrix index 70 (`expedition_cruise_450`, seed 143646), with seven exposures and zero infections/onsets. Four low-exposure expedition cells have zero primary food onsets (matrix indexes 20, 30, 70, 110). These are measured stochastic low-dose outcomes in independent replicates, not chain absence: receipt, lot, object, serving, and exposure witnesses remain present.

Canonical FOOD-3 totals across the receipt-conditioned rows are `160` minted lots, `505,026` total servings, `12,066` primary food onsets, `9,776` Day-0–2 food onsets (`81.02105088678933%` of primary onsets), `50,675` secondary nonfood onsets, and `4.199817669484502` secondary nonfood onsets per primary food onset.

## Null-control witness

Measured across all `25/25` null controls:

- planner executed: `25/25`;
- unique negative-receipt draw digests: `25/25`, with zero duplicates;
- positive receipts: `0`;
- realized lots: `0`;
- minted lots: `0`;
- food exposures: `0`;
- food infections: `0`;
- `ever_infected`: `0`;
- `ever_ill`: `0`;
- reported total: `0`.

The all-zero null scientific outcomes are the designed control behavior, witnessed by exact coordinates, unique raw artifacts, unique negative-draw digests, and zero lots/exposures/infections/reports. They are not treated as improper payload degeneracy.

## Frozen hard-gate outcome

| Clause | Measured | Threshold | Result |
|---|---:|---:|---|
| posting rate | `0.71875` (`115/160`) | `<= 0.5` | fail |
| max hull posting rate | `0.84375` | `<= 0.625` | fail |
| food-route share | `0.16417217175887697` | `>= 0.35` | fail |
| secondary fomite+flush share | `0.6884599504541701` | `<= 0.55` | fail |
| crew-only leaks | `1` | `0` | fail |
| AGE-ineligible reports | `0` | `0` | pass |
| cumulative HVAC food attribution | `0` | `0` | pass |

Per-hull posting rates are:

| Hull | Posted / positive cells | Posting rate |
|---|---:|---:|
| `expedition_cruise_450` | 18 / 32 | `0.5625` |
| `classic_cruise_1900` | 25 / 32 | `0.78125` |
| `spirit_cruise_3000` | 25 / 32 | `0.78125` |
| `explorer_seas_06` | 27 / 32 | `0.84375` |
| `mega_cruise_5000` | 20 / 32 | `0.625` |

The posting-rate Wilson 95% interval is `[0.6445855244726805, 0.7826567651397861]`. The single crew-only leak is matrix index 79 (`mega_cruise_5000`, seed 33560): it posted with passenger reported attack rate `0.0266` below the `0.03` passenger rule while crew reported attack rate was `0.052` (`133/5000` reported passengers and `104/2000` reported crew). This is a measured gate failure. Whether it reflects epidemiologically meaningful crew-dominated leakage or an over-sensitive posting-rule interaction is hypothesis, not established by this campaign.

## Uncertainty and receipt importance weighting

Receipt importance weighting is complete for every hull and both outcomes, with replicate census `shellfish=11`, `salad_leaf=11`, `fresh_produce=10`, `null=5` per hull. The fixed analytic receipt-stratum probabilities are the primary combination; the scan-multinomial values are sensitivity only. The estimator is `sum_s P(receipt stratum=s) * E[Y | receipt stratum=s]`, with independence/zero cross-stratum covariance assumptions recorded in the machine receipt.

| Hull | ever infected fixed mean ± SE | ever infected scan mean ± SE | ever ill fixed mean ± SE | ever ill scan mean ± SE |
|---|---:|---:|---:|---:|
| `expedition_cruise_450` | `0.00028956853 ± 4.5e-05` | `0.00027511389 ± 4.62e-05` | `0.00018939955 ± 3.21e-05` | `0.00017966692 ± 3.25e-05` |
| `classic_cruise_1900` | `0.00040829491 ± 2.16e-05` | `0.00038726059 ± 3.07e-05` | `0.00027071939 ± 1.97e-05` | `0.00025711208 ± 2.42e-05` |
| `spirit_cruise_3000` | `0.00039771564 ± 2e-05` | `0.00037718568 ± 2.91e-05` | `0.00025683322 ± 1.83e-05` | `0.00024419712 ± 2.26e-05` |
| `explorer_seas_06` | `0.00037294833 ± 1.63e-05` | `0.00035311781 ± 2.58e-05` | `0.00025288925 ± 1.26e-05` | `0.00023971973 ± 1.85e-05` |
| `mega_cruise_5000` | `0.00031610678 ± 1.89e-05` | `0.00029962601 ± 2.51e-05` | `0.0001959246 ± 1.59e-05` | `0.00018578407 ± 1.87e-05` |

The inherited nonfood A3/A5 sections are empty by design because this diagnostic campaign contains no `nonfood_primary` cells. `N1_hand_wash` remains the promoted baseline arm label inherited by the reducer and `N3_rot0` remains retired, but this campaign does not evaluate a nonfood operating point and does not promote anything.

## Secondary fomite/cascade telemetry

The measured secondary event census across the full matrix is:

| Pathway family | Total events | Day-3–6 events |
|---|---:|---:|
| fomite | 58,488 | 35,800 |
| direct contact | 21,004 | 11,940 |
| caregiver | 1,926 | 1,579 |
| emesis aerosol | 41 | 21 |
| HVAC airborne | 1 | 1 |

Top spatial hubs by total fomite/flush events are `public_entertainment` 11,708 total / 6,409 Day-3–6, `public_atrium` 9,358 / 4,805, `dining_mdr` 8,010 / 4,562, `cabin_passenger` 7,248 / 6,021, and `dining_buffet` 6,947 / 4,093. All hub rows carry the declared routine cleaning cadence `1.00/day` and coverage `0.37`.

One `hvac_airborne:norwalk_gi` cascade telemetry event is measured in matrix index 108 (`explorer_seas_06`, seed 35419), while cumulative `route_count_hvac_airborne` is zero in every row. The frozen hard-gate HVAC clause therefore passes on the cumulative route-count estimand, but the distinct establishment-epoch-versus-cumulative-route attribution semantics remain an open inherited question; this campaign did not redesign either estimand.

## Wall clock, compute, and cost accuracy

Measured timing and compute:

- First positive parent created: `2026-12-31T03:38:53.788Z`.
- Null parent created: `2026-12-31T03:39:27.522Z`.
- Last child stopped: `2026-12-31T03:48:41.720Z`.
- First-parent-created to last-child-stopped wall clock: `587.932 s = 9.798867 min`.
- Newly executed inner cell time: `6.357528` cell-hours.
- Newly executed successful Batch occupation: `6.565557` slot-hours.
- Reused no-op child occupation: `0.008983` slot-hours.
- All final-child successful occupation including no-ops: `6.574540` slot-hours.
- Measured container/upload/startup overhead over inner cell time for newly executed cells: about `3.27%`.

Per-hull newly executed means:

| Hull/type | n | Inner mean s | Inner min–max s | Batch slot mean s |
|---|---:|---:|---:|---:|
| `expedition_cruise_450` positive | 12 | 12.050 | 6.6–15.6 | 16.887 |
| `expedition_cruise_450` null | 4 | 5.350 | 4.9–5.7 | 10.043 |
| `classic_cruise_1900` positive | 31 | 66.432 | 36.5–83.0 | 71.173 |
| `classic_cruise_1900` null | 4 | 20.150 | 19.3–21.3 | 24.785 |
| `spirit_cruise_3000` positive | 31 | 112.294 | 73.3–145.0 | 117.224 |
| `spirit_cruise_3000` null | 4 | 35.800 | 35.4–36.2 | 40.693 |
| `explorer_seas_06` positive | 31 | 191.177 | 143.4–228.8 | 195.934 |
| `explorer_seas_06` null | 4 | 54.525 | 49.6–57.7 | 59.231 |
| `mega_cruise_5000` positive | 31 | 336.935 | 195.3–404.2 | 341.732 |
| `mega_cruise_5000` null | 4 | 91.800 | 88.1–94.7 | 96.601 |

Comparison with the canary-derived inference:

| Quantity | Canary inference | Production measured | Accuracy |
|---|---:|---:|---:|
| remaining successful slot-hours | `6.973688` | `6.565557` | measured/estimate `0.941476`; error `-5.852446%` |
| practical wall-clock range | `5–20 min` | `9.798867 min` | within range |
| direct child-slot cost at reference `$0.02–$0.04`/vCPU-hour | `$0.139474–$0.278948` | `$0.131311–$0.262622` | slightly below estimate |

These costs are price-model references, not metered AWS invoice measurements. Memory packing can still raise realized instance-hour cost up to roughly twice direct vCPU slot cost; that uplift is unmeasured here.

## Measured facts vs inference/hypothesis

**Measured facts**

- Full matrix completion: `160/160` positive and `25/25` null children SUCCEEDED; `185/185` artifacts present and canonical validation valid.
- Final failures, retries, Spot reclaims, OOMs, timeouts, and other failure classifications are all zero.
- Artifact lineage is exactly `156` newly executed cells plus `29` proven completion-marker no-op children, with zero lineage exceptions.
- Positive planner→receipt→lot→object→serving→exposure realization is present in `160/160` positive cells; downstream food infections are nonzero in `159/160` and primary food onsets in `156/160`; null controls are clean in `25/25`.
- The frozen full scientific hard gate fails five clauses and passes the AGE/HVAC clauses as enumerated above.
- Importance weighting is complete for all five hulls with the exact replicate census above.
- Wall-clock and Batch occupation measurements are as enumerated above.
- No COVID array, extra exploratory array, engine/campaign-code repair, config change, target fitting, holdout access, or merge occurred.

**Inference / hypothesis**

- The persistent low food-route share and high secondary fomite+flush share are consistent with a dominant post-food secondary amplification problem, but this campaign does not attribute the mechanism or prove a code defect.
- The full-matrix gate failure is stronger than the partial canary failure, but the canary-to-production change is a measurement expansion, not evidence of temporal drift or regression.
- The single crew-only leak may reflect either true crew-dominated leakage or posting-rule sensitivity; this campaign does not discriminate.
- The lone cascade-telemetry HVAC event beside zero cumulative HVAC route count is an attribution-estimand semantics question inherited from prior evidence, not a measured cumulative hard-gate violation.
- No execution/provenance defect invalidating production execution was measured.

## Governance invariants and open decision

`crusher_labs/config.yaml` remains unchanged. No COVID, flu, or Norovirus confirmatory promotion was triggered. No `covid.H5`, *Greg Mortimer*, Isakbaeva Day-5 cabinmate OR, Park surface-gradient comparator, `docs/norovirus/c5_confirmatory_n20_run_summary.csv`, or other held-out anchor was accessed, scored, or used. No target fitting occurred. No image was built or pushed in this leg.

**Iteration 1.2 / Regime 2 readiness is not established.** The open decision for the owner is how to adjudicate the full-design food hard-gate failure—especially high posting, low food-route share, high fomite+flush amplification, and one crew-only leak—before any Iteration 1.2 redesign/repair, Regime 2 authorization, or confirmatory step. The separate unresolved estimand-semantics question is the one cascade-telemetry HVAC event with zero cumulative HVAC route attribution.

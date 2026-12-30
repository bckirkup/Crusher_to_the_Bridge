# Regime 1 exploratory v1 pre-production canary readout

> **Status:** measured pre-production canary; production arrays were not submitted.
>
> **Provenance tiers (`ADV-043`):** `[In-Sample Diagnostic]` for `explorer_seas_06` hull/machinery evidence; `[Context-Only]` for the other generic fleet-archetype hulls. This is execution and scientific-machinery evidence for the frozen exploratory design, not a confirmatory operating-point measurement, certification, target fit, or held-out-anchor comparison.

**Measured at:** live `origin/main` `9c83e4150c66355285550f7d3262f71564420ed3`; immutable image
`994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:dda165a03506c0d799aa84ef1184022c79ba17f8da66eefbc0cccff96daaf090`;
engine/source SHA `d48b5a224b5dc46a4136f7c6ddc521a7c31e1c26`; runtime tree SHA-256
`9f3ffbc2ac63990703b51bd770c34cb081dcbacccc8a5fa2076293cb273329e9`.
AWS account `994254241749`, region `us-east-1`, queue `picard-campaign-queue`, compute environment
`picard-abm-campaign-spot`, prefix `s3://crusherbucket-994254241749-us-east-1-an/campaign/noro_regime1_exploratory_v1/`.
No engine, source, workflow, or `crusher_labs/config.yaml` change was made.

## Verdict

**PASS for pre-production execution readiness.** The operational receipt is `valid: true` for `1/1` cell with
`errors: []`; the aggregate scientific receipt is `valid: true` for exactly `44` unique canary artifacts with
`errors: []`, `canary_cells_validated: 20`, and `canary_nondegenerate: true`. The measured evidence shows no
defect requiring repair before a production decision. Production arrays remain unsubmitted.

Machine evidence:

- `campaigns/noro/regime1_exploratory_v1/receipts/operational_canary_validation.json`
- `campaigns/noro/regime1_exploratory_v1/receipts/scientific_canary_validation.json`
- `campaigns/noro/regime1_exploratory_v1/receipts/canary_execution_manifest.json`
- `campaigns/noro/regime1_exploratory_v1/receipts/canary_failure_classification.json`

## Frozen preflight

Measured before submission:

- `scripts/campaign describe noro/regime1_exploratory_v1` reported the frozen 580-cell design: block cell counts
  `150 + 150 + 100 + 100 + 80 = 580`, epochs argument `176`.
- Representative digest-only dry-run rendering used the immutable digest above. No bare mutable tag was used.
- The campaign launch gate printed `PASS` on every submission.
- Job-definition revisions 1–7 are active and all resolve to the same pinned digest.

## AWS Batch execution

| Stage | Block | Children | Jobdef revision | AWS Batch job ID | Final status |
|---|---|---:|---:|---|---|
| operational canary | `N1_hand_wash` index 0 | 1 | 1 | `2b9454ca-998b-48c8-8b80-e3f6dd5800ff` | SUCCEEDED |
| operational size-5 array | `N1_hand_wash` | 5 | 2 | `7f1ac985-fad8-4ab8-bf47-e19ce04288af` | 5/5 SUCCEEDED |
| operational size-5 array | `N1_hw_gi_spec_098` | 5 | 3 | `76535dec-21bb-441c-8f8a-5fa48dfb4ee8` | 5/5 SUCCEEDED |
| operational size-5 array | `N2_hw_flush_johnson_hi` | 5 | 4 | `97a7705f-b3a8-4ede-bd4e-3aca4c676c99` | 5/5 SUCCEEDED |
| operational size-5 array | `food_only_unconditional` | 5 | 5 | `a6e99a0b-020c-41e0-802d-71d1d9d68cf8` | 5/5 SUCCEEDED |
| operational size-5 array | `food_only_receipt_conditioned` | 5 | 6 | `03085d01-8398-4527-b0fb-e5a4d39dbc8d` | 5/5 SUCCEEDED |
| scientific size-24 array | `N1_hand_wash` | 24 | 7 | `8e664690-795c-4d59-bf36-d43a2dda71cf` | 24/24 SUCCEEDED |

Failure classification was mechanistic, not eyeballed. The single operational child was `ok` on its only attempt.
Across the declared arrays, all 49 final children succeeded; 13 initial attempts were classified as Spot host
termination and retried successfully. There were zero OOM classifications, zero timeouts, zero other failures, and
zero final failed children.

The overlapping N1 baseline submissions exercised deterministic completion-marker reuse as designed: the N1 size-5
array index 0 reused the operational artifact, and scientific array indexes 0–4 reused the first five N1 artifacts.
Those six duplicate child submissions completed as no-op uploads/skips; the canonical artifact set is the expected
44 unique cells, not 50.

## Artifact and provenance contract

Measured across all 44 artifacts:

- S3 contains exactly 88 objects: 44 compact cell JSONs plus 44 evidence zips, totaling 3,848,299 bytes. There are
  zero objects under failure prefixes and zero unexpected object shapes. Exact per-cell keys are in
  `canary_execution_manifest.json`.
- Expected matrix indexes are complete: `missing_indexes: []`, `extra_indexes: []`.
- Every evidence zip contains `run_spec.json`, `summary.json`, and `timeseries.json`; every timeseries length equals
  the artifact epoch count. Expedition/classic/spirit/mega rows ran 168 epochs and Explorer rows ran 176 epochs, as
  designed.
- Every artifact carries the exact pinned image digest, engine/source SHA, runtime tree SHA, queue, compute
  environment, and Batch provenance. Thus the exact pinned image did execute under AWS Batch.
- Instance types observed were `c6i.8xlarge` (19 cells), `c7i.4xlarge` (13), and `c7i.12xlarge` (12).
- Config witnesses matched expected values exactly in 44/44 cells; reconciliation passed in 44/44;
  `day5_cabinmate_or_scored` is `False` in 44/44; AGE-ineligible reports are zero in 44/44; VSP §7.3.1 violations
  are zero in 44/44; audit epoch and violation counts agree in 44/44.

All five hulls were exercised: `expedition_cruise_450`, `classic_cruise_1900`, `spirit_cruise_3000`,
`explorer_seas_06`, and `mega_cruise_5000`. All five cohort/block strata were exercised. The scientific reference
parameter cell `(nonfood_primary, N1_hand_wash, expedition_cruise_450)` has 20 distinct seeds `11001–11020`; its
measured `ever_infected` range is 11–108 (median 67.5) and reported-total range is 3–29 (median 15.5).

The receipt-conditioned food stratum exercised the food pathway on every hull: one shellfish lot per cell, with
servings 60/1186/2124/2501/2379 and primary food onsets 10/67/94/134/182 for expedition/classic/spirit/explorer/mega
respectively. The first unconditional food-only seed minted no lot on any hull (`servings=0`, `ever_infected=0` on
indexes 400–404). That is a measured zero-inflated canary outcome, not a validator failure; the canonical receipt
remains nondegenerate because the frozen 20-seed reference cell is independent and nonzero, and the conditioned food
stratum did exercise the receipt-positive pathway.

## Wall-clock timing

Artifact inner wall-clock includes simulation execution, not queueing or container startup. The expedition hull has
24 measurements because it includes the scientific reference cell; the other hulls have five canary measurements each.

| Hull | Canary n | Min s | Median s | Mean s | Max s | Estimated production cell-hours |
|---|---:|---:|---:|---:|---:|---:|
| `expedition_cruise_450` | 24 | 5.6 | 15.4 | 16.3 | 22.8 | 0.444 |
| `classic_cruise_1900` | 5 | 21.2 | 77.4 | 66.2 | 78.3 | 2.188 |
| `spirit_cruise_3000` | 5 | 35.6 | 148.5 | 117.7 | 156.6 | 3.924 |
| `explorer_seas_06` | 5 | 58.0 | 198.3 | 183.9 | 265.9 | 5.915 |
| `mega_cruise_5000` | 5 | 117.9 | 359.7 | 354.9 | 482.5 | 11.315 |

Measured sequence timing:

- Operational child: submitted 2026-12-30T11:23:13.030Z, queue wait 174.965 s, Batch runtime 17.375 s, inner
  simulation wall-clock 12.8 s.
- Size-5 arrays: first child attempt started 2026-12-30T11:30:35.873Z; last final child stopped
  2026-12-30T11:43:04.342Z. Spot retries mean this 12.5-minute span is not pure compute time.
- Scientific size-24 wave: first child attempt started 2026-12-30T11:41:26.648Z; last child stopped
  2026-12-30T11:41:58.768Z (32.120 s), because all were expedition-sized cells and scientific indexes 0–4 reused
  existing completion markers.
- End-to-end canary sequence elapsed 1,191.312 s (19.9 minutes) from operational submission creation to the last
  array child stop.

The 44 unique canary artifacts consumed 1.112 inner cell-hours. Successful Batch occupation was 1.178 slot-hours
(5.9% container/upload overhead over inner wall-clock); Spot-reclaimed initial attempts lost another 0.392
slot-hours in this small canary wave.

## Costed production ETA estimate

These are inference from the canary measurements, not measured production facts.

The production matrix has 116 cells per hull: 30 `nonfood_primary/N1_hand_wash`, 30
`nonfood_primary/N1_hw_gi_spec_098`, 20 `nonfood_primary/N2_hw_flush_johnson_hi`, 20 `food_only_unconditional`, and
16 `food_only_receipt_conditioned`. Scaling the measured per-hull/type means to those counts gives **23.786 inner
cell-hours** for all 580 cells. Applying the measured 5.9% container overhead gives **25.189 successful Batch
slot-hours**. Because the first unconditional food canary seed was receipt-negative, a sensitivity case in which all
unconditional food cells cost like receipt-conditioned cells gives an upper sensitivity of **27.996 inner
cell-hours / 29.648 successful slot-hours**. Most non-expedition per-arm/hull means rest on one canary cell, so this
is a preliminary execution-cost estimate rather than a powered production timing measurement.

At an assumed effective concurrency of 100 children, compute-limited wall time is approximately **15.1–17.8
minutes** before reclaim losses, or **20.2–23.7 minutes** if the canary's measured Spot-retry ratio repeats. A
practical planning range including cold Spot scaling and reclaim variability is **15–45 minutes** once the production
array is submitted. The compute environment maximum is 256 vCPU; with 1 vCPU/4096 MiB children on roughly
2 GiB/vCPU instance families, memory packing bounds sustained concurrency to at most about 128 children even before
operating-system overhead.

Using the repository's reference Spot assumption of `$0.02–$0.04` per vCPU-hour (not a live measured price), direct
child-slot cost is approximately **$0.50–$1.01** central without reclaims or **$0.67–$1.34** with the measured canary
retry ratio; the upper food-cost sensitivity is **$0.59–$1.19 / $0.79–$1.58**. Because memory packing can leave up
to half the nominal vCPU capacity unusable, realized instance-hour cost may be up to roughly twice those direct
slot-hour figures. S3 storage/request cost is negligible at the measured 3.8 MB canary scale.

## Measured facts vs inference

**Measured facts**

- Exact pinned image, source SHA, tree SHA, queue, prefix, and compute environment matched in all 44 artifacts.
- All five hulls and all five declared blocks were exercised.
- Canonical operational and scientific receipts are valid; scientific `cells_present=44`,
  `canary_cells_validated=20`, `canary_nondegenerate=true`, and `errors=[]`.
- Witness, reconciliation, AGE-eligibility, Day-5 holdout exclusion, and VSP audit invariants held in 44/44 cells.
- There were zero final Batch failures, zero OOMs, zero timeouts, and zero failure-prefix objects. Spot reclaims were
  retried successfully.
- No production or non-canary array was submitted.

**Inference / hypothesis**

- The production sweep is computationally small: central estimate about 24 inner cell-hours, dominated by mega and
  Explorer cells, with a 15–45 minute practical wall-clock planning range at campaign-queue scale.
- The all-zero first unconditional food-only hull slice is consistent with a receipt-negative zero-inflated draw,
  not a proven defect, because receipt-conditioned cells minted lots and produced food-route infections on every
  hull. This remains a hypothesis, not a causal attribution.
- No defect requiring repair before production was measured. The open decision is whether to authorize the frozen
  580-cell production sweep as-is.

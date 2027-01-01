# Norovirus Pre-C11 v3 Stage 2a Canary Reexecution Readout

**Evidence tier:** [In-Sample Diagnostic]

> **Status:** measured Stage 2a scientific canary; Stage 2b was not submitted.
> **Campaign:** `noro_regime1_prec11_v3_v1`
> **Runtime SHA:** `8fbb06755382d4aac0dd5c38d918b6f8bf09a740`
> **Image:** `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:4d17639be37bc1eae229e2516b103593c7dab96911327b7ff2586d43cabc7737`

## Verdict

The 74-cell Stage 2a scientific canary executed cleanly and validates under the predeclared `crusher/scientific-realization-nondegeneracy/v3` contract (`valid: true`, `errors: []`, `canary_nondegenerate: true`). The hard decision gate nevertheless returns `stage2a_decision_gate.go_for_stage2b: false` because `FOOD-1-OPTION-A` fails closed decisively. This is the owner-specified **Case B** fork. **No Stage 2b production array was submitted.**

This is measured evidence about the frozen Pre-C11 v3 design; it is not a promotion, closure certification, parameter retune, or holdout evaluation.

This reexecution was run after both Wave 2 design PRs merged, on the same clean image later shared with Track B. Its scientific outcomes reproduce the first Stage 2a measurements exactly at the reported precision; the execution evidence is new because the image, source SHA, runtime tree, S3 prefix, Batch jobs, and artifact timestamps are new.

## Execution and provenance

- One clean ECR image built from merged `origin/main` `8fbb06755382d4aac0dd5c38d918b6f8bf09a740` was used for every Track A cell.
- Runtime tree SHA-256: `256c3a98347a3659c32b47950c9b414232c5e62b65f1f22e404e360c3b647c12`.
- Design SHA-256 (`design.py`): `cf230ce505578faa24ae2ceaa6837a0df576a3cd4460c1a913269a6a4646171f`.
- Four single-child operational canaries succeeded and validated `1/1` per block.
- Four Stage 2a arrays succeeded `74/74` child jobs with zero final failures, retries, Spot reclaims, OOMs, or timeouts:
  - `food_receipt_positive`: 30 cells, parent `4fb20e79-3aaf-443d-a85e-f4f55edc55fb`, jobdef revision 13.
  - `food_receipt_null`: 10 cells, parent `9240204e-65d6-4dbf-9479-a2948fc2f821`, jobdef revision 14.
  - `renewal_boarding_null`: 2 cells, parent `283ed44b-485c-4fb6-926c-6e20c24d9b8c`, jobdef revision 15.
  - `renewal_boarding_active`: 32 cells, parent `e0c79f11-2163-4761-8850-86cda848d715`, jobdef revision 16.
- S3 census is exact: 148 objects = 74 compact JSON artifacts + 74 evidence zips, with zero missing or unexpected keys.
- Artifact lineage is exact: 70 newly executed array cells plus 4 operational-canary artifacts reused by first array children through CloudWatch-verified `SKIP ... already uploaded (provenance verified)` completion markers.
- Artifact audit is `valid: true`; all 74/74 artifacts have exact `campaign_image_digest`, `engine_git_sha`, `runtime_tree_sha256`, and `design_sha256` parity. Raw artifact hashes are unique.
- Job-definition image readback for revisions 9–16 matches the pinned immutable digest exactly.

Canonical reexecution machine evidence is under `campaigns/noro/regime1_prec11_v3_v1/receipts/reexec_20270101/`; the prior PR #1683 receipts remain preserved read-only at the parent receipts directory.

## Validation and control evidence

Measured facts:

- Cells present: exactly the frozen Stage 2a panel (`0..29`, `50..59`, `60..61`, `70..101`), 74/74, with zero missing or extra indexes.
- v3 realization nondegeneracy passes: `canary_nondegenerate: true`, with 20 validated reference cells at the expedition parameter cell.
- Route-accounting parity is exact on 74/74 cells with zero dropped events.
- Food-null and renewal-null controls are clean: zero infections, zero illness, zero reports.
- ADV-127 telemetry coverage is 74/74 (100%); zero steward MLC 14 h exceedances.
- Variable cabin occupancy is wired on every cell with `solo_minor_cabins_total == 0`.
- Zero crew-only leaks entered either food or renewal strict-posted estimators; zero `+inf` bootstrap draws were dropped.

## FOOD-1-OPTION-A decisive failure

`FOOD-1-OPTION-A` (`joint_conditional_unconditional_v2`) is `pass: false`. Measured contract values:

| Metric | Measured | Frozen threshold | Result |
| --- | ---: | ---: | --- |
| Day 0–2 primary food share | 0.8004145630 | `>= 0.65` | pass |
| Conditional strict passenger posting | 21/30 = 0.70 | `<= 0.50` | **fail** |
| Stratum-weighted conditional posting | 0.6104283337 | `<= 0.50` | **fail** |
| Maximum per-hull conditional posting | 0.8333333333 | `<= 0.625` | **fail** |
| Unconditional posting mean | 0.0011854723 | `<= 0.0009710168` | **fail** |
| Food route share | 0.1454296622 | `>= 0.35` | **fail** |
| Secondary fomite+flush share | 0.7163437297 | `<= 0.55` | **fail** |
| Secondary per primary ratio | 3.6873815624 | diagnostic | — |
| AGE-ineligible reports | 0 | 0 | pass |
| Cumulative HVAC food attribution | 0 | 0 | pass |
| Route-accounting dropped events | 0 | 0 | pass |

Per-hull conditional posting was 0.5 on expedition and classic, and 0.8333333333 on spirit, Explorer, and mega. This is decisive rather than narrowly marginal: the food receipt produces frequent strict passenger postings, but secondary fomite/flush amplification dominates the post-receipt route mixture.

## Renewal-boarding power diagnostic

Strict passenger posting yield in renewal boarding was too sparse to power Stage 2b within the banked seed capacity:

| Hull | Stage 2a active rows | Strict posted | Observed yield | Zero-posting hull? |
| --- | ---: | ---: | ---: | --- |
| `expedition_cruise_450` | 20 | 1 | 0.05 | no |
| `classic_cruise_1900` | 3 | 0 | 0.0 | yes |
| `spirit_cruise_3000` | 3 | 0 | 0.0 | yes |
| `explorer_seas_06` | 3 | 1 | 0.3333333333 | no |
| `mega_cruise_5000` | 3 | 0 | 0.0 | yes |

The only finite positive hull-level `A5_posted` in this sparse canary is Explorer `11.7570878274`; expedition is `+inf` on its single strict-posted row because posted crew AR is zero, and the other three hulls have no finite positive strict-posted estimate. The fleet importance-weighted canary diagnostic is `A5_posted = 11.8209323180` with bootstrap 95% CI `[11.7570878274, +inf]`; this is a power diagnostic, not a Stage 2b production estimate.

Every hull's receipt-sized Stage 2b recommendation hit the 120-active-seed bank cap (`80 sym + 40 asym`) and still failed the sizing assurance calculation; the nominal total would have been 670 cells. Consequently `stage2b_sizing_within_bank_capacity` is false independent of the food failure. No production fan-out was burned.

Implementation-note caveat: the Stage 2a receipt reports `assurance_confidence = 0.90` while the design prose says the sizing target is `P(>=10 posted) >= 0.95`. This does not change the measured decision because the hard gate already fails on FOOD-1, zero-posting hulls, positive finite 5-hull range, and bank capacity even under the implemented confidence.

## Emesis-aerosol telemetry (non-gating)

Per the ADV-149 telemetry-only policy, emesis aerosol was not used as a pass/fail gate. Measured totals across 74 cells: 9 emesis-aerosol routed infections versus 23,963 fomite and 4,039 food; emesis share is 0.0002753557 of routed infections and 0.0003141800 of non-food secondary infections (fomite:emesis ratio 2662.6:1). Grade-B `hvac_airborne = 0.20` and `emesis_aerosol = 0.20` remained untouched.

## Interpretation boundary

Measured: the v3 nondegeneracy machinery now separates sparse realizations cleanly; execution/provenance is exact; food receipts generate strong early food onset boluses; strict conditional posting is high; post-receipt secondary fomite/flush amplification dominates; renewal strict passenger posting is too sparse in the canary to size a banked powered production.

Inference: the food-fomite amplification finding is consistent with the PR #1678 probes and now persists under the repaired `ADV-144`/`ADV-146` strict passenger/joint unconditional estimators and the v3 realization contract. This is not yet attribution to a single physical mechanism; adjudication should decide whether the food receipt estimand, the post-receipt secondary cascade, or both are misspecified before any successor campaign.

Untouched prohibitions held: no sealed Greg Mortimer, COVID holdout, Isakbaeva Day-5 OR, or C5 confirmatory artifact was read or scored; `data/platforms/` and `crusher_labs/config.yaml` were untouched; archived v1/v2 receipts were not modified; no physical parameter or FOOD threshold was tuned.

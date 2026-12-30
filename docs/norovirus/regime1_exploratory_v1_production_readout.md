# Regime 1 exploratory v1 production readout

> **Status:** measured full 580-cell exploratory production sweep; unmerged review evidence.
>
> **Provenance tiers (`ADV-043`):** `[In-Sample Diagnostic]` for `explorer_seas_06` hull/machinery evidence; `[Context-Only]` for the other generic fleet-archetype hulls. This is an exploratory structural diagnostic, not a confirmatory operating-point measurement, certification, target fit, parameter promotion, or held-out-anchor comparison.

**Measured at:** live `origin/main` `dbc29618ee07b5ba17cefbc398b77d53071a97fb` before submission; immutable image
`994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:dda165a03506c0d799aa84ef1184022c79ba17f8da66eefbc0cccff96daaf090`;
engine/source SHA `d48b5a224b5dc46a4136f7c6ddc521a7c31e1c26`; runtime tree SHA-256
`9f3ffbc2ac63990703b51bd770c34cb081dcbacccc8a5fa2076293cb273329e9`.
AWS account `994254241749`, region `us-east-1`, queue `picard-campaign-queue`, compute environment
`picard-abm-campaign-spot`, prefix `s3://crusherbucket-994254241749-us-east-1-an/campaign/noro_regime1_exploratory_v1/`.
No engine, campaign-code, workflow, or `crusher_labs/config.yaml` change was made in this execution leg.

## Verdict

**Batch execution, artifact completeness, provenance, and per-cell contract validation PASS; canonical full-matrix validation FAILS only the frozen scientific-payload nondegeneracy invariant. The scientific result is exploratory and no operating point is promoted.** The production validator is `valid: false` for `580/580` cells with exactly one error, `scientific payload hashes are duplicated across cells`; `canary_cells_validated=30` (the maximum independent-seed count at one parameter cell in the validated full matrix), and `canary_nondegenerate=false`. All `580/580` Batch array children reached `SUCCEEDED`; final failure count is `0`. The reducer completed the full matrix with `observed_cells=580` and `expected_cells=580`. No gate was relaxed and no validator or campaign code was changed.

Machine evidence:

- `campaigns/noro/regime1_exploratory_v1/receipts/matrix580_validation.json`
- `campaigns/noro/regime1_exploratory_v1/receipts/matrix580_batch_execution_manifest.json`
- `campaigns/noro/regime1_exploratory_v1/receipts/matrix580_failure_classification.json`
- `campaigns/noro/regime1_exploratory_v1/receipts/matrix580_s3_objects.json`
- `campaigns/noro/regime1_exploratory_v1/receipts/matrix580_provenance_audit.json`
- `campaigns/noro/regime1_exploratory_v1/receipts/matrix580_completion_marker_skip_verification.json`
- `campaigns/noro/regime1_exploratory_v1/receipts/matrix580_cost_eta_receipt.json`
- `campaigns/noro/regime1_exploratory_v1/receipts/matrix580_scientific_hash_duplication_analysis.json`
- `campaigns/noro/regime1_exploratory_v1/receipts/matrix580_fomite_cascade_telemetry_audit.json`
- `campaigns/noro/regime1_exploratory_v1/receipts/reduction_matrix580/regime1_noro_exploratory_summary.csv`
- `campaigns/noro/regime1_exploratory_v1/receipts/reduction_matrix580/regime1_noro_exploratory_evaluation.json`

## Frozen preflight and lineage

Measured before submission:

- Live `origin/main` was `dbc29618ee07b5ba17cefbc398b77d53071a97fb` and the worktree was clean.
- `scripts/campaign describe noro/regime1_exploratory_v1` matched the frozen design: block cell counts
  `150 + 150 + 100 + 100 + 80 = 580`, epochs argument `176`.
- Representative digest-only dry-run rendering used the immutable digest above. No bare mutable tag was used.
- The canonical scientific canary receipt was `valid=true` with the same queue, prefix, image digest, engine SHA, and runtime tree SHA.
- Reviewing committed diffs since the canary source SHA found no norovirus runtime-affecting change invalidating canary lineage; the only runtime-adjacent committed diff was the COVID launch-gate estimator repair plus pinning/receipt/docs/test files.
- The launch gate printed `PASS` on each of the five production submissions.

## AWS Batch execution

| Block | Array size | Jobdef revision | AWS Batch job ID | Job name | Final status |
|---|---:|---:|---|---|---|
| `N1_hand_wash` | 150 | `picard-noro-regime1-exploratory-v1:8` | `4fc2e485-80d2-469e-8e5c-019360982b07` | `picard-noro-regime1-exploratory-v1-N1_hand_wash-20261230-171217` | 150/150 SUCCEEDED; parent SUCCEEDED |
| `N1_hw_gi_spec_098` | 150 | `picard-noro-regime1-exploratory-v1:9` | `fff5d3de-5a6e-4e3c-ab24-5eb20a966087` | `picard-noro-regime1-exploratory-v1-N1_hw_gi_spec_098-20261230-171224` | 150/150 SUCCEEDED; parent SUCCEEDED |
| `N2_hw_flush_johnson_hi` | 100 | `picard-noro-regime1-exploratory-v1:10` | `4080f21d-5464-48b5-a7eb-6141a8955995` | `picard-noro-regime1-exploratory-v1-N2_hw_flush_johnson_hi-20261230-171231` | 100/100 SUCCEEDED; parent SUCCEEDED |
| `food_only_unconditional` | 100 | `picard-noro-regime1-exploratory-v1:11` | `da9cb6b9-bd0c-4803-b422-ba3a4075ac96` | `picard-noro-regime1-exploratory-v1-food_only_unconditional-20261230-171239` | 100/100 SUCCEEDED; parent SUCCEEDED |
| `food_only_receipt_conditioned` | 80 | `picard-noro-regime1-exploratory-v1:12` | `13cf59db-2cde-4547-8c36-4572ae2576f8` | `picard-noro-regime1-exploratory-v1-food_only_receipt_conditioned-20261230-171247` | 80/80 SUCCEEDED; parent SUCCEEDED |

Final child-status counts were `{'SUCCEEDED': 580}`. Across all production array children, `580/580` succeeded and `0` failed finally. Mechanistic repo taxonomy counts over all completed attempts were `{'ok': 580}`; retried children `0`. The standalone classifier report's overall counts were `{'ok': 580}`, with `0` jobs ever Spot-reclaimed and `0` jobs ever OOM-classified. There were zero resubmissions outside the original five arrays.

## Completion-marker reuse

Exactly `44` matrix artifacts retain original canary Batch lineage: 24 in `N1_hand_wash` and 5 in each of the other four blocks. Exactly `536` artifacts were newly executed by the production arrays, and `0` have unknown lineage. The corresponding `44/44` production children have CloudWatch `SKIP ... already uploaded` evidence in their final-attempt logs. This is deterministic completion-marker reuse as designed, not missing production coverage.

## Artifact and provenance contract

Measured across the production prefix:

- S3 contains `1160` objects: `580` compact cell JSONs plus `580` evidence zips, totaling `59561764` bytes. Failure-prefix objects: `0`. Unexpected objects: `0`. Exact keys, byte counts, ETags, SHA-256/MD5 digests, lineage, and wall clocks are in `matrix580_provenance_audit.json` and `matrix580_s3_objects.json`.
- Matrix completeness: `{'cells_present': 580, 'expected_cells': 580, 'matrix_complete': True, 'missing_indexes': [], 'extra_indexes': []}`. JSON ETag mismatches: `[]`; zip ETag mismatches: `[]`.
- Evidence zip contract counts: `run_spec.json` `580/580`, `summary.json` `580/580`, `timeseries.json` `580/580`; timeseries mismatches `[]`.
- Epoch counts: `{'168': 464, '176': 116}` (168 epochs on four hulls, 176 on Explorer, as designed).
- Exact image/source/tree/queue/compute provenance held in `580/580` artifacts. Instance types: `{'c7i.12xlarge': 102, 'c6i.8xlarge': 19, 'c7i.4xlarge': 290, 'c7a.4xlarge': 169}`.
- Raw artifact hash uniqueness `580/580`; coordinate-stripped scientific payload hash uniqueness `487/580`.
- Arm/hull coverage is complete on all five hulls: `N1_hand_wash` 66 cells/hull (30 nonfood + 20 unconditional food + 16 receipt-conditioned food), `N1_hw_gi_spec_098` 30 cells/hull, and `N2_hw_flush_johnson_hi` 20 cells/hull.
- Every per-cell coordinate, config-witness, reconciliation, AGE-ineligible-report, VSP §7.3.1, Day-5 exclusion, provenance, and audit-count check passed without a per-cell error. The only canonical validator error is the global scientific-payload duplication invariant analyzed below.

## Scientific-payload nondegeneracy failure localization

Measured exactly as implemented:

- Raw artifact hashes are unique for `580/580` cells, but coordinate-stripped scientific payload hashes are unique for only `487/580` cells.
- There are `5` duplicate scientific-payload groups containing `98` cells (`93` excess duplicates). Every one is a `food_only_unconditional` / `N1_hand_wash` cell with `ever_infected=0`, `reported_total=0`, `food3_lots_minted=0`, `food3_servings_served=0`, and zero food/fomite/flush route counts.
- The unconditional food stratum minted zero lots in `100/100` cells and recorded zero infections in `100/100` cells. The two zero-infection unconditional cells outside the duplicate groups (matrix indexes `407` and `426`) differ in stoplight/trigger status; the other `98` share one of five all-zero hull-specific scientific payloads.
- Exact artifact keys, raw hashes, evidence zips, provenance, and completion-marker lineage remain distinct and complete. The frozen validator does not exempt zero-infection duplication, so `matrix580_validation.json` remains `valid: false`; this readout does not relax that outcome.

Inference boundary: the duplication is consistent with independent seeds realizing the same all-zero scientific outcome after seed/run/wall-clock identity is stripped, not with duplicated raw uploads. Whether the frozen full-matrix nondegeneracy rule should treat zero-inflation this way in a future design is an open validation-design question, not a defect repair made or assumed here. Because the unconditional food pathway minted no lot, these cells do not exercise the food transmission pathway and cannot support a transmission-blocker claim.

## Canonical scientific readout

### Dual A3 estimands

These are diagnostic estimands emitted by the frozen reducer; the reducer does not encode an A3 pass/fail promotion gate.

| Arm | Rows | A3-1 pre-censoring AGE-reportable | A3-1 uncensored all-symptomatic | A3-2 onboard right-censored | A3-2 onboard AGE-reportable |
|---|---:|---:|---:|---:|---:|
| `N1_hand_wash` | 150 | 0.561079 [0.55163, 0.570484] | 0.373141 [0.365679, 0.380664] | 0.30869 [0.303954, 0.313466] | 0.462978 [0.456697, 0.46927] |
| `N1_hw_gi_spec_098` | 150 | 0.563558 [0.554111, 0.572958] | 0.37547 [0.367989, 0.383011] | 0.309754 [0.305003, 0.314546] | 0.464271 [0.457977, 0.470576] |
| `N2_hw_flush_johnson_hi` | 100 | 0.564303 [0.552569, 0.575966] | 0.377132 [0.367828, 0.386527] | 0.310105 [0.304182, 0.316091] | 0.464847 [0.456995, 0.472717] |

### Complement-weighted A5 bootstrap

| Arm | Posted rows | Zero-crew posted rows | Seed clusters | Complement-weighted pooled A5 | Bootstrap 95% CI | +inf bootstrap fraction | Frozen `[2.5, 4.5]` band |
|---|---:|---:|---:|---:|---:|---:|---|
| `N1_hand_wash` | 75 | 4 | 29 | 3.536835 | [3.020514, 4.124884] | 0 | PASS |
| `N1_hw_gi_spec_098` | 76 | 1 | 29 | 3.348834 | [2.782422, 3.966413] | 0 | PASS |
| `N2_hw_flush_johnson_hi` | 50 | 2 | 19 | 3.584804 | [2.896375, 4.396762] | 0 | PASS |

Per-hull point estimates and frozen-band outcomes:

| Arm | Expedition | Classic | Spirit | Explorer | Mega |
|---|---:|---:|---:|---:|---:|
| `N1_hand_wash` | 4.611111 (FAIL, n=20) | 3.174562 (PASS, n=17) | 3.217362 (PASS, n=14) | 3.552309 (PASS, n=14) | 4.005687 (PASS, n=10) |
| `N1_hw_gi_spec_098` | 4.15 (PASS, n=20) | 2.897357 (PASS, n=17) | 3.208044 (PASS, n=14) | 3.464913 (PASS, n=15) | 3.630126 (PASS, n=10) |
| `N2_hw_flush_johnson_hi` | 3.216667 (PASS, n=12) | 2.517656 (PASS, n=13) | 3.409237 (PASS, n=10) | 4.135317 (PASS, n=10) | 6.013559 (FAIL, n=5) |

### Food-only posting by conditioning

Hard gates are exactly the frozen implemented gates: posting rate <= 0.50, max hull posting <= 0.625, food route share >= 0.35, secondary fomite+flush share <= 0.55, zero crew-only leaks, zero AGE-ineligible reports, and zero HVAC airborne infections.

| Stratum | Rows | Posted rows | Posting rate | Wilson 95% CI | Max hull posting | Food route share | Fomite+flush share | Crew-only leaks | AGE-ineligible reports | HVAC zero | Hard parity gate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| `unconditional` | 100 | 0 | 0 | [0, 0.036993] | 0 | 0 | 1 | 0 | 0 | True | FAIL |
| `receipt_conditioned_0xF00D` | 80 | 60 | 0.75 | [0.645153, 0.831938] | 0.875 | 0.126454 | 0.72097 | 2 | 0 | True | FAIL |

Exact frozen-gate failure decomposition: `unconditional` passes the posting ceilings, crew-leak, AGE-ineligible, and HVAC-zero clauses but has zero total route events, so the implemented food share is `0` (< 0.35) and the implemented secondary fomite+flush share is `1` (> 0.55). `receipt_conditioned_0xF00D` fails posting rate (`0.75 > 0.50`), max hull posting (`0.875 > 0.625`), food route share (`0.126454 < 0.35`), secondary fomite+flush share (`0.720970 > 0.55`), and crew-only leaks (`2 != 0`, matrix indexes `554` and `567`); it passes AGE-ineligible and HVAC-zero clauses.

`unconditional` minted 0 lots, served 0 servings, produced 0 primary food onsets (Day0–2 share n/a), and produced 0 secondary nonfood onsets (secondary/primary n/a); `receipt_conditioned_0xF00D` minted 80 lots, served 208309 servings, produced 4440 primary food onsets (Day0–2 share 0.879505), and produced 25240 secondary nonfood onsets (secondary/primary 5.684685).

ADV-134 secondary fomite-cascade spatial-hub telemetry is **not valid as a null result**. Measured across all 580 artifacts, `by_pathway` is nonempty in 480 cells and contains pathogen-suffixed keys such as `fomite:norwalk_gi` (`139,206` total events) and `flush_aerosol:norwalk_gi` (`386` total events), while the engine classifier exact-matches only bare `fomite`/`flush_aerosol` and bare food names. Consequently every artifact has empty `by_spatial_hub` and `by_cleaning_cadence`, and recorded `total_fomite_flush_events` is zero despite `139,592` fomite/flush-suffixed events (`88,083` on Days 3–6) under a suffix-normalized sensitivity reading. Recorded `total_secondary_events` (`202,008` across all cells; `46,246` in food strata) also includes `6,471` food/common-source-suffixed events because the same exact-string mismatch bypasses the food exclusion. This is a measured telemetry classification defect/contract mismatch, not evidence that fomite-flush cascades were absent. No corrected spatial-hub surface is reconstructed here; exact evidence is in `matrix580_fomite_cascade_telemetry_audit.json`.

## Timing, cost, and ETA accuracy

| Quantity | Canary-based pre-production inference | Measured production fact | Comparison |
|---|---:|---:|---:|
| Inner cell-hours, all 580 unique cells including original canary lineage | 23.786 | 20.260917 | ratio 0.8518 |
| Successful Batch slot-hours, end-to-end unique matrix | 25.189 | 21.096338 | ratio 0.8375 |
| Production marginal successful Batch slot-hours | n/a | 19.934778 | ratio vs 25.189 0.7914; includes only 0.016440 h of no-op skips |
| Production gross Batch slot-hours, all attempts | 33.596 if canary retry ratio repeated | 19.934778 | ratio 0.5934 |
| Submit-to-last-stop wall clock | 15–45 min planning range | 18.913 min | inside range: True |
| Direct slot-cost range at frozen $0.02–$0.04/vCPU-h assumption, end-to-end unique successful slots | $0.50–$1.01 | $0.42–$0.84 | cost rate is an assumption, not a live measured price |
| Direct slot-cost range, production gross attempts | $0.67–$1.34 if canary retry ratio repeated | $0.40–$0.80 | memory packing may raise instance-hour cost up to roughly 2x |

Measured production wall-clock bounds: earliest parent creation `2026-12-30T17:12:18.436000Z`, first child attempt start `2026-12-30T17:15:30Z`, latest child stop `2026-12-30T17:31:13.198000Z`. First-start-to-last-stop wall clock was `15.720` minutes. Production marginal successful slot-hours exclude the original canary computation only in lineage, not in the Batch occupation measurement; the end-to-end unique-matrix comparison adds the measured 1.178 canary successful slot-hours and subtracts the production no-op skip occupation.

## Measured facts vs inference / hypothesis

**Measured facts**

- Exact pinned image, source SHA, tree SHA, queue, prefix, and compute environment matched in `580/580` artifacts.
- All five hulls, all three nonfood arms, and both food conditioning strata completed. Artifact completeness, evidence-zips, coordinates, provenance pins, reconciliation, AGE-ineligible exclusion, VSP audit, and Day-5 exclusion passed in `580/580` cells.
- Canonical full-matrix validation is `valid: false` only because coordinate-stripped scientific payload hashes are duplicated; raw artifact hashes are unique in `580/580` cells.
- Batch final failures `0`, retries `0`, Spot reclaims `0`, OOMs `0`, timeouts `0`, attempt classes `{'ok': 580}`, and failure-prefix objects `0`.
- `44` canary artifacts were reused through completion markers and `44/44` corresponding production children have explicit `SKIP` log evidence; `536` artifacts were newly production-executed.
- Scientific gate outcomes are exactly those reported above: pooled A5 is inside the frozen band for all three arms; per-hull A5 is outside the band for `N1_hand_wash`/expedition (`4.611111`) and `N2_hw_flush_johnson_hi`/mega (`6.013559`); food hard parity fails in both strata; dual A3 values are diagnostic estimands.
- The unconditional food stratum minted `0` lots and recorded `0` infections in `100/100` cells, so that stratum did not exercise the food transmission pathway.
- The ADV-134 spatial-hub/cleaning-cadence cascade telemetry is a measured exact-string classification defect/contract mismatch, not a true null: `0/580` cells have nonempty hub or cadence maps while fomite/flush-suffixed pathway events are present.
- Measured production submit-to-last-stop wall clock was `18.913` minutes and production gross Batch occupation was `19.934778` slot-hours.

**Inference / hypothesis**

- Direct dollar figures use the frozen canary assumption of `$0.02–$0.04` per vCPU-hour, not a live measured Spot price; memory packing can make instance-hour cost up to roughly twice direct slot-hour cost.
- Lower-than-central slot-hours are consistent with stable Spot capacity and completion-marker reuse, but this is operational inference, not a causal measurement.
- The duplicated scientific payloads are consistent with independent unscreened-food seeds realizing identical all-zero outcomes after identity fields are stripped; this is an inference from their localization and raw-artifact uniqueness, not a loosened validator result.
- The food conditioned/unconditional contrast diagnoses receipt screening and secondary amplification structure; because receipt-conditioned seeds were pre-screened positive and unconditional seeds were unscreened, it is not a causal operating-point recommendation and does not promote `N1_hand_wash` beyond its already declared campaign baseline role.

**Open questions affecting Regime 2 readiness**

1. Whether full-matrix scientific-payload nondegeneracy should remain an unqualified hard failure when zero-infection cells coincide after identity stripping is an owner/validation-design decision. In this readout the frozen failure stands.
2. The ADV-134 cascade classifier mismatch requires a separate code-repair decision. It is also unresolved whether the evidence zips retain enough per-event zone/pathway detail to recompute the spatial-hub surface or whether affected cells must be rerun after repair.
3. The unconditional food stratum did not mint a lot in any seed/hull cell. Regime 2 cannot treat that stratum as a measured food-transmission exposure surface without a design decision about unscreened receipt incidence/seed count.
4. Receipt-conditioned food hard parity fails five frozen clauses, including high posting and secondary fomite+flush dominance; the structural interpretation is unresolved.
5. Pooled A5 passes all three arms, but the expedition baseline and mega flush-arm per-hull points exceed the frozen band; hull-specific tail behavior remains unresolved.
6. This campaign does not access or score sealed/holdout anchors, does not change `crusher_labs/config.yaml`, does not promote an operating point, and does not authorize Regime 2.

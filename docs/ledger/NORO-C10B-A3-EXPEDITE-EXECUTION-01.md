# NORO-C10B-A3-EXPEDITE-EXECUTION-01
**Date:** 2026-12-29
**Commit:** 9f2262a8ca0ac4222ab4d4406deae035e94e0383
**Pathogens:** norwalk_gi
**Status:** measured
**Measured at:** 9f2262a8ca0ac4222ab4d4406deae035e94e0383

Measured execution of the frozen exploratory diagnostic `noro_c10b_a3_expedite_ablation`, successor to halted C10 (PR #1619). This is not a confirmatory promotion bundle, theta lock, certification, parameter fit, or held-out-anchor score. No `crusher_labs/`, `engines/`, or `data/` files were edited.

## Verdict

**C10b completed the full 408-cell matrix with exact provenance, but all five arm specs fail the frozen gates.** The operational canary, frozen 36-cell scientific canary, and six production arrays all completed successfully. Scientific canary validation passed `valid: true`, authorizing production. Full-matrix validation also passed `valid: true` for `408/408` cells with zero duplicate scientific payloads, zero AGE-ineligible reports, exact provenance, and `matrix_complete: true` production reduction. The failure is therefore scientific rather than infrastructural: A3 runtime remains below the `[0.35, 0.45]` construction band in every arm, and the restored `food_only_parity` stratum fails posting-rate and route-share gates. No operating point is validated or promoted.

## Frozen execution provenance

- Frozen source commit: `9f2262a8ca0ac4222ab4d4406deae035e94e0383`.
- Immutable image: `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:0375e51e9f1a0a14f045ba83d7c1bd92b7a12bb16b214a1331fbdccdcac7ef24`.
- Base/overlay tree SHA-256: `bf0689b1861f4afdbb09427d1442a9fc47e6c3620fceb0adcfa599542af57b14`.
- Unified runtime tree SHA-256: `6f60857468941877f3b021ddd8adc37e61a5e749b04bb6f7e5a05eb3a60c608a`.
- AWS account `994254241749`, region `us-east-1`, queue `picard-campaign-queue`, compute environment `picard-abm-campaign-spot`, bucket `crusherbucket-994254241749-us-east-1-an`, prefix `campaign/noro_c10b_a3_expedite_ablation/`.
- Numeric pins are exact in every measured artifact: `NPY_DISABLE_CPU_FEATURES=X86_V3,X86_V4,AVX512_ICL,AVX512_SPR`, `OPENBLAS_CORETYPE=NEHALEM`, `OPENBLAS_NUM_THREADS=1`, and `PYTHONHASHSEED=1`.
- Full 408-artifact provenance audit passes with zero errors: every artifact carries the immutable image digest, source SHA, runtime tree SHA, overlay tree SHA, queue/compute-environment identity, IMDS instance provenance, and matching S3 ETag/md5 integrity evidence. Instance types were `c7i.4xlarge` (325), `c6i.8xlarge` (71), and `c7a.4xlarge` (12).

## Preflight and canary execution

The design remained exactly 408 cells: six disjoint blocks cover matrix indices `0..407`; the frozen scientific canary is indices `0..35`. Launch Gate Tiers 1, 1.5, 2, and 3 passed before submission. The immutable digest was built from clean post-PR-#1622 `main` at `9f2262a8ca0ac4222ab4d4406deae035e94e0383` and recorded before the operational canary. The first operational submission waited `68` minutes for Spot capacity, then ran successfully; the user explicitly chose to keep waiting rather than resubmit the pre-artifact job to On-Demand.

AWS submissions through `scripts/campaign submit`:

| Stage | Block | Jobdef revision | AWS Batch job ID | Final status |
|---|---|---:|---|---|
| operational canary | `N0_baseline` | 1 | `9aad6ed6-626b-4cf7-bb48-6ec402b20367` | SUCCEEDED |
| scientific canary | `N0_baseline` | 2 | `d1770d83-0e5b-4978-aaf2-af645740b80a` | 6/6 SUCCEEDED |
| scientific canary | `N1_hand_wash` | 3 | `a9c830a2-8cef-4e2a-b289-36924f9c36d7` | 6/6 SUCCEEDED |
| scientific canary | `N2_wet_unit_flush_low` | 4 | `f113a3e6-cfab-4808-b39f-2ff1384c2c5a` | 6/6 SUCCEEDED |
| scientific canary | `N2_wet_unit_flush_johnson_hi` | 5 | `6ddac8a9-77cc-45ac-b73a-9204739fdc2c` | 6/6 SUCCEEDED |
| scientific canary | `N3_rot0` | 6 | `7d27c350-0840-4c47-acd3-18e773b15598` | 6/6 SUCCEEDED |
| scientific canary | `food_only_parity` | 7 | `717867b0-dead-4fe0-9157-da38535c9757` | 6/6 SUCCEEDED |
| production | `N0_baseline` | 8 | `f03101d1-7cdd-4a23-8fda-3f4c993ac995` | 90/90 SUCCEEDED |
| production | `N1_hand_wash` | 9 | `d0f16e8d-11e9-469b-adae-a35e2b6d613e` | 90/90 SUCCEEDED |
| production | `N2_wet_unit_flush_low` | 10 | `77aac91b-46ad-47d8-9ced-365d54cd54c9` | 45/45 SUCCEEDED |
| production | `N2_wet_unit_flush_johnson_hi` | 11 | `88df1656-3060-43ef-af18-604d75a3339f` | 45/45 SUCCEEDED |
| production | `N3_rot0` | 12 | `934ca80e-0de2-4f80-90ac-70dbd2e4e7a0` | 90/90 SUCCEEDED |
| production | `food_only_parity` | 13 | `8c57364d-6b9b-4729-a21c-3858759a103a` | 48/48 SUCCEEDED |

The operational canary measured index 0. The scientific `N0_baseline` array reused that same-key completion marker under the same immutable image/provenance; the other 35 scientific canary artifacts were newly measured. Production arrays were submitted as complete block arrays after the scientific canary passed, intentionally reusing all 36 scientific-canary completion markers; 372 production cells were newly measured. Provenance source counts are exactly `operational_canary_reused=1`, `scientific_canary_reused=35`, and `production_executed=372`. There were 444/444 successful scientific plus production array children, zero retries, zero failed children, zero missing artifacts, and zero objects under failure prefixes.

Timing: scientific canary submission-to-last-child completion was `501.194` seconds. Production submission-to-last-child completion was `1246.913` seconds. Per-cell artifact wall clocks across all 408 artifacts have median `191.05` seconds, mean `174.74` seconds, and maximum `544.9` seconds.

Machine evidence:

- `campaigns/noro/c10b_a3_expedite_ablation/receipts/image_build_provenance.json`
- `campaigns/noro/c10b_a3_expedite_ablation/receipts/operational_canary_validation.json`
- `campaigns/noro/c10b_a3_expedite_ablation/receipts/scientific_canary_validation.json`
- `campaigns/noro/c10b_a3_expedite_ablation/receipts/scientific_canary_batch_execution_manifest.json`
- `campaigns/noro/c10b_a3_expedite_ablation/receipts/scientific_canary_provenance_audit.json`
- `campaigns/noro/c10b_a3_expedite_ablation/receipts/scientific_canary_s3_objects.json`
- `campaigns/noro/c10b_a3_expedite_ablation/receipts/scientific_canary_degeneracy_detail.json`
- `campaigns/noro/c10b_a3_expedite_ablation/receipts/matrix408_validation.json`
- `campaigns/noro/c10b_a3_expedite_ablation/receipts/matrix408_batch_execution_manifest.json`
- `campaigns/noro/c10b_a3_expedite_ablation/receipts/matrix408_provenance_audit.json`
- `campaigns/noro/c10b_a3_expedite_ablation/receipts/matrix408_s3_objects.json`
- `campaigns/noro/c10b_a3_expedite_ablation/receipts/matrix408_degeneracy_detail.json`
- `campaigns/noro/c10b_a3_expedite_ablation/receipts/reduction_matrix408/c10b_a3_expedite_ablation_run_summary.csv`
- `campaigns/noro/c10b_a3_expedite_ablation/receipts/reduction_matrix408/c10b_a3_expedite_ablation_evaluation.json`
- `campaigns/noro/c10b_a3_expedite_ablation/receipts/firewall_immutability.json`

## Full-matrix gate outcome

All five arms fail the frozen arm gates. `recon_ok` is true in every arm and VSP §7.3.1 violations are zero, so the failure is not missing evidence, malformed artifacts, reconciliation failure, or sanitary-topology witness failure.

| Arm | Rows | VSP-posted | Primary pooled A5 | Explorer A5 median/pooled | Expedition A5 median/pooled | Pooled A3 [Wilson 95%] | Median A3 | A3 n | Gates |
|---|---:|---:|---:|---|---|---|---|---:|---|
| `N0_baseline` | 90 | 56 | 3.124770 | 3.862980/3.040333 | 6.333333/3.862069 | 0.327501 [0.321416, 0.333644] | 0.332665 | 55 | fail |
| `N1_hand_wash` | 90 | 40 | 3.225460 | 3.249347/3.192821 | 4.750000/3.442308 | 0.325751 [0.318042, 0.333554] | 0.327394 | 40 | fail |
| `N2_wet_unit_flush_low` | 45 | 29 | 2.386237 | 3.712698/2.317162 | 6.000000/3.303571 | 0.323261 [0.315356, 0.331269] | 0.323333 | 28 | fail |
| `N2_wet_unit_flush_johnson_hi` | 45 | 30 | 2.620873 | 2.490582/2.617423 | 4.166667/2.777778 | 0.319615 [0.311866, 0.327465] | 0.324006 | 29 | fail |
| `N3_rot0` | 90 | 48 | 2.435309 | 3.323937/2.329342 | 3.500000/3.257576 | 0.323020 [0.316522, 0.329587] | 0.332237 | 47 | fail |

`A3 n` is the passenger-driven VSP-posted denominator; crew-only postings are excluded before A3/A5 gate evaluation. The A3 result is consistent across arms: pooled A3 is `0.319615–0.327501` and median A3 is `0.323333–0.332665`, all below the frozen lower bound `0.35`. Every pooled Wilson interval is entirely below `0.35`. `age_ineligible_reported_total` is zero in every arm. Caregiver-expedited reports are exercised in every arm (`1651–2949` total reports), so the measured shortfall is not explained by an absent caregiver channel.

## Restored food-only parity outcome

The C10 halt cause is repaired as an execution/degeneracy matter: pre-voyage `0xF00D` receipt-positive seeds mint provisioned lots, canary food cells are nonzero, and full-matrix scientific payload hashes are unique. However, the restored stratum fails the frozen parity gate:

| Criterion | Measured | Frozen threshold | Result |
|---|---:|---:|---|
| Posting rate | 0.854167 | `<= 0.500000` | fail |
| Maximum per-hull posting rate | 1.000000 | `<= 0.625000` | fail |
| Crew-only leaks | 0 | `0` | pass |
| AGE-ineligible reports | 0 | `0` | pass |
| Food route share | 0.164826 | `>= 0.350000` | fail |
| Secondary fomite+flush share | 0.697490 | `<= 0.550000` | fail |
| HVAC airborne count | 0 | `0` | pass |

Per-hull posting rates are `explorer_seas_06 = 1.000000` (`16/16`), `mega_cruise_5000 = 0.875000` (`14/16`), and `expedition_cruise_450 = 0.687500` (`11/16`). Thus food-seeded voyages post far above the frozen ceiling and only `16.48%` of route-attributed infections are food-route, while `69.75%` are secondary fomite/flush. This is a measured food-parity gate failure, not another zero-inflation halt.

## Mechanism-resolved orthogonal contrasts

The production reduction used frozen paired-CRN sign-flip permutation tests (`2000` resamples). These are exploratory diagnostics and are not multiplicity-adjusted confirmatory hypotheses.

| Contrast | Hull | Endpoint | Mean paired delta | Frozen permutation p |
|---|---|---|---:|---:|
| N1 vs N0 | `explorer_seas_06` | passenger reported AR | -0.012501 | 0.000500 |
| N1 vs N0 | `explorer_seas_06` | fomite route count | -184.533333 | 0.001000 |
| N1 vs N0 | `mega_cruise_5000` | passenger reported AR | -0.007280 | 0.004998 |
| N1 vs N0 | `mega_cruise_5000` | fomite route count | -154.300000 | 0.004498 |
| N1 vs N0 | `expedition_cruise_450` | passenger reported AR | -0.007889 | 0.010495 |
| N1 vs N0 | `expedition_cruise_450` | fomite route count | -8.266667 | 0.018991 |
| N2 Johnson-hi vs N0 | `explorer_seas_06` | flush-aerosol route count | 1.866667 | 0.002499 |
| N2 Johnson-hi vs N0 | `mega_cruise_5000` | flush-aerosol route count | 1.733333 | 0.001499 |
| N2 Johnson-hi vs N0 | `expedition_cruise_450` | flush-aerosol route count | 0.066667 | 1.000000 |
| N2 Johnson-hi vs N2 low | `explorer_seas_06` | flush-aerosol route count | 1.866667 | 0.002999 |
| N2 Johnson-hi vs N2 low | `mega_cruise_5000` | flush-aerosol route count | 1.733333 | 0.001999 |
| N2 Johnson-hi vs N2 low | `expedition_cruise_450` | flush-aerosol route count | 0.066667 | 1.000000 |
| N3 rot0 vs N0 | `explorer_seas_06` | passenger reported AR | -0.009245 | 0.003498 |
| N3 rot0 vs N0 | `mega_cruise_5000` | passenger reported AR | -0.001253 | 0.494253 |
| N3 rot0 vs N0 | `expedition_cruise_450` | passenger reported AR | -0.000889 | 0.815092 |

Bounded interpretation:

- **N1 sanitary-exit hand washing is the clearest operational intervention signal.** Passenger reported AR decreases directionally on all three hulls (`-0.012501`, `-0.007280`, `-0.007889`) and fomite route counts decrease on all three hulls (`-184.53`, `-154.30`, `-8.27` mean paired differences). The effect does not repair the frozen A3/A5 gate failures.
- **N2 Johnson-hi fires the intended flush-aerosol route contrast.** Versus both N0 and N2-low, flush-aerosol route counts increase on Explorer (`+1.87`) and mega-cruise (`+1.73`) with frozen permutation p-values below `0.003`. It does not produce a robust cross-hull passenger-reporting or A5 operational effect.
- **N2-low versus N0 has no robust cross-hull operational effect** in this matrix.
- **N3 dining-rotation-zero is not robust across hulls.** Passenger reported AR falls on Explorer (`-0.009245`, `p=0.003498`) but does not replicate on mega-cruise or expedition; crew reported AR moves slightly upward on mega-cruise (`+0.003270`, `p=0.029498`).

## Governance invariants

`crusher_labs/config.yaml` remains at `sanitary_visit_mode: "none"`. `docs/norovirus/c5_confirmatory_n20_run_summary.csv` remains bit-identical at SHA-256 `35fd164dd496f092fd9849f900c5efbc8feefcd4f472ef47b236cb5ff85d652f`. `GM-BLIND-VAL-02` remains sealed with `theta_lock.theta: null`. No COVID, flu, or Norovirus confirmatory promotion was triggered. No `covid.H5`, `covid.T3`, *Greg Mortimer*, Isakbaeva Day-5 cabinmate OR, or other held-out anchor was touched or scored. `firewall_immutability.json` passes with zero forbidden source-tree changes.

## Interpretation and next decision

C10b establishes three measured facts. First, the execution machinery is sound at full scale: the frozen 408-cell matrix is complete, nondegenerate, provenance-exact, retry-free, and reducible. Second, the Option A1-expedite reporting repair succeeds at its hard safety invariant — zero AGE-ineligible reports — but does not reconstruct the frozen `[0.35, 0.45]` A3 construction band in any arm. Third, pre-voyage receipt screening fixed C10's all-zero food-canary degeneracy, but the resulting food-only parity arm fails the frozen posting/route-share contract.

The single open decision is whether to re-freeze a successor around a bounded reporting-channel attribution audit or reject the C10 construction-band contract before any further ablation. A successor may not tune constants to the gate, may not score held-out anchors, and may not treat this exploratory diagnostic as an operating-point promotion. C10b should not be rerun verbatim: the measured matrix is complete and the existing S3 prefix must not be overwritten or mixed.

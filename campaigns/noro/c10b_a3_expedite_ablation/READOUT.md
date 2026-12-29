# C10b A3-Expedite Execution Readout

> **Status:** measured full matrix — gate-failed exploratory diagnostic; no operating-point promotion.

## Result

The complete 408-cell C10b matrix executed on AWS Batch and passed every artifact, nondegeneracy, provenance, reconciliation, AGE-ineligible-report, and reduction completeness check. The scientific result is nevertheless **gate-failed**:

- `matrix408_validation.json`: `valid: true`, `408/408` cells present, zero errors, zero duplicate raw or coordinate-stripped scientific payload hashes.
- `matrix408_provenance_audit.json`: pass with zero errors across all 408 artifacts; source distribution is exactly `1` operational-canary reuse, `35` scientific-canary reuses, and `372` production executions.
- `matrix408_batch_execution_manifest.json`: all `444/444` scientific plus production array children SUCCEEDED; zero retries, zero failed children, zero failure-prefix objects.
- `matrix408_s3_objects.json`: `816` objects = `408` compact cell JSON receipts + `408` evidence zips.
- Production reduction: `matrix_complete: true`, `408/408` rows, no smoke sample, no partial reduction.

All five arm specs fail their frozen arm gates. The dominant common failure is A3 runtime: pooled and median values remain below the `[0.35, 0.45]` construction band in every arm even though `age_ineligible_reported_total` is zero everywhere. The restored `food_only_parity` stratum is scientifically nondegenerate but fails the frozen posting-rate and route-share gates.

## Arm gates

| Arm | Rows | VSP-posted | Primary pooled A5 | Explorer A5 median/pooled | Expedition A5 median/pooled | Pooled A3 [Wilson 95%] | Median A3 | A3 n | Gates |
|---|---:|---:|---:|---|---|---|---|---:|---|
| `N0_baseline` | 90 | 56 | 3.124770 | 3.862980/3.040333 | 6.333333/3.862069 | 0.327501 [0.321416, 0.333644] | 0.332665 | 55 | fail |
| `N1_hand_wash` | 90 | 40 | 3.225460 | 3.249347/3.192821 | 4.750000/3.442308 | 0.325751 [0.318042, 0.333554] | 0.327394 | 40 | fail |
| `N2_wet_unit_flush_low` | 45 | 29 | 2.386237 | 3.712698/2.317162 | 6.000000/3.303571 | 0.323261 [0.315356, 0.331269] | 0.323333 | 28 | fail |
| `N2_wet_unit_flush_johnson_hi` | 45 | 30 | 2.620873 | 2.490582/2.617423 | 4.166667/2.777778 | 0.319615 [0.311866, 0.327465] | 0.324006 | 29 | fail |
| `N3_rot0` | 90 | 48 | 2.435309 | 3.323937/2.329342 | 3.500000/3.257576 | 0.323020 [0.316522, 0.329587] | 0.332237 | 47 | fail |

A5 is evaluated on the primary Explorer/expedition hulls with `mega_cruise_5000` diagnostic-only pending `ADV-117`. `A3 n` is the passenger-driven VSP-posted denominator; crew-only postings are excluded before A3/A5 gate evaluation, which is why it can be one row below the raw VSP-posted count. No arm passes the joint A5/A3/VSP §7.3.1/reconstruction contract, even where one individual hull or pooled component is inside band.

## Restored food-only parity gate

`food_only_parity` is now nonzero and nondegenerate: the canary confirmed provisioned-lot minting, and the full stratum has `48/48` rows. It nevertheless fails the frozen parity gate:

| Criterion | Measured | Frozen threshold | Result |
|---|---:|---:|---|
| Posting rate | 0.854167 | `<= 0.500000` | fail |
| Maximum per-hull posting rate | 1.000000 | `<= 0.625000` | fail |
| Crew-only leaks | 0 | `0` | pass |
| AGE-ineligible reports | 0 | `0` | pass |
| Food route share | 0.164826 | `>= 0.350000` | fail |
| Secondary fomite+flush share | 0.697490 | `<= 0.550000` | fail |
| HVAC airborne count | 0 | `0` | pass |

Per-hull posting rates are `explorer_seas_06 = 1.000000`, `mega_cruise_5000 = 0.875000`, and `expedition_cruise_450 = 0.687500`. Thus the pre-voyage seed screen repaired C10's all-zero food-canary degeneracy, but the resulting food-only outbreaks post too often and propagate too much through secondary fomite/flush routes under the frozen contract.

## Mechanism-resolved orthogonal contrasts

The table quotes the frozen paired-CRN permutation tests (`2000` resamples) for the main operational endpoints. These are exploratory diagnostics, not multiplicity-adjusted confirmatory hypotheses.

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

Interpretation bounded to those diagnostics:

- **N1 sanitary-exit hand washing is the clearest operational intervention signal.** It reduces passenger reported AR directionally on all three hulls and reduces fomite route counts on all three hulls; the effect is smallest on `expedition_cruise_450`.
- **N2 Johnson-hi wet-unit flush aerosolization fires the intended route contrast.** Flush-aerosol route counts increase versus both N0 and N2-low on `explorer_seas_06` and `mega_cruise_5000`, but this route-level effect does not translate into a robust passenger-reporting or A5 operational difference.
- **N2-low versus N0 has no robust cross-hull operational effect** in this matrix.
- **N3 dining-rotation-zero is not a robust cross-hull operational effect.** Passenger reported AR falls on Explorer only, while mega/expedition do not replicate that effect.

## Consequence

C10b is a complete measured falsification of the frozen gate contract for the current Option A1-expedite configuration, not a certification. It does not promote `crusher_labs/config.yaml`, does not validate an operating point, does not score held-out anchors, and does not touch `GM-BLIND-VAL-02`.

## Next decision

Decide whether to re-freeze a successor around a bounded reporting-channel attribution audit or reject the C10 construction-band contract before any further ablation. The immediate blocker is not missing data: it is the measured A3 under-reporting band failure shared by all arms, with the food-parity posting/route-share failure as the second unresolved diagnostic.

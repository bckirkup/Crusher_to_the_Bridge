# NORO-C5-CONFIRMATORY-N20 full-matrix readout

> **Status:** Measurement of record for the frozen 296-cell confirmatory machinery matrix.

**Date:** 2026-12-25
**Measured at:** runtime source `9646d591423a3cbc6c42bd33e148a9eb7fe3e2f9`
**Submission host:** merged `origin/main` `447c82c9b812e62ea94872dcbbec832c2001525a`
**Runtime image:** `noro-wave3-9646d591-20261225205831` at `sha256:010dd7a18f295185a84644444ca1c6b59ca14772f7c25d50a61d7cfb6388281d`
**Campaign:** `noro/c5_confirmatory_n20`, block `matrix`

This readout evaluates only the frozen `C1`–`C8` machinery gates in
`campaigns/noro/c5_confirmatory_n20/DESIGN.md`. It is not a production-config
promotion decision, does not modify `crusher_labs/config.yaml`, and does not
fit or change any epidemiological constant.

## Provenance Tier Legend (`ADV-043`)

Per `docs/norovirus/noro_external_evaluation_spec_2026_12_12.md`, every comparator and hull in this readout carries one of three explicit provenance badges:

- **`[Untouched Holdout]`**: *Isakbaeva et al.* (2005) Cruise 1 (`isakbaeva_c1`; strict temporal cabinmate SAR `C4`; Day-5 cabinmate OR remains strictly unscored).
- **`[In-Sample Diagnostic]`**: *Explorer of the Seas* (2006) (`explorer_seas_06`; `C2` Explorer A5 and `C3` Explorer non-food takeoff).
- **`[Context-Only]`**: Generic fleet archetypes (`classic_cruise_1900`, `mega_cruise_5000`, `expedition_cruise_450`), legacy-fleet `C1`/`C2`, Sukhrie `C5`, and safety/operational screens `C6`–`C8`.

## Verdict

**Zero of the two candidate arms passes all eight frozen gates.** Both arms
pass all safety gates (`C6`–`C8`) and the Sukhrie conservation/ratio gate
(`C5`). `arm_1_dw_rot0_k3` fails the legacy-fleet A5 median gate, Explorer
takeoff gate, and Isakbaeva strict temporal cabinmate-SAR gate.
`arm_3_dw_rot0_k1` fails only the Explorer takeoff gate. Because neither arm is
admissible under the frozen rule set, there is no promotion decision to make.

| Gate | `arm_1_dw_rot0_k3` | `arm_3_dw_rot0_k1` |
|---|---:|---:|
| C1 mega non-food VSP posting integrity | **PASS** — 10 passenger-driven postings, 0 crew-only leaks | **PASS** — 11 passenger-driven postings, 0 crew-only leaks |
| C2 legacy-fleet passenger-only median A5 | **FAIL** — median `5.7091`, required `[2.5, 4.5]`; 33 posted rows | **PASS** — median `3.8638`; 38 posted rows |
| C2 Explorer passenger-only median A5 | **PASS** — median `3.2957`; 10 posted rows | **PASS** — median `2.8826`; 11 posted rows |
| C3 Explorer non-food takeoff, exact binomial/Holm | **FAIL** — `8/20 = 0.40`, CP95 `[0.1912, 0.6395]`, Holm `p=0.2036` | **FAIL** — `5/20 = 0.25`, CP95 `[0.0866, 0.4910]`, Holm `p=0.5852` |
| C4 Isakbaeva strict temporal cabinmate SAR | **FAIL** — median `0.0948`, required `[0.10, 0.35]` | **PASS** — median `0.1102` |
| C5 Sukhrie ratio and conservation | **PASS** — non-food median ratio `0.0510`, food median ratio `0.0714`, unknown `0`, accounting conserved | **PASS** — non-food median ratio `0.0468`, food median ratio `0.0655`, unknown `0`, accounting conserved |
| C6 pathogen-free stoplight zero-event screen | **PASS** — `0/40` family events | **PASS** — `0/40` family events |
| C7 live VSP §7.3.1 audit | **PASS** — `148/148` valid witnesses, `0` violations | **PASS** — `148/148` valid witnesses, `0` violations |
| C8 galley crew segregation | **PASS** — `0` cabin deliveries, `0` emesis cleanups | **PASS** — `0` cabin deliveries, `0` emesis cleanups |
| **All eight gates** | **FAIL** | **FAIL** |

C6 remains an operational zero-event screen, not statistical proof that the
family-wise error rate is below 1%. With `0/40` events, the exact one-sided
95% upper bound is `0.0722` for each arm.

## Execution and artifact integrity

- Full AWS Batch array job
  `49e898f1-99e0-4a94-9e28-dbfa9368015e`, job definition
  `picard-noro-c5-confirmatory-n20:3`, array size `296`, final status
  `SUCCEEDED` with `296/296` children succeeded.
- Batch audit: `296` attempts, `296` classified `ok`, zero retries, zero
  Spot reclaims, zero OOMs, zero timeouts, zero other failures, and zero
  objects under the failure prefix.
- Indexes `0..19` validly reused the exact same-image operational/scientific
  canary completion markers; indexes `20..295` newly executed in the full
  array. Artifact provenance assigns exactly `1` operational-canary artifact,
  `19` scientific-canary artifacts, and `276` full-array artifacts.
- The S3 success root contains exactly `296` primary `c5_cell_*.json`
  artifacts and `296` evidence zips (`592` objects total, `26,847,655`
  bytes). All `296` downloaded primary artifact MD5 digests match their S3
  ETags.
- Exact-count reduction passed: `296/296` matrix indexes present, `296`
  unique run IDs, all coordinates matched, all line-list reconciliations
  passed, and all live VSP §7.3.1 witnesses were complete.
- Row wall clock over all cells: min `9.5 s`, median `84.3 s`, mean
  `126.507 s`, max `494.3 s`, sum `37,446.0 s`. Newly executed cells
  (`20..295`) sum to `35,069.9 s` row-wall time. The full-array child
  execution span was `621.482 s`; median Batch-minus-row overhead on newly
  executed cells was `4.6105 s`.
- IMDSv2 instance-type distribution across artifacts: `c7i.4xlarge=219`,
  `c7a.4xlarge=45`, `c7a.8xlarge=32`; CPU models were Intel Xeon Platinum
  8488C (`219`) and AMD EPYC 9R14 (`77`). This hardware spread is operational
  provenance, not a scientific covariate.

## Arm/hull non-food summary

| Arm | Hull | Rows | VSP posted | Epidemic took off | Median A5 posted | Pooled A5 posted |
|---|---|---:|---:|---:|---:|---:|
| `arm_1_dw_rot0_k3` | `classic_cruise_1900` | 20 | 14 | 8 | 3.8360 | 3.6543 |
| `arm_1_dw_rot0_k3` | `mega_cruise_5000` | 20 | 10 | 5 | 5.2831 | 5.0424 |
| `arm_1_dw_rot0_k3` | `explorer_seas_06` | 20 | 10 | 8 | 3.2957 | 1.8278 |
| `arm_1_dw_rot0_k3` | `isakbaeva_c1` | 20 | 10 | 4 | 6.3684 | 4.5224 |
| `arm_1_dw_rot0_k3` | `expedition_cruise_450` | 20 | 16 | 2 | 4.2000 | 3.9821 |
| `arm_3_dw_rot0_k1` | `classic_cruise_1900` | 20 | 15 | 6 | 3.1526 | 3.3337 |
| `arm_3_dw_rot0_k1` | `mega_cruise_5000` | 20 | 11 | 9 | 4.3286 | 3.8952 |
| `arm_3_dw_rot0_k1` | `explorer_seas_06` | 20 | 11 | 5 | 2.8826 | 2.1946 |
| `arm_3_dw_rot0_k1` | `isakbaeva_c1` | 20 | 13 | 5 | 3.9599 | 3.5194 |
| `arm_3_dw_rot0_k1` | `expedition_cruise_450` | 20 | 15 | 1 | 3.9000 | 4.4468 |

Expedition rows are `Fleet Expedition Reference` diagnostics only: they are
not silently included in the legacy-fleet C2 gate and are not used for arm
selection. In the expedition diagnostic breakdown, `arm_1` had `16/20`
passenger-driven postings and `0` crew-only leaks; `arm_3` had `14`
passenger-driven postings and `1` crew-only leak among `15` posted rows.

## Frozen diagnostics, not selection gates

Food-only parity on `mega_cruise_5000` posted in `7/8` rows for each arm.
Dominant-route decomposition over those rows remains fomite-led:

| Arm | Total dominant assignments | Fomite | Food | Direct contact | Caregiver | Flush aerosol |
|---|---:|---:|---:|---:|---:|---:|
| `arm_1_dw_rot0_k3` | 9,299 | 6,478 (`69.66%`) | 1,635 (`17.58%`) | 1,006 (`10.82%`) | 178 (`1.91%`) | 0 (`0%`) |
| `arm_3_dw_rot0_k1` | 11,213 | 7,920 (`70.63%`) | 1,663 (`14.83%`) | 1,359 (`12.12%`) | 270 (`2.41%`) | 0 (`0%`) |

These food and expedition diagnostics are descriptive only. They are not
selection evidence beyond the frozen gates tabulated above.

## Evidence files

- Row-level CSV: `docs/norovirus/c5_confirmatory_n20_run_summary.csv`
  (`296` rows × `96` columns; SHA-256
  `35fd164dd496f092fd9849f900c5efbc8feefcd4f472ef47b236cb5ff85d652f`).
- Frozen gate evaluation:
  `campaigns/noro/c5_confirmatory_n20/receipts/gate_evaluation.json`.
- Consolidated full-array checkpoint:
  `campaigns/noro/c5_confirmatory_n20/receipts/full_array_checkpoint.json`.
- Batch audit:
  `campaigns/noro/c5_confirmatory_n20/receipts/full_array_batch_audit.json`.
- Artifact provenance:
  `campaigns/noro/c5_confirmatory_n20/receipts/full_array_provenance.json`.
- Exact-count validation:
  `campaigns/noro/c5_confirmatory_n20/receipts/full_array_validation.json`.
- S3 object enumeration:
  `campaigns/noro/c5_confirmatory_n20/receipts/full_array_s3_objects.json`.
- Campaign ledger:
  `campaigns/noro/c5_confirmatory_n20/LEDGER.md`.

## Boundaries and interpretation

`covid.H5`, `covid.T3`, and Greg Mortimer were not read, scored, or executed.
Isakbaeva Day-5 cabinmate OR was not scored. Explorer external comparators
and Park surface gradients were not used as calibration targets. This is a
single frozen-matrix measurement at the pinned runtime; it is not a causal
attribution study and does not establish why either arm failed. The open
decision is whether Cycle 6 should design a bounded diagnostic around the
failed C3 takeoff gate (both arms), the `arm_1` C2/C4 failures, or close this
arm family without further execution.

# Cycle-4 P2-4 Norovirus Single-Operating-Point Reverify (`ADV-072`, `ADV-054`, `ADV-041`)

- **Date:** 2026-12-24
- **Branch:** `c4/p2-4-noro-reverify-v3-d139865d`
- **Report-generation HEAD:** `22e02011710762699ddd81f63eca3ec82bd5fbf0` (the generated report/docs artifacts are committed after this point)
- **Measured run/image source commit:** `2fb34730bcf022af6591fde6405c58f131e91ac4` (the later report/docs commits do not alter the measured runtime tree)
- **Root runtime `ENGINE_TREE_SHA256`:** `e53f65ba42d1832dd852fa3dead673f3d7c05c8c50c1c67b91811d80f8b3a68a`
- **Final campaign-image runtime tree SHA-256:** `cb698c5f529935e749c7857c2b487f898ecbfe3dad0c646a4a152a737b61de48`
- **Python:** `3.13.18 inside the measured campaign image; 3.13.3 in the local locked uv environment`
- **ECR image digest:** `sha256:48443faa1e4a7dacff171a191f857057918802e7ad0a5395142489c24301bdc5`
- **AWS Batch jobs:** operational canary `6491df76-c795-4e88-8996-c2dc3f75e413` (`picard-noro-p2-4-single-operating-point-reverify:4`), scientific canary `bde335f5-904d-4b3e-8026-ff9c411a4a72` (`picard-noro-p2-4-single-operating-point-reverify:5`), full array `edc87604-a4c4-4608-8330-26e532eb4252` (`picard-noro-p2-4-single-operating-point-reverify:6`)
- **IMDSv2 instance types:** `{"c6i.8xlarge": 90, "c7a.4xlarge": 38, "c7i.12xlarge": 67, "c7i.4xlarge": 154, "c7i.8xlarge": 51}`
- **S3 evidence prefix:** `s3://crusherbucket-994254241749-us-east-1-an/campaign/p2_4_noro_reverify_v3_d139865d/`
- **Raw row-level dataset:** `docs/norovirus/run_summary.csv` (`400` rows × `79` columns, SHA-256 `765975af4326dcfd446e5bacc4be7fb4038f0b4b36cbdff1db6c089667b1a219`)
- **Reduction completeness:** `0` final failed Batch children, `0` rows with `recon_ok != True`, `0` rows missing any required key field, `0` rows containing a NaN literal.
- **Worker wall-clock total:** `18.374` hours
- **Moratorium compliance:** bounded mechanistic counterfactual only (`200` non-food + `160` food-only + `40` pathogen-free = `400` voyages); all active voyages used shipped `dose_adjustment = 7.57`; no per-hull dose override, no ship-name whitelist, no production Stage-2B calibration grid, no `covid.H5`/blocked `covid.T3` read, and no *Greg Mortimer* execution. The Isakbaeva Day-5 cabinmate OR remains strictly unscored.
- **Arms:** `arm_0_shipped_baseline` (sanitary `none`, rotation `0.0`, K≥`3`); `arm_1_dw_rot0_k3` (sanitary `dwell_weighted`, rotation `0.0`, K≥`3`); `arm_2_dw_rot03_k3` (sanitary `dwell_weighted`, rotation `0.3`, K≥`3`); `arm_3_dw_rot0_k1` (sanitary `dwell_weighted`, rotation `0.0`, K≥`1`); `arm_4_dw_rot03_k1` (sanitary `dwell_weighted`, rotation `0.3`, K≥`1`)

## Provenance Tier Legend (`ADV-043`)

Per `docs/norovirus/noro_external_evaluation_spec_2026_12_12.md`, every comparator and hull in this readout carries one of three explicit provenance badges:

- **`[Untouched Holdout]`**: *Isakbaeva et al.* (2005) Cruise 1 (`isakbaeva_c1`; sole scorable external AR `84 / 2,318 = 3.62%`; Day-5 cabinmate OR strictly unscored).
- **`[In-Sample Diagnostic]`**: *Explorer of the Seas* (2006) (`explorer_seas_06`; comparator-separated GI log vs. VSP posting) and Wikswo et al. (2011) A5 diagnostic context.
- **`[Context-Only]`**: Generic fleet archetypes (`classic_cruise_1900`, `mega_cruise_5000`), VSP posting/FWER benchmarks, Sukhrie asymptomatic ratio bounds, and non-holdout literature context (Chimonas 2008, CDC MMWR 2002 Ship C, Crisp 2023).

## 1. Promotion gate verdict

**NO ARM PASSES ALL EIGHT GATES — `crusher_labs/config.yaml` remains unchanged.**

| Arm | C1 mega VSP pax-driven `[Context-Only]` | C2 A5 fleet `[Context-Only]` + Explorer `[In-Sample Diagnostic]` | C3 Explorer takeoff `[In-Sample Diagnostic]` | C4 Isakbaeva SAR `[Untouched Holdout]` | C5 Sukhrie `[Context-Only]` | C6 FWER `[Context-Only]` | C7 VSP §7.3.1 `[Context-Only]` | C8 galley separation `[Context-Only]` | Overall |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `arm_0_shipped_baseline` | 0/10; pax 0, crew-only 0 FAIL | FAIL fleet N/A (k=0); Explorer N/A (k=0) | 0/10 (0%) FAIL | median 0.2000 PASS | NF 0.000; food 0.020; unknown 0 PASS | 0/40 (0.0%) PASS | 0 PASS | 0/0 PASS | **FAIL** |
| `arm_1_dw_rot0_k3` | 7/10; pax 7, crew-only 0 PASS | PASS fleet 3.556 (k=20); Explorer 3.735 (k=5) | 3/10 (30%) PASS | median 0.0801 FAIL | NF 0.073; food 0.076; unknown 0 PASS | 0/40 (0.0%) PASS | 0 PASS | 0/0 PASS | **FAIL** |
| `arm_2_dw_rot03_k3` | 5/10; pax 5, crew-only 0 PASS | FAIL fleet 4.294 (k=17); Explorer 5.393 (k=5) | 3/10 (30%) PASS | median 0.1228 PASS | NF 0.049; food 0.087; unknown 0 PASS | 0/40 (0.0%) PASS | 0 PASS | 0/0 PASS | **FAIL** |
| `arm_3_dw_rot0_k1` | 6/10; pax 6, crew-only 0 PASS | PASS fleet 3.199 (k=21); Explorer 3.063 (k=5) | 2/10 (20%) FAIL | median 0.1346 PASS | NF 0.064; food 0.062; unknown 0 PASS | 0/40 (0.0%) PASS | 0 PASS | 0/0 PASS | **FAIL** |
| `arm_4_dw_rot03_k1` | 6/10; pax 6, crew-only 0 PASS | FAIL fleet 3.846 (k=21); Explorer 2.470 (k=5) | 3/10 (30%) PASS | median 0.1312 PASS | NF 0.059; food 0.089; unknown 0 PASS | 0/40 (0.0%) PASS | 0 PASS | 0/0 PASS | **FAIL** |

### Quantitative failure modes by arm

- `arm_0_shipped_baseline`: fails C1, C3, C2.
- `arm_1_dw_rot0_k3`: fails C4.
- `arm_2_dw_rot03_k3`: fails C2.
- `arm_3_dw_rot0_k1`: fails C3.
- `arm_4_dw_rot03_k1`: fails C2.

## 2. Verbatim per-arm/per-hull readout

### Non-food explicit-5 verbatim arm/hull table (`classic_cruise_1900`/`mega_cruise_5000` `[Context-Only]`, `explorer_seas_06` `[In-Sample Diagnostic]`, `isakbaeva_c1` `[Untouched Holdout]`)

| Arm | Hull | VSP posted (pax>=3%, crew>=3%) | takeoff | pax VSP AR % med [min,max] | crew VSP AR % med [min,max] | A5_posted med [min,max] (k) | strict SAR med [min,max] | Sukhrie med [min,max] |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `arm_0_shipped_baseline` | `classic_cruise_1900` | 0/10 (p=0, c=0) | 0/10 | 0.48 [0.15, 1.41]% | 0.18 [0.00, 1.79]% | N/A (0 posted) | 0.1302 [0.0000, 0.2857] | 0.000 [0.000, 0.455] |
| `arm_0_shipped_baseline` | `mega_cruise_5000` | 0/10 (p=0, c=0) | 0/10 | 0.10 [0.02, 0.40]% | 0.05 [0.00, 0.90]% | N/A (0 posted) | 0.1667 [0.0000, 0.6000] | 0.000 [0.000, 0.000] |
| `arm_0_shipped_baseline` | `explorer_seas_06` | 0/10 (p=0, c=0) | 0/10 | 0.15 [0.06, 1.11]% | 0.00 [0.00, 0.17]% | N/A (0 posted) | 0.1908 [0.0000, 0.5556] | 0.000 [0.000, 0.000] |
| `arm_0_shipped_baseline` | `isakbaeva_c1` | 0/10 (p=0, c=0) | 0/10 | 0.26 [0.13, 2.20]% | 0.10 [0.00, 1.01]% | N/A (0 posted) | 0.2000 [0.0000, 0.4000] | 0.000 [0.000, 0.048] |
| `arm_1_dw_rot0_k3` | `classic_cruise_1900` | 7/10 (p=6, c=3) | 3/10 | 6.81 [0.44, 12.81]% | 2.05 [0.54, 7.68]% | 3.785 [0.721, 5.476] (k=7) | 0.1699 [0.0444, 0.2857] | 0.044 [0.000, 0.809] |
| `arm_1_dw_rot0_k3` | `mega_cruise_5000` | 7/10 (p=7, c=2) | 4/10 | 3.97 [0.14, 11.42]% | 1.15 [0.05, 7.40]% | 2.936 [1.517, 6.000] (k=7) | 0.1047 [0.0203, 0.1911] | 0.059 [0.028, 0.410] |
| `arm_1_dw_rot0_k3` | `explorer_seas_06` | 5/10 (p=4, c=2) | 3/10 | 1.28 [0.12, 8.84]% | 1.78 [0.00, 4.40]% | 2.958 [0.077, 8.020] (k=5) | 0.1015 [0.0000, 0.1667] | 0.116 [0.065, 2.133] |
| `arm_1_dw_rot0_k3` | `isakbaeva_c1` | 6/10 (p=6, c=3) | 2/10 | 4.72 [0.22, 9.79]% | 0.91 [0.00, 9.11]% | 2.803 [0.971, 10.230] (k=6) | 0.0801 [0.0000, 0.1726] | 0.074 [0.000, 0.250] |
| `arm_2_dw_rot03_k3` | `classic_cruise_1900` | 8/10 (p=8, c=2) | 3/10 | 5.59 [2.59, 14.22]% | 1.43 [0.00, 12.14]% | 3.457 [0.677, 9.748] (k=7) | 0.1029 [0.0309, 0.2103] | 0.050 [0.013, 0.226] |
| `arm_2_dw_rot03_k3` | `mega_cruise_5000` | 5/10 (p=5, c=0) | 1/10 | 2.73 [0.10, 6.80]% | 0.43 [0.00, 2.40]% | 4.050 [2.833, 6.440] (k=5) | 0.1386 [0.0000, 0.2000] | 0.085 [0.035, 0.184] |
| `arm_2_dw_rot03_k3` | `explorer_seas_06` | 5/10 (p=5, c=1) | 3/10 | 3.27 [0.15, 8.29]% | 0.59 [0.00, 3.80]% | 5.213 [2.179, 11.787] (k=5) | 0.1214 [0.0000, 0.2500] | 0.046 [0.000, 0.078] |
| `arm_2_dw_rot03_k3` | `isakbaeva_c1` | 5/10 (p=5, c=1) | 2/10 | 3.39 [0.26, 7.85]% | 1.16 [0.00, 5.06]% | 3.889 [1.551, 10.514] (k=5) | 0.1228 [0.0000, 0.2000] | 0.046 [0.032, 1.391] |
| `arm_3_dw_rot0_k1` | `classic_cruise_1900` | 8/10 (p=8, c=5) | 4/10 | 8.74 [0.37, 12.67]% | 3.04 [0.18, 7.32]% | 2.660 [0.658, 5.761] (k=8) | 0.1556 [0.0769, 0.1884] | 0.054 [0.011, 7.241] |
| `arm_3_dw_rot0_k1` | `mega_cruise_5000` | 6/10 (p=6, c=2) | 2/10 | 3.83 [0.10, 9.60]% | 0.83 [0.00, 4.75]% | 3.788 [1.756, 6.480] (k=6) | 0.1350 [0.0685, 0.1791] | 0.064 [0.000, 0.321] |
| `arm_3_dw_rot0_k1` | `explorer_seas_06` | 5/10 (p=4, c=1) | 2/10 | 1.49 [0.09, 8.81]% | 1.90 [0.08, 7.44]% | 3.021 [0.211, 5.885] (k=5) | 0.0970 [0.0000, 0.2000] | 0.096 [0.000, 1.425] |
| `arm_3_dw_rot0_k1` | `isakbaeva_c1` | 7/10 (p=7, c=2) | 3/10 | 6.60 [0.13, 11.91]% | 1.92 [0.00, 5.26]% | 2.794 [1.508, 6.492] (k=7) | 0.1346 [0.0000, 0.1737] | 0.051 [0.000, 0.178] |
| `arm_4_dw_rot03_k1` | `classic_cruise_1900` | 8/10 (p=8, c=4) | 4/10 | 5.67 [0.67, 11.85]% | 1.16 [0.18, 8.21]% | 4.702 [1.028, 10.993] (k=8) | 0.1473 [0.0217, 0.1932] | 0.051 [0.000, 0.146] |
| `arm_4_dw_rot03_k1` | `mega_cruise_5000` | 6/10 (p=6, c=0) | 4/10 | 4.23 [0.32, 7.52]% | 1.00 [0.00, 2.55]% | 4.698 [2.745, 6.165] (k=6) | 0.1065 [0.0238, 0.1777] | 0.068 [0.015, 0.372] |
| `arm_4_dw_rot03_k1` | `explorer_seas_06` | 5/10 (p=5, c=2) | 3/10 | 3.71 [0.15, 7.43]% | 1.48 [0.17, 9.21]% | 2.297 [0.806, 5.081] (k=5) | 0.1080 [0.0000, 0.1714] | 0.060 [0.000, 8.250] |
| `arm_4_dw_rot03_k1` | `isakbaeva_c1` | 7/10 (p=5, c=5) | 4/10 | 4.25 [0.22, 12.64]% | 2.78 [0.00, 5.87]% | 2.383 [0.069, 4.492] (k=7) | 0.1312 [0.0000, 0.2000] | 0.053 [0.000, 0.236] |

### Individual posted non-food voyages on `mega_cruise_5000` (`[Context-Only]`) and `explorer_seas_06` (`[In-Sample Diagnostic]`)

| run_id | reported pax (VSP AR) | reported crew (VSP AR) | A5 | takeoff | Day-7 GI pax/crew | SAR | Sukhrie |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `nonfood_explicit5__arm_1_dw_rot0_k3__explorer_seas_06__s8106` | 242 (7.46%) | 11 (0.93%) | 8.020 | True | 496 / 38 | 0.1121 | 0.066 |
| `nonfood_explicit5__arm_1_dw_rot0_k3__explorer_seas_06__s8108` | 284 (8.75%) | 35 (2.96%) | 2.958 | True | 546 / 65 | 0.1524 | 0.065 |
| `nonfood_explicit5__arm_1_dw_rot0_k3__explorer_seas_06__s8112` | 287 (8.84%) | 20 (1.69%) | 5.231 | True | 506 / 53 | 0.1300 | 0.094 |
| `nonfood_explicit5__arm_1_dw_rot0_k3__explorer_seas_06__s8113` | 275 (8.47%) | 42 (3.55%) | 2.387 | False | 509 / 97 | 0.1510 | 0.137 |
| `nonfood_explicit5__arm_1_dw_rot0_k3__explorer_seas_06__s8114` | 11 (0.34%) | 52 (4.40%) | 0.077 | False | 26 / 126 | 0.0909 | 0.082 |
| `nonfood_explicit5__arm_1_dw_rot0_k3__mega_cruise_5000__s8106` | 571 (11.42%) | 148 (7.40%) | 1.543 | True | 1045 / 318 | 0.1911 | 0.048 |
| `nonfood_explicit5__arm_1_dw_rot0_k3__mega_cruise_5000__s8107` | 344 (6.88%) | 31 (1.55%) | 4.439 | True | 701 / 86 | 0.1138 | 0.060 |
| `nonfood_explicit5__arm_1_dw_rot0_k3__mega_cruise_5000__s8109` | 182 (3.64%) | 48 (2.40%) | 1.517 | True | 421 / 114 | 0.0658 | 0.057 |
| `nonfood_explicit5__arm_1_dw_rot0_k3__mega_cruise_5000__s8110` | 215 (4.30%) | 15 (0.75%) | 5.733 | False | 493 / 69 | 0.0717 | 0.034 |
| `nonfood_explicit5__arm_1_dw_rot0_k3__mega_cruise_5000__s8111` | 412 (8.24%) | 61 (3.05%) | 2.702 | False | 781 / 142 | 0.1401 | 0.078 |
| `nonfood_explicit5__arm_1_dw_rot0_k3__mega_cruise_5000__s8112` | 150 (3.00%) | 10 (0.50%) | 6.000 | False | 329 / 36 | 0.0956 | 0.160 |
| `nonfood_explicit5__arm_1_dw_rot0_k3__mega_cruise_5000__s8114` | 367 (7.34%) | 50 (2.50%) | 2.936 | True | 670 / 104 | 0.1590 | 0.057 |
| `nonfood_explicit5__arm_2_dw_rot03_k3__explorer_seas_06__s8106` | 143 (4.41%) | 10 (0.85%) | 5.213 | False | 336 / 35 | 0.1293 | 0.065 |
| `nonfood_explicit5__arm_2_dw_rot03_k3__explorer_seas_06__s8108` | 194 (5.98%) | 6 (0.51%) | 11.787 | True | 435 / 13 | 0.0995 | 0.046 |
| `nonfood_explicit5__arm_2_dw_rot03_k3__explorer_seas_06__s8112` | 269 (8.29%) | 45 (3.80%) | 2.179 | True | 498 / 99 | 0.1482 | 0.049 |
| `nonfood_explicit5__arm_2_dw_rot03_k3__explorer_seas_06__s8113` | 231 (7.12%) | 34 (2.87%) | 2.477 | False | 521 / 82 | 0.1135 | 0.078 |
| `nonfood_explicit5__arm_2_dw_rot03_k3__explorer_seas_06__s8114` | 233 (7.18%) | 16 (1.35%) | 5.309 | True | 426 / 56 | 0.1346 | 0.043 |
| `nonfood_explicit5__arm_2_dw_rot03_k3__mega_cruise_5000__s8105` | 161 (3.22%) | 10 (0.50%) | 6.440 | True | 399 / 23 | 0.0724 | 0.035 |
| `nonfood_explicit5__arm_2_dw_rot03_k3__mega_cruise_5000__s8106` | 330 (6.60%) | 37 (1.85%) | 3.568 | False | 616 / 75 | 0.1663 | 0.094 |
| `nonfood_explicit5__arm_2_dw_rot03_k3__mega_cruise_5000__s8107` | 243 (4.86%) | 24 (1.20%) | 4.050 | False | 538 / 53 | 0.1407 | 0.043 |
| `nonfood_explicit5__arm_2_dw_rot03_k3__mega_cruise_5000__s8111` | 340 (6.80%) | 48 (2.40%) | 2.833 | False | 660 / 107 | 0.1797 | 0.080 |
| `nonfood_explicit5__arm_2_dw_rot03_k3__mega_cruise_5000__s8114` | 339 (6.78%) | 27 (1.35%) | 5.022 | False | 684 / 56 | 0.1365 | 0.091 |
| `nonfood_explicit5__arm_3_dw_rot0_k1__explorer_seas_06__s8106` | 113 (3.48%) | 7 (0.59%) | 5.885 | True | 275 / 35 | 0.1116 | 0.071 |
| `nonfood_explicit5__arm_3_dw_rot0_k1__explorer_seas_06__s8108` | 197 (6.07%) | 29 (2.45%) | 2.477 | False | 421 / 56 | 0.1226 | 0.074 |
| `nonfood_explicit5__arm_3_dw_rot0_k1__explorer_seas_06__s8112` | 286 (8.81%) | 28 (2.37%) | 3.724 | False | 565 / 66 | 0.1622 | 0.050 |
| `nonfood_explicit5__arm_3_dw_rot0_k1__explorer_seas_06__s8113` | 232 (7.15%) | 28 (2.37%) | 3.021 | True | 439 / 76 | 0.1134 | 0.080 |
| `nonfood_explicit5__arm_3_dw_rot0_k1__explorer_seas_06__s8114` | 51 (1.57%) | 88 (7.44%) | 0.211 | False | 133 / 207 | 0.0820 | 0.121 |
| `nonfood_explicit5__arm_3_dw_rot0_k1__mega_cruise_5000__s8106` | 480 (9.60%) | 95 (4.75%) | 2.021 | True | 872 / 221 | 0.1791 | 0.083 |
| `nonfood_explicit5__arm_3_dw_rot0_k1__mega_cruise_5000__s8107` | 308 (6.16%) | 33 (1.65%) | 3.733 | True | 610 / 72 | 0.1573 | 0.065 |
| `nonfood_explicit5__arm_3_dw_rot0_k1__mega_cruise_5000__s8110` | 221 (4.42%) | 23 (1.15%) | 3.843 | False | 523 / 63 | 0.0901 | 0.029 |
| `nonfood_explicit5__arm_3_dw_rot0_k1__mega_cruise_5000__s8111` | 316 (6.32%) | 72 (3.60%) | 1.756 | False | 598 / 167 | 0.1607 | 0.063 |
| `nonfood_explicit5__arm_3_dw_rot0_k1__mega_cruise_5000__s8112` | 162 (3.24%) | 10 (0.50%) | 6.480 | False | 337 / 27 | 0.1271 | 0.093 |
| `nonfood_explicit5__arm_3_dw_rot0_k1__mega_cruise_5000__s8114` | 347 (6.94%) | 31 (1.55%) | 4.477 | False | 651 / 73 | 0.1496 | 0.065 |
| `nonfood_explicit5__arm_4_dw_rot03_k1__explorer_seas_06__s8106` | 174 (5.36%) | 19 (1.61%) | 3.339 | True | 368 / 67 | 0.1207 | 0.069 |
| `nonfood_explicit5__arm_4_dw_rot03_k1__explorer_seas_06__s8108` | 189 (5.82%) | 30 (2.54%) | 2.297 | True | 373 / 74 | 0.1714 | 0.118 |
| `nonfood_explicit5__arm_4_dw_rot03_k1__explorer_seas_06__s8112` | 241 (7.43%) | 109 (9.21%) | 0.806 | False | 463 / 216 | 0.1658 | 0.029 |
| `nonfood_explicit5__arm_4_dw_rot03_k1__explorer_seas_06__s8113` | 206 (6.35%) | 91 (7.69%) | 0.825 | False | 424 / 183 | 0.0952 | 0.064 |
| `nonfood_explicit5__arm_4_dw_rot03_k1__explorer_seas_06__s8114` | 223 (6.87%) | 16 (1.35%) | 5.081 | False | 431 / 40 | 0.1417 | 0.072 |
| `nonfood_explicit5__arm_4_dw_rot03_k1__mega_cruise_5000__s8105` | 262 (5.24%) | 17 (0.85%) | 6.165 | False | 577 / 37 | 0.0819 | 0.059 |
| `nonfood_explicit5__arm_4_dw_rot03_k1__mega_cruise_5000__s8106` | 376 (7.52%) | 33 (1.65%) | 4.558 | False | 751 / 86 | 0.1382 | 0.055 |
| `nonfood_explicit5__arm_4_dw_rot03_k1__mega_cruise_5000__s8107` | 350 (7.00%) | 51 (2.55%) | 2.745 | True | 720 / 117 | 0.1777 | 0.074 |
| `nonfood_explicit5__arm_4_dw_rot03_k1__mega_cruise_5000__s8111` | 375 (7.50%) | 31 (1.55%) | 4.839 | True | 737 / 84 | 0.1616 | 0.029 |
| `nonfood_explicit5__arm_4_dw_rot03_k1__mega_cruise_5000__s8112` | 161 (3.22%) | 23 (1.15%) | 2.800 | True | 384 / 51 | 0.0904 | 0.086 |
| `nonfood_explicit5__arm_4_dw_rot03_k1__mega_cruise_5000__s8114` | 322 (6.44%) | 23 (1.15%) | 5.600 | True | 615 / 56 | 0.1226 | 0.087 |

### Non-food dominant route attribution (summed across all 40 voyages/arm)

| Arm | total dominant infections | fomite | direct contact | caregiver | aerosol | food |
| --- | --- | --- | --- | --- | --- | --- |
| `arm_0_shipped_baseline` | 890 | 678 (76.2%) | 156 (17.5%) | 49 (5.5%) | 0 (0.0%) | 7 (0.8%) |
| `arm_1_dw_rot0_k3` | 21806 | 19807 (90.8%) | 1522 (7.0%) | 445 (2.0%) | 1 (0.0%) | 31 (0.1%) |
| `arm_2_dw_rot03_k3` | 18650 | 17041 (91.4%) | 1164 (6.2%) | 417 (2.2%) | 1 (0.0%) | 27 (0.1%) |
| `arm_3_dw_rot0_k1` | 21739 | 19756 (90.9%) | 1418 (6.5%) | 549 (2.5%) | 1 (0.0%) | 15 (0.1%) |
| `arm_4_dw_rot03_k1` | 21405 | 19454 (90.9%) | 1408 (6.6%) | 528 (2.5%) | 0 (0.0%) | 15 (0.1%) |

### *Explorer of the Seas* GI onsets versus VSP postings, strictly separated — `[In-Sample Diagnostic]`

| Cohort | Arm | Day-7 GI pax med [min,max] | pax GI % | Day-7 GI crew med [min,max] | crew GI % | infirmary pax med [min,max] | infirmary crew med [min,max] | VSP pax med [min,max] | VSP pax % | VSP crew med [min,max] | VSP crew % |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Non-Food Explicit-5 | `arm_0_shipped_baseline` | 7.0 [5.0, 87.0] | 0.22% | 0.0 [0.0, 4.0] | 0.00% | 0.0 [0.0, 9.0] | 0.0 [0.0, 1.0] | 5.0 [2.0, 36.0] | 0.15% | 0.0 [0.0, 2.0] | 0.00% |
| Non-Food Explicit-5 | `arm_1_dw_rot0_k3` | 122.5 [5.0, 546.0] | 3.78% | 59.0 [0.0, 126.0] | 4.99% | 9.5 [0.0, 110.0] | 8.0 [0.0, 22.0] | 41.5 [4.0, 287.0] | 1.28% | 21.0 [0.0, 52.0] | 1.78% |
| Non-Food Explicit-5 | `arm_2_dw_rot03_k3` | 240.5 [7.0, 521.0] | 7.41% | 23.5 [0.0, 99.0] | 1.99% | 37.0 [0.0, 88.0] | 2.5 [0.0, 14.0] | 106.0 [5.0, 269.0] | 3.27% | 7.0 [0.0, 45.0] | 0.59% |
| Non-Food Explicit-5 | `arm_3_dw_rot0_k1` | 123.5 [5.0, 565.0] | 3.81% | 51.5 [1.0, 207.0] | 4.35% | 22.5 [0.0, 113.0] | 8.5 [0.0, 44.0] | 48.5 [3.0, 286.0] | 1.49% | 22.5 [1.0, 88.0] | 1.90% |
| Non-Food Explicit-5 | `arm_4_dw_rot03_k1` | 271.0 [6.0, 463.0] | 8.35% | 46.5 [5.0, 216.0] | 3.93% | 44.5 [0.0, 85.0] | 8.0 [1.0, 50.0] | 120.5 [5.0, 241.0] | 3.71% | 17.5 [2.0, 109.0] | 1.48% |
| Food-Only Minted-8 | `arm_0_shipped_baseline` | 76.5 [21.0, 343.0] | 2.36% | 8.5 [0.0, 99.0] | 0.72% | 16.5 [1.0, 84.0] | 1.5 [0.0, 20.0] | 37.5 [6.0, 213.0] | 1.16% | 3.5 [0.0, 56.0] | 0.30% |
| Food-Only Minted-8 | `arm_1_dw_rot0_k3` | 507.0 [266.0, 702.0] | 15.62% | 57.5 [7.0, 288.0] | 4.86% | 95.5 [31.0, 154.0] | 7.5 [0.0, 52.0] | 257.0 [84.0, 406.0] | 7.92% | 22.5 [1.0, 173.0] | 1.90% |
| Food-Only Minted-8 | `arm_2_dw_rot03_k3` | 576.5 [93.0, 736.0] | 17.77% | 95.5 [5.0, 219.0] | 8.07% | 114.5 [14.0, 157.0] | 14.0 [0.0, 42.0] | 303.0 [30.0, 461.0] | 9.34% | 35.5 [0.0, 116.0] | 3.00% |
| Food-Only Minted-8 | `arm_3_dw_rot0_k1` | 578.0 [235.0, 687.0] | 17.81% | 129.5 [6.0, 260.0] | 10.95% | 101.5 [31.0, 144.0] | 20.0 [1.0, 58.0] | 296.0 [68.0, 396.0] | 9.12% | 59.5 [1.0, 132.0] | 5.03% |
| Food-Only Minted-8 | `arm_4_dw_rot03_k1` | 550.5 [83.0, 762.0] | 16.96% | 106.5 [5.0, 277.0] | 9.00% | 111.0 [11.0, 162.0] | 19.0 [0.0, 56.0] | 293.0 [37.0, 444.0] | 9.03% | 48.0 [1.0, 151.0] | 4.06% |

### Food-only minted-8 verbatim arm/hull table (`classic_cruise_1900`/`mega_cruise_5000` `[Context-Only]`, `explorer_seas_06` `[In-Sample Diagnostic]`, `isakbaeva_c1` `[Untouched Holdout]`)

| Arm | Hull | VSP | takeoff | A2 med [min,max] (mean) | A5_posted med [min,max] (k) | food dominant med [min,max] | fomite dominant med [min,max] | Sukhrie med [min,max] |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `arm_0_shipped_baseline` | `classic_cruise_1900` | 3/8 | 1/8 | 0.6836 [0.2105, 0.8444] (mean 0.6305) | 1.426 [1.057, 2.074] (k=3) | 29.0 [10.0, 155.0] | 34.0 [17.0, 147.0] | 0.000 [0.000, 0.072] |
| `arm_0_shipped_baseline` | `mega_cruise_5000` | 3/8 | 2/8 | 0.7104 [0.6928, 0.7500] (mean 0.7198) | 0.949 [0.545, 1.004] (k=3) | 86.0 [19.0, 571.0] | 103.5 [8.0, 291.0] | 0.031 [0.000, 0.093] |
| `arm_0_shipped_baseline` | `explorer_seas_06` | 3/8 | 2/8 | 0.6556 [0.5385, 0.7519] (mean 0.6603) | 2.117 [0.905, 2.353] (k=3) | 52.0 [20.0, 356.0] | 63.5 [13.0, 159.0] | 0.035 [0.000, 0.141] |
| `arm_0_shipped_baseline` | `isakbaeva_c1` | 3/8 | 2/8 | 0.6974 [0.4407, 0.7587] (mean 0.6641) | 1.659 [0.642, 4.411] (k=3) | 44.0 [16.0, 273.0] | 141.0 [9.0, 249.0] | 0.031 [0.000, 0.129] |
| `arm_1_dw_rot0_k3` | `classic_cruise_1900` | 6/8 | 2/8 | 0.6978 [0.3217, 0.7333] (mean 0.5961) | 3.697 [1.484, 19.081] (k=6) | 31.5 [10.0, 155.0] | 317.0 [195.0, 418.0] | 0.085 [0.049, 0.304] |
| `arm_1_dw_rot0_k3` | `mega_cruise_5000` | 8/8 | 5/8 | 0.6578 [0.5104, 0.7347] (mean 0.6418) | 5.471 [0.911, 13.067] (k=8) | 80.0 [22.0, 568.0] | 1162.0 [623.0, 1517.0] | 0.080 [0.041, 0.122] |
| `arm_1_dw_rot0_k3` | `explorer_seas_06` | 7/8 | 5/8 | 0.6540 [0.4764, 0.7466] (mean 0.6275) | 3.468 [0.767, 18.107] (k=7) | 54.5 [23.0, 385.0] | 650.5 [492.0, 915.0] | 0.087 [0.034, 0.411] |
| `arm_1_dw_rot0_k3` | `isakbaeva_c1` | 7/8 | 2/8 | 0.7019 [0.3012, 0.7449] (mean 0.6117) | 3.410 [1.089, 13.071] (k=7) | 45.5 [16.0, 287.0] | 604.0 [295.0, 704.0] | 0.063 [0.019, 0.121] |
| `arm_2_dw_rot03_k3` | `classic_cruise_1900` | 7/8 | 4/8 | 0.6810 [0.3662, 0.7415] (mean 0.6019) | 2.793 [1.277, 8.504] (k=7) | 27.0 [9.0, 136.0] | 339.0 [239.0, 494.0] | 0.073 [0.011, 0.139] |
| `arm_2_dw_rot03_k3` | `mega_cruise_5000` | 7/8 | 3/8 | 0.6040 [0.4032, 0.7224] (mean 0.5953) | 6.756 [0.966, 20.000] (k=7) | 64.0 [13.0, 492.0] | 1063.5 [317.0, 1374.0] | 0.092 [0.049, 0.160] |
| `arm_2_dw_rot03_k3` | `explorer_seas_06` | 6/8 | 4/8 | 0.6816 [0.2970, 0.7579] (mean 0.6246) | 2.510 [0.949, 7.388] (k=6) | 48.0 [21.0, 325.0] | 821.0 [282.0, 914.0] | 0.092 [0.030, 0.128] |
| `arm_2_dw_rot03_k3` | `isakbaeva_c1` | 6/8 | 3/8 | 0.6768 [0.3220, 0.7368] (mean 0.6126) | 3.125 [0.958, 11.082] (k=6) | 34.5 [16.0, 238.0] | 591.0 [47.0, 706.0] | 0.102 [0.017, 0.123] |
| `arm_3_dw_rot0_k1` | `classic_cruise_1900` | 5/8 | 2/8 | 0.6503 [0.3172, 0.7282] (mean 0.5574) | 2.227 [1.098, 12.859] (k=5) | 31.5 [11.0, 157.0] | 310.5 [201.0, 507.0] | 0.066 [0.025, 0.420] |
| `arm_3_dw_rot0_k1` | `mega_cruise_5000` | 8/8 | 5/8 | 0.6504 [0.4423, 0.7458] (mean 0.6351) | 4.446 [1.113, 9.371] (k=8) | 78.5 [21.0, 570.0] | 1096.5 [860.0, 1361.0] | 0.063 [0.054, 0.086] |
| `arm_3_dw_rot0_k1` | `explorer_seas_06` | 7/8 | 3/8 | 0.6543 [0.4423, 0.7447] (mean 0.6276) | 2.187 [0.903, 6.979] (k=7) | 54.5 [22.0, 388.0] | 791.5 [452.0, 876.0] | 0.096 [0.027, 0.156] |
| `arm_3_dw_rot0_k1` | `isakbaeva_c1` | 7/8 | 3/8 | 0.6859 [0.2316, 0.7451] (mean 0.6139) | 2.375 [0.909, 5.485] (k=7) | 46.5 [16.0, 292.0] | 675.0 [162.0, 771.0] | 0.052 [0.032, 0.100] |
| `arm_4_dw_rot03_k1` | `classic_cruise_1900` | 6/8 | 4/8 | 0.6290 [0.3588, 0.7439] (mean 0.5968) | 1.650 [0.766, 5.185] (k=6) | 26.0 [8.0, 139.0] | 336.5 [215.0, 478.0] | 0.076 [0.016, 0.099] |
| `arm_4_dw_rot03_k1` | `mega_cruise_5000` | 7/8 | 3/8 | 0.6616 [0.3987, 0.7214] (mean 0.6056) | 2.900 [0.789, 13.280] (k=7) | 64.5 [13.0, 471.0] | 987.5 [394.0, 1323.0] | 0.112 [0.065, 0.173] |
| `arm_4_dw_rot03_k1` | `explorer_seas_06` | 7/8 | 4/8 | 0.6638 [0.3761, 0.7540] (mean 0.6108) | 1.811 [0.958, 7.291] (k=7) | 50.0 [22.0, 328.0] | 793.5 [185.0, 1107.0] | 0.069 [0.029, 0.147] |
| `arm_4_dw_rot03_k1` | `isakbaeva_c1` | 6/8 | 4/8 | 0.6733 [0.2826, 0.7372] (mean 0.5946) | 2.063 [0.863, 7.862] (k=6) | 33.5 [16.0, 245.0] | 644.0 [64.0, 736.0] | 0.103 [0.068, 0.170] |

## 3. P2-5B attribution audit

Receipt completeness: `PASS`; comparison interpretation: paired descriptive contrast over the frozen matrix; not proof of a causal mechanistic effect because the v2/v3 runtime and RNG-stream disruption controls are not a stochastic-attribution design.

### P2-5B per-arm/per-cohort attribution totals

| Arm | cohort | n | unknown | primary food | secondary sym | secondary asym | secondary recovered | Rasym/Rsym median |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `arm_0_shipped_baseline` | food_only_minted8 | 32 | 0 | 3906 | 4041 | 64 | 295 | 0.020 |
| `arm_0_shipped_baseline` | nonfood_explicit5 | 40 | 0 | 0 | 887 | 3 | 72 | 0.000 |
| `arm_1_dw_rot0_k3` | food_only_minted8 | 32 | 0 | 3960 | 23203 | 645 | 1190 | 0.076 |
| `arm_1_dw_rot0_k3` | nonfood_explicit5 | 40 | 0 | 0 | 21217 | 536 | 751 | 0.073 |
| `arm_2_dw_rot03_k3` | food_only_minted8 | 32 | 0 | 3324 | 22051 | 565 | 1031 | 0.087 |
| `arm_2_dw_rot03_k3` | nonfood_explicit5 | 40 | 0 | 0 | 18234 | 373 | 740 | 0.049 |
| `arm_3_dw_rot0_k1` | food_only_minted8 | 32 | 0 | 3960 | 23969 | 558 | 990 | 0.062 |
| `arm_3_dw_rot0_k1` | nonfood_explicit5 | 40 | 0 | 0 | 21214 | 476 | 693 | 0.064 |
| `arm_4_dw_rot03_k1` | food_only_minted8 | 32 | 0 | 3324 | 22397 | 612 | 1008 | 0.089 |
| `arm_4_dw_rot03_k1` | nonfood_explicit5 | 40 | 0 | 0 | 20916 | 446 | 960 | 0.059 |

### P2-5B per-arm/per-hull operational summaries

Each hull row combines the two active cohorts for that arm/hull (`10` non-food + `8` food-only = `18` rows); pathogen-free FWER rows are excluded.

| Arm | hull | n | VSP posted | pax AR median | crew AR median | A5 posted mean | A5 rows |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `arm_0_shipped_baseline` | `classic_cruise_1900` | 18 | 3 | 0.0074 | 0.0018 | 1.519 | 3 |
| `arm_0_shipped_baseline` | `explorer_seas_06` | 18 | 3 | 0.0031 | 0.0008 | 1.792 | 3 |
| `arm_0_shipped_baseline` | `isakbaeva_c1` | 18 | 3 | 0.0065 | 0.0030 | 2.238 | 3 |
| `arm_0_shipped_baseline` | `mega_cruise_5000` | 18 | 3 | 0.0020 | 0.0013 | 0.833 | 3 |
| `arm_1_dw_rot0_k3` | `classic_cruise_1900` | 18 | 13 | 0.0911 | 0.0179 | 4.680 | 13 |
| `arm_1_dw_rot0_k3` | `explorer_seas_06` | 18 | 12 | 0.0479 | 0.0178 | 4.890 | 12 |
| `arm_1_dw_rot0_k3` | `isakbaeva_c1` | 18 | 13 | 0.0610 | 0.0177 | 4.073 | 13 |
| `arm_1_dw_rot0_k3` | `mega_cruise_5000` | 18 | 15 | 0.0620 | 0.0123 | 4.712 | 15 |
| `arm_2_dw_rot03_k3` | `classic_cruise_1900` | 18 | 15 | 0.0630 | 0.0143 | 3.965 | 14 |
| `arm_2_dw_rot03_k3` | `explorer_seas_06` | 18 | 11 | 0.0646 | 0.0106 | 4.163 | 11 |
| `arm_2_dw_rot03_k3` | `isakbaeva_c1` | 18 | 11 | 0.0580 | 0.0157 | 4.607 | 11 |
| `arm_2_dw_rot03_k3` | `mega_cruise_5000` | 18 | 12 | 0.0460 | 0.0075 | 5.496 | 12 |
| `arm_3_dw_rot0_k1` | `classic_cruise_1900` | 18 | 13 | 0.0870 | 0.0304 | 3.299 | 13 |
| `arm_3_dw_rot0_k1` | `explorer_seas_06` | 18 | 12 | 0.0478 | 0.0237 | 2.784 | 12 |
| `arm_3_dw_rot0_k1` | `isakbaeva_c1` | 18 | 14 | 0.0824 | 0.0243 | 3.007 | 14 |
| `arm_3_dw_rot0_k1` | `mega_cruise_5000` | 18 | 14 | 0.0597 | 0.0128 | 3.937 | 14 |
| `arm_4_dw_rot03_k1` | `classic_cruise_1900` | 18 | 14 | 0.0567 | 0.0223 | 3.623 | 14 |
| `arm_4_dw_rot03_k1` | `explorer_seas_06` | 18 | 12 | 0.0609 | 0.0194 | 2.709 | 12 |
| `arm_4_dw_rot03_k1` | `isakbaeva_c1` | 18 | 13 | 0.0669 | 0.0278 | 2.653 | 13 |
| `arm_4_dw_rot03_k1` | `mega_cruise_5000` | 18 | 13 | 0.0552 | 0.0115 | 4.832 | 13 |

### Same-cell v2-to-v3 descriptive contrast

- `A5_posted` both-finite paired rows: `195`; mean v3-v2 `1.58768`, median `0.57249`, increased/decreased/unchanged `131/64/0`; null transitions `{"both_finite": 195, "both_null": 156, "v2_finite_v3_null": 26, "v2_null_v3_finite": 23}`.
- `sukhrie_sec_unknown`: v2 total `17275`, v3 total `0`; mean paired v3-v2 `-43.18750`, increased/decreased/unchanged `0/253/147`.


## 4. Pathogen-free stoplight FWER table

| Hull | n | ALERT | syndromic AMBER | syndromic RED | environmental | clinical | VSP |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `classic_cruise_1900` | 10 | 0/10 | 0/10 | 0/10 | 0/10 | 10/10 | 0/10 |
| `explorer_seas_06` | 10 | 0/10 | 0/10 | 0/10 | 0/10 | 10/10 | 0/10 |
| `isakbaeva_c1` | 10 | 0/10 | 0/10 | 0/10 | 0/10 | 10/10 | 0/10 |
| `mega_cruise_5000` | 10 | 0/10 | 0/10 | 0/10 | 0/10 | 10/10 | 0/10 |

## 5. Analytical-HMC ingestion validation

`tools/reproducibility/adv020_cmdstan_verification.py` loaded the refreshed row-level CSV through `load_run_summary_input()` and the exact analytical-gradient HMC backend (`backend="hmc"`) completed with:

- `max_rhat = 1.00018` (required `<= 1.01`)
- `min_ess_bulk = 12000.0` (required `>= 1000`)
- `divergences = 0` (required `0`)
- ingestion receipt: `{"input_source_sha256": "765975af4326dcfd446e5bacc4be7fb4038f0b4b36cbdff1db6c089667b1a219", "meta": {"N_runs": 360, "d0": 10.6, "n_outbreaks": 110, "outbreak_rate": 0.3056, "platforms": ["classic_cruise_1900", "explorer_seas_06", "mega_cruise_5000", "spirit_cruise_3000"], "stage": "outbreak", "surveillances": ["syndromic_shipped"], "vsp_ref": 0.05}, "provenance": {"basis": "raw row-level run_summary.csv", "input_type": "raw_run_summary_csv", "n_norovirus_rows": 360, "n_raw_rows": 400, "not_original_row_level_run_summary": false, "outcome_used_for_bernoulli_response": "outbreak_occurred", "reconstructed_from_aggregate": false}, "schema": "crusher/adv020-raw-run-summary-input/v2"}`
- validation result: `PASS`; receipt `campaigns/noro/p2_4_single_operating_point_reverify/receipts/hmc_validation/p2_4_analytical_hmc_validation.json`.

## 6. Execution provenance and local verification

- Exact measured commit `2fb34730bcf022af6591fde6405c58f131e91ac4` was built into the root Python 3.13 image and campaign overlay with matching overlay/base source SHA; the immutable digest above was used in the Batch job definition.
- Parent Batch job IDs counted in row-level artifact provenance: `{"6491df76-c795-4e88-8996-c2dc3f75e413": 1, "bde335f5-904d-4b3e-8026-ff9c411a4a72": 19, "edc87604-a4c4-4608-8330-26e532eb4252": 380}`. Because campaign completion markers are idempotent, `380` rows were newly executed by the full array and `20` exact same-image first-20 canary outputs (matrix indexes `0..19`, with index `0` initially submitted as the operational canary) were reused for their pre-registered matrix cells; the full array itself still completed `400/400` children successfully.
- Full-array attempt audit: `{"attempt_class_counts": {"ok": 400}, "children_listed": 400, "final_status_counts": {"SUCCEEDED": 400}, "retried_children": 0}`; receipt `campaigns/noro/p2_4_single_operating_point_reverify/receipts/full_array_audit.json`.
- Image digest counts in row-level artifact provenance: `{"sha256:48443faa1e4a7dacff171a191f857057918802e7ad0a5395142489c24301bdc5": 400}`.
- Engine SHA counts in row-level artifact provenance: `{"2fb34730bcf022af6591fde6405c58f131e91ac4": 400}`.
- Engine tree SHA counts in row-level artifact provenance: `{"cb698c5f529935e749c7857c2b487f898ecbfe3dad0c646a4a152a737b61de48": 400}`.
- Local verification commands and outcomes:

- Local preflight before AWS cells: dry-run array size exactly `400`; full-duration index-0 smoke `recon_ok=True`, correct config witness, `diagnostics.sukhrie_summary` present, `sukhrie_sec_unknown=0`. Local smoke was not used as campaign evidence.
- `.venv/bin/python -m pytest -q tests/test_stage0_determinism_and_contracts.py tests/test_stage0_governance_contracts.py tests/test_c4_p7_noro_single_operating_point.py tests/test_c4_p2_5b_noro_a5_and_foodlot_attribution.py`: PASS (`59 passed in 71.58s`).
- Scoped tracked non-test Python Sonar and clock guards, workflow Sonar guards, action Sonar guards, config clock guard, and blocking Ruff lint: PASS.
- `.venv/bin/python tools/sanity_checker.py --from-config`: PASS.
- `.venv/bin/python orchestrator.py`: PASS (`24` epochs completed).
- AWS operational/scientific canaries validated exactly as described in `LEDGER.md`; full-array child `edc87604-a4c4-4608-8330-26e532eb4252:20` was inspected while running and its completed artifact showed the expected immutable image digest, source SHA, final tree SHA, matrix coordinate, queue, and S3 prefix.


## 7. Aggregation definitions used for the verbatim gates

- C1 counts a mega non-food posting as passenger-driven when `pax_reported_ar >= 0.03`; crew-only means not passenger-driven and `crew_reported_ar >= 0.03`.
- C2 uses the mean of posted-voyage row-level `a5_posted`, separately for the fleet hulls (`classic_cruise_1900`, `mega_cruise_5000`, `isakbaeva_c1`) and `explorer_seas_06`; both must lie in `[2.5, 4.5]`.
- C4 uses the median of the ten per-voyage strict-temporal cabinmate SAR values on Isakbaeva Cruise 1.
- C5 uses the median row-level Sukhrie ratio separately in the non-food and food-only cohorts and requires both medians `<= 0.67` plus total `sukhrie_sec_unknown == 0` across active rows.
- C6 uses top-level multimodal `ALERT` over the 40 shipped-baseline pathogen-free voyages. Syndromic, environmental, and clinical channel counts are reported separately in §4.

# Cycle-4 P2-4 Norovirus Single-Operating-Point Reverify (`ADV-072`, `ADV-054`, `ADV-041`)

- **Date:** 2026-12-23
- **Branch:** `c4/p2-4-noro-single-operating-point-reverify`
- **Report commit:** `570484664208ce737fcd699a50a13cf1882cd0c7`
- **Measured run/image source commit:** `453418cca484d1792b6718f827282c6ea82a81e3` (the later report/docs commits do not alter the measured runtime tree)
- **Root runtime `ENGINE_TREE_SHA256`:** `7587e11418d111b1e7a716d1223e34b6068f746c70ad4e90d16c09e2543bd889`
- **Final campaign-image runtime tree SHA-256:** `cf17a7a7d3e40242fb95fe0ef9f4414cf18d2117581c94252ad3001765dcf0b3`
- **Python:** `3.13.18 inside the measured campaign image; 3.13.3 in the local locked uv environment`
- **ECR image digest:** `sha256:10ac247c4283273372407036487f89c29c0c72621619e15fb32a0b19882e04e7`
- **AWS Batch jobs:** operational canary `c4800363-7292-4d14-9e01-81255328dcef`, scientific canary `9dd7bce7-29e6-4e0c-96fb-77a74eabdfd3`, full array `31bd2d0d-f743-4644-9d5b-dfa6eaeb2961`
- **IMDSv2 instance types:** `{"c7a.4xlarge": 61, "c7a.8xlarge": 46, "c7i.12xlarge": 66, "c7i.4xlarge": 227}`
- **S3 evidence prefix:** `s3://crusherbucket-994254241749-us-east-1-an/campaign/p2_4_noro_reverify_453418cc/`
- **Raw row-level dataset:** `docs/norovirus/run_summary.csv` (`400` rows × `79` columns, SHA-256 `ee5855a4c45796fbbdac584b4776d22b1d65e7955b2b94e086a4b69bdb3b22bc`)
- **Reduction completeness:** `0` failed Batch children, `0` rows with `recon_ok != True`, `0` rows missing any required key field, `0` rows containing a NaN literal.
- **Worker wall-clock total:** `16.629` hours
- **Moratorium compliance:** bounded mechanistic counterfactual only (`200` non-food + `160` food-only + `40` pathogen-free = `400` voyages); all active voyages used shipped `dose_adjustment = 7.57`; no per-hull dose override, no ship-name whitelist, no production Stage-2B calibration grid, no `covid.H5`/blocked `covid.T3` read, and no *Greg Mortimer* execution. The Isakbaeva Day-5 cabinmate OR remains strictly unscored.
- **Arms:** `arm_0_shipped_baseline` (sanitary `none`, rotation `0.0`, K≥`3`); `arm_1_dw_rot0_k3` (sanitary `dwell_weighted`, rotation `0.0`, K≥`3`); `arm_2_dw_rot03_k3` (sanitary `dwell_weighted`, rotation `0.3`, K≥`3`); `arm_3_dw_rot0_k1` (sanitary `dwell_weighted`, rotation `0.0`, K≥`1`); `arm_4_dw_rot03_k1` (sanitary `dwell_weighted`, rotation `0.3`, K≥`1`)

## 1. Promotion gate verdict

**DO NOT PROMOTE — `crusher_labs/config.yaml` remains unchanged.**

| Arm | C1 mega VSP pax-driven | C2 A5 fleet+Explorer | C3 Explorer takeoff | C4 Isakbaeva SAR | C5 Sukhrie | C6 FWER | C7 VSP §7.3.1 | C8 galley separation | Overall |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `arm_0_shipped_baseline` | 0/10; pax 0, crew-only 0 FAIL | FAIL fleet N/A (k=0); Explorer N/A (k=0) | 0/10 (0%) FAIL | median 0.1833 PASS | NF 0.000; food 0.022; unknown 3824 FAIL | 0/40 (0.0%) PASS | 0 PASS | 0/0 PASS | **FAIL** |
| `arm_1_dw_rot0_k3` | 6/10; pax 6, crew-only 0 PASS | FAIL fleet 2.357 (k=22); Explorer 1.668 (k=6) | 4/10 (40%) PASS | median 0.0989 FAIL | NF 0.038; food 0.053; unknown 3675 FAIL | 0/40 (0.0%) PASS | 0 PASS | 0/0 PASS | **FAIL** |
| `arm_2_dw_rot03_k3` | 5/10; pax 5, crew-only 0 PASS | FAIL fleet 2.395 (k=17); Explorer 2.000 (k=8) | 4/10 (40%) PASS | median 0.1032 PASS | NF 0.040; food 0.043; unknown 3039 FAIL | 0/40 (0.0%) PASS | 0 PASS | 0/0 PASS | **FAIL** |
| `arm_3_dw_rot0_k1` | 6/10; pax 6, crew-only 0 PASS | FAIL fleet 2.064 (k=18); Explorer 1.553 (k=9) | 4/10 (40%) PASS | median 0.1152 PASS | NF 0.048; food 0.057; unknown 3695 FAIL | 0/40 (0.0%) PASS | 0 PASS | 0/0 PASS | **FAIL** |
| `arm_4_dw_rot03_k1` | 5/10; pax 5, crew-only 0 PASS | FAIL fleet 2.528 (k=17); Explorer 1.362 (k=6) | 2/10 (20%) FAIL | median 0.1038 PASS | NF 0.038; food 0.052; unknown 3042 FAIL | 0/40 (0.0%) PASS | 0 PASS | 0/0 PASS | **FAIL** |

### Quantitative failure modes by arm

- `arm_0_shipped_baseline`: fails C1, C3, C5, C2.
- `arm_1_dw_rot0_k3`: fails C4, C5, C2.
- `arm_2_dw_rot03_k3`: fails C5, C2.
- `arm_3_dw_rot0_k1`: fails C5, C2.
- `arm_4_dw_rot03_k1`: fails C3, C5, C2.

## 2. Verbatim per-arm/per-hull readout

### Non-food explicit-5 verbatim arm/hull table

| Arm | Hull | VSP posted (pax>=3%, crew>=3%) | takeoff | pax VSP AR % med [min,max] | crew VSP AR % med [min,max] | A5_posted med [min,max] (k) | strict SAR med [min,max] | Sukhrie med [min,max] |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `arm_0_shipped_baseline` | `classic_cruise_1900` | 0/10 (p=0, c=0) | 0/10 | 0.44 [0.30, 2.59]% | 0.18 [0.00, 1.25]% | N/A (0 posted) | 0.1636 [0.0000, 0.4000] | 0.000 [0.000, 0.348] |
| `arm_0_shipped_baseline` | `mega_cruise_5000` | 0/10 (p=0, c=0) | 0/10 | 0.15 [0.08, 0.56]% | 0.00 [0.00, 0.35]% | N/A (0 posted) | 0.1241 [0.0000, 0.4000] | 0.000 [0.000, 0.000] |
| `arm_0_shipped_baseline` | `explorer_seas_06` | 0/10 (p=0, c=0) | 0/10 | 0.18 [0.12, 1.60]% | 0.04 [0.00, 0.42]% | N/A (0 posted) | 0.1181 [0.0000, 0.4000] | 0.000 [0.000, 1.750] |
| `arm_0_shipped_baseline` | `isakbaeva_c1` | 0/10 (p=0, c=0) | 0/10 | 0.26 [0.04, 1.73]% | 0.05 [0.00, 0.40]% | N/A (0 posted) | 0.1833 [0.0000, 0.5000] | 0.000 [0.000, 0.000] |
| `arm_1_dw_rot0_k3` | `classic_cruise_1900` | 9/10 (p=9, c=6) | 4/10 | 8.19 [2.37, 12.37]% | 4.91 [0.71, 5.36]% | 2.045 [1.397, 4.667] (k=9) | 0.1398 [0.0482, 0.1833] | 0.022 [0.000, 0.132] |
| `arm_1_dw_rot0_k3` | `mega_cruise_5000` | 6/10 (p=6, c=5) | 6/10 | 5.37 [0.08, 9.78]% | 2.23 [0.20, 5.40]% | 1.984 [1.353, 3.757] (k=6) | 0.1213 [0.0518, 0.2000] | 0.046 [0.011, 1.222] |
| `arm_1_dw_rot0_k3` | `explorer_seas_06` | 6/10 (p=5, c=5) | 4/10 | 4.07 [0.15, 8.69]% | 2.58 [0.00, 5.75]% | 1.579 [0.443, 3.415] (k=6) | 0.0872 [0.0000, 0.1743] | 0.061 [0.033, 0.378] |
| `arm_1_dw_rot0_k3` | `isakbaeva_c1` | 7/10 (p=7, c=4) | 2/10 | 4.27 [0.17, 10.74]% | 1.21 [0.00, 7.08]% | 2.041 [1.268, 4.925] (k=7) | 0.0989 [0.0000, 0.1921] | 0.031 [0.000, 0.138] |
| `arm_2_dw_rot03_k3` | `classic_cruise_1900` | 8/10 (p=8, c=5) | 4/10 | 5.89 [0.37, 12.07]% | 3.21 [0.00, 8.57]% | 2.169 [0.743, 2.904] (k=8) | 0.1424 [0.0872, 0.2143] | 0.021 [0.000, 0.143] |
| `arm_2_dw_rot03_k3` | `mega_cruise_5000` | 5/10 (p=5, c=3) | 4/10 | 2.81 [0.12, 10.16]% | 0.43 [0.00, 4.20]% | 2.261 [1.776, 7.938] (k=5) | 0.1305 [0.0000, 0.2000] | 0.053 [0.000, 0.333] |
| `arm_2_dw_rot03_k3` | `explorer_seas_06` | 8/10 (p=7, c=4) | 4/10 | 3.85 [0.12, 8.57]% | 2.45 [0.00, 5.24]% | 2.020 [0.062, 4.394] (k=8) | 0.0844 [0.0000, 0.1536] | 0.023 [0.000, 0.130] |
| `arm_2_dw_rot03_k3` | `isakbaeva_c1` | 4/10 (p=4, c=3) | 2/10 | 1.77 [0.09, 7.94]% | 1.11 [0.00, 5.57]% | 1.827 [0.976, 3.016] (k=4) | 0.1032 [0.0000, 0.1667] | 0.031 [0.000, 0.302] |
| `arm_3_dw_rot0_k1` | `classic_cruise_1900` | 7/10 (p=5, c=5) | 5/10 | 3.70 [0.44, 13.04]% | 3.12 [0.36, 8.93]% | 2.018 [0.232, 3.556] (k=7) | 0.1342 [0.0192, 0.6000] | 0.049 [0.000, 0.408] |
| `arm_3_dw_rot0_k1` | `mega_cruise_5000` | 6/10 (p=6, c=3) | 6/10 | 4.29 [0.08, 10.04]% | 2.33 [0.00, 5.25]% | 1.906 [1.441, 4.094] (k=6) | 0.1134 [0.0000, 0.1931] | 0.065 [0.028, 0.139] |
| `arm_3_dw_rot0_k1` | `explorer_seas_06` | 9/10 (p=8, c=6) | 4/10 | 6.15 [0.12, 9.21]% | 4.52 [0.00, 8.79]% | 1.489 [0.059, 2.741] (k=9) | 0.1403 [0.0000, 0.3333] | 0.039 [0.000, 0.182] |
| `arm_3_dw_rot0_k1` | `isakbaeva_c1` | 5/10 (p=5, c=3) | 1/10 | 2.29 [0.17, 10.09]% | 2.02 [0.00, 5.77]% | 1.989 [1.750, 2.810] (k=5) | 0.1152 [0.0000, 0.1667] | 0.031 [0.000, 0.053] |
| `arm_4_dw_rot03_k1` | `classic_cruise_1900` | 7/10 (p=7, c=5) | 3/10 | 6.56 [0.67, 12.52]% | 3.93 [0.18, 8.75]% | 1.784 [1.037, 11.615] (k=7) | 0.1341 [0.0645, 0.2011] | 0.044 [0.000, 0.676] |
| `arm_4_dw_rot03_k1` | `mega_cruise_5000` | 5/10 (p=5, c=4) | 2/10 | 3.74 [0.10, 9.72]% | 1.45 [0.00, 6.30]% | 2.065 [1.543, 2.346] (k=5) | 0.1398 [0.0000, 0.1776] | 0.040 [0.000, 0.174] |
| `arm_4_dw_rot03_k1` | `explorer_seas_06` | 6/10 (p=6, c=5) | 2/10 | 3.22 [0.22, 9.86]% | 2.79 [0.25, 5.83]% | 1.329 [0.940, 1.852] (k=6) | 0.1269 [0.0996, 0.2500] | 0.042 [0.000, 0.181] |
| `arm_4_dw_rot03_k1` | `isakbaeva_c1` | 5/10 (p=5, c=3) | 1/10 | 3.32 [0.13, 8.93]% | 2.38 [0.00, 4.05]% | 2.286 [1.681, 2.387] (k=5) | 0.1038 [0.0000, 0.1765] | 0.028 [0.000, 0.064] |

### Individual posted non-food voyages on mega_cruise_5000 and explorer_seas_06

| run_id | reported pax (VSP AR) | reported crew (VSP AR) | A5 | takeoff | Day-7 GI pax/crew | SAR | Sukhrie |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `nonfood_explicit5__arm_1_dw_rot0_k3__explorer_seas_06__s8106` | 237 (7.30%) | 52 (4.40%) | 1.662 | True | 445 / 115 | 0.1030 | 0.033 |
| `nonfood_explicit5__arm_1_dw_rot0_k3__explorer_seas_06__s8108` | 51 (1.57%) | 42 (3.55%) | 0.443 | False | 154 / 90 | 0.0704 | 0.061 |
| `nonfood_explicit5__arm_1_dw_rot0_k3__explorer_seas_06__s8111` | 178 (5.49%) | 19 (1.61%) | 3.415 | False | 412 / 41 | 0.1148 | 0.034 |
| `nonfood_explicit5__arm_1_dw_rot0_k3__explorer_seas_06__s8112` | 262 (8.07%) | 58 (4.90%) | 1.647 | True | 513 / 149 | 0.1303 | 0.035 |
| `nonfood_explicit5__arm_1_dw_rot0_k3__explorer_seas_06__s8113` | 204 (6.29%) | 56 (4.73%) | 1.328 | True | 406 / 129 | 0.1412 | 0.064 |
| `nonfood_explicit5__arm_1_dw_rot0_k3__explorer_seas_06__s8114` | 282 (8.69%) | 68 (5.75%) | 1.512 | False | 516 / 151 | 0.1743 | 0.061 |
| `nonfood_explicit5__arm_1_dw_rot0_k3__mega_cruise_5000__s8105` | 274 (5.48%) | 81 (4.05%) | 1.353 | True | 630 / 198 | 0.1029 | 0.015 |
| `nonfood_explicit5__arm_1_dw_rot0_k3__mega_cruise_5000__s8106` | 320 (6.40%) | 66 (3.30%) | 1.939 | True | 584 / 143 | 0.1397 | 0.050 |
| `nonfood_explicit5__arm_1_dw_rot0_k3__mega_cruise_5000__s8107` | 325 (6.50%) | 61 (3.05%) | 2.131 | True | 657 / 160 | 0.1530 | 0.068 |
| `nonfood_explicit5__arm_1_dw_rot0_k3__mega_cruise_5000__s8109` | 263 (5.26%) | 28 (1.40%) | 3.757 | True | 553 / 79 | 0.0850 | 0.011 |
| `nonfood_explicit5__arm_1_dw_rot0_k3__mega_cruise_5000__s8111` | 431 (8.62%) | 85 (4.25%) | 2.028 | True | 805 / 231 | 0.1569 | 0.036 |
| `nonfood_explicit5__arm_1_dw_rot0_k3__mega_cruise_5000__s8114` | 489 (9.78%) | 108 (5.40%) | 1.811 | True | 854 / 209 | 0.1829 | 0.053 |
| `nonfood_explicit5__arm_2_dw_rot03_k3__explorer_seas_06__s8106` | 100 (3.08%) | 62 (5.24%) | 0.588 | False | 230 / 157 | 0.0966 | 0.018 |
| `nonfood_explicit5__arm_2_dw_rot03_k3__explorer_seas_06__s8108` | 278 (8.57%) | 36 (3.04%) | 2.815 | True | 507 / 77 | 0.1412 | 0.007 |
| `nonfood_explicit5__arm_2_dw_rot03_k3__explorer_seas_06__s8109` | 8 (0.25%) | 47 (3.97%) | 0.062 | False | 21 / 102 | 0.0500 | 0.023 |
| `nonfood_explicit5__arm_2_dw_rot03_k3__explorer_seas_06__s8110` | 135 (4.16%) | 27 (2.28%) | 1.823 | True | 331 / 89 | 0.0769 | 0.023 |
| `nonfood_explicit5__arm_2_dw_rot03_k3__explorer_seas_06__s8111` | 115 (3.54%) | 18 (1.52%) | 2.329 | True | 294 / 38 | 0.0906 | 0.035 |
| `nonfood_explicit5__arm_2_dw_rot03_k3__explorer_seas_06__s8112` | 219 (6.75%) | 45 (3.80%) | 1.774 | False | 401 / 96 | 0.1293 | 0.107 |
| `nonfood_explicit5__arm_2_dw_rot03_k3__explorer_seas_06__s8113` | 229 (7.06%) | 19 (1.61%) | 4.394 | False | 391 / 59 | 0.1536 | 0.130 |
| `nonfood_explicit5__arm_2_dw_rot03_k3__explorer_seas_06__s8114` | 152 (4.68%) | 25 (2.11%) | 2.217 | True | 323 / 75 | 0.0782 | 0.054 |
| `nonfood_explicit5__arm_2_dw_rot03_k3__mega_cruise_5000__s8106` | 373 (7.46%) | 84 (4.20%) | 1.776 | False | 715 / 184 | 0.1497 | 0.051 |
| `nonfood_explicit5__arm_2_dw_rot03_k3__mega_cruise_5000__s8107` | 269 (5.38%) | 51 (2.55%) | 2.110 | True | 563 / 113 | 0.1113 | 0.069 |
| `nonfood_explicit5__arm_2_dw_rot03_k3__mega_cruise_5000__s8111` | 407 (8.14%) | 72 (3.60%) | 2.261 | True | 774 / 161 | 0.1629 | 0.044 |
| `nonfood_explicit5__arm_2_dw_rot03_k3__mega_cruise_5000__s8112` | 258 (5.16%) | 13 (0.65%) | 7.938 | True | 585 / 52 | 0.1070 | 0.055 |
| `nonfood_explicit5__arm_2_dw_rot03_k3__mega_cruise_5000__s8114` | 508 (10.16%) | 80 (4.00%) | 2.540 | True | 922 / 198 | 0.1656 | 0.043 |
| `nonfood_explicit5__arm_3_dw_rot0_k1__explorer_seas_06__s8105` | 299 (9.21%) | 59 (4.99%) | 1.848 | False | 561 / 130 | 0.1913 | 0.038 |
| `nonfood_explicit5__arm_3_dw_rot0_k1__explorer_seas_06__s8106` | 265 (8.17%) | 104 (8.79%) | 0.929 | False | 498 / 196 | 0.1399 | 0.020 |
| `nonfood_explicit5__arm_3_dw_rot0_k1__explorer_seas_06__s8108` | 110 (3.39%) | 19 (1.61%) | 2.111 | False | 239 / 59 | 0.1090 | 0.053 |
| `nonfood_explicit5__arm_3_dw_rot0_k1__explorer_seas_06__s8109` | 12 (0.37%) | 74 (6.26%) | 0.059 | True | 43 / 170 | 0.0000 | 0.182 |
| `nonfood_explicit5__arm_3_dw_rot0_k1__explorer_seas_06__s8110` | 196 (6.04%) | 48 (4.06%) | 1.489 | True | 431 / 96 | 0.1102 | 0.023 |
| `nonfood_explicit5__arm_3_dw_rot0_k1__explorer_seas_06__s8111` | 155 (4.78%) | 24 (2.03%) | 2.354 | True | 362 / 66 | 0.1087 | 0.039 |
| `nonfood_explicit5__arm_3_dw_rot0_k1__explorer_seas_06__s8112` | 255 (7.86%) | 82 (6.93%) | 1.134 | False | 485 / 178 | 0.1408 | 0.041 |
| `nonfood_explicit5__arm_3_dw_rot0_k1__explorer_seas_06__s8113` | 203 (6.26%) | 27 (2.28%) | 2.741 | True | 415 / 75 | 0.1457 | 0.079 |
| `nonfood_explicit5__arm_3_dw_rot0_k1__explorer_seas_06__s8114` | 242 (7.46%) | 67 (5.66%) | 1.317 | False | 454 / 147 | 0.1662 | 0.040 |
| `nonfood_explicit5__arm_3_dw_rot0_k1__mega_cruise_5000__s8105` | 174 (3.48%) | 17 (0.85%) | 4.094 | False | 413 / 47 | 0.0943 | 0.028 |
| `nonfood_explicit5__arm_3_dw_rot0_k1__mega_cruise_5000__s8106` | 355 (7.10%) | 59 (2.95%) | 2.407 | True | 699 / 130 | 0.1429 | 0.085 |
| `nonfood_explicit5__arm_3_dw_rot0_k1__mega_cruise_5000__s8107` | 263 (5.26%) | 73 (3.65%) | 1.441 | True | 550 / 153 | 0.1489 | 0.063 |
| `nonfood_explicit5__arm_3_dw_rot0_k1__mega_cruise_5000__s8111` | 413 (8.26%) | 87 (4.35%) | 1.899 | True | 788 / 204 | 0.1420 | 0.065 |
| `nonfood_explicit5__arm_3_dw_rot0_k1__mega_cruise_5000__s8112` | 255 (5.10%) | 58 (2.90%) | 1.759 | True | 564 / 146 | 0.1325 | 0.130 |
| `nonfood_explicit5__arm_3_dw_rot0_k1__mega_cruise_5000__s8114` | 502 (10.04%) | 105 (5.25%) | 1.912 | True | 959 / 259 | 0.1931 | 0.058 |
| `nonfood_explicit5__arm_4_dw_rot03_k1__explorer_seas_06__s8106` | 195 (6.01%) | 69 (5.83%) | 1.030 | False | 398 / 150 | 0.1171 | 0.024 |
| `nonfood_explicit5__arm_4_dw_rot03_k1__explorer_seas_06__s8108` | 183 (5.64%) | 55 (4.65%) | 1.213 | False | 388 / 129 | 0.1287 | 0.067 |
| `nonfood_explicit5__arm_4_dw_rot03_k1__explorer_seas_06__s8110` | 98 (3.02%) | 38 (3.21%) | 0.940 | False | 271 / 84 | 0.0996 | 0.044 |
| `nonfood_explicit5__arm_4_dw_rot03_k1__explorer_seas_06__s8111` | 111 (3.42%) | 28 (2.37%) | 1.445 | True | 305 / 78 | 0.1111 | 0.014 |
| `nonfood_explicit5__arm_4_dw_rot03_k1__explorer_seas_06__s8112` | 269 (8.29%) | 58 (4.90%) | 1.691 | True | 491 / 144 | 0.1780 | 0.063 |
| `nonfood_explicit5__arm_4_dw_rot03_k1__explorer_seas_06__s8113` | 320 (9.86%) | 63 (5.33%) | 1.852 | False | 605 / 147 | 0.1660 | 0.030 |
| `nonfood_explicit5__arm_4_dw_rot03_k1__mega_cruise_5000__s8106` | 475 (9.50%) | 92 (4.60%) | 2.065 | False | 883 / 233 | 0.1776 | 0.074 |
| `nonfood_explicit5__arm_4_dw_rot03_k1__mega_cruise_5000__s8107` | 486 (9.72%) | 126 (6.30%) | 1.543 | True | 890 / 269 | 0.1727 | 0.007 |
| `nonfood_explicit5__arm_4_dw_rot03_k1__mega_cruise_5000__s8111` | 446 (8.92%) | 96 (4.80%) | 1.858 | False | 881 / 228 | 0.1410 | 0.024 |
| `nonfood_explicit5__arm_4_dw_rot03_k1__mega_cruise_5000__s8112` | 305 (6.10%) | 52 (2.60%) | 2.346 | False | 631 / 138 | 0.1386 | 0.033 |
| `nonfood_explicit5__arm_4_dw_rot03_k1__mega_cruise_5000__s8114` | 432 (8.64%) | 75 (3.75%) | 2.304 | True | 845 / 154 | 0.1760 | 0.047 |

### Non-food dominant route attribution (summed across all 40 voyages/arm)

| Arm | total dominant infections | fomite | direct contact | caregiver | aerosol | food |
| --- | --- | --- | --- | --- | --- | --- |
| `arm_0_shipped_baseline` | 1063 | 801 (75.4%) | 175 (16.5%) | 62 (5.8%) | 0 (0.0%) | 25 (2.4%) |
| `arm_1_dw_rot0_k3` | 24519 | 22372 (91.2%) | 1648 (6.7%) | 472 (1.9%) | 2 (0.0%) | 25 (0.1%) |
| `arm_2_dw_rot03_k3` | 19437 | 17847 (91.8%) | 1184 (6.1%) | 384 (2.0%) | 0 (0.0%) | 22 (0.1%) |
| `arm_3_dw_rot0_k1` | 23450 | 21302 (90.8%) | 1578 (6.7%) | 544 (2.3%) | 1 (0.0%) | 25 (0.1%) |
| `arm_4_dw_rot03_k1` | 22808 | 20760 (91.0%) | 1486 (6.5%) | 527 (2.3%) | 3 (0.0%) | 32 (0.1%) |

### Explorer of the Seas GI onsets versus VSP postings, strictly separated

| Cohort | Arm | Day-7 GI pax med [min,max] | pax GI % | Day-7 GI crew med [min,max] | crew GI % | infirmary pax med [min,max] | infirmary crew med [min,max] | VSP pax med [min,max] | VSP pax % | VSP crew med [min,max] | VSP crew % |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Non-Food Explicit-5 | `arm_0_shipped_baseline` | 9.5 [5.0, 86.0] | 0.29% | 1.5 [0.0, 16.0] | 0.13% | 1.0 [0.0, 22.0] | 0.5 [0.0, 2.0] | 6.0 [4.0, 52.0] | 0.18% | 0.5 [0.0, 5.0] | 0.04% |
| Non-Food Explicit-5 | `arm_1_dw_rot0_k3` | 299.0 [5.0, 516.0] | 9.21% | 73.5 [0.0, 151.0] | 6.21% | 49.0 [0.0, 113.0] | 11.5 [0.0, 28.0] | 132.0 [5.0, 282.0] | 4.07% | 30.5 [0.0, 68.0] | 2.58% |
| Non-Food Explicit-5 | `arm_2_dw_rot03_k3` | 308.5 [5.0, 507.0] | 9.51% | 80.0 [0.0, 157.0] | 6.76% | 43.0 [0.0, 107.0] | 10.5 [0.0, 23.0] | 125.0 [4.0, 278.0] | 3.85% | 29.0 [0.0, 62.0] | 2.45% |
| Non-Food Explicit-5 | `arm_3_dw_rot0_k1` | 423.0 [6.0, 561.0] | 13.04% | 113.0 [0.0, 196.0] | 9.55% | 78.5 [1.0, 113.0] | 16.5 [0.0, 42.0] | 199.5 [4.0, 299.0] | 6.15% | 53.5 [0.0, 104.0] | 4.52% |
| Non-Food Explicit-5 | `arm_4_dw_rot03_k1` | 288.0 [8.0, 605.0] | 8.88% | 81.0 [9.0, 150.0] | 6.85% | 34.5 [1.0, 117.0] | 11.0 [0.0, 32.0] | 104.5 [7.0, 320.0] | 3.22% | 33.0 [3.0, 69.0] | 2.79% |
| Food-Only Minted-8 | `arm_0_shipped_baseline` | 64.0 [16.0, 365.0] | 1.97% | 11.0 [1.0, 87.0] | 0.93% | 18.0 [1.0, 100.0] | 2.0 [0.0, 12.0] | 38.5 [9.0, 248.0] | 1.19% | 5.5 [0.0, 43.0] | 0.46% |
| Food-Only Minted-8 | `arm_1_dw_rot0_k3` | 560.5 [42.0, 693.0] | 17.27% | 113.0 [1.0, 272.0] | 9.55% | 112.5 [3.0, 151.0] | 17.5 [0.0, 51.0] | 304.5 [15.0, 394.0] | 9.38% | 47.5 [1.0, 142.0] | 4.02% |
| Food-Only Minted-8 | `arm_2_dw_rot03_k3` | 604.0 [189.0, 651.0] | 18.61% | 124.0 [17.0, 196.0] | 10.48% | 111.0 [22.0, 151.0] | 23.0 [2.0, 35.0] | 305.5 [53.0, 377.0] | 9.41% | 60.0 [4.0, 105.0] | 5.07% |
| Food-Only Minted-8 | `arm_3_dw_rot0_k1` | 530.0 [37.0, 641.0] | 16.33% | 129.0 [0.0, 300.0] | 10.90% | 98.0 [5.0, 142.0] | 21.5 [0.0, 59.0] | 276.0 [15.0, 375.0] | 8.51% | 59.5 [0.0, 155.0] | 5.03% |
| Food-Only Minted-8 | `arm_4_dw_rot03_k1` | 558.0 [162.0, 738.0] | 17.20% | 131.5 [11.0, 221.0] | 11.12% | 102.0 [19.0, 166.0] | 23.0 [1.0, 44.0] | 285.5 [56.0, 434.0] | 8.80% | 54.0 [3.0, 111.0] | 4.56% |

### Food-only minted-8 verbatim arm/hull table

| Arm | Hull | VSP | takeoff | A2 med [min,max] (mean) | A5_posted med [min,max] (k) | food dominant med [min,max] | fomite dominant med [min,max] | Sukhrie med [min,max] |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `arm_0_shipped_baseline` | `classic_cruise_1900` | 3/8 | 1/8 | 0.6844 [0.5625, 0.7584] (mean 0.6749) | 2.166 [1.950, 3.170] (k=3) | 28.5 [10.0, 154.0] | 35.0 [3.0, 130.0] | 0.000 [0.000, 0.320] |
| `arm_0_shipped_baseline` | `mega_cruise_5000` | 3/8 | 1/8 | 0.7107 [0.5946, 0.7340] (mean 0.6860) | 0.805 [0.790, 0.850] (k=3) | 79.5 [19.0, 566.0] | 101.0 [14.0, 268.0] | 0.028 [0.000, 1.093] |
| `arm_0_shipped_baseline` | `explorer_seas_06` | 3/8 | 2/8 | 0.7065 [0.5862, 0.7570] (mean 0.6840) | 2.388 [1.484, 2.740] (k=3) | 52.0 [20.0, 355.0] | 39.5 [6.0, 168.0] | 0.025 [0.000, 0.324] |
| `arm_0_shipped_baseline` | `isakbaeva_c1` | 3/8 | 1/8 | 0.6848 [0.4500, 0.7574] (mean 0.6462) | 1.831 [1.045, 2.507] (k=3) | 43.0 [18.0, 282.0] | 120.5 [16.0, 225.0] | 0.023 [0.000, 0.155] |
| `arm_1_dw_rot0_k3` | `classic_cruise_1900` | 5/8 | 4/8 | 0.6016 [0.2743, 0.7650] (mean 0.5650) | 1.712 [1.170, 4.667] (k=5) | 31.5 [10.0, 167.0] | 307.5 [146.0, 443.0] | 0.050 [0.006, 0.261] |
| `arm_1_dw_rot0_k3` | `mega_cruise_5000` | 8/8 | 3/8 | 0.6203 [0.5325, 0.7475] (mean 0.6351) | 2.136 [0.880, 4.990] (k=8) | 81.0 [21.0, 584.0] | 1170.5 [1002.0, 1345.0] | 0.056 [0.021, 0.101] |
| `arm_1_dw_rot0_k3` | `explorer_seas_06` | 6/8 | 5/8 | 0.6830 [0.2108, 0.7245] (mean 0.6034) | 2.237 [0.981, 2.669] (k=6) | 55.5 [20.0, 375.0] | 766.0 [169.0, 919.0] | 0.046 [0.012, 0.281] |
| `arm_1_dw_rot0_k3` | `isakbaeva_c1` | 7/8 | 6/8 | 0.6922 [0.3495, 0.7448] (mean 0.6269) | 1.836 [1.231, 6.576] (k=7) | 45.0 [16.0, 300.0] | 566.0 [407.0, 711.0] | 0.073 [0.024, 0.117] |
| `arm_2_dw_rot03_k3` | `classic_cruise_1900` | 7/8 | 2/8 | 0.6952 [0.2000, 0.7385] (mean 0.6141) | 1.770 [0.985, 3.063] (k=7) | 26.0 [9.0, 145.0] | 390.0 [99.0, 473.0] | 0.031 [0.014, 0.149] |
| `arm_2_dw_rot03_k3` | `mega_cruise_5000` | 6/8 | 7/8 | 0.6440 [0.3891, 0.7319] (mean 0.5914) | 1.614 [0.947, 3.050] (k=6) | 67.0 [17.0, 479.0] | 1174.0 [827.0, 1388.0] | 0.061 [0.023, 0.107] |
| `arm_2_dw_rot03_k3` | `explorer_seas_06` | 7/8 | 5/8 | 0.6779 [0.3939, 0.7496] (mean 0.6270) | 1.928 [1.309, 6.289] (k=7) | 50.5 [21.0, 319.0] | 756.0 [450.0, 985.0] | 0.034 [0.008, 0.064] |
| `arm_2_dw_rot03_k3` | `isakbaeva_c1` | 7/8 | 3/8 | 0.6888 [0.3901, 0.7408] (mean 0.6280) | 2.003 [0.767, 4.689] (k=7) | 34.0 [18.0, 251.0] | 677.5 [426.0, 788.0] | 0.043 [0.011, 0.091] |
| `arm_3_dw_rot0_k1` | `classic_cruise_1900` | 5/8 | 3/8 | 0.6023 [0.3369, 0.7431] (mean 0.5652) | 1.554 [1.244, 1.703] (k=5) | 31.0 [10.0, 168.0] | 283.0 [125.0, 471.0] | 0.039 [0.000, 0.231] |
| `arm_3_dw_rot0_k1` | `mega_cruise_5000` | 8/8 | 3/8 | 0.6288 [0.4912, 0.7338] (mean 0.6145) | 2.333 [0.847, 5.253] (k=8) | 83.0 [19.0, 588.0] | 1131.0 [904.0, 1379.0] | 0.057 [0.015, 0.156] |
| `arm_3_dw_rot0_k1` | `explorer_seas_06` | 6/8 | 2/8 | 0.6797 [0.2569, 0.7508] (mean 0.6107) | 1.615 [0.776, 2.104] (k=6) | 56.0 [20.0, 373.0] | 754.5 [119.0, 901.0] | 0.063 [0.028, 0.383] |
| `arm_3_dw_rot0_k1` | `isakbaeva_c1` | 6/8 | 5/8 | 0.6304 [0.2957, 0.7193] (mean 0.5807) | 2.102 [1.208, 3.463] (k=6) | 45.0 [17.0, 290.0] | 552.0 [493.0, 724.0] | 0.048 [0.021, 0.081] |
| `arm_4_dw_rot03_k1` | `classic_cruise_1900` | 7/8 | 5/8 | 0.6703 [0.3529, 0.7443] (mean 0.6233) | 1.608 [1.287, 2.726] (k=7) | 26.5 [8.0, 146.0] | 397.0 [56.0, 492.0] | 0.048 [0.012, 0.316] |
| `arm_4_dw_rot03_k1` | `mega_cruise_5000` | 7/8 | 5/8 | 0.6149 [0.4449, 0.7202] (mean 0.6089) | 2.356 [0.773, 3.822] (k=7) | 66.5 [13.0, 483.0] | 1136.5 [683.0, 1285.0] | 0.076 [0.038, 0.093] |
| `arm_4_dw_rot03_k1` | `explorer_seas_06` | 6/8 | 6/8 | 0.6705 [0.4023, 0.7317] (mean 0.6255) | 1.636 [1.264, 3.198] (k=6) | 48.0 [21.0, 326.0] | 840.0 [372.0, 931.0] | 0.059 [0.018, 0.140] |
| `arm_4_dw_rot03_k1` | `isakbaeva_c1` | 8/8 | 6/8 | 0.6697 [0.3614, 0.7560] (mean 0.6244) | 2.123 [0.802, 3.552] (k=8) | 37.0 [19.0, 245.0] | 681.5 [495.0, 879.0] | 0.027 [0.014, 0.212] |

## 3. Pathogen-free stoplight FWER table

| Hull | n | ALERT | syndromic AMBER | syndromic RED | environmental | clinical | VSP |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `classic_cruise_1900` | 10 | 0/10 | 0/10 | 0/10 | 0/10 | 10/10 | 0/10 |
| `explorer_seas_06` | 10 | 0/10 | 0/10 | 0/10 | 0/10 | 10/10 | 0/10 |
| `isakbaeva_c1` | 10 | 0/10 | 0/10 | 0/10 | 0/10 | 10/10 | 0/10 |
| `mega_cruise_5000` | 10 | 0/10 | 0/10 | 0/10 | 0/10 | 10/10 | 0/10 |

## 4. Analytical-HMC ingestion validation

`tools/reproducibility/adv020_cmdstan_verification.py` loaded the refreshed row-level CSV through `load_run_summary_input()` and the exact analytical-gradient HMC backend (`backend="hmc"`) completed with:

- `max_rhat = 1.00061` (required `<= 1.01`)
- `min_ess_bulk = 12000.0` (required `>= 1000`)
- `divergences = 0` (required `0`)
- ingestion receipt: `{"input_source_sha256": "ee5855a4c45796fbbdac584b4776d22b1d65e7955b2b94e086a4b69bdb3b22bc", "meta": {"N_runs": 360, "d0": 10.6, "n_outbreaks": 129, "outbreak_rate": 0.3583, "platforms": ["classic_cruise_1900", "explorer_seas_06", "mega_cruise_5000", "spirit_cruise_3000"], "stage": "outbreak", "surveillances": ["syndromic_shipped"], "vsp_ref": 0.05}, "provenance": {"basis": "raw row-level run_summary.csv", "input_type": "raw_run_summary_csv", "n_norovirus_rows": 360, "n_raw_rows": 400, "not_original_row_level_run_summary": false, "outcome_used_for_bernoulli_response": "outbreak_occurred", "reconstructed_from_aggregate": false}, "schema": "crusher/adv020-raw-run-summary-input/v2"}`
- validation result: `PASS`; receipt `campaigns/noro/p2_4_single_operating_point_reverify/receipts/hmc_validation/p2_4_analytical_hmc_validation.json`.

## 5. Execution provenance and local verification

- Exact measured commit `453418cca484d1792b6718f827282c6ea82a81e3` was built into the root Python 3.13 image and campaign overlay with matching overlay/base source SHA; the immutable digest above was used in the Batch job definition.
- Parent Batch job IDs counted in row-level artifact provenance: `{"31bd2d0d-f743-4644-9d5b-dfa6eaeb2961": 380, "9dd7bce7-29e6-4e0c-96fb-77a74eabdfd3": 19, "c4800363-7292-4d14-9e01-81255328dcef": 1}`. Because campaign completion markers are idempotent, `380` rows were newly executed by the full array and the exact same-image canary outputs (`19` scientific + `1` operational) were reused for their pre-registered matrix cells; the full array itself still completed `400/400` children successfully.
- Full-array attempt audit: `{"attempt_class_counts": {"ok": 400}, "children_listed": 400, "final_status_counts": {"SUCCEEDED": 400}, "retried_children": 0}`; receipt `campaigns/noro/p2_4_single_operating_point_reverify/receipts/full_array_audit.json`.
- Image digest counts in row-level artifact provenance: `{"sha256:10ac247c4283273372407036487f89c29c0c72621619e15fb32a0b19882e04e7": 400}`.
- Engine SHA counts in row-level artifact provenance: `{"453418cca484d1792b6718f827282c6ea82a81e3": 400}`.
- Engine tree SHA counts in row-level artifact provenance: `{"cf17a7a7d3e40242fb95fe0ef9f4414cf18d2117581c94252ad3001765dcf0b3": 400}`.
- Local verification commands and outcomes:

- `source .venv/bin/activate` (`Python 3.13.3`) before the user-specified local commands.
- `python3 tools/sanity_checker.py --from-config`: PASS (exit `0`).
- `python3 scripts/clock_guard.py`: PASS (exit `0`).
- `pytest -q tests/test_stage0_governance_contracts.py tests/test_c4_p7_noro_single_operating_point.py tests/test_p2_1_noro_asym_and_passenger_physics.py`: PASS (`45 passed in 20.57s`).
- `python3 scripts/sonar_guard.py`: exit `1`. The no-argument mode scans the entire pre-existing `tests/` tree and reports `235` mechanical findings in unchanged legacy test files; all findings are confined to test files unchanged by this campaign diff. The repository/CI-scoped guards all pass: tracked non-test Python Sonar exit `0`, tracked non-test Python clock exit `0`, workflow Sonar exit `0`, action Sonar exit `0`, and config clock exit `0`.


## 6. Aggregation definitions used for the verbatim gates

- C1 counts a mega non-food posting as passenger-driven when `pax_reported_ar >= 0.03`; crew-only means not passenger-driven and `crew_reported_ar >= 0.03`.
- C2 uses the mean of posted-voyage row-level `a5_posted`, separately for the fleet hulls (`classic_cruise_1900`, `mega_cruise_5000`, `isakbaeva_c1`) and `explorer_seas_06`; both must lie in `[2.5, 4.5]`.
- C4 uses the median of the ten per-voyage strict-temporal cabinmate SAR values on Isakbaeva Cruise 1.
- C5 uses the median row-level Sukhrie ratio separately in the non-food and food-only cohorts and requires both medians `<= 0.67` plus total `sukhrie_sec_unknown == 0` across active rows.
- C6 uses top-level multimodal `ALERT` over the 40 shipped-baseline pathogen-free voyages. Syndromic, environmental, and clinical channel counts are reported separately in §3.

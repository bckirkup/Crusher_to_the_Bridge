# P2-4 v3 first-20 scientific canary readout

All 20 cells are `nonfood_explicit5`, biological seed `8105`: five arms × four hulls. `primary_from_common_source_food` is available in diagnostics but is not a food-cohort lot measurement in this canary slice.

| index | arm | hull | VSP posted | A5 posted | unknown | sym | asym-only | recovered | food primary | wall s |
|---:|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| 0 | `arm_0_shipped_baseline` | `classic_cruise_1900` | False |  | 0 | 7 | 0 | 0 | 0 | 36.8 |
| 1 | `arm_0_shipped_baseline` | `mega_cruise_5000` | False |  | 0 | 0 | 0 | 0 | 0 | 130.2 |
| 2 | `arm_0_shipped_baseline` | `explorer_seas_06` | False |  | 0 | 4 | 0 | 1 | 0 | 90.8 |
| 3 | `arm_0_shipped_baseline` | `isakbaeva_c1` | False |  | 0 | 13 | 0 | 1 | 0 | 76.1 |
| 4 | `arm_1_dw_rot0_k3` | `classic_cruise_1900` | True | 5.438683 | 0 | 349 | 5 | 10 | 0 | 79.3 |
| 5 | `arm_1_dw_rot0_k3` | `mega_cruise_5000` | False |  | 0 | 367 | 56 | 14 | 0 | 292.5 |
| 6 | `arm_1_dw_rot0_k3` | `explorer_seas_06` | False |  | 0 | 64 | 8 | 1 | 0 | 119.8 |
| 7 | `arm_1_dw_rot0_k3` | `isakbaeva_c1` | True | 3.186573 | 0 | 548 | 12 | 24 | 0 | 141.8 |
| 8 | `arm_2_dw_rot03_k3` | `classic_cruise_1900` | True | 3.605698 | 0 | 429 | 5 | 18 | 0 | 77.4 |
| 9 | `arm_2_dw_rot03_k3` | `mega_cruise_5000` | True | 6.440000 | 0 | 917 | 9 | 45 | 0 | 325.4 |
| 10 | `arm_2_dw_rot03_k3` | `explorer_seas_06` | False |  | 0 | 265 | 3 | 19 | 0 | 138.9 |
| 11 | `arm_2_dw_rot03_k3` | `isakbaeva_c1` | True | 3.889344 | 0 | 534 | 12 | 16 | 0 | 138.9 |
| 12 | `arm_3_dw_rot0_k1` | `classic_cruise_1900` | True | 5.761317 | 0 | 425 | 3 | 5 | 0 | 80.9 |
| 13 | `arm_3_dw_rot0_k1` | `mega_cruise_5000` | False |  | 0 | 384 | 31 | 30 | 0 | 292.9 |
| 14 | `arm_3_dw_rot0_k1` | `explorer_seas_06` | False |  | 0 | 405 | 19 | 6 | 0 | 161.4 |
| 15 | `arm_3_dw_rot0_k1` | `isakbaeva_c1` | True | 2.794171 | 0 | 615 | 15 | 15 | 0 | 143.6 |
| 16 | `arm_4_dw_rot03_k1` | `classic_cruise_1900` | True | 1.028019 | 0 | 467 | 13 | 15 | 0 | 77.4 |
| 17 | `arm_4_dw_rot03_k1` | `mega_cruise_5000` | True | 6.164706 | 0 | 1089 | 21 | 41 | 0 | 334.5 |
| 18 | `arm_4_dw_rot03_k1` | `explorer_seas_06` | False |  | 0 | 399 | 6 | 25 | 0 | 162.8 |
| 19 | `arm_4_dw_rot03_k1` | `isakbaeva_c1` | True | 4.491803 | 0 | 490 | 19 | 15 | 0 | 138.6 |

## Wall-clock distribution

{
  "min": 36.8,
  "mean": 152.0,
  "median": 138.75,
  "max": 334.5
}

## Per-arm rollup

```json
{
  "arm_0_shipped_baseline": {
    "cells": 4,
    "vsp_posted_count": 0,
    "a5_posted_nonnull_count": 0,
    "a5_posted_mean": null,
    "a5_posted_min": null,
    "a5_posted_max": null,
    "wall_clock_mean_s": 83.475,
    "wall_clock_min_s": 36.8,
    "wall_clock_max_s": 130.2,
    "secondary_from_unknown": 0,
    "primary_from_common_source_food": 0,
    "secondary_from_symptomatic": 24,
    "secondary_from_asymptomatic": 0,
    "secondary_from_recovered_shedding": 2
  },
  "arm_1_dw_rot0_k3": {
    "cells": 4,
    "vsp_posted_count": 2,
    "a5_posted_nonnull_count": 2,
    "a5_posted_mean": 4.312628,
    "a5_posted_min": 3.186573,
    "a5_posted_max": 5.438683,
    "wall_clock_mean_s": 158.35,
    "wall_clock_min_s": 79.3,
    "wall_clock_max_s": 292.5,
    "secondary_from_unknown": 0,
    "primary_from_common_source_food": 0,
    "secondary_from_symptomatic": 1328,
    "secondary_from_asymptomatic": 81,
    "secondary_from_recovered_shedding": 49
  },
  "arm_2_dw_rot03_k3": {
    "cells": 4,
    "vsp_posted_count": 3,
    "a5_posted_nonnull_count": 3,
    "a5_posted_mean": 4.645014,
    "a5_posted_min": 3.605698,
    "a5_posted_max": 6.44,
    "wall_clock_mean_s": 170.15,
    "wall_clock_min_s": 77.4,
    "wall_clock_max_s": 325.4,
    "secondary_from_unknown": 0,
    "primary_from_common_source_food": 0,
    "secondary_from_symptomatic": 2145,
    "secondary_from_asymptomatic": 29,
    "secondary_from_recovered_shedding": 98
  },
  "arm_3_dw_rot0_k1": {
    "cells": 4,
    "vsp_posted_count": 2,
    "a5_posted_nonnull_count": 2,
    "a5_posted_mean": 4.277744,
    "a5_posted_min": 2.794171,
    "a5_posted_max": 5.761317,
    "wall_clock_mean_s": 169.7,
    "wall_clock_min_s": 80.9,
    "wall_clock_max_s": 292.9,
    "secondary_from_unknown": 0,
    "primary_from_common_source_food": 0,
    "secondary_from_symptomatic": 1829,
    "secondary_from_asymptomatic": 68,
    "secondary_from_recovered_shedding": 56
  },
  "arm_4_dw_rot03_k1": {
    "cells": 4,
    "vsp_posted_count": 3,
    "a5_posted_nonnull_count": 3,
    "a5_posted_mean": 3.894843,
    "a5_posted_min": 1.028019,
    "a5_posted_max": 6.164706,
    "wall_clock_mean_s": 178.325,
    "wall_clock_min_s": 77.4,
    "wall_clock_max_s": 334.5,
    "secondary_from_unknown": 0,
    "primary_from_common_source_food": 0,
    "secondary_from_symptomatic": 2445,
    "secondary_from_asymptomatic": 59,
    "secondary_from_recovered_shedding": 96
  }
}
```

## Per-hull rollup

```json
{
  "classic_cruise_1900": {
    "cells": 5,
    "vsp_posted_count": 4,
    "a5_posted_nonnull_count": 4,
    "a5_posted_mean": 3.958429,
    "a5_posted_min": 1.028019,
    "a5_posted_max": 5.761317,
    "wall_clock_mean_s": 70.36,
    "wall_clock_min_s": 36.8,
    "wall_clock_max_s": 80.9,
    "secondary_from_unknown": 0,
    "primary_from_common_source_food": 0,
    "secondary_from_symptomatic": 1677,
    "secondary_from_asymptomatic": 26,
    "secondary_from_recovered_shedding": 48
  },
  "explorer_seas_06": {
    "cells": 5,
    "vsp_posted_count": 0,
    "a5_posted_nonnull_count": 0,
    "a5_posted_mean": null,
    "a5_posted_min": null,
    "a5_posted_max": null,
    "wall_clock_mean_s": 134.74,
    "wall_clock_min_s": 90.8,
    "wall_clock_max_s": 162.8,
    "secondary_from_unknown": 0,
    "primary_from_common_source_food": 0,
    "secondary_from_symptomatic": 1137,
    "secondary_from_asymptomatic": 36,
    "secondary_from_recovered_shedding": 52
  },
  "isakbaeva_c1": {
    "cells": 5,
    "vsp_posted_count": 4,
    "a5_posted_nonnull_count": 4,
    "a5_posted_mean": 3.590473,
    "a5_posted_min": 2.794171,
    "a5_posted_max": 4.491803,
    "wall_clock_mean_s": 127.8,
    "wall_clock_min_s": 76.1,
    "wall_clock_max_s": 143.6,
    "secondary_from_unknown": 0,
    "primary_from_common_source_food": 0,
    "secondary_from_symptomatic": 2200,
    "secondary_from_asymptomatic": 58,
    "secondary_from_recovered_shedding": 71
  },
  "mega_cruise_5000": {
    "cells": 5,
    "vsp_posted_count": 2,
    "a5_posted_nonnull_count": 2,
    "a5_posted_mean": 6.302353,
    "a5_posted_min": 6.164706,
    "a5_posted_max": 6.44,
    "wall_clock_mean_s": 275.1,
    "wall_clock_min_s": 130.2,
    "wall_clock_max_s": 334.5,
    "secondary_from_unknown": 0,
    "primary_from_common_source_food": 0,
    "secondary_from_symptomatic": 2757,
    "secondary_from_asymptomatic": 117,
    "secondary_from_recovered_shedding": 130
  }
}
```

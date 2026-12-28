# COVID-DP-ROUTE-DECOMP-02b arm_2_3 Intermediate-Theta Bracket Design

## Overview

- **Campaign ID:** `COVID-DP-ROUTE-DECOMP-02B-THETA-BRACKET-01` (`status: pre_registered_unexecuted`, `campaign_class: exploratory_diagnostic`).
- **Objective:** Measure the `arm_2_3_agnostic` **ashore** response surface at fine interior `theta` resolution strictly between the already measured v7 endpoints `1780` and `3160`, using zero edits to `crusher_labs/`, `engines/`, or `data/`.
- **Motivating v7 measurements:** at `theta=1780`, `before_share` passed but `during_passenger` was below band; at `theta=3160`, `during_passenger` passed but `before_share` was above band. This bracket measures whether the frozen timing bands overlap anywhere inside that interval. T4 and capture are measured alongside under their unchanged frozen rules.
- **Protocol binding:** `protocols_path = "data/config/protocols_covid_dp_dedicated.json"`, scheduled protocol `SOP-017-DEDDEPT`.
- **Total cell budget:** **1,920 cells** = **12 interior theta points × 160 seeds/point**.

## Frozen theta and seed plan

The 12 interior points are approximately log-spaced integer values, frozen before execution:

`1860, 1944, 2032, 2124, 2220, 2320, 2425, 2534, 2648, 2768, 2893, 3024`

The endpoints `1780` and `3160` are **not rerun** in this bracket; their v7 measurements are context only. This keeps the campaign exactly on the requested intermediate bracket.

The same fresh seed list `20300101..20300260` (`n = 160`) is reused at every theta point. This is intentional paired-CRN response-curve design: each theta has 160 independent voyage replicates, and identical seed labels across theta permit paired adjacent-theta diagnostics. These seeds are fresh relative to v5/v6/v7, the DP-UNION-04 reserve, and sealed `GM-BLIND-VAL-02`; reuse occurs only across theta points inside this campaign.

## Arm and controls

Only `arm_2_3_agnostic` runs, ashore only. Controls are exactly the v7 ship-agnostic Arm 2 + Arm 3 tokens:

- `pcr_sensitivity_mode="ct_coupled_probit"`
- `pcr_ct_coupled=true`
- `post_day21_rna_clearance_tail=true`
- `puhach_viable_exponent=0.2403`
- `within_host_correlation=0.5`

No new epidemiological constants or tuning knobs are introduced.

## Frozen reporting contract and inference plan

The v7 / DP-UNION-04 frozen measurement rules are reported without modification:

- `capture_serial_icc >= 0.67` (founder median and pooled ex-index both);
- `during_passenger in [150, 350]`, Days 16–30, `lag_0d` primary;
- `before_share in [0.073, 0.273]`, `lag_0d` primary;
- ignition mass 50 by day 9;
- founder quota `>= 20` founder cells;
- crew-exemption window `[0.20, 0.30]`;
- Day-31 Mizumoto T4 `[0.44, 0.50]`, `through_day <= 31`, Day-34 `crew_wave` excluded.

Formal core admissibility is the v7 scored-leg rule. T4 remains a separate frozen audit and is reported alongside it, not silently conflated. The readout reports:

1. per-theta frozen gate measurements and pass/fail sets;
2. percentile bootstrap 95% intervals for founder-class medians (`2000` resamples, seed `20261228`, predeclared);
3. paired seed-by-seed adjacent-theta deltas for `before_share`, `during_passenger`, `capture_serial_icc`, and founder-class T4 as descriptive diagnostics only.

**No theta selection, equivalence-set lock, promotion, `DP-UNION-04` launch, or Greg Mortimer execution is performed.** Paired adjacent-theta diagnostics are never a selection family.

## Firewall and governance

- `gm_blind_val_02` remains strictly sealed (`theta_lock.theta: null`).
- `covid.H5` and `covid.T3` remain forbidden/unscored.
- No held-out target files are read by the readout.
- Norovirus, `DP-UNION-04`, and `gm_blind_val_02` are not launched.
- Direct PI instruction on 2026-12-28 authorized this immediate higher-resolution exploratory diagnostic. It is not a production calibration grid or theta-selection campaign.

## Execution status

Pre-registered; no cells have run at the time this design is frozen.

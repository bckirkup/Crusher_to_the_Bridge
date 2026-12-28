# COVID-DP-ROUTE-DECOMP-02b-v6 Orthogonal Factorial Design

## Overview

- **Campaign ID:** `COVID-DP-ROUTE-DECOMP-02b-v6` (`status: pre_registered_unexecuted` at design freeze, `campaign_class: exploratory_diagnostic`).
- **Execution status addendum (2026-12-28):** partially executed at frozen `7c59956665b87bf02ff6652c0c90d66381c7260c`; `434/530` artifacts completed because all `96` Arm 1a children failed deterministically in the frozen container. See `docs/ledger/STEP2-C9-DECOMP-EXECUTION-01.md`; the design thresholds below remain the frozen pre-registration text.
- **Objective:** Unbundle and orthogonally test the Cycle 8 root-cause remediation mechanisms (`ADV-119`, `ADV-120`, `ADV-121`, `ADV-122`, `ADV-123`, `ADV-032`, `ADV-035`, `ADV-059`) against a clean `v5` baseline (`Arm 0`) with zero goalpost shifts from `DP-UNION-04` and strict holdout sealing (`campaigns/covid/gm_blind_val_02/` sealed, `covid.H5` and `covid.T3` excluded).
- **Total Cell Budget:** **530 cells** across **30 paired CRN blocks**:
  - **Primary Orthogonal Factorial:** `5` arms × `2` thetas (`3160`, `5620`) × `24` paired Common Random Numbers (CRN) `aboard`/`ashore` biology seeds (`48` cells/arm/theta; `96` cells/arm; respecting the `<= 24` seeds/block ceiling) = **480 primary cells**, targeting `n_f >= 20` founder cells per arm-theta cell.
    - `theta = 3160` biology seeds: `20200401..20200424` (shared across all 5 arms and paired across `ashore` / `aboard`).
    - `theta = 5620` biology seeds: `20200501..20200524` (disjoint from `theta = 3160`, shared across all 5 arms and paired across `ashore` / `aboard`).
  - **Sensitivity Arms (5/5 with epidemic-outcome evaluation):** `5` arms (`sens_puhach_correlated_bursts`, `sens_exponential_dose_response`, `sens_day7_viable_cutoff`, `sens_zhou_mask_rna`, `sens_davies_flat_adult_susceptibility`) × `5` paired CRN `aboard`/`ashore` biology seeds (`20200601..20200605`, `10` cells/arm) = **50 sensitivity cells**.

## Orthogonal Arms & Pre-Registered `DP -> GM` Transfer Matrix

| Arm ID | Mechanism | Active Parameter Tokens | `DP -> GM` Transfer |
|---|---|---|---|
| `arm_0_control` | Clean `v5` baseline + live `ADV-123` telemetry (`ADV-078`/`ADV-060`/`ADV-036`) + paired CRN seeds | *(baseline defaults)* | `baseline_reference` |
| `arm_1a_subclinical` | Unified Wang 2022 / Davies 2020 `subclinical` vs `mild` predicate + strictly Day-31 Mizumoto `[0.44, 0.50]` `T4` | `subclinical_predicate_mode="clinical_only"` | **Ship-Agnostic (Transfers to GM)** |
| `arm_1b_dp_seam` | Pass-1 strictly never-swabbed passengers (retests -> Pass-2; `_is_crew()` before `RULE_SYMPTOMATIC_OR_CONTACT`) + Feb 19–21 passenger disembarkations + `SOP-017-DEDDEPT` Day-34 continuity | `dp_pass1_never_swabbed_only=true`, `dp_feb19_21_disembarkation=true` | **DP-Specific Seam (Does NOT transfer to GM)** |
| `arm_2_ct_pcr_tail` | Externally parameterized Ct-coupled probit repeat PCR sensitivity (`<= 10%` peak-day permanent FN lock) + smooth Cevik (`22.8 d`)/Fontana (`24.2 d`) post-Day-21 RNA clearance tail | `pcr_sensitivity_mode="ct_coupled_probit"`, `pcr_ct_coupled=true`, `post_day21_rna_clearance_tail=true` | **Ship-Agnostic (Transfers to GM)** |
| `arm_3_puhach_corr` | Externally sourced Puhach 2022 `gamma = 0.2403` viable burst exponent + `within_host_correlation = 0.5` replacing uncorrelated `122.86x` RNA bursts | `puhach_viable_exponent=0.2403`, `within_host_correlation=0.5` | **Ship-Agnostic (Transfers to GM)** |

## Frozen Thresholds (Zero Goalpost Shifts) & Anti-Tuning Bans

- All scored thresholds are verified programmatically against `picard_framework/runs/covid_dp_union_04_design.json` by `validator.py`:
  - `capture_serial_icc >= 0.67` (founder median and pooled ex-index).
  - `during_passenger` in `[150, 350]` across Days `16–30`.
  - `timing_before_share` in `[0.073, 0.273]` (`0.173 ± 0.10`, `lag_0d` primary).
  - `timing_ignition` mass `50` by `day_max = 9`.
  - `crew_exemption_window` in `[0.20, 0.30]`, `founder_min_cells >= 20`, `kagoshima_ashore_share` in `[0.40, 0.60]`.
  - `T4` strictly Day-31 Mizumoto `[0.44, 0.50]` (Day-34 `crew_wave` strictly excluded).
  - `sens_exponential_dose_response` pre-Day-16 attack rate `< 25%` (`< 0.25`) and non-extinct (`>= 1` founder).
- **Explicit Anti-Tuning Bans:**
  1. BAN mixing Day-34 `crew_wave` into Day-31 Mizumoto `T4`.
  2. BAN shifting NIID symptom-onset dates to `lag_1d` (`lag_0d` remains primary).
  3. BAN shifting `index_onset_day` off Jan 19 (`onset_day = 3.0`) to dodge Kagoshima.
  4. BAN tuning `serial_swab_icc = 0.825` as a free knob.

## Statistical Inference

- **Holm-Bonferroni FWER control** (`alpha = 0.05`, family size `m = 4` across `Arm 1a`, `Arm 1b`, `Arm 2`, `Arm 3` vs `Arm 0`).
- **Paired CRN sign-flip permutation tests** on shared biology seeds (`ashore - aboard` within arm; `Arm k - Arm 0` across arms).
- **Independent-seed two-sample permutation tests** strictly requiring disjoint biology seed sets (rejecting overlapping seeds) to guard against CRN dependence inflation.

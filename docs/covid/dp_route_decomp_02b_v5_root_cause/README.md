# `COVID-DP-ROUTE-DECOMP-02b-v5` Mechanistic Root-Cause Investigation (Zero-Tuning)

Zero-tuning mechanistic forensic audit of the frozen `fb863b316b53` (`PR #1594`) `COVID-DP-ROUTE-DECOMP-02b-v5` runtime via bit-for-bit deterministic replay of all 100 primary Day 0–5 cells and all 20 full 840-epoch founder trajectories (`max_abs_diff = 4.803e-07` vs. `docs/covid/covid_dp_route_decomp_02b_receipt_v5.json`).

## Cycle 8 Erratum (`ADV-122`)

Verified programmatically via [`verify_erratum.py`](verify_erratum.py) against `picard_framework/runs/covid_dp_union_04_design.json` and `data/wave1_100cells_founder_formation.csv`:

- **Frozen Capture Floor (`75%` $\to$ `67%`):** Corrected all text and regenerated `assets/fig1_capture_decomposition.{png,svg}` to the frozen `0.67` (`67%`) capture floor (`founder_class_median_and_pooled_ex_index_both_ge_0.67_unweighted_all_cell_banned`).
- **Pass-1 Retest Attribution (`Pass-2` $\to$ `Pass-1`):** Corrected Step-1 `other_passengers` starvation attribution from Pass 2 (leftover-capacity only, `crusher_labs/testing_campaign.py:694–697`) to **Pass-1 `retest_on_new_indication`** (`testing_campaign.py:684–692`, `syndromic.py:1196–1220`) plus pre-wave crew triage leakage (`testing_campaign.py:555–563`).
- **Kagoshima Independent-Seed Inference:** Recomputed exact seed-level tests accounting for CRN even/odd seed-parity lock (`n = 20` unique seeds; $\theta$-residualized `ICC(1) = 0.3429`, `DEFF = 2.3715`, `N_eff = 42.17/100`): **`5/10` vs. `5/10` unique ever-founder seeds (Fisher exact `p = 1.0000`)** and exact `C(20, 10) = 184,756` permutation test **two-sided `p = 0.2189`**.
- **Anti-Tuning Guardrails & `DP -> GM` Transfer Matrix:** Added the pre-registered *Diamond Princess* $\to$ *Greg Mortimer* (`DP -> GM`) transfer matrix separating ship-agnostic fixes (Arms `1a`, `2`, `3`) from DP-specific seams (Arm `1b`, Kagoshima itinerary, diagnostic columns), and explicitly prohibited Day-34 mixing into Mizumoto Day-31 `T4`, promoting `lag_1d` over primary `lag_0d`, or shifting `index_onset_day` off Jan 19.

## Contents

- **Full Report:** [`covid_v5_root_cause_report.md`](covid_v5_root_cause_report.md)
- **Verification & Figure 1 Regeneration Script:** [`verify_erratum.py`](verify_erratum.py) (`python3 verify_erratum.py --check`)
- **Diagnostic Figures (`assets/`, `.png` + `.svg` pairs):**
  - [`assets/fig1_capture_decomposition.png`](assets/fig1_capture_decomposition.png) — Host-level capture & loss channels against the frozen `67%` floor + early-cohort (`D0–4`) collapse
  - [`assets/fig2_capacity_crowding_and_t4.png`](assets/fig2_capacity_crowding_and_t4.png) — 3,063 pre-wave testing-capacity crowding (Pass-1 `retest_on_new_indication`) + 5-state T4 decomposition & diagnostic Day-34 contrast
  - [`assets/fig3_kagoshima_founder_formation.png`](assets/fig3_kagoshima_founder_formation.png) — Day-2 peak-emission Kagoshima collision & burst-gated founder scarcity (seed-level permutation `p = 0.2189`, `5/10` vs. `5/10` Fisher `p = 1.000`)
  - [`assets/fig4_before_share_lag_and_gt.png`](assets/fig4_before_share_lag_and_gt.png) — Primary `lag_0d` vs. diagnostic `lag_1d` phase-space trajectory & realized `D0–15` generation-time contraction
- **Curated Data Tables (`data/`):**
  - [`data/wave1_100cells_founder_formation.csv`](data/wave1_100cells_founder_formation.csv)
  - [`data/wave2_20founders_rung_summary.csv`](data/wave2_20founders_rung_summary.csv)
  - [`data/wave2_20founders_per_cell.csv`](data/wave2_20founders_per_cell.csv)
  - [`data/capture_attribution_by_theta.csv`](data/capture_attribution_by_theta.csv)
  - [`data/capture_by_cohort_and_role.csv`](data/capture_by_cohort_and_role.csv)
  - [`data/t4_decomposition_by_theta.csv`](data/t4_decomposition_by_theta.csv)
  - [`data/capacity_retest_audit_4raw.csv`](data/capacity_retest_audit_4raw.csv)

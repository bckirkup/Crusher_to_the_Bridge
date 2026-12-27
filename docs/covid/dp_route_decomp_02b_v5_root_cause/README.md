# `COVID-DP-ROUTE-DECOMP-02b-v5` Mechanistic Root-Cause Investigation (Zero-Tuning)

Zero-tuning mechanistic forensic audit of the frozen `fb863b316b53` (`PR #1594`) `COVID-DP-ROUTE-DECOMP-02b-v5` runtime via bit-for-bit deterministic replay of all 100 primary Day 0–5 cells and all 20 full 840-epoch founder trajectories (`max_abs_diff = 4.803e-07` vs. `docs/covid/covid_dp_route_decomp_02b_receipt_v5.json`).

## Contents

- **Full Report:** [`covid_v5_root_cause_report.md`](covid_v5_root_cause_report.md)
- **Diagnostic Figures (`assets/`, `.png` + `.svg` pairs):**
  - [`assets/fig1_capture_decomposition.png`](assets/fig1_capture_decomposition.png) — Host-level capture & loss channels + early-cohort (`D0–4`) collapse
  - [`assets/fig2_capacity_crowding_and_t4.png`](assets/fig2_capacity_crowding_and_t4.png) — 3,063 pre-wave testing-capacity crowding + 5-state T4 decomposition & Day-34 lift
  - [`assets/fig3_kagoshima_founder_formation.png`](assets/fig3_kagoshima_founder_formation.png) — Day-2 peak-emission Kagoshima collision & burst-gated founder scarcity
  - [`assets/fig4_before_share_lag_and_gt.png`](assets/fig4_before_share_lag_and_gt.png) — Lag-0d vs. lag-1d phase-space trajectory & realized `D0–15` generation-time contraction
- **Curated Data Tables (`data/`):**
  - [`data/wave1_100cells_founder_formation.csv`](data/wave1_100cells_founder_formation.csv)
  - [`data/wave2_20founders_rung_summary.csv`](data/wave2_20founders_rung_summary.csv)
  - [`data/wave2_20founders_per_cell.csv`](data/wave2_20founders_per_cell.csv)
  - [`data/capture_attribution_by_theta.csv`](data/capture_attribution_by_theta.csv)
  - [`data/capture_by_cohort_and_role.csv`](data/capture_by_cohort_and_role.csv)
  - [`data/t4_decomposition_by_theta.csv`](data/t4_decomposition_by_theta.csv)
  - [`data/capacity_retest_audit_4raw.csv`](data/capacity_retest_audit_4raw.csv)

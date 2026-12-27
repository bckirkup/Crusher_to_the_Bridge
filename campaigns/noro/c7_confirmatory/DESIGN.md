# NORO-C7-CONFIRMATORY Powered Design (ADV-054 / 072 / 088 / 102 / 103)

- **Arm (`M = 1`, `holm_family_size = 1`):** `arm_c7_dw_rot0_k1_multiroute`
  - `sanitary_visit_mode = "dwell_weighted"`
  - `dining_rotation_probability = 0.0`
  - `emesis_detectable_min_episodes = 1`
  - `flush_aerosol_fraction = 2e-6` (Boles et al. 2021)
  - `flush_aerosol_exhaust_overboard = True` (USPH VSP / ISO 7547 / ASHRAE 170; `ADV-007`)
  - `sanitary_exit_hand_wash = True` (Hilton et al. 2025 field-study virus arm `0.45–0.55 log10`; `ADV-089`)
- **Matrix (`320` cells across all 5 canonical cruise hulls including `expedition_cruise_450`):**
  - `nonfood_primary`: `45` seeds × `5` hulls = `225` cells (`86.98%` exact binomial power at `p1 = 0.45`, `96.38%` at `p1 = 0.50` vs `p0 = 0.25`, `alpha = 0.05` one-sided, `ADV-102`).
  - `food_only_parity`: `8` seeds × `5` hulls = `40` cells (`ADV-103`).
  - `pathogen_free_null`: `10` seeds × `5` hulls = `50` cells (`ADV-103`).
- **Firewalls:** `docs/norovirus/c5_confirmatory_n20_run_summary.csv` remains bit-identical (`SHA-256: 35fd164dd496f092fd9849f900c5efbc8feefcd4f472ef47b236cb5ff85d652f`); `isakbaeva_c1` Day-5 cabinmate OR remains strictly unscored (`day5_cabinmate_or_scored = False`); `crusher_labs/config.yaml:457` stays `sanitary_visit_mode: "none"`.

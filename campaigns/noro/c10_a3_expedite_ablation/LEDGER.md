# C10 Norovirus Option A1-Expedite 3-Hull Ablation Ledger

- **Campaign ID:** `noro_c10_a3_expedite_ablation`
- **Campaign Class:** `exploratory_diagnostic` (NOT a confirmatory promotion bundle)
- **Lifecycle Status:** `executed_canary_failed_halted_preproduction`
- **Matrix:** 408 cells total across 3 hulls (`explorer_seas_06`, `mega_cruise_5000` [A5 diagnostic-only pending `ADV-117`], `expedition_cruise_450`):
  - `nonfood_primary`: 360 cells (`N0_baseline` 90, `N1_hand_wash` 90, `N2_wet_unit_flush_low` [1e-9] 45, `N2_wet_unit_flush_johnson_hi` [8e-8] 45, `N3_rot0` 90; fresh CRN seeds `9301..9330` [`9301..9315` per N2 endpoint], authorized under retroactive PI `ADV-048` primary-arm waiver by `bckirkup`, `2026-12-28`)
  - `food_only_parity`: 48 cells (`N0_baseline`, `prevalence_scale = 0.1`, `explicit_seeds = []`; fresh seeds `9401..9416`)
- **Canary:** 36 cells (indices `0..35`: 2 CRN nonfood seeds `9301, 9302` × 5 arms × 3 hulls + 2 food parity seeds `9401, 9402` × 3 hulls)
- **Frozen execution pins:** source `bdc20c35148816bf27e46dae8fd73f4d0d712747`; image digest `sha256:7d32179dda6f899dd6219ea4cbaab1a137b9dc2bc0b44e20bfa96982f75e235a`; runtime tree SHA-256 `7402070e97bb63850580d3dfca38b04e2b13037cc238a7fa7725fd8554ccad0a`; overlay/base tree SHA-256 `e1fa68d18f2c5e8ea7d6756ac5e220125f3f210569f8b5366613ac786d719700`.
- **AWS Execution Status:** operational canary SUCCEEDED; all six scientific-canary arrays SUCCEEDED `6/6` each (`36/36` children, zero retries/failures). Scientific canary validation is `valid: false` because food-only seeds `9401`/`9402` produced identical coordinate-stripped all-zero scientific payloads on all three hulls. Production arrays were therefore not submitted; the 408-cell matrix is unmeasured.
- **Measurement of Record:** `../../../docs/ledger/NORO-C10-A3-EXPEDITE-EXECUTION-01.md`; concise readout `READOUT.md`; machine evidence under `receipts/`.
- **Next Decision:** re-freeze the food-parity leg before any successor submission: audit/repair or reseed food-only introduction so the scientific canary exercises nonzero food-route realizations, or explicitly accept zero-inflated food-only outcomes through a successor frozen nondegeneracy contract. Do not overwrite or mix `campaign/noro_c10_a3_expedite_ablation/`.

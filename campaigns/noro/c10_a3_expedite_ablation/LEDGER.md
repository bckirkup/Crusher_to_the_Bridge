# C10 Norovirus Option A1-Expedite 3-Hull Ablation Ledger

- **Campaign ID:** `noro_c10_a3_expedite_ablation`
- **Campaign Class:** `exploratory_diagnostic` (NOT a confirmatory promotion bundle)
- **Lifecycle Status:** `declared_pre_execution` (container image digest, `engine_git_sha`, and `engine_tree_sha256` remain `null` until unified image build after merge to `main`)
- **Matrix:** 408 cells total across 3 hulls (`explorer_seas_06`, `mega_cruise_5000` [A5 diagnostic-only pending `ADV-117`], `expedition_cruise_450`):
  - `nonfood_primary`: 360 cells (`N0_baseline` 90, `N1_hand_wash` 90, `N2_wet_unit_flush_low` [1e-9] 45, `N2_wet_unit_flush_johnson_hi` [8e-8] 45, `N3_rot0` 90; fresh CRN seeds `9301..9330` [`9301..9315` per N2 endpoint], authorized under retroactive PI `ADV-048` primary-arm waiver by `bckirkup`, `2026-12-28`)
  - `food_only_parity`: 48 cells (`N0_baseline`, `prevalence_scale = 0.1`, `explicit_seeds = []`; fresh seeds `9401..9416`)
- **Canary:** 36 cells (indices `0..35`: 2 CRN nonfood seeds `9301, 9302` × 5 arms × 3 hulls + 2 food parity seeds `9401, 9402` × 3 hulls)
- **AWS Dispatch Status:** pending PR merge, unified container build, pin verification, and 36-cell canary receipt.

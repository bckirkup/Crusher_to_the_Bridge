# C10b Norovirus Option A1-Expedite 3-Hull Ablation Ledger

- **Campaign ID:** `noro_c10b_a3_expedite_ablation`
- **Predecessor:** `noro_c10_a3_expedite_ablation` (`executed_canary_failed_halted_preproduction`, PR #1619; left immutable)
- **Campaign Class:** `exploratory_diagnostic` (NOT a confirmatory promotion bundle)
- **Lifecycle Status:** `declared_pre_execution` (submission blocked until container `image_digest`, `engine_git_sha`, and `engine_tree_sha256` are pinned post-merge)
- **S3 Prefix:** `campaign/noro_c10b_a3_expedite_ablation/` (fresh prefix; zero overlap with C10)
- **Matrix:** 408 cells total across 3 hulls (`explorer_seas_06`, `mega_cruise_5000` [A5 diagnostic-only pending `ADV-117`], `expedition_cruise_450`):
  - `nonfood_primary`: 360 cells (`N0_baseline` 90, `N1_hand_wash` 90, `N2_wet_unit_flush_low` [1e-9] 45, `N2_wet_unit_flush_johnson_hi` [8e-8] 45, `N3_rot0` 90; fresh disjoint CRN seeds `9501..9530` [`9501..9515` per N2 endpoint], under preserved PI `ADV-048` waiver)
  - `food_only_parity`: 48 cells (`N0_baseline`, `prevalence_scale = 0.1`, `explicit_seeds = []`; 16 fresh disjoint pre-voyage `0xF00D` receipt-positive seeds `10153, 10263, 10758, 11360, 12053, 12198, 12577, 15081, 17912, 18743, 19244, 19263, 19439, 19668, 20493, 20593` from scan `10001..20593`)
- **Canary:** 36 cells (indices `0..35`: 2 CRN nonfood seeds `9501, 9502` × 5 arms × 3 hulls + 2 receipt-positive food parity seeds `10153` [`salad_leaf`] and `10263` [`shellfish`] × 3 hulls)
- **AWS Execution Status:** Not yet submitted (`declared_pre_execution`).

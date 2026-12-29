# C10b Norovirus Option A1-Expedite 3-Hull Ablation (`noro_c10b_a3_expedite_ablation`)

**Campaign class:** `exploratory_diagnostic` (successor to halted `noro_c10_a3_expedite_ablation` [PR #1619]; validates the Option A1-expedite `VSP_AGE` reporting repair and fixed-arm contrasts across 3 hulls + pre-voyage receipt-conditioned `food_only_parity` — **NOT** a confirmatory promotion bundle).  
**Total cells:** **408 cells** across 3 canonical cruise hulls (`explorer_seas_06` [3,245 pax / 1,183 crew, 176 epochs], `mega_cruise_5000` [5,000 pax / 2,000 crew, 168 epochs; `A5_posted` diagnostic-only pending `ADV-117`], and `expedition_cruise_450` [300 pax / 150 crew, 168 epochs]):

- **`nonfood_primary` (360 cells):** 90 cells per orthogonal arm group (`N0`–`N3`, 30 CRN seeds/arm-group/hull under preserved PI `ADV-048` waiver), fresh CRN seed pool `9501..9530` (`9501..9515` per `N2` Johnson endpoint), strictly disjoint from C5/C7, C9, and halted C10 (`9301..9330`, `9401..9416`).
- **`food_only_parity` (48 cells):** 16 fresh disjoint receipt-positive seeds (`10153..20593`) × 3 hulls on `N0_baseline` (`prevalence_scale = 0.1`, `explicit_seeds = []`).
- **Canary receipt (36 cells, indices `0..35`):** 2 CRN nonfood seeds (`9501, 9502`) × 5 arm specs × 3 hulls (`30` cells) + 2 distinct-item-line food parity seeds (`10153` [`salad_leaf`], `10263` [`shellfish`]) × 3 hulls (`6` cells).

## Why C10 Halted & How C10b Fixes It (Zero Engine Changes, Zero Outcome Peeking)

`NORO-C10-A3-EXPEDITE-EXECUTION-01` (PR #1619) passed all AWS infrastructure, provenance, schema, reconciliation, AGE-ineligible (`0`), and VSP §7.3.1 checks across `36/36` canary children (`30/30` nonfood canary cells unique and nondegenerate), but halted pre-production because food-only canary seeds `9401`/`9402` returned identical all-zero outcomes (`ever_infected = 0`, `route_count_food = 0`, `vsp_posted = false`) on all 3 hulls.

Root-cause audit verified zero engine or Option A1-expedite defects:
1. Under `data/config/provisioning_sources.json` (`generic_cruise_port`, `single_line_receipt`, `raw_rte_only`, `prevalence_scale = 0.1`), combined per-voyage embarkation contamination probability is `0.194%` (`shellfish = 0.001290`, `salad_leaf = 0.000374`, `fresh_produce = 0.000279`, ~1 in 515 unscreened voyages).
2. `FOOD-SUPPLY-01` draws embarkation receipts on `SeedSequence(seed, spawn_key=(0xF00D,))` ahead of hull/venue draws (100% hull-independent). C5/C7 `FOOD_SEEDS` `(1021, 1883, 2960, 2964, 2989, 3643, 3669, 4066)` are the exact first 8 receipt-positive seeds in `1000..4099` (`8/8` positive), whereas C10's unscreened `9401..9416` had `0/16` receipt-positive seeds (`P(all 16 zero) = 96.94%`).
3. C10b restores C5/C7's exact pre-voyage `0xF00D` embarkation-receipt conditioning on fresh disjoint seeds `>= 10001` (scanning `10001..20593` with zero simulation epochs run and zero outcome peeking; `16 / 10,593 = 0.151%`): `10 shellfish`, `4 fresh_produce`, `2 salad_leaf`.
4. `validate.py` additionally fails closed on any `food_only_parity` cell with `cs_objects_count < 1` or `objects_provisioned_lot < 1`.

## Screened 16-Seed Disjoint `food_only_parity` Pool (`10001..20593`)

| # | Seed | Pre-Voyage Contaminated Item Line (`0xF00D`) | Canary |
|---:|---:|---|---|
| 1 | `10153` | `salad_leaf` | Yes |
| 2 | `10263` | `shellfish` | Yes |
| 3 | `10758` | `fresh_produce` | No |
| 4 | `11360` | `shellfish` | No |
| 5 | `12053` | `shellfish` | No |
| 6 | `12198` | `shellfish` | No |
| 7 | `12577` | `shellfish` | No |
| 8 | `15081` | `shellfish` | No |
| 9 | `17912` | `shellfish` | No |
| 10 | `18743` | `fresh_produce` | No |
| 11 | `19244` | `shellfish` | No |
| 12 | `19263` | `fresh_produce` | No |
| 13 | `19439` | `shellfish` | No |
| 14 | `19668` | `fresh_produce` | No |
| 15 | `20493` | `shellfish` | No |
| 16 | `20593` | `salad_leaf` | No |

## Governance & Safeguards Preserved
- **Fresh S3 Prefix & Campaign Directory:** `campaign/noro_c10b_a3_expedite_ablation/` (leaves halted `noro_c10_a3_expedite_ablation` and its PR #1619 evidence completely untouched).
- **PI `ADV-048` Waiver Preserved:** `30` CRN seeds/primary arm-group/hull (`360` primary + `48` `food_only_parity` = `408` cells total; authorized by `bckirkup`, `2026-12-28`).
- **Execution Status:** `lifecycle_status` is `"executed_matrix_complete_gate_failed"`: the full 408-cell matrix completed with exact provenance, but all five arm specs and the restored `food_only_parity` stratum fail frozen gates; `require_image_digest: true` remains fail-closed for unpinned submissions.
- **Unchanged Core Safeguards:** Option A1-expedite untouched; `crusher_labs/config.yaml` keeps `sanitary_visit_mode: "none"`; `docs/norovirus/c5_confirmatory_n20_run_summary.csv` remains bit-identical (`SHA-256: 35fd164dd496f092fd9849f900c5efbc8feefcd4f472ef47b236cb5ff85d652f`); `GM-BLIND-VAL-02` remains sealed; held-out anchors remain unscored.

# C10b Norovirus Option A1-Expedite 3-Hull Ablation Ledger

- **Campaign ID:** `noro_c10b_a3_expedite_ablation`
- **Predecessor:** `noro_c10_a3_expedite_ablation` (`executed_canary_failed_halted_preproduction`, PR #1619; left immutable)
- **Campaign Class:** `exploratory_diagnostic` (NOT a confirmatory promotion bundle)
- **Lifecycle Status:** `executed_matrix_complete_gate_failed` as of 2026-12-29
- **S3 Prefix:** `campaign/noro_c10b_a3_expedite_ablation/` (fresh prefix; zero overlap with C10)
- **Frozen execution pins:** source `9f2262a8ca0ac4222ab4d4406deae035e94e0383`; immutable image digest `sha256:0375e51e9f1a0a14f045ba83d7c1bd92b7a12bb16b214a1331fbdccdcac7ef24`; runtime tree SHA-256 `6f60857468941877f3b021ddd8adc37e61a5e749b04bb6f7e5a05eb3a60c608a`; overlay/base tree SHA-256 `bf0689b1861f4afdbb09427d1442a9fc47e6c3620fceb0adcfa599542af57b14`.
- **Matrix:** 408 cells total across 3 hulls (`explorer_seas_06`, `mega_cruise_5000` [A5 diagnostic-only pending `ADV-117`], `expedition_cruise_450`): 360 `nonfood_primary` cells plus 48 pre-voyage `0xF00D` receipt-positive `food_only_parity` cells.
- **Canary:** 36 cells validated `valid: true` before production (nondegenerate, zero AGE-ineligible reports, exact provenance, and food-parity lot minting).
- **AWS Execution Status:** operational canary SUCCEEDED; scientific canary SUCCEEDED `36/36`; production arrays SUCCEEDED all 408 matrix slots. All 444 array children across the scientific and production submissions succeeded with zero retries, zero failures, and zero failure-prefix objects.
- **Execution reuse note:** the production arrays intentionally reused 36 same-key scientific-canary completion markers (index 0 originally operational-canary-backed); 372 production cells were newly measured. Source counts are exactly `operational_canary_reused=1`, `scientific_canary_reused=35`, and `production_executed=372` in the provenance audit.
- **Reduction:** production mode, no `--smoke-sample`, no `--allow-partial`; `matrix_complete: true`; `matrix408_validation.json` is `valid: true` for `408/408`; full artifact provenance audit passes with zero errors.
- **Result:** all five arm specs fail frozen gates. A3 runtime remains below the `[0.35, 0.45]` construction band in every arm despite zero AGE-ineligible reports; `food_only_parity` is nondegenerate but fails posting-rate and route-share gates. No operating point or production-config promotion is licensed.
- **Measurement of Record:** `../../../docs/ledger/NORO-C10B-A3-EXPEDITE-EXECUTION-01.md`; concise readout `READOUT.md`; machine evidence under `receipts/`.
- **Next Decision:** decide whether to re-freeze a successor around a bounded reporting-channel attribution audit or reject the C10 construction-band contract before any further ablation; do not rerun C10b verbatim and do not promote constants.

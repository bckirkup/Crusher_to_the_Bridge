# C9 Bounded Norovirus Orthogonal Ablation Ledger

- **Campaign ID:** `noro_c9_orthogonal_ablation`
- **Campaign Class:** `exploratory_diagnostic` (NOT a confirmatory promotion bundle)
- **Lifecycle Status:** `executed_matrix_complete_gate_failed` as of 2026-12-28
- **Frozen execution source:** `7c59956665b87bf02ff6652c0c90d66381c7260c`
- **Immutable image digest:** `sha256:e06e2ead68d6d14e7d8d054e8a94f0532ff4768563c42800f3294a3b01ab8f9a`
- **Unified runtime tree SHA-256:** `813aba821f60166fd68aaa411c5a2643a792d30546f70b0cfd653619a963fed3`
- **Canary:** validated 20 cells (indices `0..19`, CRN seeds `9201, 9202` across all 5 arm specs x 2 hulls)
- **Full Matrix:** completed `160/160` cells (indices `0..159`; 40 cells each in `N0`, `N1`, `N2` [20 low + 20 high], `N3`)
- **Execution reuse note:** indices `0..19` retain same-image operational/scientific canary completion markers; matrix-array workers produced indices `20..159`. Provenance is uniform across all 160 receipts.
- **Reduction:** production mode, no `--smoke-sample`, no `--allow-partial`; `matrix_complete: true`
- **Result:** all five arms fail frozen A5/A3 posting gates; no operating point or production-config promotion. Mechanism diagnostics are recorded in `docs/ledger/STEP2-C9-DECOMP-EXECUTION-01.md` and `receipts/causal_attribution_summary.json`.

# C9 Bounded Norovirus Orthogonal Ablation Ledger

- **Campaign ID:** `noro_c9_orthogonal_ablation`
- **Campaign Class:** `exploratory_diagnostic` (NOT a confirmatory promotion bundle)
- **Status:** `planned` (authored in Step 2 Track 2A-2; no AWS jobs executed)
- **Canary:** 10 cells (indices `0..9`, seed `9201` across all 5 arm specs x 2 hulls)
- **Full Matrix:** 160 cells (indices `0..159`; 40 cells each in `N0`, `N1`, `N2` [20 low + 20 high], `N3`)
- **Pre-launch note:** Refresh `image_digest`, `image_ref`, `engine_git_sha`, and `engine_tree_sha256` to the post-4-way-merge build (including Track 2A-1 wet-unit exhaust and enteric-scoped hand-wash changes) before submitting the 10-cell canary via `scripts/campaign submit`.

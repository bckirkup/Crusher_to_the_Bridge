# C9 Bounded Norovirus Orthogonal Ablation Ledger

- **Campaign ID:** `noro_c9_orthogonal_ablation`
- **Campaign Class:** `exploratory_diagnostic` (NOT a confirmatory promotion bundle)
- **Lifecycle Status:** `declared_pre_execution` (execution-locked until post-merge `image_digest`, `engine_git_sha`, and `engine_tree_sha256` are pinned; no AWS jobs executed)
- **Canary:** 20 cells (indices `0..19`, CRN seeds `9201, 9202` across all 5 arm specs x 2 hulls; satisfies launch-gate 20-cell minimum receipt threshold)
- **Full Matrix:** 160 cells (indices `0..159`; 40 cells each in `N0`, `N1`, `N2` [20 low + 20 high], `N3`)
- **Pre-launch note:** Pin `image_digest`, `image_ref`, `engine_git_sha`, and `engine_tree_sha256` to the post-4-way-merge build (including Track 2A-1 wet-unit exhaust and enteric-scoped hand-wash changes) and remove `execution_lock` before submitting the 20-cell canary via `scripts/campaign submit`.

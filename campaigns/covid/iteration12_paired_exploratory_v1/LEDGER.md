# `covid_iteration12_paired_exploratory_v1` — campaign ledger

**Status: declared pre-execution only; zero production/campaign cells executed.** The canonical declaration is `docs/ledger/COVID-ITERATION12-PAIRED-EXPLORATORY-V1.md`. This directory contains a fail-closed design/specification, not a submission receipt, canary result, production measurement, or authorization.

## 2026-12-30 — initial declaration

Frozen design facts:

- four scalar-only blocks × 160 CRN-paired seeds each, `640` planned cells total;
- exact seed list `20610101..20610260` shared across blocks, with 80/80 Kagoshima parity balance per block;
- reference theta `2320.0` only; no lattice or theta selection;
- subclinical contrast: `clinical_only` minus `legacy` under identical end-day-30/no-disembarkation background;
- symmetric C1 contrast: Feb 19–21 disembarkation on minus off with `SOP-017-DEDDEPT end_day=34` in both arms;
- exact four-test Holm family, founder/zero-infection/tie/denominator rules, bootstrap/sign attribution rule, saturation contract, witness requirements, and failure taxonomy in `design.json` and `DESIGN.md`;
- cohort-forward GT and backward ADV-138 are separate explicitly named diagnostics; neither substitutes for the other;
- proposed incubation-scaled presymptomatic-onset contrast is absent because `COVID-PRESYMPTOMATIC-LEADTIME-AUDIT-01` rejects its claimed literature grounding.

Pre-PR validation evidence on the working tree:

- zero-epoch runner smoke emits clinical-only wiring, exact SOP end days, initial/end berthing namespaces, compact infection truth with episode counts, and cohort-forward GT schema;
- canonical entry argv rendering succeeds for all blocks and fails closed when canonical args diverge from design;
- Tier 1 static launch-gate validation fails only on intentionally null pins in the committed manifest, and passes all four blocks when future-shaped synthetically valid pins are supplied in-memory;
- Tier 1.5 anti-cheat/provenance validation passes all four blocks;
- the full Tier 1/1.5/2/3 Launch Gate chain passes all four blocks on synthetically pinned in-memory copies with `dry_run_epochs=0`;
- synthetic full-evidence readout passes and validator scientific/operational receipts are compatible with canonical multi-day canary receipt validation; strict raw-evidence regression tests cover exact generation-time recomputation, passive-tree schema/lineage resolution, typed specimen rows, specimen-log/observation census agreement, role-summary recomputation, seed-ring shape, and frozen identity metadata;
- no AWS Batch submission, dry-run submission receipt, image build/push, job-definition mutation, canary, production fan-out, or outcome measurement occurred.

Pin state: `image_digest`, `engine_git_sha`, and `engine_tree_sha256` are intentionally null. Exact `scripts/campaign submit` resolution must reject this state; the campaign also opts into strict source/tree pin enforcement so a later partially pinned manifest fails before consuming AWS. The design is ready only for the separate post-merge rebuild/re-pin/canary path, not direct submission after merge.

Next gate before any AWS execution: human merge; clean merged-SHA image rebuild; actual immutable digest/source/tree pins; separate pinned-campaign revision; local/static smoke; one-cell operational canaries for all four blocks; 20-seed scientific canary at `c1sym_disembark_on_end34_empirical_t2320`; stop after canary readout for explicit human production authorization. Machine execution locks permit only those index-0 single-child canaries and that one 20-child canary array.

# `covid_iteration12_paired_exploratory_v1` — campaign ledger

**Status: measured full production; canonical validation/readout valid; no Regime 2 authorization.** The canonical declaration is `docs/ledger/COVID-ITERATION12-PAIRED-EXPLORATORY-V1.md`; measured canary evidence is `docs/ledger/COVID-ITERATION12-PAIRED-CANARY-01.md` and `docs/covid/covid_iteration12_paired_exploratory_v1_canary_readout.md`; measured production evidence is `docs/ledger/COVID-ITERATION12-PAIRED-PRODUCTION-01.md` and `docs/covid/covid_iteration12_paired_exploratory_v1_production_readout.md`. `execution_lock.production_fanout_authorized` is `true` under `docs/ledger/COVID-ITERATION12-PRODUCTION-AUTHORIZATION-01.md`; the unlock revision itself submitted no AWS work, and the later bounded production leg executed exactly the frozen four 160-cell arrays.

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

## 2026-12-31 — measured pre-production canary

The pinned image/source/tree lineage was live-verified before submission at clean `origin/main` `e8eef20cb7ec04e70fa848d232f5361383a55eb6`; the runtime-relevant post-pin delta was only the intended `campaign.json` pin metadata. The exact pinned image was digest `sha256:ff50a709357e28c4c095bf97f1a61de493997b381b0160473eada21a498ffce9`, engine/source SHA `a5a9e3063140be8d8ae49d8671769ff1c839a888`, runtime tree SHA `ff958877a6e4749758e13c735b91285c24ebaeecdb7b3d499c603dbea084b6e0`.

All four authorized index-0 operational canaries succeeded in one attempt each and emitted canonical operational receipts with `valid=true`, `errors=[]`, full 840-epoch/35-day evidence, exact scalar/provenance/witness contracts, and saturation pass. The declared 20-child scientific canary in `c1sym_disembark_on_end34_empirical_t2320` then completed `20/20 SUCCEEDED` with failure classification `20 ok`, zero retries, zero Spot reclaims, zero OOM, zero timeouts, and zero other failures. The canonical scientific receipt is `valid=true`, `errors=[]`, exactly the frozen first-20 cohort, `canary_nondegenerate=true`, `20/20` full-duration and saturation-evidence cells, cohort-median pre-Day-16 attack-rate proxy `0.143761789275128 <= 0.25`, diagnostic maximum `0.3185125303152789`, and one diagnostic upper-tail seed (`20610103`).

Scientific child `:0` explicitly reused the already uploaded index-0 operational artifact through the same-key completion marker; CloudWatch, S3 object lineage, artifact Batch provenance, and exact SHA-256 equality verify that this was evidence reuse rather than newly executed compute. Children `:1`–`:19` newly executed. No unexplained skip occurred.

Canonical machine evidence is committed under `campaigns/covid/iteration12_paired_exploratory_v1/receipts/`; the human-readable measurement is `docs/covid/covid_iteration12_paired_exploratory_v1_canary_readout.md`; the measured ledger entry is `docs/ledger/COVID-ITERATION12-PAIRED-CANARY-01.md`. No production/non-canary array, full fan-out, exploratory addition, image build/push, norovirus submission, target fitting, sealed/holdout access, `crusher_labs/config.yaml` modification, or engine/campaign-code repair occurred. The single next decision is explicit human authorization or non-authorization of the separately bounded production fan-out process.

## 2026-12-31 — owner production fan-out authorization

Benjamin Kirkup (`bckirkup`) explicitly authorized production with the verbatim words "move covid to production". The authorization was verified against live merged `origin/main` `dd23a33e625002eddfa1828419b5ac604b59aee9`, where the exact pins and valid operational/scientific canary receipts described above exist. The canonical decision record is `docs/ledger/COVID-ITERATION12-PRODUCTION-AUTHORIZATION-01.md`.

The campaign-spec delta is limited to changing `execution_lock.production_fanout_authorized` from `false` to `true`. Validator/test governance expectations are updated only to recognize that recorded post-authorization state while preserving false-state fail-closed regression evidence. The pre-pin submission lock, image/source/tree pins, seeds, blocks, scientific/admissibility gates, prefixes, `design.json`, engine, physical constants, and `crusher_labs/config.yaml` remain unchanged. Because `execution_lock` is launcher submission governance rather than a simulation input, the validated canary image is neither rebuilt nor re-pinned here. This revision submits no AWS Batch job, registers no job-definition revision, writes no S3 object, runs no simulation epoch, and accesses no sealed or held-out anchor. Production execution remains a separate canonical-launcher action using the unchanged pins and valid canary receipt.

## 2026-12-31 — measured full production

The bounded production leg verified clean live `origin/main` `43f262228ab25e9acfb138c4489f42ce3b08962e`, the owner authorization/unlock, exact pins/prefix/design, digest-only rendering, the valid scientific canary receipt, and the canary-derived cost/ETA basis before submission. It then submitted exactly the four frozen non-canary production arrays through `scripts/campaign submit`, with no `--canary`, no `--size`, no additional exploratory arrays, and no engine/campaign-code modification.

All four 160-child parent arrays completed `SUCCEEDED 160/160`: `subclin_legacy_empirical_t2320` job `4b194a07-7d16-4ec4-94e6-28db9f3b4a59` (jobdef rev 6), `subclin_clinical_only_empirical_t2320` job `ed28ba4b-9b6c-4b27-9974-9bec1b591454` (rev 7), `c1sym_disembark_off_end34_empirical_t2320` job `1c56cc8c-efb2-4deb-b9e0-c75ec8f735f6` (rev 8), and `c1sym_disembark_on_end34_empirical_t2320` job `e95fe9b7-cf28-4738-8bb0-70c50cac04a4` (rev 9). Repository failure classification is `640 ok` with zero final failures, retries, Spot reclaims, OOM, timeouts, or other failures. First parent submission was `2026-12-31T12:13:54.880000Z`; last child stop was `2026-12-31T12:59:50.814000Z` (`45.932233` minutes). Exactly `640/640` primary cell artifacts are present under `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_iteration12_paired_exploratory_v1/` (`160/160` per block, zero non-cell objects). Exactly `23/23` expected canary artifacts are verified completion-marker reuse through CloudWatch `SKIP` lines, same-key S3 lineage, artifact provenance, and exact pins; the other `617` cells newly executed with `WROTE`/`UPLOADED` evidence and no unexplained skips.

Canonical full-production validation is `valid=true`, `errors=[]`, `640/640` cells validated. Canonical readout is `valid=true`, `status=complete_structural_evidence`, `errors=[]`, theta selection `false`, holdout firewall clean. Both subclinical-predicate primary tests are `large_consistent_attributed` (passenger median delta `-0.058316`, Holm `p=2.901853e-22`; crew median delta `-0.338044`, Holm `p=1.033976e-25`). Both symmetric-SOP/disembarkation primary tests are `inconclusive_not_proof_of_null` (Holm `p=1.0`); they are not evidence of no effect. Each block has `160/160` cells, `86` founders, and the same `8` zero-acquisition seeds. Production-wide pre-Day-16 saturation remains below the frozen cohort-median ceiling in every block (`0.17178658043654002 <= 0.25`), while the diagnostic upper tail is `28/160` seeds above `0.25`; that tail is diagnostic only and remains an open hypothesis question, not a gate failure.

Measured newly executed compute is `76.901938` cell-hours versus the pre-submission remaining estimate `71.541` (`+7.4935%`). Metered AWS cost is unavailable; price-model inference gives `$2.928079` Spot-average and `$6.924658` on-demand-equivalent, inside the pre-submission remaining-cell ranges, but these are not invoice measurements and exclude whole-instance idle/ramp and non-compute charges.

Canonical machine evidence is committed under `campaigns/covid/iteration12_paired_exploratory_v1/receipts/`; the human-readable production measurement is `docs/covid/covid_iteration12_paired_exploratory_v1_production_readout.md`; the measured ledger entry is `docs/ledger/COVID-ITERATION12-PAIRED-PRODUCTION-01.md`. No theta selection, target fitting, sealed/holdout access, norovirus submission/file edit, `crusher_labs/config.yaml` modification, engine/campaign-code repair, GUI test, merge, or Regime 2 authorization occurred. The single next decision is human adjudication of the Iteration 1.2 evidence and design of any separately bounded Regime 2 leg.

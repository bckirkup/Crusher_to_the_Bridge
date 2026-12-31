# COVID-ITERATION12-PAIRED-CANARY-01
**Date:** 2026-12-31
**Commit:** e8eef20cb7ec04e70fa848d232f5361383a55eb6
**Pathogens:** sars_cov2_resp
**Status:** measured
**Measured at:** a5a9e3063140be8d8ae49d8671769ff1c839a888

Measured execution of the bounded pre-production canary sequence for `covid_iteration12_paired_exploratory_v1`. This is not a production fan-out, theta selection, parameter fit, confirmatory claim, certification, or held-out-anchor score. No `crusher_labs/`, `engines/`, or `data/` files were edited.

## Verdict

**The four operational canaries and 20-cell scientific canary pass their canonical receipts; production fan-out remains unauthorized.** The exact pinned Iteration 1.2 image executed under AWS Batch, all canary artifacts are full-duration and structurally valid, scalar controls and witnesses resolved, and zero infrastructure failures were classified. The scientific cohort-median pre-Day-16 attack-rate proxy is `0.143761789275128 <= 0.25`; maximum and upper-tail fields are diagnostics only. No pre-production blocker was measured in this bounded sequence.

## Frozen execution provenance

- Frozen source revision at preflight: clean `origin/main` `e8eef20cb7ec04e70fa848d232f5361383a55eb6`.
- Runtime-relevant post-pin main delta: only the intended `campaign.json` pin metadata; no engine/runtime lineage invalidation.
- Immutable image: `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:ff50a709357e28c4c095bf97f1a61de493997b381b0160473eada21a498ffce9`.
- Engine/source SHA inside image: `a5a9e3063140be8d8ae49d8671769ff1c839a888`.
- Runtime tree SHA-256: `ff958877a6e4749758e13c735b91285c24ebaeecdb7b3d499c603dbea084b6e0`.
- Frozen design SHA-256 measured by the validator: `7c43de5154c840dfb4b2585a4fc50d9c9f3b8cef98e968480bdb8cb080274d9d`.
- AWS account `994254241749`, region `us-east-1`, queue `picard-campaign-queue`, bucket `crusherbucket-994254241749-us-east-1-an`, prefix `campaign/covid_iteration12_paired_exploratory_v1/`.
- Canonical block/cohort: `c1sym_disembark_on_end34_empirical_t2320`, first 20 seeds `20610101`–`20610120`.
- Canonical block args hash: `84e3544fa9ac0eb34e74a327cb6001e51ee3c276caef4b3ed8e01da8388a808a`.

## Canary execution

The campaign design rendered exactly four blocks, 640 production cells, and 840 one-hour epochs. The artifact prefix was empty before the operational canaries; digest-only jobdef rendering used the immutable digest rather than a bare tag.

AWS submissions through `scripts/campaign submit`:

| Stage | Block | Jobdef revision | AWS Batch job ID | Final status |
|---|---|---:|---|---|
| operational | `subclin_legacy_empirical_t2320` | 1 | `313cfb72-e32f-42fe-889d-b8cd0ec17d70` | SUCCEEDED |
| operational | `subclin_clinical_only_empirical_t2320` | 2 | `f3125e9d-8155-4c2a-9342-a9ba47e7db39` | SUCCEEDED |
| operational | `c1sym_disembark_off_end34_empirical_t2320` | 3 | `347ecacf-6a5b-4bb2-afaa-a934d72b6621` | SUCCEEDED |
| operational | `c1sym_disembark_on_end34_empirical_t2320` | 4 | `192157bd-a363-4295-9125-101cd6b3dede` | SUCCEEDED |
| scientific | `c1sym_disembark_on_end34_empirical_t2320` | 5 | parent `4c26699e-04c2-462d-b660-1305a00a1216`; children `:0`–`:19` | 20/20 SUCCEEDED |

The operational jobs succeeded in one attempt each (`404.796`–`421.192` s). Classification was `4 ok`, with zero retries, Spot reclaims, OOM, timeouts, or other failures. The scientific array classification was `20 ok`, likewise with zero failures or retries. Scientific child index 0 completed in `0.934` s by same-key completion-marker reuse of the operational artifact under the same namespace and pinned provenance; children `:1` through `:19` newly executed with mean duration `417.419` s. The parent-array submit-to-last-child-stop wall clock was `532.125` s. The artifacts total 189,187,089 bytes across exactly 23 canary objects, of which the 20-object scientific cohort totals 161,247,741 bytes.

Machine evidence:

- `campaigns/covid/iteration12_paired_exploratory_v1/receipts/subclin_legacy_empirical_t2320.validation.json`
- `campaigns/covid/iteration12_paired_exploratory_v1/receipts/subclin_clinical_only_empirical_t2320.validation.json`
- `campaigns/covid/iteration12_paired_exploratory_v1/receipts/c1sym_disembark_off_end34_empirical_t2320.validation.json`
- `campaigns/covid/iteration12_paired_exploratory_v1/receipts/c1sym_disembark_on_end34_empirical_t2320.validation.json`
- `campaigns/covid/iteration12_paired_exploratory_v1/receipts/scientific_canary_validation.json`
- `campaigns/covid/iteration12_paired_exploratory_v1/receipts/canary_execution_manifest.json`
- `campaigns/covid/iteration12_paired_exploratory_v1/receipts/scientific_cohort_summary.json`
- `campaigns/covid/iteration12_paired_exploratory_v1/receipts/completion_marker_reuse.json`
- `campaigns/covid/iteration12_paired_exploratory_v1/receipts/operational_failure_classification.json`
- `campaigns/covid/iteration12_paired_exploratory_v1/receipts/scientific_canary_failure_classification.json`
- `docs/covid/covid_iteration12_paired_exploratory_v1_canary_readout.md`

## Measured validation outcome

Each operational receipt reports `valid: true`, `errors: []`, one cell, full 840 one-hour epochs, exact contract/provenance matches, and saturation pass. `scientific_canary_validation.json` reports:

- `valid: true`, `errors: []`;
- `cells_present: 20`, exact frozen first-20 cohort, no missing, invalid, duplicate, or extra valid cells;
- `canary_cells_validated: 20`, `canary_nondegenerate: true`;
- `20/20` full-duration cells and `20/20` saturation-evidence cells;
- cohort median pre-Day-16 attack-rate proxy `0.143761789275128 <= 0.25`;
- diagnostic maximum `0.3185125303152789`, diagnostic upper-tail count `1`, and diagnostic upper-tail seed `[20610103]`;
- exact image/source/tree/queue/prefix/design pins.

Across the cohort the pre-Day-16 proxy had min/median/mean/max `0.000000 / 0.143762 / 0.135556 / 0.318513`. Seed `20610117` was a valid zero-infection/zero-acquisition outcome; 19/20 cells were nonzero-infection. Witness realization was uniform on `20/20` cells for exact provenance/design/block-args identity, `diamond_princess` platform evidence, empirical occupancy mode/profile, initial/end berthing namespaces, active age-gated rhythm, active CAREGIVER-01, exact emission and syndromic/PCR scalar controls, Kagoshima verification, CRN seed identity, and the canonical block's disembarkation-on/end-day-34 schedule. Kagoshima realization was exactly 10 ashore / 10 aboard. Compact infection truth covered 15,123 infection records, with 15,122 incubation values and one explicitly represented missing value; passive-tree row count exactly equaled `infections_total` on `20/20` cells.

## Timing and cost inference

Measured timing is separated from estimate in the readout. The measured mean duration of the 19 newly executed scientific cells is `417.419` s. Inference from that mean gives `74.208` cell-hours for 640 production cells and an ideal `34.8`-minute compute floor at the estimated maximum effective concurrency of 128 memory-binpacked cells. A practical planning ETA is roughly `35–70` minutes after allowing for cold-start/orchestration, whole-instance underutilization, and possible Spot retries. If the 23 measured canary artifacts are completion-marker reused in a later authorized production fan-out, the remaining estimate is `71.541` cell-hours and a `33.5`-minute ideal floor for 617 unmeasured cells. Ideal compute cost is estimated at `$2.58–$4.36` Spot-average or `$6.31–$7.62` on-demand-equivalent for the full sweep, before retry/underutilization overhead; corresponding remaining-cell estimates are `$2.49–$4.20` and `$6.08–$7.34`. These are estimates, not AWS-metered costs or guarantees.

## Governance invariants

No production array or full sweep was submitted. `execution_lock.production_fanout_authorized` remains `false`. `crusher_labs/config.yaml` was not modified. No sealed or held-out anchor — including `covid.H5`, `covid.T3`, or either *Greg Mortimer* blind-validation campaign — was accessed, scored, fitted, or otherwise touched. No norovirus submission or file edit, no image build/push, and no engine/campaign-code repair is bundled with this measurement.

## Interpretation and next decision

The measured result is a **passing pre-production canary receipt**, not a 640-cell scientific verdict. It establishes that the pinned Iteration 1.2 image, AWS Batch execution chain, scalar transport, artifact schema, witness chain, nondegeneracy validation, failure classification, canonical receipt emission, and explicit completion-marker reuse evidence are operational for the measured canary cells. It does not itself authorize production.

The upper-tail seed (`20610103`) and zero-infection seed (`20610117`) remain diagnostics under the frozen contract, not execution failures. Whether their frequency at production scale reflects stochastic tail behavior, regime structure, founder/seed structure, or an engine defect is a hypothesis not resolved by this canary.

The single open decision is whether a human authorizes the separately bounded production fan-out decision process for the 640-cell design, with `execution_lock.production_fanout_authorized` still false until that authorization. No production submission is licensed by this ledger entry.

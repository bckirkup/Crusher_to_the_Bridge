# COVID-ITERATION12-PAIRED-EXPLORATORY-V1
**Date:** 2026-12-30
**Commit:** c16434d4
**Pathogens:** sars_cov2_resp
**Status:** declared

Declared pre-execution design for the paired Iteration 1.2 Diamond Princess exploratory diagnostic campaign. This entry carries no outcome numbers and nothing in it may be quoted as a result. No AWS Batch simulation, array submission, image build/push, job-definition mutation, canary, theta selection, `covid.H5`/`covid.T3` access, or *Greg Mortimer* execution occurred or is authorized by the declaration.

Canonical frozen files: `campaigns/covid/iteration12_paired_exploratory_v1/design.json` (design SHA-256 at authoring `7c43de5154c840dfb4b2585a4fc50d9c9f3b8cef98e968480bdb8cb080274d9d`), `campaign.json`, `entry.py`, `runner.py`, `readout.py`, and `validate.py`.

## Frozen scope

Campaign class: exploratory diagnostic. Reference theta is the single fixed point `2320.0`; there is no theta lattice, theta selection, response-surface fit, or operating-point lock. Platform/scenario are Diamond Princess / `diamond_princess_2020`, pathogen `sars_cov2_resp`, canonical operating context `arm_2_3_agnostic` realized through executable DP-UNION-04 arm `union_niid`, `840` one-hour epochs, and empirical variable occupancy profile `dp_mean_matched_rank_stratified_v1`.

Four blocks, each with the same 160 paired seeds `20610101..20610260` inclusive (`640` planned cells total), common-random-number paired within each contrast, and exactly 80 ashore / 80 aboard Kagoshima parity realizations per block:

1. `subclin_legacy_empirical_t2320` — `subclinical_predicate_mode="legacy"`, no Feb 19–21 disembarkation milestones, `SOP-017-DEDDEPT end_day=30`.
2. `subclin_clinical_only_empirical_t2320` — `subclinical_predicate_mode="clinical_only"`, no Feb 19–21 disembarkation milestones, `SOP-017-DEDDEPT end_day=30`.
3. `c1sym_disembark_off_end34_empirical_t2320` — no Feb 19–21 disembarkation milestones, `SOP-017-DEDDEPT end_day=34`.
4. `c1sym_disembark_on_end34_empirical_t2320` — Feb 19–21 disembarkation milestones armed, `SOP-017-DEDDEPT end_day=34`.

Contrast 1 is coherent subclinical-predicate case definition (`clinical_only` minus `legacy`) under the same schedule. Contrast 2 is the forward-looking symmetric-end-day C1 disembarkation contrast (`on` minus `off`) in which both arms hold `SOP-017-DEDDEPT end_day=34`, removing the Iteration 1.1 Day-31 asymmetric quarantine-expiry confound without rewriting Iteration 1.1 evidence.

## Frozen estimands, denominators, and decision rules

Exactly four primary Holm-family tests are declared before execution: passenger Day-31 `T4` sign and crew Day-31 `T4` sign for the subclinical contrast, plus `before_share` sign and `during_passenger` sign for the symmetric C1 contrast. `lag_1d` is diagnostic only; Day-34 `crew_wave` is excluded from Day-31 `T4`. Secondary Step-1 swab allocation, capture, realized generation time, cohort-forward generation time, saturation, zero-inflation, and witness fields are descriptive/diagnostic unless explicitly included in the frozen primary family.

Founder inclusion is predeclared as seed-ring aboard-window acquisitions `>= 10`. Zero-infection cells are not founders; they are counted as zero-inflation diagnostics, never treated as execution failures and never imputed. Founder scarcity below the analysis floor makes the affected primary test `insufficient_founder_evidence` but does not make otherwise complete valid artifacts evidence corruption. Exact-zero paired deltas are excluded per endpoint and counted. Attribution requires at least 20 founder cells per block and at least 20 nonzero paired deltas, then Holm-adjusted sign-test evidence plus a paired bootstrap median interval excluding zero in the same direction; otherwise the result is `inconclusive_not_proof_of_null`. Power is conditional on realized nonzero paired founder deltas; full attribution power is not claimed.

Cohort-forward GT is a separate diagnostic from backward ADV-138. Source cohorts are `imported_seed`, `d0_5`, and `d6_10`, followed through Day 25 with administrative censoring counted. Short-incubation share uses source incubation `<3.5` d among known single-episode source-incubation edges only, censors multi-episode source records, and reports unavailable/partial coverage rather than imputing.

## Admissibility, witness, and failure taxonomy

Every artifact must carry exact execution provenance, canonical scalar block args, design SHA, platform realization, schedule realization, initial/end berthing witness namespaces, crew-berthing end state, valid seed-ring structure, exact frozen cell/block identity metadata, infection truth, backward ADV-138, cohort-forward GT, telemetry, exact passive-transmission-tree rows, and typed observation provenance. Empty specimen rows are allowed as valid zero-ascertainment outcomes only when the raw specimen log, compact observation census, and role summaries consistently encode that zero outcome; malformed provenance structure is evidence corruption. Runtime block args are scalar-only. Block/design mismatch, duplicate/missing cells, noncanonical args, post-pin metadata mismatch, holdout/firewall contamination, malformed witness fields, unresolved generation-time lineage, generation-time summaries inconsistent with raw lineage/infection truth, passive-tree/schema drift, specimen census inconsistency, role-summary inconsistency, seed-ring corruption, identity-metadata drift, or missing provenance fail closed.

The saturation gate is cohort median pre-Day-16 attack rate `<= 0.25`; maximum and upper-tail counts are diagnostics only. Operational canary is one cell, scientific canary is the first 20 seeds in `c1sym_disembark_on_end34_empirical_t2320`, and production unlock additionally requires nondegenerate canonical canary evidence under the exact post-build pins. Machine execution locks permit only index-0 one-cell operational canaries in the four blocks and the single 20-child canonical scientific array.

## Pre-execution pin state and next gate

`campaign.json` deliberately has `image_digest=null`, `engine_git_sha=null`, and `engine_tree_sha256=null` with `require_image_digest=true`, `require_engine_git_sha=true`, and `require_engine_tree_sha256=true`; direct submission must fail closed, as must any later partially pinned manifest. Static Tier 1 validation of the committed manifest fails closed only on null pins; Tier 1.5 anti-cheat/provenance validation passes for all four blocks; and the full Tier 1/1.5/2/3 Launch Gate chain passes all four blocks on synthetically pinned in-memory copies with `dry_run_epochs=0`. This proves zero-epoch wiring and canonical receipt compatibility without stepping any Iteration 1.2 simulation epoch while preserving pre-execution pin discipline. It is **not** a submission receipt.

The exact next post-merge gate before any AWS execution is:

1. Human merge of the code/spec PR.
2. Rebuild the campaign container from the clean merged SHA; record the actual immutable image digest, engine git SHA, and runtime tree hash only after build/introspection. No guessed pins.
3. Create the separate pinned-campaign revision under existing campaign discipline and run static/local smoke proving each distinct mode reaches the engine without violating pin semantics.
4. Submit only the one-cell operational canary for each block, inspect all four, then submit the 20-seed scientific canary at `c1sym_disembark_on_end34_empirical_t2320`.
5. Stop after canary readout. Production fan-out requires a valid nondegenerate canonical receipt with full-duration saturation evidence plus explicit human authorization.

Non-goals remain explicit: no execution from this PR, no confirmatory claim, no theta selection, no holdout reads/scoring, no `crusher_labs/config.yaml` modification, no rewriting Iteration 1.1, and no incubation-scaled presymptomatic arm because the proposed literature grounding was rejected in `COVID-PRESYMPTOMATIC-LEADTIME-AUDIT-01`.

# `covid_iteration12_paired_exploratory_v1` — Iteration 1.2 Paired COVID Exploratory Campaign

> **Lifecycle status:** `production_authorized_unsubmitted`. PR #1655 pinned the immutable image/source/tree provenance in `campaign.json`; the bounded four-block operational canaries and 20-cell scientific canary have executed and passed canonical validation. Production fan-out is owner-authorized only through `docs/ledger/COVID-ITERATION12-PRODUCTION-AUTHORIZATION-01.md`; no production array has executed, and this design never self-authorized production. Measured canary evidence is in `docs/covid/covid_iteration12_paired_exploratory_v1_canary_readout.md` and `docs/ledger/COVID-ITERATION12-PAIRED-CANARY-01.md`.

## 1. Purpose and governance boundary

This is a bounded exploratory diagnostic follow-up to the merged 1,200-cell Iteration 1.1 Regime 1 production readout. It is not confirmatory and does not select theta, lock an operating point, relax frozen gates, rewrite Iteration 1.1 artifacts or receipts, promote `crusher_labs/config.yaml`, or touch sealed/held-out validation evidence.

Two forward-looking questions are pre-registered:

1. **Coherent subclinical-predicate contrast.** Does `subclinical_predicate_mode="clinical_only"` (Arm 1a / ADV-120 semantics) move Step-1 allocation, capture, and passenger/crew Day-31 `T4` relative to `"legacy"` when every other structural input is paired?
2. **Symmetric-end-day C1 disembarkation contrast.** What is the Feb 19–21 passenger-disembarkation contrast when `SOP-017-DEDDEPT end_day=34` is held fixed in both arms, removing the Iteration 1.1 asymmetry in which the off arm expired on Day 31 while the on arm remained quarantined through Day 34?

The proposed incubation-scaled presymptomatic-onset contrast is explicitly absent. `COVID-PRESYMPTOMATIC-LEADTIME-AUDIT-01` rejects it as literature-grounded because Killingley/Hakki do not define that exact quantity or scaling constant. No incubation/presymptomatic constant or law changes here.

## 2. Frozen cell census and CRN pairing

All four blocks use reference theta `2320.0`, platform/scenario Diamond Princess / `diamond_princess_2020`, pathogen `sars_cov2_resp`, canonical operating context `arm_2_3_agnostic`, `840` hourly epochs, deterministic seed-parity-balanced Kagoshima pre-stratification, and empirical occupancy profile `dp_mean_matched_rank_stratified_v1`. As in Iteration 1.1, `arm_2_3_agnostic` labels the inherited control/operating context; the executable DP-UNION-04 arm is `union_niid` because that arm carries the Diamond Princess platform, dedicated protocol, voyage, rhythm, seed-patch, and observation overrides.

Every block has exactly the same 160 seeds, `20610101..20610260` inclusive. Common random numbers pair cells seed-by-seed within each contrast. Zero-based even seed indices are ashore and odd indices aboard, yielding exactly 80/80 Kagoshima parity balance in every block while preserving cross-arm pairing.

| Block | Contrast | Subclinical mode | Feb 19–21 milestones | SOP-017 end day | Seeds | Cells |
|---|---|---|---|---:|---|---:|
| `subclin_legacy_empirical_t2320` | subclinical predicate | `legacy` | off | 30 | 160 | 160 |
| `subclin_clinical_only_empirical_t2320` | subclinical predicate | `clinical_only` | off | 30 | 160 | 160 |
| `c1sym_disembark_off_end34_empirical_t2320` | symmetric C1 | `legacy` | off | 34 | 160 | 160 |
| `c1sym_disembark_on_end34_empirical_t2320` | symmetric C1 | `legacy` | on | 34 | 160 | 160 |

Total frozen census: **4 blocks, 640 cells**.

Retired/orthogonal Pass-1 levers remain inactive everywhere: `dp_pass1_never_swabbed_only=false`, `dp_pass1_retest_deferral_only=false`, and `dp_pass1_crew_tier_exclusion_only=false`. The Ct-coupled PCR/emission-control tuple is inherited as common-mode background, not randomized.

## 3. Canonical transport and schedule semantics

All runtime block args are scalar-only and transported canonically. `entry.py` compares decoded canonical args exactly with `design.json`; extra, missing, wrong-typed, non-finite, or divergent values fail before simulation. The explicit schedule override uses `apply_scheduled_protocol_end_day`, which requires exactly one matching `SOP-017-DEDDEPT` protocol entry and fails closed on missing, duplicate, malformed, or backwards windows. It performs no hidden voyage-milestone merge and no inference from campaign flags.

The symmetric C1 design intentionally holds `end_day=34` in both its arms. This is forward-looking execution geometry registered as `sop017_deddept_end_day` in `docs/parameter_provenance_register.md`; it is not an epidemiological constant and does not rewrite frozen Iteration 1.1 evidence.

## 4. Frozen primary family

Exactly four primary sign tests form the Holm family:

| Test | Direction | Endpoint |
|---|---|---|
| `subclin_passenger_day31_t4_sign` | `clinical_only` minus `legacy` | passenger Day-31 `T4` |
| `subclin_crew_day31_t4_sign` | `clinical_only` minus `legacy` | crew Day-31 `T4` |
| `c1sym_before_share_sign` | disembarkation on minus off under symmetric end day 34 | lag-0d `before_share` |
| `c1sym_during_passenger_sign` | disembarkation on minus off under symmetric end day 34 | `during_passenger` |

Day-34 `crew_wave` is excluded from Day-31 `T4`. `lag_1d` is diagnostic only and is not substituted for the frozen primary `before_share` endpoint.

Exact sign-test component power at planned N=160 is `0.99555` under alpha `0.05`, family size four, null sign probability `0.5`, and powered sign consistency `0.7`, using the conservative first-step/Bonferroni threshold. This is conditional on the planned number of nonzero paired founder deltas. Founder status is stochastic, so realized denominators are reported and full sign-plus-bootstrap attribution power is explicitly unclaimed.

## 5. Inclusion, exclusion, and attribution rules

- Founder rule: seed-ring aboard-window acquisitions `>= 10`.
- Endpoint-undefined rows are excluded pairwise for that endpoint only, counted, and never imputed.
- Exact-zero paired deltas are sign-test ties, excluded from the sign statistic with `n_zero` reported.
- A primary test is fail-closed/non-estimable if any required block has fewer than 20 founder cells or fewer than 20 nonzero paired deltas. Founder scarcity is the scientific estimability outcome `insufficient_founder_evidence`; it does not make otherwise complete, structurally valid artifacts evidence corruption.
- An effect is `large_consistent_attributed` only when the Holm-adjusted two-sided exact sign-test p value is below `0.05` and the paired bootstrap median 95% CI excludes zero in the same direction.
- Disagreement or failure to reach both criteria is `inconclusive_not_proof_of_null`, never evidence of no effect.
- Zero-infection cells are not founders, not failures, and not zero-effect pairs; they are reported as zero-inflation diagnostics.
- Missing, malformed, duplicate, wrong-seed, provenance-mismatched, firewall-contaminated, or witness-incomplete cells fail validation closed.

Secondary evidence is descriptive only: capture, Step-1 swab allocation by role/first-pass/retest/positivity, founder shares, backward ADV-138 GT, cohort-forward GT, short-incubation coverage, saturation upper tails, zero-inflation intersection/union, and role-resolved diagnostics outside the primary family.

## 6. Generation-time diagnostics

Backward ADV-138 remains unchanged as the D0–15 backward realized-GT estimand. The new `crusher/cohort-forward-generation-time/v1` diagnostic is separate and explicitly named:

- source cohorts: `imported_seed`, `d0_5`, `d6_10`; explicit imported-seed infection time is reconstructed from `infection_age_days` as a negative simulation epoch rather than coerced to Day 0, with a conservative epoch-0 fallback when no nonnegative age exists;
- follow-through day: 25;
- generation labels: edge/target generation (`gen_1`, `gen_2_plus`) to match backward partitioning;
- attribution: first non-superinfection secondary acquisition edges; unresolved edges counted, not imputed;
- censoring: target acquisitions with calendar-day floor `>25` administratively excluded and counted;
- zero-edge behavior: zero-edge selected sources counted, while empty mean buckets remain null rather than zero;
- short-incubation contributor share: source `incubation_days < 3.5` d among edges with known single-episode source incubation only, with explicit `no_edges`/`unavailable`/`partial`/`complete` coverage. Multi-episode source records are censored because the surviving record's final incubation value may belong to a later episode and must not be silently attributed to the first-infection edge estimand.

New artifacts carry compact `infection_truth` (`crusher/covid-infection-truth/v1`) with per-record episode counts so incubation coverage is measured rather than reconstructed. Archived theta-bracket artifacts lack this truth; their short-incubation share remains unavailable.

## 7. Witness and validator contract

Every new artifact must carry:

- `regime1_witness.berthing_initial_day0` captured before stepping;
- `regime1_witness.berthing_end_of_run` plus compatibility `berthing` explicitly end-of-run;
- `berthing_capture` schema `crusher/cabin-berthing-capture/v1`;
- `quarantine_crew_berthing_end_state` schema `crusher/crew-berthing-end-state/v1`;
- compact infection truth;
- both backward ADV-138 and cohort-forward GT payloads;
- exact realized arm controls, platform/exposure-cap realization, Kagoshima stratum, schedule milestones, SOP end day, disembarkation realization, and telemetry;
- exact execution provenance: immutable image digest, engine git SHA, runtime tree SHA, Batch job/queue evidence, completion timestamp, canonical scalar args hash, simulation telemetry, and campaign/design SHA.

`validate.py` is the campaign-owned canonical validator/receipt emitter. Modes are `operational`, `scientific_canary`, and `full_production`. Multi-cell scientific receipts require at least 20 validated canonical canary cells, nondegenerate scientific payloads, full-duration evidence, and cohort-median pre-Day-16 attack-rate saturation pass. Maximum/upper-tail saturation values are diagnostic only.

The machine-readable `evidence_contract` in `design.json` pre-registers the Iteration 1.1 defect repairs explicitly: canonical block args are transportable scalars only; canonical receipt fields must validate through the existing multi-day canary receipt gate; exact lowercase `passenger`/`crew`/`total` role keys are required and malformed/unknown specimen roles are corruption rather than rekeyed data; scientific canaries must have nondegenerate payload hashes and nonzero scientific activity; Diamond Princess platform/protocol/voyage/rhythm/seed-patch/observation realization is checked on every artifact; backward ADV-138 and cohort-forward GT summaries must exactly recompute from raw transmission lineage/infection truth with no unresolved source lineage; passive-tree rows must match the exact production schema with unique first-infection targets; typed observation rows, raw specimen-log rows, the compact observation census, and role-stratified summaries must agree exactly; seed-ring and frozen cell/block identity metadata must be structurally valid; and raw-artifact validation is authoritative with fail-closed reduction, no partial imputation, and no silent dropping of malformed, duplicate, wrong-seed, census-inconsistent, lineage-inconsistent, or witness-incomplete evidence. Validation markers are recomputed before memory projection and can never be supplied by an artifact to bypass raw-evidence checks. The matching `admissibility_failure_taxonomy` separates valid zero-infection/nonfounder scientific outcomes and undefined endpoints from batch/worker failure, duplicate or unfrozen evidence, degenerate canaries, saturation burnout, and operational receipt failure.

Artifacts are per-cell canonical pretty-printed JSON objects, not zip archives. The measured theta-bracket archive averaged `7.24` MB/cell and one inspected Iteration 1.1 reference cell was `9.72` MB, so the 640-cell campaign is order `5-7` GB raw. That storage cost is explicitly accepted rather than hidden: the cell count remains below the scale tier where the repository storage policy requires summary-plus-slim zip artifacts, raw passive transmission lineage is retained because cohort-forward GT depends on exact first-acquisition edges, and this campaign adds no per-agent census expansion.

## 8. Canary and execution gates

The canonical scientific canary is the first 20 seeds of `c1sym_disembark_on_end34_empirical_t2320`. That block exercises the newest forward-looking schedule/disembarkation coupling and the strictest witness surface. Before any multi-child array for a block, a one-cell operational canary for that block is required. Before production authorization, `execution_lock` machine-authorized only index-0 single-child operational canaries for the four blocks and only the 20-child scientific array in the canonical block. `production_fanout_authorized` was false throughout canary execution and is true only because `docs/ledger/COVID-ITERATION12-PRODUCTION-AUTHORIZATION-01.md` records the separate owner decision.

The declaration-time pre-pin state was deliberate: null image/source/tree pins failed closed, Tier 1 static validation of the committed manifest failed closed only on those null pins, Tier 1.5 anti-cheat/provenance validation passed all four blocks, and the full Tier 1/1.5/2/3 Launch Gate chain passed all four blocks only on synthetically pinned in-memory copies with `dry_run_epochs=0`. PR #1655 then recorded the actual post-merge immutable digest/source/tree pins.

The execution gate has proceeded only through the pre-production canary stage: one-cell operational canaries for all four blocks followed by the 20-seed scientific canary. Both stages passed canonical validation. Explicit human production authorization is now separately recorded in `docs/ledger/COVID-ITERATION12-PRODUCTION-AUTHORIZATION-01.md`; no production array has executed, and neither this design nor the canary receipts self-authorized production.

## 9. Non-goals and limitations

Non-goals: no production AWS execution or production authorization from this design, no theta selection/lock, no confirmatory claim, no sealed/held-out validation access or scoring, no `crusher_labs/config.yaml` modification, no target fitting, no gate relaxation, no rewriting Iteration 1.1, no Pass-1 lever randomization, and no incubation-scaled presymptomatic arm.

Limitations: single reference theta means no slope/response-surface estimate; sign-test power is conditional on realized nonzero founder-pair denominators; continuous magnitudes are descriptive bootstrap evidence; subtle effects can be underpowered; empirical occupancy remains the frozen Grade C inverse-rounded structural approximation rather than a full measured marginal; Kagoshima realization remains stochastic conditional on seed-parity pre-stratification; and zero-inflation/founder scarcity can still make primary tests non-estimable even when execution is operationally clean.

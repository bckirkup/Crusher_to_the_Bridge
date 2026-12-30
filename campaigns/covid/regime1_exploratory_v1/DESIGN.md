# `covid_regime1_exploratory_v1` — Regime 1 Wave 1B COVID Exploratory Campaign

> **Lifecycle status:** `declared_pre_execution`. `image_digest`, `engine_git_sha`, and `engine_tree_sha256` are intentionally null in `campaign.json`; no Docker image, AWS Batch job, or production array is authorized by this design. Pins must be written only from the clean post-merge container/source state immediately before submission.

## 1. Purpose and governance boundary

This campaign is a Regime 1 structural-discovery measurement on the post-PR-#1629/#1631 Diamond Princess SARS-CoV-2 engine. It is exploratory, not confirmatory: it performs no theta selection, no DP-UNION-04 lock, no `crusher_labs/config.yaml` promotion, no Greg Mortimer unblinding, and no scoring against sealed or held-out anchors. Its authorization boundary is the Strategy-v3 Two-Regime Governance rule for PI-authorized exploratory AWS discovery; it is not a Regime 2 calibration/validation grid or confirmatory campaign. That boundary does not relax the permanent zero-target-fitting or holdout firewalls.

Frozen boundaries:

- base operating arm `arm_2_3_agnostic` with the frozen control tuple `subclinical_predicate_mode = "legacy"`, Ct-coupled PCR controls, `puhach_viable_exponent = 0.2403`, `within_host_correlation = 0.5`, and deterministic seed-parity-balanced Kagoshima pre-stratification;
- dedicated protocol bundle `data/config/protocols_covid_dp_dedicated.json`, scheduled protocol `SOP-017-DEDDEPT`;
- retired/orthogonal Pass-1 levers explicitly inactive everywhere: `dp_pass1_never_swabbed_only = false`, `dp_pass1_retest_deferral_only = false`, and `dp_pass1_crew_tier_exclusion_only = false`;
- no use of `GM-BLIND-VAL-02`, `covid.H5`, `covid.T3`, Isakbaeva Day-5 cabinmate OR, or the norovirus C5 confirmatory summary;
- no cross-arm pooled `in_band: true` and no target fitting;
- executable scenario `diamond_princess_2020` rides the repository `diamond_princess` platform because the inherited `union_niid` arm explicitly overrides `catalog.platform_id` to that platform. The 2026-12-30 erratum corrects stale `mega_cruise_5000` metadata only; it is not a physical-mechanism, epidemiological-constant, or executable simulation-input change.

## 2. Frozen contrasts and cell census

All contrasts use common random numbers. Within each contrast the same seed is the paired unit; undefined founder metrics are counted and excluded per metric, never imputed. Kagoshima founder pre-stratification is deterministic seed-parity balanced: zero-based even seed indices are ashore and odd indices are aboard, giving exactly 80/80, 50/50, and 40/40 ashore/aboard splits in C1, C2, and C3 blocks. The same seed-to-stratum assignment is used in every arm, so pairing is preserved while the measurements are not conditioned only on the ashore excursion stratum. This parity rule is a pre-execution repair decision made to reconcile the initial all-ashore campaign draft with the upstream ADV-086/DP-UNION-04 requirement for balanced Kagoshima stratification; it is execution geometry, not an epidemiological constant or a user-specified measurement outcome. Production evidence must carry both the configured port-call override witness and the realized Day-3 observer verification for the preassigned stratum. Production cells inherit the full 35-day scenario (`num_epochs = 840` hourly epochs); zero/one-epoch instantiation is used only for preflight smoke.

| Contrast | Blocks | Theta | Seeds/block | Cells | Paired axis |
|---|---|---:|---:|---:|---|
| C1 disembarkation (`ADV-137`) | `c1_disembark_off_t2320`, `c1_disembark_on_t2320` | 2320 | 160 (`20600101..20600260`) | 320 | historical Feb 19–21 disembarkation off vs on |
| C2 winter ventilation (`ADV-139`) | four `c2_vent_oa{02,10}_balc{0,4}_t2320` blocks | 2320 | 100 (`20600101..20600200`) | 400 | `oa_fraction {0.2, 1.0}` × `balcony_ach {0.0, 4.0}` |
| C3 occupancy bridge (`PR-1629-BRIDGE`) | legacy/empirical × theta `1944/2320/2768` | 3 rungs | 80 (`20600101..20600180`) | 480 | as-implemented fixed-berth allocator vs constrained empirical DP occupancy |

Total frozen census: **12 blocks, 1,200 cells**.

C1 measures the repaired coherent-cabin-clique disembarkation mechanism with symptomatic and 14-day positive-cabinmate exclusions and `allow_crew_disembarkation = false`. Confirmed-positive removal and the early Day 16/25/28 medical-priority/national-evacuation milestones are common-mode DP background in every arm; the randomized axis is only the additional Feb 19–21 Day 30/31/32 passenger-wave milestones. In current engine wiring, enabling that historical schedule also extends SOP-017-DEDDEPT through Day 34. That operational coupling is inherited rather than independently randomized; it is disclosed here and audited in the witness.

C2 transports the physical coordinates directly as canonical scalar args named `hvac.outdoor_air_fraction_override` and `transmission.room_air_removal.balcony_outdoor_air_exchange_per_hour`, so Tier 1.5 sees the exact active parameters. C1/C3 intentionally omit those keys and therefore share the inherited common-mode background: no global outdoor-air override (each platform-declared HVAC zone keeps its own outdoor-air geometry) and the declared default balcony exchange `4.0 ACH`. This background is fixed across paired C1/C3 arms; only C2 applies the global factorial coordinates.

C3 keeps always-on age-segregated rhythm and repaired numeric-band CAREGIVER-01 active as common-mode post-reset structural background in both arms. They are not randomized factors in this campaign; the paired axis is cabin occupancy conditional on that background. Here "numeric-band CAREGIVER-01" means the canonical numeric roster bands (`0-4`, `5-17`, …, `75+`) are mapped into the mechanism's coarse `child`/`adult`/`elderly` care-response classes; it does not claim seven-band-specific response probabilities. The theta lattice is geometrically near-symmetric in log theta around 2320 (ln spacing about 0.177; endpoint ratio about 1.424) and is diagnostic only. C1/C2 stay at 2320 to preserve budget, so theta dependence there is invisible.

## 3. Occupancy evidence, implementation, and residual approximation

The literature retrieved for this design does **not** provide a full 1/2/3/4-person passenger-cabin marginal or department-by-rank crew census. The independent structural constraints used are:

| Quantity | Independent evidence |
|---|---|
| passenger mean/range | Moriarty et al. 2020 MMWR table (DOI `10.15585/mmwr.mm6912e3`): mean 1.98 persons/cabin, range 1–4 |
| passenger double-room person share | Tsuboi et al. 2020 (DOI `10.35772/ghm.2020.01037`): 89.8% |
| passenger mean corroboration | Jenness et al. 2021 (DOI `10.1016/j.epidem.2021.100488`): mean 1.99 across 1,337 cabins |
| crew mean/range | Moriarty table: mean 1.73 persons/cabin, range 1–3 |
| crew double-room person share | Tsuboi et al. 2020: 79.7% |

Evidence locations: Moriarty values were read in the MMWR table; Tsuboi values in Results; Jenness population/cabin construction in the Methods/model-description text. The frozen profile `dp_mean_matched_rank_stratified_v1` is therefore a **Grade C inverse-rounded structural approximation**, not a measured occupancy marginal and not fitted to outbreak output. The deterministic allocator rounds cabin-count targets independently inside small zone/berth pools, so input weights intentionally compensate for rounding:

| Class group | Input weights | Continuous input mean |
|---|---|---:|
| passengers | `{1: 0.04859724, 2: 0.89702248, 3: 0.02171287, 4: 0.03266741}` | 2.03845045 |
| `crew_bridge`, `crew_medical` | `{1: 1.0}` | 1.0 |
| other crew classes | `{1: 0.20973152, 2: 0.76163894, 3: 0.02862954}` | 1.81889802 |

The zero-epoch structural witness is seed-dependent because stochastic roster/watch assignment changes the small zone/berth pools even though cabin assignment itself consumes no RNG. At seed `20600101` it realizes:

| Group | Cabin-count histogram | Mean persons/cabin | Double-room person share |
|---|---|---:|---:|
| empirical passengers | `{1: 93, 2: 1198, 3: 43, 4: 12}` | 1.9806835066864785 | 0.8987246811702926 |
| empirical crew | `{1: 176, 2: 415, 3: 13}` | 1.7301324503311257 | 0.7942583732057417 |
| legacy comparator passengers | fixed-berth allocator | 1.9792130660727543 | — |
| legacy comparator crew | fixed-berth allocator | 2.779255319148936 | — |

A ten-seed structural scan (C3 seed indices 0, 1, 2, 3, 4, 5, 10, 20, 40, and 79 from the frozen seed base) realizes passenger cabin count 1,327–1,346, mean occupancy 1.9807–2.0090 (scan mean 1.9981), and double-room person share 0.8860–0.8987 (scan mean 0.8928). Crew realizes cabin count 604–614, mean occupancy 1.7020–1.7301 (scan mean 1.7205), and double-room person share 0.7885–0.8057 (scan mean 0.7989). These are allocation-structure witnesses only, not outbreak outputs.

The frozen realization envelope in `design.json` is deliberately conservative around that scan: empirical passenger mean `1.95–2.03`, crew mean `1.68–1.75`, passenger double-room person share `0.875–0.91`, crew double-room person share `0.78–0.82`, cabin sizes bounded to 1–4 passengers and 1–3 crew. It exists to fail closed if the occupancy override is silently ignored or the wrong allocator is used; it is not an outbreak-output target.

Residual approximations are explicit:

- no full empirical marginal is claimed;
- the passenger 3-vs-4 split is not independently measured;
- no department-by-rank crew census is available; only bridge/medical officer classes are forced single-occupancy;
- `crew_engineering` is not rank-split;
- 4-person crew cabins remain excluded because the pre-registered bridge range is 1–3; Tsuboi's wording that people "shared a cabin with 2 to 4 persons" leaves some ambiguity about crew room size, while the Moriarty table reports the crew range as 1–3;
- the allocator does not enforce a global 1,337-passenger-cabin count constraint; it approximates mean/share/range structure, and the retrieved text does not resolve occupied-cabin versus physical-cabin denominators or empty cabins;
- the legacy comparator is the as-implemented allocator, including deterministic remainder/hot-bunk mechanics, so it realizes approximately 1.979 passenger and 2.779 crew mean occupancy rather than exact 2/3;
- the zero-epoch witness validates allocation structure only, not outbreak dynamics.

## 4. Frozen measurement and fail-closed contract

Each cell must carry `campaign_id`, block/seed identity, the campaign design SHA, canonical execution provenance, runtime witnesses, and the scientific outputs below. The reducer/readout fails closed on missing, duplicate, malformed, or contract-incomplete evidence. Production CLI reduction exits nonzero when the emitted report is invalid; `--smoke-sample` is an explicit operational launch-gate mode that still writes `valid: false`/errors for incomplete smoke evidence but exits zero so the canonical Tier-3 harness can inspect the receipt.

Required scientific measurements:

- founder-conditioned `before_share` (`lag_0d`), `during_passenger`, capture serial ICC, overall Day-31 T4, and realized D0–15 generation time;
- role-stratified passenger and crew Day-31 `swabs`, `positive_specimens`, `positivity_rate`, `positive_share_of_total`, symptomatic/asymptomatic counts, and production key `t4_asymptomatic_share`;
- realized generation-time sections `overall`, `gen_1`, and `gen_2_plus` (founder-conditioned but not role-resolved; role stratification is implemented for the Day-31 swab/T4 family, while capture serial ICC remains the inherited founder metric);
- theta diagnostics and the pooled-removed/diagnostic-only metadata consistent with the post-PR-#1631 contract;
- witnesses for requested/realized ventilation, exact syndromic/emission arm-control realization, dedicated protocol catalog binding plus activated SOP-017-DEDDEPT window, disembarkation arming/milestone firing/removals, occupancy mode/profile and realized cabin histograms plus double-room person shares, numeric-band caregiver activation/evidence, and rhythm age gating.

Paired magnitude estimates use 2,000 bootstrap resamples (`seed = 20261229`). The endpoint-only C3 log-theta slope/implied shift is diagnostic and carries no uncertainty claim. Its sign is explicit: `equivalent_legacy_theta_ratio` is the legacy-theta multiplier that would reproduce the empirical-arm median under the endpoint linearization, while `implied_theta_ratio` is the inverse compensating multiplier the empirical arm would need to match the legacy arm.

## 5. Frozen power and attribution criteria

There is no pre-execution variance estimate for the continuous coupled metrics, so the design does not invent a continuous minimum detectable effect. The powered claim is narrower and exact for a fixed conservative threshold: under a coherent effect whose nonzero paired deltas share a sign in 70% of nonzero pairs, the two-sided exact sign test at `p0 = 0.5` and the Holm first-step/Bonferroni threshold alpha/7 has:

| Planned paired N | Exact power at sign consistency 0.7 |
|---:|---:|
| 80 | 0.804642 |
| 100 | 0.920120 |
| 160 | 0.992882 |

The primary family is exactly seven tests: C1 passenger Day-31 T4; C2 outdoor-air main, balcony main, and interaction on `during_passenger`; and C3 crew Day-31 T4 at theta 1944, 2320, and 2768.

Attribution is pre-registered:

- paired deltas within the frozen numerical tie tolerance `abs(delta) <= 1e-12` are ties and excluded from the sign test, with `n_zero` reported;
- a test is non-estimable/fail-closed if any required block has fewer than 20 founder cells or fewer than 20 nonzero paired deltas are available;
- `large_consistent_attributed` requires both Holm-adjusted exact sign-test `p < 0.05` and a paired bootstrap median 95% CI excluding zero in the same direction; despite the historical label, it does **not** assert a minimum absolute effect size or clinical/practical magnitude;
- disagreement or failure of either criterion is `inconclusive_not_proof_of_null`, not evidence of no effect;
- bootstrap magnitudes are descriptive exploratory evidence, not powered continuous-MDE claims.

The table uses the conservative fixed alpha/7 threshold, so it is a lower bound on power of the actual step-down Holm procedure; exact joint Holm power would require an invented joint alternative distribution and is not claimed. The additional bootstrap-CI exclusion in the `large_consistent_attributed` call makes the table a power statement for the sign-test component only, not an operating-power claim for the full attribution call; that joint continuous/binary operating characteristic is intentionally unclaimed because no defensible pre-execution continuous effect distribution exists. The N values above are planned CRN pairs, not unconditional effective-N guarantees. Stochastic founder loss and undefined endpoints reduce the realized denominator; readout reports realized `n_pairs`, `n_nonzero`, exclusions, and founder counts.

## 6. Canonical launcher and canary layout

Every block arg is transportable under the canonical scalar-only grammar: strings, booleans, integers, and finite floats only. Empirical occupancy is transported as the scalar profile selector `cabin_occupancy_profile = "dp_mean_matched_rank_stratified_v1"`; the worker resolves that frozen profile fail-closed inside the image. Runtime canonical args must exactly match the frozen design coordinates, and unknown or divergent values raise before simulation.

The scientific pre-receipt canary is `c3_bridge_empirical_t2320`, first 20 seeds. Rationale: 20 independent seeds is the canonical nondegenerate-receipt floor, the reference-theta empirical-occupancy cell exercises the most structurally branching occupancy path, and it shares the central theta with all other contrasts. Every block declares `prereceipt_canary_sizes: [20]`. This single canonical cell does not exercise C1-on Feb 19–21 disembarkation or the nondefault C2 ventilation corners in AWS before full fanout; those paths are instead pinned by exact dry-run argv, zero-epoch engine witnesses, and launch-gate smoke evidence before submission. That is a declared operational coverage limitation of the one-cell canonical receipt rule, not a claim of full-contrast canary coverage.

`validate.py` is the campaign-owned canonical artifact validator. It checks exact block/seed census and filename identity, campaign/design SHA, scalar args and pinned execution provenance (image digest, engine SHA, entrypoint args hash, Batch job/queue), full production duration (`840` one-hour epochs), scientific contract completeness, canary nondegeneracy, multi-day duration, and pre-Day-16 saturation evidence. Saturation evidence must be usable in every validated cohort cell: a below-limit cohort statistic computed over only a partial cohort is invalid. The pre-Day-16 attack-rate proxy is exactly `infections_before_quarantine / aboard_total`; the SOP-017-DEDDEPT schedule starts on voyage Day 16, and this quantity is used only to detect saturated regimes, never as an outbreak target. For a multi-cell cohort the saturation gate is the cohort median pre-Day-16 attack-rate proxy `<= 0.25`; for the one-cell operational cohort that median is exactly the single cell value. The cohort maximum and count/seed list of cells strictly above the frozen ceiling are diagnostic receipt fields only: no separate catastrophic single-cell ceiling is part of this contract because no pre-registered canonical basis for such a ceiling exists. This matches the established ADV-099/DP-UNION cohort aggregation and avoids an N-dependent max-over-seeds estimator. This aggregation contract is the dated 2026-12-30 estimator repair, not a claim that the already executed pre-repair validator used the median; the historical receipt and repair ledger remain separate parts of the record. The machine-readable `saturation_canary_aggregation` object in `campaign.json` declares the same statistic, completeness, single-cell, diagnostic-only, and null-catastrophic-ceiling contract, and the validator fails closed if that object drifts. Production witness validation requires realized platform evidence consistent with the frozen `platform_id` (explicit `platform_fidelity.resolved_platform_id` witness evidence or the measured `exposure_cap_status.platform_id` artifact field; missing, malformed, conflicting, or mismatched evidence fails closed), the frozen occupancy realization envelopes, exact syndromic/emission control realization, the dedicated protocol catalog plus activated arm-appropriate SOP-017-DEDDEPT window, active age-gated rhythm, active numeric-band CAREGIVER-01, and—for C1-on cells—actual Day 30/31/32 disembarkation milestones with positive removals. Canonical nondegeneracy removes execution provenance plus cell-coordinate identity echoes (`cell`, `seed`, `biology_seed`, `random_seed`, per-seed run-spec digests, and deterministic seed-dependent Kagoshima coordinate echoes) before hashing scientific payloads, so copied results cannot masquerade as independent seeds. It emits the canonical receipt fields `valid`, `errors`, `cells_present`, `canary_cells_validated`, and `canary_nondegenerate`, plus `canary_duration_days`, `pre_day16_attack_rate_median`, `max_pre_day16_attack_rate`, `pre_day16_attack_rate_upper_tail_count`, `pre_day16_attack_rate_upper_tail_seeds`, `saturation_gate_statistic`, `saturation_pre_day16_attack_rate_ceiling`, and `saturation_passed` for the canonical multi-day saturation gate. Local direct-runner zero-epoch artifacts intentionally cannot serve as production receipts because they lack AWS execution provenance and full production duration.

The validator has three explicit, fail-closed receipt modes matching the canonical preflight sequence:

- `--mode operational`: exactly one valid production-duration cell artifact. This is the single-child pre-receipt used before a multi-child canary may be submitted. It emits duration/saturation evidence but always has `canary_nondegenerate: false`; it is operational evidence only, never scientific sufficiency.
- `--mode scientific_canary` (default): the exact first-20 canonical cohort at `c3_bridge_empirical_t2320`, with no missing/invalid cohort cells, no extra valid cells in the validated artifact set, and nondegenerate scientifically active payloads. A valid receipt in this mode is the receipt that can unlock full arrays.
- `--mode full_production`: the complete frozen 1,200-cell production census across all 12 blocks in addition to the canonical canary diagnostics. A 20-cell canary cohort alone is invalid in this mode; every missing, malformed, duplicate, or unverified production cell suppresses completion.

Production reduction independently verifies execution trust rather than trusting artifact self-description: every non-smoke cell must carry the frozen campaign id, the exact SHA-256 of the linked design file, and AWS execution provenance matching the pinned campaign image digest, engine source SHA, optional engine tree SHA when pinned, exact canonical entrypoint-args hash, Batch job id, and queue. Wrong-build or wrong-design cells are invalid evidence even if their seed census and scientific witness fields are internally consistent. The explicit `--smoke-sample` path is the sole exception for local launch-gate smoke artifacts, which do not have AWS Batch provenance; it remains an inspection mode, not a production decision path.

Artifact storage is deliberately not redesigned in this repair leg. A zero-epoch `c3_bridge_empirical_t2320` payload is about 0.57 MB, dominated by the 3,711-agent `cabin_roster` (about 0.55 MB); production telemetry and specimen/generation-time evidence will make the 1,200-cell array larger. The reducer memory-projects large roster/log/tree fields, but complete per-cell JSON artifacts remain the canonical audit and idempotent-resubmission surface. Summary-only/slim artifacts were considered and rejected for this follow-up because they would change the output contract after the campaign grammar had already been merged.

## 7. Dated platform erratum addendum — 2026-12-30

The owner-approved erratum corrects the frozen declaration to `platform_id = "diamond_princess"` and removes the stale `mega_cruise_5000` platform note. This is declaration/design-truth repair only: the executable platform was already `diamond_princess` because the inherited `union_niid` arm explicitly selects it, while the top-level Regime 1 `platform_id` is not consumed by the runner as an executable coordinate. No physical mechanism, epidemiological constant, reporting hazard, seed, canonical block arg, or other simulation input is changed by this erratum. The design SHA-256 nevertheless changes because `design.json` is the frozen cryptographic design artifact.

The existing 20 `c3_bridge_empirical_t2320` canary artifacts remain forensic evidence only and are not reusable for production unlock. They were produced while their measured `diamond_princess` platform evidence conflicted with the pre-erratum `mega_cruise_5000` written declaration, they carry the pre-erratum design SHA-256, and any production gate now requires a fresh image rebuilt after PR #1641 and this erratum rather than the artifact-producing legacy image. No legacy-SHA migration, receipt grandfathering, or artifact rewrite is implemented.

The fresh-canary path is explicit and bounded: after this erratum lands, a separately authorized execution leg must rebuild and re-pin the corrected post-merge image, then run a fresh canonical 20-cell scientific canary before any production decision. This addendum does not rebuild or push an image, run a simulation epoch, submit AWS Batch work, overwrite the existing S3 objects, or authorize production fan-out. `execution_lock.production_fanout_authorized` remains `false` and is not weakened.

The successor artifact namespace is part of this re-freeze: `campaign.json` now uses `campaign/covid_regime1_exploratory_v1_platform_erratum_20261230/` rather than the legacy `campaign/covid_regime1_exploratory_v1/` prefix. The legacy success completion markers already occupy the frozen cell keys, and the AWS entrypoint treats an existing primary marker as complete; re-pinning without rekeying would therefore skip rather than rerun those cells and could never yield a fresh receipt. The new prefix preserves the legacy objects without overwrite or mixing. It is execution/output provenance only, not a simulation input.

For the same reason, the stale legacy `image_digest`, `engine_git_sha`, and `engine_tree_sha256` values are cleared to `null` in `campaign.json`. This is not a re-pin and selects no image or source coordinate: it makes pre-repin submission fail closed so a legacy-image attempt cannot write completion markers under the fresh namespace that a corrected-image retry would then skip. The separately authorized execution leg must rebuild the post-merge image and write fresh digest/source/tree pins immediately before submission.

## 8. Explicit non-goals

- no AWS Batch submission, Docker build/push, production simulation, or theta lock in this definition leg;
- no engine constants tuned to any anchor;
- no sealed/holdout access or scoring;
- no claim that C3 recovers the full empirical Diamond Princess cabin distribution;
- no claim that rhythm/CAREGIVER-01 effects are isolated by this campaign;
- no merge or execution authority implied by this document.

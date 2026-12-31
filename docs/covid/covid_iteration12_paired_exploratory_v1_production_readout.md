# COVID Iteration 1.2 paired exploratory production readout

Status: production execution complete; canonical full-production validation and readout committed.
Production execution window (UTC): `2026-12-31T12:13:54.880000Z` through `2026-12-31T12:59:50.814000Z`
Scope: owner-authorized 640-cell COVID Iteration 1.2 paired exploratory production fan-out only. This document reports measured facts and explicitly labeled inference; it does not select theta, tune constants, relax gates, repair code, or access sealed/holdout anchors.

## Verdict

- **AWS Batch execution:** `640/640` children terminal, `640` final `SUCCEEDED`, `0` final `FAILED`.
- **Failure taxonomy:** `640 ok`, `0` retries, `0` Spot reclaims, `0` OOM, `0` timeouts, `0` other failures.
- **Artifact census:** exactly `640/640` primary cell artifacts under the expected prefix, `160/160` in each block, zero non-cell objects under the prefix.
- **Canonical validation:** `valid=true`, `errors=[]`, `640/640` full-production cells validated.
- **Canonical readout:** `valid=true`, `status=complete_structural_evidence`, `errors=[]`, theta selection `false`.
- **Completion-marker reuse:** exactly `23/23` expected canary artifacts verified as reuse through CloudWatch `SKIP` lines, same-key S3 objects, artifact Batch provenance, and exact pins; zero unexplained skips elsewhere.
- **Primary attribution:** both subclinical-predicate tests are `large_consistent_attributed`; both symmetric-SOP/disembarkation tests are `inconclusive_not_proof_of_null`.
- **Production-execution defect:** none measured in final validation, artifact lineage, or failure classification.

## Machine evidence of record

| artifact | path | SHA-256 |
|---|---|---|
| production preflight authorization | `campaigns/covid/iteration12_paired_exploratory_v1/receipts/production_preflight_authorization.json` | `d0aefa185071f87fcda36e7d375d58246be78ac083739e20ad05d7f97d2f01de` |
| production execution manifest | `campaigns/covid/iteration12_paired_exploratory_v1/receipts/production_execution_manifest.json` | `d6b0946368b29b07c8c37dbf4b4d2591fd7d80706fedffe00590982fa488ec83` |
| full-production validation receipt | `campaigns/covid/iteration12_paired_exploratory_v1/receipts/full_production_validation.json` | `a8847f32b8dddd63d1e8bb96c85b69d32ea659c7ab8495610a5f673873ba7c9b` |
| full-production canonical readout | `campaigns/covid/iteration12_paired_exploratory_v1/receipts/full_production_readout.json` | `fc70092df5577ffac75a2d452d55df9f731413557f338529ecec980dc96d82cb` |
| generated readout table | `campaigns/covid/iteration12_paired_exploratory_v1/receipts/full_production_readout.md` | `7f7f1ce0efbcbc7023ef503c6bdd8a91edd3b9c6d061d20114cc28f4abd2583c` |
| Batch failure taxonomy receipt | `campaigns/covid/iteration12_paired_exploratory_v1/receipts/production_failure_classification.json` | `aea254e74a56b52bfda5cbe4b6a58b9f91a636859d17ba9384afd12d75b8de06` |
| exact artifact lineage receipt | `campaigns/covid/iteration12_paired_exploratory_v1/receipts/production_artifact_lineage.json` | `f956c1363f023e650cb1d0b4bdd46b2a5a4563f7f8e44a2295dbb86370948901` |
| completion-marker reuse receipt | `campaigns/covid/iteration12_paired_exploratory_v1/receipts/production_completion_marker_reuse.json` | `3c82cb0b27ee24e1c8e6edc66eae55e6cd9f25ac8d6eb0d08323e8e974ccceea` |
| scientific integrity summary | `campaigns/covid/iteration12_paired_exploratory_v1/receipts/production_scientific_integrity_summary.json` | `540988b956f8e6b06c0221d9dec552b7effcd9ae5ad4247193a1f6fc65ae0f8d` |
| scientific canary validation receipt | `campaigns/covid/iteration12_paired_exploratory_v1/receipts/scientific_canary_validation.json` | `5e91d33c17f67edf9d87022e5d48549e5c2ccd5de874342430235a1255a0bdaa` |
| canary execution/cost basis | `campaigns/covid/iteration12_paired_exploratory_v1/receipts/canary_execution_manifest.json` | `9b70d92cc9b0871ac3e7896d32c53a1c2af9714f3f6fa498f2fed77b2678e070` |

The validation and readout JSON receipts are canonical reducer outputs. This Markdown file is an explanatory rendering, not an independent statistical test or a substitute for those JSON receipts.

## Frozen provenance and authorization

- Live `origin/main` verified before submission: `43f262228ab25e9acfb138c4489f42ce3b08962e`, with a clean worktree.
- Owner authorization verbatim: "move covid to production"; unlock confirmation verbatim: "merged".
- Immutable image reference: `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:ff50a709357e28c4c095bf97f1a61de493997b381b0160473eada21a498ffce9` (digest-only; no bare tag).
- Engine/source SHA inside image: `a5a9e3063140be8d8ae49d8671769ff1c839a888`.
- Runtime tree SHA-256: `ff958877a6e4749758e13c735b91285c24ebaeecdb7b3d499c603dbea084b6e0`.
- Frozen design SHA-256: `7c43de5154c840dfb4b2585a4fc50d9c9f3b8cef98e968480bdb8cb080274d9d`.
- AWS account/region/queue/bucket: `994254241749` / `us-east-1` / `picard-campaign-queue` / `crusherbucket-994254241749-us-east-1-an`.
- Artifact prefix: `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_iteration12_paired_exploratory_v1/`.
- Canonical block-args hash for `c1sym_disembark_on_end34_empirical_t2320`: `84e3544fa9ac0eb34e74a327cb6001e51ee3c276caef4b3ed8e01da8388a808a`.
- No access was made to `GM-BLIND-VAL-02`, `covid.H5` `[712,960]`, `covid.T3`, the Isakbaeva Day-5 cabinmate OR, or `docs/norovirus/c5_confirmatory_n20_run_summary.csv`; no norovirus submission or file modification occurred, and `crusher_labs/config.yaml` was not modified.

## AWS Batch execution

All four arrays were submitted through `scripts/campaign submit` with no `--canary` and no `--size`; each array size was the full frozen block size of 160. Jobdef registration was expected and used digest-only image references.

| block | array size | jobdef rev | parent job ID | submitted UTC | first child start UTC | last child stop UTC | submit-to-last-stop min | final children |
|---|---:|---:|---|---|---|---|---:|---|
| `subclin_legacy_empirical_t2320` | 160 | 6 | `4b194a07-7d16-4ec4-94e6-28db9f3b4a59` | 2026-12-31T12:13:54.880000Z | 2026-12-31T12:16:02.683000Z | 2026-12-31T12:31:58.807000Z | 18.065 | SUCCEEDED:160, FAILED:0 |
| `subclin_clinical_only_empirical_t2320` | 160 | 7 | `ed28ba4b-9b6c-4b27-9974-9bec1b591454` | 2026-12-31T12:14:00.124000Z | 2026-12-31T12:23:26.687000Z | 2026-12-31T12:41:08.715000Z | 27.143 | SUCCEEDED:160, FAILED:0 |
| `c1sym_disembark_off_end34_empirical_t2320` | 160 | 8 | `1c56cc8c-efb2-4deb-b9e0-c75ec8f735f6` | 2026-12-31T12:14:05.335000Z | 2026-12-31T12:32:05.930000Z | 2026-12-31T12:51:16.167000Z | 37.181 | SUCCEEDED:160, FAILED:0 |
| `c1sym_disembark_on_end34_empirical_t2320` | 160 | 9 | `e95fe9b7-cf28-4738-8bb0-70c50cac04a4` | 2026-12-31T12:14:11.099000Z | 2026-12-31T12:43:11.500000Z | 2026-12-31T12:59:50.814000Z | 45.662 | SUCCEEDED:160, FAILED:0 |

The job names are recorded in `production_execution_manifest.json`; the exact child job IDs are deterministic as `<parent job id>:<array index>` and are included row-by-row in `production_artifact_lineage.json`.

## Failure taxonomy and retries

The repository classifier `deploy/aws/classify_batch_failures.py` was run for every parent array. Combined attempt classes:

| class | attempts |
|---|---:|
| `ok` | 640 |
| `spot_reclaim` | 0 |
| `oom` | 0 |
| `timeout` | 0 |
| `other` | 0 |

Final failed children: `0`. Retry rows beyond the first attempt: `0`. Jobs with any Spot reclaim: `0`; with OOM: `0`. No cell was resubmitted.

## Completion-marker reuse and artifact lineage

Exactly 23 same-design/same-image canary artifacts existed before production and were expected to be reused: index 0 in each of the three noncanonical blocks and indexes 0–19 in `c1sym_disembark_on_end34_empirical_t2320`. All 23 were verified; there were zero unexpected completion-marker skips in the other 617 children. The 23 production children performed no newly executed simulation compute; the other 617 children have both `WROTE` and `UPLOADED` CloudWatch evidence and production-child Batch provenance.

| block | indexes/seeds | production-child duration evidence | original evidence lineage |
|---|---|---|---|
| `subclin_legacy_empirical_t2320` | index 0 / seed 20610101 | `4b194a07-7d16-4ec4-94e6-28db9f3b4a59:0`, 1.028 s, CloudWatch `SKIP` | operational canary `313cfb72-e32f-42fe-889d-b8cd0ec17d70` |
| `subclin_clinical_only_empirical_t2320` | index 0 / seed 20610101 | `ed28ba4b-9b6c-4b27-9974-9bec1b591454:0`, 1.034 s, CloudWatch `SKIP` | operational canary `f3125e9d-8155-4c2a-9342-a9ba47e7db39` |
| `c1sym_disembark_off_end34_empirical_t2320` | index 0 / seed 20610101 | `1c56cc8c-efb2-4deb-b9e0-c75ec8f735f6:0`, 1.053 s, CloudWatch `SKIP` | operational canary `347ecacf-6a5b-4bb2-afaa-a934d72b6621` |
| `c1sym_disembark_on_end34_empirical_t2320` | index 0 / seed 20610101 | `e95fe9b7-cf28-4738-8bb0-70c50cac04a4:0`, CloudWatch `SKIP` | operational canary `192157bd-a363-4295-9125-101cd6b3dede` |
| `c1sym_disembark_on_end34_empirical_t2320` | indexes 1–19 / seeds 20610102–20610120 | `e95fe9b7-cf28-4738-8bb0-70c50cac04a4:1`–`:19`, CloudWatch `SKIP` | scientific canary children `4c26699e-04c2-462d-b660-1305a00a1216:1`–`:19` |

`production_completion_marker_reuse.json` contains all 23 exact keys, production child IDs, CloudWatch log streams, verbatim `SKIP` lines, artifact evidence job IDs, object timestamps, and SHA-256 hashes. `production_artifact_lineage.json` contains exact S3 keys, sizes, SHA-256 hashes, evidence job lineage, and production child identity for all 640 cells. Artifact provenance/pin validation across downloaded cells was `640/640` exact; evidence-job lineage matched expected lineage in `640/640` rows.

## Contract and witness resolution

Measured contract realization counts from the raw production artifacts:

| witness / contract | count |
|---|---:|
| exact frozen seed present, unique, and CRN-paired | 640/640 |
| Kagoshima stratum verified | 640/640 |
| exact 80 ashore / 80 aboard prestratification | 160/160 per block |
| empirical occupancy mode `empirical_dp_variable` | 640/640 |
| occupancy profile `dp_mean_matched_rank_stratified_v1` | 640/640 |
| rhythm active | 640/640 |
| caregiver active | 640/640 |
| correct subclinical predicate realization | 640/640 |
| correct SOP-017-DEDDEPT end day (`30` subclinical blocks, `34` C1 blocks) | 640/640 |
| correct disembarkation request and armed state | 640/640 |
| initial Day-0 berthing captured | 640/640 |
| initial and end-of-run berthing namespaces present | 640/640 |
| passive-tree row count equals `infections_total` | 640/640 |
| specimen-log row count equals observation-provenance specimen count | 640/640 |

Empirical Diamond Princess occupancy and rhythm therefore resolved on every cell. The initial/end berthing witness separation is explicit: median initial passenger mean cabin size is `1.9985007496251874` in every block; median initial crew mean cabin size is `1.71875` in every block. End-of-run crew mean cabin size remains `1.71875` in the end-day-30/no-active-end-cohorting subclinical blocks and moves to `1.715927750410509` in both end-day-34 C1 blocks, where quarantine crew berthing is active at end-of-run in `160/160` cells. Passenger end-of-run median remains `1.9985007496251874` in all blocks.

Disembarkation witness resolution is likewise explicit. In `c1sym_disembark_on_end34_empirical_t2320`, `160/160` cells are armed and have positive recorded disembarkation at each of the Day-30, Day-31, and Day-32 milestones; median total disembarked is `2608.5` (range `2500`–`2717`). In the off arm, `0/160` cells are armed for that incremental intervention and `160/160` correctly lack Day-30/31/32 milestone rows; median total disembarked through the baseline milestones is `705.5` (range `527`–`981`). The subclinical blocks correctly request no incremental disembarkation, likewise lack those milestone rows in `160/160` cells, and use SOP end day 30.

Infection/incubation truth coverage is high and explicitly represented rather than silently dropped: across all cells there are `542,013` infection-truth records, `541,984` with incubation values and `29` explicitly counted missing values (coverage `0.999946495748257`), with zero multi-episode infection records. Summed `infections_total` is `541,373`; each cell's infection-truth record count exceeds `infections_total` by exactly one because the truth table includes the explicit imported seed while `infections_total` excludes it (the per-cell difference was measured as exactly one in `640/640` cells). Passive transmission-tree rows sum to `541,373`, exactly matching summed `infections_total`. Campaign specimen rows and observation-provenance specimen rows both sum to `2,490,378` and match exactly in `640/640` cells.

## Canonical validation receipt

- `valid`: `true`; `errors`: `[]`.
- cells present: `640`; production cells validated: `640/640`; missing or invalid production cells: `[]`.
- canonical first-20 scientific canary cohort: exact, nondegenerate, and full-duration (`840` one-hour epochs / `35` days).
- frozen validator saturation gate on that canonical canary cohort: cohort median pre-Day-16 attack-rate proxy `0.143761789275128 <= 0.25`, pass.
- exact image/source/tree/queue/prefix/design pins: pass.

The production-wide saturation distribution is diagnostic only and does not redefine the frozen gate. In each of the four 160-cell blocks, the pre-Day-16 attack-rate median is `0.17178658043654002`, maximum `0.3185125303152789`, and upper-tail count above `0.25` is `28/160` on the same seeds: `20610103, 20610128, 20610135, 20610144, 20610160, 20610161, 20610163, 20610166, 20610170, 20610173, 20610177, 20610186, 20610190, 20610193, 20610203, 20610205, 20610207, 20610209, 20610212, 20610214, 20610221, 20610229, 20610230, 20610242, 20610244, 20610245, 20610249, 20610256`. The cohort median is below the ceiling in every block; maxima and upper tails are diagnostics only under the frozen contract.

## Block census and nondegeneracy

| block | cells | founders | founder rate | zero-infection cells | zero-infection share |
|---|---:|---:|---:|---:|---:|
| `subclin_legacy_empirical_t2320` | 160/160 | 86 | 0.5375 | 8 | 0.05 |
| `subclin_clinical_only_empirical_t2320` | 160/160 | 86 | 0.5375 | 8 | 0.05 |
| `c1sym_disembark_off_end34_empirical_t2320` | 160/160 | 86 | 0.5375 | 8 | 0.05 |
| `c1sym_disembark_on_end34_empirical_t2320` | 160/160 | 86 | 0.5375 | 8 | 0.05 |

The same eight zero-infection seeds recur in every block: `20610117, 20610121, 20610150, 20610169, 20610194, 20610224, 20610243, 20610255`. Zero here means zero onboard non-seed acquisitions, not absence of the seeded import. These are valid measurements under the frozen contract, not execution failures. Founder denominators are therefore 86 paired founders per contrast, above the frozen minimum of 20 but far below the nominal 160 planned seed pairs.

## Primary frozen attribution

The canonical readout evaluates exactly the frozen four-test Holm family using exact two-sided paired sign tests. Positive/negative signs are in the stated direction; exact-zero deltas are ties.

| primary test | estimand | n pairs | n nonzero | signs (+/-/0) | median delta [95% CI] | raw sign p | Holm p | status |
|---|---|---:|---:|---|---|---:|---:|---|
| `subclin_passenger_day31_t4_sign` | paired sign of passenger Day-31 T4, clinical_only minus legacy | 86 | 86 | 2/84/0 | `-0.058316 [-0.065175, -0.052537]` | `9.672843e-23` | `2.901853e-22` | `large_consistent_attributed` |
| `subclin_crew_day31_t4_sign` | paired sign of crew Day-31 T4, clinical_only minus legacy | 86 | 86 | 0/86/0 | `-0.338044 [-0.346247, -0.324167]` | `2.584939e-26` | `1.033976e-25` | `large_consistent_attributed` |
| `c1sym_before_share_sign` | paired sign of lag-0d `before_share`, disembarkation on minus off under symmetric SOP end day 34 | 86 | 70 | 38/32/16 | `0 [0, 0.000823]` | `0.550413` | `1.0` | `inconclusive_not_proof_of_null` |
| `c1sym_during_passenger_sign` | paired sign of `during_passenger`, disembarkation on minus off under symmetric SOP end day 34 | 86 | 28 | 12/16/58 | `0 [0, 0]` | `0.571588` | `1.0` | `inconclusive_not_proof_of_null` |

The two subclinical results meet the frozen attribution criterion. The two C1 results do not; they are inconclusive under the frozen contract and are not evidence of zero effect.

## Diagnostic contrast distributions

These are descriptive only under the frozen reporting contract.

For the subclinical-predicate contrast (`clinical_only` minus `legacy`):

- `before_share`: median delta `+0.001139`, 95% CI `[-0.006540, +0.011412]`, signs 44 positive / 42 negative / 0 ties.
- `during_passenger`: median delta `+6.0`, 95% CI `[+3.9875, +10.0]`, signs 64 positive / 16 negative / 6 ties.
- `capture_serial_icc`: median delta `-0.065433`, 95% CI `[-0.070049, -0.062268]`, all 86 negative.
- `t4_founder_share`: median delta `-0.121385`, 95% CI `[-0.129549, -0.111715]`, all 86 negative.
- backward realized-generation-time deltas are exactly zero in all 86 pairs for overall, generation 1, and generation 2+; the D0–15 infection window precedes the observation divergence, so exact equality is consistent with the frozen CRN/witness design rather than evidence that later cohort-forward observability is unchanged.

For the symmetric-SOP/disembarkation contrast (`on` minus `off`):

- `before_share`: median delta `0`, mean `+0.000333`, 95% CI `[0, +0.000823]`, signs 38 positive / 32 negative / 16 ties.
- `during_passenger`: median delta `0`, mean `-0.058140`, 95% CI `[0, 0]`, signs 12 positive / 16 negative / 58 ties.
- `capture_serial_icc`: median delta `0`, mean `-0.000209`, signs 40 positive / 38 negative / 8 ties; `t4_founder_share`: median delta `0`, mean `+0.000074`, signs 35/34/17; passenger Day-31 T4: median delta `0`, mean `+0.000107`, signs 27/23/36; crew Day-31 T4: median delta `0`, mean `-0.000072`, signs 31/35/20. These are descriptive and are not primary evidence.
- backward realized-generation-time deltas are exactly zero in all 86 pairs for overall, generation 1, and generation 2+.

Backward realized D0–15 generation time is identical across blocks at edge-weighted overall mean `3.932733` days, generation-1 mean `5.017148` days, and generation-2+ mean `3.917109` days, with `59,706/59,706` window edges resolved per block. The cohort-forward diagnostic is separate: overall edge-weighted mean is `4.420972` days in the legacy/off arms and `4.421574` days in the clinical-only arm; selected-source incubation coverage is complete on resolved forward edges in every block.

## Timing, cost, and ETA accuracy

Measured timing and compute:

- first parent submission: `2026-12-31T12:13:54.880000Z`; last child stop: `2026-12-31T12:59:50.814000Z`.
- measured end-to-end wall clock: `45.932233` minutes.
- newly executed cells: `617`; verified reused cells: `23`.
- measured newly executed child-time compute: `76.901938` cell-hours; mean newly executed child duration `448.6985` s.
- measured average effective parallelism by child-time/overall-wall-clock: `100.455` newly executed cells.
- first-submit-to-last-stop wall clock is within the pre-submission practical ETA `35–70` minutes.

Comparison with the pre-submission canary inference:

| quantity | pre-submission estimate | measured/inferred production | assessment |
|---|---:|---:|---|
| remaining compute | `71.541` cell-hours | `76.901938` cell-hours | `+5.360938` cell-hours / `+7.4935%` |
| mean newly executed cell duration | `417.419` s (19-cell canary mean) | `448.6985` s | production cells slower on average |
| ideal floor at 128 effective cells | `33.5` min | `45.932` min actual wall clock | actual within practical `35–70` min ETA; measured average effective parallelism was `100.455` |
| Spot-average cost, remaining cells | `$2.49–$4.20` estimate | `$2.928079` inferred | inside range, but not metered |
| on-demand-equivalent cost, remaining cells | `$6.08–$7.34` estimate | `$6.924658` inferred | inside range, but not metered |

AWS-metered dollar cost was not available. The dollar figures are inference, not invoice measurements: newly executed child-time cell-hours are grouped by IMDS-observed instance type, divided by the frozen memory-binpacking assumptions, and multiplied by the canary pricing snapshot. They exclude whole-instance ramp/idle time, EBS, Batch control-plane operations, downstream reduction/readout compute, and data transfer.

| instance type | newly executed cells | cell-hours | assumed children/instance | inferred binpacked instance-hours | inferred Spot-average cost | inferred on-demand-equivalent |
|---|---:|---:|---:|---:|---:|---:|
| `c7a.4xlarge` | 35 | 4.567582 | 8 | 0.570948 | $0.208522 | $0.468817 |
| `c7i.12xlarge` | 234 | 30.304951 | 24 | 1.262706 | $1.055244 | $2.704717 |
| `c7i.4xlarge` | 271 | 32.308683 | 8 | 4.038585 | $1.275789 | $2.883550 |
| `c7i.8xlarge` | 77 | 9.720723 | 16 | 0.607545 | $0.388525 | $0.867575 |
| **total** | **617** | **76.901938** | mixed | **6.479785** | **$2.928079** | **$6.924658** |

## Representative-output inspection

Representative raw artifacts were inspected before reduction, including newly executed `subclin_legacy_empirical_t2320` seed `20610102` and newly executed `c1sym_disembark_on_end34_empirical_t2320` seed `20610121`. The inspected artifacts matched the exact image digest, source SHA, runtime tree SHA, design SHA, queue, compute environment, canonical block arguments, expected batch identity, 840-epoch duration, CRN seed identity, and required witness namespaces. The C1-on representative artifact realized the Day-30/31/32 disembarkation milestones with no crew disembarkation, exact target-aboard accounting, and active end-of-run crew berthing. This verifies that the intervention pathway was exercised; it is not by itself proof of an epidemiological effect.

## Holdout firewall and nonexecution boundaries

- theta selection performed: `false`.
- held-out targets file read: `false`; attack leg scored: `false`; forbidden references: `[]`.
- `GM-BLIND-VAL-02` remains sealed; no `covid.H5`/`covid.T3` access or score occurred.
- no norovirus submission, no additional exploratory arrays, no target fitting, no `crusher_labs/config.yaml` modification, no engine/campaign-code change, no GUI testing, and no merge occurred in this execution leg.

## Measured facts vs inference / hypothesis

**Measured directly:** AWS Batch parent/child states, jobdef revisions, child runtimes and log streams; CloudWatch `RUN`/`SKIP`/`WROTE`/`UPLOADED` lines; S3 object census, keys, sizes, timestamps, and hashes after download; artifact identity/provenance/pins/instance types; witness realization counts; infection/specimen/truth census arithmetic; canonical validation/readout outputs; exact paired sign tests and bootstrap intervals emitted by the canonical readout.

**Inference, not direct metering:** dollar costs and binpacked instance-hours are price-model inference from measured child-time and IMDS-observed instance types. The statement that the one-record-per-cell difference between infection-truth records and `infections_total` is the explicit imported seed follows the frozen contract plus the measured exact `+1` difference in every cell. Average effective parallelism is arithmetic from measured child-time and wall clock, not a direct Batch capacity measurement.

**Hypothesis / not established:** why production mean cell runtime was about 7.5% above the 19-cell canary mean; whether the 28/160 upper-tail saturation seeds reflect ordinary stochastic tail behavior, founder/regime structure, or a mechanism defect; why the symmetric C1 contrast has so many exact ties; any epidemiological mechanism claim beyond the explicitly realized witness controls; and any Regime 2 design choice requiring theta selection, target fitting, or sealed-anchor access.

## Open questions affecting Iteration 1.2 / Regime 2 readiness

1. **No execution blocker was measured.** The production campaign is structurally valid and complete. This does not itself authorize Regime 2.
2. **Subclinical predicate choice is decision-grade within this exploratory contract.** `clinical_only` substantially lowers passenger and especially crew Day-31 T4 shares relative to `legacy`; whether that observation predicate is the correct Regime 2 contract is a scientific/design decision, not something this execution leg may tune.
3. **The symmetric C1 disembarkation contrast is unresolved, not null.** The two primary tests are inconclusive with only 70 and 28 nonzero sign deltas out of 86 founder pairs; exact ties dominate `during_passenger`. A future powered design must be frozen before execution rather than post-hoc tuning.
4. **Founder and zero-infection denominators are material.** Only 86/160 seeds are founders in each block, and the same 8/160 seeds are zero-acquisition outcomes in every block. Regime 2 power calculations must use these measured denominators, not nominal array sizes.
5. **Production saturation tails are heavier than the first-20 canary suggested.** The frozen median gate passes everywhere, but 28/160 production seeds exceed `0.25` pre-Day-16 in every block. That diagnostic was 1/20 in the canary. This is not a gate failure; whether it is stochastic tail structure or a defect hypothesis is unresolved and must not trigger post-hoc target fitting.
6. **Incubation truth is nearly complete but not literally complete.** There are 29 explicitly represented missing incubation values out of 542,013 infection-truth records. The canonical validator accepts the explicit representation, and resolved forward-edge coverage is complete; any stricter Regime 2 requirement must be frozen explicitly.
7. **Cost remains inferred, not metered.** Spot/on-demand figures are inside estimate ranges but exclude whole-instance idle/ramp and non-compute charges. A future cost-sensitive campaign needs metered billing or instance-level telemetry if exact cost matters.

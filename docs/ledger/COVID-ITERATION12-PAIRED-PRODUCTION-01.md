# COVID-ITERATION12-PAIRED-PRODUCTION-01
**Date:** 2026-12-31
**Commit:** 43f262228ab25e9acfb138c4489f42ce3b08962e
**Pathogens:** sars_cov2_resp
**Status:** measured
**Measured at:** a5a9e3063140be8d8ae49d8671769ff1c839a888

Measured owner-authorized full production execution of `covid_iteration12_paired_exploratory_v1`: four blocks × 160 CRN-paired seeds = 640 cells at reference theta `2320.0` and `840` one-hour epochs. This is exploratory diagnostic evidence only. It is not theta selection, a parameter fit, confirmatory validation, a *Greg Mortimer* execution, or a Regime 2 authorization. No `crusher_labs/`, `engines/`, `data/`, or campaign/runtime code files were edited in the execution leg.

## Verdict

**Production execution and canonical reduction pass structurally; the scientific result is mixed by frozen contrast.** All `640/640` AWS Batch children succeeded, all `640/640` expected artifacts are present and provenance-valid, canonical validation and readout are `valid=true` with `errors=[]`, and exactly `23/23` expected canary artifacts were verified as completion-marker reuse. Both subclinical-predicate primary tests are `large_consistent_attributed`; both symmetric-SOP/disembarkation primary tests are `inconclusive_not_proof_of_null`. No production-execution defect invalidating the campaign was measured. Regime 2 is not authorized by this entry.

## Frozen execution provenance

- Live preflight `origin/main`: clean `43f262228ab25e9acfb138c4489f42ce3b08962e`.
- Owner authorization verbatim: "move covid to production"; unlock confirmation verbatim: "merged".
- Immutable image: `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:ff50a709357e28c4c095bf97f1a61de493997b381b0160473eada21a498ffce9`.
- Engine/source SHA inside image: `a5a9e3063140be8d8ae49d8671769ff1c839a888`.
- Runtime tree SHA-256: `ff958877a6e4749758e13c735b91285c24ebaeecdb7b3d499c603dbea084b6e0`.
- Frozen design SHA-256: `7c43de5154c840dfb4b2585a4fc50d9c9f3b8cef98e968480bdb8cb080274d9d`.
- AWS account/region/queue/bucket/prefix: `994254241749` / `us-east-1` / `picard-campaign-queue` / `crusherbucket-994254241749-us-east-1-an` / `campaign/covid_iteration12_paired_exploratory_v1/`.

## Production execution

| block | array size | jobdef revision | parent AWS Batch job ID | final status |
|---|---:|---:|---|---|
| `subclin_legacy_empirical_t2320` | 160 | 6 | `4b194a07-7d16-4ec4-94e6-28db9f3b4a59` | SUCCEEDED 160/160 |
| `subclin_clinical_only_empirical_t2320` | 160 | 7 | `ed28ba4b-9b6c-4b27-9974-9bec1b591454` | SUCCEEDED 160/160 |
| `c1sym_disembark_off_end34_empirical_t2320` | 160 | 8 | `1c56cc8c-efb2-4deb-b9e0-c75ec8f735f6` | SUCCEEDED 160/160 |
| `c1sym_disembark_on_end34_empirical_t2320` | 160 | 9 | `e95fe9b7-cf28-4738-8bb0-70c50cac04a4` | SUCCEEDED 160/160 |

Failure classification is `640 ok`, zero final failed children, zero retries, zero Spot reclaims, zero OOM, zero timeouts, and zero other failures. First parent submission was `2026-12-31T12:13:54.880000Z`; last child stop was `2026-12-31T12:59:50.814000Z`, a measured end-to-end wall clock of `45.932233` minutes. Exactly `617` cells newly executed for `76.901938` measured child-time cell-hours; `23` cells were verified reuse.

Completion-marker reuse was explicit, not inferred: the index-0 child in each noncanonical block and indexes `0`–`19` in `c1sym_disembark_on_end34_empirical_t2320` have CloudWatch `SKIP` lines naming the exact same keys, short production-child runtimes, pre-existing same-key S3 objects, canonical pins, and artifact Batch provenance matching the original operational/scientific canary job IDs. No unexplained skip occurred in the other `617` children; all newly executed children have `WROTE` and `UPLOADED` evidence.

Machine evidence of record:

- `campaigns/covid/iteration12_paired_exploratory_v1/receipts/production_preflight_authorization.json`
- `campaigns/covid/iteration12_paired_exploratory_v1/receipts/production_execution_manifest.json`
- `campaigns/covid/iteration12_paired_exploratory_v1/receipts/full_production_validation.json`
- `campaigns/covid/iteration12_paired_exploratory_v1/receipts/full_production_readout.json`
- `campaigns/covid/iteration12_paired_exploratory_v1/receipts/full_production_readout.md`
- `campaigns/covid/iteration12_paired_exploratory_v1/receipts/production_failure_classification.json`
- `campaigns/covid/iteration12_paired_exploratory_v1/receipts/production_artifact_lineage.json`
- `campaigns/covid/iteration12_paired_exploratory_v1/receipts/production_completion_marker_reuse.json`
- `campaigns/covid/iteration12_paired_exploratory_v1/receipts/production_scientific_integrity_summary.json`
- `docs/covid/covid_iteration12_paired_exploratory_v1_production_readout.md`

## Contract, witness, and saturation measurements

Canonical validation reports `valid=true`, `errors=[]`, `640/640` production cells validated, exact pins, exact frozen cohort identity, canonical nondegeneracy, full 840-epoch duration evidence, and the frozen first-20 saturation gate passing at cohort median `0.143761789275128 <= 0.25`.

Across raw production artifacts, measured realization is `640/640` for exact unique frozen seeds/CRN pairing, Kagoshima verification, 80/80 ashore-aboard balance per block, empirical occupancy mode/profile, active rhythm, active caregiver, correct subclinical predicate, correct SOP-017-DEDDEPT end day, correct disembarkation request/armed state, initial Day-0 berthing capture, initial/end berthing namespaces, passive-tree/`infections_total` row agreement, and specimen-log/observation-provenance census agreement. Initial/end berthing separation is explicit; end-of-run crew mean cabin size moves from initial median `1.71875` to `1.715927750410509` in both end-day-34 C1 blocks with active end-of-run crew berthing in `160/160` cells, while passenger median remains `1.9985007496251874`.

Infection truth contains `542,013` records, `541,984` with incubation values and `29` explicitly counted missing values (`0.999946495748257` coverage). Each cell has exactly one more truth record than `infections_total`, consistent with the frozen contract under which truth includes the explicit import and `infections_total` excludes it. Campaign specimen and observation-provenance row counts are both `2,490,378` and match in `640/640` cells.

Production-wide saturation is diagnostic only: in each block the pre-Day-16 attack-rate median is `0.17178658043654002`, maximum `0.3185125303152789`, and upper-tail count above `0.25` is `28/160` on the same seeds. This does not fail the frozen cohort-median gate, but it is materially heavier than the `1/20` diagnostic tail in the first-20 canary.

## Primary frozen attribution

| primary test | n pairs | n nonzero | median delta [95% CI] | Holm p | status |
|---|---:|---:|---|---:|---|
| `subclin_passenger_day31_t4_sign` | 86 | 86 | `-0.058316 [-0.065175, -0.052537]` | `2.901853e-22` | `large_consistent_attributed` |
| `subclin_crew_day31_t4_sign` | 86 | 86 | `-0.338044 [-0.346247, -0.324167]` | `1.033976e-25` | `large_consistent_attributed` |
| `c1sym_before_share_sign` | 86 | 70 | `0 [0, 0.000823]` | `1.0` | `inconclusive_not_proof_of_null` |
| `c1sym_during_passenger_sign` | 86 | 28 | `0 [0, 0]` | `1.0` | `inconclusive_not_proof_of_null` |

Every block has `160/160` cells, `86` founders, and the same `8` zero-acquisition seeds (`20610117, 20610121, 20610150, 20610169, 20610194, 20610224, 20610243, 20610255`). Founder-pair denominators therefore satisfy the frozen minimum but are materially below the nominal 160 planned pairs. Exact-zero deltas are ties under the frozen contract; the C1 results are inconclusive rather than evidence of no effect.

## Timing, cost, and ETA accuracy

Pre-submission remaining-compute inference was `71.541` cell-hours with a `33.5`-minute ideal floor at 128 estimated effective cells and a practical ETA of roughly `35–70` minutes. Measured newly executed compute was `76.901938` cell-hours (`+5.360938` / `+7.4935%`), mean newly executed cell duration `448.6985` s versus the 19-cell canary mean `417.419` s, and measured wall clock `45.932233` minutes, inside the practical ETA. Measured average effective parallelism was `100.455` newly executed cells, below the planning estimate of 128.

AWS-metered cost was unavailable. Price-model inference from measured child-time and IMDS-observed instance types gives `$2.928079` Spot-average and `$6.924658` on-demand-equivalent, inside the pre-submission `$2.49–$4.20` and `$6.08–$7.34` remaining-cell estimate ranges. These are not invoice measurements and exclude whole-instance ramp/idle time, EBS, Batch control-plane operations, downstream reduction/readout compute, and data transfer.

## Governance boundaries

No theta selection or target fitting occurred. `covid.H5`, `covid.T3`, `GM-BLIND-VAL-02`, the Isakbaeva Day-5 cabinmate OR, and `docs/norovirus/c5_confirmatory_n20_run_summary.csv` were not accessed or scored. No norovirus submission or file edit, additional exploratory array, `crusher_labs/config.yaml` modification, engine/campaign-code repair, GUI test, or merge occurred.

## Interpretation and open questions

Measured facts are the Batch states, artifact census/lineage, validation/readout receipts, witness counts, exact paired tests, timings, and child-time cell-hours above. Dollar costs are inference from the frozen price model, not metering. Explanations for the production runtime inflation, the 28/160 saturation upper tail, and the high exact-tie rate in the C1 contrast are hypotheses, not measurements.

Open questions affecting Iteration 1.2/Regime 2 readiness:

1. whether `clinical_only` is the desired Regime 2 observation predicate, given its large measured downward effect on passenger and crew Day-31 T4 relative to `legacy`;
2. how to design a frozen, adequately resolving C1/disembarkation contrast, because the present symmetric end-day-34 test is inconclusive and tie-dominated rather than null-proof;
3. how Regime 2 power should account for the measured 86/160 founder rate, 8/160 zero-acquisition seeds, and reduced nonzero sign denominators;
4. whether the production 28/160 pre-Day-16 upper-tail frequency is ordinary stochastic tail structure or a defect hypothesis requiring a separately frozen diagnostic;
5. whether the 29 explicitly represented missing incubation values are acceptable for the next contract or require a stricter frozen coverage requirement;
6. whether exact rather than price-model-inferred cost measurement is required for the next production-scale fan-out.

The single next decision is human adjudication of the Iteration 1.2 exploratory evidence and design of any Regime 2 leg. This entry does not select theta, promote constants, open the sealed holdout, or authorize further AWS execution.

### AWS Billing Verification Note (ADV-157)

- **Metered invoice status:** `estimate_not_metered_cost: true` (Cost Explorer query not executed in-band; dollar figures above/below are price-model references, not AWS invoices).
- **AWS Cost Explorer query command (account `994254241749`, region `us-east-1`, S3 prefix `campaign/covid_iteration12_paired_exploratory_v1/`):**
```bash
aws ce get-cost-and-usage \
  --time-period Start=2026-12-31,End=2027-01-01 \
  --granularity DAILY \
  --metrics UnblendedCost BlendedCost UsageQuantity \
  --filter '{"And":[{"Dimensions":{"Key":"REGION","Values":["us-east-1"]}},{"Dimensions":{"Key":"SERVICE","Values":["Amazon Elastic Compute Cloud - Compute","AWS Batch","Amazon Simple Storage Service"]}}]}' \
  --group-by Type=DIMENSION,Key=SERVICE Type=DIMENSION,Key=USAGE_TYPE
```

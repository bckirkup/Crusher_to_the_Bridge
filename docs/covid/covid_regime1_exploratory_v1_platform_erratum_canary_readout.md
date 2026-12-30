# `covid_regime1_exploratory_v1` — post-erratum operational and scientific canary readout

**Status: measured fresh post-erratum pre-production canary; both canonical receipts valid; production fan-out remains unauthorized.** This readout records only the bounded fresh canary sequence after the Diamond Princess platform-declaration erratum and PR #1644 image re-pin. The legacy prefix and legacy receipts remain forensic-only and were not reused. No production array was submitted.

## Frozen execution identity and preflight measurements

Measured preflight facts:

- live `origin/main` immediately before both submissions: clean at `dbc29618ee07b5ba17cefbc398b77d53071a97fb`;
- `scripts/campaign describe covid/regime1_exploratory_v1`: 12 blocks, 1,200 production cells, 840 epochs;
- representative digest-only dry-runs passed the launch gate for `c3_bridge_empirical_t2320`, `c1_disembark_on_t2320`, and `c2_vent_oa02_balc4_t2320`; rendered scalar arguments matched the frozen coordinates;
- rendered image reference was `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:130ebdbb7157ab452c010f81a0154a3b8022cff81bdffa284f85b3a2224ee657` — digest-only, no bare tag;
- rendered S3 prefix was the fresh post-erratum prefix, never the legacy prefix;
- fresh prefix object count before the operational canary was zero;
- AWS identity was an assumed-role ARN for `picard-deploy-role` in account `994254241749`.

Pinned execution identity required by the campaign and realized in every validated artifact:

|||
|---|---|
| image digest | `sha256:130ebdbb7157ab452c010f81a0154a3b8022cff81bdffa284f85b3a2224ee657` |
| engine/source SHA inside image | `88b72891d18595e7b36b47d77216253af6f25504` |
| runtime tree SHA | `b673b665306051d50947fbd2c998d4456729d1807dbc2c161f29d483956f5415` |
| queue | `picard-campaign-queue` |
| fresh S3 prefix | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_regime1_exploratory_v1_platform_erratum_20261230/` |
| canonical block | `c3_bridge_empirical_t2320` |
| canonical cohort | first 20 seeds, `20600101`–`20600120` |
| frozen design SHA-256 | `61a3918b3b7890c1502c3c746df90cec882fbbe684de2f6b5ba12f3775dc2c90` |

## Batch execution and failure classification

Operational canary:

- job `65758dad-9387-494f-8073-080c76c509e9`, jobdef `picard-covid-regime1-exploratory-v1:3`;
- submitted `2026-12-30T17:02:35.220Z`, started `2026-12-30T17:04:56.003Z`, terminal success `2026-12-30T17:11:19.426Z`;
- one attempt, exit 0, duration 383.423 s; classification `1 ok`, zero Spot reclaim, zero OOM, zero timeout, zero other;
- wrote seed `20600101` under the fresh prefix.

Scientific canary:

- parent array job `e38d55d1-bd5b-48d4-9dc0-ed04b7c99b15`, jobdef `picard-covid-regime1-exploratory-v1:4`, array size exactly 20;
- submitted `2026-12-30T17:14:34.512Z`; last child stopped `2026-12-30T17:33:50.261Z` (1,155.749 s submit-to-last-stop including Spot capacity startup);
- all 20 children terminal `SUCCEEDED`; failure classification `20 ok`, zero Spot reclaim, zero OOM, zero timeout, zero other;
- exact child ids are `e38d55d1-bd5b-48d4-9dc0-ed04b7c99b15:0` through `e38d55d1-bd5b-48d4-9dc0-ed04b7c99b15:19`, where the child index is the zero-based seed offset (`:0` = seed `20600101`, `:19` = seed `20600120`);
- child `:0` completed in 0.983 s because the operational canary had already uploaded the fresh-prefix completion marker for the same exact cell; its evidence artifact is the operational execution under the same pinned image. Children `:1` through `:19` executed fresh cells.

Exact per-child metadata, log streams, attempts, object keys, and timing are committed in `campaigns/covid/regime1_exploratory_v1/receipts/batch_execution_manifest_platform_erratum_20261230.json`.

Artifact keys are exactly

```text
campaign/covid_regime1_exploratory_v1_platform_erratum_20261230/c3_bridge_empirical_t2320/cell_c3_bridge_empirical_t2320_<seed>.json
```

for seeds `20600101` through `20600120`. The 20 objects total 165,299,230 bytes. No artifact was read from or written to the legacy prefix.

## Canonical validator receipts

Operational receipt (`campaigns/covid/regime1_exploratory_v1/receipts/operational_canary_validation_platform_erratum_20261230.json`):

- `valid=true`, `errors=[]`, `cells_present=1`;
- full-duration execution: `num_epochs=840`, `epoch_duration_hours=1.0`, duration 35.0 days;
- pre-Day-16 attack-rate proxy `373/3711 = 0.1005119914`, below the frozen cohort ceiling `0.25`;
- canonical scalar args hash, image digest, engine source SHA, runtime tree SHA, Batch job id, queue, fresh prefix, and output contract all matched.

Scientific receipt (`campaigns/covid/regime1_exploratory_v1/receipts/scientific_canary_validation_platform_erratum_20261230.json`):

- `valid=true`, `errors=[]`, `cells_present=20`;
- exactly the frozen first-20 cohort, with no missing, invalid, duplicate, or extra valid cells;
- `canary_cells_validated=20`, `canary_nondegenerate=true`;
- duration evidence complete: `20/20` cells at 840 one-hour epochs (35.0 days);
- saturation evidence complete: `20/20` cells carried the pre-Day-16 proxy;
- cohort median pre-Day-16 attack-rate proxy `0.1542710859606575 <= 0.25`, so the repaired cohort-median gate passes;
- diagnostics only: maximum `0.2783616275936405`, upper-tail count `2`, upper-tail seeds `[20600112, 20600117]`.

## Scientific canary measurements

Measured cohort distribution:

|| min | median | mean | max |
|---|---:|---:|---:|---:|
| pre-Day-16 attack-rate proxy | 0.000269 | 0.154271 | 0.146888 | 0.278362 |
| total infections | 1 | 885.0 | 801.0 | 1287 |
| aboard-window acquisitions | 1 | 12.5 | 12.9 | 31 |

Upper-tail diagnostic cells:

| seed | pre-Day-16 proxy | total infections |
|---:|---:|---:|
| `20600112` | 0.2743195904 | 1287 |
| `20600117` | 0.2783616276 | 1261 |

Artifact inspection and witness realization were uniform across `20/20` cells unless stated otherwise:

- realized platform evidence was `diamond_princess` on `20/20` cells through `exposure_cap_status.platform_id`;
- occupancy resolved as `empirical_dp_variable` with profile `dp_mean_matched_rank_stratified_v1`; passenger mean cabin size ranged 1.980684–2.009043 and crew mean cabin size 1.710311–1.738769;
- age-gated rhythm active (`13` age-gated events, `14` adult-only zones);
- CAREGIVER-01 active (`mode=on`, tending enabled for `sars_cov2_resp`);
- emission controls resolved exactly at `puhach_viable_exponent=0.2403` and `within_host_correlation=0.5`;
- syndromic/PCR controls resolved exactly at `subclinical_predicate_mode=legacy`, `pcr_sensitivity_mode=ct_coupled_probit`, `pcr_ct_coupled=true`;
- Kagoshima port-call override configured and Day-3 stratum verified on `20/20` cells;
- C3 inherited common-mode ventilation as designed: no global outdoor-air override and realized balcony exchange `4.0 ACH`;
- common-mode early disembarkation milestones were configured on days `{16,25,28}`; as designed for C3, the Feb 19–21 Day-30/31/32 wave was not configured;
- canonical entrypoint args hash matched on `20/20` cells: `0d96ad8123458104a743420b3823acd999e6fd01bd986a47f6eb2bda930e0acb`;
- instance realization across evidence artifacts: 11 cells on `c7i.4xlarge`, 6 on `c7i.12xlarge`, and 3 on `c7a.4xlarge`.

The full per-cell witness/provenance table is committed in `campaigns/covid/regime1_exploratory_v1/receipts/scientific_cohort_summary_platform_erratum_20261230.json`.

## Wall clock and full-sweep estimate

Measured wall-clock facts:

- operational successful attempt: 383.423 s;
- 19 fresh scientific executions: min 267.156 s, median 428.840 s, mean 434.874 s, max 524.075 s;
- scientific array submit-to-last-child-stop: 1,155.749 s including capacity startup and the index-0 completion-marker skip.

Inference/estimate, not a measurement: using the 434.874 s mean, the full 1,200-cell sweep is 144.958 cell-hours. At the estimated maximum effective concurrency of 128 memory-binpacked cells, the ideal compute floor is 67.9 minutes. A practical planning ETA is roughly 80–120 minutes after allowing for the measured cold-start overhead, per-array orchestration, whole-instance underutilization, and possible Spot retries; that range is not a guaranteed bound. Using the committed third-party pricing snapshot retrieved at `2026-12-30T17:47:43Z`, ideal compute cost is approximately **$5.07–$8.57 at Spot-average prices** or **$12.32–$14.88 at on-demand-equivalent prices**, before retry/underutilization overhead. Projected raw artifacts are about 9.24 GiB, or about **$0.212/month** in S3 Standard at $0.023/GiB-month. These are planning estimates, not AWS-metered costs.

## Decision boundary, defects, and unresolved interpretation

Measured execution/provenance defects: **none**. The exact post-erratum image executed under Batch, artifacts were nondegenerate and full-duration, realized platform evidence was `diamond_princess`, scalar controls and witnesses resolved, output contracts were present, and failure classification showed zero Spot reclaim, OOM, timeout, or other failure in the fresh sequence.

Measured pre-production blocker: **none in this bounded canary sequence**. The scientific receipt satisfies the canonical technical receipt contract. It does not by itself authorize production fan-out: `execution_lock.production_fanout_authorized` remains `false`, and the human production decision remains a separate gate.

Hypotheses/not measured here: the meaning of the upper-tail pre-Day-16 seeds (`20600112`, `20600117`) for production-scale regime behavior is unresolved. They are diagnostics under the frozen estimator contract, not cohort-gate failures. This canary does not establish whether their upper-tail attack rates reflect stochastic tail behavior, regime structure, founder/seed structure, or an engine defect.

Non-goals held: no production/non-canary array submission, no full sweep, no sealed/holdout anchor access, no target fitting, no `crusher_labs/config.yaml` modification, no engine/campaign-code change, no merge.

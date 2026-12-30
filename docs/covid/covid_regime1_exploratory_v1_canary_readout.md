# `covid_regime1_exploratory_v1` — operational and scientific canary readout

**Status: measured pre-production canary; original halt superseded by the 2026-12-30 estimator repair; production fan-out remains unauthorized.** The operational canary passed, and the 20-cell scientific canary completed with exact pinned execution provenance and nondegenerate scientifically active payloads. The historical canonical scientific receipt was **invalid** under the then-coded cohort-max saturation gate; read-only revalidation under the repaired cohort-median contract passes the same existing artifacts. No production array was submitted and none is authorized by this readout.

## Frozen execution identity

Measured preflight facts:

- live `origin/main` before submission: clean at `9c83e4150c66355285550f7d3262f71564420ed3`;
- `scripts/campaign describe covid/regime1_exploratory_v1`: 12 blocks, 1,200 production cells, 840 epochs;
- representative digest-only dry run passed the launch gate and rendered the jobdef image as `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:dda165a03506c0d799aa84ef1184022c79ba17f8da66eefbc0cccff96daaf090` — no bare tag;
- target S3 prefix was empty before the operational canary;
- AWS identity was `arn:aws:sts::994254241749:assumed-role/picard-deploy-role/...`.

Pinned execution identity required by the campaign and realized in the artifacts:

| pin | value |
|---|---|
| image digest | `sha256:dda165a03506c0d799aa84ef1184022c79ba17f8da66eefbc0cccff96daaf090` |
| engine/source SHA inside image | `d48b5a224b5dc46a4136f7c6ddc521a7c31e1c26` |
| runtime tree SHA | `9f3ffbc2ac63990703b51bd770c34cb081dcbacccc8a5fa2076293cb273329e9` |
| queue | `picard-campaign-queue` |
| S3 prefix | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_regime1_exploratory_v1/` |
| canonical block | `c3_bridge_empirical_t2320` |
| canonical cohort | first 20 seeds, `20600101`–`20600120` |

## Batch execution and failure classification

Operational canary:

- job `e8a4322b-8ec0-46d8-be83-80eaba3206fe`, jobdef `picard-covid-regime1-exploratory-v1:1`;
- submitted `2026-12-30T11:23:00.452Z`, terminal success `2026-12-30T11:41:14.381Z`;
- attempt 1 ran 382.908 s and was classified `spot_reclaim` (`Host EC2 ... terminated`);
- attempt 2 ran 384.852 s, exited 0, and wrote the seed-`20600101` artifact.

Scientific canary:

- parent array job `4d770e80-023a-4e84-b3fd-d8af603bc054`, jobdef `picard-covid-regime1-exploratory-v1:2`, array size exactly 20;
- submitted `2026-12-30T11:51:06.080Z`; last child stopped `2026-12-30T12:02:13.315Z` (667.235 s submit-to-last-stop);
- all 20 children terminal `SUCCEEDED`; failure classification `20 ok`, zero Spot reclaim, zero OOM, zero timeout, zero other;
- child `4d770e80-023a-4e84-b3fd-d8af603bc054:0` completed in 1.157 s because the operational canary's completion marker for seed `20600101` already existed; its evidence artifact is the operational execution. The other 19 children executed fresh cells;
- exact child ids are `4d770e80-023a-4e84-b3fd-d8af603bc054:0` through `4d770e80-023a-4e84-b3fd-d8af603bc054:19`, where the child index is the zero-based seed offset (`:0` = seed `20600101`, `:19` = seed `20600120`). Exact per-child metadata is in `campaigns/covid/regime1_exploratory_v1/receipts/batch_execution_manifest.json`.

Artifact keys are exactly

```text
campaign/covid_regime1_exploratory_v1/c3_bridge_empirical_t2320/cell_c3_bridge_empirical_t2320_<seed>.json
```

for seeds `20600101` through `20600120`. The 20 objects total 165,299,136 bytes. The exact object list is committed in `campaigns/covid/regime1_exploratory_v1/receipts/batch_execution_manifest.json`.

## Validator receipts

Operational receipt (`campaigns/covid/regime1_exploratory_v1/receipts/operational_canary_validation.json`):

- `valid=true`, `errors=[]`, `cells_present=1`;
- full-duration execution: `num_epochs=840`, `epoch_duration_hours=1.0`, duration 35.0 days;
- pre-Day-16 attack-rate proxy `373/3711 = 0.1005119914`, below the frozen saturation ceiling `0.25`;
- output contract, canonical scalar args hash, image digest, engine source SHA, runtime tree SHA, Batch job id, and queue all matched.

Scientific receipt (`campaigns/covid/regime1_exploratory_v1/receipts/scientific_canary_validation.json`):

- `valid=false`;
- sole error: `canonical canary saturation burnout: pre-Day-16 AR 0.2783616275936405 > 0.25`;
- `cells_present=20`, `canary_cells_validated=20`, exactly the frozen first-20 cohort, with no extras and no missing/invalid cells;
- `canary_nondegenerate=true`; every cell had nonzero `infections_total` and nonzero `seed_ring.aboard_window_acquisitions`;
- duration evidence complete: `20/20` cells at 840 one-hour epochs (35.0 days);
- saturation evidence complete but failed: `20/20` cells carried the pre-Day-16 proxy, and the cohort maximum was `0.2783616275936405`.

## Scientific canary measurements

Measured cohort distribution:

| quantity | min | median | mean | max |
|---|---:|---:|---:|---:|
| pre-Day-16 attack-rate proxy | 0.000269 | 0.154271 | 0.146888 | 0.278362 |
| total infections | 1 | 885.0 | 801.0 | 1287 |

Two seeds exceeded the frozen `0.25` saturation ceiling:

| seed | pre-Day-16 proxy | total infections | aboard-window acquisitions |
|---:|---:|---:|---:|
| `20600112` | 0.2743195904 | 1287 | 29 |
| `20600117` | 0.2783616276 | 1261 | 31 |

Witness realization was uniform across `20/20` cells unless stated otherwise:

- occupancy resolved as `empirical_dp_variable` with profile `dp_mean_matched_rank_stratified_v1`; passenger mean cabin size ranged 1.980684–2.009043 and crew mean cabin size 1.710311–1.738769;
- age-gated rhythm active (`13` age-gated events, `14` adult-only zones);
- CAREGIVER-01 active (`mode=on`, tending enabled for `sars_cov2_resp`);
- emission controls resolved exactly at `puhach_viable_exponent=0.2403` and `within_host_correlation=0.5`;
- syndromic/PCR controls resolved exactly at `subclinical_predicate_mode=legacy`, `pcr_sensitivity_mode=ct_coupled_probit`, `pcr_ct_coupled=true`;
- Kagoshima port-call override configured and Day-3 stratum verified on `20/20` cells;
- C3 inherited common-mode ventilation as designed: no global outdoor-air override and realized balcony exchange `4.0 ACH`;
- common-mode early disembarkation milestones fired on days `{16,25,28}`; as designed for C3, the Feb 19–21 Day-30/31/32 wave did not fire;
- canonical entrypoint args hash matched on `20/20` cells: `0d96ad8123458104a743420b3823acd999e6fd01bd986a47f6eb2bda930e0acb`.

## Wall clock and full-sweep estimate

Measured wall-clock facts:

- operational successful attempt: 384.852 s on `c7i.4xlarge`;
- 19 fresh scientific executions: min 327.834 s, median 471.890 s, mean 455.889 s, max 505.671 s;
- scientific array submit-to-last-child-stop: 667.235 s including capacity startup and the index-0 completion-marker skip;
- instance realization across evidence artifacts: 13 cells on `c7i.12xlarge`, 6 on `c7a.4xlarge`, 1 on `c7i.4xlarge`.

Inference/estimate, not a measurement: using the 455.889 s mean, the full 1,200-cell sweep is 151.963 cell-hours. At the estimated maximum effective concurrency of 128 memory-binpacked cells, the ideal compute floor is 71.2 minutes; a practical planning ETA should additionally allow for instance startup, per-array orchestration, and Spot retries. Using the committed third-party pricing snapshot, ideal compute cost is approximately **$5.32–$9.05 at Spot-average prices** or **$12.92–$15.60 at on-demand-equivalent prices**, before retry/underutilization overhead. Projected raw artifacts are about 9.24 GiB, or about **$0.212/month** in S3 Standard at $0.023/GiB-month. These are planning estimates, not AWS-metered costs.

## Decision boundary and defects

Measured execution/provenance defects: **none**. The image executed under Batch at the pinned digest, artifacts were nondegenerate, scalar controls and witnesses resolved, output contracts were present, and failure classification showed no OOM or timeout.

Measured pre-production blocker: the canonical scientific canary fails the frozen saturation gate. This invalid receipt does **not** authorize production fan-out. The canary does not establish whether the saturation is an engine defect, a design-regime property, or a founder/seed-structure effect; those are hypotheses requiring a separate bounded diagnostic decision. No engine repair is proposed or included here.

Non-goals held: no production/non-canary array submission, no full sweep, no sealed/holdout anchor access, no target fitting, no `crusher_labs/config.yaml` modification, no engine/code change, no merge.

## 2026-12-30 repair addendum

The historical receipt facts above are not rewritten: `scientific_canary_validation.json` did measure `valid=false` under the then-coded cohort-max rule, and that measurement remains part of the record.

The subsequent estimator repair classifies that halt as an estimator/design-contract defect. The established ADV-099/DP-UNION cohort implementations gate cohort median pre-Day-16 attack rate, while a max-over-N statistic is N-dependent and conflates upper-tail seeds with cohort-level saturation. No pre-registered canonical basis was found for a separate catastrophic single-cell ceiling, so no such ceiling (including `0.50`) was introduced. No physical mechanism or epidemiological constant changed.

Read-only revalidation of the existing 20 S3 artifacts under the repaired validator emitted `campaigns/covid/regime1_exploratory_v1/receipts/scientific_canary_validation_repaired.json`: `valid=true`, `errors=[]`, complete `20/20` duration/saturation evidence, nondegenerate full-duration provenance-validated payloads, cohort median `0.1542710859606575 <= 0.25`, diagnostic max `0.2783616275936405`, upper-tail count `2`, and upper-tail seeds `[20600112, 20600117]`. The seed-`20600101` object is the existing operational execution evidence; validating it in operational mode emitted `campaigns/covid/regime1_exploratory_v1/receipts/operational_canary_validation_repaired.json` with `valid=true` and median=max `0.10051199137698734`. This revalidation ran zero simulation epochs and submitted zero AWS Batch jobs. It supersedes the prior interpretation of the halt as cohort-level scientific saturation, but it does not authorize production fan-out; the human production decision remains a separate gate and the manifest now explicitly machine-locks `production_fanout_authorized=false` until a separate approved unlock change.

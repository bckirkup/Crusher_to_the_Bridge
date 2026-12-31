# `covid_iteration12_paired_exploratory_v1` — operational and scientific canary readout

**Status: measured pre-production canary; all canonical receipts valid; production fan-out remains unauthorized.** This readout records only the bounded Iteration 1.2 canary sequence after PR #1653 declared the campaign and PR #1655 pinned its immutable image. No production array was submitted.

## Frozen execution identity and preflight measurements

Measured preflight facts:

- live `origin/main` immediately before submission: clean at `e8eef20cb7ec04e70fa848d232f5361383a55eb6`;
- post-pin main delta in runtime-relevant campaign paths was only the intended `campaign.json` pin-metadata update; no engine/runtime lineage invalidation was measured;
- `scripts/campaign describe covid/iteration12_paired_exploratory_v1`: 4 blocks, 640 production cells, 840 epochs;
- digest-only dry-run rendering passed the launch gate, rendered scalar arguments matching the frozen coordinates, and used no bare tag;
- artifact prefix object count before the operational canaries was zero;
- AWS identity was an assumed-role ARN for `picard-deploy-role` in account `994254241749`;
- `execution_lock.production_fanout_authorized` was and remains `false`.

Pinned execution identity required by the campaign and realized in every validated artifact:

| field | value |
|---|---|
| image digest | `sha256:ff50a709357e28c4c095bf97f1a61de493997b381b0160473eada21a498ffce9` |
| engine/source SHA inside image | `a5a9e3063140be8d8ae49d8671769ff1c839a888` |
| runtime tree SHA | `ff958877a6e4749758e13c735b91285c24ebaeecdb7b3d499c603dbea084b6e0` |
| frozen design SHA-256 | `7c43de5154c840dfb4b2585a4fc50d9c9f3b8cef98e968480bdb8cb080274d9d` |
| queue | `picard-campaign-queue` |
| S3 prefix | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_iteration12_paired_exploratory_v1/` |
| canonical block | `c1sym_disembark_on_end34_empirical_t2320` |
| canonical cohort | first 20 seeds, `20610101`–`20610120` |

## Batch execution and failure classification

Operational canaries, all index 0 / seed `20610101`:

| Block | Jobdef revision | AWS Batch job ID | Duration s | Final status |
|---|---:|---|---:|---|
| `subclin_legacy_empirical_t2320` | 1 | `313cfb72-e32f-42fe-889d-b8cd0ec17d70` | 406.439 | SUCCEEDED |
| `subclin_clinical_only_empirical_t2320` | 2 | `f3125e9d-8155-4c2a-9342-a9ba47e7db39` | 411.421 | SUCCEEDED |
| `c1sym_disembark_off_end34_empirical_t2320` | 3 | `347ecacf-6a5b-4bb2-afaa-a934d72b6621` | 421.192 | SUCCEEDED |
| `c1sym_disembark_on_end34_empirical_t2320` | 4 | `192157bd-a363-4295-9125-101cd6b3dede` | 404.796 | SUCCEEDED |

The four operational jobs each succeeded in one attempt. Classification: `4 ok`, zero retries, zero Spot reclaim, zero OOM, zero timeout, zero other failure.

Scientific canary:

- parent array job `4c26699e-04c2-462d-b660-1305a00a1216`, jobdef `picard-covid-iteration12-paired-exploratory-v1:5`, array size exactly 20;
- exact child IDs are `4c26699e-04c2-462d-b660-1305a00a1216:0` through `4c26699e-04c2-462d-b660-1305a00a1216:19`, where child index is the zero-based seed offset (`:0` = seed `20610101`, `:19` = seed `20610120`);
- submitted `2026-12-31T03:48:42.318Z`; last child stopped `2026-12-31T03:57:34.443Z` (`532.125` s submit-to-last-stop);
- all 20 children terminal `SUCCEEDED`; failure classification `20 ok`, zero retries, zero Spot reclaim, zero OOM, zero timeout, zero other failure;
- child `:0` completed in `0.934` s through verified completion-marker reuse of the operational artifact; children `:1`–`:19` newly executed.

Exact per-child metadata, attempts, log streams, object keys, timing, and cost/ETA inputs are committed in `campaigns/covid/iteration12_paired_exploratory_v1/receipts/canary_execution_manifest.json`.

Artifact keys are exactly

```text
campaign/covid_iteration12_paired_exploratory_v1/<block>/cell_<block>_<seed>.json
```

under the declared prefix. The canary artifact census is exactly 23 objects totaling 189,187,089 bytes: one object in each operational-only block prefix, plus exactly 20 objects totaling 161,247,741 bytes in the scientific-canary block prefix.

## Completion-marker reuse evidence

The completion-marker reuse receipt is `campaigns/covid/iteration12_paired_exploratory_v1/receipts/completion_marker_reuse.json`. Measured evidence:

- CloudWatch for scientific child `:0` contains the same-key line `SKIP ...cell_c1sym_disembark_on_end34_empirical_t2320_20610101.json already uploaded` and no `WROTE`/`UPLOADED` line;
- the artifact's own Batch provenance is operational job `192157bd-a363-4295-9125-101cd6b3dede`, not scientific child `:0`;
- the downloaded scientific artifact SHA-256 exactly matches the downloaded operational artifact;
- the S3 object's LastModified time is `2026-12-31T03:44:10Z`, matching the operational completion window and preceding the scientific child start at `2026-12-31T03:49:19.350Z`;
- unexplained skips: zero.

This one reused artifact is evidence reuse, not newly executed compute. The 19 other scientific children executed fresh cells.

## Canonical validator receipts

Operational receipts:

- `subclin_legacy_empirical_t2320.validation.json`
- `subclin_clinical_only_empirical_t2320.validation.json`
- `c1sym_disembark_off_end34_empirical_t2320.validation.json`
- `c1sym_disembark_on_end34_empirical_t2320.validation.json`

Each reports `valid=true`, `errors=[]`, `cells_present=1`, `num_epochs=840`, `epoch_duration_hours=1.0`, duration 35.0 days, exact image/source/tree/queue/prefix provenance, exact canonical scalar args hash, and saturation pass. Because all four use the same CRN seed and pre-quarantine transmission background, each index-0 operational receipt reports pre-Day-16 attack-rate proxy `0.1778496362166532`.

Scientific receipt (`scientific_canary_validation.json`):

- `valid=true`, `errors=[]`, `cells_present=20`;
- exactly the frozen first-20 cohort, with no missing, invalid, duplicate, or extra valid cells;
- `canary_cells_validated=20`, `canary_nondegenerate=true`;
- duration evidence complete: `20/20` cells at 840 one-hour epochs (35.0 days);
- saturation evidence complete: `20/20` cells carried the pre-Day-16 proxy;
- cohort median pre-Day-16 attack-rate proxy `0.143761789275128 <= 0.25`, so the frozen cohort-median gate passes;
- diagnostics only: maximum `0.3185125303152789`, upper-tail count `1`, upper-tail seed `[20610103]`.

## Scientific canary measurements

Measured cohort distribution:

| metric | min | median | mean | max |
|---|---:|---:|---:|---:|
| pre-Day-16 attack-rate proxy | 0.000000 | 0.143762 | 0.135556 | 0.318513 |
| total infections | 0 | 834.0 | 755.15 | 1376 |
| aboard-window acquisitions | 0 | 6.5 | 9.35 | 42 |
| backward D0–15 GT mean days, nonzero cells | 3.664 | 3.911 | 3.963 | 4.639 |
| cohort-forward GT mean days, nonzero cells | 4.203 | 4.488 | 4.607 | 5.666 |

Seed `20610117` is a valid zero-infection/zero-acquisition cell under the frozen taxonomy, not an execution failure. Six of 20 cells meet the predeclared founder rule (`aboard_window_acquisitions >= 10`); this 20-cell canary is not the production founder-denominator measurement.

Artifact inspection and witness realization were uniform across `20/20` cells unless stated otherwise:

- exact image digest, engine source SHA, runtime tree SHA, design SHA, queue, and prefix matched the pins on `20/20` cells;
- canonical entrypoint args hash matched on `20/20` cells: `84e3544fa9ac0eb34e74a327cb6001e51ee3c276caef4b3ed8e01da8388a808a`;
- realized platform evidence was `diamond_princess` on `20/20` cells through `exposure_cap_status.platform_id`;
- occupancy resolved as `empirical_dp_variable` with profile `dp_mean_matched_rank_stratified_v1`; passenger mean cabin size ranged `1.980684`–`2.018168` and crew mean cabin size `1.704731`–`1.733002`;
- initial-Day-0 and end-of-run berthing witness namespaces were present on `20/20` cells and separated on `20/20` cells;
- age-gated rhythm was active with `13` age-gated events and `14` adult-only zones; CAREGIVER-01 was active (`mode=on`, tending enabled for `sars_cov2_resp`);
- emission controls resolved exactly at `puhach_viable_exponent=0.2403` and `within_host_correlation=0.5`;
- syndromic/PCR controls resolved exactly at `subclinical_predicate_mode=legacy`, `pcr_sensitivity_mode=ct_coupled_probit`, `pcr_ct_coupled=true`;
- common-mode balcony exchange realized `4.0 ACH` with no global outdoor-air override;
- Kagoshima stratification was exactly 10 ashore / 10 aboard and verified on `20/20` cells; all `20/20` cells carried `crn_paired=true` and seed/biology-seed identity;
- the canonical scientific block realized `dp_feb19_21_disembarkation=true`, `SOP-017-DEDDEPT end_day=34`, armed disembarkation, and milestone days `[16,25,28,30,31,32]` on `20/20` cells;
- compact infection truth was present and internally consistent on `20/20` cells: 15,123 infection records total, 15,122 with incubation values and one explicitly represented missing incubation value, with zero imputation;
- passive transmission-tree rows exactly equaled `infections_total` on `20/20` cells;
- backward ADV-138 and cohort-forward GT payloads were present and recomputed consistently by the canonical validator on `20/20` cells; generation-time means are defined only on the 19 nonzero-infection cells;
- instance realization across evidence artifacts: 13 cells on `c7i.4xlarge` and 7 on `c7a.4xlarge`.

Across the four operational index-0 artifacts, seed `20610101`, biology seed `20610101`, CRN identity, and Kagoshima stratum `ashore` were identical; the four blocks realized their distinct scalar coordinates (`legacy`/`clinical_only`, end day `30`/`34`, disembarkation off/on) exactly as frozen.

The full per-cell witness/provenance table is committed in `campaigns/covid/iteration12_paired_exploratory_v1/receipts/scientific_cohort_summary.json`.

## Wall clock and full-sweep estimate

Measured wall-clock facts:

- operational successful attempt durations: `404.796`–`421.192` s;
- 19 fresh scientific executions: min `315.174` s, median `433.313` s, mean `417.419` s, max `491.983` s;
- scientific array submit-to-last-child-stop: `532.125` s, including capacity startup and the index-0 completion-marker skip.

Inference/estimate, not a measurement: using the `417.419` s mean, the full 640-cell sweep is `74.208` cell-hours. At the estimated maximum effective concurrency of 128 memory-binpacked cells, the ideal compute floor is `34.8` minutes. A practical planning ETA is roughly `35–70` minutes after allowing for cold-start/orchestration, whole-instance underutilization, and possible Spot retries; that range is not a guaranteed bound. If the 23 measured canary artifacts are reused by completion markers in a later authorized production fan-out, the remaining estimate is `71.541` cell-hours and a `33.5`-minute ideal compute floor for 617 unmeasured cells.

Using the third-party pricing snapshot retrieved at `2026-12-31T04:03:20Z`, ideal full-sweep compute cost is approximately **$2.58–$4.36 at Spot-average prices** or **$6.31–$7.62 at on-demand-equivalent prices**, before retry/underutilization overhead. The remaining-cell estimates after expected canary reuse are **$2.49–$4.20 Spot-average** or **$6.08–$7.34 on-demand-equivalent**. Projected raw artifacts after 640 cells are about `4.809 GiB`, or about **$0.111/month** in S3 Standard at $0.023/GiB-month. These are planning estimates, not AWS-metered costs.

## Decision boundary, defects, and unresolved interpretation

Measured execution/provenance defects: **none**. The exact pinned image executed under Batch, artifacts were full-duration and canonically valid, scalar controls and witnesses resolved, output contracts were present, completion-marker reuse was explicit and limited to the duplicate index-0 scientific child, and failure classification showed zero Spot reclaim, OOM, timeout, retry, or other failure.

Measured pre-production blocker: **none in this bounded canary sequence**. The scientific receipt satisfies the canonical technical receipt contract. It does not by itself authorize production fan-out: `execution_lock.production_fanout_authorized` remains `false`, and the human production decision remains a separate gate.

Hypotheses/not measured here: the meaning of upper-tail seed `20610103` and zero-infection seed `20610117` for production-scale regime behavior is unresolved. They are diagnostics under the frozen contract, not execution failures. This canary does not establish whether upper-tail or zero-inflation frequency reflects stochastic tail behavior, regime structure, founder/seed structure, or an engine defect.

Non-goals held: no production/non-canary array submission, no full 640-cell fan-out, no additional exploratory arrays, no norovirus submission or file edit, no image build/push, no sealed/holdout anchor access, no target fitting, no `crusher_labs/config.yaml` modification, no engine/campaign-code change, no merge.

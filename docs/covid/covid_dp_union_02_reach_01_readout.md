# DP-UNION-02-REACH-01 — frozen campaign-reach attribution readout

> **Status:** measured. Exactly 15/15 authorized measurement cells succeeded, all artifact identities reconciled, all reach/specimen reconciliation identities passed, all cells landed in their frozen CPU strata, and the frozen readout classification is **`eligibility`**. This is descriptive shadow attribution of unchanged `union_niid` trajectories only; no intervention, comparator arm, mechanism implementation, theta selection, or contract scoring was run.

Machine-readable canonical readout: `docs/covid/dp_union_02_reach_01_readout.json`. Frozen design: `docs/covid/covid_dp_union_02_reach_01_design.md`. Execution ledger: `campaigns/covid/dp_union_02_reach_01/LEDGER.md`.

## Execution evidence

Measurement image `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:32073a3cf735f7853fd23e776c20d6e817fb506b610d908935da1b312ec46207`, in-image `ENGINE_GIT_SHA` `a183c59a956124c5bc2aca952955a51cdd7adb6d`. Prefix `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_reach_01/`. Ordered concatenated artifact checksum `661174967221a238476e78388477d32bb5f6ba80858cbedbb4b95c87b667ebcf`.

Validation passed on all three CPU families before arrays: all three reports were same-host sequential, exactly equal after stripping only `reach_provenance` and `execution_provenance`, schema-positive, reach-nonempty (18643 host-day rows), CPU-placement consistent, and about 2.2 MB instrumented, far below the 20 MiB gate. Validation jobs: c6i `b4a6bfde-d815-4ba3-a83c-7e3823ceb22a` revision 1; c7i `db4799be-e8de-42e6-8bac-4bd8356a12c3` revision 2; c7a `b098aaf6-5321-488e-a6ed-c20bc89d6d5b` revision 3.

| measurement array | parent job | children |
|---|---|---:|
| r0_c6i | `895997db-e05c-454c-9909-b3b99b841062` | 5/5 exit 0 |
| r1_c7i | `c9880a59-2fc1-4ad8-a586-c1ed15bc69f2` | 5/5 exit 0 |
| r2_c7a | `8a4be7f5-b652-478f-b3ff-5a9acd6c17da` | 5/5 exit 0 |

- `r0_c6i` children: `895997db-e05c-454c-9909-b3b99b841062:0`, `895997db-e05c-454c-9909-b3b99b841062:1`, `895997db-e05c-454c-9909-b3b99b841062:2`, `895997db-e05c-454c-9909-b3b99b841062:3`, `895997db-e05c-454c-9909-b3b99b841062:4`
- `r1_c7i` children: `c9880a59-2fc1-4ad8-a586-c1ed15bc69f2:0`, `c9880a59-2fc1-4ad8-a586-c1ed15bc69f2:1`, `c9880a59-2fc1-4ad8-a586-c1ed15bc69f2:2`, `c9880a59-2fc1-4ad8-a586-c1ed15bc69f2:3`, `c9880a59-2fc1-4ad8-a586-c1ed15bc69f2:4`
- `r2_c7a` children: `8a4be7f5-b652-478f-b3ff-5a9acd6c17da:0`, `8a4be7f5-b652-478f-b3ff-5a9acd6c17da:1`, `8a4be7f5-b652-478f-b3ff-5a9acd6c17da:2`, `8a4be7f5-b652-478f-b3ff-5a9acd6c17da:3`, `8a4be7f5-b652-478f-b3ff-5a9acd6c17da:4`

| replica | CPU family | pinned CE / queue | valid cells | measured CPU model |
|---:|---|---|---:|---|
| 0 | `c6i` | `picard-obsattrib-c6i-od` / `picard-obsattrib-c6i-queue` | 5/5 | `Intel(R) Xeon(R) Platinum 8375C CPU @ 2.90GHz` |
| 2 | `c7a` | `picard-obsattrib-c7a-od` / `picard-obsattrib-c7a-queue` | 5/5 | `AMD EPYC 9R14` |
| 1 | `c7i` | `picard-obsattrib-c7i-od` / `picard-obsattrib-c7i-queue` | 5/5 | `Intel(R) Xeon(R) Platinum 8488C` |

Canonical JSON after stripping execution provenance is bit-identical across the three CPU replicas for every seed: `true`. Bit identity is diagnostic only, not admissibility. Instance type was unavailable through IMDS; placement evidence is exact one-instance-type CE, exact queue, expected-family metadata, and CPU model.

## Direct waterfall reconciliation

Median replicate count per seed; the direct starved reconstruction exactly equalled the inherited OBS-ATTRIB residual in every valid cell (`direct_minus_obs_attrib_residual = 0`).

| seed | campaign positive | passive preempted | assay false negative | direct starved | direct minus OBS residual |
|---:|---:|---:|---:|---:|---:|
| 20200208 | 150 | 953 | 119 | 2186 | 0 |
| 20200213 | 176 | 1071 | 115 | 2040 | 0 |
| 20200302 | 145 | 944 | 129 | 2184 | 0 |
| 20200320 | 139 | 967 | 127 | 2189 | 0 |
| 20200321 | 141 | 924 | 139 | 2187 | 0 |

## Frozen primary endpoint

Unconditional no-overlap classes report counts and shares of all direct starved hosts. The three ladder states report first reported-opportunity counts and shares conditional on `reported_capacity_exposed`. `delta` is the frozen paired contrast `share(unreached_capacity_exhausted) - share(never_rostered)` within that exposed cohort.

| seed | starved total | no campaign-infected day | unreported only | never rostered | skipped after prior negative | unreached capacity exhausted | delta | seed direction |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 20200208 | 2186 | 0 (0.000) | 0 (0.000) | 1363 (0.624) | 34 (0.016) | 789 (0.361) | -0.263 | eligibility |
| 20200213 | 2040 | 0 (0.000) | 0 (0.000) | 1263 (0.619) | 28 (0.014) | 749 (0.367) | -0.252 | eligibility |
| 20200302 | 2184 | 0 (0.000) | 0 (0.000) | 1384 (0.634) | 40 (0.018) | 760 (0.348) | -0.286 | eligibility |
| 20200320 | 2189 | 0 (0.000) | 0 (0.000) | 1385 (0.633) | 41 (0.019) | 763 (0.349) | -0.284 | eligibility |
| 20200321 | 2187 | 0 (0.000) | 0 (0.000) | 1367 (0.625) | 36 (0.016) | 784 (0.358) | -0.267 | eligibility |

Every seed has a complete valid three-replica set, every replica votes `eligibility`, and the median per-seed replicate-median delta is `-0.26657521719250116`. Therefore the frozen overall classification is **`eligibility`**. Independently of the paired contrast, `never_rostered` is the largest unconditional first-opportunity category in 5/5 seeds.

## Secondary diagnostics

The machine readout carries the frozen secondary diagnostics per cell: full infected-host-day disposition shares over reported-capacity days; last- and any-opportunity distributions; unreported-gap sensitivity including and excluding flagged hosts; role, acquisition-day, roster-day, wave, age-band, and retest-channel counts/shares; day-32-to-34 and crew-wave receipt while infected; passive specimen receipt while infected; first-opportunity infection-age histograms; and inherited perfect-assay diagnostic bounds. They are diagnostics only, not decision criteria or counterfactual intervention effects.

## Cost evidence

AWS Cost Explorer access is not permitted to the deployment role, so no measured bill is claimed. Using public Linux On-Demand rates and measured Batch runtime spans (validation job hours plus measurement child wall-clock span by family), the estimated Batch EC2 cost is approximately **$3.07**: c6i $1.055, c7i $0.930, c7a $1.081. This estimate excludes scale-up/down, EBS, idle packing capacity, data transfer, and unrelated account usage.

## Evidence separation

**Measured:** the residual `capacity_or_eligibility_starved` cohort is predominantly never rostered at its first reported positive-capacity opportunity; the frozen paired contrast is negative enough in every seed and CPU replica to classify the reach failure as `eligibility`; all 15 cells are valid and CPU-stratified; artifacts reconcile exactly and are bit-identical across CPU strata after stripping execution provenance.

**Inferred:** within this frozen record and unchanged `union_niid` trajectory, the dominant high-theta starved loss is primarily failure to enter the published eligibility ladder at the first reported opportunity, not exhaustion of published positive capacity after ladder entry. Unreported-capacity days and post-window crew-wave receipt remain secondary contextual diagnostics rather than the primary cause.

**Hypothesis:** a future separately authorized intervention experiment could test whether expanding early ladder eligibility or accelerating broad-passenger eligibility recovers the measured starved cohort; that hypothesis is not measured here and must not be read as an intervention effect.

**Single next decision:** decide whether to authorize a new, explicitly intervention-based eligibility-expansion experiment or close the DP high-theta reach question as measured blocked-by-eligibility within the frozen record.

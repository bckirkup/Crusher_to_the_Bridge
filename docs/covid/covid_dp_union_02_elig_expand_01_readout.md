# DP-UNION-02-ELIG-EXPAND-01 — frozen eligibility/capacity factorial readout

> **Status:** measured. Exactly 60/60 authorized measurement cells succeeded, every artifact identity reconciled, every cell is failure class `ok`, all four-arm physical-equality strata are valid, control reconciliation discrepancy is zero everywhere, CPU evidence matches every pinned family, and the frozen deterministic classification is **`capacity_masked_eligibility`**. These are actual within-model observation-only counterfactual arms on exactly paired physical trajectories; they are not shadow attributions, historical facts, mechanism changes, theta selection, or contract scoring.

Machine-readable canonical readout: `docs/covid/dp_union_02_elig_expand_01_readout.json`. Frozen design: `docs/covid/covid_dp_union_02_elig_expand_01_design.md`. Execution ledger: `campaigns/covid/dp_union_02_elig_expand_01/LEDGER.md`.

## Execution evidence

Measurement image `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:547ce42fa4c096d0978c1fd2ec3ff11cce7c8ab89ad33867c60d28121d201d28`, in-image `ENGINE_GIT_SHA` `702bf2a8c4a620d3606e91bbd24235f18c3b0090`. Prefix `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/`. Ordered concatenated artifact checksum `8a7e40a33fa1d671919047b2fee1fa353cb9b2a66abd6e93e7c214f7036a237b`. Validation passed all frozen gates on all three CPU families before arrays: worker completion, compactness, exact control-oracle canonical equality, physical equality at all 63 compared paths in every four-arm validation stratum, intervention witness, schema/control reconciliation discrepancy 0, and exact CPU pinning/evidence.

| validation CPU | job | job definition | status | runtime s |
|---|---|---|---:|---:|
| `c6i` | `e6ad0485-df2b-4d23-b36c-a204ae164298` | `7` | SUCCEEDED | 7294.2 |
| `c7i` | `efe6320c-bc9b-4b23-9c98-5624937ce579` | `8` | SUCCEEDED | 5434.1 |
| `c7a` | `9e98a916-1f0a-451c-ade8-9db8b14fa984` | `9` | SUCCEEDED | 6149.7 |

| measurement array | parent job | jobdef rev | children |
|---|---|---:|---:|
| `r0_c6i_elig_all_cap_ceiling` | `5049cb8f-c0ac-431d-93dc-cfefb9144091` | 13 | 5/5 exit 0 |
| `r0_c6i_elig_all_pubcap` | `d3a4a80e-419e-40ba-8340-0ff412ae1ca0` | 11 | 5/5 exit 0 |
| `r0_c6i_pubtier_cap_ceiling` | `2195e376-d2b2-4251-a214-a52938755ea7` | 12 | 5/5 exit 0 |
| `r0_c6i_record_control` | `d4f27534-01d7-4add-a4a7-c30d50ae34f7` | 10 | 5/5 exit 0 |
| `r1_c7i_elig_all_cap_ceiling` | `09028fea-0c3d-4f3f-b4c7-acc0bfa2a772` | 17 | 5/5 exit 0 |
| `r1_c7i_elig_all_pubcap` | `82f45e13-c5e4-44c5-a561-3f0de87f3b39` | 15 | 5/5 exit 0 |
| `r1_c7i_pubtier_cap_ceiling` | `b650d294-5950-4172-931b-463638afac07` | 16 | 5/5 exit 0 |
| `r1_c7i_record_control` | `2f077bab-db9e-4820-8037-47fe887d931c` | 14 | 5/5 exit 0 |
| `r2_c7a_elig_all_cap_ceiling` | `0d535b9d-2a38-4f9f-b5ff-89cc43c18ff0` | 21 | 5/5 exit 0 |
| `r2_c7a_elig_all_pubcap` | `10b39af2-8705-479c-a078-fe45908e87ae` | 19 | 5/5 exit 0 |
| `r2_c7a_pubtier_cap_ceiling` | `1831aa29-8bf3-4795-a25e-a3077e6381b6` | 20 | 5/5 exit 0 |
| `r2_c7a_record_control` | `263b808a-d0ba-4ca2-b100-68dd1d095f60` | 18 | 5/5 exit 0 |

Measured CPU models were exactly `Intel(R) Xeon(R) Platinum 8375C CPU @ 2.90GHz` on c6i, `Intel(R) Xeon(R) Platinum 8488C` on c7i, and `AMD EPYC 9R14` on c7a; instance types were exactly `c6i.4xlarge`, `c7i.4xlarge`, and `c7a.4xlarge`. Control canonical stripped hashes are identical across the three CPU replicas for each seed. Bit identity is diagnostic only, not admissibility.

## Frozen primary endpoint: receipt and capture of the control-defined starved cohort

The target cohort `S` is defined in `record_control` exactly as frozen. Capture counts below are replicate medians; contrast columns are the frozen replicate-median contrasts. Operational expanded eligibility under published capacity delivered **zero** infected campaign specimens to `S` in every seed and replica.

| seed | target size | operational receipt share | capture control | capture expanded/pubcap | capture published/nonbinding | capture expanded/nonbinding | operational eligibility effect | capacity-only effect | eligibility when capacity nonbinding | joint effect |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 20200208 | 2186 | 0.000 | 0 | 0 | 809 | 1761 | 0.000 | 0.370 | 0.435 | 0.806 |
| 20200213 | 2040 | 0.000 | 0 | 0 | 784 | 1730 | 0.000 | 0.384 | 0.464 | 0.848 |
| 20200302 | 2184 | 0.000 | 0 | 0 | 766 | 1733 | 0.000 | 0.351 | 0.443 | 0.793 |
| 20200320 | 2189 | 0.000 | 0 | 0 | 776 | 1741 | 0.000 | 0.354 | 0.441 | 0.795 |
| 20200321 | 2187 | 0.000 | 0 | 0 | 786 | 1762 | 0.000 | 0.359 | 0.446 | 0.806 |

Across-seed scalar summary: operational eligibility effect median **0.000** (min 0.000, max 0.000); capacity-only median **0.359** (min 0.351, max 0.384); eligibility-when-capacity-nonbinding median **0.443** (min 0.435, max 0.464); joint median **0.806** (min 0.793, max 0.848). Every valid replica votes positive for the nonbinding-capacity contrasts and subthreshold/zero for the operational eligibility contrast. Robust positive seed counts: operational eligibility 0/5; eligibility when capacity nonbinding 5/5. Therefore the deterministic label is **`capacity_masked_eligibility`**.

## False-negative conversion after infected receipt

For the joint expanded/nonbinding arm, replicate-median receipt and false-negative conversion among `S` were:

| seed | receiving hosts | no positive after infected receipt | no-positive share | first infection-age bands | declared-sensitivity bands |
|---:|---:|---:|---:|---|---|
| 20200208 | 2147 | 386 | 0.180 | 14+:329,8-13:57 | 0.5-<0.8:386 |
| 20200213 | 2009 | 279 | 0.139 | 14+:190,8-13:89 | 0.5-<0.8:279 |
| 20200302 | 2138 | 405 | 0.189 | 14+:359,8-13:46 | 0.5-<0.8:405 |
| 20200320 | 2142 | 401 | 0.187 | 14+:347,8-13:54 | 0.5-<0.8:401 |
| 20200321 | 2157 | 395 | 0.183 | 14+:352,8-13:43 | 0.5-<0.8:395 |

The machine readout carries per-host specimen counts, first infection age at draw, declared sensitivity at that age, and the joint age/sensitivity bands required by the frozen endpoint.

## Capacity displacement and observation feedback

Median across seeds and CPU replicas, by counterfactual arm:

| arm | control campaign positives still positive | no infected specimen | infected specimen assay-negative | first-positive channel/day changed | first positive lost | shared positives earlier | same day | later |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `expanded/pubcap` | 145 | 0 | 0 | 0 | 0 | 0 | 1103 | 0 |
| `published/nonbinding` | 137 | 1 | 6 | 85 | 14 | 126 | 919 | 36 |
| `expanded/nonbinding` | 140 | 0 | 6 | 97 | 7 | 136 | 910 | 38 |

This is crowding/timing feedback inside the observation system only. Physical infection trajectories remained exactly paired; these diagnostics do not represent changed transmission or isolation effects.

## Specimen-count versus distinct-person effects through day 31

Median across seeds and CPU replicas:

| arm | campaign specimens | retest specimens | campaign positive specimens | distinct campaign-positive hosts | total positive specimens | distinct total-positive hosts |
|---|---:|---:|---:|---:|---:|---:|
| `control/pubcap` | 3063 | 2728 | 145 | 145 | 1103 | 1103 |
| `expanded/pubcap` | 3063 | 2728 | 145 | 145 | 1103 | 1103 |
| `published/nonbinding` | 14948 | 12690 | 1130 | 1130 | 1986 | 1986 |
| `expanded/nonbinding` | 10485 | 8186 | 2100 | 2100 | 2953 | 2953 |

The operational published-capacity expanded arm has exactly the same aggregate specimen volume as control while shifting target-cohort first opportunities into `unreached_capacity_exhausted`; the volume increase appears only in the explicitly nonbinding diagnostic arms. Retest-heavy repeat specimen volume is therefore a diagnostic capacity-ceiling artifact, not an implementable historical testing plan.

## Secondary non-validating diagnostics

The machine readout carries roster-day summaries, cohort-specific first/last/ever roster dispositions, specimen-count shifts by tier/wave/indication/retest/infection status/host role, first-opportunity state per host, dynamic onset/confirmation feedback, DP-union T3/onboard-table fields, day-31 positive counts, lab-confirmed totals, and final-onboard-day specimen effects. These outputs are secondary diagnostics only and were not used for validation or classification.

## Cost evidence

AWS Cost Explorer access is not permitted to the deployment role, so no measured bill is claimed. Using the same public Linux On-Demand rate method as REACH-01 and measured Batch runtime spans, estimated Batch EC2 cost is approximately **$5.92**: c6i $2.128, c7i $1.642, c7a $2.149. This excludes scale-up/down, EBS, idle packing capacity, data transfer, and unrelated account usage.

## Evidence separation

**Measured:** all 60 frozen cells are valid; operational expanded eligibility under published capacity gives zero receipt and zero capture of `S` in every seed/replica; nonbinding capacity alone captures a median 35.9% of `S`; expanded eligibility under nonbinding capacity adds a median 44.3 percentage points over published tiers under the same nonbinding diagnostic; the joint diagnostic captures a median 80.6%; artifact hashes, exact S3 keys, CPU evidence, execution IDs, false-negative detail, displacement, specimen/person counts, and timing shifts are in the canonical machine readout.

**Inferred:** within this frozen `union_niid` theta `1e9` observation system, published finite capacity completely masks the operational benefit of expanding early ladder eligibility for `S` because higher-priority ladders exhaust positive-capacity days before the expanded cohort is reached. The large joint/nonbinding effects show that the cohort is observable in-model when the capacity constraint is removed, but that diagnostic is not a feasible historical capacity claim.

**Hypothesis:** operational recovery would require a separately designed and separately frozen reprioritization, capacity, timing, or testing-logistics intervention. That hypothesis is not measured here and no such redesign is authorized by this readout.

**Single next decision:** decide whether the DP high-theta eligibility question is closed as capacity-masked within the frozen published operational record, or whether a new separately frozen operational reprioritization/capacity design should be proposed. No extra cells are implied.

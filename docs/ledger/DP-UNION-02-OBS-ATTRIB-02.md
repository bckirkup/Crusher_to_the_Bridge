# DP-UNION-02-OBS-ATTRIB-02
**Date:** 2026-12-04
**Commit:** 69e0c7451bfe102db095c00f0420efc6c5f46a35
**Pathogens:** sars_cov2_resp
**Status:** measured

Frozen corrected remeasurement design for the DP-UNION-02 observation-loss
waterfall under the merged `COVID-ROSTER-UNIQUE-01` semantics. This entry is
the design amendment of record; an identical operative copy is committed at
`campaigns/covid/dp_union_02_obs_attrib_02/DESIGN.md` so the campaign image
carries the frozen criteria. No measurement cell may run before this file is
committed, and no criterion in it may be moved after outcome inspection.

## Settled inputs and legacy-artifact rule

Current main includes `COVID-ROSTER-UNIQUE-01`: overlapping same-day tier or
retest eligibility collapses to at most one nomination per host, and published
capacity counts distinct specimens. The corrected measurement uses that merged
semantics unchanged.

Every DP-UNION-02 pilot, canary, and OBS-ATTRIB-01 artifact produced before
PR #1453 is a legacy-semantics measurement. Those artifacts are not
reclassified as corrected, are not validation evidence for this corrected
image/design, and are not used to avoid this remeasurement. Legacy numerical
values may be printed only as explicitly labelled legacy context.

## Frozen measurement cells

Exactly **30 measurement cells** are authorized: theta `1e7` and `1e9` x the
five frozen seeds `20200208`, `20200213`, `20200302`, `20200320`, `20200321`
x three numerical replicas. Replicas are numerical robustness replicates, not
biological Monte Carlo seeds, not new lattice positions, and not theta pilot
reruns. The replica-to-CPU-family assignment is frozen:

| replica | CPU family | exact Batch instance type | compute environment | queue |
|---:|---|---|---|---|
| 0 | `c6i` | `c6i.4xlarge` only | `picard-obsattrib-c6i-od` | `picard-obsattrib-c6i-queue` |
| 1 | `c7i` | `c7i.4xlarge` only | `picard-obsattrib-c7i-od` | `picard-obsattrib-c7i-queue` |
| 2 | `c7a` | `c7a.4xlarge` only | `picard-obsattrib-c7a-od` | `picard-obsattrib-c7a-queue` |

The 30 artifact identities are exactly:

| theta | replica / CPU | artifact basenames for seeds 20200208, 20200213, 20200302, 20200320, 20200321 |
|---:|---|---|
| `1e7` | 0 / `c6i` | `cell_t1e7_s20200208_r0_c6i.json`, `cell_t1e7_s20200213_r0_c6i.json`, `cell_t1e7_s20200302_r0_c6i.json`, `cell_t1e7_s20200320_r0_c6i.json`, `cell_t1e7_s20200321_r0_c6i.json` |
| `1e7` | 1 / `c7i` | `cell_t1e7_s20200208_r1_c7i.json`, `cell_t1e7_s20200213_r1_c7i.json`, `cell_t1e7_s20200302_r1_c7i.json`, `cell_t1e7_s20200320_r1_c7i.json`, `cell_t1e7_s20200321_r1_c7i.json` |
| `1e7` | 2 / `c7a` | `cell_t1e7_s20200208_r2_c7a.json`, `cell_t1e7_s20200213_r2_c7a.json`, `cell_t1e7_s20200302_r2_c7a.json`, `cell_t1e7_s20200320_r2_c7a.json`, `cell_t1e7_s20200321_r2_c7a.json` |
| `1e9` | 0 / `c6i` | `cell_t1e9_s20200208_r0_c6i.json`, `cell_t1e9_s20200213_r0_c6i.json`, `cell_t1e9_s20200302_r0_c6i.json`, `cell_t1e9_s20200320_r0_c6i.json`, `cell_t1e9_s20200321_r0_c6i.json` |
| `1e9` | 1 / `c7i` | `cell_t1e9_s20200208_r1_c7i.json`, `cell_t1e9_s20200213_r1_c7i.json`, `cell_t1e9_s20200302_r1_c7i.json`, `cell_t1e9_s20200320_r1_c7i.json`, `cell_t1e9_s20200321_r1_c7i.json` |
| `1e9` | 2 / `c7a` | `cell_t1e9_s20200208_r2_c7a.json`, `cell_t1e9_s20200213_r2_c7a.json`, `cell_t1e9_s20200302_r2_c7a.json`, `cell_t1e9_s20200320_r2_c7a.json`, `cell_t1e9_s20200321_r2_c7a.json` |

Each theta/replica block is one five-child AWS Batch array submitted only to
that replica's pinned queue. The six arrays together are the 30 measurement
cells. No substitute seed, substitute replica, additional theta, `_rest` cell,
half-decade cell, canary cell, or full array is authorized.

## CPU-family pinning rule

The three compute environments must be zero-minimum-vCPU managed EC2 On-Demand
environments, with desired vCPU zero when idle, maximum vCPU 32, and an
`instanceTypes` list containing exactly the one instance type in the table
above. Each queue must attach to exactly its own compute environment. The
existing mixed analysis compute environment and queue are not modified.

Exact pinning is a hard gate. If AWS Batch rejects this pinning, cannot bring
the environments to `VALID`/`ENABLED`, or any job's recorded compute
environment, queue, instance type, or CPU evidence is outside its intended
stratum, execution stops and Benjamin is told before any fallback or further
submission. There is no silent fallback to uncontrolled mixed-CPU placement.
CPU-family verification uses the artifact's Batch compute environment and queue
plus CPU model/instance-type evidence. The frozen model evidence classes are
`8375C` for `c6i`, `8488C` for `c7i`, and `EPYC 9R14` for `c7a`; instance type,
when IMDS exposes it, must exactly share the assigned family prefix. Unknown
or conflicting evidence makes the affected cell invalid as unverified rather
than evidence for another stratum.

## Instrumentation and validation gate

The specimen/provenance instrumentation already on main is reused unchanged on
the engine path. It must remain read-only: no alteration to engine state,
random-number consumption, contact geometry, test eligibility, constants, or
the merged roster semantics. The only new execution metadata is the expected
CPU-family label carried beside the existing CPU/Batch provenance; it is not
read by the engine. Artifact naming and reduction machinery are readout-side
only.

Prior OBS-ATTRIB-01 validation does not apply to this corrected image/design.
Before any measurement array, exactly three validation jobs run on seed
`20200208`; each job executes the uninstrumented control and instrumented
worker sequentially inside the same Batch container:

| validation theta | assigned validation CPU family | validation artifact |
|---:|---|---|
| `1e6` | `c6i` | `validation_t1e6_s20200208_c6i.json` |
| `1e7` | `c7i` | `validation_t1e7_s20200208_c7i.json` |
| `1e9` | `c7a` | `validation_t1e9_s20200208_c7a.json` |

For every pair, after stripping only `observation_provenance` and
`execution_provenance`, every pre-existing top-level field and nested value
must be exactly equal: acquisition curves, onset curves, infection totals and
phase splits, T3/onboard day tables, laboratory-confirmed totals, capture
inputs, audit invariants, seed-ring fields, and all other artifact content.
The validation report must say `same_host_sequential: true`,
`artifacts_equal: true`, and have no differing top-level keys. Any difference
means the instrumentation is not read-only; execution stops before measurement
submission and the defect is reported.

## Artifact identity and overwrite rules

The measurement/validation S3 prefix is exactly
`s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_obs_attrib_02/`.
It must be empty before the first submission. No prior artifact is overwritten
or deleted. Because this is a new prefix, any pre-existing key is an integrity
failure, not a completed retry. Retry attempts of the same authorized cell are
permitted only under the same frozen theta/seed/replica/CPU identity; they are
attempts, not new measurement cells.

A measurement artifact is identity-valid only when its basename, embedded
theta, embedded seed, embedded replica index, expected CPU-family metadata,
Batch compute environment, Batch queue, and CPU evidence all agree with the
frozen identity table. Missing, duplicate, renamed, overwritten, or misplaced
artifacts are reported explicitly. No missing stratum is silently replaced by
another replica or family.

## Failure classification

Every Batch child is classified as exactly one of: `ok`,
`infrastructure_retry_then_ok`, `oom`, `timeout`, `worker_error`,
`artifact_missing`, `artifact_identity_failure`, `wrong_or_unverified_stratum`,
`reconciliation_invalid`, or `other_infrastructure_failure`. A retry of the
same cell does not change the cell count. A cell that never produces a valid
artifact is missing/invalid for the frozen reduction; it is not waterfall
evidence and does not authorize an extra biological or numerical identity.

## Frozen waterfall categories

For each non-seeded infection, exactly one day-31 campaign-outcome category is
assigned in this fixed order:

1. `campaign_positive`: counted as a campaign positive through day 31;
2. `passive_preempted`: not category 1, and first laboratory confirmation on
   or before day 31 is outside the campaign;
3. `assay_false_negative`: not categories 1-2, and the host had at least one
   campaign specimen while infected through day 31 but no positive;
4. `capacity_or_eligibility_starved`: not categories 1-3, and the host was
   infected on or before day 31 but never received a campaign specimen while
   infected through day 31;
5. `post_window_only`: none of categories 1-4 applies.

Specimen tuples must use the frozen 15-field schema from
`crusher_labs.specimen_provenance.SPECIMEN_TUPLE_SCHEMA`. Campaign specimen
tuples reconcile exactly to the T3 day-table specimen and positive counts;
infected/recovered tuples carry integer acquisition provenance; roster-day
candidate and capacity counters reconcile exactly under distinct-specimen
capacity semantics. Any reconciliation failure invalidates the affected cell.

## Frozen CPU-stratified robustness and reduction criteria

For each seed/theta, first compute every waterfall count/share and aggregate
scalar separately in each replica. Distributional seed medians are medians over
that seed's three replicas, followed by medians/ranges across the five frozen
seeds. For plurality labels, each replica votes its unique plurality
nonpositive category; a replica with tied top categories abstains. A category
wins the seed-level vote when at least two replicas cast the same
unique-plurality vote; otherwise the seed is unstable. Missing, duplicate,
wrongly placed, or invalid replicas make the replica set incomplete; there is
no substitution.

A seed/theta waterfall pattern is within-sample numerically robust only when a
two-of-three majority exists in a complete valid replica set. It is
cross-silicon robust only when at least two votes supporting that majority
come from distinct recorded CPU model strings. Because the frozen assignment
places replicas 0/1/2 on `c6i`/`c7i`/`c7a`, a complete valid two-of-three
majority is expected to have cross-family support; if it does not, the lower
label is reported rather than reinterpreted. The reduction reports per-family
votes, CPU models, instance types when available, canonical JSON sha256 after
stripping execution provenance, distinct hash count, and whether all three
stripped replicas are bit-identical. Bit-identity is diagnostic only and is
never a selection or admissibility criterion.

A theta measurement is complete only when exactly the five frozen seeds each
have complete valid replica sets. A loss mode is dominant at a theta only when
the measurement is complete, its replicate-reduced median share of
non-campaign-positive infections is at least one half across the five frozen
seeds, and it is the majority-vote plurality mode in at least four of the five
seeds. If no mode satisfies that arithmetic, the result is `no robust dominant
loss mode`; if the seed set is incomplete, the result is `measurement
incomplete`. These labels are measurement labels only. No contract leg is
scored, no theta is selected or interpolated, and legacy artifacts are not
reclassified.

The three diagnostic bounds remain the current campaign-positive count,
distinct positive hosts on any channel, and distinct infected hosts rostered
while infected under perfect assay sensitivity. They are diagnostics, not
replacement scoring criteria. Legacy pilot/OBS-ATTRIB-01 distributional values
may be printed beside the corrected values only as legacy-semantics context.

## Submission and stop conditions

Before the validation submissions, the campaign image is built only after the
final machinery/design commit that must be inside it. The image tag, image
digest, in-image `ENGINE_GIT_SHA`, job-definition revisions, compute
environments, queues, parent/child job IDs, S3 prefix, and ETA are recorded in
the execution ledger. Local/container smoke must prove resolved theta and the
output contract; submit dry-runs must show five children for each measurement
block and exactly 30 measurement cells in total. The validation jobs and their
instrumented outputs are inspected before measurement arrays; no separate
canary cell is authorized or needed because the validation gate already runs
full control/instrumented voyages before the arrays.

Stop and report immediately if exact pinning is impossible, a job lands outside
its stratum, instrumentation is not read-only, specimen tuples or roster
counters fail reconciliation unexpectedly, artifact identity integrity fails,
a preflight/image/jobdef/pin mismatch occurs, numerical robustness is absent
or incomplete, or a correction would materially change the authorized cost or
cell count. Stop when the validation gate and authorized cells are complete or
classified, the CPU-stratified waterfall/robustness readout and ledger updates
are committed, one unmerged PR has settled CI, and the interpretation plus next
decision has been sent. Do not continue into comparator redesign, pilot rerun,
mechanism implementation, GM/H5 work, S3 retention work, GUI/browser testing,
contract scoring, theta selection, or merge.

## Measured outcome — 2026-12-04

Measured at final execution-image commit
`d6b55af120dcbb8db02bcf8547c2b7ca46e5fabf` (image digest
`sha256:99824b050f922836503ecf79639405d51d3c76d17cc5f1bd74c1a996f0c0d263`);
the durable PR branch additionally contains readout-only hardening commits.
The v2 replacement validation gate passed on all three CPU families. Exactly
30/30 measurement children succeeded in one attempt each; all artifact
identities reconciled, all specimen/roster counters reconciled, and every
cell landed in its assigned CPU stratum. Ordered concatenated artifact
checksum `5460fbc01e0e69f3533b2f667aeec786244aef663c162eefced04b53d72b30b9`.

Measured frozen result: theta `1e7` is complete with `passive_preempted`
dominant (median non-campaign-positive share `0.8775731310942578`, majority
plurality in 5/5 seeds). Theta `1e9` is complete with
`capacity_or_eligibility_starved` dominant (median share
`0.6350477363720357`, majority plurality in 5/5 seeds; passive preemption
`0.3264551894056052`). Every seed-level majority is cross-silicon robust
across `c6i`/`c7i`/`c7a`; after stripping execution provenance the three
replicas of every theta/seed pair are canonically bit-identical (diagnostic
only). Canonical readout:
`docs/covid/covid_dp_union_02_obs_attrib_02_readout.md`; machine readout:
`docs/covid/dp_union_02_obs_attrib_02_readout.json`; execution ledger:
`campaigns/covid/dp_union_02_obs_attrib_02/LEDGER.md`.

Interpretation by evidence class: the measured result closes the corrected
attribution question authorized here. The inference is that the roster
correction resolves theta-`1e7` formal incompleteness without changing the
qualitative waterfall ordering at either measured theta. A hypothesis for any
future separately authorized experiment is that high-theta recovery should
first examine capacity/eligibility reach and low-theta recovery should first
examine passive-confirmation timing. No contract leg was scored, no theta was
selected, and no comparator/mechanism work was started.

# DP-UNION-02-OBS-ATTRIB-02 execution ledger

Status: frozen design declared; no AWS validation or measurement cell has run
under this campaign. The frozen design of record is `DESIGN.md` in this
directory and `docs/ledger/DP-UNION-02-OBS-ATTRIB-02.md`.

Frozen scope: exactly three same-host validation jobs (theta `1e6` on `c6i`,
theta `1e7` on `c7i`, theta `1e9` on `c7a`, all seed `20200208`, each a
sequential control/instrumented pair in one container), then exactly 30
measurement cells: theta `1e7`/`1e9` x seeds `20200208`, `20200213`,
`20200302`, `20200320`, `20200321` x numerical replicas 0/1/2 preassigned to
`c6i`/`c7i`/`c7a`. Replicas are numerical robustness replicates, not biological
Monte Carlo seeds or new lattice positions.

Execution evidence will be appended only after the pinned image, job-definition
revisions, compute environments, queues, parent/child job IDs, S3 prefix, ETA,
failure classes, and artifact checksum are known. Legacy OBS-ATTRIB-01 artifacts
are not corrected measurements and are not reused as validation evidence here.

## Preflight evidence before validation submission

Design freeze commit: `5471126198edd721ff964ebe49204d6c774b6104`.
The image was built from that commit before any validation or measurement job.
Base image local tag `picard-campaign:obsattrib02-base`; campaign image
`994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign:dp-union-02-obs-attrib-02-v1`
at immutable digest
`sha256:832e59b1ebab75d1fa45f3a0e3d718a25a34db514292ea1c7079141e4c702bf1`,
pushed `2026-12-04T02:32:15Z`. In-container verification read
`ENGINE_GIT_SHA=5471126198edd721ff964ebe49204d6c774b6104`, found the frozen
`DESIGN.md` and `entry.py`, and counted nine campaign blocks.

Pinned CPU strata (all `VALID`/`ENABLED`, zero minimum vCPU, maximum 32,
On-Demand managed EC2, exactly one instance type each): replica 0/`c6i` uses
`picard-obsattrib-c6i-od` (`c6i.4xlarge` only) through
`picard-obsattrib-c6i-queue`; replica 1/`c7i` uses `picard-obsattrib-c7i-od`
(`c7i.4xlarge` only) through `picard-obsattrib-c7i-queue`; replica 2/`c7a` uses
`picard-obsattrib-c7a-od` (`c7a.4xlarge` only) through
`picard-obsattrib-c7a-queue`. The existing mixed analysis environment/queue
were not modified.

Local smoke (not a measurement cell): one theta `1e7`, arm `union_niid`, seed
`20200208`, 24-epoch read-only-instrumented worker output at scratch sha256
`6c3c8e05833e1a2dbeaeb7eee9b8cbefd1e5ef71996f76d6d05566d2ee985646`. It proved
theta resolution (`cell.theta=10000000.0`), the smoke cap stamp
(`smoke_num_epochs=24`), presence of `observation_provenance`, and execution
provenance carrying `replica_index=0` plus `expected_cpu_family=c6i` while the
fixed output contract remained present. No full-voyage local/container cell
ran; the three authorized validation jobs are the pre-array full-voyage
execution evidence, and no separate canary is authorized by the owner.

The measurement/validation prefix
`s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_obs_attrib_02/`
was empty before first submission. Dry-run submission for each of the three
validation blocks produced exactly one child with the correct seed and pinned
queue; dry-run submission for each of the six measurement blocks produced an
array of exactly five children over exactly `20200208,20200213,20200302,20200320,20200321`
(30 measurement cells total). Job-definition revisions, parent/child job IDs,
statuses, timing, failure classes, and checksums are appended below as they
become measured facts.

## Validation submission

Submitted `2026-12-04T02:35Z`, before any measurement array, using image digest
`sha256:832e59b1ebab75d1fa45f3a0e3d718a25a34db514292ea1c7079141e4c702bf1`:

| validation theta / CPU | jobdef revision | job ID | initial status |
|---|---:|---|---|
| `1e6` / `c6i` | 1 | `8a11f8af-2d00-4d09-905f-04700f377432` | `RUNNABLE` |
| `1e7` / `c7i` | 2 | `f7427e04-b814-4a95-ad26-8dc25c9bfd38` | `RUNNABLE` |
| `1e9` / `c7a` | 3 | `84089b65-5603-4204-9d77-c6e2566431dd` | `RUNNABLE` |

At submission each compute environment was `VALID`/`ENABLED`, zero minimum
vCPU, maximum 32, desired scaled to 16 for its one pending validation job, and
pinned to exactly its one frozen instance type. Validation ETA estimate at
submission was roughly 45-70 minutes from the prior same-shape v4 validation
sequence (submitted 05:09 UTC and superseded by measurement submission at
06:19 UTC), but no prior artifact is evidence for this corrected gate.

At `2026-12-04T02:46Z`, before any validation artifact or measurement cell was
produced, review of the PR found that the validation report omitted the
instrumented worker's observed CPU/Batch provenance. The three running v1
validation attempts were terminated as superseded (`FAILED` with that explicit
reason): `8a11f8af-2d00-4d09-905f-04700f377432`,
`f7427e04-b814-4a95-ad26-8dc25c9bfd38`, and
`84089b65-5603-4204-9d77-c6e2566431dd`. They are superseded implementation
attempts, not validation evidence and not additional authorized validation
identities. The same three frozen validation identities will be rerun under a
replacement pinned image whose report embeds observed execution provenance;
the authorized validation/measurement cell count is unchanged.

Replacement validation image:
`994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign:dp-union-02-obs-attrib-02-v2`
at digest
`sha256:99824b050f922836503ecf79639405d51d3c76d17cc5f1bd74c1a996f0c0d263`,
pushed `2026-12-04T02:46:54Z`. It was built with in-image
`ENGINE_GIT_SHA=d6b55af120dcbb8db02bcf8547c2b7ca46e5fabf`; in-container
verification confirmed that `validate.py` contains
`instrumented_execution_provenance`. The v1 image and three superseded attempts
are not measurement or validation evidence.

## Replacement validation submission

Submitted `2026-12-04T02:47Z` after the prefix was verified empty; no object
from the superseded v1 attempts existed. Revision/image pinning uses v2 digest
`sha256:99824b050f922836503ecf79639405d51d3c76d17cc5f1bd74c1a996f0c0d263`:

| validation theta / CPU | jobdef revision | job ID |
|---|---:|---|
| `1e6` / `c6i` | 4 | `2812f706-5900-468f-bfaf-653de76de033` |
| `1e7` / `c7i` | 5 | `fa0ca47a-98dd-4402-ab52-30670d54fd53` |
| `1e9` / `c7a` | 6 | `bbc43d64-a425-450e-8433-fe14e2b6e99d` |

## Validation gate result

All three replacement validation jobs succeeded. Each report has
`same_host_sequential: true`, `artifacts_equal: true`, and
`differing_top_level_keys: []` after stripping only `observation_provenance`
and `execution_provenance`; each embedded correct Batch environment and queue
plus the frozen CPU-model evidence (`8375C`/`8488C`/`EPYC 9R14`). Validation
artifact sha256 values: `1e6/c6i`
`24ff64e08dca9b177fd954c377db29a127009cb856ccc7cebbd3867bd0a35930`,
`1e7/c7i` `c8a4906ff5fd556a06643bcb739ef4f68f94c2f5acb4788153e4d80bc879707d`,
`1e9/c7a` `349829387b1f31b831588257b56c7d005a6f111cb2078893c87ef27dc4df0ee6`.
The frozen read-only gate therefore passed for the corrected image/design.

## Measurement submission

Submitted `2026-12-04T03:46Z` after validation passed. Exactly six five-child
arrays (30 cells) were submitted, using job-definition revisions 7-12 and the
same v2 immutable image digest:

| theta / replica / CPU | jobdef revision | parent array job ID |
|---|---:|---|
| `1e7` / 0 / `c6i` | 7 | `504c7d9c-5f9f-4c59-ad3c-42a3f346066a` |
| `1e7` / 1 / `c7i` | 8 | `eca0af8a-b479-4e32-8974-1373378e76e9` |
| `1e7` / 2 / `c7a` | 9 | `200d1b44-2674-4a60-beaa-0b9a414ae02d` |
| `1e9` / 0 / `c6i` | 10 | `29d84c4e-f822-413e-b1af-6e5cabae8e6b` |
| `1e9` / 1 / `c7i` | 11 | `3cc0e9d4-c638-4588-afe0-236d25d8d570` |
| `1e9` / 2 / `c7a` | 12 | `686b8fde-6f37-4a42-9ff7-e440a652b450` |

## Measurement completion and corrected reduction

All 30 children succeeded in one attempt each; classification is 30 `ok` and
zero OOM, timeout, worker error, missing artifact, wrong/unverified stratum,
reconciliation-invalid, or other infrastructure failure. The exact prefix
contains the three validation artifacts and exactly 30 authorized measurement
artifacts. The ordered concatenated measurement-artifact checksum is
`5460fbc01e0e69f3533b2f667aeec786244aef663c162eefced04b53d72b30b9` (sha256
of the ASCII concatenation of lowercase per-artifact sha256 digests in
lexicographic block/artifact order). Child job IDs and per-cell CPU/Batch
provenance are recorded in canonical machine readout
`docs/covid/dp_union_02_obs_attrib_02_readout.json`.

Artifact identity reconciled exactly: 30 expected, 30 observed, zero missing,
unexpected, or duplicate identities. All 30 artifacts passed frozen specimen
reconciliation and CPU-placement verification. Each CPU stratum has exactly
10 valid cells: `c6i` on `Intel(R) Xeon(R) Platinum 8375C CPU @ 2.90GHz`,
`c7i` on `Intel(R) Xeon(R) Platinum 8488C`, and `c7a` on `AMD EPYC 9R14`.
Every seed-level majority is `cross_silicon_robust`; after stripping execution
provenance, all three replicas of every theta/seed pair are canonically
bit-identical (diagnostic only under the frozen design).

Measured frozen reduction: theta `1e7` is complete with passive preemption
dominant (median non-campaign-positive share `0.8775731310942578`, 5/5 seed
majorities); theta `1e9` is complete with capacity/eligibility starvation
dominant (median share `0.6350477363720357`, 5/5 seed majorities; passive
preemption `0.3264551894056052`). Canonical prose readout:
`docs/covid/covid_dp_union_02_obs_attrib_02_readout.md`.

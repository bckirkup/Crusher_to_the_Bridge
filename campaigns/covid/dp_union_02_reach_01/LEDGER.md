# DP-UNION-02-REACH-01 execution ledger

Status: measured. Validation passed, exactly 15/15 measurement cells are
valid, and the frozen classification is `eligibility`.

Frozen design of record: `docs/covid/covid_dp_union_02_reach_01_design.md`.
Canonical ledger: `docs/ledger/DP-UNION-02-REACH-01.md`.

Frozen scope: exactly three same-host validation jobs at theta `1e9`, seed
`20200208`, one each on `c6i`/`c7i`/`c7a`, each a sequential control
(`--obs-attrib`) and reach-instrumented (`--obs-attrib --reach-attrib`) pair in
one container; then exactly 15 measurement cells at theta `1e9`, seeds
`20200208`, `20200213`, `20200302`, `20200320`, `20200321`, replicas 0/1/2
pinned to `c6i`/`c7i`/`c7a` on the unchanged `union_niid` arm.

## Preflight evidence before validation submission

Implementation machinery commit: `a183c59a956124c5bc2aca952955a51cdd7adb6d`.
A later test-only commit is `a3ee26bc` and the immutable-digest registration
pin is `cafed59c`; neither changes worker machinery. The image was built after
`a183c59a` and before any validation or measurement job.

Base image local tag:
`picard-campaign:reach01-base-a183c59a956124c5bc2aca952955a51cdd7adb6d`.
Campaign image:
`994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign:covid-dp-union-02-reach-01`
at immutable digest
`sha256:32073a3cf735f7853fd23e776c20d6e817fb506b610d908935da1b312ec46207`,
pushed `2026-12-04T21:55:41Z`. In-container verification read
`ENGINE_GIT_SHA=a183c59a956124c5bc2aca952955a51cdd7adb6d`, found the campaign
spec, `entry.py`, and `validate.py`, counted six campaign blocks, showed the
`--reach-attrib` worker lever, and rejected `--reach-attrib` without
`--obs-attrib` as the frozen configuration error.

Pinned CPU strata were verified `VALID`/`ENABLED`, managed On-Demand EC2,
maximum 32 vCPU, exactly one instance type each: replica 0/`c6i` uses
`picard-obsattrib-c6i-od` (`c6i.4xlarge` only) through
`picard-obsattrib-c6i-queue`; replica 1/`c7i` uses
`picard-obsattrib-c7i-od` (`c7i.4xlarge` only) through
`picard-obsattrib-c7i-queue`; replica 2/`c7a` uses
`picard-obsattrib-c7a-od` (`c7a.4xlarge` only) through
`picard-obsattrib-c7a-queue`.

Focused validation before submission: `tests/test_dp_union_reach_attrib.py`
(7 tests), the existing DP-union observation attribution tests (29 tests), and
`tests/test_ledger_entries.py` passed. The fast non-slow tier passed 9443 tests
with 11 skipped before the final test-only commit; the added reach integration
test then passed in the focused file. Pre-commit mechanical, Sonar, clock, and
Ruff checks passed.

Local smoke (not a measurement cell): theta `1e9`, arm `union_niid`, seed
`20200208`, 72-epoch instrumented worker output at scratch sha256
`0754601b92e4041a466a40f3266090b1d90f800cbab2cbbd38d8631d49669137` and 112033
bytes. It proved theta/seed resolution, `--reach-attrib` reaching the worker,
presence of non-empty `reach_provenance.infected_hosts`, preservation of the
existing payload contract, and compact serialization. The 72-epoch cap ends
before the day-16 campaign start, so host-day rows are exercised by the focused
modality integration test and full-voyage validation jobs rather than by this
smoke. No full-voyage local/container cell ran; the three authorized validation
jobs are the pre-array full-voyage execution evidence, and no separate canary
is authorized by the owner.

The measurement/validation prefix
`s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_reach_01/`
was empty immediately before first submission. Dry-run submission for each of
the three measurement blocks produced an array of exactly five children over
exactly `20200208,20200213,20200302,20200320,20200321` (15 measurement cells
total), pinned to its frozen CPU-family queue. A dry-run validation submission
manifest for `validation_t1e9_s20200208_c6i` produced exactly one child over
seed `20200208` on `picard-obsattrib-c6i-queue`. Rendered job definitions use
the immutable image digest above, never the bare tag.

## Validation submission

Submitted `2026-12-04T21:56Z`, before any measurement array, using image digest
`sha256:32073a3cf735f7853fd23e776c20d6e817fb506b610d908935da1b312ec46207`:

| validation CPU | jobdef revision | job ID | initial status |
|---|---:|---|---|
| `c6i` | 1 | `b4a6bfde-d815-4ba3-a83c-7e3823ceb22a` | `RUNNABLE` |
| `c7i` | 2 | `db4799be-e8de-42e6-8bac-4bd8356a12c3` | `RUNNABLE` |
| `c7a` | 3 | `b098aaf6-5321-488e-a6ed-c20bc89d6d5b` | `RUNNABLE` |

Validation ETA estimate at submission is roughly one hour after scale-out,
from the prior same-shape full-voyage validation jobs. This is an estimate,
not a frozen criterion. No measurement array may be submitted until all three
validation artifacts are inspected and pass the frozen equality, schema,
CPU-placement, and compactness gates.

Measurement job IDs, artifact checksums, cost, and the frozen readout are to
be appended below only as measured facts.

## Frozen validation result

All three validation jobs succeeded with exit code 0 before any measurement
array child started. Each inspected validation artifact reports
`same_host_sequential: true`, `artifacts_equal: true`, no differing top-level
keys after stripping only `reach_provenance` and `execution_provenance`, both
frozen schemas matching, 3408 infected-host rows, 18643 infected roster
host-day rows, and an instrumented artifact below the 20 MiB compactness gate.
The embedded Batch queue/compute environment and CPU model match the frozen
CPU family.

| CPU | job ID | revision | validation artifact sha256 | bytes | measured CPU evidence |
|---|---:|---|---:|---|
| `c6i` | `b4a6bfde-d815-4ba3-a83c-7e3823ceb22a` | 1 | `bf8085a2d2c4127ea3cd4417359512368bf0fedc265beb1c404168a837b5a415` | 2208781 | `Intel(R) Xeon(R) Platinum 8375C CPU @ 2.90GHz` |
| `c7i` | `db4799be-e8de-42e6-8bac-4bd8356a12c3` | 2 | `a494f879e4ece4d82d3e4c792b8eee3d42c1293064c7fdc30b51a4847d34c866` | 2208767 | `Intel(R) Xeon(R) Platinum 8488C` |
| `c7a` | `b098aaf6-5321-488e-a6ed-c20bc89d6d5b` | 3 | `5b9c7aa9ce1c6a638e4df12d8c64f9552bb8373ac6727cb25e09592633c3dbf0` | 2208749 | `AMD EPYC 9R14` |

Immediately before array submission, one measurement dry-run manifest was
re-inspected: `measure_t1e9_r0_c6i` was exactly one array of size five over
the five frozen seeds on `picard-obsattrib-c6i-queue`, with the same frozen
S3 prefix.

## Measurement submission

Submitted after the validation gate passed, in exactly three five-child
arrays and no other measurement jobs:

| replica | CPU | jobdef revision | parent array job ID |
|---:|---|---:|---|
| 0 | `c6i` | 4 | `895997db-e05c-454c-9909-b3b99b841062` |
| 1 | `c7i` | 5 | `c9880a59-2fc1-4ad8-a586-c1ed15bc69f2` |
| 2 | `c7a` | 6 | `8a4be7f5-b652-478f-b3ff-5a9acd6c17da` |

The parent arrays were submitted at `2026-12-04T23:00Z`. Based on the
same-shape validation runtime, a rough ETA is 23:30-23:45 UTC; this is an
execution estimate, not a frozen criterion. Child job IDs, artifact
checksums/placement, runtime/cost evidence, and the frozen readout remain to
be appended only after measured completion.

## Measured completion — 2026-12-04

All 15 authorized measurement children succeeded in one attempt each with exit
code 0; exactly 15 `cell_*.json` measurement artifacts and exactly three
validation artifacts exist under the frozen prefix. No artifact is missing,
duplicated, unexpected, overwritten, or wrongly placed. The canonical machine
readout records every per-artifact sha256, byte count, S3 key, child job ID,
and runtime. Ordered concatenated measurement-artifact checksum:
`661174967221a238476e78388477d32bb5f6ba80858cbedbb4b95c87b667ebcf`.

Frozen reduction: 15 cells, 15 valid, zero invalid; measurement complete;
theta classification `eligibility`; median per-seed replicate-median paired
delta `-0.26657521719250116`. Every seed's three CPU replicas vote
`eligibility`; `never_rostered` is independently the largest unconditional
first-opportunity category in 5/5 seeds. Canonical JSON after stripping
execution provenance is bit-identical across the three CPU replicas for every
seed (diagnostic only). Direct starved reconstruction exactly reconciles the
within-artifact OBS-ATTRIB residual in every valid cell.

Measured first reported-opportunity distribution, conditional on reported
positive-capacity exposure, is predominantly `never_rostered` (about 62-63%
per seed), with `unreached_capacity_exhausted` about 35-37% and
`skipped_after_prior_negative` about 1-2%. No direct starved host in these
cells is classified `no_scheduled_campaign_infected_day` or
`unreported_capacity_only` through day 31.

Cost evidence: Cost Explorer access was denied, so no measured bill is claimed.
A runtime-span estimate using public Linux On-Demand rates is about $3.07 of
Batch EC2 compute (c6i $1.055, c7i $0.930, c7a $1.081), excluding
scale-up/down, EBS, idle packing capacity, transfer, and unrelated usage.
Canonical readout: `docs/covid/covid_dp_union_02_reach_01_readout.md` and
`docs/covid/dp_union_02_reach_01_readout.json`.

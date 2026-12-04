# DP-UNION-02-REACH-01 execution ledger

Status: validation jobs submitted and running; no measurement array has been
submitted and no result is measured yet.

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

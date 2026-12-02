# DP-UNION-02-OBS-ATTRIB-01 execution ledger

Status: measurement execution and frozen reduction complete on the v4 image.
Twenty-seven of 30 cells are valid; the three theta-`1e7` seed-`20200320`
replicas are invalid under the frozen reconciliation gate. Every stable
plurality is single-CPU-model robust, not cross-silicon robust. Canonical
readout: `docs/covid/covid_dp_union_02_obs_attrib_01_readout.md` and
`docs/covid/dp_union_02_obs_attrib_01_readout.json`.

Frozen scope: theta `1e6`, `1e7`, `1e9` same-host validation pairs on seed
`20200208`; then exactly theta `1e7`/`1e9` x frozen pilot seeds `20200208`,
`20200213`, `20200302`, `20200320`, `20200321` x numerical replicas 0, 1, 2.
Replicates are numerical robustness replicates, not biological Monte Carlo
seeds or new lattice positions. Theta `1e8` is not rerun.

## Implementation and preflight

Instrumentation/reduction commits on this branch include initial instrumentation
`687625106e3c553bb3b319aece206dedda6dd206`, zero-capacity trace repair
`840d00987b46413da3ee9ca9f9e299dc04b921bc`, acquisition-day repair
`a0824adec12c066b65a673bf1c70f2a68e1db4cf`, post-recovery acquisition cache and
capacity-trace repair `3a0cf6de`, reduction admissibility repair `8333ce9d`,
and incomplete-measurement labelling `06813ab6`.

Focused tests: `tests/test_dp_union_obs_attrib.py`, 14 passed locally after the
v4 instrumentation/reduction repairs and reduction coverage additions.

v4 preflight:

- Container smoke at theta `1e7`, seed `20200208`, 24 epochs passed in image
  `dp-union-02-obs-attrib-01-v4`: the artifact carried resolved theta
  `10000000.0`, the 15-field observation tuple schema, execution provenance,
  acquisition curve, infection total, `dp_union`, and seed-ring fields.
- In-image `ENGINE_GIT_SHA` is `06813ab67825109cf42c30ddd8df051e9c46e28f`.
- Dry-run measurement block `obs_t1e7_r0` submitted array size 5 with exactly
  the five frozen seeds and the rerun02 S3 prefix; the six measurement blocks
  therefore total exactly 30 cells.
- Pinned image:
  `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:2d274ee39945d5db2f08bea01080483ed02ff3e5427e7a99d7c7a4a2d395d332`.
- S3 prefix:
  `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_obs_attrib_01_rerun02/`.
  The rerun prefix is required because the entrypoint treats an existing key as
  a completed retry and must not falsely skip corrected cells.

## Classified superseded or invalid attempts

1. v1 validation jobs were terminated as superseded after a local instrumented
   run exposed a zero-capacity trace `KeyError`. They are not evidence about
   read-only dynamics.
2. v2 same-host validation passed at all three thetas under image digest
   `sha256:f723ca0d80d5318ffe88d9482768e975e9a2214a33ec4076159fbc72404a3039`
   and the original prefix `campaign/covid_dp_union_02_obs_attrib_01/`:
   every pair reported `artifacts_equal: true` after stripping only
   instrumentation-only keys. That validation applies only to the v2 image.
3. The first 30 v2 measurement cells all completed but are invalid measurement
   evidence: serialized infection state omitted absolute `infection_epoch`, so
   infected specimen tuples falsely recorded acquisition state `uninfected`.
   Parent array jobs were revisions 7-12:
   `ad93fe16-bfa0-46f8-b444-8ecac6156ed8`,
   `08cfd3ef-c397-4499-834a-9f1bd115ac30`,
   `eef8974f-3318-4d6a-bcc3-384b825f155e`,
   `f3d14137-261a-405e-8ddb-3e65dda74e45`,
   `75ccea4a-bad8-4660-a176-27e9526d4d4e`, and
   `83d442d4-244a-4559-962b-a5dd613a9fa9`.
4. v3 validation jobs under digest
   `sha256:55626a9a31302117621355f441c4afef7cf4a64fa973e9461b8e958e993aacf7`
   were terminated as superseded before completion because post-recovery
   infection ages and capacity-filled tier traces still failed the frozen
   tuple/denial-counter correctness requirements: theta `1e6` revision 13 job
   `964ce2c8-93e0-4ad1-a2e7-a2ed593e1dfe`, theta `1e7` revision 14 job
   `3f5971fa-9527-4e4b-9659-48c95da9f3a9`, theta `1e9` revision 15 job
   `7f96912d-ea51-43bf-a7c9-3b73aaf85fa2`.
5. A pre-existing roster/specimen semantic mismatch is measured, not repaired
   here: overlapping retest tiers can nominate one prior-negative host twice on
   a campaign day. The legacy campaign specimen log counts both roster entries,
   while sampling assays the host once. Under the frozen reconciliation gate the
   affected cell is invalid; this remeasurement does not alter eligibility,
   assay draws, or historical specimen-log semantics.

## v4 validation execution

Submitted 2026-12-01 05:09 UTC:

| theta | jobdef revision | job ID | status |
|---|---:|---|---|
| `1e6` | 16 | `e567dd4e-47a8-4691-b9b3-1b356683b9b5` | succeeded; `artifacts_equal: true` |
| `1e7` | 17 | `b1cd20f7-95be-45f6-baa0-307a80604446` | succeeded; `artifacts_equal: true` |
| `1e9` | 18 | `8ee5adfe-10c5-4f80-a205-692e4ad796f3` | succeeded; `artifacts_equal: true` |

Validation artifacts are `validation_<seed>.json` under each validation block
in the rerun02 prefix. All three reported `same_host_sequential: true`,
`artifacts_equal: true`, and no differing top-level keys. The read-only gate
therefore passed for the v4 image.

## v4 measurement execution

Submitted 2026-12-01 06:19-06:20 UTC as six full five-child arrays. These are
the same frozen theta, seed, and replica identities as the invalid first
attempt, not additional biology.

| theta | replica | jobdef revision | parent array job ID | status |
|---|---:|---:|---|---|
| `1e7` | 0 | 19 | `416e3370-e862-4675-bbb0-0c040797b691` | succeeded |
| `1e7` | 1 | 20 | `68499077-1f1a-41a8-90f1-22f369846d7a` | succeeded |
| `1e7` | 2 | 21 | `1bb8f1b4-a774-47e2-b978-2465591ebfd7` | succeeded |
| `1e9` | 0 | 22 | `b75dae2b-6bab-4891-8cb7-700be4ef8ee6` | succeeded |
| `1e9` | 1 | 23 | `7371fc3b-0bbe-4996-934c-b2bc57c5cdf0` | succeeded |
| `1e9` | 2 | 24 | `d50af69f-4522-487b-aa14-081a586545e3` | succeeded |

Each array contains exactly seeds `20200208`, `20200213`, `20200302`,
`20200320`, and `20200321`; the six arrays total exactly 30 instrumented
measurement cells under the pinned v4 image and rerun02 prefix.

## v4 measurement completion and reduction

All 30 children succeeded in one attempt each; failure classification is 30
`ok`, zero Spot reclaim/OOM/timeout/other. The exact measurement prefix
contains the 30 authorized artifacts, whose ordered concatenated checksum is
`f73f586446370b61847eca4a3379ee760528f7ad88ef63176777a246dee81c9a`
(sha256 of the ASCII concatenation of lowercase hexadecimal per-artifact sha256 digests in lexicographic S3 object-key order). Child
job IDs are recorded in the canonical machine readout.

Execution provenance is homogeneous: all 30 replicas ran on
`Intel(R) Xeon(R) Platinum 8375C CPU @ 2.90GHz` with normalized sorted
CPU-flag sha256
`cba2b1a4345e8ba84219c141442d58c1a4cb313ec371b7fad02267f488038230`; IMDS did
not expose instance type. After stripping `execution_provenance`, the three
artifacts for every theta/seed pair are bit-identical in canonical JSON
serialization. Consequently the two-of-three replica votes are stable in
this sample but every seed majority is only `single_cpu_model_robust`.

Frozen reduction outcome:

- theta `1e7`: formally `measurement incomplete`; all three seed-`20200320`
  replicas are invalid with `specimen_count_mismatch_day_29` from the
  pre-existing duplicate roster/specimen semantic mismatch. The four valid
  seeds each vote passive preemption 3/3. Across those four seeds the median
  non-campaign-positive shares are passive preemption 0.8517990432654889,
  assay false negative 0.030959427383199546, capacity/eligibility starvation
  0.11988169245832875, and post-window 0.
- theta `1e9`: complete five-seed measurement. Capacity/eligibility
  starvation is the frozen dominant loss mode by the dominance arithmetic:
  median non-campaign-positive share 0.6350477363720357 (range
  0.5646322378716745-0.675700646750847) and 5/5 seed majorities. Passive
  preemption remains substantial at median share 0.3264551894056052; assay
  false negatives are 0.0384970742223591; post-window is 0. The dominance
  label is qualified as single-CPU-model robust, not cross-silicon robust.

The canonical interpretation and next-decision handoff are in
`docs/covid/covid_dp_union_02_obs_attrib_01_readout.md`. No additional
simulation cell, comparator redesign, mechanism implementation, contract
scoring, theta selection, `_rest` cell, canary, half-decade cell, full array,
or GM/H5 work ran in this execution.

## Post-execution roster-semantics decision

On 2026-12-02 Benjamin selected the at-most-one same-day nomination branch.
`COVID-ROSTER-UNIQUE-01` implements that semantics and reinterprets published
capacity as distinct specimens. This execution ledger is historical: the 30
artifacts above were produced under the legacy semantics, the invalid
seed-`20200320` theta-`1e7` replicas remain invalid, and no corrected
remeasurement is authorized or implied here.

# DP-UNION-02-OBS-ATTRIB-01 execution ledger

Status: corrected same-host validation running on the v4 image; no valid
measurement reduction exists yet.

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

Focused tests: `tests/test_dp_union_obs_attrib.py`, 8 passed locally after the
v4 instrumentation/reduction repairs.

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
| `1e6` | 16 | `e567dd4e-47a8-4691-b9b3-1b356683b9b5` | submitted |
| `1e7` | 17 | `b1cd20f7-95be-45f6-baa0-307a80604446` | submitted |
| `1e9` | 18 | `8ee5adfe-10c5-4f80-a205-692e4ad796f3` | submitted |

Validation artifacts are `validation_<seed>.json` under each validation block
in the rerun02 prefix. Measurement submission remains gated on all three
reporting `artifacts_equal: true`; any inequality stops execution as
instrumentation non-read-only.

## v4 measurement execution

Not yet submitted. The authorized replacement cells are the same frozen theta,
seed, and replica identities as the invalid first attempt, not additional
biology.

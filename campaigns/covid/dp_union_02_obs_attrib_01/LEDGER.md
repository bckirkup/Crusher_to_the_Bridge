# DP-UNION-02-OBS-ATTRIB-01 execution ledger

Status: validation running; measurement not yet submitted.

Frozen scope: theta `1e6`, `1e7`, `1e9` same-host validation pairs on seed
`20200208`; then exactly theta `1e7`/`1e9` x frozen pilot seeds
`20200208`, `20200213`, `20200302`, `20200320`, `20200321` x numerical replicas
0, 1, 2. Replicates are numerical robustness replicates, not biological Monte
Carlo seeds or new lattice positions.

## Implementation and preflight

- Instrumentation commits: `687625106e3c553bb3b319aece206dedda6dd206`,
  zero-capacity trace fix `840d00987b46413da3ee9ca9f9e299dc04b921bc`,
  reduction test `03db253fb967d3912e3461a120fcedf61333c1f0`.
- Focused tests: `tests/test_dp_union_obs_attrib.py`, 4 passed locally.
- Local smoke: theta `1e7` reached the artifact as `cell.theta` and
  `dp_union.theta`; output contract keys `observation_provenance`,
  `execution_provenance`, acquisition/onset curves, infection totals,
  `dp_union`, and `seed_ring` present.
- Container smoke: same theta/config resolution and provenance output passed in
  image `dp-union-02-obs-attrib-01-v2`.
- In-image verification: `deploy/aws/campaign_entrypoint.py`, campaign spec,
  entry hook, DP-UNION-02 design, and `crusher_labs/specimen_provenance.py`
  present; `ENGINE_GIT_SHA=687625106e3c553bb3b319aece206dedda6dd206` for the
  first image and `840d00987b46413da3ee9ca9f9e299dc04b921bc` for v2.
- Dry-run measurement block `obs_t1e7_r0`: array size 5 with exactly the five
  frozen seeds; the six measurement blocks therefore total 30 cells.
- Image: `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:f723ca0d80d5318ffe88d9482768e975e9a2214a33ec4076159fbc72404a3039`.
- S3 prefix: `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_obs_attrib_01/`.

## Validation execution

First submission was superseded before interpretation: the control voyage
completed locally but the instrumented voyage exposed an implementation crash
on zero-capacity roster days (`KeyError: trace['capacity']`). This was an
instrumentation defect, not a measured control/instrumented trajectory
difference. The first three AWS jobs were terminated as superseded and are not
evidence about read-only behavior:

- theta `1e6`, jobdef rev 1, `ecb9319a-fe86-40ff-bf30-3b224e913e79`;
- theta `1e7`, jobdef rev 2, `6f614816-c744-4cf0-8c96-83f5c57f3608`;
- theta `1e9`, jobdef rev 3, `bf1cc38f-831d-441c-a3fe-98aa67dd229c`.

Corrected validation submission, all submitted 2026-12-01 02:34 UTC:

| theta | jobdef revision | job ID | status |
|---|---:|---|---|
| `1e6` | 4 | `fe9389ab-7a75-472b-87f8-182eca04c32e` | running |
| `1e7` | 5 | `3adb98d6-8943-4399-a2cc-99b02e92c22a` | running |
| `1e9` | 6 | `5cfc20ec-2ccd-41aa-b260-0ece7a02447f` | running |

Validation artifacts are `validation_<seed>.json` under each validation block.
Measurement submission is gated on all three reporting `artifacts_equal: true`.

## Validation result and measurement submission

Measured validation result: all three same-host control/instrumented pairs
reported `artifacts_equal: true` with no differing top-level keys after removing
only `observation_provenance` and `execution_provenance`. Validation artifacts:
`validation_t1e6/validation_20200208.json`, `validation_t1e7/validation_20200208.json`,
and `validation_t1e9/validation_20200208.json` in the S3 prefix above.

Measurement arrays submitted 2026-12-01 03:45 UTC, five children each:

| block | jobdef revision | parent array job ID |
|---|---:|---|
| `obs_t1e7_r0` | 7 | `ad93fe16-bfa0-46f8-b444-8ecac6156ed8` |
| `obs_t1e7_r1` | 8 | `08cfd3ef-c397-4499-834a-9f1bd115ac30` |
| `obs_t1e7_r2` | 9 | `eef8974f-3318-4d6a-bcc3-384b825f155e` |
| `obs_t1e9_r0` | 10 | `f3d14137-261a-405e-8ddb-3e65dda74e45` |
| `obs_t1e9_r1` | 11 | `75ccea4a-bad8-4660-a176-27e9526d4d4e` |
| `obs_t1e9_r2` | 12 | `83d442d4-244a-4559-962b-a5dd613a9fa9` |

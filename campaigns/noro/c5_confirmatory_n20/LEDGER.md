# NORO-C5-CONFIRMATORY-N20 campaign ledger

**Status:** full 296-cell array measured on AWS Batch; zero candidate arms pass all eight frozen gates; no production-config promotion.

This ledger records the machinery canary checkpoint and the full-matrix
`C1`–`C8` gate measurement for `noro_c5_confirmatory_n20`. It is not itself a
Cycle-6 design decision or a production-config promotion.

## Frozen state

- Matrix: exactly 296 cells (200 non-food primary, 16 food-only parity,
  80 pathogen-free nulls), declared in `design.py` and `DESIGN.md`.
- Array tokens: matrix indexes `0..295`; these are transport tokens, not
  biological random seeds.
- Scientific canary: mixed-cohort indexes `0..19`, exactly as tabulated in
  `DESIGN.md`, satisfying the current launcher receipt floor
  `canary_cells_validated >= 20` without altering shared launcher code.
- Candidate arms: exactly `arm_1_dw_rot0_k3` and `arm_3_dw_rot0_k1`.
- Execution pins: `campaign.json` carries the immutable shared Wave-3 image
  tag/digest, merged runtime git SHA, final runtime tree hash, and
  `require_image_digest: true`. The obsolete pre-lock lifecycle and
  execution-lock sentinels have been removed.
- AWS/Docker state: the shared execution image was built from clean
  `origin/main` and pushed to ECR on 2026-12-25. The operational canary,
  scientific canary, and full 296-cell array have all executed through AWS
  Batch.
- Evidence state: the full-matrix exact-count reduction and frozen `C1`–`C8`
  gate evaluation are complete. Synthetic unit tests in `tests/` remain
  machinery tests only and are not simulation evidence.

## Runtime-image pin addendum (2026-12-25)

Bounded ADV-048 clearance issued by Benjamin Kirkup on 2026-12-25:

> "PR 1573 is merged. Christmas gift, specifically clear ADV-048 for the purpose of getting Norovirus Wave 3 executed on AWS, so we can move on to Cycle 6."

Scope is strictly `noro/c5_confirmatory_n20` and
`noro/adv041_supercritical_axis_screen`; `crusher_labs/config.yaml` promotion,
Norovirus Stage-2B, COVID `DP-UNION-04`, and all holdouts remain under the
ADV-048 hold.

| Field | Pinned value |
|---|---|
| Merged runtime git SHA | `9646d591423a3cbc6c42bd33e148a9eb7fe3e2f9` |
| Immutable image tag | `noro-wave3-9646d591-20261225205831` |
| ECR image digest | `sha256:010dd7a18f295185a84644444ca1c6b59ca14772f7c25d50a61d7cfb6388281d` |
| Base runtime tree SHA-256 | `a99de6ac278b899af53ff53c13937b9edcafa4f39c7dcabf72e7bed9580a591c` |
| Final campaign-runtime tree SHA-256 | `ce72ab2b353693da629e78a8f3da3765ba9240b711a3d0b2fc844f6dff23a0a7` |

The base image carried `ENGINE_GIT_SHA=9646d591423a3cbc6c42bd33e148a9eb7fe3e2f9`;
the overlay carried the same source SHA plus `OVERLAY_TREE_SHA256` equal to the
base tree hash, without `ALLOW_UNPINNED_OVERLAY=1`. The final runtime tree hash
is distinct because the overlay adds `deploy/aws/`, `tools/`, and `campaigns/`.
A non-campaign container smoke check verified source/tree provenance, required
layout, importability, and receipt exclusion without invoking a worker.

At the time of this pin addendum, zero cells had executed. The addendum was
not a result, canary receipt, simulation measurement, AWS Batch submission,
or job-definition registration.

## AWS canary checkpoint (2026-12-25)

- Host launcher/spec commit `56c04df5f8f08024f8228c266794294a634eff5b` was
  verified as an ancestor of `origin/main` with no drift on
  `campaigns/noro/c5_confirmatory_n20`, `scripts/campaign`, or `deploy/aws`.
- Pre-submission state was clean: the target S3 prefix had no objects, no
  active conflicting C5 Batch jobs were found, and `scripts/campaign describe`
  reported the `matrix` block array size as exactly `296`.
- Local preflight index `0` passed structural validation with the expected
  arm/config witness, full voyage length, reconciliation, and evidence zip
  contract in `60.6 s`; it is machinery evidence only, not campaign evidence.
- Operational canary: AWS Batch job
  `40a2c410-6d3d-4e65-97be-eae4c1adec63`, job definition revision
  `picard-noro-c5-confirmatory-n20:1`, one successful attempt. Validation
  receipt `receipts/operational_canary_validation.json` is `valid=true` with
  `errors=[]` and `warnings=[]`.
- Scientific canary: AWS Batch array job
  `9f191832-934b-40e8-9f97-93393837d5c8`, job definition revision
  `picard-noro-c5-confirmatory-n20:2`, `20/20` children succeeded with zero
  retries and zero non-OK attempts (`receipts/scientific_canary_batch_audit.json`).
  Validation receipt `receipts/scientific_canary_validation.json` is
  `valid=true`, `errors=[]`, `warnings=[]`, `canary_cells_validated=20`, and
  `canary_nondegenerate=true`.
- Index `0` validly reused the operational completion artifact: the artifact
  SHA-256 was unchanged across the scientific sync
  (`8d2e85f3eb5ab0c3c70c8c994180e0accec766cc5f2ab6854f43b85cc56e71a9`), its
  execution provenance carries the operational job ID, and the operational
  receipt validated the image/source pins before the scientific array was
  submitted.
- All 20 artifacts carry the same immutable image digest, runtime git SHA,
  final runtime tree SHA-256, queue, and compute environment pins recorded in
  `receipts/canary_checkpoint.json`. The success root contains exactly 20
  primary cell JSON artifacts and 20 evidence zips, with zero objects under
  the failure prefix.
- Measured first-20 row wall clock: min `15.9 s`, median `70.15 s`, mean
  `118.805 s`, max `376.1 s`. Scientific-array child execution span was
  `456.77 s`. For the remaining `276` cells, the checkpoint projection is
  `9.088` row-wall worker-hours (`9.433` worker-hours including measured
  container overhead), with deterministic list-schedule estimates of `6.34`
  minutes at the queue's `256`-vCPU cap and `11.31` minutes at the historical
  same-queue effective concurrency of `68`; practically about `10-20` minutes
  if Spot capacity remains comparable, longer under a Spot drought. This is
  operational ETA evidence only.
- Consolidated checkpoint receipt: `receipts/canary_checkpoint.json`.
- At that checkpoint the full 296-cell array had not been submitted and
  Benjamin Kirkup's go/no-go decision was pending. Benjamin then instructed
  `Proceed` in the execution session, authorizing the full array.

## AWS full-array measurement (2026-12-25)

- Full array: AWS Batch array job `49e898f1-99e0-4a94-9e28-dbfa9368015e`,
  job definition revision `picard-noro-c5-confirmatory-n20:3`, array size
  `296`, final status `SUCCEEDED` with `296/296` children succeeded.
  `receipts/full_array_batch_audit.json` records `296` attempts, all `ok`,
  zero retries, zero Spot reclaims, zero OOMs, zero timeouts, zero other
  failures, and zero failure-prefix objects.
- Indexes `0..19` validly reused the exact same-image canary completion
  markers; indexes `20..295` newly executed. Direct artifact provenance in
  `receipts/full_array_provenance.json` passes for all `296` artifacts: one
  immutable image digest, one runtime git SHA, one final runtime tree SHA,
  correct queue/compute environment, expected job identity, and all primary
  artifact MD5 digests matching S3 ETags.
- The success root contains exactly `296` primary `c5_cell_*.json` artifacts
  and `296` evidence zips (`592` objects total) with zero objects under
  `failed/`; the complete enumeration is
  `receipts/full_array_s3_objects.json`.
- Exact-count validation passed in
  `receipts/full_array_validation.json`: `296/296` matrix indexes, `296`
  unique run IDs, exact coordinates, `296` successful line-list
  reconciliations, and `296` complete live VSP §7.3.1 witnesses.
- Full-array child execution span was `621.482 s`. Row wall clock over all
  cells: min `9.5 s`, median `84.3 s`, mean `126.507 s`, max `494.3 s`, sum
  `37,446.0 s`; newly executed cells sum to `35,069.9 s` row-wall time.
- Reduced dataset: `docs/norovirus/c5_confirmatory_n20_run_summary.csv`,
  exactly `296` rows × `96` columns, SHA-256
  `35fd164dd496f092fd9849f900c5efbc8feefcd4f472ef47b236cb5ff85d652f`.
  Frozen gate evaluation: `receipts/gate_evaluation.json`; consolidated
  checkpoint: `receipts/full_array_checkpoint.json`; canonical readout:
  `docs/norovirus/c5_confirmatory_n20_readout.md`.
- Measured gate verdict: zero of two candidate arms passes all eight frozen
  gates. `arm_1_dw_rot0_k3` fails legacy-fleet C2 (median A5 `5.7091`), C3
  (`8/20` Explorer takeoffs, Holm `p=0.2036`), and C4 (median strict temporal
  cabinmate SAR `0.0948`). `arm_3_dw_rot0_k1` passes C1/C2/C4/C5 but fails C3
  (`5/20`, Holm `p=0.5852`). Both arms pass C5 and safety gates C6–C8, with
  `0/40` pathogen-free stoplight family events and zero VSP §7.3.1 violations
  per arm. This is a gate measurement, not a causal attribution or a
  production-config promotion; `crusher_labs/config.yaml` is unchanged.

## Machinery registered in this freeze

- `campaign.json` — launcher registration, matrix tokens, resources, queue,
  S3 prefix, 20-cell pre-receipt canary declaration, pinned execution
  provenance.
- `manifest.json` — 296-row design manifest.
- `design.py` — arms, hull metadata, cohorts, seeds, matrix order, schema
  columns, execution-state metadata, and holdout-protection flags.
- `cell.py` — per-cell spec construction and artifact writer for a later
  execution session; not executed in this freeze.
- `entry.py` — AWS Batch positional-index argv hook.
- `validate.py` — canary receipt validator for the mixed-cohort first 20
  matrix indexes.
- `reduce.py` — exact-count reducer and frozen C1–C8 gate implementation using
  schema `crusher/c5-confirmatory-n20-gate-evaluation/v1`.

## Protected boundaries

`crusher_labs/config.yaml`, legacy `docs/norovirus/run_summary.csv`, the
existing P2-4 campaign, `engines/`, `data/`, `picard_framework/`,
`scripts/campaign`, and `deploy/aws/` are not modified by this freeze.
`covid.H5`, `covid.T3`, and Greg Mortimer are not read, scored, or executed.
Isakbaeva Day-5 cabinmate OR is never scored.

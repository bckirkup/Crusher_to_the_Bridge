# NORO-C5-CONFIRMATORY-N20 campaign ledger

**Status:** design frozen; zero cells executed; shared Wave-3 runtime image pinned.

This is a machinery/design-freeze ledger entry for `noro_c5_confirmatory_n20`.
It records no scientific result and no numeric measurement.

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
  `origin/main` and pushed to ECR on 2026-12-25. No AWS Batch submission,
  array, canary, job-definition registration, or simulation measurement has
  been performed for this campaign.
- Evidence state: no full-duration local voyage has been run as evidence.
  Synthetic unit tests in `tests/` are machinery tests only and are not
  simulation evidence.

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

**Zero cells have executed.** This addendum is not a result, canary receipt,
simulation measurement, AWS Batch submission, or job-definition registration.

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

# NORO-C5-CONFIRMATORY-N20 campaign ledger

**Status:** design frozen; no cells executed; image/digest unpinned.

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
- Execution lock: `image_digest` and `engine_git_sha` are deliberate `null`
  pre-lock sentinels in `campaign.json`, which also declares
  `lifecycle_status: "declared_pre_execution"`; no execution-image tree hash is
  pinned. Submission is blocked until a later execution session, after
  ADV-048 clearance, builds the image and pins those values.
- AWS/Docker state: no AWS Batch submission, array, canary, simulation
  measurement, Docker build, or ECR push has been performed for this campaign.
- Evidence state: no full-duration local voyage has been run as evidence.
  Synthetic unit tests in `tests/` are machinery tests only and are not
  simulation evidence.

## Machinery registered in this freeze

- `campaign.json` — launcher registration, matrix tokens, resources, queue,
  S3 prefix, 20-cell pre-receipt canary declaration, null execution pins.
- `manifest.json` — 296-row design manifest.
- `design.py` — arms, hull metadata, cohorts, seeds, matrix order, schema
  columns, execution lock, and holdout-protection flags.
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

# covid_gm_blind_val_01 — campaign ledger

Declared 2026-12-19 before any DP-UNION-03 calibration AWS cell. Design doc
`docs/covid/covid_gm_blind_val_01_design.md`; machine-readable designs
`picard_framework/runs/covid_gm_blind_val_01_design.json` and
`picard_framework/runs/covid_gm_blind_val_01_imports3_design.json`.

## State

**Closed without execution on 2026-12-19. Theta remains null, no AWS Batch
job was submitted, and `campaign/covid_gm_blind_val_01/` remains empty.**
DP-UNION-03 completed its frozen training grid as `NO-ADMISSIBLE`, so there
is no unique operating point to lock. The sanctioned lock writer was invoked
against `docs/covid/covid_dp_union_03_readout.json` as a negative control and
refused with `training readout theta_selection status is 'NO-ADMISSIBLE'`;
both GM machine designs and both campaign blocks still carry null theta.
The audit record of non-execution is
`docs/covid/covid_stage2b_blind_validation_readout.md` and `.json`.

## Matrix

- primary block `gm_primary`: locked theta × 50 seeds, `imports=1`
- diagnostic block `gm_imports3_diagnostic`: same locked theta and seeds,
  `imports=3`, ignition-tail diagnostic only
- single shipped-default arm `hygiene_cycle` with empty overrides
- full declared 672-epoch Greg Mortimer voyage; no epoch override in AWS
  execution
- per-seed `cell_{seed}.json` artifacts retaining specimen/funnel echoes so
  both H2 symptom definitions can be scored transparently

## Frozen blind rules

- H5 DP: founder-conditioned median `infections_total` in `[712, 960]`, with
  takeoff and all-seed distributions mandatory side by side.
- H1 GM: median day-20 positives in `[64, 256]` and q05–q95 contains 128.
- H2 GM: primary definition `never_symptomatic_through_day28` (patient-level
  source definition), median share in `[0.7125, 0.9125]`;
  `ever_symptomatic_by_specimen` and `currently_symptomatic_at_specimen`
  remain secondary context.
- H3: Willebrand right-tail placement diagnostic only.
- GM verdict grammar: `replays | under_fires | over_fires | mixed` exactly as
  frozen in the design document.

## Execution pre-registration

- Fresh S3 prefix: `campaign/covid_gm_blind_val_01/` only.
- Queue: `picard-campaign-queue` (existing Spot queue).
- Resources: 1 vCPU, 2048 MiB.
- Image: `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign:covid-blind-prereg-c6037d8c`,
  pushed as immutable OCI index digest
  `sha256:abbbc228d45506a984a5579afd9e24ea3c0b6c685880c99996947bf7a511c669`
  at 2026-12-19T19:28:14Z. `engine_git_sha` is
  `c6037d8c379fb5bff61edae1176fbbe83f17d597`, the clean source SHA of the
  matching base+overlay build; both values are pinned in `campaign.json` and
  checked exactly by the validator.
- Runtime block arguments are transported explicitly in the Batch container
  command through `--block-args-b64`, keeping the image frozen while allowing
  exactly one post-calibration theta lock. The artifact input-design hash is
  checked against `theta_lock.simulation_input_sha256`, the pre-lock machine
  input bytes recorded by the sanctioned lock writer; the post-lock design
  file hash is separate receipt evidence.
- Artifact provenance: the generic entrypoint adds source SHA, pinned image
  digest, Batch identity, canonical block-args hash, and completion timestamp
  to every JSON cell; the validator treats missing or mismatched provenance
  as a hard failure independent of the scientific blind result, and a
  completion at or before the theta-lock timestamp is leakage evidence.

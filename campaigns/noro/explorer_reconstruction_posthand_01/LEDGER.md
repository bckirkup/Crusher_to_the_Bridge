# noro_explorer_reconstruction_posthand_01

## Status

Declared, not yet measured. This is the bounded post-`NORO-HAND-RECONTACT-01` canary leg for the existing Explorer reconstruction tier. It reuses the frozen cell grammar from `noro_explorer_reconstruction_01` and changes no parameter, mechanism, reporting setting, seed label, or empirical target.

## Frozen inputs

- Base source pinned for measurement: `d92161eb4197f17b2b3ea4e063253311d6f9ec3c` (`main` at authoring; contains hand-correction merge `5e9019a6` implementing `3d527e8c`).
- Intervening diff `cb2cdf57..d92161eb` was inspected before repinning: no executable norovirus, pathogen, transmission, infection, or orchestrator file changed. The only norovirus paths were documentation (`docs/norovirus/evidence_separation_checkpoint_2026_12_06.md`, `docs/norovirus/mega_voyage_source_evidence.md`); the rest was COVID documentation/data plus its crosswalk test.
- Pre-correction comparison reference: `bf0ec16825ed15176fe0362459a72a7be1667f41`, retained readout `telemetry_buffer/noro_explorer_reconstruction_01/` and raw archives under `s3://crusherbucket-994254241749-us-east-1-an/campaign/noro_explorer_reconstruction_01/`.
- Design of record: `DESIGN.md`; generated files produced by `design/build.py`.
- Block: `exp_declared_five` only; tier `fl_exp_8d_recon_declared_five`; seeds 8105–8204; canary first 20 seeds only.
- Output prefix: `s3://crusherbucket-994254241749-us-east-1-an/campaign/noro_explorer_reconstruction_posthand_01/`.

## Local validation

Measured on the authoring branch, whose engine tree is identical to pinned base `d92161eb`; campaign-only files are added on top.

- [x] Two-epoch wiring check through the reused worker at current post-correction source, seed 8105: completed; 5 declared passenger seeds; reference arm resolved; rhythm layer absent as declared; frozen-block witness 0 mismatches. This proves the frozen-block/expected-state witnesses can initialize post-correction; it is not a voyage outcome measurement.
- [ ] Full-length local smoke, seed 8105, 192 epochs.
- [ ] Output-contract inspection (`summary.json` plus `sentinel_line_list.json`; summary carries `generated_config_overrides` and epoch `timeseries`).
- [ ] `design/build.py --check`.
- [ ] `scripts/campaign describe` and submit dry-run count.
- [ ] Literal Docker image build, in-container layout/worker check, digest pin.
- [ ] Registered job-definition revision readback.
- [ ] Fresh S3 prefix check.

## Canary

Not submitted.

## Canary readout

Not measured.

## Open decision

Whether to submit the remaining 80 seeds of `exp_declared_five` after the 20-seed canary readout. No other tier is in scope.

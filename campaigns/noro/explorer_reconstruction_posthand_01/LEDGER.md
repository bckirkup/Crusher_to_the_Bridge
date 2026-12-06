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
- [x] Full-length host local smoke, seed 8105, 192 epochs: completed in 896.0 s; reference arm resolved; rhythm layer absent as declared; frozen-block witness 0 mismatches over 70 pinned leaves. The smoke produced 7 line-list cases, 2 aboard passenger onsets and 0 aboard crew onsets; as a single-seed wiring/output smoke it is not a take-off measurement. It began before the `d92161eb` repin, but the intervening executable tree was unchanged.
- [x] Output-contract inspection: zip members are `summary.json` plus `sentinel_line_list.json`; summary carries `generated_config_overrides`, 192 epoch `timeseries` rows, five passenger declared seeds, exact complement `{passenger: 3245, crew: 1183}`, `PYTHONHASHSEED=1`, and zero frozen-block/arm mismatches. This matches the reused pre-correction worker contract.
- [x] `design/build.py --check`: passed, one tier and 100 cells.
- [x] `scripts/campaign describe`: one tier-driven block, array size 100. `scripts/campaign submit --dry-run --size 20`: rendered exactly a 20-child array for the first 20 seeds.
- [x] Literal Docker image build and validation: root image `picard-campaign:d92161eb-posthand` passed `--smoke`; overlay image contained `deploy/aws/`, `tools/`, `campaigns/`, `ENGINE_GIT_SHA=d92161eb4197f17b2b3ea4e063253311d6f9ec3c`, and the correct seed-index translation. A full in-container `campaign_entrypoint.py --local` seed-8105 voyage completed 192 epochs in 851.7 s with exact pinned engine SHA, five declared passenger seeds, exact complement, zero frozen-block/arm mismatches, and the unchanged zip contract. Pushed image digest: `sha256:2fc9f20b4117ab6132baabd65cb718c6405090d20483e94a0f980729d6e21126`.
- [x] Registered job-definition revision readback: `picard-noro-explorer-reconstruction-posthand-01:1` is ACTIVE and points at `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:2fc9f20b4117ab6132baabd65cb718c6405090d20483e94a0f980729d6e21126` with 1 vCPU / 8192 MiB.
- [x] Fresh S3 prefix check: `s3api list-objects-v2` under `campaign/noro_explorer_reconstruction_posthand_01/` returned no objects.

## Canary

Single-child pre-array canary seed 8105 succeeded in Batch job `ba519c64-7b67-46b7-996d-71e968b8caa2`, job-definition revision `picard-noro-explorer-reconstruction-posthand-01:1`. Its archive had exact pinned engine SHA `d92161eb4197f17b2b3ea4e063253311d6f9ec3c`, 192 epochs, five declared passenger seeds, exact complement, zero frozen-block/arm mismatches, and the unchanged zip contract. First-20 array `c85e96ac-b645-4079-92df-d1429a7c8774` was then submitted with array size 20 under job-definition revision `picard-noro-explorer-reconstruction-posthand-01:2`; array index 0 skips the already landed seed-8105 artifact. Output prefix: `s3://crusherbucket-994254241749-us-east-1-an/campaign/noro_explorer_reconstruction_posthand_01/`.

## Canary readout

Not measured.

## Open decision

Whether to submit the remaining 80 seeds of `exp_declared_five` after the 20-seed canary readout. No other tier is in scope.

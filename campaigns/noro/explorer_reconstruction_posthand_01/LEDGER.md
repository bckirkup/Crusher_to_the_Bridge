# noro_explorer_reconstruction_posthand_01

## Status

Canary measured. This was the bounded post-`NORO-HAND-RECONTACT-01` canary leg for the existing Explorer reconstruction tier. It reused the frozen cell grammar from `noro_explorer_reconstruction_01` and changed no parameter, mechanism, reporting setting, seed label, or empirical target. The 20-seed canary is not a distributional measurement.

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

Measured. Canonical artifacts: `telemetry_buffer/noro_explorer_reconstruction_posthand_01/readout.json`, `reconstruction_table.md`, `comparison.json`, and `comparison.md`.

- Coverage: exactly seeds 8105–8124, 20/20 canary cells complete; readout status remains `partial` only because seeds 8125–8204 are intentionally unrun. Audit defects: 0. Failure classification: 20 ok attempts, 0 Spot reclaims, 0 OOMs, 0 timeouts.
- Engine/provenance: every cell reports `d92161eb4197f17b2b3ea4e063253311d6f9ec3c`; frozen-block, introduction, complement, expected-state, and arm witnesses are clean.
- Evaluable fraction: post-correction 0/20; pre-correction 0/20 on the same seed labels. All 20 paired transitions are `neither_evaluable`.
- Onset attack rates over all cells: post passenger median 0.0022 [0.0015, 0.0028], pre passenger 0.0020 [0.0015, 0.0031]; post crew median 0.0008 [0.0000, 0.0164], pre crew 0.0008 [0.0000, 0.0155]. Paired post-minus-pre medians are 0.0 for both roles.
- Conditional peak/lag: undefined because no canary cell is evaluable.
- Capture ratios use the predeclared denominator, onsets excluding declared seeds. Over nonzero-denominator cells, post passenger median 3.0000 [1.9625, 6.0000] (n=18), pre passenger 3.0000 [1.7875, 6.0000] (n=16); post crew median 0.7778 [0.0000, 1.0000] (n=14), pre crew 0.5600 [0.0000, 1.0000] (n=17). Evaluable-cell capture is undefined (n=0). Values above 1 are possible on quiet cells because the numerator is final cumulative reported cases while the predeclared denominator excludes declared seeds.
- Wall clock: single child seed 8105 ran 510.7 s in-worker. Array per-cell in-worker median 527.05 s (range 469.0–577.3 s); first-20 array submission to last child completion was 13.33 minutes.
- Batch jobs: single-child preflight canary `ba519c64-7b67-46b7-996d-71e968b8caa2` (jobdef revision 1); first-20 array `c85e96ac-b645-4079-92df-d1429a7c8774` (jobdef revision 2). Both used image digest `sha256:2fc9f20b4117ab6132baabd65cb718c6405090d20483e94a0f980729d6e21126`.

The canary shows no obviously different outbreak-take-off pattern from the pre-correction seed-label re-read, but with 0/20 evaluable cells it cannot estimate the post-correction take-off distribution or conditional timing.

## Remaining-80 continuation

Benjamin approved the remaining seeds with: "Ok. proceed with the other seeds." Before submission, merged `origin/main` `97beb4747414fd42a5f0170f1cbeb673afc3dd90` was inspected against scientific source pin `d92161eb4197f17b2b3ea4e063253311d6f9ec3c`. The intervening merges did not change any existing engine, pathogen, transmission, infection, orchestrator, generic campaign worker, or shared campaign-runner file. PR #1470 added only this frozen campaign package, documentation, tests, and committed result records; PR #1469 was COVID documentation/data plus its diagnosis test. The scientific source therefore remains pinned at `d92161eb`; the merged campaign package is the baseline and no image rebuild/repin is needed.

The remaining seeds 8125–8204 were submitted as exactly one AWS Batch array of size 80, job `79f1ad06-7605-44b2-9470-f7e16c8926ab`, using existing job-definition revision `picard-noro-explorer-reconstruction-posthand-01:2` and the same pinned image digest `sha256:2fc9f20b4117ab6132baabd65cb718c6405090d20483e94a0f980729d6e21126`. The container command carried only seeds 8125–8204, so seeds 8105–8124 were not resubmitted or rerun. No other tier was submitted.

## Full-tier readout

Measured. Canonical artifacts: `telemetry_buffer/noro_explorer_reconstruction_posthand_01/readout.json`, `reconstruction_table.md`, `comparison.json`, and `comparison.md`.

- Coverage: exactly seeds 8105–8204, 100/100 cells complete. Audit defects: 0; every cell reports engine SHA `d92161eb4197f17b2b3ea4e063253311d6f9ec3c` with clean frozen-block, introduction, complement, expected-state, and arm witnesses.
- Remaining-80 array `79f1ad06-7605-44b2-9470-f7e16c8926ab` succeeded 80/80. Failure classification: 80 final ok attempts, 5 Spot reclaims retried successfully, 0 OOMs, 0 timeouts, 0 other failures. Successful-attempt in-worker median 531.7 s (range 464.3–753.1 s); submission to last child completion 27.07 minutes.
- Evaluable fraction: post-correction 5/100 (seeds 8152, 8164, 8165, 8175, 8181); pre-correction 5/100 on the same labels (seeds 8125, 8152, 8165, 8175, 8181). Paired transitions: 94 neither, 4 both, 1 pre-only, 1 post-only.
- Onset attack rates over all cells: post passenger median 0.0022 [0.0015, 0.0100], pre passenger 0.0022 [0.0015, 0.0112]; post crew median 0.0008 [0.0000, 0.0170], pre crew 0.0008 [0.0000, 0.0163]. Paired post-minus-pre medians are 0.0 for both roles.
- Conditional timing among evaluable cells: post passenger peak day 2 [1.0, 2.0], crew peak day 4 [2.2, 5.6], lag 2 [0.4, 3.8]; pre passenger peak day 1 [1.0, 2.0], crew peak day 4 [2.2, 4.8], lag 2 [1.2, 3.0]. The empirical targets are passenger day 2, crew day 4, lag 2.
- Capture ratios among evaluable cells, using the predeclared denominator: post passenger median 0.7619 [0.6352, 0.9714], pre passenger 0.8333 [0.7615, 0.9548]; post crew median 0.8000 [0.7214, 0.9667], pre crew 0.7143 [0.5026, 1.0000]. Over nonzero-denominator cells, post passenger median 3.0000 [0.7976, 6.0000] (n=86), pre passenger 2.5000 [0.7674, 6.0000] (n=81); post crew 0.9545 [0.0000, 1.0000] (n=69), pre crew 0.8000 [0.0000, 1.0000] (n=77).

The full matched seed-label comparison shows no material post-hand-correction change in evaluable fraction or onset attack-rate distributions. Conditional timing remains broadly target-shaped among the five evaluable cells. This is a seed-label paired comparison, not common-random-number pairing.

## Open decision

Whether to accept the hand-carriage correction as a measured null for the Explorer reconstruction question and move to the next line-list-grade resolver, rather than iterating on hand-carriage parameters. No other tier is in scope.

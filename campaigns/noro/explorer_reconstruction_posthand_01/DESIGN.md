# NORO Explorer post-hand-correction reconstruction canary 01 — design

**Date:** 2026-12-06
**Pathogens:** norwalk_gi
**Status:** design frozen before any post-correction campaign cell runs
**Base source:** `cb2cdf577d47337a10ee9523127e04b310b7698e` (`main` descendant containing hand-correction PR #1456 / `3d527e8c`)
**Prior measurement:** `noro_explorer_reconstruction_01` at pre-correction `bf0ec16825ed15176fe0362459a72a7be1667f41`

## Question

After `NORO-HAND-RECONTACT-01` restored all-hand surface recontact in the default hygiene cycle, what does the already frozen Explorer-of-the-Seas reconstruction cell specification measure on the post-correction engine?

This campaign measures. It fits nothing: no constant, mechanism, reporting parameter, seed, or empirical target is changed in response to the output.

## Frozen cell specification

The cell specification is reused from `campaigns/noro/explorer_reconstruction_01/` with only these bounding changes:

- one block, `exp_declared_five` / tier `fl_exp_8d_recon_declared_five`;
- hull `explorer_seas_06`, exact investigation complement 3,245 passengers / 1,183 crew;
- 192 epochs (eight labelled voyage days), seeds 8105–8204;
- the Paper-1 frozen `config_overrides` block verbatim, dose 7.57, `norwalk_gi` from `active_profiles` with `sars_cov2_resp` removed, `natural_history_clock: hours`, surveillance `syndromic_comp65`, `PYTHONHASHSEED=1`;
- five declared pre-boarding passenger seeds plus the engine boarding draw, exactly as declared in the original campaign;
- exposure cap requested and active; rhythm requested but absent on Explorer under the original §2.8 exception. The worker must abort before epoch 0 if the frozen block, expected state, complement, declared seeds, or declared arm witness does not resolve as declared.

No rhythm arm, mega-hull arm, background-only arm, parameter axis, or mechanism axis is part of this campaign.

## Seed labels and interpretation boundary

The full seed-label set is 8105–8204, identical to the pre-correction campaign. A pair is a matched seed label, not a common-random-number pair: the hand-correction mechanism intentionally changes the draw stream.

The first 20 seeds (8105–8124) are the canary. **Twenty seeds are a canary, not a distributional measurement.** With the pre-correction evaluable rate near 5%, a 20-seed canary cannot size the post-correction evaluable fraction or establish a distribution. It is a machinery, scale, and obvious-outcome check. No inferential threshold is attached to the canary evaluable count.

## Full-tier comparison criterion, predeclared

When the 100-seed tier is read, the pre/post comparison uses exactly the same seed labels 8105–8204 and reports, with no post hoc selection:

1. evaluable fraction under the original thresholds (at least 20 passenger and at least 5 crew onsets excluding the five declared seeds);
2. passenger and crew onset attack-rate distributions over all cells, quiet cells included;
3. conditional passenger peak day, crew peak day, and crew-minus-passenger lag among evaluable cells, on the eight-day window with the original seven-day and incident-window comparators reported but never selected on;
4. reported/onset capture ratios by role, defined per cell as final cumulative reported cases divided by line-list onsets excluding the five declared seeds for that role. The ratio is undefined when the denominator is zero; the number of defined cells is reported. It is summarized both over all cells with nonzero denominators and over evaluable cells;
5. paired seed-label transitions in evaluability (neither, pre-only, post-only, both) and paired differences in onset attack rate and capture ratio where both sides are defined.

The audit invariants remain defects, not failed criteria: frozen-block witness clean, 192 epochs completed, exactly five declared passenger seeds, intended complement realized, expected effective state resolved, no passenger in the embarkation report counter, and engine SHA equal to the pinned measurement reference.

The empirical onset target remains the original Appendix-C onset table in `empirical_target.json`: passenger peak day 2, crew peak day 4, lag 2, investigation finals 252/3,245 passengers and 20/1,183 crew. Reported/onset capture ratios are model diagnostics in this campaign. The Appendix-B transcription available on the parent's documentation branch is not required for engine behavior and is not used as an exact capture target here because its plotted bars are internally inconsistent as a capture denominator; if that documentation lands, a successor may score capture shape separately under its own predeclared rule.

## Campaign gate

Before submission:

- generated files pass `design/build.py --check`;
- `scripts/campaign describe` shows one tier-driven block with array size 100;
- `scripts/campaign submit --dry-run --size 20` renders a 20-child array only;
- a local full-length smoke of seed 8105 completes and proves the override reaches the engine through the archive witnesses, with the campaign's existing output contract unchanged: `summary.json` and `sentinel_line_list.json` zip members, the summary carrying `generated_config_overrides` and the epoch `timeseries`;
- the Docker image is built literally from the repository root, contains `deploy/aws/`, `tools/`, and `campaigns/`, runs the worker's local smoke path, and is pushed and pinned by digest;
- the job definition is registered and read back explicitly by revision; no bare tag is used;
- the output prefix is fresh: `s3://crusherbucket-994254241749-us-east-1-an/campaign/noro_explorer_reconstruction_posthand_01/`.

Submit at most the first 20 seeds of `exp_declared_five`, then stop. Do not submit the remaining 80 seeds or any other tier in this execution leg.

## Continuation gate

The remaining 80 seeds are eligible only if the canary produces 20/20 completed or classified cells, no unexplained audit defects, no worker/readout schema drift, and the expected-state witnesses hold. A canary evaluable count of zero is not by itself a stop or a go decision at this sample size; it is reported as a canary outcome. Likewise, several evaluable cells are an obvious-change signal to report immediately, not a measured post-correction take-off rate.

## Decision package

The readout artifacts are:

- canonical partial reconstruction readout: `telemetry_buffer/noro_explorer_reconstruction_posthand_01/readout.json` and `reconstruction_table.md`;
- matched seed-label comparison against retained pre-correction archives: `comparison.json` and `comparison.md`;
- campaign ledger: `campaigns/noro/explorer_reconstruction_posthand_01/LEDGER.md`;
- repository ledger entry: `docs/ledger/NORO-EXPLORER-POSTHAND-01.md`.

The decision package must state the exact source SHA, image digest, job-definition revision, Batch job IDs, S3 prefix, canary wall clock, measured evaluable count, onset attack rates, conditional timing if any cells are evaluable, capture ratios, audit defects, and the single open decision: whether to run the remaining 80 seeds.

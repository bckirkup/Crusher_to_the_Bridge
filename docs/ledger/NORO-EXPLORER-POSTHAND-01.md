# NORO-EXPLORER-POSTHAND-01
**Date:** 2026-12-06
**Commit:** d92161eb
**Pathogens:** norwalk_gi
**Status:** measured
**Measured at:** d92161eb4197f17b2b3ea4e063253311d6f9ec3c

Bounded post-hand-correction canary measurement of the Explorer of the Seas
reconstruction tier. The 20 seeds are a canary, not a distributional
measurement.

## Declaration

`NORO-HAND-RECONTACT-01` invalidated pre-`3d527e8c` measurements that depend
on the default hygiene-cycle hand requester set. The completed Explorer
reconstruction campaign (`noro_explorer_reconstruction_01`, measured at
pre-correction `bf0ec16825ed15176fe0362459a72a7be1667f41`) is therefore not
current evidence for post-correction outbreak behaviour.

This campaign reused the frozen `exp_declared_five` cell specification without
parameter or mechanism tuning: `explorer_seas_06`, exact investigation
complement, 192 epochs, seeds 8105–8204, five declared pre-boarding passenger
seeds plus the engine boarding draw, Paper-1 frozen block verbatim, dose 7.57,
`syndromic_comp65`, `PYTHONHASHSEED=1`. The execution leg was capped at the
first 20 seeds (8105–8124).

The full-tier comparison criterion was frozen before the canary in
`campaigns/noro/explorer_reconstruction_posthand_01/DESIGN.md`: identical seed
labels 8105–8204, evaluable fraction, passenger/crew onset attack-rate
distributions, conditional peak/lag among evaluable cells, and reported/onset
capture ratios (final cumulative reported divided by onsets excluding the five
declared seeds), with no post hoc selection.

## Execution and provenance

Before repinning, the diff `cb2cdf57..d92161eb` was inspected: no executable
norovirus, pathogen, transmission, infection, or orchestrator file changed.
The only norovirus paths were documentation.

AWS Batch jobs:

- single-child pre-array canary seed 8105:
  `ba519c64-7b67-46b7-996d-71e968b8caa2`, job-definition revision
  `picard-noro-explorer-reconstruction-posthand-01:1`;
- first-20 array seeds 8105–8124:
  `c85e96ac-b645-4079-92df-d1429a7c8774`, job-definition revision
  `picard-noro-explorer-reconstruction-posthand-01:2`.

Both revisions used image
`994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:2fc9f20b4117ab6132baabd65cb718c6405090d20483e94a0f980729d6e21126`.
Raw archives are under
`s3://crusherbucket-994254241749-us-east-1-an/campaign/noro_explorer_reconstruction_posthand_01/`.
Array index 0 skipped the already landed seed-8105 artifact. Failure
classification: 20 ok attempts, 0 Spot reclaims, 0 OOMs, 0 timeouts.

Every cell reported engine SHA
`d92161eb4197f17b2b3ea4e063253311d6f9ec3c`. Frozen-block, introduction,
complement, expected-state, and arm witnesses were clean. The worker and
readout schema did not drift from the reused pre-correction contract.

## Canary measurement

Coverage was exactly seeds 8105–8124, 20/20 canary cells complete. The
canonical readout is partial only because seeds 8125–8204 were intentionally
not run. Audit defects: 0.

- Evaluable fraction: post-correction 0/20; pre-correction 0/20 on the same
  seed labels. All 20 paired transitions were `neither_evaluable`.
- Passenger onset attack rate over all cells: post median 0.0022
  [0.0015, 0.0028]; pre median 0.0020 [0.0015, 0.0031]. Paired post-minus-pre
  median difference 0.0.
- Crew onset attack rate over all cells: post median 0.0008
  [0.0000, 0.0164]; pre median 0.0008 [0.0000, 0.0155]. Paired post-minus-pre
  median difference 0.0.
- Conditional passenger/crew peak day and lag are undefined because no canary
  cell is evaluable.
- Capture ratios over nonzero-denominator cells, using the predeclared
  denominator of onsets excluding declared seeds: post passenger median
  3.0000 [1.9625, 6.0000] (n=18), pre passenger 3.0000 [1.7875, 6.0000]
  (n=16); post crew median 0.7778 [0.0000, 1.0000] (n=14), pre crew 0.5600
  [0.0000, 1.0000] (n=17). Evaluable-cell capture is undefined (n=0). Values
  above 1 are possible on quiet cells because the numerator is final
  cumulative reported cases while the denominator excludes declared seeds.
- Wall clock: single-child in-worker 510.7 s; array per-cell in-worker median
  527.05 s (range 469.0–577.3 s); first-20 array submission to last child
  completion 13.33 minutes.

The canary shows no obviously different outbreak-take-off pattern from the
pre-correction seed-label re-read. With 0/20 evaluable cells it cannot
estimate the post-correction take-off distribution, conditional timing, or
evaluable-cell capture ratios.

## Artifacts

Canonical committed artifacts:

- `telemetry_buffer/noro_explorer_reconstruction_posthand_01/readout.json`
- `telemetry_buffer/noro_explorer_reconstruction_posthand_01/reconstruction_table.md`
- `telemetry_buffer/noro_explorer_reconstruction_posthand_01/comparison.json`
- `telemetry_buffer/noro_explorer_reconstruction_posthand_01/comparison.md`
- `campaigns/noro/explorer_reconstruction_posthand_01/LEDGER.md`

## Open decision

Whether to submit the remaining 80 seeds of `exp_declared_five`. The canary
does not block that submission. No other tier is in scope.

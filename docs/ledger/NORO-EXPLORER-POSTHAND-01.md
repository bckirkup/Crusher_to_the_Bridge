# NORO-EXPLORER-POSTHAND-01
**Date:** 2026-12-06
**Commit:** d92161eb
**Pathogens:** norwalk_gi
**Status:** measured
**Measured at:** d92161eb4197f17b2b3ea4e063253311d6f9ec3c

Full 100-seed post-hand-correction measurement of the Explorer of the Seas
reconstruction tier, with the matched pre-correction seed-label comparison.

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
`syndromic_comp65`, `PYTHONHASHSEED=1`.

The full-tier comparison criterion was frozen before the canary in
`campaigns/noro/explorer_reconstruction_posthand_01/DESIGN.md`: identical seed
labels 8105–8204, evaluable fraction, passenger/crew onset attack-rate
distributions, conditional peak/lag among evaluable cells, and reported/onset
capture ratios (final cumulative reported divided by onsets excluding the five
declared seeds), with no post hoc selection.

## Execution and provenance

Before repinning, the diff `cb2cdf57..d92161eb` was inspected: no executable
norovirus, pathogen, transmission, infection, or orchestrator file changed.
After PR #1470 merged, current main `97beb4747414fd42a5f0170f1cbeb673afc3dd90`
was inspected before the remaining-80 submission: the merge added only the
frozen campaign package, documentation, tests, and result records; the other
intervening merge was COVID documentation/data plus its diagnosis test. No
existing engine, generic campaign worker, or shared campaign-runner behavior
changed, so the scientific source remained pinned at `d92161eb`.

AWS Batch jobs:

- single-child pre-array canary seed 8105:
  `ba519c64-7b67-46b7-996d-71e968b8caa2`, job-definition revision
  `picard-noro-explorer-reconstruction-posthand-01:1`;
- first-20 array seeds 8105–8124:
  `c85e96ac-b645-4079-92df-d1429a7c8774`, job-definition revision
  `picard-noro-explorer-reconstruction-posthand-01:2`;
- remaining-80 array seeds 8125–8204:
  `79f1ad06-7605-44b2-9470-f7e16c8926ab`, job-definition revision
  `picard-noro-explorer-reconstruction-posthand-01:2`.

All used image
`994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:2fc9f20b4117ab6132baabd65cb718c6405090d20483e94a0f980729d6e21126`.
Raw archives are under
`s3://crusherbucket-994254241749-us-east-1-an/campaign/noro_explorer_reconstruction_posthand_01/`.
The remaining-80 container command carried only seeds 8125–8204, so seeds
8105–8124 were not resubmitted or rerun. Remaining-80 failure classification:
80 final ok attempts, 5 Spot reclaims retried successfully, 0 OOMs, 0 timeouts,
0 other failures. Successful-attempt in-worker median 531.7 s (range
464.3–753.1 s); submission to last child completion 27.07 minutes.

Every cell reported engine SHA
`d92161eb4197f17b2b3ea4e063253311d6f9ec3c`. Frozen-block, introduction,
complement, expected-state, and arm witnesses were clean. The worker and
readout schema did not drift from the reused pre-correction contract.

## Full-tier measurement

Coverage was exactly seeds 8105–8204, 100/100 cells complete. Audit defects: 0.

- Evaluable fraction: post-correction 5/100 (seeds 8152, 8164, 8165, 8175,
  8181); pre-correction 5/100 on the same seed labels (seeds 8125, 8152, 8165,
  8175, 8181). Paired transitions: 94 neither evaluable, 4 both, 1 pre-only,
  1 post-only.
- Passenger onset attack rate over all cells: post median 0.0022
  [0.0015, 0.0100]; pre median 0.0022 [0.0015, 0.0112]. Paired post-minus-pre
  median difference 0.0.
- Crew onset attack rate over all cells: post median 0.0008
  [0.0000, 0.0170]; pre median 0.0008 [0.0000, 0.0163]. Paired post-minus-pre
  median difference 0.0.
- Conditional timing among evaluable cells: post passenger peak day 2
  [1.0, 2.0], crew peak day 4 [2.2, 5.6], lag 2 [0.4, 3.8]; pre passenger peak
  day 1 [1.0, 2.0], crew peak day 4 [2.2, 4.8], lag 2 [1.2, 3.0]. The empirical
  targets are passenger day 2, crew day 4, lag 2.
- Capture ratios among evaluable cells, using the predeclared denominator:
  post passenger median 0.7619 [0.6352, 0.9714], pre passenger 0.8333
  [0.7615, 0.9548]; post crew median 0.8000 [0.7214, 0.9667], pre crew 0.7143
  [0.5026, 1.0000]. Over nonzero-denominator cells: post passenger median
  3.0000 [0.7976, 6.0000] (n=86), pre passenger 2.5000 [0.7674, 6.0000]
  (n=81); post crew 0.9545 [0.0000, 1.0000] (n=69), pre crew 0.8000
  [0.0000, 1.0000] (n=77). Values above 1 are possible on quiet cells because
  the numerator is final cumulative reported cases while the denominator
  excludes declared seeds.

The full matched seed-label comparison shows no material post-hand-correction
change in evaluable fraction or onset attack-rate distributions. Conditional
timing remains broadly target-shaped among the five evaluable cells. This is a
seed-label paired comparison, not common-random-number pairing.

## Artifacts

Canonical committed artifacts:

- `telemetry_buffer/noro_explorer_reconstruction_posthand_01/readout.json`
- `telemetry_buffer/noro_explorer_reconstruction_posthand_01/reconstruction_table.md`
- `telemetry_buffer/noro_explorer_reconstruction_posthand_01/comparison.json`
- `telemetry_buffer/noro_explorer_reconstruction_posthand_01/comparison.md`
- `campaigns/noro/explorer_reconstruction_posthand_01/LEDGER.md`

## Open decision

Whether to accept the hand-carriage correction as a measured null for the
Explorer reconstruction question and move to the next line-list-grade resolver,
rather than iterating on hand-carriage parameters. No other tier is in scope.

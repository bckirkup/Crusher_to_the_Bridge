# Explorer post-hand-correction handoff

**Status:** Handoff record (2026-12-06). Reports no new numbers; every figure is quoted from `docs/ledger/NORO-EXPLORER-POSTHAND-01.md`, `campaigns/noro/explorer_reconstruction_posthand_01/LEDGER.md`, or `telemetry_buffer/noro_explorer_reconstruction_posthand_01/`.

## 1. The question

Does the post-`NORO-HAND-RECONTACT-01` engine change outbreak take-off or timing in the frozen Explorer of the Seas reconstruction tier `fl_exp_8d_recon_declared_five` (`exp_declared_five`, seeds 8105–8204), without changing parameters, mechanisms, reporting, or the empirical target?

The bounded canary was completed first; Benjamin then approved the remaining seeds with "Ok. proceed with the other seeds." The full 100-seed tier is now measured.

## 2. Current hypothesis

The hand-carriage correction is a measured null for the Explorer reconstruction question at the predeclared tier level: it did not materially change evaluable fraction or onset attack-rate distributions, and conditional timing remained broadly target-shaped. This is a seed-label paired inference, not common-random-number pairing.

## 3. Evidence for

- `NORO-EXPLORER-POSTHAND-01`: exactly seeds 8105–8204, 100/100 complete, 0 audit defects.
- The same ledger/readout: post-correction evaluable fraction 5/100; pre-correction evaluable fraction 5/100 on the same seed labels. Paired transitions: 94 neither, 4 both, 1 pre-only, 1 post-only.
- The same ledger/readout: passenger onset attack-rate median 0.0022 post vs 0.0022 pre; crew median 0.0008 post vs 0.0008 pre; paired median differences 0.0 in both roles.
- The same ledger/readout: post conditional passenger peak day 2 [1.0, 2.0], crew peak day 4 [2.2, 5.6], lag 2 [0.4, 3.8] among evaluable cells.

## 4. Evidence against / unexplained

- Only 5/100 cells are evaluable in either arm, so conditional timing and evaluable-cell capture remain small-n conditional summaries.
- Passenger/crew onset attack rates remain far below the empirical onset targets; this measurement does not solve that mismatch.
- Paired seed labels are not common-random-number pairs because mechanism changes can disrupt RNG streams.

## 5. PRs landed this session

PR #1470 landed the bounded canary design, preflight record, 20-seed readout, comparison, ledger entry, and initial handoff. The full-tier continuation is carried on a successor PR.

## 6. Running jobs

None. Terminal AWS Batch jobs:

- single-child pre-array canary `ba519c64-7b67-46b7-996d-71e968b8caa2`, job-definition revision `picard-noro-explorer-reconstruction-posthand-01:1`;
- first-20 array `c85e96ac-b645-4079-92df-d1429a7c8774`, job-definition revision `picard-noro-explorer-reconstruction-posthand-01:2`;
- remaining-80 array `79f1ad06-7605-44b2-9470-f7e16c8926ab`, job-definition revision `picard-noro-explorer-reconstruction-posthand-01:2`, 80/80 children succeeded.

All used image digest `sha256:2fc9f20b4117ab6132baabd65cb718c6405090d20483e94a0f980729d6e21126`. Raw archives are under `s3://crusherbucket-994254241749-us-east-1-an/campaign/noro_explorer_reconstruction_posthand_01/`. Remaining-80 failure classification: 80 final ok attempts, 5 Spot reclaims retried successfully, 0 OOMs, 0 timeouts, 0 other failures.

## 7. What is now void

No additional prior measurement is voided by this full-tier readout. The pre-correction Explorer reconstruction remains historical for current post-hand-correction behavior for the reason recorded in `NORO-HAND-RECONTACT-01`; it is retained only as the matched seed-label comparator.

## 8. The single open decision

Whether to accept the hand-carriage correction as a measured null for the Explorer reconstruction question and move to the next line-list-grade resolver, rather than iterating on hand-carriage parameters.

## 9. Do not reopen

- Do not tune constants, mechanisms, reporting parameters, or the empirical target.
- Do not alter the frozen comparison criteria after seeing the measured surface.
- Do not treat seed-label pairing as common-random-number pairing.
- Do not rerun the old pre-correction campaign; use the retained matched archives.
- Do not submit any tier other than `exp_declared_five` for this question.

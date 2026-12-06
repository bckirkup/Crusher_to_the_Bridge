# Explorer post-hand-correction canary handoff

**Status:** Handoff record (2026-12-06). Reports no new numbers; every figure is quoted from `docs/ledger/NORO-EXPLORER-POSTHAND-01.md`, `campaigns/noro/explorer_reconstruction_posthand_01/LEDGER.md`, or `telemetry_buffer/noro_explorer_reconstruction_posthand_01/`.

## 1. The question

Does the post-`NORO-HAND-RECONTACT-01` engine change outbreak take-off or timing in the frozen Explorer of the Seas reconstruction tier `fl_exp_8d_recon_declared_five` (`exp_declared_five`, seeds 8105–8204), without changing parameters, mechanisms, reporting, or the empirical target?

Success for this session was only a bounded 20-seed canary and decision package: clean witnesses, exact provenance, matched pre/post seed-label readout, and a stop before the remaining 80 seeds. Twenty seeds were predeclared as a canary, not a distributional measurement.

## 2. Current hypothesis

The hand-carriage correction does not produce an obviously different Explorer outbreak-take-off pattern on the first 20 seed labels. This is a canary inference only: because 0/20 post-correction cells were evaluable, the post-correction take-off distribution and conditional timing remain unmeasured.

## 3. Evidence for

- `NORO-EXPLORER-POSTHAND-01` (`Measured at:` `d92161eb4197f17b2b3ea4e063253311d6f9ec3c`): exactly seeds 8105–8124, 20/20 complete, 0 audit defects.
- The same ledger/readout: post-correction evaluable fraction 0/20; pre-correction evaluable fraction 0/20 on the same seed labels; all 20 paired transitions `neither_evaluable`.
- The same ledger/readout: passenger onset attack-rate median 0.0022 post vs 0.0020 pre; crew median 0.0008 post vs 0.0008 pre; paired median differences 0.0 in both roles.
- `telemetry_buffer/noro_explorer_reconstruction_posthand_01/readout.json`: every cell reports the pinned engine SHA and clean frozen-block/introduction/complement/state/arm witnesses.

## 4. Evidence against / unexplained

- No canary cell is evaluable, so conditional passenger/crew peak day, lag, and evaluable-cell capture ratios are undefined.
- The pre-correction full-tier evaluable rate was only about 5%, so 0/20 is not evidence of no take-off and cannot size the post-correction evaluable fraction.
- Capture ratios over small nonzero-denominator quiet cells can exceed 1 under the predeclared denominator definition; they are diagnostics, not a target fit.

## 5. PRs landed this session

None merged in this session. The design, preflight record, canary readout, comparison, ledger entry, and this handoff are carried on the canary PR branch.

## 6. Running jobs

None. Terminal AWS Batch jobs:

- single-child pre-array canary `ba519c64-7b67-46b7-996d-71e968b8caa2`, job-definition revision `picard-noro-explorer-reconstruction-posthand-01:1`;
- first-20 array `c85e96ac-b645-4079-92df-d1429a7c8774`, job-definition revision `picard-noro-explorer-reconstruction-posthand-01:2`, array size 20, 20/20 children succeeded.

Both used image digest `sha256:2fc9f20b4117ab6132baabd65cb718c6405090d20483e94a0f980729d6e21126`. Raw archives are under `s3://crusherbucket-994254241749-us-east-1-an/campaign/noro_explorer_reconstruction_posthand_01/`. Failure classification was 20 ok attempts, 0 Spot reclaims, 0 OOMs, and 0 timeouts.

## 7. What is now void

No additional prior measurement is voided by this canary. The pre-correction Explorer reconstruction remains historical for current post-hand-correction behavior for the reason recorded in `NORO-HAND-RECONTACT-01`; it is retained only as the matched seed-label comparator.

## 8. The single open decision

Whether to submit the remaining 80 seeds of `exp_declared_five` (seeds 8125–8204) under the same frozen design. The canary does not block that submission. Running them is the only way the predeclared full-tier comparison can estimate evaluable fraction and conditional timing; not running them leaves those quantities unmeasured.

## 9. Do not reopen

- Do not tune constants, mechanisms, reporting parameters, or the empirical target.
- Do not alter the frozen comparison criteria after seeing the canary surface.
- Do not treat the 20-seed canary or the old five evaluable pre-correction cells as attribution distributions.
- Do not rerun the old pre-correction campaign; use the retained matched archives.
- Do not submit any tier other than `exp_declared_five` as the successor decision.
